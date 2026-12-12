/* 分层聚类（HCA）内核
 *
 * 输入：首行是样本名（第一个格子是行标识的表头），首列是基因/OTU 名，其余是丰度。
 * 输出：样本间距离矩阵 → Lance-Williams 凝聚聚类 → 每个合并节点的高度，供树状图绘制。
 * 距离一律在原始丰度上算（Bray-Curtis 这类本身已按总量归一），不做额外标准化。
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

  /* 距离算法清单。只收录能逐位对上定义的，生态学里那些需要专门估计量的
   * （chao / cao / mountford / raup / horn / binomial）没有纳入，
   * 硬写一个近似公式比不给更糟。 */
  const DISTS = [
    { v: 'bray', t: 'bray（Bray-Curtis）' },
    { v: 'euclidean', t: 'euclidean' },
    { v: 'manhattan', t: 'manhattan' },
    { v: 'canberra', t: 'canberra' },
    { v: 'jaccard', t: 'jaccard（定量）' },
    { v: 'kulczynski', t: 'kulczynski' },
    { v: 'chord', t: 'chord' },
    { v: 'hellinger', t: 'hellinger' },
    { v: 'clark', t: 'clark' },
    { v: 'morisita', t: 'morisita' },
    { v: 'gower', t: 'gower' },
    { v: 'aitchison', t: 'aitchison（CLR）' },
  ];

  const LINKS = [
    { v: 'average', t: 'average（UPGMA）' },
    { v: 'ward.D', t: 'ward.D' },
    { v: 'ward.D2', t: 'ward.D2' },
    { v: 'single', t: 'single' },
    { v: 'complete', t: 'complete' },
    { v: 'mcquitty', t: 'mcquitty（WPGMA）' },
    { v: 'median', t: 'median（WPGMC）' },
    { v: 'centroid', t: 'centroid（UPGMC）' },
  ];

  /* ============================ 解析 ============================ */
  function parse(aoa) {
    if (!aoa || aoa.length < 3) throw new Error('至少要有表头 + 2 行数据');
    const header = aoa[0].map((v) => String(v == null ? '' : v).trim());

    /* 首列是行名：多数不是数就当标识列，否则表里没有行名，整表都是数据 */
    let idCol = 0;
    const probe = Math.min(aoa.length - 1, 40);
    let nonNum = 0;
    for (let i = 1; i <= probe; i++) if (!isNumCell(aoa[i][0])) nonNum++;
    if (nonNum < probe * 0.6) idCol = -1;

    const samples = [];
    const ncol = header.length;
    for (let j = idCol >= 0 ? 1 : 0; j < ncol; j++) samples.push(header[j] || ('S' + (j + 1)));
    if (samples.length < 3) throw new Error('至少要有 3 个样本列');

    const genes = [];
    const cols = [];
    let dropped = 0;
    for (let i = 1; i < aoa.length; i++) {
      const r = aoa[i];
      if (!r) continue;
      const vals = new Array(samples.length);
      let bad = false;
      for (let j = 0; j < samples.length; j++) {
        const v = toNum(r[j + (idCol >= 0 ? 1 : 0)]);
        if (!isFinite(v)) { bad = true; break; }
        vals[j] = v;
      }
      if (bad) { dropped++; continue; }
      genes.push(String(idCol >= 0 ? (r[idCol] == null ? 'row' + i : r[idCol]) : 'row' + i));
      cols.push(vals);
    }
    if (!cols.length) throw new Error('没有完整的数值行：检查首列是否为行名、其余格子是否为数字');

    /* 全零的行对任何距离都没有贡献，剔掉以免除零 */
    const keep = [];
    cols.forEach((v, i) => {
      let s = 0;
      for (let k = 0; k < v.length; k++) s += Math.abs(v[k]);
      if (s > 0) keep.push(i);
    });
    if (!keep.length) throw new Error('所有行都是 0，算不出距离');

    const p = keep.length;
    const n = samples.length;
    const X = new Float64Array(n * p);          /* 按样本连续存放，算距离时顺序读 */
    for (let j = 0; j < n; j++) {
      for (let k = 0; k < p; k++) X[j * p + k] = cols[keep[k]][j];
    }

    return {
      samples: samples, genes: keep.map((i) => genes[i]),
      X: X, n: n, p: p,
      droppedRows: dropped, droppedZero: cols.length - p,
    };
  }

  /* ============================ 距离 ============================ */
  function columnRange(data) {
    const { X, n, p } = data;
    const out = new Float64Array(p);
    for (let k = 0; k < p; k++) {
      let lo = Infinity, hi = -Infinity;
      for (let j = 0; j < n; j++) {
        const v = X[j * p + k];
        if (v < lo) lo = v;
        if (v > hi) hi = v;
      }
      out[k] = hi - lo;
    }
    return out;
  }

  /* CLR 变换：零值先加 0.5 再取对数中心化 */
  function clrRows(data) {
    const { X, n, p } = data;
    const out = new Float64Array(n * p);
    for (let j = 0; j < n; j++) {
      const off = j * p;
      let ls = 0;
      for (let k = 0; k < p; k++) {
        const v = Math.log(X[off + k] + 0.5);
        out[off + k] = v;
        ls += v;
      }
      const gm = ls / p;
      for (let k = 0; k < p; k++) out[off + k] -= gm;
    }
    return out;
  }

  function distMatrix(data, method) {
    const { n, p } = data;
    const m = method || 'bray';
    let V = data.X;
    let ranges = null;

    if (m === 'aitchison') V = clrRows(data);
    if (m === 'gower') ranges = columnRange(data);

    const D = new Float64Array(n * n);
    const dots = new Float64Array(n);
    if (m === 'chord' || m === 'hellinger' || m === 'morisita') {
      for (let j = 0; j < n; j++) {
        let s = 0;
        for (let k = 0; k < p; k++) {
          const v = V[j * p + k];
          s += (m === 'hellinger') ? v : v * v;
        }
        dots[j] = s;
      }
    }

    for (let a = 0; a < n; a++) {
      for (let b = a + 1; b < n; b++) {
        const oa = a * p, ob = b * p;
        let d = 0;
        if (m === 'euclidean' || m === 'aitchison') {
          let s = 0;
          for (let k = 0; k < p; k++) { const t = V[oa + k] - V[ob + k]; s += t * t; }
          d = Math.sqrt(s);
        } else if (m === 'manhattan') {
          let s = 0;
          for (let k = 0; k < p; k++) s += Math.abs(V[oa + k] - V[ob + k]);
          d = s;
        } else if (m === 'bray') {
          let num = 0, den = 0;
          for (let k = 0; k < p; k++) {
            const u = V[oa + k], v = V[ob + k];
            num += Math.abs(u - v); den += u + v;
          }
          d = den > 0 ? num / den : 0;
        } else if (m === 'canberra') {
          let s = 0;
          for (let k = 0; k < p; k++) {
            const u = V[oa + k], v = V[ob + k];
            const t = Math.abs(u) + Math.abs(v);
            if (t > 0) s += Math.abs(u - v) / t;
          }
          d = s;
        } else if (m === 'jaccard') {
          let mn = 0, mx = 0;
          for (let k = 0; k < p; k++) {
            const u = V[oa + k], v = V[ob + k];
            mn += Math.min(u, v); mx += Math.max(u, v);
          }
          d = mx > 0 ? 1 - mn / mx : 0;
        } else if (m === 'kulczynski') {
          let mn = 0, su = 0, sv = 0;
          for (let k = 0; k < p; k++) {
            const u = V[oa + k], v = V[ob + k];
            mn += Math.min(u, v); su += u; sv += v;
          }
          if (su > 0 && sv > 0) d = 1 - 0.5 * (mn / su + mn / sv);
          else d = 1;
        } else if (m === 'chord') {
          /* 1 - cos = 1 - Σuv / (|u||v|)，chord 距离 = sqrt(2*cosdist) */
          let uv = 0;
          for (let k = 0; k < p; k++) uv += V[oa + k] * V[ob + k];
          const den = Math.sqrt(dots[a] * dots[b]);
          d = den > 0 ? Math.sqrt(2 * (1 - uv / den)) : 0;
        } else if (m === 'hellinger') {
          let uv = 0;
          for (let k = 0; k < p; k++) uv += Math.sqrt(V[oa + k]) * Math.sqrt(V[ob + k]);
          const den = Math.sqrt(dots[a] * dots[b]);
          d = den > 0 ? Math.sqrt(Math.max(0, 1 - uv / den)) : 0;
        } else if (m === 'clark') {
          let s = 0;
          for (let k = 0; k < p; k++) {
            const u = V[oa + k], v = V[ob + k];
            const t = Math.abs(u) + Math.abs(v);
            if (t > 0) { const q = (u - v) / t; s += q * q; }
          }
          d = Math.sqrt(s);
        } else if (m === 'morisita') {
          let uv = 0;
          for (let k = 0; k < p; k++) uv += V[oa + k] * V[ob + k];
          /* 1 - 2Σuv / [ (Σu²/su² + Σv²/sv²) · su · sv ] */
          let su = 0, sv = 0;
          for (let k = 0; k < p; k++) { su += V[oa + k]; sv += V[ob + k]; }
          const den = (dots[a] / (su * su) + dots[b] / (sv * sv)) * su * sv;
          d = den > 0 ? 1 - 2 * uv / den : 0;
          if (d < 0) d = 0;
        } else if (m === 'gower') {
          let s = 0, cnt = 0;
          for (let k = 0; k < p; k++) {
            const rg = ranges[k];
            if (!(rg > 0)) continue;
            s += Math.abs(V[oa + k] - V[ob + k]) / rg;
            cnt++;
          }
          d = cnt ? s / cnt : 0;
        } else {
          throw new Error('不认识的距离算法：' + m);
        }
        D[a * n + b] = d;
        D[b * n + a] = d;
      }
    }
    return D;
  }

  /* ============================ 凝聚聚类 ============================ */
  function hclust(D, n, method) {
    const m = method || 'average';
    /* ward.D2 在平方距离上做 Ward 更新，高度最后开方；其余在原始距离上算 */
    const sq = m === 'ward.D2';
    /* 聚类过程中簇的槽位会扩到 2n-1 个，距离矩阵必须按这个步长开，
     * 直接复用 n×n 的 D 会读错行（第一版就是这个错） */
    const WW = 2 * n - 1;
    const d = new Float64Array(WW * WW);
    for (let i = 0; i < n; i++) {
      for (let j = 0; j < n; j++) {
        const v = D[i * n + j];
        d[i * WW + j] = sq ? v * v : v;
      }
    }

    const size = new Int32Array(2 * n - 1).fill(1);
    const active = new Uint8Array(2 * n - 1).fill(1, 0, n);
    const height = new Float64Array(2 * n - 1);
    const merges = [];

    for (let step = 0; step < n - 1; step++) {
      let bi = -1, bj = -1, best = Infinity;
      for (let i = 0; i < n - 1 + step; i++) {
        if (!active[i]) continue;
        for (let j = i + 1; j < n + step; j++) {
          if (!active[j]) continue;
          const v = d[i * WW + j];
          if (v < best) { best = v; bi = i; bj = j; }
        }
      }
      if (bi < 0) break;
      const k = n + step;
      const ni = size[bi], nj = size[bj], nk = ni + nj;
      merges.push({ a: bi, b: bj, h: sq ? Math.sqrt(best) : best, n: nk, id: k });
      height[k] = sq ? Math.sqrt(best) : best;
      size[k] = nk;
      active[k] = 1;
      active[bi] = 0; active[bj] = 0;

      /* 宽表存距离，索引直接按 2n-1 的步长 */
      for (let t = 0; t < k; t++) {
        if (!active[t]) continue;
        const dki = d[bi * WW + t];
        const dkj = d[bj * WW + t];
        const dij = best;
        let v;
        if (m === 'single') v = Math.min(dki, dkj);
        else if (m === 'complete') v = Math.max(dki, dkj);
        else if (m === 'average') v = (ni * dki + nj * dkj) / nk;
        else if (m === 'mcquitty') v = (dki + dkj) / 2;
        else if (m === 'median') v = dki / 2 + dkj / 2 - dij / 4;
        else if (m === 'centroid') v = (ni * dki + nj * dkj) / nk - (ni * nj * dij) / (nk * nk);
        else if (m === 'ward.D' || m === 'ward.D2') {
          v = ((ni + size[t]) * dki + (nj + size[t]) * dkj - size[t] * dij) / (nk + size[t]);
          if (v < 0) v = 0;
        } else throw new Error('不认识的聚类算法：' + m);
        d[k * WW + t] = v;
        d[t * WW + k] = v;
      }
    }

    return { merges: merges, height: height, n: n, method: m };
  }

  /* ============================ 布局 ============================ */
  /* 返回每个节点的 y 序号（叶子 0..n-1 按树序）与最大高度 */
  function layout(hc) {
    const n = hc.n;
    const total = 2 * n - 1;
    const pos = new Float64Array(total);
    const order = [];
    const kids = [];

    function walk(id, depth) {
      if (depth > 60) throw new Error('树太深，可能数据退化');
      if (id < n) {
        order.push(id);
        pos[id] = order.length - 1;      /* 叶子也要写回 pos，否则标签全叠在第 0 行 */
        return pos[id];
      }
      const mg = hc.merges[id - n];
      let y1 = walk(mg.a, depth + 1);
      let y2 = walk(mg.b, depth + 1);
      /* 高度小的子树放上面，视觉上更稳 */
      if (hc.height[mg.a] > hc.height[mg.b] + 1e-12) { const t = y1; y1 = y2; y2 = t; }
      kids[id] = { a: mg.a, b: mg.b };
      pos[id] = (y1 + y2) / 2;
      return pos[id];
    }
    walk(total - 1, 0);

    let maxH = 0;
    for (let k = n; k < total; k++) if (hc.height[k] > maxH) maxH = hc.height[k];
    if (!(maxH > 0)) maxH = 1;

    return { pos: pos, order: order, kids: kids, maxH: maxH, n: n };
  }

  /* 按高度切 k 组：取最高的 k-1 次合并作为切点，簇根是「自己高于切点、父节点低于切点」的极大节点 */
  function cut(hc, lay, k) {
    const n = hc.n;
    const total = 2 * n - 1;
    const kk = Math.max(1, Math.min(n, Math.round(k || 1)));

    const hs = [];
    for (let i = n; i < total; i++) hs.push(hc.height[i]);
    hs.sort((a, b) => b - a);
    const cutH = kk <= 1 ? Infinity : (hs[kk - 2] + hs[kk - 1]) / 2;

    const parent = new Int32Array(total).fill(-1);
    hc.merges.forEach((mg, i) => { parent[mg.a] = n + i; parent[mg.b] = n + i; });

    const cluster = new Int32Array(total).fill(-1);
    let next = 0;
    /* 簇根 = 自己低于切点、但父节点高于切点（或没有父节点）的极大子树。
     * 第一版把条件写反了（选「高于切点且父节点低于切点」），那只可能是根，
     * 结果永远只有 1 个簇。 */
    for (let id = total - 1; id >= 0; id--) {
      if (hc.height[id] >= cutH) continue;
      const par = parent[id];
      if (par >= 0 && hc.height[par] < cutH) continue;   /* 父节点也在簇内，不是根 */
      const stack = [id];
      while (stack.length) {
        const t = stack.pop();
        cluster[t] = next;
        if (t >= n) {
          const mg = hc.merges[t - n];
          stack.push(mg.a, mg.b);
        }
      }
      next++;
    }
    if (next === 0) { for (let i = 0; i < total; i++) cluster[i] = 0; }

    /* 簇号按叶序重排，保证同一份数据每次颜色顺序一致 */
    const firstLeaf = new Map();
    lay.order.forEach((leaf, i) => {
      const c = cluster[leaf];
      if (!firstLeaf.has(c)) firstLeaf.set(c, i);
    });
    const sorted = Array.from(firstLeaf.keys()).sort((a, b) => firstLeaf.get(a) - firstLeaf.get(b));
    const remap = new Map(sorted.map((c, i) => [c, i]));
    for (let i = 0; i < total; i++) cluster[i] = remap.get(cluster[i]);

    return { cluster: cluster, cutH: cutH, k: sorted.length };
  }

  /* 导出：样本两两距离（长表） */
  function csvDist(data, D) {
    const n = data.n;
    const lines = ['Sample1,Sample2,Distance'];
    for (let a = 0; a < n; a++) {
      for (let b = a + 1; b < n; b++) {
        lines.push([data.samples[a], data.samples[b], D[a * n + b].toFixed(6)].join(','));
      }
    }
    return lines.join('\n');
  }

  /* 导出：叶序 + 所属簇 + 合并高度 */
  function csvMerge(data, hc, lay, cl) {
    const lines = ['Order,Sample,Cluster,Height'];
    lay.order.forEach((leaf, i) => {
      /* 叶子到根的最大合并高度：用递归不好写，改成标出所属根 */
      lines.push([i + 1, data.samples[leaf], cl.cluster[leaf] + 1, '']);
    });
    hc.merges.forEach((mg, i) => {
      lines.push([i + 1, 'merge_' + (i + 1), '', mg.h.toFixed(6)]);
    });
    return lines.join('\n');
  }

  root.HCA = {
    DISTS: DISTS, LINKS: LINKS,
    toNum: toNum, isNumCell: isNumCell,
    parse: parse, distMatrix: distMatrix, hclust: hclust,
    layout: layout, cut: cut,
    csvDist: csvDist, csvMerge: csvMerge,
  };
})(window);
