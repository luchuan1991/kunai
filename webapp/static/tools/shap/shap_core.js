/* SHAP 分析内核：两个模型 + 一个解释器
 *
 * 为什么要在浏览器里自己实现模型
 * ----------------------------
 * 平台后端能跑 R/Python，但这张卡片的交互是「换样本立刻看瀑布图、换特征立刻看依赖图」。
 * 每次点一下都排一次后端任务、等 3 秒，体验会碎。样本量在几百×十来个特征的量级时，
 * 训练 + 全套 SHAP 值在浏览器里 1–3 秒就能算完，而且数据不出本机。
 *
 * 两个模型的分工
 * -------------
 * - XGBoost：只有结局（0/1 或连续），用梯度提升树，输出概率/数值；
 * - 生存分析随机森林：有 time + status，用 log-rank 分裂的随机生存森林，
 *   叶节点放 Nelson–Aalen 累积风险 CHF(t)，集成取平均得到风险分数。
 *   两个模型都落成「一堆树 + 每片叶一个标量」，于是可以共用同一个 TreeSHAP。
 *
 * SHAP 用精确解，不用采样近似
 * ------------------------
 * 对单棵树，沿 x 的路径只有 d 个分裂特征，枚举 d 的全部子集并算 E[f|x_S] 就能得到
 * 精确的 path-dependent SHAP 值（这就是 TreeSHAP 的定义，只是没做 O(TLD²) 的优化）。
 * d ≤ 6 时 64 个子集，几百棵树 × 几百样本也就百万级操作。好处是**可加性严格成立**：
 * base + Σφ = f(x)，可以拿来做自检（见 tools/_shap_selftest.mjs）。
 */
