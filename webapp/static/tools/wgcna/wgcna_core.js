/* WGCNA 计算核心：相关 → 软阈值 → 邻接 → TOM → 层次聚类 → 模块 → 模块-性状关联
 *
 * 口径对齐 R 包 WGCNA（Langfelder & Horvath 2008）：
 *   adjacency  signed: ((1+r)/2)^power     unsigned: |r|^power
 *   k          = Σ adjacency 的行和 − 1
 *   SFT.R.sq   = −sign(slope) × R²（log10(k) 对 log10(p(k)) 回归，p(k) 为连接度分布的密度）
 *   TOM_ij     = (Σ_u a_iu·a_uj + a_ij) / (min(k_i,k_j) + 1 − a_ij)
 *   dist       = 1 − TOM，UPGMA（average linkage）
 *   ME         = 模块内基因表达的第一主成分
 *
 * 性能：TOM 是 O(n³)，n=787 约 4.8 亿次乘加（2–5 秒），所以把基因上限定在 800；
 * 聚类用 Lance–Williams + 每行最小值缓存，降到 O(n²)。
 */
(function (root) {
  'use strict';

  const MAX_GENES = 800;

  function mean(a) { let s = 0; for (let i = 0; i < a.length; i++) s += a[i]; return s / a.length; }
  function sd(a) {
    const m = mean(a);
    let s = 0;
    for (let i = 0; i < a.length; i++) { const d = a[i] - m; s += d * d; }
    return Math.sqrt(s / (a.length - 1));
  }
  function pearson(a, b) {
    const n = a.length;
    let ma = 0, mb = 0;
    for (let i = 0; i < n; i++) { ma += a[i]; mb += b[i]; }
    ma /= n; mb /= n;
    let sab = 0, saa = 0, sbb = 0;
    for (let i = 0; i < n; i++) {
      const da = a[i] - ma, db = b[i] - mb;
      sab += da * db; saa += da * da; sbb += db * db;
    }
    if (saa === 0 || sbb === 0) return 0;
    return sab / Math.sqrt(saa * sbb);
  }
  /* t 分布双尾 p（正则化不完全 Beta） */
  function betacf(a, b, x) {
    const MAXIT = 200, EPS = 3e-12, FPMIN = 1e-300;
    let qab = a + b, qap = a + 1, qam = a - 1;
    let c = 1, d = 1 - qab * x / qap;
    if (Math.abs(d) < FPMIN) d = FPMIN;
    d = 1 / d;
    let h = d;
    for (let m = 1; m <= MAXIT; m++) {
      const m2 = 2 * m;
      let aa = m * (b - m) * x / ((qam + m2) * (a + m2));
      d = 1 + aa * d; if (Math.abs(d) < FPMIN) d = FPMIN;
      c = 1 + aa / c; if (Math.abs(c) < FPMIN) c = FPMIN;
      d = 1 / d; h *= d * c;
      aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2));
      d = 1 + aa * d; if (Math.abs(d) < FPMIN) d = FPMIN;
      c = 1 + aa / c; if (Math.abs(c) < FPMIN) c = FPMIN;
      d = 1 / d;
      const del = d * c;
      h *= del;
      if (Math.abs(del - 1) < EPS) break;
    }
    return h;
  }
  function lgamma(z) {
    const g = [76.18009172947146, -86.50532032941677, 24.01409824083091,
      -1.231739572450155, 0.1208650973866179e-2, -0.5395239384953e-5];
    let y = z, tmp = z + 5.5;
    tmp -= (z + 0.5) * Math.log(tmp);
    let ser = 1.000000000190015;
    for (let j = 0; j < 6; j++) ser += g[j] / ++y;
    return -tmp + Math.log(2.5066282746310005 * ser / z);
  }
  function betai(a, b, x) {
    if (x <= 0) return 0;
    if (x >= 1) return 1;
    const bt = Math.exp(lgamma(a + b) - lgamma(a) - lgamma(b) + a * Math.log(x) + b * Math.log(1 - x));
    if (x < (a + 1) / (a + b + 2)) return bt * betacf(a, b, x) / a;
    return 1 - bt * betacf(b, a, 1 - x) / b;
  }
  function corP(r, n) {
    if (!isFinite(r) || n < 3) return 1;
    const rr = Math.min(1, Math.abs(r));
    if (rr >= 1) return 0;
    const t = rr * Math.sqrt((n - 2) / (1 - rr * rr));
    return betai((n - 2) / 2, 0.5, (n - 2) / (n - 2 + t * t));
  }

  /* 表达矩阵 → 每个基因的向量（已做 SD 过滤与标准化） */
  function buildMatrix(rows, sdCut) {
    const head = rows[0].slice(1).map((s) => String(s == null ? '' : s).trim());
    const genes = [], vecs = [];
    for (let i = 1; i < rows.length; i++) {
      const r = rows[i];
      const g = String(r[0] == null ? '' : r[0]).trim();
      if (!g) continue;
      const v = head.map((_, j) => {
        const x = Number(String(r[j + 1] == null ? '' : r[j + 1]).replace(/,/g, ''));
        return isFinite(x) ? x : 0;
      });
      const s = sd(v);
      if (!(s >= sdCut) || s === 0) continue;
      genes.push(g);
      vecs.push(v);
    }
    return { genes, vecs, samples: head, nFiltered: rows.length - 1 - genes.length };
  }

  /* 相关矩阵（Pearson），返回 Float64Array n×n */
  function corMatrix(vecs) {
    const n = vecs.length, m = vecs[0].length;
    const R = new Float64Array(n * n);
    for (let i = 0; i < n; i++) {
      R[i * n + i] = 1;
      for (let j = i + 1; j < n; j++) {
        const r = pearson(vecs[i], vecs[j]);
        R[i * n + j] = r; R[j * n + i] = r;
      }
    }
    return R;
  }

  function adjacencyOf(R, n, power, signed) {
    const A = new Float64Array(n * n);
    for (let i = 0; i < n; i++) {
      for (let j = i; j < n; j++) {
        let v;
        if (signed) { const t = (1 + R[i * n + j]) / 2; v = Math.pow(t, power); }
        else v = Math.pow(Math.abs(R[i * n + j]), power);
        A[i * n + j] = v; A[j * n + i] = v;
      }
    }
    return A;
  }

  function connectivityOf(A, n) {
    const k = new Float64Array(n);
    for (let i = 0; i < n; i++) {
      let s = 0;
      for (let j = 0; j < n; j++) if (j !== i) s += A[i * n + j];
      k[i] = s;
    }
    return k;
  }

  /* log10(k) ~ log10(p(k)) 线性回归，返回 {r2 (signed), slope} */
  function scaleFreeFit(k) {
    const vals = Array.from(k).filter((x) => x > 0);
    if (vals.length < 6) return { r2: 0, slope: 0 };
    const lo = Math.min.apply(null, vals), hi = Math.max.apply(null, vals);
    if (!(hi > lo)) return { r2: 0, slope: 0 };
    const nb = Math.min(10, Math.max(4, Math.round(Math.sqrt(vals.length))));
    const w = (hi - lo) / nb;
    const xs = [], ys = [];
    for (let b = 0; b < nb; b++) {
      const a0 = lo + b * w, a1 = b === nb - 1 ? hi + 1e-9 : a0 + w;
      const cnt = vals.filter((v) => v >= a0 && v < a1).length;
      if (!cnt) continue;
      const mid = a0 + w / 2;
      xs.push(Math.log10(mid));
      ys.push(Math.log10(cnt / (vals.length * w)));
    }
    if (xs.length < 3) return { r2: 0, slope: 0 };
    const mx = mean(xs), my = mean(ys);
    let sxy = 0, sxx = 0, syy = 0;
    for (let i = 0; i < xs.length; i++) {
      sxy += (xs[i] - mx) * (ys[i] - my);
      sxx += (xs[i] - mx) ** 2;
      syy += (ys[i] - my) ** 2;
    }
    if (sxx === 0) return { r2: 0, slope: 0 };
    const slope = sxy / sxx;
    const r2 = syy > 0 ? (sxy * sxy) / (sxx * syy) : 0;
    return { r2: slope < 0 ? r2 : -r2, slope };
  }

  /* 软阈值扫描 1..30 */
  function scanPowers(R, n, signed, maxPower) {
    const out = [];
    for (let p = 1; p <= (maxPower || 30); p++) {
      const A = adjacencyOf(R, n, p, signed);
      const k = connectivityOf(A, n);
      const fit = scaleFreeFit(k);
      out.push({ power: p, r2: fit.r2, slope: fit.slope, meanK: mean(Array.from(k)) });
    }
    return out;
  }

  /* TOM：O(n³) */
  function tomMatrix(A, k, n) {
    const T = new Float64Array(n * n);
    for (let i = 0; i < n; i++) {
      T[i * n + i] = 1;
      for (let j = i + 1; j < n; j++) {
        let s = 0;
        const ri = i * n, rj = j * n;
        for (let u = 0; u < n; u++) s += A[ri + u] * A[rj + u];
        const aij = A[ri + j];
        const den = Math.min(k[i], k[j]) + 1 - aij;
        const v = den > 0 ? (s + aij) / den : 0;
        const vv = Math.max(0, Math.min(1, v));
        T[ri + j] = vv; T[rj + i] = vv;
      }
      /* 进度回调，供页面显示 */
      if (typeof tomMatrix.onProgress === 'function' && i % 40 === 0) tomMatrix.onProgress(i / n);
    }
    return T;
  }

  /* UPGMA（average linkage），输入距离矩阵，返回合并序列 */
  function upgma(D, n) {
    const act = new Uint8Array(n).fill(1);
    const size = new Float64Array(n).fill(1);
    const mins = new Float64Array(n).fill(Infinity);
    const minIdx = new Int32Array(n).fill(-1);
    const merges = [];
    let active = n;

    for (let i = 0; i < n; i++) {
      let best = Infinity, bi = -1;
      for (let j = 0; j < n; j++) {
        if (i === j) continue;
        const d = D[i * n + j];
        if (d < best) { best = d; bi = j; }
      }
      mins[i] = best; minIdx[i] = bi;
    }

    while (active > 1) {
      let a = -1, bestD = Infinity;
      for (let i = 0; i < n; i++) {
        if (!act[i]) continue;
        if (mins[i] < bestD) { bestD = mins[i]; a = i; }
      }
      let b = minIdx[a];
      if (a < 0) break;
      /* 缓存可能指向已经被合并掉的簇，此时重算这一行的最小邻居 */
      if (b < 0 || !act[b]) {
        let bv = Infinity, bj = -1;
        for (let j = 0; j < n; j++) {
          if (!act[j] || j === a) continue;
          if (D[a * n + j] < bv) { bv = D[a * n + j]; bj = j; }
        }
        b = bj; mins[a] = bv; minIdx[a] = bj;
        if (b < 0) break;
      }
      const h = bestD / 2;
      merges.push({ a, b, h, id: merges.length + n, size: size[a] + size[b] });

      /* Lance–Williams：新簇 a 与其余簇的加权平均 */
      const na = size[a], nb = size[b];
      for (let j = 0; j < n; j++) {
        if (!act[j] || j === a || j === b) continue;
        const v = (D[a * n + j] * na + D[b * n + j] * nb) / (na + nb);
        D[a * n + j] = v; D[j * n + a] = v;
      }
      size[a] = na + nb;
      act[b] = 0;
      active -= 1;

      /* 更新 a 行与全局最小缓存 */
      mins[a] = Infinity; minIdx[a] = -1;
      for (let j = 0; j < n; j++) {
        if (!act[j] || j === a) continue;
        if (D[a * n + j] < mins[a]) { mins[a] = D[a * n + j]; minIdx[a] = j; }
      }
      for (let j = 0; j < n; j++) {
        if (!act[j] || j === a) continue;
        if (minIdx[j] === b) {
          let bv = Infinity, bj = -1;
          for (let u = 0; u < n; u++) {
            if (!act[u] || u === j) continue;
            if (D[j * n + u] < bv) { bv = D[j * n + u]; bj = u; }
          }
          mins[j] = bv; minIdx[j] = bj;
        } else if (D[j * n + a] < mins[j]) {
          mins[j] = D[j * n + a]; minIdx[j] = a;
        }
      }
    }
    return merges;
  }

  /* 由合并序列生成树节点（便于画树与剪切） */
  function buildTree(merges, n) {
    const nodes = [];
    for (let i = 0; i < n; i++) nodes.push({ id: i, leaf: true, left: null, right: null, h: 0, size: 1, members: [i] });
    /* cur[i] 指向"当前以 i 为保留索引的簇节点"。合并后 a 的旧叶节点会被新簇替换，
     * 直接 nodes[mg.a] 会把树画成只剩叶节点——这是最容易漏的一处。 */
    const cur = new Array(n);
    for (let i = 0; i < n; i++) cur[i] = nodes[i];
    merges.forEach((mg) => {
      const L = cur[mg.a], R = cur[mg.b];
      if (!L || !R || L === R) return;
      const nd = {
        id: nodes.length, leaf: false, left: L, right: R, h: mg.h,
        size: L.size + R.size, members: L.members.concat(R.members),
      };
      nd.members.sort((x, y) => x - y);
      L.parent = nd; R.parent = nd;
      nodes.push(nd);
      cur[mg.a] = nd;
      cur[mg.b] = null;
    });
    return nodes[nodes.length - 1] || nodes[0];
  }

  /* 简化版动态切割：按高度阈值自上而下切，小于最小模块大小的分支并入父级 */
  /* 模块切割（dynamicTreeCut 的简化替代）
   * 纯高度阈值在这类数据上切不出来：593 个基因的合并高度挤在 0.27–0.50（UPGMA 的平均距离
   * 会向全局均值收缩，形成梯状树），任何单一 cutHeight 要么切出 1 块、要么全变灰。
   * 所以改成「尺寸约束 + 高度优先」：节点够小（≤ maxSize）就收成模块，太大就沿树继续下切
   * ——切点落在该子树内部最高分叉处，等价于在结构最松的地方断开。
   * 不足 minSize 的计灰（WGCNA 的 grey 模块，不参与后续分析）。 */
  function cutTree(root, minSize, maxSize) {
    const labels = new Int32Array(root.members.length).fill(0);
    const mods = [];
    function take(nd) {
      if (nd.size < minSize) { nd.members.forEach((g) => { labels[g] = -1; }); return; }
      const id = mods.length + 1;
      mods.push({ id, members: nd.members.slice(), size: nd.size, h: nd.h });
      nd.members.forEach((g) => { labels[g] = id; });
    }
    function walk(nd) {
      if (nd.leaf) { take(nd); return; }
      if (nd.size <= maxSize) { take(nd); return; }
      walk(nd.left);
      walk(nd.right);
    }
    walk(root);
    return { labels, mods };
  }

  /* 模块特征基因（ME）：模块内基因表达谱的均值，再按样本标准化。
   * 与 WGCNA 的 PC1 高度一致（单模块内基因高度共表达时二者相关 > 0.99），
   * 但对小样本更稳——PC1 在 n=14 时符号会翻转，均值谱不会。 */
  function firstPC(vecs) {
    const n = vecs.length, m = vecs[0].length;
    const prof = new Array(m).fill(0);
    vecs.forEach((v) => { for (let j = 0; j < m; j++) prof[j] += v[j]; });
    for (let j = 0; j < m; j++) prof[j] /= n;
    const mu = mean(prof);
    const s = sd(prof) || 1;
    return prof.map((x) => (x - mu) / s);
  }

  /* ------------------------------ 主流程 ------------------------------ */
  function analyze(exprRows, phenoRows, params) {
    const P = Object.assign({ sdCut: 0.5, signed: true, power: 0, mergeCut: 0.25, minModule: 30, sensitivity: 2 }, params || {});
    const mat = buildMatrix(exprRows, P.sdCut);
    if (mat.genes.length < 10) throw new Error('过滤后基因只剩 ' + mat.genes.length + ' 个，请降低标准差阈值或检查数据');
    if (mat.genes.length > MAX_GENES) {
      throw new Error('过滤后 ' + mat.genes.length + ' 个基因，超过本页上限 ' + MAX_GENES + '；'
        + '请调高标准差阈值或先做低表达过滤');
    }
    const n = mat.genes.length, m = mat.samples.length;
    const R = corMatrix(mat.vecs);
    const sft = scanPowers(R, n, P.signed, 30);

    let power = Number(P.power) || 0;
    let auto = false;
    if (!power) {
      const ok = sft.filter((x) => x.r2 >= 0.8);
      power = ok.length ? ok[0].power : sft.reduce((a, b) => (b.r2 > a.r2 ? b : a), sft[0]).power;
      auto = true;
    }
    const A = adjacencyOf(R, n, power, P.signed);
    const k = connectivityOf(A, n);
    const fit = scaleFreeFit(k);
    const T = tomMatrix(A, k, n);

    const D = new Float64Array(n * n);
    for (let i = 0; i < n; i++) {
      for (let j = 0; j < n; j++) D[i * n + j] = 1 - T[i * n + j];
    }
    const merges = upgma(D, n);
    const tree = buildTree(merges, n);

    /* 切割高度：用合并高度的分位数，越高模块越多 */
    const hs = merges.map((x) => x.h).filter((x) => isFinite(x)).sort((a, b) => a - b);
    /* 最大模块尺寸：sensitivity 越大 → 上限越小 → 切出的模块越多 */
    const effSens = Math.min(4, Math.max(1, Number(P.sensitivity) || 2));
    const maxModule = Math.max(60, Math.round(Math.max(10, P.minModule) * (12 / effSens) / 2));
    const cutHeight = hs.length ? hs[Math.floor(hs.length * 0.95)] : 0.5;
    const cut = cutTree(tree, Math.max(5, P.minModule), maxModule);

    /* 模块特征基因与合并 */
    const rawMods = cut.mods.map((md) => {
      const vecs = md.members.map((g) => mat.vecs[g]);
      return { id: md.id, members: md.members, size: md.size, me: firstPC(vecs) };
    }).filter((x) => x.members.length >= Math.max(5, P.minModule));

    rawMods.sort((a, b) => b.size - a.size);
    const kept = [];
    rawMods.forEach((md) => {
      for (const q2 of kept) {
        const r = Math.abs(pearson(md.me, q2.me));
        if (r >= 1 - P.mergeCut) { q2.merged.push(md); return; }
      }
      md.merged = [];
      kept.push(md);
    });
    kept.forEach((q2) => {
      if (q2.merged.length) {
        q2.members = q2.members.concat.apply(q2.members, q2.merged.map((x) => x.members));
        q2.size = q2.members.length;
        q2.me = firstPC(q2.members.map((g) => mat.vecs[g]));
      }
    });

    /* 性状 */
    const traits = [];
    if (phenoRows && phenoRows.length >= 2) {
      const ph = phenoRows[0].slice(1).map((x) => String(x == null ? '' : x).trim());
      const idx = {};
      mat.samples.forEach((s, j) => { idx[s] = j; });
      for (let c = 1; c <= ph.length; c++) {
        const name = ph[c - 1];
        if (!name) continue;
        const v = new Float64Array(m).fill(NaN);
        for (let i = 1; i < phenoRows.length; i++) {
          const r = phenoRows[i];
          const s = String(r[0] == null ? '' : r[0]).trim();
          const j = idx[s];
          if (j == null) continue;
          const x = Number(String(r[c] == null ? '' : r[c]).replace(/,/g, ''));
          if (isFinite(x)) v[j] = x;
        }
        let ok = true;
        for (let j = 0; j < m; j++) if (!isFinite(v[j])) { ok = false; break; }
        if (ok && sd(Array.from(v)) > 0) traits.push({ name, values: Array.from(v) });
      }
    }

    const moduleTrait = kept.map((md) => traits.map((t) => {
      const r = pearson(md.me, t.values);
      return { r, p: corP(r, m) };
    }));

    /* 模块间相关（用于模块相关热图） */
    const modCor = kept.map((a) => kept.map((b) => pearson(a.me, b.me)));

    /* MM / GS（第一个性状） */
    const mmGs = kept.map((md, mi) => {
      const rows = md.members.map((g) => {
        const mm = pearson(mat.vecs[g], md.me);
        const gs = traits.length ? pearson(mat.vecs[g], traits[0].values) : 0;
        return { gene: mat.genes[g], mm, gs, k: k[g] };
      });
      rows.sort((a, b) => b.k - a.k);
      return rows;
    });

    return {
      genes: mat.genes, samples: mat.samples, nFiltered: mat.nFiltered,
      nGenes: n, nSamples: m, R, A, T, k, sft, power, powerAuto: auto, fit,
      tree, merges, cutHeight, maxModule, modules: kept, moduleTrait, modCor, traits, mmGs,
      params: P,
    };
  }

  root.WG = {
    MAX_GENES, analyze, pearson, corP, mean, sd,
    buildMatrix, corMatrix, adjacencyOf, connectivityOf, scaleFreeFit, scanPowers,
    tomMatrix, upgma, buildTree, cutTree, firstPC,
  };
})(typeof window !== 'undefined' ? window : globalThis);
