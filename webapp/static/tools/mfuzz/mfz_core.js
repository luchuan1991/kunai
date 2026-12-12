/* Mfuzz 软聚类内核
 *
 * 与时序硬聚类不同，这里每个基因对每个簇都有一个 0–1 的隶属度（一行和为 1），
 * 用模糊 c 均值（FCM）迭代求解：隶属度越高，说明这个基因越像该簇的中心曲线。
 *
 * 流程：逐基因标准化（(x−均值)/标准差）→ FCM → 按簇中心均值排序重新编号。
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

  /* ============================ 解析 ============================ */
  /* 行 = 基因，列 = 时间点 */
  function parse(aoa, opt) {
    const o = opt || {};
    if (!aoa || aoa.length < 3) throw new Error('至少要有表头 + 2 行数据');
    const header = aoa[0].map((v) => String(v == null ? '' : v).trim());

    let idCol = 0;
    const probe = Math.min(aoa.length - 1, 40);
    let nonNum = 0;
    for (let i = 1; i <= probe; i++) if (!isNumCell(aoa[i][0])) nonNum++;
    if (nonNum < probe * 0.6) idCol = -1;

    const times = [];
    for (let j = idCol >= 0 ? 1 : 0; j < header.length; j++) times.push(header[j] || ('T' + (j + 1)));
    if (times.length < 3) throw new Error('至少要有 3 个时间点');

    const ids = [];
    const raw = [];
    let dropped = 0;
    for (let i = 1; i < aoa.length; i++) {
      const r = aoa[i];
      if (!r) continue;
      const vals = new Array(times.length);
      let bad = false;
      for (let j = 0; j < times.length; j++) {
        const v = toNum(r[j + (idCol >= 0 ? 1 : 0)]);
        if (!isFinite(v)) { bad = true; break; }
        vals[j] = v;
      }
      if (bad) { dropped++; continue; }
      ids.push(String(idCol >= 0 ? (r[idCol] == null ? 'g' + i : r[idCol]) : 'g' + i));
      raw.push(vals);
    }
    if (!raw.length) throw new Error('没有完整的数值行');

    const p = times.length;
    const n = raw.length;
    const X = new Float64Array(n * p);
    let constant = 0;
    const keep = [];
    for (let i = 0; i < n; i++) {
      const row = raw[i];
      let sum = 0;
      for (let k = 0; k < p; k++) sum += row[k];
      const mu = sum / p;
      let v = 0;
      for (let k = 0; k < p; k++) { const d = row[k] - mu; v += d * d; }
      const sd = Math.sqrt(v / Math.max(1, p - 1));
      if (o.standardize !== false) {
        /* 时序上完全平的基因没法标准化，也提供不了形状信息 */
        if (sd < 1e-12) { constant++; continue; }
        for (let k = 0; k < p; k++) X[keep.length * p + k] = (row[k] - mu) / sd;
      } else {
        if (sd < 1e-12) { constant++; continue; }
        for (let k = 0; k < p; k++) X[keep.length * p + k] = row[k];
      }
      keep.push(i);
    }
    if (keep.length < 4) throw new Error('剔除平直基因后只剩 ' + keep.length + ' 行，无法聚类');

    const nn = keep.length;
    const Xc = X.subarray(0, nn * p);

    return {
      ids: keep.map((i) => ids[i]),
      times: times,
      X: Xc,
      raw: keep.map((i) => raw[i]),
      n: nn, p: p,
      droppedRows: dropped,
      constantRows: constant,
      standardize: o.standardize !== false,
    };
  }

  /* ============================ 模糊 c 均值 ============================ */
  /* 返回 U（c×n，每列和为 1）、中心、目标函数历史 */
  function fcm(data, opt) {
    const o = opt || {};
    const X = data.X, n = data.n, p = data.p;
    const c = Math.max(2, Math.min(20, Math.round(o.c || 9)));
    const m = Math.max(1.05, Math.min(4, o.m == null ? 2 : Number(o.m)));
    const maxIter = Math.max(10, Math.min(800, Math.round(o.maxIter || 300)));
    const tol = o.tol == null ? 1e-5 : Number(o.tol);
    const seed = o.seed == null ? 20261124 : o.seed;

    if (c >= n) throw new Error('聚类数（' + c + '）不能大于等于基因数（' + n + '）');

    const U = new Float64Array(c * n);
    if (o.initU && o.initU.length === c * n) {
      for (let i = 0; i < U.length; i++) U[i] = o.initU[i];
    } else {
      /* 随机初始化：每个样本的 c 个隶属度归一到 1 */
      const rand = mulberry32(seed);
      for (let i = 0; i < n; i++) {
        let s = 0;
        for (let j = 0; j < c; j++) { const v = 0.1 + rand(); U[j * n + i] = v; s += v; }
        for (let j = 0; j < c; j++) U[j * n + i] /= s;
      }
    }

    const V = new Float64Array(c * p);
    const D = new Float64Array(c * n);
    const um = new Float64Array(c * n);
    const hist = [];
    let iter = 0;

    for (iter = 1; iter <= maxIter; iter++) {
      /* 1) 中心：按 u^m 加权平均 */
      V.fill(0);
      const wsum = new Float64Array(c);
      for (let j = 0; j < c; j++) {
        for (let i = 0; i < n; i++) {
          const w = Math.pow(U[j * n + i], m);
          um[j * n + i] = w;
          wsum[j] += w;
          const off = i * p;
          for (let k = 0; k < p; k++) V[j * p + k] += w * X[off + k];
        }
        if (wsum[j] > 0) for (let k = 0; k < p; k++) V[j * p + k] /= wsum[j];
      }

      /* 2) 距离与目标函数 */
      let obj = 0;
      for (let j = 0; j < c; j++) {
        for (let i = 0; i < n; i++) {
          const off = i * p;
          let s = 0;
          for (let k = 0; k < p; k++) { const t = X[off + k] - V[j * p + k]; s += t * t; }
          const d2 = s;
          D[j * n + i] = Math.sqrt(d2);
          obj += um[j * n + i] * d2;
        }
      }
      hist.push(obj);

      /* 3) 更新隶属度 */
      let maxDelta = 0;
      const e = 2 / (m - 1);
      for (let i = 0; i < n; i++) {
        /* 落在中心上的点直接给 1，避免 0/0 */
        let zeroAt = -1;
        for (let j = 0; j < c; j++) if (D[j * n + i] < 1e-12) { zeroAt = j; break; }
        if (zeroAt >= 0) {
          for (let j = 0; j < c; j++) {
            const nv = j === zeroAt ? 1 : 0;
            const d = Math.abs(U[j * n + i] - nv);
            if (d > maxDelta) maxDelta = d;
            U[j * n + i] = nv;
          }
          continue;
        }
        let sum = 0;
        const tmp = new Float64Array(c);
        for (let j = 0; j < c; j++) {
          let s = 0;
          const dij = D[j * n + i];
          for (let k = 0; k < c; k++) s += Math.pow(dij / D[k * n + i], e);
          tmp[j] = 1 / s;
          sum += tmp[j];
        }
        for (let j = 0; j < c; j++) {
          const nv = tmp[j] / sum;
          const d = Math.abs(U[j * n + i] - nv);
          if (d > maxDelta) maxDelta = d;
          U[j * n + i] = nv;
        }
      }

      if (maxDelta < tol) break;
    }

    /* 重编号：按中心在「最后一个时间点」的取值从高到低。
     * 不能用中心均值——基因已逐行标准化，每个中心的均值必然都是 0，
     * 按均值排序等于按浮点噪声排，簇号会随机器变（这个坑真踩过）。 */
    const order = Array.from({ length: c }, (_, j) => j);
    const last = (j) => V[j * p + p - 1];
    const first = (j) => V[j * p];
    const sz = (j) => {
      let s = 0;
      for (let i = 0; i < n; i++) if (bestTmp[j * n + i]) s++;
      return s;
    };
    const bestTmp = new Uint8Array(c * n);
    {
      /* 先粗算一次归属，仅用于排序时打破平局 */
      for (let i = 0; i < n; i++) {
        let bj = 0, bv = -1;
        for (let j = 0; j < c; j++) { const v = U[j * n + i]; if (v > bv) { bv = v; bj = j; } }
        bestTmp[bj * n + i] = 1;
      }
    }
    order.sort((a, b) => (last(b) - last(a)) || (first(b) - first(a)) || (sz(b) - sz(a)) || (a - b));

    const U2 = new Float64Array(c * n);
    const V2 = new Float64Array(c * p);
    order.forEach((j, nj) => {
      for (let i = 0; i < n; i++) U2[nj * n + i] = U[j * n + i];
      for (let k = 0; k < p; k++) V2[nj * p + k] = V[j * p + k];
    });

    /* 每个基因的最大隶属度与所属簇 */
    const best = new Int32Array(n).fill(-1);
    const bestU = new Float64Array(n);
    for (let i = 0; i < n; i++) {
      let bj = 0, bv = -1;
      for (let j = 0; j < c; j++) {
        const v = U2[j * n + i];
        if (v > bv) { bv = v; bj = j; }
      }
      best[i] = bj;
      bestU[i] = bv;
    }

    const sizes = new Int32Array(c);
    for (let i = 0; i < n; i++) sizes[best[i]]++;

    return {
      c: c, m: m, U: U2, centers: V2, best: best, bestU: bestU, sizes: sizes,
      iters: iter, hist: hist, n: n, p: p,
      converged: iter < maxIter,
    };
  }

  /* 导出：每个基因的隶属度与所属簇 */
  function csvMembership(data, res) {
    const head = ['Gene', 'Cluster', 'MaxMembership'];
    for (let j = 0; j < res.c; j++) head.push('Cluster' + (j + 1));
    const lines = [head.join(',')];
    for (let i = 0; i < data.n; i++) {
      const row = [data.ids[i], res.best[i] + 1, res.bestU[i].toFixed(5)];
      for (let j = 0; j < res.c; j++) row.push(res.U[j * data.n + i].toFixed(5));
      lines.push(row.join(','));
    }
    return lines.join('\n');
  }

  function csvCenters(data, res) {
    const lines = ['Cluster' + data.times.map((t) => ',' + t).join('')];
    for (let j = 0; j < res.c; j++) {
      const row = ['Cluster' + (j + 1)];
      for (let k = 0; k < res.p; k++) row.push(res.centers[j * res.p + k].toFixed(4));
      lines.push(row.join(','));
    }
    return lines.join('\n');
  }

  root.MFZ = {
    toNum: toNum, isNumCell: isNumCell,
    parse: parse, fcm: fcm,
    csvMembership: csvMembership, csvCenters: csvCenters,
  };
})(window);