(function (root) {
  'use strict';

  /* ============================ 随机数 ============================ */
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

  const NA_RE = /^(na|n\/a|null|nan|none|\.|-|—|\/)$/i;

  function toNum(v) {
    if (v == null) return NaN;
    if (typeof v === 'number') return isFinite(v) ? v : NaN;
    const s = String(v).trim();
    if (!s || NA_RE.test(s)) return NaN;
    const x = Number(s.replace(/,/g, ''));
    return isFinite(x) ? x : NaN;
  }

  /* ============================ 数据解析 ============================ */
  /* rows: 二维数组（首行表头）。cfg: {outcome, time, includeTime, mode}
   * mode='surv' 时 time 必填；'xgb' 时忽略 time。
   * 结局列与时间列不进入特征（除非 includeTime 打开——那是给"想复刻原平台"的人留的口子，
   * 会明确警告：把生存时间当特征预测风险属于目标泄漏）。 */
  function parse(rows, cfg) {
    cfg = cfg || {};
    if (!rows || rows.length < 8) throw new Error('表至少要有表头 + 7 行样本');
    const head = rows[0].map((v) => String(v == null ? '' : v).trim());
    const body = rows.slice(1).filter((r) => r && r.some((v) => String(v == null ? '' : v).trim() !== ''));
    if (!body.length) throw new Error('表里没有数据行');

    const colIdx = {};
    head.forEach((h, i) => { if (h && colIdx[h] == null) colIdx[h] = i; });

    function pick(name, label) {
      if (!name) throw new Error('还没填「' + label + '」的列名');
      if (colIdx[name] == null) {
        throw new Error('表里找不到列「' + name + '」，可用列名：' + head.filter(Boolean).join('、'));
      }
      return colIdx[name];
    }

    const iOut = pick(cfg.outcome, '结局变量名');
    /* 时间列两种模式都要摘出去：xgb 模式虽然不用它，但表里几乎总带着它，
     * 一旦进特征就等于拿"随访了多久"去预测"是否死亡"，AUC 能到 1.0，全靠泄漏。 */
    let iTime = -1;
    if (cfg.mode === 'surv') iTime = pick(cfg.time, '时间变量名');
    else if (cfg.time && colIdx[cfg.time] != null) iTime = colIdx[cfg.time];

    const y = new Float64Array(body.length);
    const time = new Float64Array(body.length);
    const status = new Int8Array(body.length);
    const keep = [];
    let badY = 0, badTime = 0;

    for (let i = 0; i < body.length; i++) {
      const yo = toNum(body[i][iOut]);
      if (!isFinite(yo)) { badY++; continue; }
      if (cfg.mode === 'surv') {
        const tt = toNum(body[i][iTime]);
        if (!isFinite(tt) || tt <= 0) { badTime++; continue; }
        time[keep.length] = tt;
        status[keep.length] = yo > 0 ? 1 : 0;
      }
      y[keep.length] = yo;
      keep.push(i);
    }
    if (keep.length < 8) {
      throw new Error('有效样本只有 ' + keep.length + ' 行。结局列必须是数值'
        + (cfg.mode === 'surv' ? '，时间列必须是正数' : '') + '。');
    }

    // ---- 特征列 ----
    const featIdx = [];
    for (let j = 0; j < head.length; j++) {
      if (!head[j]) continue;
      if (j === iOut) continue;
      if (j === iTime && !cfg.includeTime) continue;
      featIdx.push(j);
    }
    if (!featIdx.length) throw new Error('除结局/时间外没有可用的特征列');
    if (featIdx.length > 40) throw new Error('特征有 ' + featIdx.length + ' 列，超过 40 列，先做特征筛选');

    const names = [], cols = [], cat = [], levels = [], display = [];
    const imputed = [];

    for (const j of featIdx) {
      const raw = body.map((r, k) => ({ v: r[j], k }));
      const vals = [];
      let numeric = 0, filled = 0;
      raw.forEach((o) => {
        const s = String(o.v == null ? '' : o.v).trim();
        if (!s || NA_RE.test(s)) { filled++; return; }
        if (isFinite(toNum(o.v))) numeric++;
      });
      const nonEmpty = raw.length - filled;
      const isNum = nonEmpty > 0 && numeric / nonEmpty >= 0.95;
      const n = keep.length;
      const arr = new Float64Array(n);
      const disp = new Array(n);
      const lv = [];
      const lvMap = Object.create(null);

      if (isNum) {
        let miss = 0;
        const tmp = new Float64Array(n);
        for (let a = 0; a < n; a++) {
          const v = toNum(body[keep[a]][j]);
          if (!isFinite(v)) { miss++; tmp[a] = NaN; } else tmp[a] = v;
        }
        const ok = Array.from(tmp).filter((x) => isFinite(x)).sort((p, q) => p - q);
        const med = ok.length ? ok[Math.floor(ok.length / 2)] : 0;
        for (let a = 0; a < n; a++) {
          arr[a] = isFinite(tmp[a]) ? tmp[a] : med;
          disp[a] = isFinite(tmp[a]) ? tmp[a] : med;
        }
        if (miss) imputed.push(head[j] + '（中位数补 ' + miss + ' 个）');
        cat.push(false);
        levels.push(null);
      } else {
        for (let a = 0; a < n; a++) {
          let s = String(body[keep[a]][j] == null ? '' : body[keep[a]][j]).trim();
          if (!s || NA_RE.test(s)) s = '(缺失)';
          if (lvMap[s] == null) { lvMap[s] = lv.length; lv.push(s); }
          arr[a] = lvMap[s];
          disp[a] = s;
        }
        cat.push(true);
        levels.push(lv);
      }
      /* 整数水平 ≤6 的列按分类画（celltype=1..4、prior=0/10），否则按连续。
       * 这条规则对 veteran 这类编码型临床数据够用；连续型但取值很少的指标
       * （比如 0/1 的合并症）也会被当分类，图上会显示成离散的点，不影响计算。 */
      if (isNum) {
        const uniq = Array.from(new Set(Array.from(arr)));
        if (uniq.length <= 6 && uniq.every((v) => Math.abs(v - Math.round(v)) < 1e-9)) {
          cat[cat.length - 1] = true;
          levels[levels.length - 1] = uniq.sort((a, b) => a - b).map((v) => String(v));
        }
      }
      names.push(head[j]);
      cols.push(arr);
      display.push(disp);
    }

    const yUniq = Array.from(new Set(Array.from(y))).sort((a, b) => a - b);

    return {
      n: keep.length,
      p: names.length,
      names, cols, cat, levels, display,
      y, time, status,
      yKind: yUniq.length === 2 ? 'bin' : (yUniq.length <= 8 ? 'multi' : 'reg'),
      yLevels: yUniq,
      mode: cfg.mode === 'surv' ? 'surv' : 'xgb',
      dropped: badY, droppedTime: badTime,
      imputed,
      outcomeName: head[iOut],
      timeName: iTime >= 0 ? head[iTime] : '',
      includeTime: !!cfg.includeTime,
    };
  }

  /* ============================ 回归树（GBDT 用） ============================ */
  const BINS = 16;
  const buf = {
    cnt: new Float64Array(BINS), s1: new Float64Array(BINS), s2: new Float64Array(BINS),
  };

  function meanOf(y, idx) {
    let s = 0;
    for (const i of idx) s += y[i];
    return idx.length ? s / idx.length : 0;
  }

  /* 叶子是「残差均值」，建树时先不乘学习率，由调用方乘一次，
   * 免得叶值、SHAP、预测三处各乘一次导致量纲不一致。 */
  function buildTree(cols, target, idx, cfg, rnd, depth) {
    const m = idx.length;
    const mean = meanOf(target, idx);
    const leaf = { v: mean, cover: m };
    if (m < cfg.minLeaf * 2 || depth >= cfg.maxDepth) return leaf;

    let sy = 0, sy2 = 0;
    for (const i of idx) { const t = target[i]; sy += t; sy2 += t * t; }
    const sseP = sy2 - sy * sy / m;
    if (sseP < 1e-12) return leaf;

    const p = cols.length;
    let feats;
    const nTry = Math.min(p, Math.max(1, cfg.mtry));
    if (nTry >= p) {
      feats = Array.from({ length: p }, (_, j) => j);
    } else {
      const pool = Array.from({ length: p }, (_, j) => j);
      feats = [];
      for (let k = 0; k < nTry; k++) {
        const r = k + Math.floor(rnd() * (p - k));
        const t = pool[k]; pool[k] = pool[r]; pool[r] = t;
        feats.push(pool[k]);
      }
    }

    let best = null;
    for (const f of feats) {
      const col = cols[f];
      let lo = Infinity, hi = -Infinity;
      for (const i of idx) {
        const v = col[i];
        if (v < lo) lo = v;
        if (v > hi) hi = v;
      }
      if (!(hi > lo)) continue;
      const step = (hi - lo) / BINS;
      buf.cnt.fill(0); buf.s1.fill(0); buf.s2.fill(0);
      for (const i of idx) {
        let b = Math.floor((col[i] - lo) / step);
        if (b < 0) b = 0; else if (b >= BINS) b = BINS - 1;
        const t = target[i];
        buf.cnt[b]++; buf.s1[b] += t; buf.s2[b] += t * t;
      }
      let lc = 0, ls = 0, lq = 0;
      for (let b = 0; b < BINS - 1; b++) {
        lc += buf.cnt[b]; ls += buf.s1[b]; lq += buf.s2[b];
        const rc = m - lc;
        if (lc < cfg.minLeaf || rc < cfg.minLeaf) continue;
        const sseL = lq - ls * ls / lc;
        const rs = sy - ls;
        const sseR = (sy2 - lq) - rs * rs / rc;
        const gain = sseP - sseL - sseR;
        if (!best || gain > best.gain) best = { gain, f, thr: lo + step * (b + 1) };
      }
    }
    if (!best || best.gain <= 1e-10) return leaf;

    const L = [], R = [];
    for (const i of idx) (cols[best.f][i] <= best.thr ? L : R).push(i);
    if (!L.length || !R.length) return leaf;
    return {
      f: best.f, thr: best.thr, cover: m,
      l: buildTree(cols, target, L, cfg, rnd, depth + 1),
      r: buildTree(cols, target, R, cfg, rnd, depth + 1),
    };
  }

  function treePredict(node, cols, i) {
    let nd = node;
    while (nd.f != null) nd = cols[nd.f][i] <= nd.thr ? nd.l : nd.r;
    return nd.v;
  }

  /* 把叶值整体乘一个系数（学习率）：建树时是残差均值，乘完才是"这棵树贡献的增量" */
  function scaleLeaves(node, k) {
    if (node.f == null) { node.v *= k; return; }
    scaleLeaves(node.l, k);
    scaleLeaves(node.r, k);
  }

  /* ============================ 评估口径 ============================ */
  /* 训练集上算 AUC/R² 会给 0.99（树能背下训练集），报出去等于骗人。
   * 改成 K 折交叉验证：折外预测池化后算指标，既不用额外留出一大块样本，
   * 也比单次 30% 留出稳（veteran 只有 9 个删失，单次留出会抽到 2–3 个，
   * AUC 能在 0.4 和 0.9 之间随机跳）。 */
  function cvMetric(data, cfg) {
    const n = data.n;
    const K = n >= 60 ? 5 : 3;
    const rnd = mulberry32((cfg.seed || 1) + 991);
    const idx = Array.from({ length: n }, (_, i) => i);
    const byCls = Object.create(null);
    idx.forEach((i) => { const k = data.y[i] > 0.5 ? 'p' : 'n'; (byCls[k] = byCls[k] || []).push(i); });
    const fold = new Int8Array(n).fill(-1);
    Object.keys(byCls).forEach((k) => {
      const a = byCls[k].slice();
      for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(rnd() * (i + 1)); const t = a[i]; a[i] = a[j]; a[j] = t; }
      a.forEach((v, i) => { fold[v] = i % K; });
    });
    idx.forEach((i) => { if (fold[i] < 0) fold[i] = i % K; });

    const oof = new Float64Array(n).fill(NaN);
    const lr = +cfg.lr || 0.08;
    const nt = Math.max(10, Math.min(600, +cfg.ntree || 100));
    const tcfg = {
      maxDepth: Math.max(1, Math.min(6, +cfg.maxDepth || 3)),
      minLeaf: Math.max(1, +cfg.minLeaf || 5),
      mtry: Math.max(1, Math.round(Math.sqrt(data.p))),
    };
    for (let f = 0; f < K; f++) {
      const train = idx.filter((i) => fold[i] !== f);
      const test = idx.filter((i) => fold[i] === f);
      if (!train.length || !test.length) continue;
      const base = meanOf(data.y, train);
      const predT = new Float64Array(n).fill(base);
      const resid = new Float64Array(n);
      const r2rnd = mulberry32((cfg.seed || 1) + 7 + f);
      const trees = [];
      for (let t = 0; t < nt; t++) {
        for (let i = 0; i < n; i++) resid[i] = data.y[i] - predT[i];
        const bs = [];
        for (const i of train) if (r2rnd() < 0.8) bs.push(i);
        if (bs.length < tcfg.minLeaf * 2) bs.push(...train);
        const tr = buildTree(data.cols, resid, bs, tcfg, r2rnd, 0);
        scaleLeaves(tr, lr);
        trees.push(tr);
        for (const i of train) predT[i] += treePredict(tr, data.cols, i);
      }
      test.forEach((i) => {
        let v = base;
        for (const tr of trees) v += treePredict(tr, data.cols, i);
        oof[i] = v;
      });
    }
    const yv = [], pv = [];
    for (let i = 0; i < n; i++) if (isFinite(oof[i])) { yv.push(data.y[i]); pv.push(oof[i]); }
    if (yv.length < 10) return { key: 'auc', label: 'AUC', value: NaN, note: '' };
    if (data.yKind === 'bin') {
      return { key: 'auc', label: 'AUC', value: auc(yv, pv), note: K + ' 折 CV' };
    }
    return { key: 'r2', label: 'R²', value: r2(yv, pv), note: K + ' 折 CV' };
  }

  /* ============================ GBDT ============================ */  /* ============================ GBDT ============================ */
  function trainGbdt(data, cfg, onTick) {
    const n = data.n;
    const lr = +cfg.lr || 0.08;
    const ntree = Math.max(10, Math.min(600, +cfg.ntree || 100));
    const treeCfg = {
      maxDepth: Math.max(1, Math.min(6, +cfg.maxDepth || 3)),
      minLeaf: Math.max(1, +cfg.minLeaf || 5),
      mtry: Math.max(1, Math.round(Math.sqrt(data.p))),
    };
    const base = meanOf(data.y, Array.from({ length: n }, (_, i) => i));
    const pred = new Float64Array(n).fill(base);
    const resid = new Float64Array(n);
    const idxAll = Array.from({ length: n }, (_, i) => i);
    const trees = [];
    const rnd = mulberry32(cfg.seed || 1);

    for (let t = 0; t < ntree; t++) {
      for (let i = 0; i < n; i++) resid[i] = data.y[i] - pred[i];
      /* 行采样：XGBoost 默认 subsample=1，但小样本全量会让每棵树高度相似，
       * 重要性排序容易被单次划分主导；0.8 是常用折中 */
      const sub = [];
      const frac = 0.8;
      for (let i = 0; i < n; i++) if (rnd() < frac) sub.push(i);
      if (sub.length < treeCfg.minLeaf * 2) for (let i = 0; i < n; i++) sub.push(i);
      const tree = buildTree(data.cols, resid, sub, treeCfg, rnd, 0);
      scaleLeaves(tree, lr);
      trees.push(tree);
      for (let i = 0; i < n; i++) pred[i] += treePredict(tree, data.cols, i);
    }
    if (onTick) onTick(ntree, ntree);

    const predict = (i) => {
      let s = base;
      for (let t = 0; t < trees.length; t++) s += treePredict(trees[t], data.cols, i);
      return s;
    };

    const metric = cvMetric(data, cfg);
    return {
      kind: 'gbdt', trees, base, predict, data,
      ntree, lr, maxDepth: treeCfg.maxDepth, minLeaf: treeCfg.minLeaf,
      metric, tEval: null,
    };
  }

  /* ============================ 生存随机森林 ============================ */
  /* 分裂准则用 log-rank：两组生存曲线差异越大越好。选它而不是 C-index，
   * 是因为 log-rank 只需一次按时间扫描，C-index 要在每个候选切点上重算 O(m²) 对。 */
  function logRank(mask, all, time, status) {
    const m = all.length;
    let o1 = 0, e1 = 0, v = 0;
    let k = 0;
    while (k < m) {
      const t = time[all[k]];
      let j = k;
      while (j < m && time[all[j]] === t) j++;
      let n1 = 0, n0 = 0, dd = 0, d1 = 0;
      for (let q = k; q < m; q++) {
        const id = all[q];
        if (mask[id]) n1++; else n0++;
      }
      for (let q = k; q < m; q++) {
        const id = all[q];
        if (time[id] !== t || status[id] !== 1) continue;
        dd++;
        if (mask[id]) d1++;
      }
      const nn = n1 + n0;
      if (nn > 1 && dd > 0) {
        o1 += d1;
        e1 += dd * n1 / nn;
        v += n1 * n0 * dd * (nn - dd) / (nn * nn * (nn - 1));
      }
      k = j;
    }
    if (!(v > 0)) return 0;
    const z = (o1 - e1);
    return z * z / v;
  }

  /* Nelson–Aalen：叶节点的累积风险在 tEval 处的值 */
  function chfAt(idx, time, status, tEval) {
    const arr = idx.slice().sort((a, b) => time[a] - time[b]);
    let h = 0;
    let i = 0;
    const m = arr.length;
    while (i < m) {
      const t = time[arr[i]];
      if (t > tEval) break;
      let j = i;
      let d = 0;
      while (j < m && time[arr[j]] === t) {
        if (status[arr[j]] === 1) d++;
        j++;
      }
      const atRisk = m - i;
      if (d > 0 && atRisk > 0) h += d / atRisk;
      i = j;
    }
    return h;
  }

  function buildSurvTree(data, idx, cfg, rnd, depth, tEval) {
    const m = idx.length;
    const events = idx.reduce((s, i) => s + (data.status[i] ? 1 : 0), 0);
    const leafVal = () => chfAt(idx, data.time, data.status, tEval);
    if (m < cfg.minLeaf * 2 || depth >= cfg.maxDepth || events < 3) {
      return { v: leafVal(), cover: m };
    }

    const all = idx.slice().sort((a, b) => data.time[a] - data.time[b]);
    const mask = new Int8Array(data.n);
    const p = data.p;
    const nTry = Math.min(p, Math.max(1, cfg.mtry));
    const feats = [];
    if (nTry >= p) {
      for (let j = 0; j < p; j++) feats.push(j);
    } else {
      const pool = Array.from({ length: p }, (_, j) => j);
      for (let k = 0; k < nTry; k++) {
        const r = k + Math.floor(rnd() * (p - k));
        const t = pool[k]; pool[k] = pool[r]; pool[r] = t;
        feats.push(pool[k]);
      }
    }

    let best = null;
    const CUTS = 6;
    for (const f of feats) {
      const col = data.cols[f];
      const vals = idx.map((i) => col[i]).sort((a, b) => a - b);
      const lo = vals[0], hi = vals[vals.length - 1];
      if (!(hi > lo)) continue;
      for (let c = 1; c <= CUTS; c++) {
        const cut = lo + (hi - lo) * c / (CUTS + 1);
        let nl = 0;
        for (const i of idx) {
          const v = col[i] <= cut;
          mask[i] = v ? 1 : 0;
          if (v) nl++;
        }
        if (nl < cfg.minLeaf || m - nl < cfg.minLeaf) continue;
        const s = logRank(mask, all, data.time, data.status);
        if (!best || s > best.score) best = { score: s, f, thr: cut };
      }
    }

    for (const i of idx) mask[i] = 0;
    if (!best || best.score <= 0) return { v: leafVal(), cover: m };

    const L = [], R = [];
    for (const i of idx) (data.cols[best.f][i] <= best.thr ? L : R).push(i);
    if (!L.length || !R.length) return { v: leafVal(), cover: m };
    return {
      f: best.f, thr: best.thr, cover: m,
      l: buildSurvTree(data, L, cfg, rnd, depth + 1, tEval),
      r: buildSurvTree(data, R, cfg, rnd, depth + 1, tEval),
    };
  }

  function trainRsf(data, cfg, onTick) {
    const n = data.n;
    const ntree = Math.max(10, Math.min(600, +cfg.ntree || 100));
    const treeCfg = {
      maxDepth: Math.max(1, Math.min(6, +cfg.maxDepth || 5)),
      minLeaf: Math.max(2, +cfg.minLeaf || 5),
      mtry: Math.max(1, Math.round(Math.sqrt(data.p))),
    };
    /* 评估时间点：默认取训练集生存时间的中位数。RSF 的风险分数是"到 t 为止的累积风险"，
     * 换 t 会让数值整体平移，但变量排序基本稳定；页面上允许改。 */
    const sortedT = Array.from(data.time).sort((a, b) => a - b);
    const tEval = isFinite(+cfg.tEval) && +cfg.tEval > 0
      ? +cfg.tEval
      : sortedT[Math.floor(sortedT.length / 2)];

    const rnd = mulberry32(cfg.seed || 1);
    const trees = [];
    /* OOB 累加：每棵树只对「这轮没被抽到」的样本出预测，最后按出现次数平均。
     * RSF 的 C-index 在训练集上算会到 0.8 以上（每棵树都见过这些样本），
     * 用 OOB 才是这个模型真实的判别力，veteran 上通常在 0.65–0.70。 */
    const oobAcc = new Float64Array(n);
    const oobCnt = new Int32Array(n);
    for (let t = 0; t < ntree; t++) {
      const inBag = new Uint8Array(n);
      const boot = new Array(n);
      for (let i = 0; i < n; i++) { const k = Math.floor(rnd() * n); boot[i] = k; inBag[k] = 1; }
      const tree = buildSurvTree(data, boot, treeCfg, rnd, 0, tEval);
      trees.push(tree);
      for (let i = 0; i < n; i++) {
        if (!inBag[i]) { oobAcc[i] += treePredict(tree, data.cols, i); oobCnt[i]++; }
      }
      if (onTick && (t + 1) % 10 === 0) onTick(t + 1, ntree);
    }

    const predict = (i) => {
      let s = 0;
      for (let t = 0; t < trees.length; t++) s += treePredict(trees[t], data.cols, i);
      return s / trees.length;
    };
    const risk = new Float64Array(n);
    const oobRisk = new Float64Array(n);
    for (let i = 0; i < n; i++) {
      risk[i] = predict(i);
      oobRisk[i] = oobCnt[i] ? oobAcc[i] / oobCnt[i] : risk[i];
    }

    return {
      kind: 'rsf', trees, base: 0, predict, data,
      ntree, maxDepth: treeCfg.maxDepth, minLeaf: treeCfg.minLeaf, tEval,
      metric: { key: 'cindex', label: 'C-index', value: cindex(data.time, data.status, oobRisk), note: 'OOB' },
    };
  }

  /* ============================ 指标 ============================ */
  function auc(y, score) {
    const pos = [], neg = [];
    for (let i = 0; i < y.length; i++) (y[i] > 0.5 ? pos : neg).push(score[i]);
    if (!pos.length || !neg.length) return NaN;
    let s = 0;
    for (const a of pos) for (const b of neg) s += a > b ? 1 : (a === b ? 0.5 : 0);
    return s / (pos.length * neg.length);
  }

  function r2(y, pred) {
    let m = 0;
    for (let i = 0; i < y.length; i++) m += y[i];
    m /= y.length;
    let ss = 0, st = 0;
    for (let i = 0; i < y.length; i++) {
      ss += (y[i] - pred[i]) * (y[i] - pred[i]);
      st += (y[i] - m) * (y[i] - m);
    }
    return st > 0 ? 1 - ss / st : NaN;
  }

  /* C-index：风险高的人应该更早发生事件。只统计"可比对"（早的那个发生了事件）的对。 */
  function cindex(time, status, risk) {
    let conc = 0, tot = 0;
    const n = time.length;
    for (let i = 0; i < n; i++) {
      if (!status[i]) continue;
      for (let j = 0; j < n; j++) {
        if (i === j || time[j] <= time[i]) continue;
        tot++;
        if (risk[i] > risk[j]) conc++;
        else if (risk[i] === risk[j]) conc += 0.5;
      }
    }
    return tot ? conc / tot : NaN;
  }

  /* ============================ TreeSHAP ============================ */
  const factMemo = [1];
  function fact(k) {
    while (factMemo.length <= k) factMemo.push(factMemo[factMemo.length - 1] * factMemo.length);
    return factMemo[k];
  }

  /* 单棵树对样本 i 的 SHAP 值（累加到 out 上）。
   *
   * 权重用 1/(d·C(d-1,s))，d = 这棵树路径上的**唯一特征数**，不是总特征数 M。
   * 推导：Shapley 公式里 S 要遍历所有 M 个特征的子集，但树对 x 的输出只依赖路径上
   * 那 d 个特征，路径外的特征取不取都不改变 E(S)。把"路径外随便取几个"的组合数
   * 加进权重求和后，恰好收敛成 1/(d·C(d-1,s))。用 M 代 d 会让 Σφ 只有 f−E 的一小部分
   * （d=2、M=6 时正好差 5 倍），可加性直接崩。 */
  const wCache = [];
  function weightsFor(d) {
    if (wCache[d]) return wCache[d];
    const w = new Float64Array(d);
    for (let s = 0; s < d; s++) w[s] = 1 / (d * comb(d - 1, s));
    wCache[d] = w;
    return w;
  }

  function treeShap(tree, data, i, out) {
    const cols = data.cols;
    // 1) 取路径与唯一特征
    const featPos = new Int16Array(data.p).fill(-1);
    const uniq = [];
    let nd = tree;
    while (nd.f != null) {
      if (featPos[nd.f] < 0) { featPos[nd.f] = uniq.length; uniq.push(nd.f); }
      nd = cols[nd.f][i] <= nd.thr ? nd.l : nd.r;
    }
    const d = uniq.length;
    if (!d) return;
    const size = 1 << d;
    const w = weightsFor(d);

    // 2) 对所有子集算 E[f|x_S]
    const E = new Float64Array(size);
    for (let mask = 0; mask < size; mask++) E[mask] = expect(tree, mask, featPos, cols, i);

    // 3) 按 Shapley 权重分配
    for (let k = 0; k < d; k++) {
      const bit = 1 << k;
      let phi = 0;
      for (let mask = 0; mask < size; mask++) {
        if (mask & bit) continue;
        let s = 0;
        for (let t = 0; t < d; t++) if (mask & (1 << t)) s++;
        phi += w[s] * (E[mask | bit] - E[mask]);
      }
      out[uniq[k]] += phi;
    }
  }

  /* E[f | x_S]：特征在 S 里就按 x 的方向走，否则按两侧样本数加权。
   * 这正是 path-dependent TreeSHAP 的定义（Petersen/Lundberg），不是采样近似。
   * 用显式栈而不是递归：树深可能到 6，递归没问题，但栈能让"权重"这件事写得更直白。 */
  function expect(node, mask, featPos, cols, i) {
    let acc = 0;
    const st = [[node, 1]];
    while (st.length) {
      const [cur, weight] = st.pop();
      if (cur.f == null) { acc += weight * cur.v; continue; }
      const pos = featPos[cur.f];
      if (pos >= 0 && ((mask >> pos) & 1)) {
        st.push([cols[cur.f][i] <= cur.thr ? cur.l : cur.r, weight]);
      } else {
        const cw = cur.l.cover + cur.r.cover;
        st.push([cur.l, weight * cur.l.cover / cw]);
        st.push([cur.r, weight * cur.r.cover / cw]);
      }
    }
    return acc;
  }

  /* 树的全局期望：从根按两侧覆盖数递归加权。等价于 E[f_t(X)]（path-dependent 口径）。 */
  function treeExpect(node) {
    if (node.f == null) return node.v;
    if (node._e != null) return node._e;
    const cw = node.l.cover + node.r.cover;
    const v = cw > 0 ? (node.l.cover * treeExpect(node.l) + node.r.cover * treeExpect(node.r)) / cw : node.v;
    node._e = v;
    return v;
  }

  /* 全样本 SHAP 矩阵。返回 Float64Array(n × p) 扁平，行优先。 */
  function shapMatrix(model, onTick) {
    const data = model.data;
    const n = data.n, p = data.p;
    const phi = new Float64Array(n * p);
    const tmp = new Float64Array(p);
    const T = model.trees.length;
    for (let i = 0; i < n; i++) {
      tmp.fill(0);
      for (let t = 0; t < T; t++) treeShap(model.trees[t], data, i, tmp);
      for (let j = 0; j < p; j++) phi[i * p + j] = tmp[j];
      if (onTick && (i + 1) % 20 === 0) onTick(i + 1, n);
    }
    /* φ0 必须用「每棵树按 cover 加权的根期望」相加，不能用样本平均预测：
     * path-dependent SHAP 的基准是模型在训练分布下的条件期望，而 bootstrap 之后
     * 样本平均与 cover 加权平均并不相等（差多少取决于重抽样）。用错会让
     * Σφ + φ0 = f(x) 差出好几倍——这张卡的每个数都要经得起这个恒等式。
     * GBDT 的初始分数（base_score）在树外，单独加；RSF 每棵树等权，除以 T。 */
    let base = model.kind === 'rsf' ? 0 : (model.base || 0);
    for (let t = 0; t < T; t++) base += treeExpect(model.trees[t]);
    /* RSF 的预测是「各树叶值的平均」，而各树 φ 相加得到的是总和，
     * 两者差一个 T 倍。这里统一到平均口径，否则 base+Σφ 会比 f(x) 大 T 倍。 */
    if (model.kind === 'rsf') {
      base /= T;
      for (let k = 0; k < phi.length; k++) phi[k] /= T;
    }
    return { phi, base, n, p };
  }

  function comb(n, k) {
    if (k < 0 || k > n) return 1;
    k = Math.min(k, n - k);
    let r = 1;
    for (let i = 0; i < k; i++) r = r * (n - i) / (i + 1);
    return r;
  }

  /* ============================ 汇总 ============================ */
  function summarize(model, sm) {
    const data = model.data;
    const n = data.n, p = data.p;
    const phi = sm.phi;
    const meanAbs = new Float64Array(p);
    const meanSigned = new Float64Array(p);
    for (let j = 0; j < p; j++) {
      let s = 0, sa = 0;
      for (let i = 0; i < n; i++) { const v = phi[i * p + j]; s += v; sa += Math.abs(v); }
      meanAbs[j] = sa / n;
      meanSigned[j] = s / n;
    }
    const order = Array.from({ length: p }, (_, j) => j)
      .sort((a, b) => meanAbs[b] - meanAbs[a]);
    return { phi, base: sm.base, meanAbs, meanSigned, order, n, p };
  }

  root.SHAPM = {
    parse, trainGbdt, trainRsf, shapMatrix, summarize, treeShap,
    auc, r2, cindex, chfAt, treeExpect, mulberry32, toNum,
  };
})(typeof globalThis !== 'undefined' ? globalThis : this);
