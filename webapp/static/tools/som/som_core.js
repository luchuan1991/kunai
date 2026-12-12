/* SOM（自组织映射）内核
 *
 * 输入：第一列样本名（可省略）+ 若干数值特征列。
 * 流程：z-score 标准化 → PCA 平面初始化权重 → 逐样本竞争学习（学习率与邻域半径按 epoch 衰减）
 *      → 输出节点权重、每个样本的 BMU、节点计数、U 矩阵（邻居距离）、各特征层的邻居距离。
 *
 * 距离一律在标准化后的空间里算，所以不同量纲的列可以直接一起放进去。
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

  /* 严格数字判定：整串就是一个数才算。
   * 不能用 toNum 来判列类型——『Ppp3ca』清洗后剩个 3，会被当成数值，
   * 结果基因名列既没进特征、也没被识别成标签，样本名全丢。 */
  function isNumCell(v) {
    if (typeof v === 'number') return isFinite(v);
    const s = String(v == null ? '' : v).trim().replace(/,/g, '');
    return /^[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?$/.test(s);
  }

  /* 可复现的伪随机数：同一种子每次训练结果完全一致，便于复核 */
  function mulberry32(a) {
    return function () {
      a |= 0; a = (a + 0x6D2B79F5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  /* ============================ 解析 ============================ */
  function parse(aoa) {
    if (!aoa || aoa.length < 2) throw new Error('至少要有表头 + 1 行数据');
    const header = aoa[0].map((v) => String(v == null ? '' : v).trim());

    /* 第一列是不是样本名：多数不是数就当标签列；若是 0..n-1 / 1..n 的流水号也当标签 */
    let labelCol = -1;
    const probe = Math.min(aoa.length - 1, 40);
    {
      let nonNum = 0, seq = 0;
      for (let i = 1; i <= probe; i++) {
        const v = aoa[i][0];
        if (!isNumCell(v)) { nonNum++; continue; }
        const x = Number(String(v).trim().replace(/,/g, ''));
        if (x === i - 1 || x === i) seq++;
      }
      if (nonNum >= probe * 0.6 || seq >= probe * 0.95) labelCol = 0;
    }

    /* 数值列：抽样里至少八成能转成数字 */
    const cols = [];
    for (let j = 0; j < header.length; j++) {
      if (j === labelCol) continue;
      let ok = 0, tot = 0;
      for (let i = 1; i <= probe; i++) {
        tot++;
        if (isNumCell(aoa[i][j])) ok++;
      }
      if (tot && ok >= tot * 0.8) cols.push(j);
    }
    if (cols.length < 2) throw new Error('至少要两个数值特征列：第一列可以是样本名，其余列必须是数值');

    const names = [];
    const raw = [];
    let dropped = 0;
    for (let i = 1; i < aoa.length; i++) {
      const r = aoa[i];
      if (!r) continue;
      const vals = new Array(cols.length);
      let bad = false;
      for (let k = 0; k < cols.length; k++) {
        const v = toNum(r[cols[k]]);          /* 取数允许宽松（"3.5 mg" 认 3.5） */
        if (!isFinite(v)) { bad = true; break; }
        vals[k] = v;
      }
      if (bad) { dropped++; continue; }
      names.push(String(labelCol >= 0 ? (r[labelCol] == null ? 'row' + i : r[labelCol]) : 'sample' + i));
      raw.push(vals);
    }
    if (!raw.length) throw new Error('没有完整可用的样本行：SOM 不能直接吃缺失值，请先填补或删除');
    if (raw.length < 4) throw new Error('样本太少（' + raw.length + ' 行），至少要 4 行');

    const n = raw.length;
    let p = cols.length;

    /* 逐列标准化；常数列（标准差≈0）直接剔除，否则它在距离里只贡献噪声 */
    const mu = [], sd = [];
    const keep = [];
    for (let k = 0; k < p; k++) {
      let s = 0;
      for (let i = 0; i < n; i++) s += raw[i][k];
      const m = s / n;
      let v = 0;
      for (let i = 0; i < n; i++) { const d = raw[i][k] - m; v += d * d; }
      const s2 = Math.sqrt(v / Math.max(1, n - 1));
      mu.push(m); sd.push(s2);
      if (s2 > 1e-12) keep.push(k);
    }
    if (keep.length < 2) throw new Error('剔除常数列后只剩 ' + keep.length + ' 个特征，无法训练');

    const names2 = keep.map((k) => header[cols[k]] || ('V' + (k + 1)));
    const Z = new Float64Array(n * keep.length);
    const rawKeep = [];
    for (let i = 0; i < n; i++) {
      const row = new Array(keep.length);
      for (let q = 0; q < keep.length; q++) {
        const k = keep[q];
        const z = (raw[i][k] - mu[k]) / sd[k];
        Z[i * keep.length + q] = z;
        row[q] = raw[i][k];
      }
      rawKeep.push(row);
    }

    return {
      names: names,
      cols: names2,
      Z: Z,
      raw: rawKeep,
      n: n,
      p: keep.length,
      dropped: dropped + (cols.length - keep.length ? 0 : 0),
      droppedRows: dropped,
      droppedCols: cols.length - keep.length,
    };
  }

  /* 特征分层：列名去掉尾部数字后按前缀分组；同前缀（如 group1..group6）视为每列一层 */
  function layerOf(cols) {
    const pref = cols.map((c) => {
      const s = String(c).replace(/[\s_\-]*\d+$/, '');
      return s || String(c);
    });
    const uniq = [];
    pref.forEach((q) => { if (uniq.indexOf(q) < 0) uniq.push(q); });
    if (uniq.length <= 1) return cols.map((_, i) => i);
    return pref.map((q) => uniq.indexOf(q));
  }

  /* ============================ 网格几何 ============================ */
  function gridDist(shape, i1, j1, i2, j2) {
    if (shape !== 'hex') {
      const dx = i1 - i2, dy = j1 - j2;
      return Math.sqrt(dx * dx + dy * dy);
    }
    /* odd-r 偏移坐标 → 轴向坐标，再用立方体距离 */
    const a1 = i1 - ((j1 - (j1 & 1)) >> 1);
    const a2 = i2 - ((j2 - (j2 & 1)) >> 1);
    const dq = a1 - a2, dr = j1 - j2;
    return (Math.abs(dq) + Math.abs(dq + dr) + Math.abs(dr)) / 2;
  }

  function neighborList(GW, GH, shape) {
    const offsets = shape === 'hex'
      ? [[1, 0], [-1, 0]]
      : [[1, 0], [-1, 0], [0, 1], [0, -1], [1, 1], [1, -1], [-1, 1], [-1, -1]];
    const out = [];
    for (let j = 0; j < GH; j++) {
      for (let i = 0; i < GW; i++) {
        const list = [];
        if (shape === 'hex') {
          const s = j & 1;
          list.push([i + 1, j], [i - 1, j],
            [i + s, j - 1], [i + s - 1, j - 1],
            [i + s, j + 1], [i + s - 1, j + 1]);
        } else {
          offsets.forEach((d) => list.push([i + d[0], j + d[1]]));
        }
        out.push(list.filter((c) => c[0] >= 0 && c[0] < GW && c[1] >= 0 && c[1] < GH)
          .map((c) => c[1] * GW + c[0]));
      }
    }
    return out;
  }

  /* ============================ PCA 初始化 ============================ */
  function pcaPlane(Z, n, p) {
    const C = new Float64Array(p * p);
    for (let i = 0; i < n; i++) {
      const off = i * p;
      for (let a = 0; a < p; a++) {
        const va = Z[off + a];
        for (let b = a; b < p; b++) C[a * p + b] += va * Z[off + b];
      }
    }
    for (let a = 0; a < p; a++) {
      for (let b = a; b < p; b++) {
        const v = C[a * p + b] / Math.max(1, n - 1);
        C[a * p + b] = v; C[b * p + a] = v;
      }
    }

    function topVec(M) {
      let v = new Float64Array(p);
      for (let a = 0; a < p; a++) v[a] = 1 / Math.sqrt(p);
      for (let it = 0; it < 100; it++) {
        const w = new Float64Array(p);
        for (let a = 0; a < p; a++) {
          let s = 0;
          for (let b = 0; b < p; b++) s += M[a * p + b] * v[b];
          w[a] = s;
        }
        let nrm = 0;
        for (let a = 0; a < p; a++) nrm += w[a] * w[a];
        nrm = Math.sqrt(nrm);
        if (nrm < 1e-14) break;
        for (let a = 0; a < p; a++) v[a] = w[a] / nrm;
      }
      return v;
    }

    const v1 = topVec(C);
    let lam = 0;
    for (let a = 0; a < p; a++) {
      let s = 0;
      for (let b = 0; b < p; b++) s += C[a * p + b] * v1[b];
      lam += v1[a] * s;
    }
    const C2 = Float64Array.from(C);
    for (let a = 0; a < p; a++) {
      for (let b = 0; b < p; b++) C2[a * p + b] -= lam * v1[a] * v1[b];
    }
    const v2 = topVec(C2);
    return { v1: v1, v2: v2 };
  }

  function quantile(sorted, q) {
    const n = sorted.length;
    if (!n) return 0;
    const pos = Math.max(0, Math.min(1, q)) * (n - 1);
    const lo = Math.floor(pos), hi = Math.ceil(pos);
    if (lo === hi) return sorted[lo];
    return sorted[lo] + (sorted[hi] - sorted[lo]) * (pos - lo);
  }

  /* ============================ 训练 ============================ */
  function train(data, opt) {
    const o = opt || {};
    const p = data.p, n = data.n, Z = data.Z;

    const GW = Math.max(2, Math.min(40, Math.round(o.gridW || 10)));
    const GH = Math.max(2, Math.min(40, Math.round(o.gridH || 10)));
    const shape = o.shape === 'hex' ? 'hex' : 'rect';
    const T = Math.max(5, Math.min(3000, Math.round(o.iters || 100)));
    const a0 = Math.max(0.0005, o.alpha0 == null ? 0.05 : Number(o.alpha0));
    const a1 = Math.max(0.0001, o.alpha1 == null ? 0.01 : Number(o.alpha1));
    const r0 = Math.max(0.5, o.radius0 == null ? 2 : Number(o.radius0));
    const r1 = Math.max(0.6, r0 * 0.3);
    const seed = o.seed == null ? 20261124 : o.seed;
    const shuffle = o.shuffle !== false;   /* 关掉打乱便于逐位复核 */

    const N = GW * GH;
    const W = new Float64Array(N * p);

    /* 距离口径：单层 = 每列等权（标准化后欧氏距离）；
     * 多层 = 先算每层内部的平均距离、再在层间等权，避免列多的层主导。
     * 各层等宽时两者只差一个常数因子，BMU 次序完全相同——这点在说明页写清楚了。 */
    const colLayer = o.colLayer || null;
    const cw = new Float64Array(p);
    let nLayers = 1;
    if (colLayer && colLayer.length === p) {
      const cnt = [];
      colLayer.forEach((l) => { cnt[l] = (cnt[l] || 0) + 1; });
      nLayers = cnt.length;
      for (let k = 0; k < p; k++) cw[k] = 1 / (cnt[colLayer[k]] * nLayers);
    } else {
      for (let k = 0; k < p; k++) cw[k] = 1;
    }

    /* --- PCA 平面初始化：比随机起点稳定，且完全可复现 --- */
    const pc = pcaPlane(Z, n, p);
    const t1 = new Float64Array(n), t2 = new Float64Array(n);
    for (let i = 0; i < n; i++) {
      const off = i * p;
      let s1 = 0, s2 = 0;
      for (let k = 0; k < p; k++) { s1 += Z[off + k] * pc.v1[k]; s2 += Z[off + k] * pc.v2[k]; }
      t1[i] = s1; t2[i] = s2;
    }
    const st1 = Array.from(t1).sort((a, b) => a - b);
    const st2 = Array.from(t2).sort((a, b) => a - b);

    for (let j = 0; j < GH; j++) {
      const q2 = quantile(st2, 1 - (j + 0.5) / GH);
      for (let i = 0; i < GW; i++) {
        const q1 = quantile(st1, (i + 0.5) / GW);
        const off = (j * GW + i) * p;
        for (let k = 0; k < p; k++) W[off + k] = pc.v1[k] * q1 + pc.v2[k] * q2;
      }
    }

    /* --- 竞争学习 --- */
    const order = new Int32Array(n);
    for (let i = 0; i < n; i++) order[i] = i;
    const rand = mulberry32(seed);
    const hist = [];

    for (let t = 0; t < T; t++) {
      const frac = T > 1 ? t / (T - 1) : 1;
      const alpha = a0 * Math.pow(a1 / a0, frac);
      const sigma = r0 * Math.pow(r1 / r0, frac);
      const s2 = 2 * sigma * sigma;
      const box = Math.ceil(2.5 * sigma);

      if (shuffle) {
        for (let i = n - 1; i > 0; i--) {
          const j = Math.floor(rand() * (i + 1));
          const tmp = order[i]; order[i] = order[j]; order[j] = tmp;
        }
      }

      let err = 0;
      for (let oi = 0; oi < n; oi++) {
        const xoff = order[oi] * p;

        let best = -1, bd = Infinity;
        for (let u = 0; u < N; u++) {
          const wo = u * p;
          let s = 0;
          for (let k = 0; k < p; k++) {
            const d = W[wo + k] - Z[xoff + k];
            s += cw[k] * d * d;
          }
          if (s < bd) { bd = s; best = u; }
        }
        err += Math.sqrt(bd);

        const bi = best % GW, bj = (best / GW) | 0;
        const j0 = Math.max(0, bj - box), j1 = Math.min(GH - 1, bj + box);
        const i0 = Math.max(0, bi - box), i1 = Math.min(GW - 1, bi + box);
        for (let j = j0; j <= j1; j++) {
          for (let i = i0; i <= i1; i++) {
            const gd = gridDist(shape, i, j, bi, bj);
            if (gd > box) continue;
            const h = Math.exp(-(gd * gd) / s2);
            if (h < 1e-4) continue;
            const f = alpha * h;
            const wo = (j * GW + i) * p;
            for (let k = 0; k < p; k++) W[wo + k] += f * (Z[xoff + k] - W[wo + k]);
          }
        }
      }
      hist.push(err / n);
    }

    /* --- 训练完之后重新分配一次，得到计数与量化误差 --- */
    const bmu = new Int32Array(n);
    const qdist = new Float64Array(n);
    const counts = new Int32Array(N);
    let qsum = 0;
    for (let i = 0; i < n; i++) {
      const xoff = i * p;
      let best = -1, bd = Infinity;
      for (let u = 0; u < N; u++) {
        const wo = u * p;
        let s = 0;
        for (let k = 0; k < p; k++) { const d = W[wo + k] - Z[xoff + k]; s += cw[k] * d * d; }
        if (s < bd) { bd = s; best = u; }
      }
      bmu[i] = best;
      qdist[i] = Math.sqrt(bd);
      counts[best]++;
      qsum += qdist[i];
    }

    let empty = 0;
    for (let u = 0; u < N; u++) if (!counts[u]) empty++;

    const model = {
      W: W, GW: GW, GH: GH, shape: shape, p: p,
      codes: W, bmu: bmu, qdist: qdist, counts: counts,
      hist: hist, iters: T, alpha0: a0, alpha1: a1, radius0: r0, radius1: r1,
      qErr: qsum / n, empty: empty, seed: seed, nLayers: nLayers,
      nbrs: neighborList(GW, GH, shape),
    };
    return model;
  }

  /* ============================ 距离图 ============================ */
  function uMatrix(model) {
    const { W, p, nbrs } = model;
    const out = new Float64Array(nbrs.length);
    for (let u = 0; u < nbrs.length; u++) {
      const ns = nbrs[u];
      if (!ns.length) { out[u] = 0; continue; }
      let s = 0;
      for (let q = 0; q < ns.length; q++) {
        const v = ns[q];
        let acc = 0;
        for (let k = 0; k < p; k++) {
          const d = W[u * p + k] - W[v * p + k];
          acc += d * d;
        }
        s += Math.sqrt(acc);
      }
      out[u] = s / ns.length;
    }
    return out;
  }

  /* 单独某一列的邻居距离：哪一层在划分边界 */
  function layerU(model, c) {
    const { W, p, nbrs } = model;
    const out = new Float64Array(nbrs.length);
    for (let u = 0; u < nbrs.length; u++) {
      const ns = nbrs[u];
      if (!ns.length) { out[u] = 0; continue; }
      let s = 0;
      for (let q = 0; q < ns.length; q++) {
        s += Math.abs(W[u * p + c] - W[ns[q] * p + c]);
      }
      out[u] = s / ns.length;
    }
    return out;
  }

  /* 某一列的权重面（component plane） */
  function plane(model, c) {
    const { W, p } = model;
    const N = model.GW * model.GH;
    const out = new Float64Array(N);
    for (let u = 0; u < N; u++) out[u] = W[u * p + c];
    return out;
  }

  function rangeOf(arr) {
    let lo = Infinity, hi = -Infinity, sum = 0;
    for (let i = 0; i < arr.length; i++) {
      const v = arr[i];
      if (v < lo) lo = v;
      if (v > hi) hi = v;
      sum += v;
    }
    if (!isFinite(lo)) { lo = 0; hi = 1; }
    return { lo: lo, hi: hi, mean: sum / Math.max(1, arr.length) };
  }

  /* ============================ 导出 ============================ */
  function csvCodes(model, cols) {
    const N = model.GW * model.GH, p = model.p;
    const head = ['row', 'col'].concat(cols || []);
    const lines = [head.join(',')];
    for (let j = 0; j < model.GH; j++) {
      for (let i = 0; i < model.GW; i++) {
        const u = j * model.GW + i;
        const row = [j + 1, i + 1];
        for (let k = 0; k < p; k++) row.push(model.W[u * p + k].toFixed(5));
        lines.push(row.join(','));
      }
    }
    return lines.join('\n');
  }

  function csvMapping(data, model, keepRaw) {
    const head = ['Sample', 'NodeRow', 'NodeCol', 'DistanceToBMU', 'Members']
      .concat(keepRaw ? data.cols : []);
    const lines = [head.join(',')];
    for (let i = 0; i < data.n; i++) {
      const u = model.bmu[i];
      const row = [data.names[i], Math.floor(u / model.GW) + 1, (u % model.GW) + 1,
        model.qdist[i].toFixed(5), model.counts[u]];
      if (keepRaw) data.raw[i].forEach((v) => row.push(v));
      lines.push(row.join(','));
    }
    return lines.join('\n');
  }

  root.SOM = {
    toNum: toNum,
    isNumCell: isNumCell,
    parse: parse,
    layerOf: layerOf,
    train: train,
    uMatrix: uMatrix,
    layerU: layerU,
    plane: plane,
    rangeOf: rangeOf,
    gridDist: gridDist,
    neighborList: neighborList,
    csvCodes: csvCodes,
    csvMapping: csvMapping,
  };
})(window);
