/* (O)PLS-DA 核心：数据解析 + PCA/PLS-DA/OPLS-DA + 置换检验 + SVG 出图
 *
 * 纯函数、无 DOM 依赖，浏览器与 node 共用（node 下用于与 sklearn 对表）。
 *
 * 统计口径（写死在实现里，界面上不暴露，避免用户改出看不懂的图）：
 *  - 预处理：可选 log10/log2 变换；标度可选 中心化 / UV(除以标准差) / Pareto(除以标准差平方根)
 *  - PLS-DA：NIPALS（Wold）双块算法，Y 为哑变量矩阵，与 sklearn PLSRegression(scale=False) 同族
 *  - OPLS-DA：Trygg & Wold (2002) 单 Y 版，先剥正交成分，再做 1 个预测成分
 *  - Q2：留一交叉验证（n<15 时 k 折不稳），全体样本重拟合
 *  - 置换检验：打乱分组标签重拟合，p = (#stat_perm ≥ stat_obs + 1)/(N + 1)
 */
(function (root) {
  'use strict';

  const PALETTE = ['#4C72B0', '#C44E52', '#55A868', '#8172B3', '#DD8452', '#937860', '#DA8BC3', '#8C8C8C'];

  const DEFAULT_STYLE = {
    width: 760, height: 640,
    colors: {},            // 组名 → 颜色；缺省按 PALETTE 顺序
    pointSize: 7,
    pointAlpha: 0.9,
    showLabels: true,
    labelSize: 10,
    ellipse: true,
    ellipseMode: 'sd',     // sd=1 标准差 | chi2=正态近似 95%（2 自由度）| hotelling=Hotelling T²（小样本会很大）
    ellipseWidth: 1.8,
    grid: true,
    title: '',             // 单图标题；留空则不显示
    titleSize: 18,
    axisSize: 15,
    tickSize: 12,
    legSize: 13,
    font: 'Arial',
    colorR2: '#C44E52',
    colorQ2: '#4C72B0',
  };

  const DEFAULT_PARAMS = {
    method: 'OPLS-DA',     // PLS-DA | OPLS-DA
    conf: 0.95,            // 置信水平
    nComp: 2,              // PLS 主成分数（OPLS 的预测成分固定 1）
    nOrtho: 1,             // OPLS 正交成分数
    transform: 'log10',    // none | log10 | log2
    scale: 'center',       // center | uv | pareto
    nPerm: 200,
    permSeed: 20261123,
  };

  /* ============================ 线性代数 ============================ */
  function zeros(n, m) {
    const a = new Array(n);
    for (let i = 0; i < n; i++) a[i] = new Array(m).fill(0);
    return a;
  }
  function dot(a, b) { let s = 0; for (let i = 0; i < a.length; i++) s += a[i] * b[i]; return s; }
  function norm(a) { return Math.sqrt(dot(a, a)); }
  function colMean(M) {
    const n = M.length, p = M[0].length, mu = new Array(p).fill(0);
    for (let i = 0; i < n; i++) for (let j = 0; j < p; j++) mu[j] += M[i][j];
    for (let j = 0; j < p; j++) mu[j] /= n;
    return mu;
  }
  function colSd(M, mu, mode) {
    const n = M.length, p = M[0].length;
    const sd = new Array(p).fill(0);
    for (let i = 0; i < n; i++) for (let j = 0; j < p; j++) sd[j] += (M[i][j] - mu[j]) ** 2;
    for (let j = 0; j < p; j++) {
      sd[j] = Math.sqrt(sd[j] / Math.max(1, n - 1));
      if (mode === 'uv') sd[j] = sd[j] || 1;
      else if (mode === 'pareto') sd[j] = Math.sqrt(sd[j]) || 1;
      else sd[j] = 1;
    }
    return sd;
  }

  /* 对称矩阵 Jacobi 特征分解：n 只有样本数级别（≤ 几百），够用且不引依赖 */
  function jacobiEigen(Ain, sweeps) {
    const n = Ain.length;
    const A = Ain.map((r) => r.slice());
    const V = zeros(n, n);
    for (let i = 0; i < n; i++) V[i][i] = 1;
    for (let s = 0; s < (sweeps || 60); s++) {
      let off = 0;
      for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) off += A[i][j] * A[i][j];
      if (off < 1e-22) break;
      for (let p = 0; p < n; p++) {
        for (let q = p + 1; q < n; q++) {
          if (Math.abs(A[p][q]) < 1e-18) continue;
          const theta = (A[q][q] - A[p][p]) / (2 * A[p][q]);
          const t = Math.sign(theta || 1) / (Math.abs(theta) + Math.sqrt(theta * theta + 1));
          const c = 1 / Math.sqrt(t * t + 1), sn = t * c;
          for (let i = 0; i < n; i++) {
            const aip = A[i][p], aiq = A[i][q];
            A[i][p] = c * aip - sn * aiq;
            A[i][q] = sn * aip + c * aiq;
          }
          for (let i = 0; i < n; i++) {
            const api = A[p][i], aqi = A[q][i];
            A[p][i] = c * api - sn * aqi;
            A[q][i] = sn * api + c * aqi;
          }
          for (let i = 0; i < n; i++) {
            const vip = V[i][p], viq = V[i][q];
            V[i][p] = c * vip - sn * viq;
            V[i][q] = sn * vip + c * viq;
          }
        }
      }
    }
    const idx = Array.from({ length: n }, (_, i) => i).sort((a, b) => A[b][b] - A[a][a]);
    return {
      values: idx.map((i) => A[i][i]),
      vectors: idx.map((i) => V.map((row) => row[i])),   // 每列是一个特征向量
    };
  }

  /* ============================ 预处理 ============================ */
  function transformValue(v, mode) {
    if (!isFinite(v)) return 0;
    if (mode === 'log10') return v > 0 ? Math.log10(v) : 0;
    if (mode === 'log2') return v > 0 ? Math.log2(v) : 0;
    return v;
  }

  /* Xraw：样本 × 变量；返回中心化（可标度）后的矩阵与参数，供投影复算 */
  function preprocess(Xraw, params) {
    const n = Xraw.length, p = Xraw[0].length;
    const X = Xraw.map((row) => row.map((v) => transformValue(v, params.transform)));
    const mu = colMean(X);
    const sd = colSd(X, mu, params.scale);
    const Xc = zeros(n, p);
    for (let i = 0; i < n; i++) for (let j = 0; j < p; j++) Xc[i][j] = (X[i][j] - mu[j]) / sd[j];
    return { Xc, mu, sd, n, p };
  }

  function dummyY(labels, groups) {
    return labels.map((l) => groups.map((g) => (l === g ? 1 : 0)));
  }
  function centerCols(M) {
    const mu = colMean(M);
    return M.map((r) => r.map((v, j) => v - mu[j]));
  }
  function ss(M) {
    let s = 0;
    for (let i = 0; i < M.length; i++) for (let j = 0; j < M[0].length; j++) s += M[i][j] * M[i][j];
    return s;
  }

  /* ============================ PCA ============================ */
  function pca(Xc, nComp) {
    const n = Xc.length, p = Xc[0].length;
    // Gram 矩阵（n×n）比协方差（p×p）小得多，样本多变量少时更快
    const G = zeros(n, n);
    for (let i = 0; i < n; i++) {
      for (let k = i; k < n; k++) {
        let s = 0;
        for (let j = 0; j < p; j++) s += Xc[i][j] * Xc[k][j];
        G[i][k] = s; G[k][i] = s;
      }
    }
    const { values, vectors } = jacobiEigen(G);
    const k = Math.min(nComp, n, p);
    const total = values.reduce((a, b) => a + Math.max(b, 0), 0) || 1;
    const scores = zeros(n, k), loadings = zeros(k, p), explained = [];
    for (let c = 0; c < k; c++) {
      const lam = Math.max(values[c], 0);
      explained.push(lam / total);
      const v = vectors[c];
      const t = v.map((x) => x * Math.sqrt(lam));
      // 符号统一：让绝对值最大的得分取正，出图不会随数据微调左右翻面
      let mi = 0;
      for (let i = 0; i < n; i++) if (Math.abs(t[i]) > Math.abs(t[mi])) mi = i;
      const sign = t[mi] < 0 ? -1 : 1;
      for (let i = 0; i < n; i++) scores[i][c] = t[i] * sign;
      const tt = dot(t, t) || 1;
      for (let j = 0; j < p; j++) {
        let s = 0;
        for (let i = 0; i < n; i++) s += Xc[i][j] * scores[i][c];
        loadings[c][j] = s / tt;
      }
    }
    return { scores, loadings, explained };
  }

  /* ============================ PLS2 NIPALS ============================ */
  function plsNipals(Xc, YcIn, nComp, maxIter) {
    const n = Xc.length, p = Xc[0].length, g = YcIn[0].length;
    let X = Xc.map((r) => r.slice());
    let Y = YcIn.map((r) => r.slice());
    const T = [], P = [], W = [], Q = [], U = [];
    const r2xEach = [], r2yEach = [];
    const ssxTot = ss(Xc) || 1, ssyTot = ss(YcIn) || 1;
    let ssxPrev = ssxTot, ssyPrev = ssyTot;

    for (let a = 0; a < nComp; a++) {
      let u = Y.map((r) => r[0]);
      let t = new Array(n).fill(0), w = new Array(p).fill(0), q = new Array(g).fill(0);
      for (let iter = 0; iter < (maxIter || 500); iter++) {
        // w = X^T u / (u^T u)
        const uu = dot(u, u) || 1e-12;
        w = new Array(p).fill(0);
        for (let i = 0; i < n; i++) for (let j = 0; j < p; j++) w[j] += X[i][j] * u[i];
        const wn = norm(w) || 1e-12;
        for (let j = 0; j < p; j++) w[j] /= wn;
        // t = X w
        const tNew = new Array(n).fill(0);
        for (let i = 0; i < n; i++) { let s = 0; for (let j = 0; j < p; j++) s += X[i][j] * w[j]; tNew[i] = s; }
        // q = Y^T t / (t^T t); u = Y q / (q^T q)
        const tt = dot(tNew, tNew) || 1e-12;
        q = new Array(g).fill(0);
        for (let i = 0; i < n; i++) for (let k = 0; k < g; k++) q[k] += Y[i][k] * tNew[i];
        for (let k = 0; k < g; k++) q[k] /= tt;
        const qq = dot(q, q) || 1e-12;
        const uNew = new Array(n).fill(0);
        for (let i = 0; i < n; i++) { let s = 0; for (let k = 0; k < g; k++) s += Y[i][k] * q[k]; uNew[i] = s / qq; }
        let diff = 0;
        for (let i = 0; i < n; i++) diff += (tNew[i] - t[i]) ** 2;
        t = tNew; u = uNew;
        if (diff / (dot(t, t) || 1) < 1e-12) break;
      }
      // p = X^T t / (t^T t)
      const tt = dot(t, t) || 1e-12;
      const pv = new Array(p).fill(0);
      for (let i = 0; i < n; i++) for (let j = 0; j < p; j++) pv[j] += X[i][j] * t[i];
      for (let j = 0; j < p; j++) pv[j] /= tt;
      // 符号统一
      let mi = 0;
      for (let i = 0; i < n; i++) if (Math.abs(t[i]) > Math.abs(t[mi])) mi = i;
      const sign = t[mi] < 0 ? -1 : 1;
      if (sign < 0) { t = t.map((v) => -v); for (let j = 0; j < p; j++) pv[j] = -pv[j]; for (let k = 0; k < g; k++) q[k] = -q[k]; for (let j = 0; j < p; j++) w[j] = -w[j]; }
      // 去膨胀
      for (let i = 0; i < n; i++) {
        for (let j = 0; j < p; j++) X[i][j] -= t[i] * pv[j];
        for (let k = 0; k < g; k++) Y[i][k] -= t[i] * q[k];
      }
      T.push(t); P.push(pv); W.push(w); Q.push(q); U.push(u);
      const ssxNow = ss(X), ssyNow = ss(Y);
      r2xEach.push((ssxPrev - ssxNow) / ssxTot);
      r2yEach.push((ssyPrev - ssyNow) / ssyTot);
      ssxPrev = ssxNow; ssyPrev = ssyNow;
    }
    return {
      T, P, W, Q, r2xEach, r2yEach,
      r2x: r2xEach.reduce((a, b) => a + b, 0),
      r2y: r2yEach.reduce((a, b) => a + b, 0),
    };
  }

  /* VIP：贡献按各成分的 SSY 加权，全成分合并计算 */
  function vipFrom(model, p) {
    const K = model.W.length;
    const ssy = model.T.map((t, a) => dot(t, t) * dot(model.Q[a], model.Q[a]));
    const total = ssy.reduce((a, b) => a + b, 0) || 1;
    const vip = new Array(p).fill(0);
    for (let j = 0; j < p; j++) {
      let s = 0;
      for (let a = 0; a < K; a++) {
        const wn = Math.hypot.apply(null, model.W[a]) || 1;
        s += ssy[a] * (model.W[a][j] / wn) ** 2;
      }
      vip[j] = Math.sqrt(p * s / total);
    }
    return vip;
  }

  /* ============================ OPLS（Trygg & Wold 2002） ============================ */
  function opls(Xc, y, nOrtho) {
    const n = Xc.length, p = Xc[0].length;
    let X = Xc.map((r) => r.slice());
    const yc = y.slice();
    const yo = yc.slice();
    const ym = yo.reduce((a, b) => a + b, 0) / n;
    for (let i = 0; i < n; i++) yo[i] -= ym;

    const Wo = [], Po = [], To = [];
    for (let a = 0; a < nOrtho; a++) {
      // w ∝ X^T y
      let w = new Array(p).fill(0);
      for (let i = 0; i < n; i++) for (let j = 0; j < p; j++) w[j] += X[i][j] * yo[i];
      let wn = norm(w);
      if (wn < 1e-12) break;
      for (let j = 0; j < p; j++) w[j] /= wn;
      const t = X.map((row) => dot(row, w));
      const tt = dot(t, t) || 1e-12;
      const pv = new Array(p).fill(0);
      for (let i = 0; i < n; i++) for (let j = 0; j < p; j++) pv[j] += X[i][j] * t[i];
      for (let j = 0; j < p; j++) pv[j] /= tt;
      // 正交化：w_o = p - (w·p / w·w) w，再归一
      const wp = dot(w, pv), ww = dot(w, w) || 1e-12;
      let wo = pv.map((v, j) => v - (wp / ww) * w[j]);
      const won = norm(wo);
      if (won < 1e-10) break;
      for (let j = 0; j < p; j++) wo[j] /= won;
      const to = X.map((row) => dot(row, wo));
      const tot = dot(to, to) || 1e-12;
      const po = new Array(p).fill(0);
      for (let i = 0; i < n; i++) for (let j = 0; j < p; j++) po[j] += X[i][j] * to[i];
      for (let j = 0; j < p; j++) po[j] /= tot;
      // 去正交成分
      for (let i = 0; i < n; i++) for (let j = 0; j < p; j++) X[i][j] -= to[i] * po[j];
      Wo.push(wo); Po.push(po); To.push(to);
    }

    // 预测成分：对剥正交后的 X 做 1 个 PLS 成分
    let w = new Array(p).fill(0);
    for (let i = 0; i < n; i++) for (let j = 0; j < p; j++) w[j] += X[i][j] * yo[i];
    const wn = norm(w) || 1e-12;
    for (let j = 0; j < p; j++) w[j] /= wn;
    let t = X.map((row) => dot(row, w));
    let tt = dot(t, t) || 1e-12;
    const pv = new Array(p).fill(0);
    for (let i = 0; i < n; i++) for (let j = 0; j < p; j++) pv[j] += X[i][j] * t[i];
    for (let j = 0; j < p; j++) pv[j] /= tt;
    let q = dot(t, yo) / tt;
    // 符号统一
    let mi = 0;
    for (let i = 0; i < n; i++) if (Math.abs(t[i]) > Math.abs(t[mi])) mi = i;
    if (t[mi] < 0) {
      t = t.map((v) => -v);
      for (let j = 0; j < p; j++) { w[j] = -w[j]; pv[j] = -pv[j]; }
      q = -q;
    }
    // 残差与拟合度
    let sse = 0;
    for (let i = 0; i < n; i++) sse += (yo[i] - t[i] * q) ** 2;
    const ssyTot = dot(yo, yo) || 1;
    const r2y = 1 - sse / ssyTot;
    let ssxTot = ss(Xc) || 1;
    // 正交成分解释的 X 方差 + 预测成分
    let ssxRes = 0;
    for (let i = 0; i < n; i++) for (let j = 0; j < p; j++) ssxRes += X[i][j] ** 2;  // 已剥正交后的 X
    const ssxOrtho = ssxTot - ssxRes;
    const ssxPred = ssxRes - sse * 0;  // 预测成分解释的 X 部分下面用 t p^T 直接算
    let ssxPredPart = 0;
    for (let i = 0; i < n; i++) {
      let s = 0;
      for (let j = 0; j < p; j++) s += (t[i] * pv[j]) ** 2;
      ssxPredPart += s;
    }
    return {
      tPred: t, wPred: w, pPred: pv, qPred: q,
      tOrtho: To, pOrtho: Po, wOrtho: Wo,
      r2y, r2x: (ssxOrtho + ssxPredPart) / ssxTot,
      nOrtho: To.length, ym,
      // 预测函数：X_new 先剥正交，再做 1 成分 PLS，最后把 y 的均值加回（train 里是 0/1 原尺度）
      predict(Xnew) {
        return Xnew.map((row0) => {
          const row = row0.slice();
          for (let a = 0; a < To.length; a++) {
            const to = dot(row, Wo[a]);
            for (let j = 0; j < p; j++) row[j] -= to * Po[a][j];
          }
          return ym + dot(row, w) * q;
        });
      },
    };
  }

  /* ============================ 交叉验证 Q2 ============================ */
  function q2Loo(Xc, Yc, params, fitFn) {
    const n = Xc.length;
    let press = 0;
    for (let i = 0; i < n; i++) {
      const Xtr = Xc.filter((_, k) => k !== i);
      const Ytr = Yc.filter((_, k) => k !== i);
      const pred = fitFn(Xtr, Ytr, Xc[i]);
      for (let k = 0; k < Yc[0].length; k++) press += (Yc[i][k] - pred[k]) ** 2;
    }
    return 1 - press / (ss(Yc) || 1);
  }

  /* 单 Y（两组或合并为哑变量）的 Q2：直接对 0/1 做留一预测 */
  function q2LooSingle(Xc, y, fitFn) {
    const n = Xc.length;
    let press = 0;
    for (let i = 0; i < n; i++) {
      const Xtr = Xc.filter((_, k) => k !== i);
      const ytr = y.filter((_, k) => k !== i);
      const yhat = fitFn(Xtr, ytr, Xc[i]);
      press += (y[i] - yhat) ** 2;
    }
    const ym = y.reduce((a, b) => a + b, 0) / n;
    const sst = y.reduce((a, b) => a + (b - ym) ** 2, 0) || 1;
    return 1 - press / sst;
  }

  /* ============================ 置换检验 ============================ */
  function mulberry32(seed) {
    let a = seed >>> 0;
    return function () {
      a = (a + 0x6D2B79F5) >>> 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  function permutationTest(Xc, y, obs, params, statFn) {
    const rnd = mulberry32(params.permSeed);
    const n = y.length;
    const permR = [], permQ = [];
    const idx = Array.from({ length: n }, () => 0);
    for (let b = 0; b < params.nPerm; b++) {
      for (let i = 0; i < n; i++) idx[i] = i;
      for (let i = n - 1; i > 0; i--) {           // Fisher-Yates
        const j = Math.floor(rnd() * (i + 1));
        const tmp = idx[i]; idx[i] = idx[j]; idx[j] = tmp;
      }
      const yp = idx.map((i) => y[i]);
      const st = statFn(Xc, yp);
      permR.push(st.r2y);
      permQ.push(st.q2);
    }
    const ge = (arr, v) => arr.filter((x) => x >= v).length;
    return {
      r2y: permR, q2: permQ,
      pR2Y: (ge(permR, obs.r2y) + 1) / (params.nPerm + 1),
      pQ2: (ge(permQ, obs.q2) + 1) / (params.nPerm + 1),
      meanR2Y: permR.reduce((a, b) => a + b, 0) / permR.length,
      meanQ2: permQ.reduce((a, b) => a + b, 0) / permQ.length,
    };
  }

  /* ============================ 单模型拟合 / 预测（CV 复用） ============================ */
  function scaleParams(Xt, mode) {
    const mu = colMean(Xt);
    const sd = colSd(Xt, mu, mode);
    return { mu, sd };
  }
  function centerBy(Xt, mu, sd) {
    return Xt.map((r) => r.map((v, j) => (v - mu[j]) / sd[j]));
  }

  function fitPls(Xt, Y, params, nComp) {
    const { mu, sd } = scaleParams(Xt, params.scale);
    const Xc = centerBy(Xt, mu, sd);
    const Yc = centerCols(Y);
    return { mu, sd, ymu: colMean(Y), model: plsNipals(Xc, Yc, nComp), nComp };
  }
  /* 预测时用训练折自己的均值/标准差——留一交叉验证最常见的坑就是把全体均值带进训练。
   * 得分必须按成分逐个膨胀扣除：t2 = (x − t1p1ᵀ)·w2，直接用 x·w2 会把第二成分算错。 */
  function predictPls(fit, xt) {
    const row = xt.map((v, j) => (v - fit.mu[j]) / fit.sd[j]);
    const out = fit.ymu.slice();
    for (let a = 0; a < fit.model.T.length; a++) {
      const t = dot(row, fit.model.W[a]);
      for (let k = 0; k < out.length; k++) out[k] += t * fit.model.Q[a][k];
      for (let j = 0; j < row.length; j++) row[j] -= t * fit.model.P[a][j];
    }
    return out;
  }

  function fitOpls(Xt, y, params, nOrtho) {
    const { mu, sd } = scaleParams(Xt, params.scale);
    const Xc = centerBy(Xt, mu, sd);
    return { mu, sd, model: opls(Xc, y, nOrtho) };
  }
  function predictOpls(fit, xt) {
    const xc = xt.map((v, j) => (v - fit.mu[j]) / fit.sd[j]);
    return fit.model.predict([xc])[0];
  }

  function q2PlsLoo(Xt, Y, params, nComp) {
    let press = 0;
    for (let i = 0; i < Xt.length; i++) {
      const fit = fitPls(Xt.filter((_, k) => k !== i), Y.filter((_, k) => k !== i), params, nComp);
      const pred = predictPls(fit, Xt[i]);
      for (let k = 0; k < Y[0].length; k++) press += (Y[i][k] - pred[k]) ** 2;
    }
    return 1 - press / (ss(centerCols(Y)) || 1);
  }
  function q2OplsLoo(Xt, y, params, nOrtho) {
    let press = 0;
    for (let i = 0; i < Xt.length; i++) {
      const fit = fitOpls(Xt.filter((_, k) => k !== i), y.filter((_, k) => k !== i), params, nOrtho);
      press += (y[i] - predictOpls(fit, Xt[i])) ** 2;
    }
    const ym = y.reduce((a, b) => a + b, 0) / y.length;
    const sst = y.reduce((a, b) => a + (b - ym) ** 2, 0) || 1;
    return 1 - press / sst;
  }

  function corr(a, b) {
    const n = a.length;
    const ma = a.reduce((s, v) => s + v, 0) / n, mb = b.reduce((s, v) => s + v, 0) / n;
    let sab = 0, sa = 0, sb = 0;
    for (let i = 0; i < n; i++) { sab += (a[i] - ma) * (b[i] - mb); sa += (a[i] - ma) ** 2; sb += (b[i] - mb) ** 2; }
    return sab / (Math.sqrt(sa * sb) || 1);
  }

  /* ============================ 主流程 ============================ */
  function analyze(data, paramsIn) {
    const params = Object.assign({}, DEFAULT_PARAMS, paramsIn || {});
    const { ids, samples, X, groupOf } = data;
    const labels = samples.map((s) => groupOf[s] || 'NA');
    const groups = Array.from(new Set(labels)).sort();
    const n = X.length, p = X[0].length;
    const warn = [];

    // OPLS-DA 只做两组；多组时退回 PLS-DA，并在结果里带出提示
    let method = params.method === 'OPLS-DA' ? 'OPLS-DA' : 'PLS-DA';
    if (method === 'OPLS-DA' && groups.length !== 2) {
      method = 'PLS-DA';
      warn.push('OPLS-DA 仅适用于两组比较，当前 ' + groups.length + ' 组，已自动改用 PLS-DA。');
    }

    const Xt = X.map((row) => row.map((v) => transformValue(v, params.transform)));
    const y1 = labels.map((l) => (l === groups[0] ? 0 : 1));
    const Yd = dummyY(labels, groups);

    const nComp = Math.max(1, Math.min(params.nComp || 2, n - 2, p));
    const nOrtho = Math.max(0, Math.min(params.nOrtho == null ? 1 : params.nOrtho, n - 3));

    // 预处理 + PCA（PCA 用同一套标度，保证与得分图同一空间）
    const sp = scaleParams(Xt, params.scale);
    const Xc = centerBy(Xt, sp.mu, sp.sd);
    const pcaRes = pca(Xc, 3);

    // PLS-DA
    const plsFit = fitPls(Xt, Yd, params, nComp);
    const plsHat = Xt.map((row) => predictPls(plsFit, row));
    const r2yPls = 1 - ss(Yd.map((r, i) => r.map((v, k) => v - plsHat[i][k]))) / (ss(centerCols(Yd)) || 1);
    const q2Pls = q2PlsLoo(Xt, Yd, params, nComp);
    const vip = vipFrom(plsFit.model, p);

    // OPLS-DA
    let oplsFit = null, q2Opls = null;
    if (method === 'OPLS-DA') {
      oplsFit = fitOpls(Xt, y1, params, nOrtho);
      q2Opls = q2OplsLoo(Xt, y1, params, nOrtho);
    }

    const obs = method === 'OPLS-DA'
      ? { r2y: oplsFit.model.r2y, q2: q2Opls }
      : { r2y: r2yPls, q2: q2Pls };

    // 置换检验：统计量口径与所选方法一致
    const statFor = (Xa, ya) => {
      if (method === 'OPLS-DA') {
        const f = fitOpls(Xa, ya, params, nOrtho);
        return { r2y: f.model.r2y, q2: q2OplsLoo(Xa, ya, params, nOrtho) };
      }
      const Yp = ya.map((v) => [v, 1 - v]);
      const f = fitPls(Xa, Yp, params, nComp);
      const hat = Xa.map((row) => predictPls(f, row));
      const r2 = 1 - ss(Yp.map((r, i) => r.map((v, k) => v - hat[i][k]))) / (ss(centerCols(Yp)) || 1);
      return { r2y: r2, q2: q2PlsLoo(Xa, Yp, params, nComp) };
    };

    const rnd = mulberry32(params.permSeed);
    const permR = [], permQ = [], permC = [];
    const idx = Array.from({ length: n }, (_, i) => i);
    for (let b = 0; b < params.nPerm; b++) {
      for (let i = n - 1; i > 0; i--) {
        const j = Math.floor(rnd() * (i + 1));
        const tmp = idx[i]; idx[i] = idx[j]; idx[j] = tmp;
      }
      const yp = idx.map((i) => y1[i]);
      const st = statFor(Xt, yp);
      permR.push(st.r2y); permQ.push(st.q2); permC.push(corr(yp, y1));
    }
    const ge = (arr, v) => arr.filter((x) => x >= v).length;
    const perm = {
      r2y: permR, q2: permQ, corr: permC,
      pR2Y: (ge(permR, obs.r2y) + 1) / (params.nPerm + 1),
      pQ2: (ge(permQ, obs.q2) + 1) / (params.nPerm + 1),
      meanR2Y: permR.reduce((a, b) => a + b, 0) / permR.length,
      meanQ2: permQ.reduce((a, b) => a + b, 0) / permQ.length,
    };

    // 得分：PLS 用 t1/t2；OPLS 用 t_pred/t_ortho
    const plsT = plsFit.model.T;
    const scores = method === 'OPLS-DA'
      ? labels.map((_, i) => [oplsFit.model.tPred[i], (oplsFit.model.tOrtho[0] || [])[i] || 0])
      : labels.map((_, i) => [plsT[0][i], (plsT[1] || plsT[0])[i]]);

    // 每个成分对 X 的解释率（PLS：逐成分；OPLS：正交 + 预测）
    const r2xEach = method === 'OPLS-DA'
      ? [oplsFit.model.r2x]
      : plsFit.model.r2xEach;

    return {
      params, ids, samples, labels, groups, n, p, method, warn,
      pca: { scores: pcaRes.scores, explained: pcaRes.explained, loadings: pcaRes.loadings },
      pls: {
        T: plsT, P: plsFit.model.P, W: plsFit.model.W, Q: plsFit.model.Q,
        r2x: plsFit.model.r2x, r2xEach: plsFit.model.r2xEach, r2y: r2yPls, q2: q2Pls,
        vip, nComp,
      },
      opls: oplsFit ? {
        tPred: oplsFit.model.tPred, tOrtho: oplsFit.model.tOrtho,
        r2x: oplsFit.model.r2x, r2y: oplsFit.model.r2y, q2: q2Opls, nOrtho: oplsFit.model.nOrtho,
      } : null,
      scores, r2xEach,
      perm,
      stats: {
        method,
        r2x: method === 'OPLS-DA' ? oplsFit.model.r2x : plsFit.model.r2x,
        r2y: obs.r2y, q2: obs.q2,
        pR2Y: perm.pR2Y, pQ2: perm.pQ2,
        nComp: method === 'OPLS-DA' ? 1 : nComp,
        nOrtho: method === 'OPLS-DA' ? oplsFit.model.nOrtho : 0,
        conf: params.conf,
      },
      data: { X, ids, samples, labels, groups, params },
    };
  }

  root.PC = {
    analyze, DEFAULT_PARAMS, DEFAULT_STYLE, PALETTE,
    preprocess, pca, plsNipals, opls, vipFrom, fitPls, predictPls, fitOpls, predictOpls,
    q2PlsLoo, q2OplsLoo, mulberry32, corr, scaleParams, centerBy,
  };
})(typeof globalThis !== 'undefined' ? globalThis : this);

/* ================================================================
 *                            出图
 * ================================================================ */
(function (root) {
  const PALETTE = root.PC.PALETTE;
  const DEFAULT_STYLE = root.PC.DEFAULT_STYLE;
  let CLIP_SEQ = 0;
  const CJK = /[\u3400-\u9FFF\uF900-\uFAFF\u3000-\u303F\uFF00-\uFFEF]/;
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function family(f) { return '"' + (f || 'Arial') + '", "Microsoft YaHei", "PingFang SC", sans-serif'; }
  function T(x, y, text, o) {
    o = o || {};
    const tr = o.rotate ? ' transform="rotate(' + o.rotate + ' ' + x + ' ' + y + ')"' : '';
    return '<text x="' + (Math.round(x * 10) / 10) + '" y="' + (Math.round(y * 10) / 10) + '"'
      + ' font-family="' + esc(family(o.font)) + '" font-size="' + o.size + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + ' fill="' + esc(o.fill || '#333') + '"'
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + '>' + esc(text) + '</text>';
  }
  function textW(s, size) {
    let w = 0;
    for (const ch of String(s)) w += CJK.test(ch) ? size : size * 0.56;
    return w;
  }
  function fmtTick(v) {
    const a = Math.abs(v);
    if (a === 0) return '0';
    if (a >= 1e4) return v.toExponential(0).replace('e+', 'e');
    if (a < 0.01) return v.toPrecision(1);
    let s = a >= 100 ? v.toFixed(0) : a >= 10 ? v.toFixed(1) : v.toFixed(2);
    return s.replace(/\.?0+$/, '');
  }
  function niceTicks(min, max, n) {
    n = n || 5;
    if (!isFinite(min) || !isFinite(max) || min === max) { min -= 1; max += 1; }
    const raw = (max - min) / n;
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const k = raw / mag;
    const step = (k >= 7.5 ? 10 : k >= 3.5 ? 5 : k >= 1.5 ? 2 : 1) * mag;
    const lo = Math.floor(min / step) * step, hi = Math.ceil(max / step) * step;
    const ticks = [];
    for (let v = lo; v <= hi + step / 2; v += step) ticks.push({ v: Math.abs(v) < step / 1e6 ? 0 : v, l: fmtTick(v) });
    return { ticks, lo, hi };
  }

  /* 置信椭圆：chi2 用 2 自由度正态近似；hotelling 用小样本 F 分布精确解
   * （n=4 时 F(2,2,0.95)=19，椭圆会大到占满画布——这是统计事实，不是画错了） */
  function ellipseFor(pts, conf, mode) {
    const n = pts.length;
    if (n < 3) return null;
    const mx = pts.reduce((s, p) => s + p[0], 0) / n;
    const my = pts.reduce((s, p) => s + p[1], 0) / n;
    let cxx = 0, cyy = 0, cxy = 0;
    pts.forEach((p) => {
      cxx += (p[0] - mx) ** 2; cyy += (p[1] - my) ** 2; cxy += (p[0] - mx) * (p[1] - my);
    });
    cxx /= n - 1; cyy /= n - 1; cxy /= n - 1;
    const tr = (cxx + cyy) / 2, det = Math.sqrt(Math.max(0, ((cxx - cyy) / 2) ** 2 + cxy * cxy));
    const l1 = Math.max(tr + det, 1e-12), l2 = Math.max(tr - det, 1e-12);
    const angle = 0.5 * Math.atan2(2 * cxy, cxx - cyy) * 180 / Math.PI;
    let k2;
    if (mode === 'sd') {
      k2 = 1;
    } else if (mode === 'hotelling' && n > 3) {
      k2 = (n - 1) / n * (Math.pow(1 - conf, -2 / (n - 2)) - 1);
    } else {
      k2 = -2 * Math.log(1 - conf);
    }
    return { mx, my, rx: Math.sqrt(k2 * l1), ry: Math.sqrt(k2 * l2), angle };
  }

  function groupColor(style, groups, gi) {
    const name = groups[gi];
    if (style.colors && style.colors[name]) return style.colors[name];
    return PALETTE[gi % PALETTE.length];
  }

  /* 共用坐标系：网格 + 轴 + 刻度 + 轴标题 */
  function frame(st, dims, ctx) {
    const { W, H, pad, X, Y, tx, ty, xlab, ylab, node } = ctx;
    const x0 = pad.l, x1 = W - pad.r, y0 = H - pad.b, y1 = pad.t;
    let s = '';
    if (st.grid) {
      ty.ticks.forEach((t) => {
        const y = Y(t.v);
        if (y < y1 - 0.5 || y > y0 + 0.5) return;
        s += '<line x1="' + x0 + '" y1="' + y + '" x2="' + x1 + '" y2="' + y + '" stroke="#EDF1F7" stroke-width="1"></line>';
      });
      tx.ticks.forEach((t) => {
        const x = X(t.v);
        if (x < x0 - 0.5 || x > x1 + 0.5) return;
        s += '<line x1="' + x + '" y1="' + y1 + '" x2="' + x + '" y2="' + y0 + '" stroke="#EDF1F7" stroke-width="1"></line>';
      });
    }
    s += '<rect x="' + x0 + '" y="' + y1 + '" width="' + (x1 - x0) + '" height="' + (y0 - y1)
      + '" fill="none" stroke="#9AA3B2" stroke-width="1.4"></rect>';
    ty.ticks.forEach((t) => {
      const y = Y(t.v);
      if (y < y1 - 0.5 || y > y0 + 0.5) return;
      s += '<line x1="' + x0 + '" y1="' + y + '" x2="' + (x0 - 5) + '" y2="' + y + '" stroke="#9AA3B2" stroke-width="1.3"></line>'
        + T(x0 - 9, y + st.tickSize * 0.36, t.l, { anchor: 'end', size: st.tickSize, fill: '#4A5262', font: st.font });
    });
    tx.ticks.forEach((t) => {
      const x = X(t.v);
      if (x < x0 - 0.5 || x > x1 + 0.5) return;
      s += '<line x1="' + x + '" y1="' + y0 + '" x2="' + x + '" y2="' + (y0 + 5) + '" stroke="#9AA3B2" stroke-width="1.3"></line>'
        + T(x, y0 + st.tickSize + 9, t.l, { anchor: 'middle', size: st.tickSize, fill: '#4A5262', font: st.font });
    });
    s += T((x0 + x1) / 2, y0 + st.tickSize * 2.4 + 12, xlab, { anchor: 'middle', size: st.axisSize, fill: '#26303F', font: st.font })
      + T(x0 - st.tickSize * 3.4, (y0 + y1) / 2, ylab, { anchor: 'middle', size: st.axisSize, fill: '#26303F', font: st.font, rotate: -90 });
    return s;
  }

  function legendGroups(st, groups, x, y, counts) {
    let s = '';
    groups.forEach((g, i) => {
      const yy = y + i * st.legSize * 1.7;
      s += '<circle cx="' + x + '" cy="' + (yy - st.legSize * 0.32) + '" r="' + (st.legSize * 0.42) + '" fill="'
        + groupColor(st, groups, i) + '"></circle>'
        + T(x + st.legSize * 1.1, yy, g + (counts ? '  n=' + counts[i] : ''), { size: st.legSize, fill: '#3A4252', font: st.font });
    });
    return s;
  }

  function wrap(st, inner) {
    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + st.width + '" height="' + st.height
      + '" viewBox="0 0 ' + st.width + ' ' + st.height + '" font-family="' + esc(family(st.font)) + '">'
      + '<rect width="' + st.width + '" height="' + st.height + '" fill="#FFFFFF"></rect>' + inner + '</svg>';
  }

  /* 得分图通用绘制（PCA 与 PLS/OPLS 共用） */
  function scoreFigure(ana, st, cfg) {
    const W = Math.round(st.width), H = Math.round(st.height);
    const pad = { l: Math.round(W * 0.115), r: Math.round(W * 0.155), t: Math.round(H * 0.09), b: Math.round(H * 0.13) };
    const pts = cfg.scores;
    const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);
    const spanX = (Math.max.apply(null, xs) - Math.min.apply(null, xs)) || 1;
    const spanY = (Math.max.apply(null, ys) - Math.min.apply(null, ys)) || 1;
    const tx = niceTicks(Math.min.apply(null, xs) - spanX * 0.12, Math.max.apply(null, xs) + spanX * 0.12, 5);
    const ty = niceTicks(Math.min.apply(null, ys) - spanY * 0.12, Math.max.apply(null, ys) + spanY * 0.12, 4);
    const x0 = pad.l, x1 = W - pad.r, y0 = H - pad.b, y1 = pad.t;
    const X = (v) => x0 + (v - tx.lo) / (tx.hi - tx.lo || 1) * (x1 - x0);
    const Y = (v) => y0 - (v - ty.lo) / (ty.hi - ty.lo || 1) * (y0 - y1);

    const clipId = 'clip' + (++CLIP_SEQ);
    let s = '<defs><clipPath id="' + clipId + '"><rect x="' + x0 + '" y="' + y1 + '" width="' + (x1 - x0)
      + '" height="' + (y0 - y1) + '"></rect></clipPath></defs>';
    s += frame(st, null, { W, H, pad, X, Y, tx, ty, xlab: cfg.xlab, ylab: cfg.ylab });
    s += '<g clip-path="url(#' + clipId + ')">';
    // 零线
    if (0 >= tx.lo && 0 <= tx.hi) {
      s += '<line x1="' + X(0) + '" y1="' + y1 + '" x2="' + X(0) + '" y2="' + y0 + '" stroke="#C8CEDA" stroke-width="1" stroke-dasharray="5 4"></line>';
    }
    if (0 >= ty.lo && 0 <= ty.hi) {
      s += '<line x1="' + x0 + '" y1="' + Y(0) + '" x2="' + x1 + '" y2="' + Y(0) + '" stroke="#C8CEDA" stroke-width="1" stroke-dasharray="5 4"></line>';
    }

    // 椭圆（先画，压在点下面）
    if (st.ellipse) {
      ana.groups.forEach((g, gi) => {
        const idx = ana.labels.map((l, i) => (l === g ? i : -1)).filter((i) => i >= 0);
        const gp = idx.map((i) => pts[i]);
        const el = ellipseFor(gp, ana.params.conf, st.ellipseMode);
        if (!el) return;
        s += '<ellipse cx="' + X(el.mx).toFixed(1) + '" cy="' + Y(el.my).toFixed(1)
          + '" rx="' + Math.max(2, el.rx / (tx.hi - tx.lo) * (x1 - x0)).toFixed(1)
          + '" ry="' + Math.max(2, el.ry / (ty.hi - ty.lo) * (y0 - y1)).toFixed(1)
          + '" transform="rotate(' + (-el.angle).toFixed(2) + ' ' + X(el.mx).toFixed(1) + ' ' + Y(el.my).toFixed(1) + ')"'
          + ' fill="none" stroke="' + groupColor(st, ana.groups, gi) + '" stroke-width="' + st.ellipseWidth + '"></ellipse>';
      });
    }

    // 点
    const boxes = [];
    ana.labels.forEach((g, i) => {
      const gi = ana.groups.indexOf(g);
      const cx = X(pts[i][0]), cy = Y(pts[i][1]);
      s += '<circle cx="' + cx.toFixed(1) + '" cy="' + cy.toFixed(1) + '" r="' + st.pointSize
        + '" fill="' + groupColor(st, ana.groups, gi) + '" fill-opacity="' + st.pointAlpha + '"><title>'
        + esc(ana.samples[i] + '（' + g + '）  t1=' + pts[i][0].toFixed(2) + '  t2=' + pts[i][1].toFixed(2))
        + '</title></circle>';
      if (st.showLabels) {
        const lbl = ana.samples[i];
        const w = textW(lbl, st.labelSize) + 4, h = st.labelSize + 3;
        const cands = [
          [cx + st.pointSize + 4, cy - h * 0.5], [cx + st.pointSize + 4, cy + h * 1.15],
          [cx - st.pointSize - 4 - w, cy - h * 0.5], [cx - st.pointSize - 4 - w, cy + h * 1.15],
          [cx - w / 2, cy - st.pointSize - h * 1.2], [cx - w / 2, cy + st.pointSize + h * 0.25],
        ];
        let placed = null;
        for (const c of cands) {
          const box = { x: c[0], y: c[1], w, h };
          if (box.x < x0 || box.x + box.w > x1 || box.y < y1 || box.y + box.h > y0) continue;
          const hit = boxes.some((b) => !(box.x + box.w < b.x || box.x > b.x + b.w || box.y + box.h < b.y || box.y > b.y + b.h));
          if (!hit) { boxes.push(box); placed = box; break; }
        }
        if (placed) s += T(placed.x + 2, placed.y + h * 0.8, lbl, { size: st.labelSize, fill: '#3A4252', font: st.font });
      }
    });

    s += '</g>';
    // 标题与图例
    if (st.title) s += T(W / 2, Math.max(st.titleSize + 6, pad.t * 0.55), st.title, {
      anchor: 'middle', size: st.titleSize, weight: 600, fill: '#1C2230', font: st.font,
    });
    const counts = ana.groups.map((g) => ana.labels.filter((l) => l === g).length);
    s += legendGroups(st, ana.groups, x1 + st.legSize * 1.2, y1 + st.legSize * 1.6, counts);
    return wrap(st, s);
  }

  /* 图 1：PCA */
  function figPCA(ana, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const e = ana.pca.explained;
    return scoreFigure(ana, st, {
      scores: ana.pca.scores.map((r) => [r[0], r[1]]),
      xlab: 'PC1 (' + (e[0] * 100).toFixed(1) + '%)',
      ylab: 'PC2 (' + ((e[1] || 0) * 100).toFixed(1) + '%)',
    });
  }

  /* 图 2：(O)PLS-DA 得分图 */
  function figScore(ana, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const isOpls = ana.method === 'OPLS-DA';
    const pct = (v) => (v * 100).toFixed(1) + '%';
    return scoreFigure(ana, st, {
      scores: ana.scores,
      xlab: isOpls ? 'Tp（预测得分）' : 't[1] (' + pct(ana.r2xEach[0] || 0) + ')',
      ylab: isOpls ? 'To（正交得分）' : 't[2] (' + pct(ana.r2xEach[1] || 0) + ')',
    });
  }

  /* 图 3：置换检验 */
  function figPerm(ana, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.round(st.width), H = Math.round(st.height);
    const pad = { l: Math.round(W * 0.105), r: Math.round(W * 0.245), t: Math.round(H * 0.10), b: Math.round(H * 0.17) };
    const pm = ana.perm;
    const xvals = pm.corr.concat([1]);
    const yvals = pm.r2y.concat(pm.q2, [ana.stats.r2y, ana.stats.q2]);
    const tx = niceTicks(Math.min(-1, Math.min.apply(null, xvals)), 1, 5);
    const ty = niceTicks(Math.min.apply(null, yvals), 1, 5);
    const x0 = pad.l, x1 = W - pad.r, y0 = H - pad.b, y1 = pad.t;
    const X = (v) => x0 + (v - tx.lo) / (tx.hi - tx.lo || 1) * (x1 - x0);
    const Y = (v) => y0 - (v - ty.lo) / (ty.hi - ty.lo || 1) * (y0 - y1);

    let s = frame(st, null, { W, H, pad, X, Y, tx, ty, xlab: '相似度 corr(Y, Y_perm)', ylab: 'R2Y / Q2' });

    const reg = (xs, ys) => {
      const n = xs.length;
      const mx = xs.reduce((a, b) => a + b, 0) / n, my = ys.reduce((a, b) => a + b, 0) / n;
      let sxy = 0, sxx = 0;
      for (let i = 0; i < n; i++) { sxy += (xs[i] - mx) * (ys[i] - my); sxx += (xs[i] - mx) ** 2; }
      const b = sxy / (sxx || 1);
      return { b, a: my - b * mx };
    };

    // 置换点：corr 只有几个离散取值，加±2% 横向抖动才看得出密度
    const jit = (i) => (X(0.02) - X(0)) * (((i * 0.6180339887) % 1) - 0.5) * 2;
    pm.corr.forEach((c, i) => {
      const cx = X(c) + jit(i);
      s += '<circle cx="' + cx.toFixed(1) + '" cy="' + Y(pm.r2y[i]).toFixed(1) + '" r="' + (st.pointSize * 0.5).toFixed(1)
        + '" fill="' + st.colorR2 + '" fill-opacity="0.55"></circle>'
        + '<circle cx="' + (cx + 1.5).toFixed(1) + '" cy="' + Y(pm.q2[i]).toFixed(1) + '" r="' + (st.pointSize * 0.42).toFixed(1)
        + '" fill="' + st.colorQ2 + '" fill-opacity="0.45"></circle>';
    });

    // 回归线
    const fitR = reg(pm.corr, pm.r2y), fitQ = reg(pm.corr, pm.q2);
    const line = (f, color) => '<line x1="' + X(tx.lo) + '" y1="' + Y(f.a + f.b * tx.lo) + '" x2="' + X(1) + '" y2="' + Y(f.a + f.b)
      + '" stroke="' + color + '" stroke-width="1.6"></line>';
    s += line(fitR, st.colorR2) + line(fitQ, st.colorQ2);

    // 实测值横线
    const dash = ' stroke-dasharray="6 4" stroke-width="1.4"';
    s += '<line x1="' + x0 + '" y1="' + Y(ana.stats.r2y) + '" x2="' + X(1) + '" y2="' + Y(ana.stats.r2y) + '" stroke="' + st.colorR2 + '"' + dash + '></line>'
      + '<line x1="' + x0 + '" y1="' + Y(ana.stats.q2) + '" x2="' + X(1) + '" y2="' + Y(ana.stats.q2) + '" stroke="' + st.colorQ2 + '"' + dash + '></line>';

    // 实测值标记（菱形）
    const dia = (v, color) => '<path d="M' + X(1) + ',' + (Y(v) - 5) + ' L' + (X(1) + 5) + ',' + Y(v)
      + ' L' + X(1) + ',' + (Y(v) + 5) + ' L' + (X(1) - 5) + ',' + Y(v) + ' Z" fill="' + color + '"></path>';
    s += dia(ana.stats.r2y, st.colorR2) + dia(ana.stats.q2, st.colorQ2);

    // 文字标注
    s += T(X(1) + 8, Y(ana.stats.r2y) + 4, 'R2Y=' + ana.stats.r2y.toFixed(3) + '  p=' + ana.stats.pR2Y.toFixed(3),
      { size: st.labelSize, fill: st.colorR2, font: st.font })
      + T(X(1) + 8, Y(ana.stats.q2) + 4, 'Q2=' + ana.stats.q2.toFixed(3) + '  p=' + ana.stats.pQ2.toFixed(3),
        { size: st.labelSize, fill: st.colorQ2, font: st.font });

    if (st.title) s += T(W / 2, Math.max(st.titleSize + 6, pad.t * 0.5), st.title, {
      anchor: 'middle', size: st.titleSize, weight: 600, fill: '#1C2230', font: st.font,
    });

    // 图例：放在横轴标题下方，避免压住实测值虚线与注释
    const lx = x0, ly = y0 + st.tickSize * 2.4 + 12 + st.legSize * 1.9;
    const wR = textW('R2Y（200 次置换）', st.legSize);
    s += '<circle cx="' + (lx + 4) + '" cy="' + (ly - 4) + '" r="4" fill="' + st.colorR2 + '"></circle>'
      + T(lx + 14, ly, 'R2Y（' + pm.r2y.length + ' 次置换）', { size: st.legSize, fill: '#3A4252', font: st.font })
      + '<circle cx="' + (lx + 14 + wR + 26) + '" cy="' + (ly - 4) + '" r="4" fill="' + st.colorQ2 + '"></circle>'
      + T(lx + 24 + wR + 26, ly, 'Q2', { size: st.legSize, fill: '#3A4252', font: st.font });
    return wrap(st, s);
  }

  root.PCRender = { figPCA, figScore, figPerm, DEFAULT_STYLE };
})(typeof globalThis !== 'undefined' ? globalThis : this);
