/* 一致性聚类（Consensus Clustering）内核
 *
 * 做法同 ConsensusClusterPlus：
 *   对每个 k = 2..K，重复 R 次「无放回抽 frac 比例的样本 → 聚成 k 类」，
 *   统计任意一对样本被分到同一簇的次数，除以这对样本同时被抽中的次数，得到共识矩阵。
 *   共识值越接近 1，说明这两个样本在各种抽样下都待在一起，分组越稳定。
 *
 * 输出：共识矩阵、CDF 曲线、Delta area、每个 k 的最终归属（对 1−M 做平均连接层次聚类再切）。
 * 只算数，不画图。
 */
(function (root) {
  'use strict';

  const NA_RE = /^(na|n\/a|null|nan|none|\.|-|—|\/)$/i;

  function toNum(v) {
    if (v == null) return NaN;
    if (typeof v === 'number') return isFinite(v) ? v : NaN;
    const s = String(v).trim();
    if (!s || NA_RE.test(s)) return NaN;
    const cleaned = s.replace(/,/g, '').replace(/[^\d.eE+\-]/g, '');
    if (!/\d/.test(cleaned)) return NaN;
    const x = Number(cleaned);
    return isFinite(x) ? x : NaN;
  }

  function isNumCell(v) {
    if (typeof v === 'number') return isFinite(v);
    const s = String(v == null ? '' : v).trim().replace(/,/g, '');
    return /^[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?$/.test(s);
  }

  function mulberry32(a) {
    return function () {
      a |= 0; a = (a + 0x6D2B79F5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  const DISTS = [
    { v: 'pearson', t: 'pearson（1 − r）' },
    { v: 'spearman', t: 'spearman（1 − ρ）' },
    { v: 'euclidean', t: 'euclidean' },
    { v: 'binary', t: 'binary（Jaccard）' },
    { v: 'maximum', t: 'maximum（Chebyshev）' },
    { v: 'canberra', t: 'canberra' },
    { v: 'minkowski', t: 'minkowski（p=1，同曼哈顿）' },
  ];

  const CLUSTERS = [
    { v: 'pam', t: 'pam（中心点）' },
    { v: 'hc', t: 'hc（层次）' },
    { v: 'km', t: 'km（K 均值）' },
  ];

  /* ============================ 解析 ============================ */
  /* 行 = 基因，列 = 样本；聚类对象是列 */
  function parse(aoa, opt) {
    const o = opt || {};
    if (!aoa || aoa.length < 3) throw new Error('至少要有表头 + 2 行数据');
    const header = aoa[0].map((v) => String(v == null ? '' : v).trim());

    let idCol = 0;
    const probe = Math.min(aoa.length - 1, 40);
    let nonNum = 0;
    for (let i = 1; i <= probe; i++) if (!isNumCell(aoa[i][0])) nonNum++;
    if (nonNum < probe * 0.6) idCol = -1;

    const items = [];
    for (let j = idCol >= 0 ? 1 : 0; j < header.length; j++) items.push(header[j] || ('S' + (j + 1)));
    if (items.length < 4) throw new Error('至少要有 4 个样本列（聚类数要能取到 2 以上）');

    const genes = [];
    const rows = [];
    let dropped = 0;
    for (let i = 1; i < aoa.length; i++) {
      const r = aoa[i];
      if (!r) continue;
      const vals = new Array(items.length);
      let bad = false;
      for (let j = 0; j < items.length; j++) {
        const v = toNum(r[j + (idCol >= 0 ? 1 : 0)]);
        if (!isFinite(v)) { bad = true; break; }
        vals[j] = v;
      }
      if (bad) { dropped++; continue; }
      genes.push(String(idCol >= 0 ? (r[idCol] == null ? 'g' + i : r[idCol]) : 'g' + i));
      rows.push(vals);
    }
    if (!rows.length) throw new Error('没有完整的数值行：检查首列是否为基因名、其余是否为数字');

    const p = rows.length;
    const n = items.length;

    /* 行内 z-score：让基因之间可比（是否取 log 由用户自己决定，这里不擅自做） */
    const Z = new Float64Array(n * p);
    let constant = 0;
    for (let k = 0; k < p; k++) {
      let s = 0;
      for (let j = 0; j < n; j++) s += rows[k][j];
      const mu = s / n;
      let v = 0;
      for (let j = 0; j < n; j++) { const d = rows[k][j] - mu; v += d * d; }
      const sd = Math.sqrt(v / Math.max(1, n - 1));
      if (sd < 1e-12) { constant++; continue; }
      const scale = o.standardize ? 1 / sd : 1;
      const base = o.standardize ? mu : 0;
      for (let j = 0; j < n; j++) Z[j * p + k] = (rows[k][j] - base) * scale;
    }

    return {
      items: items, genes: genes, X: Z, n: n, p: p,
      droppedRows: dropped, constantRows: constant,
      standardize: !!o.standardize,
    };
  }

  /* ============================ 距离 ============================ */
  function ranks(v) {
    const n = v.length;
    const idx = Array.from({ length: n }, (_, i) => i);
    idx.sort((a, b) => v[a] - v[b]);
    const out = new Float64Array(n);
    let i = 0;
    while (i < n) {
      let j = i;
      while (j + 1 < n && v[idx[j + 1]] === v[idx[i]]) j++;
      const avg = (i + j) / 2 + 1;
      for (let k = i; k <= j; k++) out[idx[k]] = avg;
      i = j + 1;
    }
    return out;
  }

  function distMatrix(data, method) {
    const { X, n, p } = data;
    const m = method || 'pearson';
    const D = new Float64Array(n * n);

    /* 相关系数类先按样本算均值/标准差/秩，避免重复计算 */
    let V = X, mu = null, sd = null;
    if (m === 'pearson' || m === 'spearman') {
      if (m === 'spearman') {
        V = new Float64Array(n * p);
        for (let k = 0; k < p; k++) {
          const col = new Float64Array(n);
          for (let j = 0; j < n; j++) col[j] = X[j * p + k];
          const rk = ranks(col);
          for (let j = 0; j < n; j++) V[j * p + k] = rk[j];
        }
      }
      mu = new Float64Array(n);
      sd = new Float64Array(n);
      for (let j = 0; j < n; j++) {
        let s = 0;
        for (let k = 0; k < p; k++) s += V[j * p + k];
        const mn = s / p;
        let v = 0;
        for (let k = 0; k < p; k++) { const d = V[j * p + k] - mn; v += d * d; }
        mu[j] = mn;
        sd[j] = Math.sqrt(v);
      }
    }

    for (let a = 0; a < n; a++) {
      for (let b = a + 1; b < n; b++) {
        const oa = a * p, ob = b * p;
        let d = 0;
        if (m === 'pearson' || m === 'spearman') {
          let s = 0;
          for (let k = 0; k < p; k++) s += (V[oa + k] - mu[a]) * (V[ob + k] - mu[b]);
          const den = sd[a] * sd[b];
          const r = den > 0 ? s / den : 0;
          d = 1 - r;
        } else if (m === 'euclidean') {
          let s = 0;
          for (let k = 0; k < p; k++) { const t = V[oa + k] - V[ob + k]; s += t * t; }
          d = Math.sqrt(s);
        } else if (m === 'maximum') {
          let mx = 0;
          for (let k = 0; k < p; k++) {
            const t = Math.abs(V[oa + k] - V[ob + k]);
            if (t > mx) mx = t;
          }
          d = mx;
        } else if (m === 'canberra') {
          let s = 0;
          for (let k = 0; k < p; k++) {
            const u = V[oa + k], v = V[ob + k];
            const t = Math.abs(u) + Math.abs(v);
            if (t > 0) s += Math.abs(u - v) / t;
          }
          d = s;
        } else if (m === 'minkowski') {
          /* 卡片里写明默认 p=1，即曼哈顿距离 */
          let s = 0;
          for (let k = 0; k < p; k++) s += Math.abs(V[oa + k] - V[ob + k]);
          d = s;
        } else if (m === 'binary') {
          /* 先二值化（非零为 1），用 Jaccard 距离 */
          let both = 0, either = 0;
          for (let k = 0; k < p; k++) {
            const u = V[oa + k] > 0, v = V[ob + k] > 0;
            if (u && v) both++;
            if (u || v) either++;
          }
          d = either > 0 ? 1 - both / either : 0;
        } else {
          throw new Error('不认识的距离方法：' + m);
        }
        D[a * n + b] = d;
        D[b * n + a] = d;
      }
    }
    return D;
  }

  /* ============================ 聚类 ============================ */
  /* 平均连接层次聚类，返回合并序列（用于切树与画树） */
  function averageLinkage(D, n) {
    const W = 2 * n - 1;
    const d = new Float64Array(W * W);
    for (let i = 0; i < n; i++) {
      for (let j = 0; j < n; j++) d[i * W + j] = D[i * n + j];
    }
    const size = new Int32Array(W).fill(1);
    const active = new Uint8Array(W).fill(1, 0, n);
    const height = new Float64Array(W);
    const merges = [];
    for (let step = 0; step < n - 1; step++) {
      let bi = -1, bj = -1, best = Infinity;
      for (let i = 0; i < n - 1 + step; i++) {
        if (!active[i]) continue;
        for (let j = i + 1; j < n + step; j++) {
          if (!active[j]) continue;
          const v = d[i * W + j];
          if (v < best) { best = v; bi = i; bj = j; }
        }
      }
      if (bi < 0) break;
      const k = n + step;
      const ni = size[bi], nj = size[bj];
      merges.push({ a: bi, b: bj, h: best });
      height[k] = best;
      size[k] = ni + nj;
      active[k] = 1; active[bi] = 0; active[bj] = 0;
      for (let t = 0; t < k; t++) {
        if (!active[t]) continue;
        const v = (ni * d[bi * W + t] + nj * d[bj * W + t]) / (ni + nj);
        d[k * W + t] = v;
        d[t * W + k] = v;
      }
    }
    return { merges: merges, height: height, n: n };
  }

  function cutTree(hc, k) {
    const n = hc.n;
    const parent = new Int32Array(2 * n - 1).fill(-1);
    hc.merges.forEach((mg, i) => { parent[mg.a] = n + i; parent[mg.b] = n + i; });
    const hs = hc.merges.map((m) => m.h).sort((a, b) => b - a);
    const kk = Math.max(2, k);
    const cutH = kk <= 1 ? Infinity : (hs[kk - 2] + hs[kk - 1]) / 2;

    const cl = new Int32Array(2 * n - 1).fill(-1);
    let next = 0;
    for (let id = 2 * n - 2; id >= 0; id--) {
      if (hc.height[id] >= cutH) continue;
      const par = parent[id];
      if (par >= 0 && hc.height[par] < cutH) continue;
      const stack = [id];
      while (stack.length) {
        const t = stack.pop();
        cl[t] = next;
        if (t >= n) { const mg = hc.merges[t - n]; stack.push(mg.a, mg.b); }
      }
      next++;
    }
    for (let i = 0; i < 2 * n - 1; i++) if (cl[i] < 0) cl[i] = 0;
    return cl.subarray(0, n);
  }

  /* k-means++ 初始化 + Lloyd 迭代 */
  function kmeans(X, n, p, k, seed) {
    const rand = mulberry32(seed || 1);
    const cent = new Float64Array(k * p);
    const chosen = [Math.floor(rand() * n) % n];
    for (let c = 0; c < p; c++) cent[c] = X[chosen[0] * p + c];

    const d2 = new Float64Array(n).fill(Infinity);
    for (let ci = 1; ci < k; ci++) {
      for (let i = 0; i < n; i++) {
        let s = 0;
        for (let c = 0; c < p; c++) { const t = X[i * p + c] - cent[(ci - 1) * p + c]; s += t * t; }
        if (s < d2[i]) d2[i] = s;
      }
      let sum = 0;
      for (let i = 0; i < n; i++) sum += d2[i];
      let pick = -1;
      if (sum > 0) {
        let r = rand() * sum;
        for (let i = 0; i < n; i++) { r -= d2[i]; if (r <= 0) { pick = i; break; } }
      }
      if (pick < 0) pick = Math.floor(rand() * n) % n;
      for (let c = 0; c < p; c++) cent[ci * p + c] = X[pick * p + c];
    }

    const lab = new Int32Array(n).fill(-1);
    const sums = new Float64Array(k * p);
    const cnts = new Int32Array(k);
    for (let it = 0; it < 50; it++) {
      let changed = 0;
      for (let i = 0; i < n; i++) {
        let best = 0, bd = Infinity;
        for (let ci = 0; ci < k; ci++) {
          let s = 0;
          for (let c = 0; c < p; c++) { const t = X[i * p + c] - cent[ci * p + c]; s += t * t; }
          if (s < bd) { bd = s; best = ci; }
        }
        if (lab[i] !== best) { lab[i] = best; changed++; }
      }
      if (!changed) break;
      sums.fill(0); cnts.fill(0);
      for (let i = 0; i < n; i++) {
        const ci = lab[i];
        cnts[ci]++;
        for (let c = 0; c < p; c++) sums[ci * p + c] += X[i * p + c];
      }
      for (let ci = 0; ci < k; ci++) {
        if (!cnts[ci]) {
          /* 空簇：抢一个离自己中心最远的点 */
          let far = 0, fd = -1;
          for (let i = 0; i < n; i++) {
            let s = 0;
            for (let c = 0; c < p; c++) { const t = X[i * p + c] - cent[ci * p + c]; s += t * t; }
            if (s > fd) { fd = s; far = i; }
          }
          for (let c = 0; c < p; c++) cent[ci * p + c] = X[far * p + c];
          continue;
        }
        for (let c = 0; c < p; c++) cent[ci * p + c] = sums[ci * p + c] / cnts[ci];
      }
    }
    return lab;
  }

  /* PAM：BUILD 选初始中心点，再反复尝试交换 */
  function pam(D, n, k, seed) {
    if (k >= n) {
      const lab = new Int32Array(n);
      for (let i = 0; i < n; i++) lab[i] = i;
      return lab;
    }
    const med = [];
    /* BUILD */
    let bestIdx = 0, bestSum = Infinity;
    for (let i = 0; i < n; i++) {
      let s = 0;
      for (let j = 0; j < n; j++) s += D[i * n + j];
      if (s < bestSum) { bestSum = s; bestIdx = i; }
    }
    med.push(bestIdx);
    const near = new Float64Array(n);
    for (let j = 0; j < n; j++) near[j] = D[bestIdx * n + j];
    while (med.length < k) {
      let pick = -1, gain = -Infinity;
      for (let i = 0; i < n; i++) {
        if (med.indexOf(i) >= 0) continue;
        let g = 0;
        for (let j = 0; j < n; j++) {
          const v = D[i * n + j] - near[j];
          if (v < 0) g += v;
        }
        if (g > gain) { gain = g; pick = i; }
      }
      if (pick < 0) break;
      med.push(pick);
      for (let j = 0; j < n; j++) if (D[pick * n + j] < near[j]) near[j] = D[pick * n + j];
    }

    function assign(meds) {
      const lab = new Int32Array(n);
      let cost = 0;
      for (let i = 0; i < n; i++) {
        let best = 0, bd = Infinity;
        for (let c = 0; c < meds.length; c++) {
          const v = D[i * n + meds[c]];
          if (v < bd) { bd = v; best = c; }
        }
        lab[i] = best;
        cost += bd;
      }
      return { lab: lab, cost: cost };
    }

    let cur = assign(med);
    for (let it = 0; it < 20; it++) {
      let improved = false;
      for (let c = 0; c < med.length; c++) {
        for (let h = 0; h < n; h++) {
          if (med.indexOf(h) >= 0) continue;
          const trial = med.slice();
          trial[c] = h;
          const res = assign(trial);
          if (res.cost < cur.cost - 1e-12) {
            med[c] = h;
            cur = res;
            improved = true;
          }
        }
      }
      if (!improved) break;
    }
    return cur.lab;
  }

  function clusterOnce(D, X, n, p, k, method, seed) {
    if (method === 'km') return kmeans(X, n, p, k, seed);
    if (method === 'pam') return pam(D, n, k, seed);
    const hc = averageLinkage(D, n);
    return cutTree(hc, k);
  }

  /* ============================ 一致性主流程 ============================ */
  function consensus(data, opt) {
    const o = opt || {};
    const n = data.n;
    const K = Math.max(2, Math.min(12, Math.round(o.maxK || 6)));
    const R = Math.max(2, Math.min(200, Math.round(o.reps || 10)));
    const frac = Math.max(0.3, Math.min(1, o.frac == null ? 0.8 : Number(o.frac)));
    const m = Math.max(2, Math.round(frac * n));
    const method = o.method || 'pam';
    const seed = o.seed == null ? 20261124 : o.seed;

    const D = distMatrix(data, o.dist || 'pearson');
    if (K >= n) throw new Error('最大聚类数（' + K + '）不能大于等于样本数（' + n + '）');

    const ks = [];
    for (let k = 2; k <= K; k++) ks.push(k);

    const rand = mulberry32(seed);
    const out = { ks: ks, M: {}, CDF: {}, area: {}, delta: {}, assign: {}, dendro: {}, n: n, items: data.items, dist: o.dist || 'pearson', method: method, reps: R, frac: frac };

    /* 抽样顺序对每个 k 都用同一串随机数，保证不同 k 之间可比 */
    const subs = [];
    for (let r = 0; r < R; r++) {
      const idx = Array.from({ length: n }, (_, i) => i);
      for (let i = n - 1; i > m; i--) {
        const j = Math.floor(rand() * (i + 1));
        const t = idx[i]; idx[i] = idx[j]; idx[j] = t;
      }
      idx.length = m;
      subs.push(idx);
    }

    ks.forEach((k) => {
      const same = new Float64Array(n * n);
      const seen = new Float64Array(n * n);
      for (let r = 0; r < R; r++) {
        const idx = subs[r];
        const sub = new Float64Array(m * m);
        for (let a = 0; a < m; a++) {
          for (let b = 0; b < m; b++) sub[a * m + b] = D[idx[a] * n + idx[b]];
        }
        const subX = new Float64Array(m * data.p);
        for (let a = 0; a < m; a++) {
          for (let c = 0; c < data.p; c++) subX[a * data.p + c] = data.X[idx[a] * data.p + c];
        }
        const lab = clusterOnce(sub, subX, m, data.p, k, method, seed + r * 7919 + k * 131);
        for (let a = 0; a < m; a++) {
          for (let b = a + 1; b < m; b++) {
            const ia = idx[a], ib = idx[b];
            /* 抽样后索引顺序是乱的，必须固定小索引在前；否则一半计数写到对称位置，
             * 上三角读不到，共识值被系统性低估（第一版就栽在这） */
            const lo = ia < ib ? ia : ib;
            const hi = ia < ib ? ib : ia;
            const key = lo * n + hi;
            seen[key] += 1;
            if (lab[a] === lab[b]) same[key] += 1;
          }
        }
      }
      const M = new Float64Array(n * n);
      for (let a = 0; a < n; a++) M[a * n + a] = 1;
      for (let a = 0; a < n; a++) {
        for (let b = a + 1; b < n; b++) {
          const key = a * n + b;
          const v = seen[key] > 0 ? same[key] / seen[key] : 0;
          M[a * n + b] = v;
          M[b * n + a] = v;
        }
      }
      out.M[k] = M;

      /* CDF：把上三角的共识值排序，取经验分布 */
      const vals = [];
      for (let a = 0; a < n; a++) for (let b = a + 1; b < n; b++) vals.push(M[a * n + b]);
      vals.sort((x, y) => x - y);
      const pts = [];
      const steps = 100;
      let p2 = 0;
      for (let s = 0; s <= steps; s++) {
        const x = s / steps;
        while (p2 < vals.length && vals[p2] <= x) p2++;
        pts.push({ x: x, y: p2 / vals.length });
      }
      out.CDF[k] = pts;
      /* 面积用梯形积分 */
      let area = 0;
      for (let s = 1; s < pts.length; s++) area += (pts[s].y + pts[s - 1].y) / 2 * (pts[s].x - pts[s - 1].x);
      out.area[k] = area;

      /* 最终归属：对 1−M 做平均连接层次聚类再切 k */
      const DM = new Float64Array(n * n);
      for (let a = 0; a < n; a++) {
        for (let b = 0; b < n; b++) DM[a * n + b] = a === b ? 0 : 1 - M[a * n + b];
      }
      const hc = averageLinkage(DM, n);
      out.dendro[k] = hc;
      out.assign[k] = cutTree(hc, k);
    });

    /* Delta area：相邻 k 的面积相对变化，k=2 用面积本身 */
    let prev = null;
    ks.forEach((k) => {
      const A = out.area[k];
      out.delta[k] = prev == null ? A : (A - prev) / (prev || 1);
      prev = A;
    });

    /* 建议的 k：Delta area 曲线的拐点——离首尾连线最远的那个点，比拍一个比例阈值稳 */
    let bestK = ks[0];
    if (ks.length >= 3) {
      const x0 = ks[0], x1 = ks[ks.length - 1];
      const y0 = out.delta[x0], y1 = out.delta[x1];
      let bestD = -Infinity;
      for (let i = 0; i < ks.length; i++) {
        const k = ks[i];
        const y = out.delta[k];
        /* 点到直线 (x0,y0)-(x1,y1) 的竖直距离 */
        const yOnLine = y1 + (y0 - y1) * (x1 - k) / (x1 - x0);
        const d = yOnLine - y;       /* 曲线在连线下方越多，拐点越明显 */
        if (d > bestD) { bestD = d; bestK = k; }
      }
    }
    out.bestK = bestK;
    return out;
  }

  /* ============================ 导出 ============================ */
  function csvMatrix(res, k) {
    const M = res.M[k];
    const n = res.n;
    const lab = res.assign[k];
    const lines = ['Sample,Cluster' + res.items.map((s) => ',' + s).join('')];
    for (let a = 0; a < n; a++) {
      const row = [res.items[a], lab[a] + 1];
      for (let b = 0; b < n; b++) row.push(M[a * n + b].toFixed(4));
      lines.push(row.join(','));
    }
    return lines.join('\n');
  }

  function csvSummary(res) {
    const lines = ['k,areaCDF,deltaArea,clusterSizes'];
    res.ks.forEach((k) => {
      const cnt = {};
      for (let i = 0; i < res.n; i++) cnt[res.assign[k][i]] = (cnt[res.assign[k][i]] || 0) + 1;
      const sizes = Object.keys(cnt).sort((a, b) => a - b).map((c) => cnt[c]).join('/');
      lines.push([k, res.area[k].toFixed(6), res.delta[k].toFixed(6), sizes].join(','));
    });
    return lines.join('\n');
  }

  root.CONS = {
    DISTS: DISTS, CLUSTERS: CLUSTERS,
    toNum: toNum, isNumCell: isNumCell,
    parse: parse, distMatrix: distMatrix, averageLinkage: averageLinkage,
    cutTree: cutTree, kmeans: kmeans, pam: pam,
    consensus: consensus, csvMatrix: csvMatrix, csvSummary: csvSummary,
  };
})(window);
