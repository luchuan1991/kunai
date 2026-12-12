/* LASSO 内核：系数路径 + 交叉验证（浏览器里跑，数据不出本机）
 *
 * 为什么自己写坐标下降，而不是调现成库
 * ----------------------------------
 * 这张卡片只做一件事：给定 X、y，画出「λ 从大到小扫一遍，系数怎么进模型」和
 * 「每折交叉验证的偏差怎么变」。glmnet 的算法本身不复杂（加权最小二乘 + 软阈值），
 * 实现一遍反而比引入一个几十 MB 的 R/WASM 运行时更可控，也能保证数值口径写清楚。
 *
 * 口径与 glmnet 对齐的地方
 * ----------------------
 * - X 先标准化（glmnet 默认 standardize=TRUE），系数最后换算回原始尺度；
 * - λ 序列从 λ_max = max_j |x_j'(y−ȳ)|/n 开始按对数等距往下扫（nlambda=100）；
 * - logistic 损失用 IRLS 的二阶近似做坐标下降，软阈值 S(r,λ) 收缩；
 * - CV 误差是 binomial deviance 的均值，se = sd/√K；
 * - λ.1se：在 cvm ≤ cvm[min] + se[min] 的范围内取最大的 λ（模型最简单那一端）。
 *
 * 已知与 glmnet 的差异（写进说明页，免得被当成 bug）
 * ------------------------------------------------
 * - 没有实现「λ 依赖的上界截断」与强规则（strong rule）加速，大数据时会慢一些；
 * - 交叉验证的分折方式是按结局分层的 K 折，glmnet 默认是随机分折（都能用，前者更稳）。
 */
