/* 微生物生信 · 计算与绘图内核（不碰 DOM）
 *
 * 为什么放在前端算
 * ----------------
 * 这一组分析（α/β 多样性、PCoA、PERMANOVA、ANOSIM、LEfSe、Mantel、共现网络）
 * 都是确定性的矩阵运算，样本量通常在几十到几百，浏览器里几百毫秒就能算完。
 * 放到后端要传文件、排队、装 R/Bioconductor（vegan、phyloseq、microeco），
 * 对只想先看一眼结果的医生来说，链路太长。这里用纯 JS 实现，产物可下载，
 * 参数与公式一并写进图注，能直接进方法学部分。
 *
 * 边界（诚实标注）
 * ----------------
 * 需要系统发育树加权的 UniFrac、需要地理坐标的距离衰减、需要迭代优化的 NMDS、
 * 需要零模型抽样的 NCM/NST，本内核不伪装实现，前端一律标「需后端」。
 *
 * 输入约定
 * --------
 * OTU/ASV 表：第一列特征 ID，可选第二列分类注释（形如
 * ``Bacteria;Firmicutes;Bacilli;...`` 或含 ``p__``），其余列是样本，值为计数。
 * 也支持转置表（第一列样本，其余列特征），自动判断后仍统一成
 * ``mat[特征][样本]``。
 */
'use strict';

