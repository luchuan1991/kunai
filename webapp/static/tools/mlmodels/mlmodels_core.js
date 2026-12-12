/* 机器学习模型筛选内核：七种分类器 + 分层重采样 + ROC
 *
 * 为什么七种都自己写
 * ----------------
 * 这张卡片的价值不在"某个模型有多强"，而在"同一批特征、同一套重采样下，
 * 七种模型的 ROC 摆在一起谁更能分开两组"。要做到这一点，预处理、分折、
 * 阈值、指标口径必须完全一致；调外部库反而更难保证这一点（每个库的默认
 * 标准化、正则、随机种子都不同）。
 *
 * 统一口径
 * -------
 * - 特征按训练折的均值/标准差标准化（不用全体数据的统计量，否则泄漏）；
 * - 重采样 = 分层 K 折，K 由用户指定（默认 10）；每折的折外概率拼起来算一条 ROC；
 * - 敏感度/特异度用 Youden 指数（敏感度+特异度−1 最大）处的阈值报告，
 *   同时给 0.5 阈值下的准确率，两个口径都写清楚；
 * - AUC 用梯形积分，ROC 点含 (0,0) 与 (1,1) 两个端点。
 *
 * 数据形态
 * ------
 * 表一是「特征 × 样本」的宽表（首列特征名、首行样本名），表二是「样本 / 分组」。
 * 这是代谢组/蛋白组报告的常见形态，与建模用的「样本 × 特征」正好转置。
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
  /* 表一：首行 = ['', 样本1, 样本2, ...]，首列 = 特征名
   * 表二：两列，样本名 / 分组；分组必须正好两组 */
  function parse(rowsA, rowsB) {
    if (!rowsA || rowsA.length < 4) throw new Error('数据一至少要有表头 + 3 个特征');
    const head = rowsA[0].map((v) => String(v == null ? '' : v).trim());
    const samples = head.slice(1).filter((s) => s);
    if (samples.length < 8) throw new Error('数据一只有 ' + samples.length + ' 个样本，太少');

    const featNames = [];
    const featVals = [];
    const imputed = [];
    for (let r = 1; r < rowsA.length; r++) {
      const row = rowsA[r] || [];
      const name = String(row[0] == null ? '' : row[0]).trim();
      if (!name) continue;
      const vals = new Float64Array(samples.length);
      let miss = 0, numeric = 0, nonEmpty = 0;
      for (let c = 0; c < samples.length; c++) {
        const raw = row[c + 1];
        const s = String(raw == null ? '' : raw).trim();
        if (!s) { miss++; vals[c] = NaN; continue; }
        nonEmpty++;
        const v = toNum(raw);
        if (isFinite(v)) { numeric++; vals[c] = v; } else vals[c] = NaN;
      }
      if (nonEmpty === 0) continue;
      if (numeric / nonEmpty < 0.95) {
        throw new Error('特征「' + name + '」不是数值列（' + (nonEmpty - numeric) + ' 个非数字值）。'
          + '模型筛选需要全数值矩阵。');
      }
      const ok = Array.from(vals).filter((v) => isFinite(v)).sort((a, b) => a - b);
      const med = ok.length ? ok[Math.floor(ok.length / 2)] : 0;
      for (let c = 0; c < samples.length; c++) if (!isFinite(vals[c])) vals[c] = med;
      if (miss) imputed.push(name + '（中位数补 ' + miss + ' 个）');
      featNames.push(name);
      featVals.push(vals);
    }
    if (featNames.length < 3) throw new Error('数据一里能用的特征不足 3 个');

    // ---- 分组 ----
    if (!rowsB || rowsB.length < 3) throw new Error('数据二（分组表）至少要有表头 + 2 行');
    const bh = rowsB[0].map((v) => String(v == null ? '' : v).trim().toLowerCase());
    let iS = 0, iG = 1;
    const js = bh.findIndex((h) => /^(name|sample|id|样本|样本名)$/.test(h));
    const jg = bh.findIndex((h) => /^(group|class|label|分组|组别|类别)$/.test(h));
    if (js >= 0) iS = js;
    if (jg >= 0) iG = jg;

    const gmap = Object.create(null);
    const levels = [];
    for (let r = 1; r < rowsB.length; r++) {
      const row = rowsB[r] || [];
      const s = String(row[iS] == null ? '' : row[iS]).trim();
      const g = String(row[iG] == null ? '' : row[iG]).trim();
      if (!s || !g) continue;
      if (gmap[s] == null) {
        gmap[s] = g;
        if (levels.indexOf(g) < 0) levels.push(g);
      }
    }
    if (levels.length !== 2) {
      throw new Error('分组必须正好两组（当前 ' + levels.length + ' 组：' + levels.slice(0, 6).join(' / ')
        + '）。多组数据请先两两比较。');
    }

    // ---- 对齐样本 ----
    const keep = [];
    const keepNames = [];
    const y = [];
    let missingInGroup = 0;
    samples.forEach((s, i) => {
      if (gmap[s] == null) { missingInGroup++; return; }
      keep.push(i);
      keepNames.push(s);
      y.push(gmap[s] === levels[1] ? 1 : 0);
    });
    if (keep.length < 10) {
      throw new Error('数据一与数据二的样本对不上：只有 ' + keep.length + ' 个样本两边都有。'
        + '检查两表的样本名是否完全一致（大小写、空格）。');
    }

    const n = keep.length, p = featNames.length;
    const cols = [];
    for (let j = 0; j < p; j++) {
      const a = new Float64Array(n);
      for (let i = 0; i < n; i++) a[i] = featVals[j][keep[i]];
      cols.push(a);
    }
    const yArr = new Uint8Array(n);
    let pos = 0;
    for (let i = 0; i < n; i++) { yArr[i] = y[i]; pos += y[i]; }

    return {
      n, p, names: featNames, cols, y: yArr,
      samples: keepNames, levels, nPos: pos, nNeg: n - pos,
      droppedMissing: missingInGroup, imputed,
      extraSamples: Object.keys(gmap).filter((s) => samples.indexOf(s) < 0).length,
    };
  }

  /* ============================ 标准化 ============================ */
  /* 用训练折的统计量，避免把留出折的信息带进模型（这一点和数据泄漏直接相关） */
  function fitScaler(cols, idx) {
    const p = cols.length;
    const mu = new Float64Array(p), sd = new Float64Array(p);
    for (let j = 0; j < p; j++) {
      let s = 0;
      for (const i of idx) s += cols[j][i];
      const m = s / idx.length;
      let v = 0;
      for (const i of idx) v += (cols[j][i] - m) * (cols[j][i] - m);
      mu[j] = m;
      sd[j] = Math.sqrt(v / Math.max(1, idx.length - 1)) || 1;
    }
    return { mu, sd };
  }

  /* 返回训练折的「样本 × 特征」行主序矩阵，已标准化 */
  function design(cols, idx, scaler) {
    const p = cols.length;
    const m = idx.length;
    const Z = new Float64Array(m * p);
    for (let a = 0; a < m; a++) {
      const i = idx[a];
      for (let j = 0; j < p; j++) Z[a * p + j] = (cols[j][i] - scaler.mu[j]) / scaler.sd[j];
    }
    return Z;
  }

  function designOne(cols, i, scaler) {
    const p = cols.length;
    const x = new Float64Array(p);
    for (let j = 0; j < p; j++) x[j] = (cols[j][i] - scaler.mu[j]) / scaler.sd[j];
    return x;
  }

  /* ============================ 分类树（Gini） ============================ */
  function gini(cnt, n) {
    let s = 0;
    for (const c of cnt) s += (c / n) * (c / n);
    return 1 - s;
  }

  /* 同一棵树两用：criterion='gini' 做分类（叶子是正类比例），
   * 'mse' 做回归（叶子是均值，供 GBDT 拟合残差）。
   * 两种准则都靠箱内 (count, sum, sumsq) 一遍扫完，避免每换一个切点重扫样本。 */
  function buildTree(Z, y, idx, p, cfg, rnd, depth) {
    const m = idx.length;
    const useMse = cfg.criterion === 'mse';
    let sy = 0, sy2 = 0;
    for (const a of idx) { sy += y[a]; sy2 += y[a] * y[a]; }
    const mean = m ? sy / m : 0;
    const leaf = { v: mean, cover: m };
    if (m < cfg.minLeaf * 2 || depth >= cfg.maxDepth) return leaf;
    if (!useMse && (sy === 0 || sy === m)) return leaf;

    const parent = useMse
      ? Math.max(0, sy2 / m - mean * mean)
      : gini([sy, m - sy], m);
    if (!(parent > 1e-12)) return leaf;

    const nTry = Math.min(p, Math.max(1, cfg.mtry));
    let feats;
    if (nTry >= p) feats = Array.from({ length: p }, (_, j) => j);
    else {
      const pool = Array.from({ length: p }, (_, j) => j);
      feats = [];
      for (let k = 0; k < nTry; k++) {
        const r = k + Math.floor(rnd() * (p - k));
        const t = pool[k]; pool[k] = pool[r]; pool[r] = t;
        feats.push(pool[k]);
      }
    }

    const BINS = 16;
    const cnt = new Float64Array(BINS), s1 = new Float64Array(BINS), s2 = new Float64Array(BINS);
    let best = null;
    for (const f of feats) {
      let lo = Infinity, hi = -Infinity;
      for (const a of idx) {
        const v = Z[a * p + f];
        if (v < lo) lo = v;
        if (v > hi) hi = v;
      }
      if (!(hi > lo)) continue;
      const step = (hi - lo) / BINS;
      cnt.fill(0); s1.fill(0); s2.fill(0);
      for (const a of idx) {
        let b = Math.floor((Z[a * p + f] - lo) / step);
        if (b < 0) b = 0; else if (b >= BINS) b = BINS - 1;
        cnt[b]++; s1[b] += y[a]; s2[b] += y[a] * y[a];
      }
      let lc = 0, ls = 0, lq = 0;
      for (let b = 0; b < BINS - 1; b++) {
        lc += cnt[b]; ls += s1[b]; lq += s2[b];
        const rc = m - lc;
        if (lc < cfg.minLeaf || rc < cfg.minLeaf) continue;
        let gain;
        if (useMse) {
          const vl = Math.max(0, lq / lc - (ls / lc) ** 2);
          const vs = Math.max(0, (sy2 - lq) / rc - ((sy - ls) / rc) ** 2);
          gain = parent - (lc / m) * vl - (rc / m) * vs;
        } else {
          const gl = gini([ls, lc - ls], lc);
          const gr = gini([sy - ls, rc - (sy - ls)], rc);
          gain = parent - (lc / m) * gl - (rc / m) * gr;
        }
        if (!best || gain > best.gain) best = { gain, f, thr: lo + step * (b + 1) };
      }
    }
    if (!best || best.gain <= 1e-10) return leaf;

    const L = [], R = [];
    for (const a of idx) (Z[a * p + best.f] <= best.thr ? L : R).push(a);
    if (!L.length || !R.length) return leaf;
    return {
      f: best.f, thr: best.thr, cover: m,
      l: buildTree(Z, y, L, p, cfg, rnd, depth + 1),
      r: buildTree(Z, y, R, p, cfg, rnd, depth + 1),
    };
  }

  function treeProb(node, x) {
    let nd = node;
    while (nd.f != null) nd = x[nd.f] <= nd.thr ? nd.l : nd.r;
    return nd.v;
  }

  /* ============================ 七种模型 ============================ */
  /* 配色沿用 tidymodels autoplot 的观感，读者换平台时不用重新认颜色 */
  const MODELS = [
    { id: 'knn', label: 'nearest_neighbor', cn: 'K 近邻', color: '#4C72B0' },
    { id: 'rf', label: 'rand_forest', cn: '随机森林', color: '#64B5CD' },
    { id: 'svm', label: 'svm', cn: '支持向量机', color: '#55A868' },
    { id: 'nb', label: 'naive_Bayes', cn: '朴素贝叶斯', color: '#8172B3' },
    { id: 'lr', label: 'logistic_reg', cn: '逻辑回归', color: '#C44E52' },
    { id: 'dt', label: 'decision_tree', cn: '决策树', color: '#DD8452' },
    { id: 'xgb', label: 'xgboost', cn: 'XGBoost', color: '#DA8BC3' },
  ];

  function fitKnn(Z, y, idx, p, opt) {
    const k = Math.max(1, Math.min(15, opt.k || 5));
    /* 距离加权 + k 的近邻投票：k 固定成 5 是 tidymodels 的默认思路，
     * 样本少时不至于因为 k 太大把两类混在一起 */
    return function predict(x) {
      const d = [];
      for (const a of idx) {
        let s = 0;
        for (let j = 0; j < p; j++) { const t = Z[a * p + j] - x[j]; s += t * t; }
        d.push([s, y[a]]);
      }
      d.sort((u, v) => u[0] - v[0]);
      const top = d.slice(0, Math.min(k, d.length));
      let s = 0;
      for (const t of top) s += t[1];
      return (s + 0.5) / (top.length + 1);   // 加 0.5/1 平滑，避免 0/1 端点
    };
  }

  function fitTreeModel(Z, y, idx, p, opt, rnd) {
    const cfg = { maxDepth: opt.maxDepth || 6, minLeaf: opt.minLeaf || 4, mtry: p };
    const tree = buildTree(Z, y, idx, p, cfg, rnd, 0);
    return (x) => treeProb(tree, x);
  }

  function fitForest(Z, y, idx, p, opt, rnd) {
    const trees = [];
    const ntree = Math.max(20, Math.min(200, opt.ntree || 60));
    const cfg = {
      maxDepth: opt.maxDepth || 8,
      minLeaf: opt.minLeaf || 3,
      mtry: Math.max(1, Math.round(Math.sqrt(p))),
    };
    const m = idx.length;
    for (let t = 0; t < ntree; t++) {
      const boot = new Array(m);
      for (let a = 0; a < m; a++) boot[a] = idx[Math.floor(rnd() * m)];
      trees.push(buildTree(Z, y, boot, p, cfg, rnd, 0));
    }
    return (x) => {
      let s = 0;
      for (const t of trees) s += treeProb(t, x);
      return s / trees.length;
    };
  }

  function fitGbdt(Z, y, idx, p, opt, rnd) {
    /* 平方损失梯度提升拟合 0/1（与 XGBoost 的 binary:logistic 不同，但排序能力接近；
     * 说明页里写清楚，避免有人拿 f(x) 当概率直接做校准） */
    const ntree = Math.max(20, Math.min(300, opt.ntree || 100));
    const lr = 0.1;
    let base = 0;
    for (const a of idx) base += y[a];
    base /= idx.length;
    const pred = new Float64Array(Z.length / p).fill(base);
    const resid = new Float64Array(Z.length / p);
    const trees = [];
    const cfg = { maxDepth: 3, minLeaf: 4, criterion: 'mse', mtry: Math.max(1, Math.round(Math.sqrt(p))) };
    for (let t = 0; t < ntree; t++) {
      for (const a of idx) resid[a] = y[a] - pred[a];
      const tr = buildTree(Z, resid, idx, p, cfg, rnd, 0);
      scaleLeaves(tr, lr);
      trees.push(tr);
      for (const a of idx) pred[a] += treeProbInline(tr, designRow(Z, a, p));
    }
    return (x) => {
      let v = base;
      for (const t of trees) v += treeProbInline(t, x);
      return Math.max(0, Math.min(1, v));
    };
  }

  /* 从行主序矩阵里取一行（GBDT 内部迭代时用） */
  function designRow(Z, a, p) {
    const x = new Float64Array(p);
    for (let j = 0; j < p; j++) x[j] = Z[a * p + j];
    return x;
  }

  /* 回归树的叶子是实数，leaf.v 两用（分类时是概率、回归时是残差均值） */
  function scaleLeaves(nd, k) {
    if (nd.f == null) { nd.v *= k; return; }
    scaleLeaves(nd.l, k);
    scaleLeaves(nd.r, k);
  }

  function treeProbInline(nd, x) {
    let cur = nd;
    while (cur.f != null) cur = x[cur.f] <= cur.thr ? cur.l : cur.r;
    return cur.v;
  }

  function fitNb(Z, y, idx, p) {
    const m = idx.length;
    let n1 = 0;
    for (const a of idx) n1 += y[a];
    const prior1 = (n1 + 1) / (m + 2);
    const mu1 = new Float64Array(p), mu0 = new Float64Array(p);
    const v1 = new Float64Array(p), v0 = new Float64Array(p);
    for (const a of idx) {
      const cls = y[a] ? 1 : 0;
      for (let j = 0; j < p; j++) {
        const v = Z[a * p + j];
        if (cls) mu1[j] += v; else mu0[j] += v;
      }
    }
    for (let j = 0; j < p; j++) { mu1[j] /= Math.max(1, n1); mu0[j] /= Math.max(1, m - n1); }
    for (const a of idx) {
      const cls = y[a] ? 1 : 0;
      for (let j = 0; j < p; j++) {
        const v = Z[a * p + j];
        if (cls) v1[j] += (v - mu1[j]) * (v - mu1[j]);
        else v0[j] += (v - mu0[j]) * (v - mu0[j]);
      }
    }
    for (let j = 0; j < p; j++) {
      v1[j] = v1[j] / Math.max(1, n1 - 1) + 1e-6;
      v0[j] = v0[j] / Math.max(1, m - n1 - 1) + 1e-6;
    }
    /* 100 维的对数似然比动辄上万，直接 sigmoid 会全饱和到 0/1：排序没坏（AUC 不受影响），
     * 但阈值全卡在 1.00、敏感度被压成一条竖线。这里用训练集的 d 分布做一次线性校准
     * （减均值除标准差），排序完全不变，概率回到可读区间。 */
    const logOdds = (x) => {
      let d = Math.log(prior1 / (1 - prior1));
      for (let j = 0; j < p; j++) {
        d += -0.5 * Math.log(v1[j] / v0[j])
          - ((x[j] - mu1[j]) ** 2) / (2 * v1[j])
          + ((x[j] - mu0[j]) ** 2) / (2 * v0[j]);
      }
      return d;
    };
    const ds = [];
    for (const a of idx) ds.push(logOdds(designRow(Z, a, p)));
    const dm = ds.reduce((u, v) => u + v, 0) / ds.length;
    const dv = Math.sqrt(ds.reduce((u, v) => u + (v - dm) * (v - dm), 0) / Math.max(1, ds.length - 1)) || 1;
    return (x) => {
      const c = Math.max(-30, Math.min(30, 2 * (logOdds(x) - dm) / dv));
      return 1 / (1 + Math.exp(-c));
    };
  }

  function fitLogit(Z, y, idx, p, opt) {
    const w = new Float64Array(p);
    let b = 0;
    const lambda = 0.02;
    const lr = 0.35;
    const iters = 400;
    const m = idx.length;
    for (let it = 0; it < iters; it++) {
      const gw = new Float64Array(p);
      let gb = 0;
      for (const a of idx) {
        let e = b;
        for (let j = 0; j < p; j++) e += w[j] * Z[a * p + j];
        const pr = 1 / (1 + Math.exp(-Math.max(-30, Math.min(30, e))));
        const d = pr - y[a];
        gb += d;
        for (let j = 0; j < p; j++) gw[j] += d * Z[a * p + j];
      }
      for (let j = 0; j < p; j++) w[j] -= lr * (gw[j] / m + lambda * w[j]);
      b -= lr * (gb / m);
    }
    return (x) => {
      let e = b;
      for (let j = 0; j < p; j++) e += w[j] * x[j];
      return 1 / (1 + Math.exp(-Math.max(-30, Math.min(30, e))));
    };
  }

  function fitSvm(Z, y, idx, p, opt) {
    /* 线性软间隔 SVM，Pegasos 随机次梯度：高维小样本下比 RBF 更不容易过拟合，
     * 也免得调 gamma。输出用 sigmoid 近似成概率，只用于排序/ROC。 */
    const w = new Float64Array(p);
    let b = 0;
    const lambda = 1 / Math.max(10, idx.length);
    const T = Math.max(600, idx.length * 40);
    const rnd = mulberry32((opt.seed || 1) + 17);
    for (let t = 1; t <= T; t++) {
      const a = idx[Math.floor(rnd() * idx.length)];
      const yi = y[a] ? 1 : -1;
      let dot = b;
      for (let j = 0; j < p; j++) dot += w[j] * Z[a * p + j];
      const eta = 1 / (lambda * t);
      if (yi * dot < 1) {
        for (let j = 0; j < p; j++) w[j] = (1 - eta * lambda) * w[j] + eta * yi * Z[a * p + j] / 1;
        b += eta * yi * 0.05;
      } else {
        for (let j = 0; j < p; j++) w[j] = (1 - eta * lambda) * w[j];
      }
    }
    const norm = Math.sqrt(w.reduce((s, v) => s + v * v, 0)) || 1;
    return (x) => {
      let e = b;
      for (let j = 0; j < p; j++) e += w[j] * x[j];
      const c = Math.max(-30, Math.min(30, e / norm));
      return 1 / (1 + Math.exp(-c));
    };
  }

  const FITTERS = {
    knn: fitKnn, rf: fitForest, svm: fitSvm, nb: fitNb,
    lr: fitLogit, dt: fitTreeModel, xgb: fitGbdt,
  };

  /* ============================ 重采样 ============================ */
  function stratifiedFolds(y, K, seed) {
    const n = y.length;
    const rnd = mulberry32(seed || 1);
    const pos = [], neg = [];
    for (let i = 0; i < n; i++) (y[i] ? pos : neg).push(i);
    const shuffle = (a) => {
      for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(rnd() * (i + 1)); const t = a[i]; a[i] = a[j]; a[j] = t; }
      return a;
    };
    shuffle(pos); shuffle(neg);
    const fold = new Int32Array(n).fill(-1);
    pos.forEach((v, i) => { fold[v] = i % K; });
    neg.forEach((v, i) => { fold[v] = i % K; });
    return fold;
  }

  /* ============================ ROC 与指标 ============================ */
  function rocCurve(y, prob) {
    const n = y.length;
    const idx = Array.from({ length: n }, (_, i) => i).sort((a, b) => prob[b] - prob[a]);
    let P = 0, N = 0;
    for (let i = 0; i < n; i++) (y[i] ? P++ : N++);
    const fpr = [0], tpr = [0];
    let tp = 0, fp = 0;
    let i = 0;
    while (i < n) {
      const th = prob[idx[i]];
      while (i < n && prob[idx[i]] === th) {
        if (y[idx[i]]) tp++; else fp++;
        i++;
      }
      tpr.push(tp / P);
      fpr.push(fp / N);
    }
    /* 补端点：最后一个点可能不是 (1,1)（概率有并列时会一步跳到 1） */
    if (fpr[fpr.length - 1] !== 1 || tpr[tpr.length - 1] !== 1) {
      fpr.push(1); tpr.push(1);
    }
    let auc = 0;
    for (let k = 1; k < fpr.length; k++) {
      auc += (fpr[k] - fpr[k - 1]) * (tpr[k] + tpr[k - 1]) / 2;
    }
    return { fpr, tpr, auc };
  }

  function metricsAt(y, prob, thr) {
    let tp = 0, fp = 0, tn = 0, fn = 0;
    for (let i = 0; i < y.length; i++) {
      const pred = prob[i] >= thr ? 1 : 0;
      if (y[i]) { if (pred) tp++; else fn++; } else if (pred) fp++; else tn++;
    }
    const sens = tp + fn ? tp / (tp + fn) : NaN;
    const spec = tn + fp ? tn / (tn + fp) : NaN;
    const acc = (tp + tn) / y.length;
    const ppv = tp + fp ? tp / (tp + fp) : NaN;
    const f1 = isFinite(ppv) && isFinite(sens) && ppv + sens > 0 ? 2 * ppv * sens / (ppv + sens) : NaN;
    return { tp, fp, tn, fn, sens, spec, acc, ppv, f1, thr };
  }

  function bestThreshold(y, prob) {
    /* Youden：敏感度 + 特异度 − 1 最大的那个阈值（对应 ROC 上离左上角最近的点） */
    const cand = Array.from(new Set(Array.from(prob))).sort((a, b) => a - b);
    let best = null;
    for (const t of cand) {
      const m = metricsAt(y, prob, t);
      const j = m.sens + m.spec - 1;
      if (!best || j > best.j) best = { j, thr: t, m };
    }
    if (!best) return { thr: 0.5, m: metricsAt(y, prob, 0.5) };
    return best;
  }

  /* ============================ 主流程 ============================ */
  /* data: parse 的返回值；opt: {K, seed, models[]}
   * 返回每个模型的 OOF 概率、ROC、指标 */
  function run(data, opt, onTick) {
    const K = Math.max(2, Math.min(20, opt.K || 10));
    const seed = opt.seed || 1;
    const ids = (opt.models && opt.models.length) ? opt.models : MODELS.map((m) => m.id);
    const fold = stratifiedFolds(data.y, K, seed);
    const out = [];
    const errors = [];

    for (let mi = 0; mi < ids.length; mi++) {
      const id = ids[mi];
      const meta = MODELS.find((m) => m.id === id) || { id, label: id, cn: id, color: '#888' };
      const fit = FITTERS[id];
      if (!fit) continue;
      const oof = new Float64Array(data.n).fill(NaN);
      let ok = true;
      try {
        for (let k = 0; k < K; k++) {
          const tr = [], te = [];
          for (let i = 0; i < data.n; i++) (fold[i] === k ? te : tr).push(i);
          if (tr.length < 6 || !te.length) continue;
          let n1 = 0;
          for (const a of tr) n1 += data.y[a];
          if (n1 < 2 || tr.length - n1 < 2) { ok = false; break; }
          const sc = fitScaler(data.cols, tr);
          /* design() 出来的 Z 是「训练折内的行 0..m-1」，所以传给模型的 y 和
           * 索引也必须重编号成局部下标。直接用全局样本号会越界，读到的
           * undefined 一路变成 NaN，模型静默失败、AUC 那行直接消失。 */
          const Z = design(data.cols, tr, sc);
          const yLocal = new Uint8Array(tr.length);
          for (let a = 0; a < tr.length; a++) yLocal[a] = data.y[tr[a]];
          const local = new Array(tr.length);
          for (let a = 0; a < tr.length; a++) local[a] = a;
          const rnd = mulberry32(seed * 31 + k * 7 + mi);
          const predict = fit(Z, yLocal, local, data.p, { seed, k }, rnd);
          for (const i of te) oof[i] = predict(designOne(data.cols, i, sc));
        }
      } catch (e) {
        ok = false;
        errors.push({ id, message: (e && e.message) || String(e) });
        console.warn('[mlmodels] ' + id + ' 失败：', e && e.message);
      }
      if (!ok) continue;

      const yv = [], pv = [];
      for (let i = 0; i < data.n; i++) {
        if (isFinite(oof[i])) { yv.push(data.y[i]); pv.push(oof[i]); }
      }
      if (yv.length < 8) continue;
      const roc = rocCurve(yv, pv);
      const best = bestThreshold(yv, pv);
      const m50 = metricsAt(yv, pv, 0.5);
      out.push({
        id, label: meta.label, cn: meta.cn, color: meta.color,
        auc: roc.auc, roc, oof: pv,
        sens: best.m.sens, spec: best.m.spec, thr: best.thr,
        acc: m50.acc, f1: best.m.f1, ppv: best.m.ppv,
        n: yv.length,
      });
      if (onTick) onTick(mi + 1, ids.length, id);
    }
    out.sort((a, b) => b.auc - a.auc);
    return { rows: out, errors, K, seed, n: data.n, p: data.p, levels: data.levels };
  }

  function csvOf(res, data) {
    const head = ['model', 'model_cn', 'AUC', 'accuracy@0.5', 'sensitivity', 'specificity',
      'best_threshold', 'PPV', 'F1'];
    const lines = [head.join(',')];
    res.rows.forEach((r) => {
      lines.push([r.label, r.cn, r.auc.toFixed(4), r.acc.toFixed(4), r.sens.toFixed(4),
        r.spec.toFixed(4), r.thr.toFixed(4), r.ppv.toFixed(4), r.f1.toFixed(4)].join(','));
    });
    lines.push('');
    lines.push('# ' + res.K + ' 折分层交叉验证，' + data.n + ' 样本 × ' + data.p + ' 特征；'
      + '正类 = ' + data.levels[1]);
    return lines.join('\n');
  }

  root.MLMS = { parse, run, rocCurve, metricsAt, bestThreshold, csvOf, MODELS, mulberry32 };
})(typeof globalThis !== 'undefined' ? globalThis : this);
