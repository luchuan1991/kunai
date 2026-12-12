/* 倾向性评分匹配统计核心（纯 JS）
 *
 * 输入：rows[0]=[样本名, 处理(1/0), 协变量...]；协变量支持数值与分类（自动 dummy，首水平为参照）。
 * PS 模型：glm/logistic（IRLS logistic），lasso/ridge（惩罚 Logistic 梯度下降），
 *          randomforest（轻量 bootstrap 树集成）。
 * 匹配：nearest（最邻近，无放回贪心）、exact（协变量精确 + PS 最近）、
 *       optimal（Hungarian 最小总 PS 距离）。
 * 平衡：每个协变量的 Mean(SD)、Median[Min,Max]、绝对标准化差异 ASMD、Welch t 检验 p。
 * p 值复用 corrheat_core.js 的 CH.ibeta（须先加载）。
 */
(function (root) {
  'use strict';

  const METHODS = [
    { id: 'glm', name: '广义线性模型', note: 'logit 链接的 Binomial GLM，平台默认。' },
    { id: 'logistic', name: 'logistic回归', note: '无惩罚 Logistic 回归，与 GLM 口径接近。' },
    { id: 'lasso', name: 'lasso', note: 'L1 惩罚 Logistic，可做变量筛选；p 值为近似。' },
    { id: 'ridge', name: 'ridge', note: 'L2 惩罚 Logistic，系数更稳定。' },
    { id: 'randomforest', name: 'randomforest', note: '轻量随机森林（bootstrap + 随机特征 + Gini），PS 为预测概率。' },
  ];
  const MATCHES = [
    { id: 'nearest', name: '最邻近匹配', note: '按 PS 差值最小逐个配对，无放回贪心。' },
    { id: 'exact', name: '精确匹配', note: '先在整数/分类协变量完全一致的层内，再按 PS 最近配对。' },
    { id: 'optimal', name: '全局最优匹配', note: 'Hungarian 算法最小化全体配对的 PS 距离总和。' },
  ];

  function num(v) {
    const s = String(v == null ? '' : v).trim().replace(/,/g, '');
    if (s === '' || /^(na|nan|null|-)$/i.test(s)) return NaN;
    const x = Number(s);
    return isFinite(x) ? x : NaN;
  }
  function sigmoid(z) { return 1 / (1 + Math.exp(-Math.max(-35, Math.min(35, z)))); }
  function mean(a) { return a.reduce((s, x) => s + x, 0) / (a.length || 1); }
  function sd(a) {
    if (a.length < 2) return 0;
    const m = mean(a);
    return Math.sqrt(a.reduce((s, x) => s + (x - m) ** 2, 0) / (a.length - 1));
  }
  function median(a) {
    const b = a.slice().sort((x, y) => x - y), n = b.length;
    return n ? (n % 2 ? b[(n - 1) / 2] : (b[n / 2 - 1] + b[n / 2]) / 2) : NaN;
  }
  function invSolve(A, b) {
    const n = b.length;
    const M = A.map((row, i) => row.concat([b[i]]));
    for (let c = 0; c < n; c++) {
      let p = c;
      for (let r = c + 1; r < n; r++) if (Math.abs(M[r][c]) > Math.abs(M[p][c])) p = r;
      if (Math.abs(M[p][c]) < 1e-10) continue;
      const t = M[p]; M[p] = M[c]; M[c] = t;
      const d = M[c][c];
      for (let j = c; j <= n; j++) M[c][j] /= d;
      for (let r = 0; r < n; r++) {
        if (r === c) continue;
        const f = M[r][c];
        for (let j = c; j <= n; j++) M[r][j] -= f * M[c][j];
      }
    }
    return M.map((row) => row[n]);
  }

  /* -------- 解析与设计矩阵 -------- */
  function parse(rows) {
    if (!rows || rows.length < 5) throw new Error('至少要有表头和 4 行数据');
    const head = (rows[0] || []).map((s) => String(s == null ? '' : s).trim());
    const names = [], y = [], raw = [];
    for (let i = 1; i < rows.length; i++) {
      const r = rows[i] || [];
      const nm = String(r[0] == null ? '' : r[0]).trim() || ('row' + i);
      const t = num(r[1]);
      if (t !== 0 && t !== 1) continue;
      names.push(nm); y.push(t);
      raw.push(head.slice(2).map((_, j) => r[j + 2]));
    }
    if (y.length < 10) throw new Error('有效样本不足 10 行');
    if (!y.includes(0) || !y.includes(1)) throw new Error('处理列必须同时包含 0 和 1');
    const p = head.length - 2;
    if (p < 1) throw new Error('至少要有 1 个协变量列');

    const cols = [], labels = [], kinds = [];
    for (let j = 0; j < p; j++) {
      const vals = raw.map((r) => r[j]);
      const numeric = vals.every((v) => isFinite(num(v)));
      if (numeric) {
        cols.push(vals.map(num));
        labels.push(head[j + 2]); kinds.push('numeric');
      } else {
        const levels = Array.from(new Set(vals.map((v) => String(v == null ? '' : v).trim()).filter(Boolean)));
        if (levels.length < 2) continue;
        /* 以最后一个水平为参照（race 的 white 作参照 → 输出 black / hispan，与卡片一致） */
        for (let k = 0; k < levels.length - 1; k++) {
          cols.push(vals.map((v) => String(v == null ? '' : v).trim() === levels[k] ? 1 : 0));
          labels.push(head[j + 2] + '_' + levels[k]); kinds.push('dummy');
        }
      }
    }
    if (!cols.length) throw new Error('没有可用的协变量');
    /* 标准化（dummy 不标准化，保留 0/1 含义）；Z 必须是行优先：Z[i][j] */
    const Zc = cols.map((c, j) => {
      if (kinds[j] === 'dummy') return c.slice();
      const m = mean(c), s = sd(c) || 1;
      return c.map((v) => (v - m) / s);
    });
    const Z = Array.from({ length: y.length }, (_, i) => Zc.map((col) => col[i]));
    return { names, y, cols, labels, kinds, Z, p: Z[0].length };
  }

  /* -------- PS 模型 -------- */
  function logisticIRLS(Z, y, penal) {
    const n = y.length, p = Z[0].length;
    let beta = new Array(p + 1).fill(0);
    for (let it = 0; it < 30; it++) {
      const XtWX = Array.from({ length: p + 1 }, () => new Array(p + 1).fill(0));
      const XtWz = new Array(p + 1).fill(0);
      for (let i = 0; i < n; i++) {
        const xi = [1].concat(Z[i]);
        const eta = xi.reduce((s, v, j) => s + v * beta[j], 0);
        const pr = sigmoid(eta);
        const w = Math.max(1e-6, pr * (1 - pr));
        const zi = eta + (y[i] - pr) / w;
        for (let a = 0; a <= p; a++) {
          XtWz[a] += xi[a] * w * zi;
          for (let b = 0; b <= p; b++) XtWX[a][b] += xi[a] * xi[b] * w;
        }
      }
      if (penal) for (let a = 1; a <= p; a++) XtWX[a][a] += penal;
      const nb = invSolve(XtWX, XtWz);
      const delta = Math.max.apply(null, beta.map((v, i) => Math.abs(v - nb[i])));
      beta = nb;
      if (delta < 1e-6) break;
    }
    return Z.map((row) => sigmoid([1].concat(row).reduce((s, v, j) => s + v * beta[j], 0)));
  }
  function logisticPenalty(Z, y, kind) {
    const n = y.length, p = Z[0].length;
    const lambda = kind === 'lasso' ? 0.08 : 0.2;
    let beta = new Array(p).fill(0), b0 = mean(y);
    let L = 0;
    for (let j = 0; j < p; j++) L += Z.reduce((s, r) => s + r[j] * r[j], 0) / n;
    const lr = 1 / (L / 4 + 0.5);
    for (let it = 0; it < 3000; it++) {
      const g = new Array(p).fill(0);
      let gb0 = 0;
      for (let i = 0; i < n; i++) {
        const eta = b0 + Z[i].reduce((s, v, j) => s + v * beta[j], 0);
        const e = sigmoid(eta) - y[i];
        gb0 += e;
        for (let j = 0; j < p; j++) g[j] += e * Z[i][j];
      }
      b0 -= lr * gb0 / n;
      for (let j = 0; j < p; j++) {
        let bj = beta[j] - lr * (g[j] / n + lambda * beta[j]);
        if (kind === 'lasso') {
          const k = lr * lambda;
          bj = bj > k ? bj - k : (bj < -k ? bj + k : 0);
        }
        beta[j] = bj;
      }
    }
    return Z.map((row) => sigmoid(b0 + row.reduce((s, v, j) => s + v * beta[j], 0)));
  }
  /* 轻量随机森林：bootstrap + 随机特征 + Gini */
  function randomForest(Z, y, nTree) {
    const n = y.length, p = Z[0].length;
    const trees = [];
    function build(idx, depth) {
      const cnt = [0, 0];
      idx.forEach((i) => cnt[y[i]]++);
      const node = { p: cnt[1] / (cnt[0] + cnt[1] || 1) };
      if (depth <= 0 || cnt[0] + cnt[1] < 8 || node.p < 0.02 || node.p > 0.98) return node;
      const feats = Array.from({ length: p }, (_, i) => i).sort(() => Math.random() - 0.5).slice(0, Math.max(2, Math.ceil(Math.sqrt(p))));
      let best = null;
      feats.forEach((j) => {
        const vals = idx.map((i) => Z[i][j]).sort((a, b) => a - b);
        for (let k = 1; k < vals.length; k++) {
          const thr = (vals[k - 1] + vals[k]) / 2;
          let l0 = 0, l1 = 0, r0 = 0, r1 = 0;
          idx.forEach((i) => { if (Z[i][j] <= thr) { y[i] ? l1++ : l0++; } else { y[i] ? r1++ : r0++; } });
          const nl = l0 + l1, nr = r0 + r1;
          if (nl < 3 || nr < 3) continue;
          const imp = (t0, t1) => {
            const nn = t0 + t1; if (!nn) return 0;
            const pp = t1 / nn; return pp * (1 - pp);
          };
          const score = imp(l0, l1) * nl / (nl + nr) + imp(r0, r1) * nr / (nl + nr);
          if (!best || score < best.score) best = { j, thr, score };
        }
      });
      if (!best) return node;
      const li = [], ri = [];
      idx.forEach((i) => (Z[i][best.j] <= best.thr ? li : ri).push(i));
      node.j = best.j; node.thr = best.thr;
      node.left = build(li, depth - 1); node.right = build(ri, depth - 1);
      return node;
    }
    const oldRand = Math.random;
    for (let t = 0; t < nTree; t++) {
      const boot = Array.from({ length: n }, () => Math.floor(Math.random() * n));
      trees.push(build(boot, 6));
    }
    Math.random = oldRand;
    return Z.map((row) => mean(trees.map((tr) => {
      let node = tr;
      while (node.j != null) node = row[node.j] <= node.thr ? node.left : node.right;
      return node.p;
    })));
  }
  function fitPS(d, method) {
    if (method === 'lasso' || method === 'ridge') return logisticPenalty(d.Z, d.y, method);
    if (method === 'randomforest') return randomForest(d.Z, d.y, 80);
    return logisticIRLS(d.Z, d.y, method === 'ridge' ? 0.5 : 0);
  }

  /* -------- 匹配 -------- */
  function nearest(ps, d) {
    const tr = [], ct = [];
    d.y.forEach((v, i) => (v ? tr : ct).push(i));
    const avail = new Set(ct);
    const pairs = [];
    tr.slice().sort((a, b) => ps[b] - ps[a]).forEach((t) => {
      if (!avail.size) return;
      let best = null, bd = Infinity;
      avail.forEach((c) => { const dd = Math.abs(ps[t] - ps[c]); if (dd < bd) { bd = dd; best = c; } });
      if (best != null) { pairs.push([t, best]); avail.delete(best); }
    });
    return pairs;
  }
  function exact(ps, d) {
    const tr = [], ct = [];
    d.y.forEach((v, i) => (v ? tr : ct).push(i));
    const keyIdx = d.kinds.map((k, i) => (k === 'dummy' || d.kinds[i] === 'numeric') ? i : -1).filter((i) => i >= 0);
    /* 只用整数型协变量做精确层：dummy 与整数数值 */
    const intIdx = keyIdx.filter((i) => d.kinds[i] === 'dummy' || d.cols[i].every((v) => Math.abs(v - Math.round(v)) < 1e-9));
    const avail = new Set(ct), pairs = [];
    tr.forEach((t) => {
      const cand = [];
      avail.forEach((c) => {
        if (intIdx.every((j) => d.cols[j][t] === d.cols[j][c])) cand.push(c);
      });
      if (!cand.length) return;
      let best = cand[0], bd = Math.abs(ps[t] - ps[best]);
      cand.forEach((c) => { const dd = Math.abs(ps[t] - ps[c]); if (dd < bd) { bd = dd; best = c; } });
      pairs.push([t, best]); avail.delete(best);
    });
    return pairs;
  }
  /* Hungarian（n<=m），最小化总距离 */
  function optimal(ps, d) {
    const T = [], C = [];
    d.y.forEach((v, i) => (v ? T : C).push(i));
    const n = T.length, m = C.length;
    if (n > m) return nearest(ps, d);
    const cost = Array.from({ length: n }, (_, i) =>
      Array.from({ length: m }, (_, j) => Math.abs(ps[T[i]] - ps[C[j]])));
    const u = new Array(n + 1).fill(0), v = new Array(m + 1).fill(0);
    const p = new Array(m + 1).fill(0), way = new Array(m + 1).fill(0);
    for (let i = 1; i <= n; i++) {
      p[0] = i;
      let j0 = 0;
      const minv = new Array(m + 1).fill(Infinity);
      const used = new Array(m + 1).fill(false);
      do {
        used[j0] = true;
        const i0 = p[j0], delta0 = cost[i0 - 1][j0 - 1] - u[i0] - v[j0];
        let j1 = 0;
        for (let j = 1; j <= m; j++) {
          if (used[j]) continue;
          const cur = cost[i0 - 1][j - 1] - u[i0] - v[j];
          if (cur < minv[j]) { minv[j] = cur; way[j] = j0; }
          if (minv[j] < minv[j1]) j1 = j;
        }
        for (let j = 0; j <= m; j++) {
          if (used[j]) { u[p[j]] += delta0; v[j] -= delta0; }
          else minv[j] -= delta0;
        }
        j0 = j1;
      } while (p[j0] !== 0);
      do { const j1 = way[j0]; p[j0] = p[j1]; j0 = j1; } while (j0 !== 0);
    }
    const pairs = [];
    for (let j = 1; j <= m; j++) if (p[j] > 0) pairs.push([T[p[j] - 1], C[j - 1]]);
    return pairs;
  }
  function doMatch(ps, d, method) {
    if (method === 'exact') return exact(ps, d);
    if (method === 'optimal') return optimal(ps, d);
    return nearest(ps, d);
  }

  /* -------- 平衡统计 -------- */
  function welchP(a, b) {
    if (a.length < 2 || b.length < 2) return NaN;
    const va = sd(a) ** 2 / a.length, vb = sd(b) ** 2 / b.length;
    const den = va + vb;
    if (!(den > 0)) return NaN;
    const t = Math.abs(mean(a) - mean(b)) / Math.sqrt(den);
    const df = den ** 2 / (va * va / (a.length - 1) + vb * vb / (b.length - 1));
    if (typeof CH === 'undefined' || typeof CH.ibeta !== 'function') return NaN;
    return CH.ibeta(df / 2, 0.5, df / (df + t * t));
  }
  function summary(d, idxT, idxC) {
    const a = idxT.map((i) => d.cols.find((c) => c === d.cols[0])); // placeholder
    return null;
  }
  function balance(d, pairs) {
    const allT = [], allC = [];
    d.y.forEach((v, i) => (v ? allT : allC).push(i));
    const mT = pairs.map((p) => p[0]), mC = pairs.map((p) => p[1]);
    const rows = d.labels.map((label, j) => {
      const stat = (idx) => {
        const v = idx.map((i) => d.cols[j][i]);
        const m = mean(v), s = sd(v);
        return { n: v.length, mean: m, sd: s, med: median(v),
          min: Math.min.apply(null, v), max: Math.max.apply(null, v) };
      };
      const bT = stat(allT), bC = stat(allC), aT = stat(mT), aC = stat(mC);
      const asmd = (x, y) => {
        const den = Math.sqrt((x.sd ** 2 + y.sd ** 2) / 2);
        return den > 0 ? Math.abs(x.mean - y.mean) / den : 0;
      };
      const bt = allT.map((i) => d.cols[j][i]), bc = allC.map((i) => d.cols[j][i]);
      const at = mT.map((i) => d.cols[j][i]), ac = mC.map((i) => d.cols[j][i]);
      return { label, before: { treated: bT, control: bC, asmd: asmd(bT, bC), p: welchP(bt, bc) },
        after: { treated: aT, control: aC, asmd: asmd(aT, aC), p: welchP(at, ac) } };
    });
    return rows;
  }

  function compute(rows, method, matchMethod) {
    const d = parse(rows);
    const ps = fitPS(d, method);
    const pairs = doMatch(ps, d, matchMethod);
    if (!pairs.length) throw new Error('没有匹配成功：请检查数据或换匹配方法');
    return { ...d, ps, pairs, balance: balance(d, pairs),
      method, matchMethod, nT: d.y.filter((v) => v === 1).length,
      nC: d.y.filter((v) => v === 0).length };
  }

  function toCsv(res) {
    if (!res) return '';
    const lines = ['variable,before_N_t,before_N_c,before_mean_t,before_sd_t,before_mean_c,before_sd_c,before_ASMD,before_p,'
      + 'after_N_t,after_N_c,after_mean_t,after_sd_t,after_mean_c,after_sd_c,after_ASMD,after_p'];
    res.balance.forEach((r) => lines.push([
      r.label, r.before.treated.n, r.before.control.n,
      r.before.treated.mean.toFixed(4), r.before.treated.sd.toFixed(4),
      r.before.control.mean.toFixed(4), r.before.control.sd.toFixed(4),
      r.before.asmd.toFixed(4), isFinite(r.before.p) ? r.before.p.toExponential(4) : '',
      r.after.treated.n, r.after.control.n,
      r.after.treated.mean.toFixed(4), r.after.treated.sd.toFixed(4),
      r.after.control.mean.toFixed(4), r.after.control.sd.toFixed(4),
      r.after.asmd.toFixed(4), isFinite(r.after.p) ? r.after.p.toExponential(4) : '',
    ].join(',')));
    return lines.join('\n');
  }

  root.PENS = { METHODS, MATCHES, compute, toCsv, parse, fitPS, doMatch };
})(window);