(function (root) {
  'use strict';

  const NA_RE = /^(na|n\/a|null|nan|none|\.|-|—|\/)$/i;

  function toNum(v) {
    if (v == null) return NaN;
    if (typeof v === 'number') return isFinite(v) ? v : NaN;
    const s = String(v).trim();
    if (!s || NA_RE.test(s)) return NaN;
    const x = Number(s.replace(/,/g, ''));
    return isFinite(x) ? x : NaN;
  }

  function mulberry32(a) {
    let s = a >>> 0;
    return function () {
      s = (s + 0x6D2B79F5) >>> 0;
      let t = s;
      t = Math.imul(t ^ (t >>> 15), t | 1);
      t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  /* ============================ 解析 ============================ */
  /* 首列样本 ID（只用于展示，不参与建模），第二列结局，其余列特征。
   * 结局可写成 group1/group2 或 0/1；取"出现顺序里第二个水平"为正类，
   * 与 glmnet 把 factor 第二水平当正类的行为一致。 */
  function parse(rows) {
    if (!rows || rows.length < 12) throw new Error('至少要有表头 + 11 行样本');
    const head = rows[0].map((v) => String(v == null ? '' : v).trim());
    const body = rows.slice(1).filter((r) => r && r.some((v) => String(v == null ? '' : v).trim() !== ''));
    if (body.length < 10) throw new Error('有效样本太少（' + body.length + ' 行）');

    const yRaw = body.map((r) => r[1]);
    const lv = [];
    const seen = Object.create(null);
    for (const v of yRaw) {
      const s = String(v == null ? '' : v).trim();
      if (!s) continue;
      if (seen[s] == null) { seen[s] = lv.length; lv.push(s); }
    }
    if (lv.length !== 2) {
      throw new Error('结局列需要有 2 个水平（二分类），当前是 ' + lv.length + ' 个：'
        + lv.slice(0, 6).join(' / '));
    }
    const posIdx = 1;   // 第二水平为正类
    const posLabel = lv[posIdx];

    const p = head.length - 2;
    if (p < 2) throw new Error('第二列之后至少要有 2 个特征列');
    if (p > 60) throw new Error('特征有 ' + p + ' 列，超过 60 列，先做特征筛选');

    const n = body.length;
    const y = new Float64Array(n);
    const cols = [];
    const names = head.slice(2);
    const ids = body.map((r) => String(r[0] == null ? '' : r[0]).trim());
    const imputed = [];
    let badY = 0;
    const keep = [];

    for (let i = 0; i < body.length; i++) {
      const s = String(body[i][1] == null ? '' : body[i][1]).trim();
      if (seen[s] == null) { badY++; continue; }
      y[keep.length] = seen[s] === posIdx ? 1 : 0;
      keep.push(i);
    }
    if (keep.length < 10) throw new Error('结局列缺失太多，只剩 ' + keep.length + ' 行可用');

    for (let j = 0; j < p; j++) {
      const tmp = new Float64Array(keep.length);
      let miss = 0, numeric = 0, nonEmpty = 0;
      for (let a = 0; a < keep.length; a++) {
        const raw = body[keep[a]][j + 2];
        const s = String(raw == null ? '' : raw).trim();
        if (!s) { miss++; tmp[a] = NaN; continue; }
        nonEmpty++;
        const v = toNum(raw);
        if (isFinite(v)) { numeric++; tmp[a] = v; } else tmp[a] = NaN;
      }
      if (nonEmpty === 0 || numeric / Math.max(1, nonEmpty) < 0.95) {
        throw new Error('特征「' + names[j] + '」不是数值列。LASSO 需要连续或 0/1 编码的自变量，'
          + '字母分组请先转成哑变量。');
      }
      const ok = Array.from(tmp).filter((v) => isFinite(v)).sort((a, b) => a - b);
      const med = ok.length ? ok[Math.floor(ok.length / 2)] : 0;
      const arr = new Float64Array(keep.length);
      for (let a = 0; a < keep.length; a++) arr[a] = isFinite(tmp[a]) ? tmp[a] : med;
      if (miss) imputed.push(names[j] + '（中位数补 ' + miss + ' 个）');
      cols.push(arr);
    }

    const keepIds = keep.map((i) => ids[i]);
    const yk = Array.from(y).reduce((s, v) => s + v, 0);

    return {
      n: keep.length, p, names, cols, y, ids: keepIds,
      levels: lv, posLabel, negLabel: lv[1 - posIdx],
      nPos: yk, nNeg: keep.length - yk,
      dropped: badY, imputed,
    };
  }

  /* ============================ 标准化 ============================ */
  function standardize(cols, n) {
    const p = cols.length;
    const z = [];
    const mu = new Float64Array(p);
    const sd = new Float64Array(p);
    for (let j = 0; j < p; j++) {
      const c = cols[j];
      let s = 0;
      for (let i = 0; i < n; i++) s += c[i];
      const m = s / n;
      let v = 0;
      for (let i = 0; i < n; i++) v += (c[i] - m) * (c[i] - m);
      const sdev = Math.sqrt(v / n) || 1;
      mu[j] = m; sd[j] = sdev;
      const out = new Float64Array(n);
      for (let i = 0; i < n; i++) out[i] = (c[i] - m) / sdev;
      z.push(out);
    }
    return { z, mu, sd };
  }

  function soft(a, lam) {
    if (a > lam) return a - lam;
    if (a < -lam) return a + lam;
    return 0;
  }

  /* ============================ 路径 ============================ */
  function lambdaSequence(Xz, y, n, nlambda) {
    let ybar = 0;
    for (let i = 0; i < n; i++) ybar += y[i];
    ybar /= n;
    let maxG = 0;
    for (let j = 0; j < Xz.length; j++) {
      let g = 0;
      const xj = Xz[j];
      for (let i = 0; i < n; i++) g += xj[i] * (y[i] - ybar);
      maxG = Math.max(maxG, Math.abs(g) / n);
    }
    if (!(maxG > 0)) throw new Error('所有特征与结局都无关（λ_max = 0），无法拟合');
    /* glmnet：n > p 时 λ_min = 1e-4·λ_max，否则 1e-2。小样本时用 1e-3 折中，
     * 免得路径末端全是饱和的大系数、把横轴压扁。 */
    const ratio = n > Xz.length * 2 ? 1e-3 : 1e-2;
    const out = [];
    const lmax = Math.log(maxG), lmin = Math.log(maxG * ratio);
    for (let k = 0; k < nlambda; k++) {
      out.push(Math.exp(lmax + (lmin - lmax) * (k / (nlambda - 1))));
    }
    return out;
  }

  function sigmoid(v) {
    const c = Math.max(-35, Math.min(35, v));
    return 1 / (1 + Math.exp(-c));
  }

  /* 坐标下降：外层用 IRLS 的二阶近似重建 (w, z)，内层对每个 j 做软阈值。
   * 每一步更新后同步把 η 增量推进去，这样下一次内层不必重算 η。 */
  function fitPath(Xz, y, lambdas, opt) {
    const n = y.length, p = Xz.length;
    const maxit = (opt && opt.maxit) || 40;
    const thresh = (opt && opt.thresh) || 1e-5;
    let ybar = 0;
    for (let i = 0; i < n; i++) ybar += y[i];
    ybar /= n;

    const beta = [], a0 = [], df = [];
    const b = new Float64Array(p);
    let b0 = Math.log(Math.max(1e-6, ybar) / Math.max(1e-6, 1 - ybar));

    for (let L = 0; L < lambdas.length; L++) {
      const lam = lambdas[L];
      const eta = new Float64Array(n).fill(b0);
      for (let j = 0; j < p; j++) {
        if (!b[j]) continue;
        const xj = Xz[j];
        for (let i = 0; i < n; i++) eta[i] += xj[i] * b[j];
      }
      const w = new Float64Array(n), z = new Float64Array(n);
      let converged = false;

      for (let it = 0; it < maxit && !converged; it++) {
        for (let i = 0; i < n; i++) {
          const pi = sigmoid(eta[i]);
          const wi = Math.max(1e-5, pi * (1 - pi));
          w[i] = wi;
          z[i] = eta[i] + (y[i] - pi) / wi;
        }
        let maxD = 0;

        // 截距（加权均值）
        let num = 0, den = 0;
        for (let i = 0; i < n; i++) { num += w[i] * (z[i] - eta[i] + b0); den += w[i]; }
        const nb0 = den > 0 ? num / den : b0;
        const d0 = nb0 - b0;
        b0 = nb0;
        if (d0) for (let i = 0; i < n; i++) eta[i] += d0;
        maxD = Math.max(maxD, Math.abs(d0));

        for (let j = 0; j < p; j++) {
          const xj = Xz[j];
          let r = 0, dd = 0;
          for (let i = 0; i < n; i++) {
            r += w[i] * xj[i] * (z[i] - eta[i]);
            dd += w[i] * xj[i] * xj[i];
          }
          if (dd < 1e-12) continue;
          const nb = soft(r + b[j] * dd, lam * n) / dd;
          const d = nb - b[j];
          if (d !== 0) {
            for (let i = 0; i < n; i++) eta[i] += d * xj[i];
            b[j] = nb;
            if (Math.abs(d) > maxD) maxD = Math.abs(d);
          }
        }
        if (maxD < thresh) converged = true;
      }

      beta.push(Float64Array.from(b));
      a0.push(b0);
      let cnt = 0;
      for (let j = 0; j < p; j++) if (Math.abs(b[j]) > 1e-8) cnt++;
      df.push(cnt);
    }
    return { beta, a0, df, lambdas };
  }

  /* ============================ 交叉验证 ============================ */
  function devianceBin(y, eta, idx) {
    let d = 0;
    const m = idx ? idx.length : y.length;
    for (let a = 0; a < m; a++) {
      const i = idx ? idx[a] : a;
      const p = Math.min(1 - 1e-9, Math.max(1e-9, sigmoid(eta[i])));
      d += -2 * (y[i] * Math.log(p) + (1 - y[i]) * Math.log(1 - p));
    }
    return d / m;
  }

  function foldsOf(y, K, seed) {
    const n = y.length;
    const rnd = mulberry32(seed || 1);
    const byCls = { 0: [], 1: [] };
    for (let i = 0; i < n; i++) byCls[y[i] > 0.5 ? 1 : 0].push(i);
    const fold = new Int32Array(n).fill(-1);
    [0, 1].forEach((k) => {
      const a = byCls[k].slice();
      for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(rnd() * (i + 1)); const t = a[i]; a[i] = a[j]; a[j] = t; }
      a.forEach((v, i) => { fold[v] = i % K; });
    });
    for (let i = 0; i < n; i++) if (fold[i] < 0) fold[i] = i % K;
    return fold;
  }

  /* 每折用同一组 λ 跑整条路径，在留出折上算 deviance。
   * 注意：标准化参数用全量数据算（glmnet 也这样），只把拟合限制在训练折上。 */
  function crossValidate(data, lambdas, K, seed, onTick) {
    const n = data.n;
    const { z } = standardize(data.cols, n);
    const fold = foldsOf(data.y, K, seed);
    const D = [];
    for (let k = 0; k < K; k++) {
      const tr = [], te = [];
      for (let i = 0; i < n; i++) (fold[i] === k ? te : tr).push(i);
      if (!tr.length || !te.length) continue;
      const trY = new Float64Array(tr.length);
      for (let a = 0; a < tr.length; a++) trY[a] = data.y[tr[a]];
      const trX = z.map((c) => {
        const out = new Float64Array(tr.length);
        for (let a = 0; a < tr.length; a++) out[a] = c[tr[a]];
        return out;
      });
      const fit = fitPath(trX, trY, lambdas, { maxit: 30, thresh: 1e-5 });
      const row = new Float64Array(lambdas.length);
      for (let L = 0; L < lambdas.length; L++) {
        const etaAll = new Float64Array(n);
        for (const i of te) {
          let e = fit.a0[L];
          for (let j = 0; j < data.p; j++) e += z[j][i] * fit.beta[L][j];
          etaAll[i] = e;
        }
        row[L] = devianceBin(data.y, etaAll, te);
      }
      D.push(row);
      if (onTick) onTick(k + 1, K);
    }

    const nl = lambdas.length;
    const cvm = new Float64Array(nl);
    const cvsd = new Float64Array(nl);
    for (let L = 0; L < nl; L++) {
      let s = 0, s2 = 0, c = 0;
      for (const row of D) { s += row[L]; s2 += row[L] * row[L]; c++; }
      const m = s / c;
      cvm[L] = m;
      cvsd[L] = Math.sqrt(Math.max(0, (s2 / c - m * m) * c / Math.max(1, c - 1))) / Math.sqrt(c);
    }

    let iMin = 0;
    for (let L = 0; L < nl; L++) if (cvm[L] < cvm[iMin]) iMin = L;
    const thresh = cvm[iMin] + cvsd[iMin];
    let i1se = iMin;
    for (let L = 0; L < nl; L++) if (cvm[L] <= thresh) { i1se = L; break; }

    return {
      K: D.length, D, cvm, cvsd, iMin, i1se,
      up: Array.from(cvm).map((v, L) => v + cvsd[L]),
      lo: Array.from(cvm).map((v, L) => v - cvsd[L]),
    };
  }

  /* ============================ 全量拟合与系数换算 ============================ */
  function fitFull(data, nlambda) {
    const n = data.n;
    const sc = standardize(data.cols, n);
    const lambdas = lambdaSequence(sc.z, data.y, n, nlambda || 100);
    const path = fitPath(sc.z, data.y, lambdas, {});
    path.scale = sc;
    path.n = n;
    path.p = data.p;
    /* 截断：df 一旦达到特征总数，再往小 λ 走只是把所有系数一起放大，
     * 横轴会被拉长一倍、左半边全是平线。留 10 个点位让末端有个过渡。 */
    let iFull = -1;
    for (let i = 0; i < path.df.length; i++) {
      if (path.df[i] >= path.p) { iFull = i; break; }
    }
    if (iFull > 0) {
      const cut = Math.min(path.df.length, iFull + 10);
      if (cut < path.df.length) {
        path.lambdas = path.lambdas.slice(0, cut);
        path.beta = path.beta.slice(0, cut);
        path.a0 = path.a0.slice(0, cut);
        path.df = path.df.slice(0, cut);
        path.trimmed = true;
      }
    }
    return path;
  }

  /* 标准化尺度的系数 → 原始尺度的系数（glmnet 的 coef.glmnet 行为） */
  function coefAt(path, L) {
    const { mu, sd } = path.scale;
    const b = [];
    let a0 = path.a0[L];
    for (let j = 0; j < path.p; j++) {
      const raw = path.beta[L][j] / sd[j];
      b.push(raw);
      a0 -= raw * mu[j];
    }
    return { intercept: a0, beta: b };
  }

  function predictAt(path, data, L) {
    const c = coefAt(path, L);
    const out = new Float64Array(data.n);
    for (let i = 0; i < data.n; i++) {
      let e = c.intercept;
      for (let j = 0; j < data.p; j++) e += c.beta[j] * data.cols[j][i];
      out[i] = sigmoid(e);
    }
    return out;
  }

  function tableOf(path, data, cv) {
    const a = coefAt(path, cv.iMin);
    const b = coefAt(path, cv.i1se);
    const rows = [{ name: '(Intercept)', min: a.intercept, se: b.intercept }];
    for (let j = 0; j < data.p; j++) {
      if (Math.abs(a.beta[j]) < 1e-10 && Math.abs(b.beta[j]) < 1e-10) continue;
      rows.push({ name: data.names[j], min: a.beta[j], se: b.beta[j] });
    }
    return rows;
  }

  function csvOf(path, data, cv) {
    const rows = tableOf(path, data, cv);
    const lines = ['feature,coef_lambda_min,coef_lambda_1se,selected_min,selected_1se'];
    rows.forEach((r) => {
      const isInt = r.name === '(Intercept)';
      lines.push([r.name, r.min.toFixed(6), r.se.toFixed(6),
        isInt ? 'intercept' : (Math.abs(r.min) > 1e-8 ? 'yes' : 'no'),
        isInt ? 'intercept' : (Math.abs(r.se) > 1e-8 ? 'yes' : 'no')].join(','));
    });
    lines.push('');
    lines.push('lambda_min,' + path.lambdas[cv.iMin].toFixed(8));
    lines.push('lambda_1se,' + path.lambdas[cv.i1se].toFixed(8));
    lines.push('df_lambda_min,' + path.df[cv.iMin]);
    lines.push('df_lambda_1se,' + path.df[cv.i1se]);
    lines.push('cvm_min,' + cv.cvm[cv.iMin].toFixed(6));
    lines.push('cvm_1se,' + cv.cvm[cv.i1se].toFixed(6));
    return lines.join('\n');
  }

  root.LASSO = {
    parse, standardize, fitPath, fitFull, lambdaSequence,
    crossValidate, coefAt, predictAt, tableOf, csvOf,
    devianceBin, sigmoid, soft, mulberry32,
  };
})(typeof globalThis !== 'undefined' ? globalThis : this);