(function (root) {
  const PAL = ['#4C72B0', '#DD8452', '#55A868', '#C44E52', '#8172B3', '#937860',
    '#DA8BC3', '#7F7F7F', '#64B5CD', '#B07AA1', '#88A868', '#B87A5A'];

  /* ============================ 基础工具 ============================ */
  const sum = (a) => { let s = 0; for (let i = 0; i < a.length; i++) s += a[i]; return s; };
  const mean = (a) => (a.length ? sum(a) / a.length : 0);
  const sq = (x) => x * x;

  function rng(seed) {
    let s = (seed == null ? 20261123 : seed) >>> 0;
    return function () {
      s = (s + 0x6D2B79F5) >>> 0;
      let t = s;
      t = Math.imul(t ^ (t >>> 15), t | 1);
      t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  function esc(s) {
    return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }

  function lgamma(x) {
    // Lanczos 近似，x>0。用于组合数与卡方尾概率。
    const g = 7;
    const c = [0.99999999999980993, 676.5203681218851, -1259.1392167224028,
      771.32342877765313, -176.61502916214059, 12.507343278686905,
      -0.13857109526572012, 9.9843695780195716e-6, 1.5056327351493116e-7];
    if (x < 0.5) return Math.log(Math.PI / Math.sin(Math.PI * x)) - lgamma(1 - x);
    x -= 1;
    let a = c[0];
    const t = x + g + 0.5;
    for (let i = 1; i < g + 2; i++) a += c[i] / (x + i);
    return 0.5 * Math.log(2 * Math.PI) + (x + 0.5) * Math.log(t) - t + Math.log(a);
  }
  const lchoose = (n, k) => (k < 0 || k > n ? -Infinity : lgamma(n + 1) - lgamma(k + 1) - lgamma(n - k + 1));

  /** 正则化上不完全伽马 Q(a,x)，卡方尾概率用。 */
  function gammaQ(a, x) {
    if (x <= 0) return 1;
    if (x < a + 1) {
      // 级数展开求 P，再取 1-P
      let ap = a, s = 1 / a, del = s;
      for (let n = 0; n < 300; n++) {
        ap += 1; del *= x / ap; s += del;
        if (Math.abs(del) < Math.abs(s) * 1e-12) break;
      }
      return 1 - s * Math.exp(-x + a * Math.log(x) - lgamma(a));
    }
    // 连分式求 Q
    let b = x + 1 - a, c = 1e300, d = 1 / b, h = d;
    for (let i = 1; i < 300; i++) {
      const an = -i * (i - a);
      b += 2; d = an * d + b; if (Math.abs(d) < 1e-300) d = 1e-300;
      c = b + an / c; if (Math.abs(c) < 1e-300) c = 1e-300;
      d = 1 / d; const del = d * c; h *= del;
      if (Math.abs(del - 1) < 1e-12) break;
    }
    return Math.exp(-x + a * Math.log(x) - lgamma(a)) * h;
  }
  const chi2sf = (x, df) => gammaQ(df / 2, x / 2);

  function quantile(sorted, q) {
    if (!sorted.length) return NaN;
    const pos = (sorted.length - 1) * q, base = Math.floor(pos), rest = pos - base;
    return sorted[base + 1] !== undefined
      ? sorted[base] + rest * (sorted[base + 1] - sorted[base]) : sorted[base];
  }

  function ranks(a) {
    const idx = a.map((v, i) => [v, i]).sort((x, y) => x[0] - y[0]);
    const r = new Array(a.length);
    let i = 0;
    while (i < idx.length) {
      let j = i;
      while (j + 1 < idx.length && idx[j + 1][0] === idx[i][0]) j++;
      const avg = (i + j) / 2 + 1;
      for (let k = i; k <= j; k++) r[idx[k][1]] = avg;
      i = j + 1;
    }
    return r;
  }

  function pearson(x, y) {
    const mx = mean(x), my = mean(y);
    let sxy = 0, sxx = 0, syy = 0;
    for (let i = 0; i < x.length; i++) {
      const dx = x[i] - mx, dy = y[i] - my;
      sxy += dx * dy; sxx += dx * dx; syy += dy * dy;
    }
    return sxx > 0 && syy > 0 ? sxy / Math.sqrt(sxx * syy) : NaN;
  }
  function spearman(x, y) { return pearson(ranks(x), ranks(y)); }
  function normSf(z) {
    // 正态尾概率，Abramowitz-Stegun 7.1.26 误差函数近似
    const t = 1 / (1 + 0.3275911 * Math.abs(z) / Math.SQRT2);
    const y = 1 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t
      - 0.284496736) * t + 0.254829592) * t * Math.exp(-z * z / 2);
    return z >= 0 ? (1 - y) / 2 : (1 + y) / 2;
  }

  /* ============================ 读表 ============================ */
  function splitLines(text) {
    return String(text).replace(/^\uFEFF/, '').replace(/\r/g, '').split('\n')
      .filter((l) => l.trim() !== '' && !/^#/.test(l));
  }
  function sniff(line) {
    const t = (line.match(/\t/g) || []).length, c = (line.match(/,/g) || []).length;
    return t >= c ? '\t' : ',';
  }
  const unquote = (s) => String(s).trim().replace(/^"|"$/g, '');

  /**
   * 解析 OTU/ASV 表。
   * @param {string} text 原始文本
   * @param {{transpose?:boolean}} opts 表方向；不传则按行列比自动判断
   */
  function parseOtu(text, opts) {
    opts = opts || {};
    const lines = splitLines(text);
    if (lines.length < 2) throw new Error('表格至少要有表头 + 1 行数据');
    const d = sniff(lines[0]);
    const header = lines[0].split(d).map(unquote);
    const body = lines.slice(1).map((l) => l.split(d).map(unquote));
    if (header.length < 2) throw new Error('没识别到数据列，表头像是空的');

    let taxCol = -1;
    const h1 = (header[1] || '').toLowerCase();
    if (/tax|分类|lineage|注释/.test(h1)
      || body.slice(0, 5).some((r) => /;|p__|d__|k__/.test(r[1] || ''))) taxCol = 1;
    const start = taxCol === 1 ? 2 : 1;
    if (header.length - start < 1) throw new Error('除了 ID 列至少要有一个样本列');

    let ids = body.map((r) => r[0]);
    let taxa = taxCol === 1 ? body.map((r) => r[1] || '') : ids.map(() => '');
    let samples = header.slice(start);
    let mat = body.map((r) => r.slice(start).map((v) => {
      const x = parseFloat(String(v).replace(/,/g, ''));
      return isFinite(x) ? x : 0;
    }));

    const nF = ids.length, nS = samples.length;
    const transposed = opts.transpose == null ? (nS > nF * 1.2) : !!opts.transpose;
    if (transposed) {
      // 转置表：每行一个样本，每列一个特征
      const newIds = samples.slice();
      const newSamples = ids.slice();
      const newMat = [];
      for (let j = 0; j < newIds.length; j++) {
        const row = [];
        for (let i = 0; i < newSamples.length; i++) row.push(mat[i][j] || 0);
        newMat.push(row);
      }
      ids = newIds; samples = newSamples; mat = newMat; taxa = ids.map(() => '');
    }
    if (!samples.length || !ids.length) throw new Error('解析后没有特征或样本');
    const depth = samples.map((_, s) => sum(ids.map((__, f) => mat[f][s])));
    return {
      ids, samples, mat, taxa, nF: ids.length, nS: samples.length,
      depth, defaultTaxonLevel: taxa.some((t) => /p__|;/.test(t)) ? 'phylum' : 'none',
      source: transposed ? '（转置表）' : '',
    };
  }

  /** 通用表：首行表头，首列键；返回 {columns, rows:[{...}], index} */
  function parseTable(text) {
    const lines = splitLines(text);
    if (lines.length < 2) throw new Error('表格为空');
    const d = sniff(lines[0]);
    const columns = lines[0].split(d).map(unquote);
    const rows = lines.slice(1).map((l) => {
      const cells = l.split(d).map(unquote);
      const o = {};
      columns.forEach((c, i) => { o[c] = cells[i]; });
      return o;
    });
    return { columns, rows };
  }

  /** 从样本名推分组：去掉末尾的 _1 / -2 / rep3 / 1 这类重复编号。 */
  function deriveGroups(samples) {
    const g = {};
    samples.forEach((s) => {
      // 只去掉「分隔符 + 可选 rep/r + 数字」或纯数字；
      // 旧写法会把 Tumor1 末尾的 r 当成重复标记，剥成 Tumo。
      let k = String(s);
      const dup = /([_\-.\s](?:rep|r)?\d+)$/i.exec(k);
      k = dup ? k.slice(0, dup.index) : k.replace(/\d+$/, '');
      if (!k) k = String(s);
      g[s] = k;
    });
    const uniq = Array.from(new Set(Object.values(g)));
    if (uniq.length === 1) uniq.forEach(() => {});
    return { groups: g, levels: uniq };
  }

  function groupLevels(groups, samples) {
    const seen = [];
    samples.forEach((s) => {
      const g = groups[s] || 'NA';
      if (seen.indexOf(g) < 0) seen.push(g);
    });
    return seen;
  }

  /* ============================ 预处理 ============================ */
  /** 相对丰度：按**样本**（列）归一，返回仍是 mat[特征][样本] 的布局。 */
  function relAbund(table) {
    const tot = table.samples.map((__, s) => table.ids.reduce((a, ___, f) => a + table.mat[f][s], 0));
    return table.mat.map((row) => row.map((v, s) => (tot[s] > 0 ? v / tot[s] : 0)));
  }

  function featureRel(table) {
    // 每个特征在各样本中的相对丰度（按样本归一）
    const rel = relAbund(table);
    return table.ids.map((_, f) => table.samples.map((__, s) => rel[f][s]));
  }

  /** 过滤低丰度 / 低检出特征。 */
  function filterFeatures(table, o) {
    o = o || {};
    const minPrev = o.minPrev == null ? 0.2 : o.minPrev;      // 检出样本比例
    const minRel = o.minRel == null ? 0.0001 : o.minRel;      // 平均相对丰度
    const rel = featureRel(table);
    const keep = [], drop = [];
    table.ids.forEach((id, f) => {
      const prev = rel[f].filter((v) => v > 0).length / table.samples.length;
      const avg = mean(rel[f]);
      (prev >= minPrev && avg >= minRel ? keep : drop).push({ id, prev, avg });
    });
    if (!keep.length) throw new Error('过滤后没有特征了：放宽检出比例或平均丰度阈值');
    const idx = keep.map((k) => table.ids.indexOf(k.id));
    return {
      table: subsetRows(table, idx),
      kept: keep, dropped: drop,
      summary: { before: table.ids.length, after: keep.length, dropped: drop.length },
    };
  }

  function subsetRows(table, idx) {
    return {
      ids: idx.map((i) => table.ids[i]),
      taxa: idx.map((i) => table.taxa[i]),
      samples: table.samples.slice(),
      mat: idx.map((i) => table.mat[i].slice()),
      nF: idx.length, nS: table.nS,
      depth: table.depth.slice(),
    };
  }

  /** 抽平（rarefy）：按最小深度无放回抽样，可复现。 */
  function rarefy(table, o) {
    o = o || {};
    const depths = table.samples.map((_, s) => sum(table.ids.map((__, f) => table.mat[f][s])));
    const target = o.depth == null || o.depth <= 0 ? Math.min.apply(null, depths) : Math.round(o.depth);
    if (target < 1) throw new Error('测序深度为 0，无法抽平');
    const r = rng(o.seed == null ? 42 : o.seed);
    const out = table.mat.map((row) => new Array(table.samples.length).fill(0));
    depths.forEach((n0, s) => {
      const n = Math.round(n0);
      if (n < target) throw new Error('样本 ' + table.samples[s] + ' 深度 ' + n + ' 低于抽平深度 ' + target);
      // 展开成特征索引后做部分洗牌，避免逐特征超几何抽样的开销
      const pool = new Int32Array(n);
      let p = 0;
      table.ids.forEach((__, f) => {
        const c = Math.round(table.mat[f][s]);
        for (let k = 0; k < c; k++) pool[p++] = f;
      });
      for (let i = 0; i < target; i++) {
        const j = i + Math.floor(r() * (n - i));
        const tmp = pool[i]; pool[i] = pool[j]; pool[j] = tmp;
        out[pool[i]][s] += 1;
      }
    });
    return {
      table: {
        ids: table.ids.slice(), taxa: table.taxa.slice(), samples: table.samples.slice(),
        mat: out, nF: table.nF, nS: table.nS,
        depth: table.samples.map(() => target),
      },
      target, depthBefore: depths,
    };
  }

  /* ============================ α 多样性 ============================ */
  function alphaOne(counts) {
    const N = sum(counts);
    const pos = counts.filter((v) => v > 0);
    const S = pos.length;
    let H = 0, D = 0;
    pos.forEach((c) => { const p = c / N; H -= p * Math.log(p); D += p * p; });
    const f1 = pos.filter((v) => v === 1).length;
    const f2 = pos.filter((v) => v === 2).length;
    const chao = S + (f2 > 0 ? (f1 * f1) / (2 * f2) : f1 * (f1 - 1) / 2);
    return {
      depth: N, observed: S, shannon: H, simpson: 1 - D,
      chao1: chao, pielou: S > 1 ? H / Math.log(S) : 0,
      goods: N > 0 ? 1 - f1 / N : 0,
    };
  }

  function alpha(table, groups) {
    return table.samples.map((s, si) => {
      const counts = table.ids.map((__, f) => table.mat[f][si]);
      return Object.assign({ sample: s, group: (groups && groups[s]) || 'NA' }, alphaOne(counts));
    });
  }

  /* ============================ β 多样性 ============================ */
  const METRICS = {
    bray: {
      cn: 'Bray-Curtis', en: 'Bray-Curtis dissimilarity',
      fn(a, b) {
        let num = 0, den = 0;
        for (let i = 0; i < a.length; i++) { num += Math.abs(a[i] - b[i]); den += a[i] + b[i]; }
        return den > 0 ? num / den : 0;
      },
    },
    jaccard: {
      cn: 'Jaccard', en: 'Jaccard distance',
      fn(a, b) {
        let inter = 0, uni = 0;
        for (let i = 0; i < a.length; i++) {
          const x = a[i] > 0, y = b[i] > 0;
          if (x && y) inter++;
          if (x || y) uni++;
        }
        return uni > 0 ? 1 - inter / uni : 0;
      },
    },
  };

  function distance(table, metric) {
    const m = METRICS[metric] || METRICS.bray;
    const X = table.samples.map((_, s) => table.ids.map((__, f) => table.mat[f][s]));
    const n = X.length, D = [];
    for (let i = 0; i < n; i++) {
      D.push(new Array(n).fill(0));
      for (let j = 0; j < i; j++) { const d = m.fn(X[i], X[j]); D[i][j] = d; D[j][i] = d; }
    }
    return { D, metric: m.cn, labels: table.samples.slice() };
  }

  /* ---- Jacobi 特征分解（对称阵），PCoA 用 ---- */
  function jacobi(Ain) {
    const n = Ain.length;
    const A = Ain.map((r) => r.slice());
    const V = A.map((r, i) => r.map((__, j) => (i === j ? 1 : 0)));
    for (let sweep = 0; sweep < 60; sweep++) {
      let off = 0;
      for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) off += A[i][j] * A[i][j];
      if (off < 1e-20) break;
      for (let p = 0; p < n - 1; p++) {
        for (let q = p + 1; q < n; q++) {
          if (Math.abs(A[p][q]) < 1e-16) continue;
          const theta = (A[q][q] - A[p][p]) / (2 * A[p][q]);
          const t = Math.sign(theta || 1) / (Math.abs(theta) + Math.sqrt(theta * theta + 1));
          const c = 1 / Math.sqrt(t * t + 1), s = t * c;
          for (let k = 0; k < n; k++) {
            const kp = A[k][p], kq = A[k][q];
            A[k][p] = c * kp - s * kq; A[k][q] = s * kp + c * kq;
          }
          for (let k = 0; k < n; k++) {
            const pk = A[p][k], qk = A[q][k];
            A[p][k] = c * pk - s * qk; A[q][k] = s * pk + c * qk;
          }
          for (let k = 0; k < n; k++) {
            const vkp = V[k][p], vkq = V[k][q];
            V[k][p] = c * vkp - s * vkq; V[k][q] = s * vkp + c * vkq;
          }
        }
      }
    }
    return { values: A.map((r, i) => r[i]), vectors: V };
  }

  function pcoa(D, k) {
    const n = D.length;
    const B = D.map((row) => row.map((d) => -0.5 * d * d));
    const rm = B.map((row) => sum(row) / n);
    const gm = sum(rm) / n;
    const G = B.map((row, i) => row.map((v, j) => v - rm[i] - rm[j] + gm));
    const e = jacobi(G);
    const order = e.values.map((v, i) => [v, i]).sort((a, b) => b[0] - a[0]);
    const posSum = order.reduce((s, o) => s + (o[0] > 0 ? o[0] : 0), 0);
    const kk = Math.min(k || 2, n - 1);
    const coords = [];
    for (let i = 0; i < n; i++) coords.push([]);
    const explained = [];
    for (let a = 0; a < kk; a++) {
      const [val, col] = order[a];
      explained.push(posSum > 0 ? Math.max(val, 0) / posSum : 0);
      for (let i = 0; i < n; i++) coords[i].push(e.vectors[i][col] * Math.sqrt(Math.max(val, 0)));
    }
    return { coords, explained, eigenvalues: order.map((o) => o[0]) };
  }

  /* ============================ 组间检验 ============================ */
  function labelVec(groups, samples) { return samples.map((s) => groups[s] || 'NA'); }

  /** PERMANOVA（adonis2 的 SS 型）：伪 F + 置换 p。 */
  function permanova(D, groups, o) {
    o = o || {};
    const samples = o.samples || D.map((_, i) => String(i));
    const g = labelVec(groups, samples);
    const N = samples.length;
    const levels = Array.from(new Set(g));
    if (levels.length < 2) throw new Error('只有 1 个分组，无法做组间检验');
    const perms = o.perms == null ? 999 : o.perms;
    const r = rng(o.seed == null ? 7 : o.seed);

    function stat(lab) {
      let ssTot = 0, ssWithin = 0;
      for (let i = 0; i < N; i++) {
        for (let j = i + 1; j < N; j++) {
          const d2 = D[i][j] * D[i][j];
          ssTot += d2 / N;
          if (lab[i] === lab[j]) {
            const ng = lab.filter((x) => x === lab[i]).length;
            ssWithin += d2 / ng;
          }
        }
      }
      const a = levels.length;
      const ssAmong = ssTot - ssWithin;
      const F = (ssAmong / (a - 1)) / (ssWithin / (N - a));
      return { F, ssAmong, ssWithin, ssTot, r2: ssTot > 0 ? ssAmong / ssTot : 0 };
    }

    const obs = stat(g);
    let ge = 0;
    for (let p = 0; p < perms; p++) {
      const lab = g.slice();
      for (let i = N - 1; i > 0; i--) {
        const j = Math.floor(r() * (i + 1));
        const t = lab[i]; lab[i] = lab[j]; lab[j] = t;
      }
      if (stat(lab).F >= obs.F - 1e-12) ge++;
    }
    return {
      method: 'PERMANOVA (Adonis)', F: obs.F, r2: obs.r2, p: (ge + 1) / (perms + 1),
      perms, dfAmong: levels.length - 1, dfWithin: N - levels.length,
      ssAmong: obs.ssAmong, ssWithin: obs.ssWithin, ssTotal: obs.ssTot,
    };
  }

  /** ANOSIM：组间/组内距离秩均值之差，R 统计量。 */
  function anosim(D, groups, o) {
    o = o || {};
    const samples = o.samples || D.map((_, i) => String(i));
    const g = labelVec(groups, samples);
    const N = samples.length;
    const perms = o.perms == null ? 999 : o.perms;
    const r = rng(o.seed == null ? 11 : o.seed);

    const pairs = [];
    for (let i = 0; i < N; i++) for (let j = i + 1; j < N; j++) pairs.push([i, j, D[i][j]]);
    const rk = ranks(pairs.map((p) => p[2]));
    pairs.forEach((p, i) => { p.rank = rk[i]; });

    function stat(lab) {
      let rb = 0, nb = 0, rw = 0, nw = 0;
      pairs.forEach((p) => {
        if (lab[p[0]] === lab[p[1]]) { rw += p.rank; nw++; } else { rb += p.rank; nb++; }
      });
      return (rb / Math.max(nb, 1) - rw / Math.max(nw, 1)) / (N * (N - 1) / 4);
    }
    const obs = stat(g);
    let ge = 0;
    for (let p = 0; p < perms; p++) {
      const lab = g.slice();
      for (let i = N - 1; i > 0; i--) {
        const j = Math.floor(r() * (i + 1));
        const t = lab[i]; lab[i] = lab[j]; lab[j] = t;
      }
      if (stat(lab) >= obs - 1e-12) ge++;
    }
    return { method: 'ANOSIM', R: obs, p: (ge + 1) / (perms + 1), perms };
  }

  /** Mantel：两组距离矩阵的 Pearson r，行置换检验。 */
  function mantel(D1, D2, o) {
    o = o || {};
    const n = D1.length;
    const perms = o.perms == null ? 999 : o.perms;
    const r = rng(o.seed == null ? 23 : o.seed);
    function corr(M2) {
      const x = [], y = [];
      for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) { x.push(D1[i][j]); y.push(M2[i][j]); }
      return pearson(x, y);
    }
    const obs = corr(D2);
    let ge = 0;
    for (let p = 0; p < perms; p++) {
      const idx = Array.from({ length: n }, (_, i) => i);
      for (let i = n - 1; i > 0; i--) {
        const j = Math.floor(r() * (i + 1));
        const t = idx[i]; idx[i] = idx[j]; idx[j] = t;
      }
      const P = idx.map((i) => idx.map((j) => D2[i][j]));
      if (corr(P) >= obs - 1e-12) ge++;
    }
    return { r: obs, p: (ge + 1) / (perms + 1), perms };
  }

  /* ============================ LEfSe（简化） ============================ */
  /**
   * 官方 LEfSe = Kruskal-Wallis 筛选 → 成对 Wilcoxon → LDA 效应量。
   * 前端做前两步的合并版：KW 检验 + log10 均值比作为效应量。
   * 结果方向与官方一致（哪组富集），但效应量不是真正的 LDA 得分，
   * 因此前端标注「简化实现」，不冒充满分 LEfSe。
   */
  function lefse(table, groups, o) {
    o = o || {};
    const levels = groupLevels(groups, table.samples);
    if (levels.length < 2) throw new Error('至少需要 2 个分组');
    const minRel = o.minRel == null ? 0.001 : o.minRel;
    const minEffect = o.minEffect == null ? 2 : o.minEffect;
    const alpha = o.alpha == null ? 0.05 : o.alpha;
    const rel = featureRel(table);
    const rows = [];

    table.ids.forEach((id, f) => {
      const perGroup = levels.map((g) => {
        const vi = [];
        table.samples.forEach((s, si) => { if ((groups[s] || 'NA') === g) vi.push(rel[f][si]); });
        return vi;
      });
      const overall = mean(rel[f]);
      if (overall < minRel) return;
      const all = [].concat.apply([], perGroup);
      const N = all.length;
      const rk = ranks(all);
      let pos = 0, R2 = 0;
      const nGroup = [];
      perGroup.forEach((vi) => {
        const rr = rk.slice(pos, pos + vi.length);
        pos += vi.length;
        const mg = mean(rr);
        R2 += vi.length * sq(mg - (N + 1) / 2);
        nGroup.push(vi.length);
      });
      // 结校正
      const tieCount = {};
      all.forEach((v) => { const k = String(v); tieCount[k] = (tieCount[k] || 0) + 1; });
      let tieSum = 0;
      Object.keys(tieCount).forEach((k) => {
        const t = tieCount[k];
        if (t > 1) tieSum += t * t * t - t;
      });
      const H = (12 / (N * (N + 1))) * R2 / (1 - tieSum / (N * N * N - N) || 1);
      const p = chi2sf(H, levels.length - 1);

      const gmean = perGroup.map((vi) => {
        const posv = vi.filter((v) => v > 0);
        return posv.length ? Math.exp(mean(posv.map((v) => Math.log(v)))) : 0;
      });
      const iMax = gmean.indexOf(Math.max.apply(null, gmean));
      // 组均值为 0 时不能直接取比值，否则 log10 会爆到 12。
      // 用「全部非零组均值的最小值的一半」作地板，等价于把未检出处理为半个最小可测值。
      const nz = gmean.filter((v) => v > 0);
      const floor = nz.length ? Math.min.apply(null, nz) * 0.5 : 1e-9;
      const others = gmean.filter((v, i) => i !== iMax).map((v) => Math.max(v, floor));
      const second = others.length ? Math.max.apply(null, others) : floor;
      const effect = gmean[iMax] > 0 ? Math.log10(gmean[iMax] / Math.max(second, floor)) : 0;

      if (p <= alpha && Math.abs(effect) >= minEffect) {
        rows.push({
          id, taxon: table.taxa[f] || id, group: levels[iMax],
          effect, p, H, meanRel: overall, nGroup: nGroup.join('/'),
        });
      }
    });
    rows.sort((a, b) => Math.abs(b.effect) - Math.abs(a.effect));
    return { rows, levels, alpha, minEffect, note: 'KW 检验 + log10 均值比（LDA 近似）' };
  }

  /* ============================ 组成 / 曲线 ============================ */
  function taxonAt(taxon, level) {
    if (!taxon) return 'Unassigned';
    const parts = String(taxon).split(/[;|]/).map((s) => s.trim()).filter(Boolean);
    const prefixes = { phylum: 'p', class: 'c', order: 'o', family: 'f', genus: 'g' };
    const want = prefixes[level];
    if (want) {
      for (let i = 0; i < parts.length; i++) {
        const m = parts[i].match(new RegExp('^' + want + '__?(.+)$'));
        if (m) return m[1];
      }
    }
    const idx = { phylum: 1, class: 2, order: 3, family: 4, genus: 5 }[level];
    return parts[idx] || parts[parts.length - 1];
  }

  /** 物种组成：按分类层级汇总，返回每样本各分类单元相对丰度。 */
  function composition(table, level, o) {
    o = o || {};
    const topN = o.topN == null ? 8 : o.topN;
    const rel = relAbund(table);
    const map = {};
    table.ids.forEach((id, f) => {
      const key = level === 'otu' ? id : taxonAt(table.taxa[f], level);
      if (!map[key]) map[key] = new Array(table.samples.length).fill(0);
      for (let s = 0; s < table.samples.length; s++) map[key][s] += rel[f][s];
    });
    const keys = Object.keys(map).sort((a, b) => sum(map[b]) - sum(map[a]));
    const top = keys.slice(0, topN);
    const other = new Array(table.samples.length).fill(0);
    keys.slice(topN).forEach((k) => map[k].forEach((v, s) => { other[s] += v; }));
    const rows = top.map((k) => ({ name: k, values: map[k] }));
    if (keys.length > topN) rows.push({ name: 'Other', values: other });
    return { rows, keys, level };
  }

  /** 丰度等级曲线（Whittaker）：按组分均相对丰度排序。 */
  function rankAbundance(table, groups) {
    const levels = groupLevels(groups, table.samples);
    const curves = levels.map((g) => {
      const cols = table.samples.map((s, i) => (groups[s] || 'NA') === g ? i : -1).filter((i) => i >= 0);
      const avg = table.ids.map((__, f) => mean(cols.map((s) => table.mat[f][s]))
        / (mean(cols.map((s) => sum(table.ids.map((__, ff) => table.mat[ff][s])))) || 1));
      const vals = avg.filter((v) => v > 0).sort((a, b) => b - a);
      return { group: g, values: vals };
    });
    return { curves, levels };
  }

  /** 稀疏化曲线：E[S] 用超几何期望精确算，不再用蒙特卡洛。 */
  function rarefaction(table, groups, o) {
    o = o || {};
    const steps = o.steps || 20;
    const perSample = table.samples.map((s, si) => {
      const counts = table.ids.map((__, f) => Math.round(table.mat[f][si])).filter((v) => v > 0);
      const N = sum(counts);
      const maxK = Math.max(2, Math.min(N, o.maxDepth || N));
      const grid = [];
      for (let i = 1; i <= steps; i++) grid.push(Math.max(1, Math.round((maxK * i) / steps)));
      const ys = grid.map((k) => {
        // E[S] = Σ_i (1 - C(N-n_i, k)/C(N,k))
        let e = 0;
        counts.forEach((ni) => {
          const lp = lchoose(N - ni, k) - lchoose(N, k);
          e += 1 - Math.exp(lp);
        });
        return e;
      });
      return { sample: s, group: (groups && groups[s]) || 'NA', N, x: grid, y: ys };
    });
    return { perSample };
  }

  /** 花瓣图/核心 OTU：核心 = 所有组共有，花瓣 = 各组独有。 */
  function flower(table, groups) {
    const levels = groupLevels(groups, table.samples);
    const present = table.ids.map((__, f) => levels.map((g) => {
      return table.samples.some((s, si) => (groups[s] || 'NA') === g && table.mat[f][si] > 0);
    }));
    const core = present.filter((p) => p.every(Boolean)).length;
    const perGroup = levels.map((g, gi) => {
      const all = present.filter((p) => p[gi]).length;
      const unique = present.filter((p, fi) => p[gi] && p.filter((x, k) => k !== gi).every((x) => !x)).length;
      const shared = all - unique;
      return { group: g, total: all, unique, shared, core };
    });
    return { core, perGroup, levels, total: table.ids.length };
  }

  /** 共现网络：Spearman |r| ≥ 阈值且 p < alpha（正态近似），边数受上限约束。 */
  function network(table, groups, o) {
    o = o || {};
    const topN = o.topN == null ? 30 : o.topN;
    const minR = o.minR == null ? 0.6 : o.minR;
    const alpha = o.alpha == null ? 0.05 : o.alpha;
    const maxEdges = o.maxEdges == null ? 120 : o.maxEdges;
    const rel = relAbund(table);
    const order = table.ids.map((id, f) => [mean(rel[f]), f]).sort((a, b) => b[0] - a[0])
      .slice(0, topN).map((x) => x[1]);
    const edges = [];
    for (let a = 0; a < order.length; a++) {
      for (let b = a + 1; b < order.length; b++) {
        const fa = order[a], fb = order[b];
        const x = table.samples.map((_, s) => rel[fa][s]);
        const y = table.samples.map((_, s) => rel[fb][s]);
        const r = spearman(x, y);
        if (!isFinite(r) || Math.abs(r) < minR) continue;
        const z = Math.atanh(Math.max(-0.999999, Math.min(0.999999, r))) * Math.sqrt(Math.max(table.samples.length - 3, 1));
        const p = 2 * normSf(Math.abs(z));
        if (p <= alpha) edges.push({ a: fa, b: fb, r, p });
      }
    }
    edges.sort((u, v) => Math.abs(v.r) - Math.abs(u.r));
    const kept = edges.slice(0, maxEdges);
    const nodes = order.map((f) => ({
      id: table.ids[f], f,
      mean: mean(rel[f]),
      phylum: taxonAt(table.taxa[f], 'phylum'),
      degree: kept.filter((e) => e.a === f || e.b === f).length,
    }));
    return { nodes, edges: kept, minR, alpha, nTested: order.length * (order.length - 1) / 2 };
  }

  /* ============================ 环境因子 ============================ */
  /**
   * 环境因子表，两种常见摆法都认：
   *   A. 行=样本，列=因子（pH / TN / SOM …）
   *   B. 行=因子，列=样本（CNSknowall 与多数 R 脚本导出的形式）
   * 统一返回 {factors:[因子名], values:{因子:[按 samples 顺序的数值]}}。
   */
  function envMatrix(text, samples) {
    const t = parseTable(text);
    const keyCol = t.columns[0];
    const keys = t.rows.map((r) => String(r[keyCol]).trim());
    const has = (set) => samples.every((s) => set.indexOf(s) >= 0);
    let factors, values;

    if (has(keys)) {
      // A：行是样本
      const idx = {};
      t.rows.forEach((r) => { idx[String(r[keyCol]).trim()] = r; });
      factors = t.columns.slice(1);
      values = {};
      factors.forEach((c) => {
        values[c] = samples.map((s) => {
          const v = parseFloat(String(idx[s][c]).replace(/,/g, ''));
          return isFinite(v) ? v : NaN;
        });
      });
    } else if (has(t.columns.slice(1).map((c) => String(c).trim()))) {
      // B：行是因子，列是样本
      const colOf = {};
      t.columns.forEach((c) => { colOf[String(c).trim()] = c; });
      factors = keys;
      values = {};
      keys.forEach((fac) => {
        const row = t.rows[keys.indexOf(fac)];
        values[fac] = samples.map((s) => {
          const v = parseFloat(String(row[colOf[s]]).replace(/,/g, ''));
          return isFinite(v) ? v : NaN;
        });
      });
    } else {
      const missing = samples.filter((s) => keys.indexOf(s) < 0 && t.columns.indexOf(s) < 0);
      throw new Error('环境因子表与 OTU 表的样本名对不上，缺：' + missing.slice(0, 6).join('、')
        + (missing.length > 6 ? ' 等 ' + missing.length + ' 个' : ''));
    }
    const usable = factors.filter((f) => values[f].filter((v) => isFinite(v)).length >= 3);
    if (!usable.length) throw new Error('环境因子表里没有可用的数值列（至少 3 个有效值）');
    const out = {};
    usable.forEach((f) => { out[f] = values[f]; });
    return { factors: usable, values: out };
  }

  function envCorrelation(table, env, o) {
    o = o || {};
    const topN = o.topN == null ? 12 : o.topN;
    const rel = relAbund(table);
    const order = table.ids.map((id, f) => [mean(rel[f]), f]).sort((a, b) => b[0] - a[0])
      .slice(0, topN).map((x) => x[1]);
    const rows = order.map((f) => {
      const y = table.samples.map((_, s) => rel[f][s]);
      return {
        id: table.ids[f],
        name: taxonAt(table.taxa[f], 'genus'),
        cells: env.factors.map((fac) => {
          const x = env.values[fac];
          const r = spearman(x, y);
          const z = Math.atanh(Math.max(-0.999999, Math.min(0.999999, r)))
            * Math.sqrt(Math.max(x.length - 3, 1));
          return { r, p: 2 * normSf(Math.abs(z)) };
        }),
      };
    });
    return { rows, factors: env.factors };
  }

  /* ============================ 进化树 ============================ */
  function parseNewick(text) {
    const t = String(text || '').trim();
    if (!t) throw new Error('Newick 内容为空');
    if (!/\(/.test(t)) throw new Error('看起来不是 Newick：至少需要一个括号分组');
    return parseNewickWithLength(t);
  }

  function parseNewickWithLength(text) {
    const s = String(text).replace(/\s+/g, '');
    let i = 0;
    function readLen() {
      if (s[i] === ':') {
        i++;
        const m = /^[0-9.eE+-]+/.exec(s.slice(i));
        if (m) { i += m[0].length; return parseFloat(m[0]) || 0; }
      }
      return 0;
    }
    function node() {
      if (s[i] === '(') {
        i++;
        const children = [];
        for (;;) {
          children.push(node());
          if (s[i] === ',') { i++; continue; }
          if (s[i] === ')') { i++; break; }
          throw new Error('Newick 括号不匹配');
        }
        let name = '';
        const m = /^[^:,();]+/.exec(s.slice(i));
        if (m) { name = m[0]; i += name.length; }
        const length = readLen();
        return { children, name, length };
      }
      const m = /^[^:,();]+/.exec(s.slice(i));
      if (!m) throw new Error('Newick 叶节点缺失');
      const name = m[0]; i += name.length;
      return { name, length: readLen() };
    }
    const root = node();
    if (s.slice(i).replace(/;$/, '').trim()) throw new Error('Newick 结尾有多余字符：' + s.slice(i, i + 12));
    return root;
  }

  function treeLayout(tree) {
    let leafIdx = 0;
    const leaves = [];
    (function walk(node, depth, cum) {
      node.depth = depth;
      node.cum = cum + (node.length || 0);
      if (!node.children || !node.children.length) {
        node.y = leafIdx++;
        node.x = node.cum;
        leaves.push(node);
        return;
      }
      node.children.forEach((c) => walk(c, depth + 1, node.cum));
      node.y = mean(node.children.map((c) => c.y));
      node.x = node.cum;
    })(tree, 0, 0);
    const maxX = leaves.reduce((m, l) => Math.max(m, l.x), 0) || 1;
    return { tree, leaves, maxX, nLeaves: leaves.length };
  }

  /* ============================ 绘图 ============================ */
  const FONT = "'PingFang SC','Microsoft YaHei','Noto Sans CJK SC',sans-serif";

  function svgWrap(w, h, inner) {
    return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ' + w + ' ' + h
      + '" width="' + w + '" height="' + h + '" font-family="' + FONT
      + '" font-size="11" fill="#1c2230">'
      + '<rect width="' + w + '" height="' + h + '" fill="#fff"></rect>' + inner + '</svg>';
  }
  const T = (x, y, s, o) => {
    o = o || {};
    return '<text x="' + x + '" y="' + y + '" fill="' + (o.fill || '#3c4657') + '"'
      + ' font-size="' + (o.size || 11) + '"' + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.rotate ? ' transform="rotate(' + o.rotate + ' ' + x + ' ' + y + ')"' : '')
      + '>' + esc(s) + '</text>';
  };

  function frame(w, h, o) {
    o = o || {};
    const pad = Object.assign({ l: 52, r: 16, t: 18, b: 46 }, o.pad || {});
    const x0 = pad.l, y0 = h - pad.b, x1 = w - pad.r, y1 = pad.t;
    let s = '<line x1="' + x0 + '" y1="' + y0 + '" x2="' + x1 + '" y2="' + y0 + '" stroke="#c9d0dd"></line>'
      + '<line x1="' + x0 + '" y1="' + y0 + '" x2="' + x0 + '" y2="' + y1 + '" stroke="#c9d0dd"></line>';
    (o.yticks || []).forEach((t) => {
      const y = y0 - (t.v - o.ymin) / (o.ymax - o.ymin || 1) * (y0 - y1);
      s += '<line x1="' + x0 + '" y1="' + y + '" x2="' + x1 + '" y2="' + y + '" stroke="#eef1f7"></line>'
        + T(x0 - 6, y + 3.5, t.l, { anchor: 'end', fill: '#7b8496', size: 10 });
    });
    (o.xticks || []).forEach((t) => {
      const x = x0 + (t.v - o.xmin) / (o.xmax - o.xmin || 1) * (x1 - x0);
      s += '<line x1="' + x + '" y1="' + y0 + '" x2="' + x + '" y2="' + y0 + '" stroke="#c9d0dd"></line>'
        + T(x, y0 + 14, t.l, { anchor: 'middle', fill: '#7b8496', size: 10 });
    });
    if (o.xlab) s += T((x0 + x1) / 2, h - 10, o.xlab, { anchor: 'middle', fill: '#5b6472', size: 11 });
    if (o.ylab) s += T(14, (y0 + y1) / 2, o.ylab, { anchor: 'middle', fill: '#5b6472', size: 11, rotate: -90 });
    return s;
  }

  const sx = (v, xmin, xmax, x0, x1) => x0 + (v - xmin) / (xmax - xmin || 1) * (x1 - x0);
  const sy = (v, ymin, ymax, y0, y1) => y0 - (v - ymin) / (ymax - ymin || 1) * (y0 - y1);

  /** 刻度数字：千级用整数，万级用「1.5万」，避免 2e+4 这种读者要换算的写法。 */
  function fmtAxis(v) {
    if (!isFinite(v)) return '—';
    const a = Math.abs(v);
    if (a >= 1e8) return (v / 1e8).toFixed(1) + '亿';
    if (a >= 1e4) return (v / 1e4).toFixed(a % 1e4 === 0 ? 0 : 1) + '万';
    if (a >= 1000) return String(Math.round(v));
    if (Number.isInteger(v)) return String(v);
    return String(Math.round(v * 1000) / 1000);
  }

  function niceTicks(min, max, n) {
    n = n || 5;
    if (min === max) { min -= 1; max += 1; }
    const span = max - min;
    const raw = span / n;
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const norm = raw / mag;
    const step = (norm >= 7.5 ? 10 : norm >= 3.5 ? 5 : norm >= 1.5 ? 2 : 1) * mag;
    const lo = Math.floor(min / step) * step, hi = Math.ceil(max / step) * step;
    const ticks = [];
    for (let v = lo; v <= hi + step / 2; v += step) ticks.push({ v, l: fmtAxis(v) });
    return { ticks, lo, hi };
  }

  function legend(items, x, y, cols) {
    cols = cols || 1;
    return items.map((it, i) => {
      const cx = x + (i % cols) * 112, cy = y + Math.floor(i / cols) * 17;
      return '<rect x="' + cx + '" y="' + (cy - 8) + '" width="9" height="9" rx="2" fill="' + it.color + '"></rect>'
        + T(cx + 14, cy, it.label, { fill: '#5b6472', size: 10.5 });
    }).join('');
  }

  /* ---- 堆叠柱状图 ---- */
  function figComposition(comp, samples, groups, o) {
    o = o || {};
    const W = o.w || 700, H = o.h || 420;
    const pad = { l: 46, r: 146, t: 16, b: 92 };
    const x0 = pad.l, x1 = W - pad.r, y0 = H - pad.b, y1 = pad.t;
    const bw = (x1 - x0) / samples.length;
    let s = '<line x1="' + x0 + '" y1="' + y0 + '" x2="' + x1 + '" y2="' + y0 + '" stroke="#c9d0dd"></line>';
    comp.rows.forEach((row, ri) => {
      row.values.forEach((v, si) => {
        const prev = comp.rows.slice(0, ri).reduce((a, r) => a + r.values[si], 0);
        const yTop = sy(prev + v, 0, 1, y0, y1);
        const yBot = sy(prev, 0, 1, y0, y1);
        s += '<rect x="' + (x0 + si * bw + 1) + '" y="' + yTop + '" width="' + (bw - 2)
          + '" height="' + Math.max(yBot - yTop, 0) + '" fill="' + PAL[ri % PAL.length] + '"></rect>';
      });
    });
    // 分组分隔线 + 组名：组名放最底行，避免和斜排的样本名撞在一起
    let last = null;
    samples.forEach((sm, si) => {
      const g = groups[sm] || 'NA';
      const x = x0 + si * bw;
      if (g !== last) {
        s += '<line x1="' + x + '" y1="' + y0 + '" x2="' + x + '" y2="' + (y1 - 4)
          + '" stroke="#b9c2d4" stroke-dasharray="3 3"></line>';
        const span = samples.filter((x2) => (groups[x2] || 'NA') === g).length;
        s += T(x + span * bw / 2, H - 12, g, { anchor: 'middle', size: 11, weight: 600, fill: '#3c4657' });
        last = g;
      }
      if (samples.length <= 30 || si % Math.ceil(samples.length / 24) === 0) {
        s += T(x + bw / 2, y0 + 14, sm, { anchor: 'end', size: 9, fill: '#8b94a5', rotate: -45 });
      }
    });
    [0, 0.25, 0.5, 0.75, 1].forEach((v) => {
      const y = sy(v, 0, 1, y0, y1);
      s += T(x0 - 6, y + 3.5, (v * 100).toFixed(0) + '%', { anchor: 'end', size: 10, fill: '#7b8496' });
    });
    s += T(14, (y0 + y1) / 2, '相对丰度', { anchor: 'middle', size: 11, fill: '#5b6472', rotate: -90 });
    s += legend(comp.rows.map((r, i) => ({ label: r.name.length > 16 ? r.name.slice(0, 15) + '…' : r.name, color: PAL[i % PAL.length] })), x1 + 14, y1 + 12, 1);
    return svgWrap(W, H, s);
  }

  /* ---- 丰度等级曲线 ---- */
  function figRank(curves) {
    const W = 620, H = 384, pad = { l: 58, r: 20, t: 44, b: 48 };
    const x0 = pad.l, x1 = W - pad.r, y0 = H - pad.b, y1 = pad.t;
    const maxRank = Math.max.apply(null, curves.curves.map((c) => c.values.length));
    const allV = [].concat.apply([], curves.curves.map((c) => c.values.map((v) => Math.log10(v * 100))));
    const t = niceTicks(Math.min.apply(null, allV), Math.max.apply(null, allV), 5);
    let s = frame(W, H, {
      xmin: 0, xmax: maxRank, ymin: t.lo, ymax: t.hi,
      xticks: [1, Math.round(maxRank / 4), Math.round(maxRank / 2), Math.round(maxRank * 3 / 4), maxRank]
        .map((v) => ({ v, l: String(v) })),
      yticks: t.ticks, xlab: 'OTU 丰度秩次', ylab: 'log10(相对丰度 %)', pad,
    });
    curves.curves.forEach((c, ci) => {
      let d = '';
      c.values.forEach((v, i) => {
        const x = sx(i + 1, 0, maxRank, x0, x1);
        const y = sy(Math.log10(v * 100), t.lo, t.hi, y0, y1);
        d += (i ? ' L' : 'M') + x.toFixed(1) + ',' + y.toFixed(1);
      });
      s += '<path d="' + d + '" fill="none" stroke="' + PAL[ci % PAL.length] + '" stroke-width="1.8"></path>';
    });
    s += legend(curves.levels.map((g, i) => ({ label: g, color: PAL[i % PAL.length] })),
      x0, 18, Math.min(4, curves.levels.length));
    return svgWrap(W, H, s);
  }

  /* ---- 稀疏化曲线 ---- */
  function figRarefaction(rare, groups) {
    const W = 620, H = 380, pad = { l: 56, r: 20, t: 16, b: 48 };
    const x0 = pad.l, x1 = W - pad.r, y0 = H - pad.b, y1 = pad.t;
    const maxX = Math.max.apply(null, rare.perSample.map((p) => p.N));
    const maxY = Math.max.apply(null, rare.perSample.map((p) => Math.max.apply(null, p.y)));
    const tx = niceTicks(0, maxX, 5), ty = niceTicks(0, maxY, 5);
    let s = frame(W, H, {
      xmin: 0, xmax: tx.hi, ymin: 0, ymax: ty.hi, xticks: tx.ticks, yticks: ty.ticks,
      xlab: '抽样深度（reads）', ylab: '期望观测 OTU 数', pad,
    });
    rare.perSample.forEach((p) => {
      const gi = Math.max(0, groups.levels.indexOf(p.group));
      let d = '';
      p.x.forEach((xv, i) => {
        const x = sx(xv, 0, tx.hi, x0, x1), y = sy(p.y[i], 0, ty.hi, y0, y1);
        d += (i ? ' L' : 'M') + x.toFixed(1) + ',' + y.toFixed(1);
      });
      s += '<path d="' + d + '" fill="none" stroke="' + PAL[gi % PAL.length]
        + '" stroke-width="1.3" opacity="0.72"></path>';
    });
    s += legend(groups.levels.map((g, i) => ({ label: g, color: PAL[i % PAL.length] })),
      x0 + 8, y1 + 14, Math.min(4, groups.levels.length));
    return svgWrap(W, H, s);
  }

  /* ---- α 多样性箱线图 ---- */
  function figAlphaBox(rows, levels, metric, label) {
    const W = Math.max(420, 120 + levels.length * 96), H = 372;
    const pad = { l: 58, r: 18, t: 16, b: 66 };
    const x0 = pad.l, x1 = W - pad.r, y0 = H - pad.b, y1 = pad.t;
    const vals = rows.map((r) => r[metric]);
    const t = niceTicks(Math.min.apply(null, vals), Math.max.apply(null, vals), 5);
    let s = frame(W, H, {
      xmin: 0, xmax: levels.length, ymin: t.lo, ymax: t.hi,
      xticks: levels.map((g, i) => ({ v: i + 0.5, l: g })), yticks: t.ticks, ylab: label, pad,
    });
    levels.forEach((g, gi) => {
      const arr = rows.filter((r) => r.group === g).map((r) => r[metric]).sort((a, b) => a - b);
      if (!arr.length) return;
      const q1 = quantile(arr, 0.25), q2 = quantile(arr, 0.5), q3 = quantile(arr, 0.75);
      const lo = arr[0], hi = arr[arr.length - 1];
      const cx = x0 + (gi + 0.5) * (x1 - x0) / levels.length;
      const bw = Math.min(46, (x1 - x0) / levels.length * 0.5);
      const Y = (v) => sy(v, t.lo, t.hi, y0, y1);
      s += '<line x1="' + cx + '" y1="' + Y(lo) + '" x2="' + cx + '" y2="' + Y(hi) + '" stroke="#8b94a5"></line>'
        + '<line x1="' + (cx - bw / 3) + '" y1="' + Y(lo) + '" x2="' + (cx + bw / 3) + '" y2="' + Y(lo) + '" stroke="#8b94a5"></line>'
        + '<line x1="' + (cx - bw / 3) + '" y1="' + Y(hi) + '" x2="' + (cx + bw / 3) + '" y2="' + Y(hi) + '" stroke="#8b94a5"></line>'
        + '<rect x="' + (cx - bw / 2) + '" y="' + Y(q3) + '" width="' + bw + '" height="' + Math.max(Y(q1) - Y(q3), 1)
        + '" fill="' + PAL[gi % PAL.length] + '" fill-opacity="0.22" stroke="' + PAL[gi % PAL.length] + '"></rect>'
        + '<line x1="' + (cx - bw / 2) + '" y1="' + Y(q2) + '" x2="' + (cx + bw / 2) + '" y2="' + Y(q2)
        + '" stroke="' + PAL[gi % PAL.length] + '" stroke-width="2"></line>';
      // 抖动散点
      const r = rng(gi + 3);
      arr.forEach((v) => {
        s += '<circle cx="' + (cx + (r() - 0.5) * bw * 0.85) + '" cy="' + Y(v)
          + '" r="2.1" fill="' + PAL[gi % PAL.length] + '" opacity="0.65"></circle>';
      });
      s += T(cx, y0 + 30, 'n=' + arr.length, { anchor: 'middle', size: 9.5, fill: '#8b94a5' });
    });
    return svgWrap(W, H, s);
  }

  /* ---- β 多样性热图 + UPGMA ---- */
  function upgma(D) {
    const n = D.length;
    let clusters = D.map((_, i) => ({ members: [i], height: 0, id: i }));
    const merges = [];
    while (clusters.length > 1) {
      let bi = 0, bj = 1, bd = Infinity;
      for (let i = 0; i < clusters.length; i++) {
        for (let j = i + 1; j < clusters.length; j++) {
          let s = 0, c = 0;
          clusters[i].members.forEach((a) => clusters[j].members.forEach((b) => { s += D[a][b]; c++; }));
          const d = c ? s / c : 0;
          if (d < bd) { bd = d; bi = i; bj = j; }
        }
      }
      const A = clusters[bi], B = clusters[bj];
      merges.push({ a: A, b: B, height: bd });
      // 合并节点必须保留 a/b，否则下游画不出树、也排不出叶序
      const merged = {
        members: A.members.concat(B.members), height: bd,
        id: n + merges.length, a: A, b: B,
      };
      clusters = clusters.filter((c, i) => i !== bi && i !== bj);
      clusters.push(merged);
    }
    return { root: clusters[0], merges };
  }

  function leafOrder(node, out) {
    out = out || [];
    if (!node.a || !node.b) {
      (node.members || []).forEach((m) => out.push(m));
      return out;
    }
    leafOrder(node.a, out); leafOrder(node.b, out);
    return out;
  }

  function figBetaHeat(dist, labels, groups, o) {
    o = o || {};
    const n = labels.length;
    const levels = o.levels || (function () {
      const a = [];
      labels.forEach((l) => { const g = groups[l] || 'NA'; if (a.indexOf(g) < 0) a.push(g); });
      return a;
    })();
    const u = upgma(dist.D);
    const order = leafOrder(u.root, []);
    const cell = Math.max(16, Math.min(30, Math.floor(460 / n)));
    const padL = 150, padT = 112;
    const W = padL + n * cell + 36, H = padT + n * cell + 78;
    const maxD = Math.max.apply(null, [].concat.apply([], dist.D));
    let s = '';
    const STOPS = [[255, 247, 236], [254, 232, 200], [253, 187, 132], [227, 74, 51], [127, 0, 0]];
    const color = (v) => {
      const t = maxD > 0 ? Math.min(1, Math.max(0, v / maxD)) : 0;
      const pos = t * (STOPS.length - 1);
      const i = Math.min(STOPS.length - 2, Math.floor(pos));
      const f = pos - i;
      const a = STOPS[i], b = STOPS[i + 1];
      return 'rgb(' + Math.round(a[0] + (b[0] - a[0]) * f) + ','
        + Math.round(a[1] + (b[1] - a[1]) * f) + ',' + Math.round(a[2] + (b[2] - a[2]) * f) + ')';
    };

    order.forEach((oi, i) => {
      order.forEach((oj, j) => {
        const v = dist.D[oi][oj];
        s += '<rect x="' + (padL + j * cell) + '" y="' + (padT + i * cell) + '" width="' + (cell - 1)
          + '" height="' + (cell - 1) + '" fill="' + color(v) + '"></rect>';
        if (n <= 14) {
          s += T(padL + j * cell + cell / 2, padT + i * cell + cell / 2 + 3.5, v.toFixed(2),
            { anchor: 'middle', size: Math.min(9, cell / 3), fill: v / (maxD || 1) > 0.55 ? '#fff' : '#5b6472' });
        }
      });
      s += T(padL - 8, padT + i * cell + cell / 2 + 3.5, labels[oi], { anchor: 'end', size: 10, fill: '#3c4657' });
    });

    // 分组色条：让读者一眼看出聚类是否跟着分组走
    const leafY = padT - 26;
    order.forEach((oi, j) => {
      const g = groups[labels[oi]] || 'NA';
      const gi = Math.max(0, levels.indexOf(g));
      s += '<rect x="' + (padL + j * cell) + '" y="' + (leafY + 4) + '" width="' + (cell - 1)
        + '" height="5" fill="' + PAL[gi % PAL.length] + '"></rect>';
    });

    // UPGMA 树（画在色条之上）
    function drawTop(node) {
      if (!node.a) {
        return { x: padL + (order.indexOf(node.members[0]) + 0.5) * cell, y: leafY };
      }
      const A = drawTop(node.a), B = drawTop(node.b);
      const y = leafY - 6 - (node.height / (u.root.height || 1)) * 38;
      s += '<path d="M' + A.x + ',' + A.y + ' L' + A.x + ',' + y + ' L' + B.x + ',' + y
        + ' L' + B.x + ',' + B.y + '" fill="none" stroke="#9aa4b5" stroke-width="1"></path>';
      return { x: (A.x + B.x) / 2, y };
    }
    if (n > 1) drawTop(u.root);

    s += T(12, 18, o.title || (dist.metric + ' 距离矩阵（UPGMA 排序）'), { size: 11.5, weight: 600, fill: '#2b3444' });

    // 色标
    for (let i = 0; i <= 24; i++) {
      s += '<rect x="' + (padL + i * 5) + '" y="' + (H - 46) + '" width="5" height="8" fill="' + color(maxD * i / 24) + '"></rect>';
    }
    s += T(padL, H - 30, '0', { size: 9, fill: '#7b8496' })
      + T(padL + 120, H - 30, maxD.toFixed(2), { size: 9, fill: '#7b8496', anchor: 'end' });
    s += legend(levels.map((g, i) => ({ label: g, color: PAL[i % PAL.length] })), padL + 150, H - 42, 3);
    return svgWrap(W, H, s);
  }

  /* ---- PCoA 散点（可带置信椭圆） ---- */
  function figPCoA(pc, labels, groups, o) {
    o = o || {};
    const W = o.w || 660, H = o.h || 480;
    const pad = { l: 58, r: 22, t: 18, b: 74 };
    const x0 = pad.l, x1 = W - pad.r, y0 = H - pad.b, y1 = pad.t;
    const xs = pc.coords.map((c) => c[0]), ys = pc.coords.map((c) => c[1]);
    const tx = niceTicks(Math.min.apply(null, xs), Math.max.apply(null, xs), 5);
    const ty = niceTicks(Math.min.apply(null, ys), Math.max.apply(null, ys), 5);
    const levels = [];
    labels.forEach((l) => { const g = groups[l] || 'NA'; if (levels.indexOf(g) < 0) levels.push(g); });
    let s = frame(W, H, {
      xmin: tx.lo, xmax: tx.hi, ymin: ty.lo, ymax: ty.hi, xticks: tx.ticks, yticks: ty.ticks, pad,
    });
    // 轴标题手动放，给图例腾出底部空间
    s += T((x0 + x1) / 2, H - 44, 'PCoA1 (' + (pc.explained[0] * 100).toFixed(1) + '%)',
      { anchor: 'middle', size: 11, fill: '#5b6472' })
      + T(16, (y0 + y1) / 2, 'PCoA2 (' + (pc.explained[1] * 100).toFixed(1) + '%)',
        { anchor: 'middle', size: 11, fill: '#5b6472', rotate: -90 });

    // 1 SD 椭圆（协方差特征向量），只作视觉参考
    if (o.ellipse !== false) {
      levels.forEach((g, gi) => {
        const pts = labels.map((l, i) => (groups[l] || 'NA') === g ? pc.coords[i] : null).filter(Boolean);
        if (pts.length < 3) return;
        const mx = mean(pts.map((p) => p[0])), my = mean(pts.map((p) => p[1]));
        let sxx = 0, syy = 0, sxy = 0;
        pts.forEach((p) => { sxx += sq(p[0] - mx); syy += sq(p[1] - my); sxy += (p[0] - mx) * (p[1] - my); });
        sxx /= pts.length - 1; syy /= pts.length - 1; sxy /= pts.length - 1;
        const tr = sxx + syy, det = sxx * syy - sxy * sxy;
        const l1 = tr / 2 + Math.sqrt(Math.max(tr * tr / 4 - det, 0));
        const l2 = tr / 2 - Math.sqrt(Math.max(tr * tr / 4 - det, 0));
        const ang = 0.5 * Math.atan2(2 * sxy, sxx - syy);
        const cx = sx(mx, tx.lo, tx.hi, x0, x1), cy = sy(my, ty.lo, ty.hi, y0, y1);
        const rx = Math.sqrt(Math.max(l1, 0)) * (x1 - x0) / (tx.hi - tx.lo);
        const ry = Math.sqrt(Math.max(l2, 0)) * (y0 - y1) / (ty.hi - ty.lo);
        s += '<ellipse cx="' + cx + '" cy="' + cy + '" rx="' + Math.max(rx, 1) + '" ry="' + Math.max(ry, 1)
          + '" fill="' + PAL[gi % PAL.length] + '" fill-opacity="0.07" stroke="' + PAL[gi % PAL.length]
          + '" stroke-opacity="0.5" stroke-dasharray="4 3" transform="rotate(' + (ang * 180 / Math.PI)
          + ' ' + cx + ' ' + cy + ')"></ellipse>';
      });
    }
    // 样本多时标签会糊成一片：n > 14 只保留悬停提示，不在图上压字
    const showLabel = labels.length <= 14;
    labels.forEach((l, i) => {
      const g = groups[l] || 'NA';
      const gi = levels.indexOf(g);
      const cx = sx(pc.coords[i][0], tx.lo, tx.hi, x0, x1);
      const cy = sy(pc.coords[i][1], ty.lo, ty.hi, y0, y1);
      s += '<circle cx="' + cx + '" cy="' + cy + '" r="4.4" fill="' + PAL[gi % PAL.length]
        + '" stroke="#fff" stroke-width="1.2"><title>' + esc(l + ' · ' + g) + '</title></circle>';
      if (showLabel) s += T(cx + 6, cy - 5, l, { size: 9, fill: '#8b94a5' });
    });
    s += legend(levels.map((g, i) => ({ label: g, color: PAL[i % PAL.length] })), x0, H - 12, 4);
    if (o.sub) s += T(x1, H - 12, o.sub, { anchor: 'end', size: 10, fill: '#7b8496' });
    return svgWrap(W, H, s);
  }

  /* ---- 花瓣图 ---- */
  function figFlower(fl, o) {
    o = o || {};
    const levels = fl.perGroup;
    const W = Math.max(500, 220 + levels.length * 26), H = 470;
    const cx = W / 2, cy = H / 2 + 2;
    const R = 62;
    const dist = R + 74;
    let s = '';
    levels.forEach((g, i) => {
      const ang = -Math.PI / 2 + (i / levels.length) * Math.PI * 2;
      const px = cx + Math.cos(ang) * dist, py = cy + Math.sin(ang) * dist;
      const deg = ang * 180 / Math.PI;
      // 花瓣与中心之间加一段柄，视觉上才像「一朵花」而不是一圈气球
      const ix = cx + Math.cos(ang) * (R + 3), iy = cy + Math.sin(ang) * (R + 3);
      const ox = cx + Math.cos(ang) * (dist - 34), oy = cy + Math.sin(ang) * (dist - 34);
      s += '<line x1="' + ix + '" y1="' + iy + '" x2="' + ox + '" y2="' + oy
        + '" stroke="' + PAL[i % PAL.length] + '" stroke-opacity="0.45" stroke-width="1.2"></line>'
        + '<ellipse cx="' + px + '" cy="' + py + '" rx="52" ry="31" fill="' + PAL[i % PAL.length]
        + '" fill-opacity="0.15" stroke="' + PAL[i % PAL.length] + '" stroke-opacity="0.7"'
        + ' transform="rotate(' + deg + ' ' + px + ' ' + py + ')"></ellipse>'
        + '<text x="' + px + '" y="' + (py + 2) + '" text-anchor="middle" font-size="17" font-weight="700"'
        + ' fill="' + PAL[i % PAL.length] + '">' + g.unique + '</text>'
        + '<text x="' + px + '" y="' + (py + 18) + '" text-anchor="middle" font-size="10" fill="#6b7484">'
        + esc(g.group) + ' 特有</text>';
    });
    s += '<circle cx="' + cx + '" cy="' + cy + '" r="' + R + '" fill="#f7f9fd" stroke="#c9d0dd"></circle>'
      + '<text x="' + cx + '" y="' + (cy - 2) + '" text-anchor="middle" font-size="26" font-weight="700"'
      + ' fill="#2b3444">' + fl.core + '</text>'
      + T(cx, cy + 18, '核心 OTU', { anchor: 'middle', size: 10.5, fill: '#6b7484' })
      + T(cx, cy + 34, '共 ' + fl.total + ' 个 OTU', { anchor: 'middle', size: 9.5, fill: '#8b94a5' });
    s += T(W / 2, 22, o.title || '中心=所有组共有 OTU；花瓣=该组特有 OTU',
      { anchor: 'middle', size: 11, fill: '#5b6472' });
    return svgWrap(W, H, s);
  }

  /* ---- 进化树（矩形 / 环形） ---- */
  function figTree(tree, o) {
    o = o || {};
    const lay = treeLayout(tree);
    if (lay.nLeaves < 2) throw new Error('树至少要有 2 个叶节点');
    const circular = !!o.circular;
    const colorOf = o.colorOf || (() => '#4C72B0');
    if (!circular) {
      const rowH = Math.max(16, Math.min(26, 520 / lay.nLeaves));
      const H = lay.nLeaves * rowH + 56;
      const W = o.w || 700;
      const x0 = 24, x1 = W - 150;
      let s = '';
      (function draw(node) {
        if (!node.children || !node.children.length) {
          const y = 28 + node.y * rowH + rowH / 2;
          const x = x0 + (node.x / lay.maxX) * (x1 - x0);
          s += T(x + 6, y + 3.5, node.name, { size: 10, fill: colorOf(node.name) });
          return { x, y };
        }
        const kids = node.children.map(draw);
        const x = x0 + (node.x / lay.maxX) * (x1 - x0);
        const yTop = Math.min.apply(null, kids.map((k) => k.y));
        const yBot = Math.max.apply(null, kids.map((k) => k.y));
        s += '<line x1="' + x + '" y1="' + yTop + '" x2="' + x + '" y2="' + yBot + '" stroke="#8b94a5" stroke-width="1.1"></line>';
        kids.forEach((k) => {
          s += '<line x1="' + x + '" y1="' + k.y + '" x2="' + k.x + '" y2="' + k.y
            + '" stroke="#8b94a5" stroke-width="1.1"></line>';
        });
        return { x, y: node.y * rowH + 28 + rowH / 2 };
      })(lay.tree);
      s += T(12, 16, o.title || '系统发育树（Newick，无根树按分支长度绘制）', { size: 11, fill: '#5b6472' });
      return svgWrap(W, H, s);
    }
    const W = 720, H = 720, cx = W / 2, cy = H / 2 + 4;
    const Rmin = 52, Rmax = 244;
    let s = '';
    const step = (Math.PI * 2) / lay.nLeaves;
    const angleOf = (node) => -Math.PI / 2 + (node.y + 0.5) * step;
    (function draw(node) {
      if (!node.children || !node.children.length) {
        const ang = angleOf(node);
        const r = Rmin + (node.x / lay.maxX) * (Rmax - Rmin);
        const x = cx + Math.cos(ang) * r, y = cy + Math.sin(ang) * r;
        s += '<circle cx="' + x + '" cy="' + y + '" r="2.2" fill="' + colorOf(node.name) + '"></circle>';
        const lx = cx + Math.cos(ang) * (Rmax + 8), ly = cy + Math.sin(ang) * (Rmax + 8);
        const cosA = Math.cos(ang);
        s += T(lx, ly + 3, node.name.length > 18 ? node.name.slice(0, 17) + '…' : node.name, {
          size: 9.5, fill: colorOf(node.name),
          anchor: cosA > 0.3 ? 'start' : cosA < -0.3 ? 'end' : 'middle',
        });
        return r;
      }
      const kids = node.children.map(draw);
      const angs = node.children.map(angleOf);
      const r = Rmin + (node.x / lay.maxX) * (Rmax - Rmin);
      const a0 = angs[0], a1 = angs[angs.length - 1];
      const delta = Math.abs(a1 - a0);
      const large = delta > Math.PI ? 1 : 0;
      const x1 = cx + Math.cos(a0) * r, y1 = cy + Math.sin(a0) * r;
      const x2 = cx + Math.cos(a1) * r, y2 = cy + Math.sin(a1) * r;
      s += '<path d="M' + x1.toFixed(1) + ',' + y1.toFixed(1) + ' A' + r.toFixed(1) + ',' + r.toFixed(1)
        + ' 0 ' + large + ' 1 ' + x2.toFixed(1) + ',' + y2.toFixed(1)
        + '" fill="none" stroke="#8b94a5" stroke-width="1"></path>';
      node.children.forEach((c, i) => {
        const a = angs[i];
        s += '<line x1="' + (cx + Math.cos(a) * r) + '" y1="' + (cy + Math.sin(a) * r)
          + '" x2="' + (cx + Math.cos(a) * kids[i]) + '" y2="' + (cy + Math.sin(a) * kids[i])
          + '" stroke="#8b94a5" stroke-width="1"></line>';
      });
      return r;
    })(lay.tree);
    s += T(12, 18, o.title || '环形系统发育树', { size: 11, fill: '#5b6472' });
    return svgWrap(W, H, s);
  }

  /* ---- 共现网络 ---- */
  function figNetwork(net, o) {
    o = o || {};
    const W = 640, H = 540, cx = W / 2, cy = H / 2;
    const nodes = net.nodes;
    const n = nodes.length;
    const pos = {};
    // 同心圆布局：度高的排外圈，避免中心拥挤
    nodes.slice().sort((a, b) => a.degree - b.degree).forEach((nd, i) => {
      const ring = i < n * 0.55 ? 0.62 : 1;
      const k = i < n * 0.55 ? i : i - Math.round(n * 0.55);
      const cnt = i < n * 0.55 ? Math.round(n * 0.55) : n - Math.round(n * 0.55);
      const ang = -Math.PI / 2 + (k / Math.max(cnt, 1)) * Math.PI * 2;
      const r = 210 * ring;
      pos[nd.f] = [cx + Math.cos(ang) * r, cy + Math.sin(ang) * r];
    });
    let s = '';
    const phyla = [];
    nodes.forEach((nd) => { if (phyla.indexOf(nd.phylum) < 0) phyla.push(nd.phylum); });
    net.edges.forEach((e) => {
      const a = pos[e.a], b = pos[e.b];
      if (!a || !b) return;
      s += '<line x1="' + a[0] + '" y1="' + a[1] + '" x2="' + b[0] + '" y2="' + b[1] + '" stroke="'
        + (e.r > 0 ? '#C44E52' : '#4C72B0') + '" stroke-opacity="' + (0.25 + Math.abs(e.r) * 0.45)
        + '" stroke-width="' + (0.7 + Math.abs(e.r) * 1.6) + '"></line>';
    });
    nodes.forEach((nd) => {
      const p = pos[nd.f];
      const pi = phyla.indexOf(nd.phylum);
      const r = 4 + Math.min(9, nd.degree * 0.9);
      s += '<circle cx="' + p[0] + '" cy="' + p[1] + '" r="' + r + '" fill="' + PAL[pi % PAL.length]
        + '" fill-opacity="0.85" stroke="#fff" stroke-width="1"></circle>';
      if (nd.degree > 0 || n <= 24) {
        const ang = Math.atan2(p[1] - cy, p[0] - cx);
        const lx = p[0] + Math.cos(ang) * 13, ly = p[1] + Math.sin(ang) * 13;
        s += T(lx, ly + 3, nd.id.length > 14 ? nd.id.slice(0, 13) + '…' : nd.id, {
          size: 8.5, fill: '#5b6472', anchor: Math.cos(ang) > 0.2 ? 'start' : Math.cos(ang) < -0.2 ? 'end' : 'middle',
        });
      }
    });
    s += legend([
      { label: '正相关', color: '#C44E52' }, { label: '负相关', color: '#4C72B0' },
    ], 16, 22, 2);
    s += legend(phyla.slice(0, 6).map((p, i) => ({ label: p.length > 12 ? p.slice(0, 11) + '…' : p, color: PAL[i % PAL.length] })), 16, 48, 2);
    s += T(W - 16, H - 14, '节点 ' + nodes.length + ' · 边 ' + net.edges.length + ' · |r|≥' + net.minR,
      { anchor: 'end', size: 10, fill: '#8b94a5' });
    return svgWrap(W, H, s);
  }

  /* ---- LEfSe 条形图 ---- */
  function figLefse(res, o) {
    o = o || {};
    const rows = res.rows.slice(0, 20);
    if (!rows.length) return svgWrap(560, 140, T(24, 66, '没有通过阈值的差异分类单元：放宽 p 值或效应量阈值', { size: 12, fill: '#8b94a5' }));
    const rowH = 22, top = 52, H = rows.length * rowH + top + 44, W = 700;
    const padL = 236, padR = 74;
    const maxE = Math.max.apply(null, rows.map((r) => Math.abs(r.effect))) || 1;
    const x0 = padL, x1 = W - padR;
    let s = '<line x1="' + x0 + '" y1="' + (H - 40) + '" x2="' + x1 + '" y2="' + (H - 40) + '" stroke="#c9d0dd"></line>';
    rows.forEach((r, i) => {
      const y = top + i * rowH;
      const w = Math.abs(r.effect) / maxE * (x1 - x0);
      const gi = Math.max(0, res.levels.indexOf(r.group));
      s += '<rect x="' + x0 + '" y="' + y + '" width="' + Math.max(w, 1) + '" height="' + (rowH - 8)
        + '" rx="2" fill="' + PAL[gi % PAL.length] + '" fill-opacity="0.8"></rect>'
        + T(x0 - 8, y + rowH / 2 - 1, r.taxon.length > 34 ? r.taxon.slice(0, 33) + '…' : r.taxon,
          { anchor: 'end', size: 9.5, fill: '#3c4657' })
        + T(x0 + w + 6, y + rowH / 2 - 1, r.effect.toFixed(2), { size: 9.5, fill: '#7b8496' });
    });
    s += T(x0, H - 22, o.xlab || '效应量 log10(组间丰度比)', { size: 10.5, fill: '#5b6472' });
    s += legend(res.levels.map((g, i) => ({ label: g, color: PAL[i % PAL.length] })), x0, 20, 4);
    return svgWrap(W, H, s);
  }

  /* ---- PLS-DA 得分图 ---- */
  /* ---- 环境因子相关热图（带连线） ---- */
  function figEnvHeat(ec, o) {
    o = o || {};
    const rows = ec.rows, facs = ec.factors;
    const cellW = Math.max(34, Math.min(60, 420 / Math.max(facs.length, 1)));
    const cellH = 24;
    const padL = 130, padT = 58;
    const W = padL + facs.length * cellW + 30;
    const H = padT + rows.length * cellH + 40;
    let s = '';
    rows.forEach((r, i) => {
      s += T(padL - 8, padT + i * cellH + cellH / 2 + 3.5,
        r.name.length > 18 ? r.name.slice(0, 17) + '…' : r.name, { anchor: 'end', size: 10, fill: '#3c4657' });
      r.cells.forEach((c, j) => {
        const v = isFinite(c.r) ? c.r : 0;
        const a = Math.abs(v);
        const col = v >= 0
          ? 'rgba(196,78,82,' + (0.08 + a * 0.8) + ')'
          : 'rgba(76,114,176,' + (0.08 + a * 0.8) + ')';
        s += '<rect x="' + (padL + j * cellW) + '" y="' + (padT + i * cellH) + '" width="' + (cellW - 3)
          + '" height="' + (cellH - 3) + '" rx="3" fill="' + col + '"></rect>'
          + T(padL + j * cellW + (cellW - 3) / 2, padT + i * cellH + cellH / 2 + 3.5, v.toFixed(2),
            { anchor: 'middle', size: 9.5, fill: a > 0.55 ? '#fff' : '#4b5563' });
        if (c.p < 0.05) {
          s += T(padL + j * cellW + (cellW - 3) / 2, padT + i * cellH + cellH - 4, '*',
            { anchor: 'middle', size: 11, fill: a > 0.55 ? '#fff' : '#4b5563' });
        }
      });
    });
    facs.forEach((f, j) => {
      s += T(padL + j * cellW + (cellW - 3) / 2, padT - 12, f,
        { anchor: 'end', size: 10, fill: '#5b6472', rotate: -38 });
    });
    s += T(12, 18, o.title || '环境因子 × 物种 Spearman 相关（* p<0.05）', { size: 11, fill: '#5b6472' });
    return svgWrap(W, H, s);
  }

  /* ---- 散点 + 线性拟合（Mantel 的距离-距离图） ---- */
  function figScatterFit(x, y, o) {
    o = o || {};
    const W = o.w || 600, H = o.h || 400, pad = { l: 60, r: 20, t: 18, b: 54 };
    const x0 = pad.l, x1 = W - pad.r, y0 = H - pad.b, y1 = pad.t;
    const tx = niceTicks(Math.min.apply(null, x), Math.max.apply(null, x), 5);
    const ty = niceTicks(Math.min.apply(null, y), Math.max.apply(null, y), 5);
    let s = frame(W, H, {
      xmin: tx.lo, xmax: tx.hi, ymin: ty.lo, ymax: ty.hi, xticks: tx.ticks, yticks: ty.ticks,
      xlab: o.xlab || '', ylab: o.ylab || '', pad,
    });
    const r = pearson(x, y);
    const mx = mean(x), my = mean(y);
    const b = (r * (Math.sqrt(mean(y.map((v) => sq(v - my)))) || 0))
      / (Math.sqrt(mean(x.map((v) => sq(v - mx)))) || 1);
    const a = my - b * mx;
    x.forEach((xv, i) => {
      s += '<circle cx="' + sx(xv, tx.lo, tx.hi, x0, x1) + '" cy="' + sy(y[i], ty.lo, ty.hi, y0, y1)
        + '" r="2.6" fill="' + PAL[0] + '" opacity="0.55"></circle>';
    });
    s += '<line x1="' + sx(tx.lo, tx.lo, tx.hi, x0, x1) + '" y1="' + sy(a + b * tx.lo, ty.lo, ty.hi, y0, y1)
      + '" x2="' + sx(tx.hi, tx.lo, tx.hi, x0, x1) + '" y2="' + sy(a + b * tx.hi, ty.lo, ty.hi, y0, y1)
      + '" stroke="' + PAL[3] + '" stroke-width="1.8" stroke-dasharray="5 4"></line>';
    s += T(x1, 13, 'r = ' + r.toFixed(3) + (o.p != null ? '   p = ' + o.p : ''),
      { anchor: 'end', size: 11, fill: '#5b6472' });
    return svgWrap(W, H, s);
  }

  /* ---- 简单条形图（预处理摘要 / β 组内距离） ---- */
  function figBars(items, o) {
    o = o || {};
    const W = o.w || 560, H = o.h || 320;
    const pad = { l: 56, r: 18, t: 18, b: 60 };
    const x0 = pad.l, x1 = W - pad.r, y0 = H - pad.b, y1 = pad.t;
    const maxV = Math.max.apply(null, items.map((i) => i.value)) || 1;
    const t = niceTicks(0, maxV, 4);
    let s = frame(W, H, {
      xmin: 0, xmax: items.length, ymin: 0, ymax: t.hi,
      xticks: items.map((it, i) => ({ v: i + 0.5, l: it.label })), yticks: t.ticks,
      ylab: o.ylab || '', pad,
    });
    const bw = (x1 - x0) / items.length * 0.62;
    items.forEach((it, i) => {
      const cx = x0 + (i + 0.5) * (x1 - x0) / items.length;
      const h = it.value / t.hi * (y0 - y1);
      s += '<rect x="' + (cx - bw / 2) + '" y="' + (y0 - h) + '" width="' + bw + '" height="' + h
        + '" rx="2" fill="' + (it.color || PAL[i % PAL.length]) + '" fill-opacity="0.85"></rect>'
        + (items.length <= 12
          ? T(cx, y0 - h - 5, fmtAxis(it.value), { anchor: 'middle', size: 10, fill: '#5b6472' }) : '');
    });
    return svgWrap(W, H, s);
  }

  function fmt(v) {
    if (!isFinite(v)) return '—';
    if (Math.abs(v) >= 1000) return v.toExponential(1);
    if (Number.isInteger(v)) return String(v);
    return v.toFixed(Math.abs(v) < 0.01 ? 4 : 2);
  }

  /* ============================ 示例数据 ============================ */
  const DEMO_TAXA = [
    ['Firmicutes', 'Lactobacillus'], ['Firmicutes', 'Faecalibacterium'],
    ['Firmicutes', 'Clostridium'], ['Firmicutes', 'Roseburia'],
    ['Bacteroidetes', 'Bacteroides'], ['Bacteroidetes', 'Prevotella'],
    ['Bacteroidetes', 'Alistipes'], ['Proteobacteria', 'Escherichia'],
    ['Proteobacteria', 'Akkermansia'], ['Actinobacteria', 'Bifidobacterium'],
    ['Actinobacteria', 'Collinsella'], ['Verrucomicrobia', 'Akkermansia_muc'],
  ];
  const DEMO_GROUPS = ['CK', 'A', 'B'];

  /** 生成一份可复现的 16S 示例表：3 组 × 6 样本 × 72 OTU，含组特异富集。 */
  function demoOtu() {
    const r = rng(20261123);
    const nPer = 6;
    const samples = [];
    DEMO_GROUPS.forEach((g) => { for (let i = 1; i <= nPer; i++) samples.push(g + i); });
    const ids = [], taxa = [], mat = [];
    for (let f = 0; f < 72; f++) {
      const base = DEMO_TAXA[f % DEMO_TAXA.length];
      ids.push('OTU' + String(f + 1).padStart(3, '0'));
      taxa.push('Bacteria;' + base[0] + ';' + base[1] + '_' + (f < 12 ? 'sp' : 'sp' + f));
      // 三种结构：核心（各组都有）/ 组特有（只在一组检出）/ 梯度（各组都有但丰度不同）
      const uniqueGroup = f >= 12 && f < 30 ? (f - 12) % 3 : -1;
      const row = samples.map((s, si) => {
        const gIdx = Math.floor(si / nPer);
        if (uniqueGroup >= 0 && gIdx !== uniqueGroup) return 0;
        let mu = 30 + r() * 120;
        if (f < 12) mu *= 1;                       // 核心 OTU
        else if (uniqueGroup >= 0) mu *= 2.2;      // 组特有
        else if (gIdx === f % 3) mu *= 6 + r() * 5; // 组间梯度
        else mu *= 0.4 + r() * 0.5;
        if (r() < 0.12) return 0;                  // 随机缺失
        return Math.max(0, Math.round(mu * (0.7 + r() * 0.6)));
      });
      mat.push(row);
    }
    // 给样本加一点测序深度差异，方便演示抽平
    samples.forEach((s, si) => {
      const scale = 0.75 + r() * 0.6;
      for (let f = 0; f < ids.length; f++) mat[f][si] = Math.round(mat[f][si] * scale);
    });
    const table = {
      ids, taxa, samples, mat, nF: ids.length, nS: samples.length,
      depth: samples.map((_, s) => sum(ids.map((__, f) => mat[f][s]))),
      defaultTaxonLevel: 'phylum', source: '（示例数据）',
    };
    return table;
  }

  function demoEnv(samples) {
    // 同一随机流顺序取数：若每个样本重设种子，四个因子会完全共线（相关系数一模一样）
    const r = rng(20261124);
    const rows = samples.map((s) => {
      const g = /^CK/.test(s) ? 0 : /^A/.test(s) ? 1 : 2;
      return {
        Sample: s,
        pH: (6.4 + g * 0.5 + (r() - 0.5) * 0.9).toFixed(2),
        TN: (1.2 + g * 0.35 + (r() - 0.5) * 0.5).toFixed(2),
        SOM: (18 + g * 4.5 + (r() - 0.5) * 7).toFixed(1),
        Temp: (21 + g * 1.8 + (r() - 0.5) * 3.5).toFixed(1),
      };
    });
    return '\t' + rows.map((r) => r.Sample).join('\t') + '\n'
      + 'pH\t' + rows.map((r) => r.pH).join('\t') + '\n'
      + 'TN\t' + rows.map((r) => r.TN).join('\t') + '\n'
      + 'SOM\t' + rows.map((r) => r.SOM).join('\t') + '\n'
      + 'Temp\t' + rows.map((r) => r.Temp).join('\t') + '\n';
  }

  function demoNewick() {
    // 与示例 OTU 对应的分组树，用于演示矩形 / 环形与分组着色
    return '((CK1:0.12,CK2:0.14):0.08,(A1:0.11,A2:0.13):0.09,(B1:0.10,B2:0.12):0.10,'
      + '(OTU001:0.22,OTU002:0.19):0.06,((Lactobacillus:0.31,Bifidobacterium:0.28):0.12,'
      + '(Bacteroides:0.27,Prevotella:0.30):0.11):0.05);';
  }

  const API = {
    PAL,
    rng, sum, mean, quantile, ranks, pearson, spearman, lgamma, chi2sf, normSf,
    parseOtu, parseTable, deriveGroups, groupLevels, relAbund, featureRel,
    filterFeatures, rarefy, alpha, distance, pcoa, permanova, anosim, mantel,
    lefse, composition, rankAbundance, rarefaction, flower, network,
    envMatrix, envCorrelation, parseNewick, treeLayout,
    figComposition, figRank, figRarefaction, figAlphaBox, figBetaHeat, figPCoA,
    figFlower, figTree, figNetwork, figLefse, figEnvHeat, figBars, figScatterFit,
    demoOtu, demoEnv, demoNewick, upgma, METRICS, svgWrap, T, niceTicks,
  };

  root.MBEngine = API;
  if (typeof module !== 'undefined' && module.exports) module.exports = API;
})(typeof globalThis !== 'undefined' ? globalThis : this);
