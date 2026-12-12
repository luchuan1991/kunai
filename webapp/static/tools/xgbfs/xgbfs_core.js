/* XGBoost 特征重要性内核
 *
 * 手写一个够用的 GBDT（二阶泰勒展开 + 正则项），用它给出的分裂统计算三种重要性：
 *   gain   —— 每次分裂带来的增益之和（XGBoost 的 total_gain）
 *   cover  —— 每次分裂覆盖的样本二阶导数之和（total_cover）
 *   weight —— 该特征被用来分裂的次数（split count）
 * 这三者就是 xgboost 里 get_score(importance_type=...) 的口径。
 *
 * 与官方库的差异写在 README：直方图/分位切点近似、没有列/行采样的随机种子对齐、
 * 没有缺失值默认方向。数值不能与 Python 端逐位对照，但排序通常一致。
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
    let t = a >>> 0;
    return function () {
      t = (t + 0x6D2B79F5) >>> 0;
      let x = Math.imul(t ^ (t >>> 15), 1 | t);
      x = (x + Math.imul(x ^ (x >>> 7), 61 | x)) ^ x;
      return ((x ^ (x >>> 14)) >>> 0) / 4294967296;
    };
  }

  /* ============================ 解析 ============================ */
  /* 第一列样本 ID，第二列分组（y），其余列特征。
   * 文本列按分类变量处理，做 one-hot；重要性最后按「原始特征」聚合回去，
   * 否则 A_high/A_low 会各占一行，读者看到的是两个特征。 */
  function parse(rows) {
    if (!rows || rows.length < 12) throw new Error('至少要有表头 + 11 行样本');
    const head = rows[0].map((v) => String(v == null ? '' : v).trim());
    if (head.length < 3) throw new Error('至少需要 样本ID、分组、1 个特征 三列');
    const body = rows.slice(1).filter((r) => r && r.some((v) => String(v == null ? '' : v).trim() !== ''));
    if (body.length < 12) throw new Error('有效数据不足 12 行');

    const names = [], kinds = [], keepJ = [], skipped = [];
    for (let j = 2; j < head.length; j++) {
      let num = 0, tot = 0;
      const levels = new Set();
      for (const r of body) {
        const raw = r[j];
        const s = String(raw == null ? '' : raw).trim();
        if (!s) continue;
        tot++;
        if (isFinite(toNum(raw))) num++;
        else levels.add(s);
      }
      if (!tot) { skipped.push(head[j] || ('V' + j)); continue; }
      if (num / tot >= 0.99) { names.push(head[j] || ('V' + j)); kinds.push('num'); keepJ.push(j); }
      else if (levels.size >= 2) { names.push(head[j] || ('V' + j)); kinds.push('cat'); keepJ.push(j); }
      else skipped.push(head[j] || ('V' + j));
    }
    if (!names.length) throw new Error('没有可用的特征列');

    const classes = [], classOf = Object.create(null);
    const y = [], ids = [], X = [];
    let dropped = 0;
    for (const r of body) {
      const g = String(r[1] == null ? '' : r[1]).trim();
      if (!g) { dropped++; continue; }
      if (classOf[g] == null) { classOf[g] = classes.length; classes.push(g); }
      const row = [];
      let bad = false;
      for (let j = 0; j < names.length; j++) {
        const raw = r[keepJ[j]];
        const s = String(raw == null ? '' : raw).trim();
        if (!s) { bad = true; break; }
        if (kinds[j] === 'num') {
          const v = toNum(raw);
          if (!isFinite(v)) { bad = true; break; }
          row.push(v);
        } else row.push(s);
      }
      if (bad) { dropped++; continue; }
      y.push(classOf[g]);
      X.push(row);
      ids.push(String(r[0] == null ? '' : r[0]).trim() || ('S' + (ids.length + 1)));
    }
    if (y.length < 12) throw new Error('剔除缺失后只剩 ' + y.length + ' 行');
    if (classes.length < 2) throw new Error('分组只有 1 个类别（' + classes[0] + '），无法建模');

    /* one-hot：分类特征展开成若干 0/1 列，记下每列属于哪个原始特征 */
    const levels = [];
    for (let j = 0; j < names.length; j++) {
      if (kinds[j] !== 'cat') { levels.push(null); continue; }
      const set = new Set();
      X.forEach((r) => set.add(r[j]));
      levels.push(Array.from(set).sort());
    }
    const colOwner = [];       // 设计矩阵列 → 原始特征下标
    const colName = [];
    for (let j = 0; j < names.length; j++) {
      if (kinds[j] === 'num') { colOwner.push(j); colName.push(names[j]); }
      else levels[j].forEach((lv, k) => {
        if (k === levels[j].length - 1) return;   // 末水平作为基线，避免完全共线
        colOwner.push(j); colName.push(names[j] + '=' + lv);
      });
    }
    const m = colOwner.length;
    const Z = new Float64Array(y.length * m);
    for (let i = 0; i < y.length; i++) {
      let c = 0;
      for (let j = 0; j < names.length; j++) {
        if (kinds[j] === 'num') { Z[i * m + c] = X[i][j]; c++; continue; }
        levels[j].forEach((lv, k) => {
          if (k === levels[j].length - 1) return;
          Z[i * m + c] = X[i][j] === lv ? 1 : 0;
          c++;
        });
      }
    }

    return {
      n: y.length, p: names.length, m, names, kinds, levels, y, ids,
      classes, K: classes.length, Z, colOwner, colName, dropped, skipped,
      idName: head[0] || 'ID', yName: head[1] || 'group',
    };
  }

  /* ============================ 梯度提升 ============================ */
  function sigmoid(z) {
    if (z >= 0) return 1 / (1 + Math.exp(-z));
    const e = Math.exp(z);
    return e / (1 + e);
  }

  /* 单棵树：精确贪心。样本量在几千以内时比直方图更准，也更容易讲清 gain 的来源。 */
  function buildTree(data, g, h, idx, cfg, depth, imp) {
    const m = data.m, Z = data.Z;
    let G = 0, H = 0;
    for (const i of idx) { G += g[i]; H += h[i]; }
    const leaf = -G / (H + cfg.lambda);
    if (depth >= cfg.maxDepth || idx.length < 2 * cfg.minChild || H < 2 * cfg.minChildWeight) {
      return { v: leaf, cover: H };
    }

    const cols = [];
    if (cfg.colsample < 1) {
      for (let j = 0; j < m; j++) if (imp.rnd() < cfg.colsample) cols.push(j);
      if (!cols.length) cols.push(Math.floor(imp.rnd() * m));
    } else {
      for (let j = 0; j < m; j++) cols.push(j);
    }

    let best = null;
    for (const j of cols) {
      /* 按该特征排序，再一遍前缀扫描：O(n log n)，避免每个切点重扫 */
      const order = idx.slice().sort((a, b) => Z[a * m + j] - Z[b * m + j]);
      let GL = 0, HL = 0;
      for (let k = 0; k < order.length - 1; k++) {
        const i = order[k];
        GL += g[i]; HL += h[i];
        const nL = k + 1, nR = order.length - nL;
        if (nL < cfg.minChild || nR < cfg.minChild) continue;
        if (HL < cfg.minChildWeight) continue;
        const HR = H - HL;
        if (HR < cfg.minChildWeight) continue;
        const vL = Z[order[k] * m + j], vR = Z[order[k + 1] * m + j];
        if (vL === vR) continue;
        const gR = G - GL;
        const gr = 0.5 * ((GL * GL) / (HL + cfg.lambda) + (gR * gR) / (HR + cfg.lambda)
          - (G * G) / (H + cfg.lambda)) - cfg.gamma;
        if (gr > 1e-12 && (!best || gr > best.gain)) {
          best = { j, thr: (vL + vR) / 2, gain: gr, HL, HR, nL, nR };
        }
      }
    }
    if (!best) return { v: leaf, cover: H };

    imp.gain[best.j] += best.gain;
    imp.cover[best.j] += best.HL + best.HR;
    imp.weight[best.j] += 1;

    const L = [], R = [];
    for (const i of idx) (Z[i * m + best.j] <= best.thr ? L : R).push(i);
    if (!L.length || !R.length) return { v: leaf, cover: H };
    return {
      f: best.j, thr: best.thr, cover: H,
      l: buildTree(data, g, h, L, cfg, depth + 1, imp),
      r: buildTree(data, g, h, R, cfg, depth + 1, imp),
      v: leaf,
    };
  }

  function treePredict(nd, data, i) {
    let cur = nd;
    while (cur.f != null) cur = data.Z[i * data.m + cur.f] <= cur.thr ? cur.l : cur.r;
    return cur.v;
  }

  /* 二分类用 logistic；多分类softmax，每轮每类各一棵树（与 xgboost 的 multi:softmax 一致）。 */
  function train(data, opt) {
    const o = opt || {};
    /* 注意 `Math.max(0, +o.lambda == null ? 1 : +o.lambda)` 会先算 `+o.lambda == null`：
     * undefined 转成 NaN 后与 null 比较为 false，于是 lambda = NaN，整棵树全是 NaN。
     * 默认值必须先落地成变量再参与运算。 */
    const lam = o.lambda == null ? 1 : +o.lambda;
    const mcw = o.minChildWeight == null ? 1 : +o.minChildWeight;
    const cfg = {
      rounds: Math.max(5, Math.min(2000, +o.rounds || 120)),
      maxDepth: Math.max(1, Math.min(12, +o.maxDepth || 3)),
      eta: Math.max(0.01, Math.min(1, +o.eta || 0.1)),
      lambda: Math.max(0, isFinite(lam) ? lam : 1),
      gamma: Math.max(0, +o.gamma || 0),
      minChild: Math.max(1, +o.minChild || 1),
      minChildWeight: Math.max(0, isFinite(mcw) ? mcw : 1),
      subsample: Math.max(0.1, Math.min(1, +o.subsample || 0.8)),
      colsample: Math.max(0.1, Math.min(1, +o.colsample || 1)),
      seed: +o.seed || 20261124,
    };
    const n = data.n, K = data.K, m = data.m;
    const rnd = mulberry32(cfg.seed);
    const imp = {
      rnd,
      gain: new Float64Array(m),
      cover: new Float64Array(m),
      weight: new Float64Array(m),
    };
    /* o.trainIdx 用于交叉验证：只在这些行上生长，留出行的预测走 predictMargin */
    const idxAll = o.trainIdx && o.trainIdx.length
      ? o.trainIdx.slice() : Array.from({ length: n }, (_, i) => i);

    let base;
    const pred = new Float64Array(n);
    const trees = [];   // 二分类：[tree]，多分类：每轮 K 棵
    if (K === 2) {
      let p1 = 0;
      data.y.forEach((v) => { if (v === 1) p1++; });
      p1 = (p1 + 0.5) / (n + 1);   // 拉普拉斯平滑，避免 log(0)
      base = Math.log(p1 / (1 - p1));
      pred.fill(base);
      const g = new Float64Array(n), h = new Float64Array(n);
      for (let t = 0; t < cfg.rounds; t++) {
        for (let i = 0; i < n; i++) {
          const p = sigmoid(pred[i]);
          g[i] = p - data.y[i];
          h[i] = Math.max(1e-16, p * (1 - p));
        }
        const rows = [];
        for (const i of idxAll) if (rnd() < cfg.subsample) rows.push(i);
        if (rows.length < 2 * cfg.minChild) rows.push.apply(rows, idxAll);
        const tree = buildTree(data, g, h, rows, cfg, 0, imp);
        for (const i of idxAll) pred[i] += cfg.eta * treePredict(tree, data, i);
        trees.push(tree);
      }
    } else {
      base = 0;
      pred.fill(0);
      const F = [];
      for (let k = 0; k < K; k++) F.push(new Float64Array(n));
      const g = new Float64Array(n), h = new Float64Array(n);
      for (let t = 0; t < cfg.rounds; t++) {
        for (let k = 0; k < K; k++) {
          /* softmax 的梯度：p_k − 1{y=k}，二阶导 p_k(1−p_k) */
          for (let i = 0; i < n; i++) {
            let mx = -Infinity;
            for (let q = 0; q < K; q++) mx = Math.max(mx, F[q][i]);
            let s = 0;
            const ex = [];
            for (let q = 0; q < K; q++) { const e = Math.exp(F[q][i] - mx); ex.push(e); s += e; }
            const p = ex[k] / s;
            g[i] = p - (data.y[i] === k ? 1 : 0);
            h[i] = Math.max(1e-16, p * (1 - p));
          }
          const rows = [];
          for (const i of idxAll) if (rnd() < cfg.subsample) rows.push(i);
          if (rows.length < 2 * cfg.minChild) rows.push.apply(rows, idxAll);
          const tree = buildTree(data, g, h, rows, cfg, 0, imp);
          for (const i of idxAll) F[k][i] += cfg.eta * treePredict(tree, data, i);
          trees.push(tree);
        }
      }
      /* 把 F 折成概率存起来，评估时用 */
      for (let i = 0; i < n; i++) {
        let mx = -Infinity;
        for (let k = 0; k < K; k++) mx = Math.max(mx, F[k][i]);
        let s = 0;
        const ex = [];
        for (let k = 0; k < K; k++) { const e = Math.exp(F[k][i] - mx); ex.push(e); s += e; }
        pred[i] = ex[0] / s;   // 只存第一类的概率，仅用于展示
      }
      data._F = F;
    }

    /* 把设计矩阵列的重要性聚合回原始特征 */
    const agg = data.names.map((nm, j) => ({ j, name: nm, kind: data.kinds[j], gain: 0, cover: 0, weight: 0 }));
    for (let c = 0; c < m; c++) {
      const j = data.colOwner[c];
      agg[j].gain += imp.gain[c];
      agg[j].cover += imp.cover[c];
      agg[j].weight += imp.weight[c];
    }
    return { cfg, base, trees, pred, imp, agg, kind: K === 2 ? 'bin' : 'multi', K };
  }

  /* 给定模型与行号，返回原始得分（二分类是 log-odds，多分类取第一类）。
   * 只用于交叉验证的留出预测，不要把训练集上的得分当性能。 */
  function predictMargin(res, data, idx) {
    const out = new Float64Array(idx.length);
    for (let a = 0; a < idx.length; a++) {
      let s = res.base;
      for (const tr of res.trees) s += res.cfg.eta * treePredict(tr, data, idx[a]);
      out[a] = s;
    }
    return out;
  }

  /* 分层 K 折的折外 AUC：训练集上的 AUC 因为 120 轮 boosting 必然接近 1，
   * 报出去没有信息量。折外 AUC 才回答"这套特征有没有信号"。 */
  function cvAuc(data, opt, folds) {
    if (data.K !== 2) return NaN;
    const n = data.n;
    const K = Math.max(2, Math.min(10, folds || 3, n));
    const rnd = mulberry32((opt && opt.seed ? +opt.seed : 1) + 7717);
    const byClass = [[], []];
    for (let i = 0; i < n; i++) byClass[data.y[i]].push(i);
    const fold = new Int32Array(n).fill(-1);
    byClass.forEach((arr) => {
      const a = arr.slice();
      for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(rnd() * (i + 1)); const t = a[i]; a[i] = a[j]; a[j] = t; }
      a.forEach((v, i) => { fold[v] = i % K; });
    });
    const score = new Float64Array(n).fill(NaN);
    for (let f = 0; f < K; f++) {
      const tr = [], te = [];
      for (let i = 0; i < n; i++) (fold[i] === f ? te : tr).push(i);
      if (tr.length < 10 || !te.length) continue;
      const sub = Object.assign({}, opt, { trainIdx: tr });
      const res = train(data, sub);
      const raw = predictMargin(res, data, te);
      for (let a = 0; a < te.length; a++) score[te[a]] = sigmoid(raw[a]);
    }
    const y = [], p = [];
    for (let i = 0; i < n; i++) if (isFinite(score[i])) { y.push(data.y[i]); p.push(score[i]); }
    return y.length > 10 ? aucOf(y, p) : NaN;
  }

  /* ============================ 评估与排序 ============================ */
  /* 样本内 AUC：只用来确认「模型确实学到了东西」，不能当泛化性能报出去。 */
  function aucOf(y, score) {
    const pos = [], neg = [];
    for (let i = 0; i < y.length; i++) (y[i] === 1 ? pos : neg).push(score[i]);
    if (!pos.length || !neg.length) return NaN;
    const all = pos.map((v) => ({ v, c: 1 })).concat(neg.map((v) => ({ v, c: 0 })));
    all.sort((a, b) => a.v - b.v);
    let rank = 1, i = 0, sumRank = 0;
    while (i < all.length) {
      let j = i;
      while (j + 1 < all.length && all[j + 1].v === all[i].v) j++;
      const r = (i + 1 + j + 1) / 2;
      for (let k = i; k <= j; k++) if (all[k].c === 1) sumRank += r;
      rank = j + 2;
      i = j + 1;
    }
    void rank;
    return (sumRank - pos.length * (pos.length + 1) / 2) / (pos.length * neg.length);
  }

  function rank(res, type) {
    const key = type === 'cover' ? 'cover' : (type === 'weight' ? 'weight' : 'gain');
    const list = res.agg.slice().sort((a, b) => b[key] - a[key] || b.gain - a.gain);
    const total = list.reduce((s, r) => s + r[key], 0);
    return list.map((r, i) => ({
      ...r, rank: i + 1, value: r[key], share: total > 0 ? r[key] / total : 0,
    }));
  }

  /* ============================ 一次跑完 ============================ */
  function fit(data, opt) {
    const o = opt || {};
    const res = train(data, o);
    const type = o.importance || 'gain';
    const ranked = rank(res, type);
    const topN = Math.max(1, Math.min(ranked.length, +o.topN || 10));
    const top = ranked.slice(0, topN);

    const score = new Float64Array(data.n);
    if (res.kind === 'bin') {
      for (let i = 0; i < data.n; i++) score[i] = sigmoid(res.pred[i]);
    } else {
      for (let i = 0; i < data.n; i++) score[i] = res.pred[i];
    }
    const auc = res.kind === 'bin' ? aucOf(data.y, score) : NaN;
    /* 样本内 AUC 只作自检；大表上算不动就跳过（n×p 超 20 万） */
    const cvFolds = o.cvFolds == null ? 3 : +o.cvFolds;
    let cv = NaN;
    if (cvFolds >= 2 && data.K === 2 && data.n * data.m <= 200000) {
      cv = cvAuc(data, o, cvFolds);
    }

    return {
      data, res, type, ranked, top, topN, auc, cv, cvFolds,
      rounds: res.cfg.rounds, cfg: res.cfg,
      treeCount: res.trees.length,
      usedFeatures: ranked.filter((r) => r.weight > 0).length,
    };
  }

  function csvTop(fitRes) {
    const lines = ['rank,feature,gain,cover,weight,share'];
    fitRes.ranked.forEach((r) => {
      lines.push([r.rank, r.name, r.gain.toFixed(6), r.cover.toFixed(4), r.weight,
        (r.share * 100).toFixed(2) + '%'].join(','));
    });
    return lines.join('\n');
  }

  root.XGBFS = { parse, train, fit, rank, aucOf, cvAuc, predictMargin, csvTop, mulberry32, toNum };
}(typeof window !== 'undefined' ? window : globalThis));
