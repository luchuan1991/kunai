/* 缺失值插补内核：链式方程多重插补（MICE）+ 三种分布诊断图（SVG）
 *
 * 算法：每列依次以其馀变量为预测变量迭代 5 轮，八种方法对应八种拟合方式：
 *   pmm / midastouch —— 线性回归预测 + 从观测值里挑 donor
 *   norm             —— 线性回归 + 残差噪声
 *   quadr            —— 含中心化二次项的回归
 *   cart / rf        —— 回归树 / 随机森林（分类变量走分类树、投票）
 *   logreg           —— 多项 logistic（softmax + 梯度）
 *   sample           —— 忽略协变量，从观测值随机抽
 * 连续变量的插补值统一截断到观测区间内，避免小样本回归外推出现荒谬值。
 */
(function (root) {
  'use strict';

  const METHODS = [
    ['pmm', 'pmm（预测均值匹配）'],
    ['midastouch', 'midastouch（加权 donor）'],
    ['cart', 'cart（回归树）'],
    ['rf', 'rf（随机森林）'],
    ['norm', 'norm（回归加噪声）'],
    ['quadr', 'quadr（二次项回归）'],
    ['sample', 'sample（随机抽观测值）'],
    ['logreg', 'logreg（逻辑回归，二分类）'],
  ];

  /* ---------------- 基础 ---------------- */
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  const r1 = (v) => Math.round(v * 10) / 10;
  const mean = (a) => a.reduce((s, v) => s + v, 0) / a.length;
  function sd(a) {
    if (a.length < 2) return 0;
    const m = mean(a);
    return Math.sqrt(a.reduce((s, v) => s + (v - m) * (v - m), 0) / (a.length - 1));
  }
  function quantile(sorted, q) {
    if (!sorted.length) return 0;
    const pos = (sorted.length - 1) * q, b = Math.floor(pos), r = pos - b;
    return sorted[b + 1] !== undefined ? sorted[b] + r * (sorted[b + 1] - sorted[b]) : sorted[b];
  }
  function makeRng(seed) {
    let s = seed >>> 0;
    return function () {
      s = (s + 0x6D2B79F5) >>> 0;
      let t = s;
      t = Math.imul(t ^ (t >>> 15), t | 1);
      t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  function rnorm(R) {
    let u = 0, v = 0;
    while (u === 0) u = R();
    while (v === 0) v = R();
    return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v);
  }

  /* ---------------- 线性代数 ---------------- */
  function solveLin(A, b) {
    const n = b.length, M = A.map((r, i) => r.concat([b[i]]));
    for (let i = 0; i < n; i++) {
      let p = i;
      for (let k = i + 1; k < n; k++) if (Math.abs(M[k][i]) > Math.abs(M[p][i])) p = k;
      if (Math.abs(M[p][i]) < 1e-12) continue;
      const tmp = M[i]; M[i] = M[p]; M[p] = tmp;
      const piv = M[i][i];
      for (let k = i + 1; k < n; k++) {
        const f = M[k][i] / piv;
        if (!f) continue;
        for (let j = i; j <= n; j++) M[k][j] -= f * M[i][j];
      }
    }
    const x = new Array(n).fill(0);
    for (let i = n - 1; i >= 0; i--) {
      let s = M[i][n];
      for (let j = i + 1; j < n; j++) s -= M[i][j] * x[j];
      x[i] = Math.abs(M[i][i]) < 1e-12 ? 0 : s / M[i][i];
    }
    return x;
  }
  function ols(X, y, lambda) {
    const p = X[0].length;
    const A = Array.from({ length: p }, () => new Array(p).fill(0));
    const b = new Array(p).fill(0);
    for (let i = 0; i < X.length; i++) {
      const xi = X[i];
      for (let j = 0; j < p; j++) {
        b[j] += xi[j] * y[i];
        for (let k = 0; k < p; k++) A[j][k] += xi[j] * xi[k];
      }
    }
    for (let j = 1; j < p; j++) A[j][j] += (lambda === undefined ? 1e-6 : lambda);
    return solveLin(A, b);
  }
  const predictLin = (beta, X) => X.map((x) => x.reduce((s, v, j) => s + v * beta[j], 0));

  /* ---------------- 树与森林 ---------------- */
  function buildTree(X, y, idx, depth, opt, R) {
    const leafVal = (ids) => {
      if (opt.task === 'clf') {
        const cnt = new Map();
        ids.forEach((i) => cnt.set(y[i], (cnt.get(y[i]) || 0) + 1));
        let best = null, bv = -1;
        cnt.forEach((v, k) => { if (v > bv || (v === bv && best !== null && k < best)) { bv = v; best = k; } });
        return best;
      }
      return mean(ids.map((i) => y[i]));
    };
    if (depth >= opt.maxDepth || idx.length < 2 * opt.minLeaf) return { leaf: true, v: leafVal(idx) };
    const p = X[0].length;
    let feats = [];
    if (opt.mtry >= p - 1) { for (let j = 1; j < p; j++) feats.push(j); }
    else {
      const pool = [];
      for (let j = 1; j < p; j++) pool.push(j);
      while (feats.length < opt.mtry && pool.length) feats.push(pool.splice(Math.floor(R() * pool.length), 1)[0]);
    }
    const impurity = (ids) => {
      if (opt.task === 'clf') {
        const cnt = new Map();
        ids.forEach((i) => cnt.set(y[i], (cnt.get(y[i]) || 0) + 1));
        let g = 1;
        cnt.forEach((v) => { const q = v / ids.length; g -= q * q; });
        return g * ids.length;
      }
      const m = mean(ids.map((i) => y[i]));
      return ids.reduce((s, i) => s + (y[i] - m) * (y[i] - m), 0);
    };
    let best = null;
    for (const j of feats) {
      const vals = [...new Set(idx.map((i) => X[i][j]))].sort((a, b) => a - b);
      for (let k = 0; k < vals.length - 1; k++) {
        const thr = (vals[k] + vals[k + 1]) / 2;
        const L = [], Rr = [];
        for (const i of idx) (X[i][j] <= thr ? L : Rr).push(i);
        if (L.length < opt.minLeaf || Rr.length < opt.minLeaf) continue;
        const sc = impurity(L) + impurity(Rr);
        if (!best || sc < best.sc) best = { sc, j, thr, L, R: Rr };
      }
    }
    if (!best) return { leaf: true, v: leafVal(idx) };
    return {
      leaf: false, j: best.j, thr: best.thr,
      L: buildTree(X, y, best.L, depth + 1, opt, R),
      R: buildTree(X, y, best.R, depth + 1, opt, R),
    };
  }
  function treePredict(node, x) {
    let n = node;
    while (!n.leaf) n = x[n.j] <= n.thr ? n.L : n.R;
    return n.v;
  }
  function cartFit(X, y, task, R) {
    return buildTree(X, y, [...X.keys()], 0, { task, maxDepth: 5, minLeaf: 3, mtry: X[0].length - 1 }, R);
  }
  function rfFit(X, y, task, R, nTrees) {
    const trees = [], n = X.length, p = X[0].length;
    const mtry = Math.max(1, Math.ceil(Math.sqrt(p - 1)));
    for (let t = 0; t < (nTrees || 40); t++) {
      const idx = [];
      for (let i = 0; i < n; i++) idx.push(Math.floor(R() * n));
      trees.push(buildTree(X, y, idx, 0, { task, maxDepth: 6, minLeaf: 2, mtry }, R));
    }
    return trees;
  }
  function rfPredict(trees, X, task) {
    return X.map((x) => {
      const vs = trees.map((t) => treePredict(t, x));
      if (task === 'reg') return mean(vs);
      const cnt = new Map();
      vs.forEach((v) => cnt.set(v, (cnt.get(v) || 0) + 1));
      let best = null, bv = -1;
      cnt.forEach((v, k) => { if (v > bv) { bv = v; best = k; } });
      return best;
    });
  }

  /* ---------------- 多项 logistic ---------------- */
  function softmax(z) {
    const mx = Math.max.apply(null, z);
    const e = z.map((v) => Math.exp(v - mx));
    const s = e.reduce((a, b) => a + b, 0);
    return e.map((v) => v / s);
  }
  function logitFit(X, y, K) {
    const p = X[0].length;
    const W = Array.from({ length: K }, () => new Array(p).fill(0));
    for (let it = 0; it < 260; it++) {
      const g = Array.from({ length: K }, () => new Array(p).fill(0));
      for (let i = 0; i < X.length; i++) {
        const pr = softmax(W.map((w) => w.reduce((s, v, j) => s + v * X[i][j], 0)));
        for (let k = 0; k < K; k++) {
          const d = pr[k] - (y[i] === k ? 1 : 0);
          for (let j = 0; j < p; j++) g[k][j] += d * X[i][j];
        }
      }
      const lr = 0.5 / (1 + it * 0.03);
      for (let k = 0; k < K; k++) for (let j = 0; j < p; j++) W[k][j] -= lr * (g[k][j] / X.length + 2e-3 * W[k][j]);
    }
    return { W, K };
  }
  function logitProb(model, x) {
    return softmax(model.W.map((w) => w.reduce((s, v, j) => s + v * x[j], 0)));
  }

  /* ---------------- 数据准备 ---------------- */
  const isNA = (v) => v === null || v === undefined || String(v).trim() === ''
    || /^(na|nan|null|\.)$/i.test(String(v).trim());
  function toNum(v) {
    if (typeof v === 'number') return v;
    const n = parseFloat(String(v).replace(/,/g, ''));
    return isNaN(n) ? null : n;
  }
  function fmtNum(v) {
    if (!isFinite(v)) return '';
    const r = Math.round(v * 1e6) / 1e6;
    return String(r);
  }

  function parse(rows) {
    if (!rows || rows.length < 3) throw new Error('至少要 3 行（表头 + 2 个样本）');
    const head = (rows[0] || []).map((h) => String(h == null ? '' : h).trim());
    const body = rows.slice(1).filter((r) => r.some((v) => !isNA(v)));
    if (body.length < 3) throw new Error('有效样本不足 3 个');
    const data = body.map((r) => head.map((_, j) => {
      const v = r[j];
      if (isNA(v)) return null;
      if (j === 0) return String(v);
      const n = toNum(v);
      return n === null ? String(v) : n;
    }));
    /* 第一列全为字符串且互不相同时当 ID 列，不参与插补 */
    let idCol = -1;
    if (data.every((r) => typeof r[0] === 'string')) {
      const s = new Set(data.map((r) => r[0]));
      if (s.size === data.length) idCol = 0;
    }
    const types = [], levels = [];
    for (let c = 0; c < head.length; c++) {
      if (c === idCol) { types[c] = 'id'; levels[c] = null; continue; }
      const nonNull = data.map((r) => r[c]).filter((v) => v !== null);
      const uniq = [...new Set(nonNull)].sort((a, b) => (a > b ? 1 : -1));
      const allNum = nonNull.length > 0 && nonNull.every((v) => typeof v === 'number');
      const allInt = allNum && nonNull.every((v) => Number.isInteger(v));
      if (allInt && uniq.length >= 2 && uniq.length <= 6) { types[c] = 'cat'; levels[c] = uniq; }
      else { types[c] = 'num'; levels[c] = null; }
    }
    const missCols = [];
    for (let c = 0; c < head.length; c++) {
      if (c === idCol) continue;
      if (data.some((r) => r[c] === null)) missCols.push(c);
    }
    if (!missCols.length) throw new Error('这份数据没有缺失值，不需要插补');
    return { head, data, types, levels, idCol, missCols, n: data.length };
  }

  function designRow(row, predCols, levels) {
    const x = [1];
    for (const c of predCols) {
      const lv = levels[c];
      if (lv) { for (let k = 1; k < lv.length; k++) x.push(row[c] === lv[k] ? 1 : 0); }
      else { const n = toNum(row[c]); x.push(n === null ? 0 : n); }
    }
    return x;
  }

  /* ---------------- MICE ---------------- */
  function mice(prep, opts, seed) {
    const R = makeRng(seed);
    const { types, levels, idCol, data } = prep;
    const nc = prep.head.length, nr = data.length;
    const missCols = prep.missCols;
    const imp = data.map((r) => r.slice());

    /* 初始填充：从该列观测值里随机抽 */
    missCols.forEach((c) => {
      const obs = data.map((r) => r[c]).filter((v) => v !== null);
      for (let i = 0; i < nr; i++) if (imp[i][c] === null) imp[i][c] = obs[Math.floor(R() * obs.length)];
    });

    const method = opts.method || 'pmm';
    const maxit = opts.maxit || 5;
    for (let it = 0; it < maxit; it++) {
      for (const c of missCols) {
        const missIdx = [], obsIdx = [];
        for (let i = 0; i < nr; i++) (data[i][c] === null ? missIdx : obsIdx).push(i);
        if (!missIdx.length || obsIdx.length < 3) continue;

        const predCols = [];
        for (let k = 0; k < nc; k++) if (k !== c && k !== idCol) predCols.push(k);
        const Xall = imp.map((r) => designRow(r, predCols, levels));
        const y = imp.map((r) => r[c]);
        const Xo = obsIdx.map((i) => Xall[i]), yo = obsIdx.map((i) => y[i]);
        const Xm = missIdx.map((i) => Xall[i]);
        const isCat = types[c] === 'cat';
        let vals = [];

        if (method === 'sample') {
          for (let k = 0; k < missIdx.length; k++) vals.push(yo[Math.floor(R() * yo.length)]);
        } else if (isCat) {
          if (method === 'cart') { const tr = cartFit(Xo, yo, 'clf', R); vals = Xm.map((x) => treePredict(tr, x)); }
          else if (method === 'rf') { const fs = rfFit(Xo, yo, 'clf', R, 40); vals = rfPredict(fs, Xm, 'clf'); }
          else {
            const lv = levels[c];
            const yi = yo.map((v) => Math.max(0, lv.indexOf(v)));
            const model = logitFit(Xo, yi, lv.length);
            vals = Xm.map((x) => {
              const pr = logitProb(model, x);
              let u = R(), acc = 0;
              for (let k = 0; k < pr.length; k++) { acc += pr[k]; if (u <= acc) return lv[k]; }
              return lv[lv.length - 1];
            });
          }
        } else if (method === 'pmm' || method === 'midastouch') {
          const beta = ols(Xo, yo, 1e-6);
          const yh = predictLin(beta, Xo), yhm = predictLin(beta, Xm);
          vals = yhm.map((pv) => {
            const d = obsIdx.map((_, k) => ({ d: Math.abs(yh[k] - pv), y: yo[k] }))
              .sort((a, b) => a.d - b.d).slice(0, 5);
            if (method === 'midastouch') {
              const w = d.map((o) => 1 / Math.sqrt(o.d * o.d + 1e-6));
              const sw = w.reduce((a, b) => a + b, 0);
              let u = R() * sw, acc = 0;
              for (let k = 0; k < d.length; k++) { acc += w[k]; if (u <= acc) return d[k].y; }
              return d[0].y;
            }
            return d[Math.floor(R() * d.length)].y;
          });
        } else if (method === 'norm') {
          const beta = ols(Xo, yo, 1e-6);
          const yh = predictLin(beta, Xo);
          const s = Math.max(sd(yo.map((v, i) => v - yh[i])), 1e-8);
          vals = predictLin(beta, Xm).map((v) => v + rnorm(R) * s);
        } else if (method === 'quadr') {
          const p = Xo[0].length, cent = [];
          for (let j = 1; j < p; j++) cent.push(mean(Xo.map((r) => r[j])));
          const add = (X) => X.map((r) => {
            const sq = [];
            for (let j = 1; j < p; j++) { const d = r[j] - cent[j - 1]; sq.push(d * d); }
            return r.concat(sq);
          });
          const beta = ols(add(Xo), yo, 1e-3);
          vals = predictLin(beta, add(Xm));
        } else if (method === 'cart') {
          const tr = cartFit(Xo, yo, 'reg', R); vals = Xm.map((x) => treePredict(tr, x));
        } else if (method === 'rf') {
          const fs = rfFit(Xo, yo, 'reg', R, 40); vals = rfPredict(fs, Xm, 'reg');
        } else {
          /* logreg 用在连续变量上，退化为 pmm */
          const beta = ols(Xo, yo, 1e-6);
          const yh = predictLin(beta, Xo), yhm = predictLin(beta, Xm);
          vals = yhm.map((pv) => {
            const d = obsIdx.map((_, k) => ({ d: Math.abs(yh[k] - pv), y: yo[k] }))
              .sort((a, b) => a.d - b.d).slice(0, 5);
            return d[Math.floor(R() * d.length)].y;
          });
        }

        if (!isCat) {
          const obsV = data.map((r) => r[c]).filter((v) => v !== null);
          const lo = Math.min.apply(null, obsV), hi = Math.max.apply(null, obsV);
          vals = vals.map((v) => Math.min(hi, Math.max(lo, v)));
        } else {
          const lv = levels[c];
          vals = vals.map((v) => {
            if (lv.indexOf(v) >= 0) return v;
            let best = lv[0], bd = Infinity;
            lv.forEach((k) => { const d = Math.abs(k - v); if (d < bd) { bd = d; best = k; } });
            return best;
          });
        }
        missIdx.forEach((i, k) => { imp[i][c] = vals[k]; });
      }
    }
    return imp;
  }

  /* 跑 m 个插补集 */
  function run(rows, opts) {
    const prep = parse(rows);
    const m = Math.max(1, Math.min(20, opts.times || 5));
    const t0 = (typeof performance !== 'undefined' ? performance.now() : Date.now());
    const imps = [];
    for (let k = 0; k < m; k++) imps.push(mice(prep, { method: opts.method || 'pmm', maxit: 5 }, 1000 + k * 37));
    const dt = Math.round(((typeof performance !== 'undefined' ? performance.now() : Date.now()) - t0));
    const nMiss = prep.data.reduce((s, r) => s + r.filter((v) => v === null).length, 0);
    return { prep, imps, m, dt, nMiss, method: opts.method || 'pmm' };
  }

  /* ---------------- 绘图 ---------------- */
  const PAL = { raw: '#4a90d9', impA: '#f7d08a', impB: '#d4802a' };
  function mix(a, b, t) {
    const A = [parseInt(a.slice(1, 3), 16), parseInt(a.slice(3, 5), 16), parseInt(a.slice(5, 7), 16)];
    const B = [parseInt(b.slice(1, 3), 16), parseInt(b.slice(3, 5), 16), parseInt(b.slice(5, 7), 16)];
    return 'rgb(' + A.map((v, i) => Math.round(v + (B[i] - v) * t)).join(',') + ')';
  }
  function impColors(m) {
    const out = [];
    for (let i = 0; i < m; i++) out.push(mix(PAL.impA, PAL.impB, m === 1 ? 0.5 : i / (m - 1)));
    return out;
  }
  function fmtTick(v) {
    const a = Math.abs(v);
    if (a >= 1000) return String(Math.round(v));
    if (a >= 100) return v.toFixed(0);
    if (a >= 10) return v.toFixed(1);
    return v.toFixed(2);
  }
  function kde(vals, grid, h) {
    const n = vals.length;
    return grid.map((x) => {
      let s = 0;
      for (let i = 0; i < n; i++) { const d = (x - vals[i]) / h; s += Math.exp(-0.5 * d * d); }
      return s / (n * h * Math.sqrt(2 * Math.PI));
    });
  }

  function fig(R, view, st) {
    const m = R.imps.length;
    const v = st.varIdx;
    const W = Math.max(420, st.width || 720);
    const H = Math.max(280, st.height || 430);
    const title = st.title || '';
    const pad = { l: 74, r: st.legend ? 104 : 26, t: title ? 46 : 20, b: 56 };
    const sq = { x: pad.l, y: pad.t, w: W - pad.l - pad.r, h: H - pad.t - pad.b };
    const p = [];
    p.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial,\'Microsoft YaHei\',sans-serif">');
    p.push('<rect width="' + W + '" height="' + H + '" fill="#fff"/>');

    if (title) {
      p.push('<text x="' + r1(W / 2) + '" y="26" font-size="15" font-weight="600" fill="#2f3444"'
        + ' text-anchor="middle">' + esc(title) + '</text>');
    }
    p.push('<path d="M' + sq.x + ',' + sq.y + ' L' + sq.x + ',' + (sq.y + sq.h)
      + ' L' + (sq.x + sq.w) + ',' + (sq.y + sq.h) + '" fill="none" stroke="#dfe3ec" stroke-width="1"/>');

    const rawVals = R.prep.data.map((r) => toNum(r[v])).filter((x) => x !== null);
    const missed = R.prep.data.map((r, i) => (isNA(r[v]) ? i : -1)).filter((x) => x >= 0);
    const series = [];
    if (st.showRaw !== false) series.push({ label: '0', vals: rawVals, color: PAL.raw, raw: true });
    R.imps.forEach((imp, k) => {
      let vals;
      if (view === 'scatter') vals = missed.map((i) => toNum(imp[i][v])).filter((x) => x !== null);
      else vals = imp.map((r) => toNum(r[v])).filter((x) => x !== null);
      series.push({ label: String(k + 1), vals, color: impColors(m)[k], raw: false });
    });

    if (view === 'scatter') drawScatter(p, sq, series, m, st);
    else if (view === 'box') drawBox(p, sq, series, st);
    else drawDensity(p, sq, series, st);

    /* 轴标题 */
    const varName = R.prep.head[v];
    const xLab = view === 'density' ? varName : (st.xlab || '插补次数（0 = 原始数据）');
    const yLab = view === 'density' ? '密度' : (st.ylab || varName);
    p.push('<text x="' + r1(sq.x + sq.w / 2) + '" y="' + r1(sq.y + sq.h + 42)
      + '" font-size="12" fill="#5d6473" text-anchor="middle">' + esc(xLab) + '</text>');
    if (yLab) {
      p.push('<text x="14" y="' + r1(sq.y + sq.h / 2) + '" font-size="12" fill="#5d6473"'
        + ' text-anchor="middle" transform="rotate(-90 14 ' + r1(sq.y + sq.h / 2) + ')">'
        + esc(yLab) + '</text>');
    }

    if (st.legend !== false) {
      /* 插补列有 m 个，一列一项会把图例撑成 6 行、颜色又是同一色系的渐变，
         扫一眼分不出谁是谁。这里合并成「原始 / 插补」两项——读图本来就只需要
         判断插补值有没有落进原始分布，不需要知道是第几次插补。 */
      const items = series.length > 3
        ? [{ text: '原始观测', color: series[0].color },
          { text: '插补值 (m=' + m + ')', color: series[1].color }]
        : series.map((s) => ({ text: s.raw ? '0 原始' : s.label + ' 插补', color: s.color }));
      const bw = 110, bh = items.length * 17 + 10;
      const bx = W - bw - 8, by = 38;
      p.push('<rect x="' + r1(bx) + '" y="' + by + '" width="' + bw + '" height="' + bh
        + '" rx="5" fill="#fff" stroke="#e6e9f1"/>');
      items.forEach((s, i) => {
        const yy = by + 16 + i * 17;
        p.push('<circle cx="' + r1(bx + 12) + '" cy="' + r1(yy - 3.5) + '" r="3.6" fill="' + s.color + '"/>');
        p.push('<text x="' + r1(bx + 22) + '" y="' + yy + '" font-size="10.5" fill="#5d6473">'
          + esc(s.text) + '</text>');
      });
    }
    p.push('</svg>');
    return p.join('');
  }

  function yTicks(p, sq, lo, hi, fmt) {
    for (let i = 0; i <= 4; i++) {
      const val = lo + (hi - lo) * i / 4;
      const yy = sq.y + sq.h - (val - lo) / (hi - lo) * sq.h;
      p.push('<line x1="' + sq.x + '" y1="' + r1(yy) + '" x2="' + (sq.x + sq.w) + '" y2="' + r1(yy)
        + '" stroke="#f0f2f7" stroke-width="1"/>');
      p.push('<text x="' + r1(sq.x - 8) + '" y="' + r1(yy + 3.5)
        + '" font-size="10.5" fill="#98a1b2" text-anchor="end">' + (fmt ? fmt(val) : fmtTick(val)) + '</text>');
    }
  }

  function drawScatter(p, sq, series, m, st) {
    const all = [].concat.apply([], series.map((s) => s.vals));
    let lo = Math.min.apply(null, all), hi = Math.max.apply(null, all);
    if (hi === lo) { hi += 1; lo -= 1; }
    const padv = (hi - lo) * 0.08;
    lo -= padv; hi += padv;
    const Y = (v) => sq.y + sq.h - (v - lo) / (hi - lo) * sq.h;
    yTicks(p, sq, lo, hi);

    const step = m <= 6 ? 1 : Math.ceil(m / 6);
    for (let k = 0; k <= m; k += step) {
      const xx = sq.x + (k / m) * sq.w;
      p.push('<line x1="' + r1(xx) + '" y1="' + (sq.y + sq.h) + '" x2="' + r1(xx) + '" y2="'
        + (sq.y + sq.h + 4) + '" stroke="#dfe3ec" stroke-width="1"/>');
      p.push('<text x="' + r1(xx) + '" y="' + (sq.y + sq.h + 18)
        + '" font-size="10.5" fill="#98a1b2" text-anchor="middle">' + k + '</text>');
    }
    const R = makeRng(7);
    const jit = (st.jitter == null ? 0.22 : st.jitter) * (sq.w / Math.max(m, 1));
    series.forEach((s, si) => {
      s.vals.forEach((val) => {
        const jx = (R() - 0.5) * 2 * jit;
        /* 抖到绘图区外的点会压住 y 轴刻度（"57.7" 被蓝点盖住），这里夹回区内 4px */
        const xx = Math.min(sq.x + sq.w - 4, Math.max(sq.x + 4, sq.x + (si / m) * sq.w + jx));
        p.push('<circle cx="' + r1(xx) + '" cy="' + r1(Y(val)) + '" r="' + (si === 0 ? 3.2 : 2.9)
          + '" fill="' + s.color + '" fill-opacity="' + (si === 0 ? 0.85 : 0.9) + '"/>');
      });
    });
  }

  function boxStats(vals) {
    const s = vals.slice().sort((a, b) => a - b);
    const q1 = quantile(s, 0.25), q2 = quantile(s, 0.5), q3 = quantile(s, 0.75);
    const iqr = q3 - q1;
    const lo = Math.min.apply(null, s.filter((v) => v >= q1 - 1.5 * iqr));
    const hi = Math.max.apply(null, s.filter((v) => v <= q3 + 1.5 * iqr));
    return { q1, q2, q3, lo, hi };
  }
  function drawBox(p, sq, series, st) {
    const stats = series.map((s) => boxStats(s.vals.length ? s.vals : [0]));
    let lo = Math.min.apply(null, stats.map((s) => s.lo));
    let hi = Math.max.apply(null, stats.map((s) => s.hi));
    if (hi === lo) { hi += 1; lo -= 1; }
    const padv = (hi - lo) * 0.08;
    lo -= padv; hi += padv;
    const Y = (v) => sq.y + sq.h - (v - lo) / (hi - lo) * sq.h;
    yTicks(p, sq, lo, hi);

    const n = series.length, slot = sq.w / n;
    series.forEach((s, i) => {
      const cx = sq.x + slot * i + slot / 2;
      const b = stats[i];
      const bw = Math.min(38, slot * 0.46);
      p.push('<path d="M' + r1(cx) + ',' + r1(Y(b.lo)) + ' L' + r1(cx) + ',' + r1(Y(b.q1))
        + ' M' + r1(cx) + ',' + r1(Y(b.q3)) + ' L' + r1(cx) + ',' + r1(Y(b.hi))
        + ' M' + r1(cx - bw / 2.6) + ',' + r1(Y(b.hi)) + ' L' + r1(cx + bw / 2.6) + ',' + r1(Y(b.hi))
        + ' M' + r1(cx - bw / 2.6) + ',' + r1(Y(b.lo)) + ' L' + r1(cx + bw / 2.6) + ',' + r1(Y(b.lo))
        + '" stroke="' + s.color + '" stroke-width="1.2" fill="none"/>');
      p.push('<rect x="' + r1(cx - bw / 2) + '" y="' + r1(Y(b.q3)) + '" width="' + r1(bw)
        + '" height="' + r1(Math.abs(Y(b.q1) - Y(b.q3))) + '" fill="' + s.color
        + '" fill-opacity="0.28" stroke="' + s.color + '" stroke-width="1.2"/>');
      p.push('<line x1="' + r1(cx - bw / 2) + '" y1="' + r1(Y(b.q2)) + '" x2="' + r1(cx + bw / 2)
        + '" y2="' + r1(Y(b.q2)) + '" stroke="' + s.color + '" stroke-width="2"/>');
      p.push('<text x="' + r1(cx) + '" y="' + (sq.y + sq.h + 18)
        + '" font-size="10.5" fill="#98a1b2" text-anchor="middle">' + i + '</text>');
    });
  }

  function drawDensity(p, sq, series, st) {
    const all = [].concat.apply([], series.map((s) => s.vals));
    let lo = Math.min.apply(null, all), hi = Math.max.apply(null, all);
    if (hi === lo) { hi += 1; lo -= 1; }
    const span = hi - lo;
    lo -= span * 0.15; hi += span * 0.15;
    const ng = 160;
    const grid = Array.from({ length: ng }, (_, i) => lo + (hi - lo) * i / (ng - 1));
    const curves = series.map((s) => {
      const v = s.vals.slice().sort((a, b) => a - b);
      const sdev = sd(v) || 1;
      const iqr = (quantile(v, 0.75) - quantile(v, 0.25)) || sdev;
      const h = Math.max(0.9 * Math.min(sdev, iqr / 1.349) * Math.pow(v.length, -0.2), span * 0.02);
      return kde(v, grid, h);
    });
    const ymax = Math.max.apply(null, [].concat.apply([], curves)) * 1.08 || 1;
    const Y = (v) => sq.y + sq.h - (v / ymax) * sq.h;
    yTicks(p, sq, 0, ymax, (v) => v.toFixed(2));

    for (let i = 0; i <= 4; i++) {
      const val = lo + (hi - lo) * i / 4;
      const xx = sq.x + sq.w * i / 4;
      p.push('<text x="' + r1(xx) + '" y="' + (sq.y + sq.h + 18)
        + '" font-size="10.5" fill="#98a1b2" text-anchor="middle">' + fmtTick(val) + '</text>');
    }
    curves.forEach((cv, i) => {
      const d = cv.map((y, k) => {
        const xx = sq.x + (grid[k] - lo) / (hi - lo) * sq.w;
        return (k === 0 ? 'M' : 'L') + r1(xx) + ',' + r1(Y(y));
      }).join(' ');
      if (i === 0) {
        p.push('<path d="' + d + ' L' + r1(sq.x + sq.w) + ',' + r1(Y(0)) + ' L' + r1(sq.x) + ','
          + r1(Y(0)) + ' Z" fill="' + series[i].color + '" fill-opacity="0.10"/>');
      }
      p.push('<path d="' + d + '" fill="none" stroke="' + series[i].color
        + '" stroke-width="' + (i === 0 ? 2.2 : 1.7) + '"/>');
    });
  }

  /* 结果 CSV：m 个插补集并成宽表 */
  function toCsv(R) {
    const prep = R.prep, m = R.imps.length;
    const cols = [];
    for (let c = 0; c < prep.head.length; c++) if (c !== prep.idCol) cols.push(c);
    const headRow = [prep.idCol >= 0 ? prep.head[prep.idCol] : 'ID'];
    cols.forEach((c) => { for (let k = 0; k < m; k++) headRow.push(prep.head[c] + '_imp' + (k + 1)); });
    const lines = [headRow.join(',')];
    prep.data.forEach((r, i) => {
      const row = [prep.idCol >= 0 ? r[prep.idCol] : ('S' + (i + 1))];
      cols.forEach((c) => {
        for (let k = 0; k < m; k++) {
          const val = R.imps[k][i][c];
          row.push(typeof val === 'number' ? fmtNum(val) : String(val == null ? '' : val));
        }
      });
      lines.push(row.map((x) => (/[",\n]/.test(String(x)) ? '"' + String(x).replace(/"/g, '""') + '"' : x)).join(','));
    });
    return '\ufeff' + lines.join('\n');
  }

  root.IM = {
    METHODS, parse, run, fig, toCsv, esc, r1, mean, sd, quantile,
    impColors, isNA, toNum,
  };
}(typeof window !== 'undefined' ? window : globalThis));
