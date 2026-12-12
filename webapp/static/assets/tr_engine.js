/* 转录组分析 · 计算与绘图内核（不碰 DOM）
 *
 * 输入：表达矩阵（基因 × 样本，建议 log2(TPM+1)）+ 分组（从样本名前缀推断，可改）
 * 输出：差异分析 → 火山/热图 → 富集 → 基因集评分，一条链在浏览器里跑完。
 *
 * 为什么不用 limma / DESeq2
 * ------------------------
 * 它们需要 R。前端用 Welch t 检验 + BH-FDR，做的是「两组均值差 + 方差不等」的经典检验：
 * 结论方向与 limma 高度一致，但小样本下方差收缩更弱、p 值略保守或略激进。
 * 页面上明确写「Welch t + BH，非 limma eBayes」，不冒充。
 *
 * 富集分析用的是**内置通路子集**（KEGG/Reactome 摘录，每条约 14–24 个基因），
 * 超几何检验 + BH。它适合快速看方向，不能替代 clusterProfiler 的完整库；
 * 正式分析请上传自己的 GMT 或走「组学与富集」页。
 */
'use strict';

(function (root) {
  const PAL = ['#4C72B0', '#DD8452', '#55A868', '#C44E52', '#8172B3', '#937860',
    '#DA8BC3', '#7F7F7F', '#64B5CD', '#B07AA1', '#88A868', '#B87A5A'];
  const FONT = "'PingFang SC','Microsoft YaHei','Noto Sans CJK SC',sans-serif";

  /* 内置通路子集：真实基因符号，条目数有限，只作演示与快速筛查 */
  const PATHWAYS = {
    '细胞周期 Cell cycle': ['CDK1', 'CCNB1', 'CCNB2', 'CDK2', 'CCNE1', 'MCM2', 'MCM3', 'MCM4',
      'PCNA', 'E2F1', 'RB1', 'CDKN1A', 'CDKN2A', 'AURKA', 'AURKB', 'PLK1', 'BUB1', 'MAD2L1',
      'CDC20', 'ESPL1', 'TOP2A', 'MKI67', 'TYMS', 'RRM2'],
    '氧化磷酸化 Oxidative phosphorylation': ['NDUFA1', 'NDUFB1', 'NDUFS1', 'NDUFV1', 'SDHA',
      'SDHB', 'SDHC', 'SDHD', 'UQCRB', 'UQCRC1', 'UQCRFS1', 'CYC1', 'COX4I1', 'COX5A', 'COX6A1',
      'ATP5F1A', 'ATP5F1B', 'ATP5MC1', 'ATP5PO'],
    '细胞因子信号 Cytokine signaling': ['IL6', 'IL1B', 'TNF', 'CXCL8', 'CXCL10', 'CCL2', 'CCL5',
      'IL10', 'IFNGR1', 'IL2RB', 'JAK1', 'JAK2', 'STAT1', 'STAT3', 'NFKB1', 'RELA', 'TLR4', 'MYD88'],
    '补体与凝血 Complement & coagulation': ['C3', 'C5', 'CFB', 'CFH', 'C1QA', 'C1QB', 'SERPING1',
      'F2', 'F5', 'F10', 'PLG', 'SERPINE1', 'THBD', 'PROS1'],
    'p53 信号 p53 signaling': ['TP53', 'MDM2', 'CDKN1A', 'GADD45A', 'BAX', 'BBC3', 'PMAIP1',
      'ZMAT3', 'RRM2B', 'SESN1', 'FAS', 'IGFBP3'],
    '凋亡 Apoptosis': ['BCL2', 'BAX', 'BAK1', 'BAD', 'BID', 'CASP3', 'CASP8', 'CASP9', 'APAF1',
      'CYCS', 'DIABLO', 'XIAP', 'BIRC5'],
    '黏着斑 Focal adhesion': ['FN1', 'ITGB1', 'ITGA5', 'VCL', 'TLN1', 'PXN', 'PTK2', 'SRC',
      'ACTN1', 'ACTN4', 'FLNA', 'FLNB', 'LAMA1', 'COL1A1', 'COL4A1'],
    'ECM 受体 ECM-receptor': ['COL1A1', 'COL1A2', 'COL4A1', 'COL4A2', 'LAMA1', 'LAMB1', 'FN1',
      'ITGB1', 'ITGA1', 'ITGA2', 'CD44', 'HSPG2', 'THBS1'],
    '抗原加工 Antigen processing': ['HLA-A', 'HLA-B', 'HLA-C', 'HLA-DRA', 'HLA-DRB1', 'B2M',
      'TAP1', 'TAP2', 'PSMB8', 'PSMB9', 'CD8A', 'CD4', 'CIITA'],
    'PPAR 信号 PPAR signaling': ['PPARA', 'PPARG', 'PPARGC1A', 'FABP3', 'FABP4', 'CD36', 'LPL',
      'CPT1A', 'CPT2', 'ACADM', 'ACSL1', 'SLC27A1', 'UCP1', 'UCP2'],
  };

  /* ---------------- 基础工具 ---------------- */
  const sum = (a) => { let s = 0; for (let i = 0; i < a.length; i++) s += a[i]; return s; };
  const mean = (a) => (a.length ? sum(a) / a.length : 0);
  function variance(a) {
    if (a.length < 2) return 0;
    const m = mean(a);
    return sum(a.map((v) => (v - m) * (v - m))) / (a.length - 1);
  }
  function esc(s) {
    return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }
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
  function gauss(r) {
    let u = 0, v = 0;
    while (u === 0) u = r();
    while (v === 0) v = r();
    return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v);
  }
  function lgamma(x) {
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

  function betacf(a, b, x) {
    const MAXIT = 200, EPS = 3e-14, FPMIN = 1e-300;
    const qab = a + b, qap = a + 1, qam = a - 1;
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
  function betai(a, b, x) {
    if (x <= 0) return 0;
    if (x >= 1) return 1;
    const lbeta = lgamma(a + b) - lgamma(a) - lgamma(b);
    const bt = Math.exp(lbeta + a * Math.log(x) + b * Math.log1p(-x));
    if (x < (a + 1) / (a + b + 2)) return bt * betacf(a, b, x) / a;
    return 1 - bt * betacf(b, a, 1 - x) / b;
  }
  /** t 分布双侧 p 值。 */
  const tTwoSided = (t, df) => (df > 0 && isFinite(t) ? betai(df / 2, 0.5, df / (df + t * t)) : NaN);

  function bhFdr(ps) {
    const n = ps.length;
    const idx = ps.map((p, i) => [p, i]).filter((x) => isFinite(x[0])).sort((a, b) => a[0] - b[0]);
    const q = new Array(n).fill(NaN);
    let prev = 1;
    for (let k = idx.length; k > 0; k--) {
      const [p, i] = idx[k - 1];
      const v = Math.min(prev, p * idx.length / k);
      q[i] = v; prev = v;
    }
    return q;
  }

  function quantile(sorted, q) {
    if (!sorted.length) return NaN;
    const pos = (sorted.length - 1) * q, b = Math.floor(pos), rest = pos - b;
    return sorted[b + 1] !== undefined ? sorted[b] + rest * (sorted[b + 1] - sorted[b]) : sorted[b];
  }
  function median(a) {
    if (!a.length) return NaN;
    const b = a.slice().sort((x, y) => x - y);
    return b.length % 2 ? b[(b.length - 1) / 2] : (b[b.length / 2 - 1] + b[b.length / 2]) / 2;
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

  /* ---------------- 读表 ---------------- */
  function splitLines(text) {
    return String(text).replace(/^\uFEFF/, '').replace(/\r/g, '').split('\n')
      .filter((l) => l.trim() !== '' && !/^#/.test(l));
  }
  const unquote = (s) => String(s).trim().replace(/^"|"$/g, '');
  function sniff(line) {
    const t = (line.match(/\t/g) || []).length, c = (line.match(/,/g) || []).length;
    return t >= c ? '\t' : ',';
  }

  /**
   * 解析表达矩阵：第一列基因，其余列样本。
   * 支持「行=基因、列=样本」；如果列数远少于行数且首列像样本名，会提示转置。
   */
  function parseExpr(text, opts) {
    opts = opts || {};
    const lines = splitLines(text);
    if (lines.length < 3) throw new Error('表达矩阵至少要有表头 + 2 个基因');
    const d = sniff(lines[0]);
    const header = lines[0].split(d).map(unquote);
    if (header.length < 3) throw new Error('除基因列外至少要有 2 个样本');
    const samples = header.slice(1);
    const genes = [], mat = [];
    lines.slice(1).forEach((l) => {
      const c = l.split(d).map(unquote);
      if (!c[0]) return;
      const vals = c.slice(1).map((v) => {
        const x = parseFloat(String(v).replace(/,/g, ''));
        return isFinite(x) ? x : 0;
      });
      genes.push(c[0].toUpperCase());
      mat.push(vals);
    });
    if (genes.length < 3) throw new Error('解析到的基因太少（' + genes.length + ' 个）');

    // 同一基因多行时保留第一行（探针合并不在本页做）
    const uniq = [], seen = {};
    genes.forEach((g, i) => {
      if (seen[g]) return;
      seen[g] = 1;
      uniq.push(i);
    });
    const g2 = uniq.map((i) => genes[i]);
    const m2 = uniq.map((i) => mat[i]);
    const derived = deriveGroups(samples);
    const model = {
      genes: g2, samples, mat: m2, nG: g2.length, nS: samples.length,
      groups: derived.groups, levels: derived.levels,
      source: '',
    };
    model.range = {
      min: Math.min.apply(null, [].concat.apply([], m2)),
      max: Math.max.apply(null, [].concat.apply([], m2)),
    };
    return model;
  }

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
    const levels = [];
    samples.forEach((s) => { if (levels.indexOf(g[s]) < 0) levels.push(g[s]); });
    return { groups: g, levels };
  }

  /** 从样本名反推分组后，补一句提醒：只有 1 组时无法做差异分析。 */
  function groupLevels(model) {
    const out = [];
    model.samples.forEach((s) => {
      const g = model.groups[s] || 'NA';
      if (out.indexOf(g) < 0) out.push(g);
    });
    return out;
  }

  /* ---------------- 差异分析 ---------------- */
  function diff(model, refGroup, altGroup) {
    const groups = groupLevels(model);
    const ref = refGroup || groups[0];
    const alt = altGroup || groups.filter((g) => g !== ref)[0];
    if (!alt) throw new Error('只有一个分组，无法做两组比较');
    const iRef = [], iAlt = [];
    model.samples.forEach((s, i) => {
      const g = model.groups[s] || 'NA';
      if (g === ref) iRef.push(i);
      else if (g === alt) iAlt.push(i);
    });
    if (iRef.length < 2 || iAlt.length < 2) {
      throw new Error('每组至少需要 2 个样本（当前 ' + ref + ' ' + iRef.length + ' 个、' + alt + ' ' + iAlt.length + ' 个）');
    }
    const rows = model.genes.map((g, gi) => {
      const a = iRef.map((i) => model.mat[gi][i]);
      const b = iAlt.map((i) => model.mat[gi][i]);
      const ma = mean(a), mb = mean(b);
      const va = variance(a) / a.length, vb = variance(b) / b.length;
      const se = Math.sqrt(va + vb);
      const t = se > 0 ? (mb - ma) / se : 0;
      const df = (va + vb) * (va + vb) / ((va * va) / (a.length - 1) + (vb * vb) / (b.length - 1) || 1);
      const p = se > 0 ? tTwoSided(t, df) : 1;
      return {
        gene: g, baseMean: (mean(a) + mean(b)) / 2,
        meanRef: ma, meanAlt: mb, log2FC: mb - ma, t, p, df,
      };
    });
    const q = bhFdr(rows.map((r) => r.p));
    rows.forEach((r, i) => { r.padj = q[i]; });
    rows.sort((x, y) => x.p - y.p);
    return { rows, ref, alt, nRef: iRef.length, nAlt: iAlt.length, contrast: alt + ' vs ' + ref };
  }

  function sigGenes(de, o) {
    o = o || {};
    const lfc = o.lfc == null ? 1 : o.lfc;
    const q = o.q == null ? 0.05 : o.q;
    return de.rows.filter((r) => r.padj <= q && Math.abs(r.log2FC) >= lfc);
  }

  /** 多组：每个非参照组各做一次 vs 参照组。 */
  function diffMulti(model, refGroup) {
    const groups = groupLevels(model);
    const ref = refGroup || groups[0];
    return groups.filter((g) => g !== ref).map((g) => diff(model, ref, g));
  }

  /* ---------------- 富集（超几何 + BH） ---------------- */
  function hypergeom(k, K, n, N) {
    // k: 命中数；K: 通路大小；n: 前景基因数；N: 背景基因数
    const hi = Math.min(K, n);
    let logSum = -Infinity;
    for (let x = k; x <= hi; x++) {
      const lp = lchoose(K, x) + lchoose(N - K, n - x) - lchoose(N, n);
      if (!isFinite(lp)) continue;
      logSum = logAdd(logSum, lp);
    }
    return logSum === -Infinity ? 0 : Math.exp(logSum);
  }
  function logAdd(a, b) {
    if (a === -Infinity) return b;
    if (b === -Infinity) return a;
    const m = Math.max(a, b);
    return m + Math.log(Math.exp(a - m) + Math.exp(b - m));
  }

  function enrichment(de, sets, o) {
    o = o || {};
    const lfc = o.lfc == null ? 1 : o.lfc;
    const qCut = o.q == null ? 0.05 : o.q;
    const fg = sigGenes(de, { lfc, q: qCut }).map((r) => r.gene);
    if (!fg.length) throw new Error('没有显著差异基因（|log2FC| ≥ ' + lfc + '，padj ≤ ' + qCut + '）：放宽阈值再看富集');
    const universe = de.rows.map((r) => r.gene);
    const fgSet = new Set(fg);
    const N = universe.length, n = fgSize(fgSet, universe);
    const rows = Object.keys(sets).map((term) => {
      const gs = sets[term].filter((g) => universe.indexOf(g) >= 0);
      const hits = gs.filter((g) => fgSet.has(g));
      const K = gs.length;
      const p = K && n ? hypergeom(hits.length, K, n, N) : 1;
      return {
        term, size: K, count: hits.length, genes: hits,
        geneRatio: n ? hits.length / n : 0,
        bgRatio: N ? K / N : 0,
        foldEnrich: (n && K) ? (hits.length / n) / (K / N) : 0,
        p,
      };
    }).filter((r) => r.count > 0);
    const q = bhFdr(rows.map((r) => r.p));
    rows.forEach((r, i) => { r.padj = q[i]; });
    rows.sort((a, b) => a.p - b.p);
    return { rows, fg, n, N, contrast: de.contrast };
  }
  function fgSize(set, universe) {
    let c = 0;
    universe.forEach((g) => { if (set.has(g)) c++; });
    return c;
  }

  /* ---------------- 基因集评分 ---------------- */
  function rankSample(model, si) {
    const idx = model.genes.map((g, gi) => [model.mat[gi][si], gi]).sort((a, b) => b[0] - a[0]);
    const rank = new Array(model.genes.length);
    idx.forEach((x, r) => { rank[x[1]] = r + 1; });
    return { idx: idx.map((x) => x[1]), rank };
  }

  /** ssGSEA：对每个样本、每个基因集算加权 ECDF 差值。 */
  function ssgsea(model, sets) {
    const terms = Object.keys(sets);
    const out = model.samples.map(() => terms.map(() => 0));
    model.samples.forEach((s, si) => {
      const { idx, rank } = rankSample(model, si);
      const N = idx.length;
      // 权重用秩的幂，指数 0.75 是 ssGSEA 的常用取值
      const w = new Array(N + 1).fill(0);
      idx.forEach((gi, r) => { w[r + 1] = Math.pow(N - r, 0.75); });
      const totalW = sum(w);
      terms.forEach((term, ti) => {
        const inSet = new Set(sets[term].filter((g) => model.genes.indexOf(g) >= 0));
        if (!inSet.size) { out[si][ti] = 0; return; }
        const hitW = sum(sets[term].map((g) => {
          const gi = model.genes.indexOf(g);
          return gi >= 0 ? w[rank[gi] + 1] : 0;
        }));
        const missW = totalW - hitW;
        let es = 0, run = 0;
        for (let r = 1; r <= N; r++) {
          const gi = idx[r - 1];
          if (inSet.has(model.genes[gi])) run += w[r] / (hitW || 1);
          else run -= w[r] / (missW || 1);
          es += run;
        }
        out[si][ti] = es / N;
      });
    });
    // 每个基因集跨样本 z 标准化，热图才可比
    const z = terms.map((t, ti) => {
      const v = out.map((row) => row[ti]);
      const m = mean(v);
      const sd = Math.sqrt(variance(v)) || 1;
      return v.map((x) => (x - m) / sd);
    });
    return { terms, samples: model.samples.slice(), raw: out, z };
  }

  function figSsGsea(model, ss, o) {
    o = o || {};
    const samples = ss.samples;
    const terms = ss.terms;
    const cellW = Math.max(16, Math.min(34, Math.floor(520 / samples.length)));
    const cellH = 22;
    const padL = 190, padT = 84;
    const W = padL + samples.length * cellW + 120;
    const H = padT + terms.length * cellH + 48;
    let maxAbs = 0;
    ss.z.forEach((row) => row.forEach((v) => { maxAbs = Math.max(maxAbs, Math.abs(v)); }));
    // 固定到 ±2：z 分数多集中在 ±1，若按数据最大值归一，图会整体偏淡
    maxAbs = Math.max(maxAbs, 2);
    const color = (v) => {
      const t = Math.max(-1, Math.min(1, v / maxAbs));
      if (t >= 0) return 'rgb(' + Math.round(247 - t * 45) + ',' + Math.round(247 - t * 160) + ',' + Math.round(250 - t * 140) + ')';
      const u = -t;
      return 'rgb(' + Math.round(247 - u * 170) + ',' + Math.round(247 - u * 130) + ',' + Math.round(250 - u * 60) + ')';
    };
    let s = '';
    samples.forEach((sm, i) => {
      s += T(padL + i * cellW + cellW / 2, padT - 12, sm,
        { anchor: 'start', size: 8.5, fill: '#5b6472', rotate: -45 });
    });
    terms.forEach((term, r) => {
      s += T(padL - 8, padT + r * cellH + cellH / 2 + 3.5, shortTerm(term),
        { anchor: 'end', size: 9.5, fill: '#3c4657' });
      samples.forEach((sm, i) => {
        s += '<rect x="' + (padL + i * cellW) + '" y="' + (padT + r * cellH) + '" width="' + (cellW - 2)
          + '" height="' + (cellH - 2) + '" rx="2" fill="' + color(ss.z[r][i]) + '"></rect>';
      });
    });
    // 分组泳道
    samples.forEach((sm, i) => {
      const g = model.groups[sm] || 'NA';
      const gi = Math.max(0, model.levels.indexOf(g));
      s += '<rect x="' + (padL + i * cellW) + '" y="' + (padT - 8) + '" width="' + (cellW - 2)
        + '" height="4" fill="' + PAL[gi % PAL.length] + '"></rect>';
    });
    s += T(12, 18, o.title || 'ssGSEA：样本 × 通路评分（z 分数）', { size: 11.5, weight: 600, fill: '#2b3444' })
      + T(12, 34, '每列一个样本，颜色为该通路跨样本 z 分数；顶部色条为分组。', { size: 9.5, fill: '#8b94a5' });
    // 色标
    for (let i = 0; i <= 20; i++) {
      const v = -maxAbs + 2 * maxAbs * i / 20;
      s += '<rect x="' + (padL + i * 5) + '" y="' + (H - 30) + '" width="5" height="8" fill="' + color(v) + '"></rect>';
    }
    s += T(padL, H - 14, '低', { size: 9, fill: '#8b94a5' })
      + T(padL + 100, H - 14, '高', { anchor: 'end', size: 9, fill: '#8b94a5' });
    s += legend(model.levels.map((g, i) => ({ label: g, color: PAL[i % PAL.length] })), padL + 130, H - 34, 3);
    return svgWrap(W, H, s);
  }

  /** GSEA：加权 KS 统计量 + 基因标签置换。 */
  function gsea(de, sets, o) {
    o = o || {};
    const perms = o.perms == null ? 200 : o.perms;
    const rankBy = o.rankBy || 'log2FC';
    const rows = de.rows.slice().sort((a, b) => {
      const va = rankBy === 'p' ? -Math.log10(Math.max(a.p, 1e-300)) * Math.sign(a.log2FC) : a.log2FC;
      const vb = rankBy === 'p' ? -Math.log10(Math.max(b.p, 1e-300)) * Math.sign(b.log2FC) : b.log2FC;
      return vb - va;
    });
    const genes = rows.map((r) => r.gene);
    const N = genes.length;
    const r = rng(o.seed == null ? 7 : o.seed);

    const terms = Object.keys(sets).map((term) => {
      const set = new Set(sets[term].filter((g) => genes.indexOf(g) >= 0));
      const hits = [];
      genes.forEach((g, i) => { if (set.has(g)) hits.push(i); });
      if (hits.length < 5) return null;
      // 加权 KS：权重 |r_j|^p，p=1
      const w = hits.map((i) => Math.abs(rows[i].log2FC) + 0.2);
      const sumW = sum(w);
      const esCurve = new Array(N);
      let run = 0, j = 0;
      const hitMap = {};
      hits.forEach((i, k) => { hitMap[i] = w[k]; });
      for (let i = 0; i < N; i++) {
        if (hitMap[i] != null) run += hitMap[i] / sumW;
        else run -= 1 / (N - hits.length);
        esCurve[i] = run;
      }
      const es = Math.max.apply(null, esCurve);
      const esAbs = Math.abs(esCurve.reduce((a, b) => (Math.abs(b) > Math.abs(a) ? b : a), 0));
      const peakIdx = esCurve.indexOf(esAbs);
      return { term, size: hits.length, es: esAbs, curve: esCurve, peak: peakIdx, hits };
    }).filter(Boolean);

    // 置换：打乱基因标签后重算 ES（只保留每个基因集的最大绝对偏差）
    // 零分布必须用与观测相同的权重（|log2FC|），只随机化「哪些位置算命中」；
    // 若零分布用均匀权重，观测 ES 会系统性偏大，NES 虚高到 5–6。
    const wAll = rows.map((x) => Math.abs(x.log2FC) + 0.2);
    const nullDist = terms.map(() => []);
    for (let p = 0; p < perms; p++) {
      terms.forEach((T, ti) => {
        const k = T.size;
        // 随机挑 k 个位置当命中
        const pos = new Set();
        while (pos.size < k) pos.add(Math.floor(r() * N));
        const hitW = sum(Array.from(pos).map((i) => wAll[i]));
        const missW = sum(wAll) - hitW;
        let run = 0, best = 0;
        for (let i = 0; i < N; i++) {
          if (pos.has(i)) run += wAll[i] / (hitW || 1);
          else run -= wAll[i] / (missW || 1);
          if (Math.abs(run) > Math.abs(best)) best = run;
        }
        nullDist[ti].push(Math.abs(best));
      });
    }
    terms.forEach((T, ti) => {
      const nulls = nullDist[ti];
      const mu = mean(nulls) || 1;
      T.nes = T.es / mu;
      const ge = nulls.filter((v) => v >= T.es).length;
      T.p = (ge + 1) / (perms + 1);
      T.padj = NaN;
    });
    const qs = bhFdr(terms.map((t) => t.p));
    terms.forEach((t, i) => { t.padj = qs[i]; });
    terms.sort((a, b) => b.nes - a.nes);
    return { terms, genes, perms, rankBy, contrast: de.contrast };
  }

  /** 通路显示名：去掉尾部英文（'细胞周期 Cell cycle' → '细胞周期'），图里省地方。 */
  function shortTerm(term) {
    const m = /^(.+?)\s+[A-Za-z][A-Za-z0-9\-\s()&\/]*$/.exec(String(term));
    const out = m ? m[1] : String(term);
    return out.length > 12 ? out.slice(0, 11) + '…' : out;
  }

  /* ---------------- SVG 基础设施 ---------------- */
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
  function legend(items, x, y, cols, gap) {
    cols = cols || 1; gap = gap || 112;
    return items.map((it, i) => {
      const cx = x + (i % cols) * gap, cy = y + Math.floor(i / cols) * 16;
      return '<rect x="' + cx + '" y="' + (cy - 8) + '" width="9" height="9" rx="2" fill="' + it.color + '"></rect>'
        + T(cx + 13, cy, it.label, { fill: '#5b6472', size: 10 });
    }).join('');
  }
  function fmtAxis(v) {
    if (!isFinite(v)) return '—';
    const a = Math.abs(v);
    if (a >= 1e4) return (v / 1e4).toFixed(1) + '万';
    if (a >= 100) return String(Math.round(v));
    return String(Math.round(v * 100) / 100);
  }
  function niceTicks(min, max, n) {
    n = n || 5;
    if (min === max) { min -= 1; max += 1; }
    const raw = (max - min) / n;
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const k = raw / mag;
    const step = (k >= 7.5 ? 10 : k >= 3.5 ? 5 : k >= 1.5 ? 2 : 1) * mag;
    const lo = Math.floor(min / step) * step, hi = Math.ceil(max / step) * step;
    const ticks = [];
    for (let v = lo; v <= hi + step / 2; v += step) ticks.push({ v, l: fmtAxis(v) });
    return { ticks, lo, hi };
  }

  /* ---------------- 图：火山图 ---------------- */
  function figVolcano(de, o) {
    o = o || {};
    const lfc = o.lfc == null ? 1 : o.lfc;
    const q = o.q == null ? 0.05 : o.q;
    const W = o.w || 660, H = o.h || 480;
    const pad = { l: 58, r: o.compact ? 20 : 104, t: 44, b: 54 };
    const x0 = pad.l, x1 = W - pad.r, y0 = H - pad.b, y1 = pad.t;
    const xs = de.rows.map((r) => r.log2FC);
    const ys = de.rows.map((r) => -Math.log10(Math.max(r.padj, 1e-300)));
    const tx = niceTicks(Math.min.apply(null, xs), Math.max.apply(null, xs), 5);
    const ty = niceTicks(0, Math.max.apply(null, ys), 4);
    let s = '';
    ty.ticks.forEach((t) => {
      const y = y0 - (t.v - 0) / (ty.hi || 1) * (y0 - y1);
      s += '<line x1="' + x0 + '" y1="' + y + '" x2="' + x1 + '" y2="' + y + '" stroke="#eef1f7"></line>'
        + T(x0 - 6, y + 3.5, t.l, { anchor: 'end', size: 9.5, fill: '#7b8496' });
    });
    tx.ticks.forEach((t) => {
      const x = x0 + (t.v - tx.lo) / (tx.hi - tx.lo || 1) * (x1 - x0);
      s += T(x, y0 + 14, t.l, { anchor: 'middle', size: 9.5, fill: '#7b8496' });
    });
    s += '<line x1="' + x0 + '" y1="' + y0 + '" x2="' + x1 + '" y2="' + y0 + '" stroke="#c9d0dd"></line>'
      + '<line x1="' + x0 + '" y1="' + y0 + '" x2="' + x0 + '" y2="' + y1 + '" stroke="#c9d0dd"></line>';
    // 阈值线
    [-lfc, lfc].forEach((v) => {
      const x = x0 + (v - tx.lo) / (tx.hi - tx.lo || 1) * (x1 - x0);
      s += '<line x1="' + x + '" y1="' + y1 + '" x2="' + x + '" y2="' + y0 + '" stroke="#c9d0dd" stroke-dasharray="4 3"></line>';
    });
    const yCut = -Math.log10(q);
    const yq = y0 - yCut / (ty.hi || 1) * (y0 - y1);
    s += '<line x1="' + x0 + '" y1="' + yq + '" x2="' + x1 + '" y2="' + yq + '" stroke="#c9d0dd" stroke-dasharray="4 3"></line>';

    const call = (r) => (r.padj <= q && Math.abs(r.log2FC) >= lfc
      ? (r.log2FC > 0 ? 'up' : 'down') : 'ns');
    const colors = { up: '#C44E52', down: '#4C72B0', ns: '#C9CFDA' };
    const counts = { up: 0, down: 0, ns: 0 };
    de.rows.forEach((r) => {
      const c = call(r);
      counts[c] += 1;
      const x = x0 + (r.log2FC - tx.lo) / (tx.hi - tx.lo || 1) * (x1 - x0);
      const y = y0 - (-Math.log10(Math.max(r.padj, 1e-300))) / (ty.hi || 1) * (y0 - y1);
      s += '<circle cx="' + x.toFixed(1) + '" cy="' + y.toFixed(1) + '" r="' + (c === 'ns' ? 2 : 2.8)
        + '" fill="' + colors[c] + '" fill-opacity="' + (c === 'ns' ? 0.45 : 0.8) + '"><title>'
        + esc(r.gene + '  log2FC=' + r.log2FC.toFixed(2) + '  padj=' + r.padj.toExponential(1)) + '</title></circle>';
    });
    // 标注最显著的几个基因（小图里不标，否则标签会糊成一片）
    de.rows.slice(0, o.compact ? 0 : 6).forEach((r) => {
      if (call(r) === 'ns') return;
      const x = x0 + (r.log2FC - tx.lo) / (tx.hi - tx.lo || 1) * (x1 - x0);
      const y = y0 - (-Math.log10(Math.max(r.padj, 1e-300))) / (ty.hi || 1) * (y0 - y1);
      s += T(x + 5, y - 4, r.gene, { size: 9, fill: '#2b3444' });
    });
    const compact = !!o.compact;
    s += T(12, 18, o.title || (de.contrast + '：火山图'), { size: compact ? 10 : 11.5, weight: 600, fill: '#2b3444' })
      + T(12, 34, compact ? ('|log2FC|≥' + lfc + '，padj≤' + q + '；上/下 ' + counts.up + '/' + counts.down)
        : ('阈值：|log2FC| ≥ ' + lfc + '，padj ≤ ' + q + '；上/下调 ' + counts.up + ' / ' + counts.down + ' 个'),
        { size: 9, fill: '#8b94a5' })
      + T((x0 + x1) / 2, y0 + 40, 'log2 倍数变化（' + de.alt + ' / ' + de.ref + '）',
        { anchor: 'middle', size: 10, fill: '#7b8496' })
      + T(14, (y0 + y1) / 2, '−log10(padj)', { anchor: 'middle', size: 10, fill: '#7b8496', rotate: -90 });
    if (!compact) {
      s += legend([{ label: '上调 ' + counts.up, color: colors.up },
        { label: '下调 ' + counts.down, color: colors.down },
        { label: '不显著 ' + counts.ns, color: colors.ns }], x1 + 10, y1 + 14, 1, 0);
    }
    return svgWrap(W, H, s);
  }

  function figVolcanoMulti(list, o) {
    o = o || {};
    const n = list.length;
    const cols = Math.min(2, n), rows = Math.ceil(n / cols);
    const pw = 300, ph = 250;
    const W = 16 + cols * pw + (cols - 1) * 12 + 16;
    const H = 40 + rows * (ph + 26) + 44;
    let s = T(12, 18, o.title || '多组火山图（每个非参照组各一张）',
      { size: 11.5, weight: 600, fill: '#2b3444' });
    list.forEach((de, i) => {
      const ox = 16 + (i % cols) * (pw + 12), oy = 40 + Math.floor(i / cols) * (ph + 26);
      // 嵌套 svg 用 x/y 定位；小图里关掉图例与基因名，改成共享图例
      s += figVolcano(de, { w: pw, h: ph, lfc: o.lfc, q: o.q, title: de.contrast, compact: true })
        .replace('<svg ', '<svg x="' + ox + '" y="' + oy + '" ');
    });
    s += legend([{ label: '上调', color: '#C44E52' }, { label: '下调', color: '#4C72B0' },
      { label: '不显著', color: '#C9CFDA' }], 24, H - 16, 3, 90);
    return svgWrap(W, H, s);
  }

  /* ---------------- 图：差异基因条形 ---------------- */
  function figDiffBar(list, o) {
    o = o || {};
    const lfc = o.lfc == null ? 1 : o.lfc;
    const q = o.q == null ? 0.05 : o.q;
    const rows = list.map((de) => {
      const sig = sigGenes(de, { lfc, q });
      return {
        label: de.contrast,
        up: sig.filter((r) => r.log2FC > 0).length,
        down: sig.filter((r) => r.log2FC < 0).length,
      };
    });
    const rowH = 46, W = 520, H = rows.length * rowH + 70;
    const maxV = Math.max.apply(null, rows.map((r) => r.up + r.down)) || 1;
    let s = T(12, 18, o.title || '差异基因数目（|log2FC| ≥ ' + lfc + '，padj ≤ ' + q + '）',
      { size: 11.5, weight: 600, fill: '#2b3444' });
    rows.forEach((r, i) => {
      const y = 44 + i * rowH;
      const wUp = r.up / maxV * 300, wDn = r.down / maxV * 300;
      s += T(140, y + 14, r.label, { anchor: 'end', size: 10, fill: '#3c4657' })
        + '<rect x="150" y="' + (y + 2) + '" width="' + wUp + '" height="16" fill="#C44E52"></rect>'
        + '<rect x="150" y="' + (y + 20) + '" width="' + wDn + '" height="16" fill="#4C72B0"></rect>'
        + T(154 + wUp, y + 14, String(r.up), { size: 9, fill: '#5b6472' })
        + T(154 + wDn, y + 32, String(r.down), { size: 9, fill: '#5b6472' });
    });
    s += legend([{ label: '上调', color: '#C44E52' }, { label: '下调', color: '#4C72B0' }], 150, H - 16, 2);
    return svgWrap(W, H, s);
  }

  /* ---------------- 图：差异气泡 ---------------- */
  function figDiffBubble(de, o) {
    o = o || {};
    const rows = de.rows.slice(0, o.top || 16).slice().reverse();
    const rowH = 22, W = 640, H = rows.length * rowH + 80;
    const padL = 150, padR = 70;
    const maxL = Math.max.apply(null, rows.map((r) => Math.abs(r.log2FC))) || 1;
    let s = T(12, 18, o.title || ('差异基因气泡图（Top ' + rows.length + '，按 padj 排序）'),
      { size: 11.5, weight: 600, fill: '#2b3444' });
    rows.forEach((r, i) => {
      const y = 46 + i * rowH;
      const x = padL + (r.log2FC + maxL) / (2 * maxL) * (W - padL - padR);
      const sig = r.padj <= (o.q || 0.05);
      s += T(padL - 8, y + 8, r.gene, { anchor: 'end', size: 9.5, fill: '#3c4657' })
        + '<circle cx="' + x + '" cy="' + (y + 5) + '" r="'
        + (3 + Math.min(8, -Math.log10(Math.max(r.padj, 1e-10)) / 2)) + '" fill="'
        + (r.log2FC > 0 ? '#C44E52' : '#4C72B0') + '" fill-opacity="' + (sig ? 0.85 : 0.35) + '"></circle>';
    });
    s += '<line x1="' + ((padL + W - padR) / 2) + '" y1="40" x2="' + ((padL + W - padR) / 2)
      + '" y2="' + (46 + rows.length * rowH) + '" stroke="#c9d0dd" stroke-dasharray="4 3"></line>'
      + T((padL + W - padR) / 2, H - 18, 'log2FC（点大小 = −log10 padj）', { anchor: 'middle', size: 9.5, fill: '#7b8496' });
    return svgWrap(W, H, s);
  }

  /* ---------------- 图：差异基因热图 ---------------- */
  function figHeatmap(model, de, o) {
    o = o || {};
    const lfc = o.lfc == null ? 1 : o.lfc;
    const q = o.q == null ? 0.05 : o.q;
    const top = (o.topGenes || 20);
    let rows = de.rows.filter((r) => r.padj <= q).slice(0, top);
    if (rows.length < 5) rows = de.rows.slice(0, Math.min(top, 12));
    const genes = rows.map((r) => r.gene);
    const gi = genes.map((g) => model.genes.indexOf(g));
    // 按样本相关性聚类
    const prof = model.samples.map((s, si) => gi.map((g) => model.mat[g][si]));
    const n = model.samples.length;
    const D = [];
    for (let i = 0; i < n; i++) {
      D.push(new Array(n).fill(0));
      for (let j = 0; j < i; j++) {
        const d = 1 - (pearson(prof[i], prof[j]) || 0);
        D[i][j] = d; D[j][i] = d;
      }
    }
    const order = clusterOrder(D);
    const cell = Math.max(12, Math.min(30, Math.floor(520 / n)));
    const rowH = Math.max(12, Math.min(18, Math.floor(400 / genes.length)));
    const padL = 110, padT = 100, padR = 120;
    const W = padL + n * cell + padR;
    const H = padT + genes.length * rowH + 60;
    let s = '';
    // 每行 z 分数
    const z = gi.map((g) => {
      const v = model.samples.map((sm, si) => model.mat[g][si]);
      const m = mean(v);
      const sd = Math.sqrt(variance(v)) || 1;
      return v.map((x) => (x - m) / sd);
    });
    // 顶部样本聚类树
    const leafY = padT - 26;
    function drawTop(node) {
      if (!node.a) return { x: padL + (order.indexOf(node.members[0]) + 0.5) * cell, y: leafY };
      const A = drawTop(node.a), B = drawTop(node.b);
      const y = leafY - 6 - (node.height / (node.rootHeight || 1)) * 34;
      s += '<path d="M' + A.x + ',' + A.y + ' L' + A.x + ',' + y + ' L' + B.x + ',' + y
        + ' L' + B.x + ',' + B.y + '" fill="none" stroke="#9aa4b5" stroke-width="1"></path>';
      return { x: (A.x + B.x) / 2, y };
    }
    const tree = upgma(D);
    const rootHeight = tree.height || 1;
    (function tag(node) { node.rootHeight = rootHeight; (node.children || []).forEach(tag); })(tree);
    if (n > 1) drawTop(tree);
    // 分组泳道
    order.forEach((oi, j) => {
      const g = model.groups[model.samples[oi]] || 'NA';
      const gi2 = Math.max(0, model.levels.indexOf(g));
      s += '<rect x="' + (padL + j * cell) + '" y="' + (padT - 10) + '" width="' + (cell - 1)
        + '" height="5" fill="' + PAL[gi2 % PAL.length] + '"></rect>';
    });
    genes.forEach((g, r) => {
      s += T(padL - 8, padT + r * rowH + rowH / 2 + 3.5, g, { anchor: 'end', size: 9, fill: '#3c4657' });
      order.forEach((oi, j) => {
        const t = Math.max(-2.5, Math.min(2.5, z[r][oi]));
        const col = t >= 0
          ? 'rgb(' + Math.round(250 - t * 60) + ',' + Math.round(250 - t * 190) + ',' + Math.round(250 - t * 160) + ')'
          : 'rgb(' + Math.round(250 + t * 60) + ',' + Math.round(250 + t * 45) + ',' + Math.round(250 - t * 30) + ')';
        s += '<rect x="' + (padL + j * cell) + '" y="' + (padT + r * rowH) + '" width="' + (cell - 1)
          + '" height="' + (rowH - 1) + '" fill="' + col + '"></rect>';
      });
    });
    order.forEach((oi, j) => {
      if (n <= 24 || j % Math.ceil(n / 16) === 0) {
        s += T(padL + j * cell + cell / 2, padT + genes.length * rowH + 10, model.samples[oi],
          { anchor: 'end', size: 8, fill: '#8b94a5', rotate: -45 });
      }
    });
    s += T(12, 18, o.title || '差异基因热图（行 z 分数，样本按相关聚类）', { size: 11.5, weight: 600, fill: '#2b3444' });
    for (let i = 0; i <= 20; i++) {
      const t = -2.5 + 5 * i / 20;
      const col = t >= 0
        ? 'rgb(' + Math.round(250 - t * 60) + ',' + Math.round(250 - t * 190) + ',' + Math.round(250 - t * 160) + ')'
        : 'rgb(' + Math.round(250 + t * 60) + ',' + Math.round(250 + t * 45) + ',' + Math.round(250 - t * 30) + ')';
      s += '<rect x="' + (padL + i * 5) + '" y="' + (H - 34) + '" width="5" height="8" fill="' + col + '"></rect>';
    }
    s += T(padL, H - 18, '−2.5', { size: 8.5, fill: '#8b94a5' })
      + T(padL + 100, H - 18, '+2.5', { size: 8.5, fill: '#8b94a5' });
    s += legend(model.levels.map((g, i) => ({ label: g, color: PAL[i % PAL.length] })), padL + 120, H - 38, 3);
    return svgWrap(W, H, s);
  }

  /* ---------------- 聚类（平均连接，按相关距离） ---------------- */
  function upgma(D) {
    const n = D.length;
    let clusters = D.map((_, i) => ({ members: [i], height: 0, id: i }));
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
      const merged = { members: A.members.concat(B.members), height: bd, a: A, b: B };
      clusters = clusters.filter((c, i) => i !== bi && i !== bj);
      clusters.push(merged);
    }
    return clusters[0];
  }
  function clusterOrder(D) {
    const root = upgma(D);
    const out = [];
    (function walk(node) {
      if (!node.a) { out.push(node.members[0]); return; }
      walk(node.a); walk(node.b);
    })(root);
    return out;
  }

  /* ---------------- 图：富集气泡 ---------------- */
  function figEnrichBubble(en, o) {
    o = o || {};
    const rows = en.rows.slice(0, o.top || 12).slice().reverse();
    if (!rows.length) return svgWrap(560, 140, T(24, 66, '没有显著富集的通路：放宽差异基因阈值', { size: 12, fill: '#8b94a5' }));
    const rowH = 26, W = 700, H = rows.length * rowH + 96;
    const padL = 240, padR = 90;
    const maxR = Math.max.apply(null, rows.map((r) => r.count)) || 1;
    const maxL = Math.max.apply(null, rows.map((r) => -Math.log10(Math.max(r.padj, 1e-10))));
    let s = T(12, 18, o.title || ('富集气泡图（' + en.contrast + '）'), { size: 11.5, weight: 600, fill: '#2b3444' })
      + T(12, 34, '前景基因 ' + en.n + ' 个 / 背景 ' + en.N + ' 个；点大小 = 命中基因数，颜色 = −log10 padj。',
        { size: 9.5, fill: '#8b94a5' });
    rows.forEach((r, i) => {
      const y = 56 + i * rowH;
      const t = -Math.log10(Math.max(r.padj, 1e-10)) / (maxL || 1);
      const col = 'rgb(' + Math.round(240 - t * 120) + ',' + Math.round(240 - t * 180) + ',' + Math.round(240 - t * 160) + ')';
      s += T(padL - 8, y + 6, shortTerm(r.term), { anchor: 'end', size: 9.5, fill: '#3c4657' })
        + '<circle cx="' + (padL + r.geneRatio / Math.max.apply(null, rows.map((x) => x.geneRatio)) * (W - padL - padR))
        + '" cy="' + y + '" r="' + (4 + r.count / maxR * 9) + '" fill="' + col + '" stroke="#c9d0dd"></circle>';
    });
    s += T(padL, H - 26, 'GeneRatio（命中 / 前景）', { size: 9.5, fill: '#7b8496' });
    return svgWrap(W, H, s);
  }

  /* ---------------- 图：富集圈图 ---------------- */
  function figEnrichCircle(en, o) {
    o = o || {};
    const rows = en.rows.slice(0, o.top || 8);
    if (!rows.length) return svgWrap(520, 140, T(24, 66, '没有可画的富集结果', { size: 12, fill: '#8b94a5' }));
    const W = 620, H = 580, cx = W / 2, cy = H / 2 + 6;
    const R1 = 205, R2 = 172, R3 = 120;
    const total = sum(rows.map((r) => Math.max(r.count, 1)));
    let s = T(12, 18, o.title || '富集圈图：外圈为通路，内圈为基因，连线表示归属',
      { size: 11.5, weight: 600, fill: '#2b3444' });
    let acc = -Math.PI / 2;
    const genePos = {};
    rows.forEach((r, i) => {
      const span = Math.max(r.count, 1) / total * Math.PI * 2;
      const a0 = acc, a1 = acc + span * 0.86;
      acc += span;
      const col = PAL[i % PAL.length];
      const large = (a1 - a0) > Math.PI ? 1 : 0;
      s += '<path d="M' + (cx + Math.cos(a0) * R1) + ',' + (cy + Math.sin(a0) * R1)
        + ' A' + R1 + ',' + R1 + ' 0 ' + large + ' 1 ' + (cx + Math.cos(a1) * R1) + ',' + (cy + Math.sin(a1) * R1)
        + '" fill="none" stroke="' + col + '" stroke-width="16" stroke-opacity="0.75"></path>';
      // 通路名沿径向摆放
      const am = (a0 + a1) / 2;
      const lx = cx + Math.cos(am) * (R1 + 16), ly = cy + Math.sin(am) * (R1 + 16);
      s += T(lx, ly, shortTerm(r.term), {
        size: 9, fill: '#3c4657',
        anchor: Math.cos(am) > 0.15 ? 'start' : Math.cos(am) < -0.15 ? 'end' : 'middle',
      }).replace('<text', '<text stroke="#fff" stroke-width="3" paint-order="stroke"');
      // 基因点
      r.genes.slice(0, 12).forEach((g, k) => {
        const a = a0 + (a1 - a0) * ((k + 0.5) / Math.min(r.genes.length, 12));
        const gx = cx + Math.cos(a) * R3, gy = cy + Math.sin(a) * R3;
        genePos[g + '|' + i] = { x: gx, y: gy, a, col };
        s += '<circle cx="' + gx + '" cy="' + gy + '" r="3" fill="' + col + '"></circle>'
          + '<path d="M' + gx + ',' + gy + ' L' + (cx + Math.cos(a) * R2) + ',' + (cy + Math.sin(a) * R2)
          + '" stroke="' + col + '" stroke-opacity="0.35" stroke-width="1"></path>';
      });
    });
    // 中心统计
    s += '<circle cx="' + cx + '" cy="' + cy + '" r="86" fill="#fbfcfe" stroke="#e6e9f0"></circle>'
      + T(cx, cy - 6, String(rows.length), { anchor: 'middle', size: 24, weight: 700, fill: '#2b3444' })
      + T(cx, cy + 14, '条通路', { anchor: 'middle', size: 10, fill: '#6b7484' })
      + T(cx, cy + 32, '前景 ' + en.n + ' 个基因', { anchor: 'middle', size: 9, fill: '#8b94a5' });
    return svgWrap(W, H, s);
  }

  /* ---------------- 图：富集网络 ---------------- */
  function figEnrichNetwork(en, o) {
    o = o || {};
    const rows = en.rows.slice(0, o.top || 6);
    if (!rows.length) return svgWrap(520, 140, T(24, 66, '没有可画的富集结果', { size: 12, fill: '#8b94a5' }));
    // 节点：左侧通路、右侧基因（按出现次数排序去重）
    const geneCount = {};
    rows.forEach((r) => r.genes.forEach((g) => { geneCount[g] = (geneCount[g] || 0) + 1; }));
    const genes = Object.keys(geneCount).sort((a, b) => geneCount[b] - geneCount[a]).slice(0, 26);
    const W = 680, H = Math.max(360, Math.max(rows.length, genes.length) * 26 + 80);
    const xTerm = 170, xGene = W - 170;
    let s = T(12, 18, o.title || '富集网络图：通路—基因二部图', { size: 11.5, weight: 600, fill: '#2b3444' });
    const termY = {}, geneY = {};
    rows.forEach((r, i) => {
      const y = 50 + (H - 90) * (rows.length === 1 ? 0.5 : i / (rows.length - 1));
      termY[r.term] = y;
    });
    genes.forEach((g, i) => {
      geneY[g] = 40 + (H - 80) * (genes.length === 1 ? 0.5 : i / (genes.length - 1));
    });
    rows.forEach((r, i) => {
      const col = PAL[i % PAL.length];
      r.genes.forEach((g) => {
        if (geneY[g] == null) return;
        s += '<path d="M' + (xTerm + 34) + ',' + termY[r.term] + ' C' + ((xTerm + xGene) / 2) + ','
          + termY[r.term] + ' ' + ((xTerm + xGene) / 2) + ',' + geneY[g] + ' ' + (xGene - 10) + ',' + geneY[g]
          + '" fill="none" stroke="' + col + '" stroke-opacity="0.28" stroke-width="1"></path>';
      });
    });
    rows.forEach((r, i) => {
      const y = termY[r.term];
      s += '<circle cx="' + xTerm + '" cy="' + y + '" r="' + (10 + r.count / 4) + '" fill="' + PAL[i % PAL.length]
        + '" fill-opacity="0.85"></circle>'
        + T(xTerm - 16, y + 3.5, shortTerm(r.term), { anchor: 'end', size: 9, fill: '#3c4657' });
    });
    genes.forEach((g) => {
      s += '<circle cx="' + xGene + '" cy="' + geneY[g] + '" r="' + (3 + geneCount[g]) + '" fill="#7b8496"></circle>'
        + T(xGene + 12, geneY[g] + 3, g, { size: 8.5, fill: '#5b6472' });
    });
    return svgWrap(W, H, s);
  }

  /* ---------------- 图：富集和弦 ---------------- */
  function figEnrichChord(en, o) {
    o = o || {};
    const rows = en.rows.slice(0, o.top || 6);
    if (!rows.length) return svgWrap(520, 140, T(24, 66, '没有可画的富集结果', { size: 12, fill: '#8b94a5' }));
    // 按通路配额取基因：若只按出现顺序取前 16 个，后几条通路会一条连线都没有
    const per = Math.max(2, Math.ceil(16 / rows.length));
    const geneUse = [];
    rows.forEach((r) => {
      r.genes.slice(0, per).forEach((g) => {
        if (geneUse.indexOf(g) < 0 && geneUse.length < 16) geneUse.push(g);
      });
    });
    const W = 780, H = 520, cxL = 266, cxR = W - 266, cy = H / 2 + 6, R = 150;
    let s = T(12, 18, o.title || '富集和弦图：通路与基因的归属关系', { size: 11.5, weight: 600, fill: '#2b3444' })
      + T(12, 34, '左：通路（弧长按命中基因数）；右：基因（前 ' + geneUse.length + ' 个）；色带为归属。',
        { size: 9.5, fill: '#8b94a5' });

    // 左半圆排通路（90° → 270°），右半圆排基因（−90° → 90°）：标签朝外，不互相压
    const termArc = {};
    let a = Math.PI / 2 + 0.06;
    const gap = 0.05;
    const totalCount = Math.max(sum(rows.map((r) => r.count)), 1);
    // 基因从顶部往下排，通路也倒序排（第一个通路落到顶部），两侧走向一致，色带才不会交叉成 X
    const drawOrder = rows.map((r, i) => i).reverse();
    drawOrder.forEach((i) => {
      const r = rows[i];
      const span = Math.max(0.18, r.count / totalCount * Math.PI - gap);
      termArc[r.term] = { a0: a, a1: a + span, col: PAL[i % PAL.length] };
      const large = span > Math.PI ? 1 : 0;
      s += '<path d="M' + (cxL + Math.cos(a) * R).toFixed(1) + ',' + (cy + Math.sin(a) * R).toFixed(1)
        + ' A' + R + ',' + R + ' 0 ' + large + ' 1 ' + (cxL + Math.cos(a + span) * R).toFixed(1) + ','
        + (cy + Math.sin(a + span) * R).toFixed(1) + '" fill="none" stroke="' + termArc[r.term].col
        + '" stroke-width="14" stroke-opacity="0.85"></path>';
      const am = a + span / 2;
      const lx = cxL + Math.cos(am) * (R + 18), ly = cy + Math.sin(am) * (R + 18);
      s += T(lx, ly + 3, shortTerm(r.term), {
        anchor: Math.cos(am) < -0.1 ? 'end' : 'middle', size: 9.5, fill: '#3c4657',
      }).replace('<text', '<text stroke="#fff" stroke-width="3" paint-order="stroke"');
      a += span + gap;
    });

    const geneArc = {};
    let b = -Math.PI / 2 + 0.05;
    const gGap = 0.02;
    const gSpan = (Math.PI - 0.1) / geneUse.length - gGap;
    geneUse.forEach((g) => {
      geneArc[g] = { a0: b, a1: b + gSpan };
      s += '<path d="M' + (cxR + Math.cos(b) * R).toFixed(1) + ',' + (cy + Math.sin(b) * R).toFixed(1)
        + ' A' + R + ',' + R + ' 0 0 1 ' + (cxR + Math.cos(b + gSpan) * R).toFixed(1) + ','
        + (cy + Math.sin(b + gSpan) * R).toFixed(1) + '" fill="none" stroke="#9aa4b5" stroke-width="7"></path>';
      const am = b + gSpan / 2;
      const lr = R + (geneUse.indexOf(g) % 2 === 0 ? 14 : 26);
      s += T(cxR + Math.cos(am) * lr, cy + Math.sin(am) * lr + 3, g,
        { anchor: 'start', size: 8.5, fill: '#5b6472' });
      b += gSpan + gGap;
    });

    // 色带：从通路弧上的「该基因对应的那一段」出发，避免所有线挤在弧中点
    rows.forEach((r) => {
      const arc = termArc[r.term];
      const n = Math.max(r.genes.length, 1);
      r.genes.forEach((g, k) => {
        if (!geneArc[g]) return;
        const at = arc.a0 + (arc.a1 - arc.a0) * (k + 0.5) / n;
        const x1 = cxL + Math.cos(at) * R, y1 = cy + Math.sin(at) * R;
        const bg = geneArc[g];
        const bt = (bg.a0 + bg.a1) / 2;
        const x2 = cxR + Math.cos(bt) * R, y2 = cy + Math.sin(bt) * R;
        s += '<path d="M' + x1.toFixed(1) + ',' + y1.toFixed(1) + ' C' + (x1 + 80) + ',' + y1.toFixed(1)
          + ' ' + (x2 - 80) + ',' + y2.toFixed(1) + ' ' + x2.toFixed(1) + ',' + y2.toFixed(1)
          + '" fill="none" stroke="' + arc.col + '" stroke-opacity="0.32" stroke-width="2"></path>';
      });
    });
    s += T(cxL, H - 12, '通路', { anchor: 'middle', size: 10, fill: '#7b8496' })
      + T(cxR, H - 12, '基因', { anchor: 'middle', size: 10, fill: '#7b8496' });
    return svgWrap(W, H, s);
  }

  /* ---------------- 图：相关性弦图 ---------------- */
  function figCorrChord(model, setA, setB, o) {
    o = o || {};
    const A = setA.filter((g) => model.genes.indexOf(g) >= 0).slice(0, 10);
    const B = setB.filter((g) => model.genes.indexOf(g) >= 0).slice(0, 10);
    if (A.length < 2 || B.length < 2) throw new Error('两个基因集在数据里各需至少 2 个基因');
    const W = 760, H = 460, cxL = 250, cxR = W - 250, cy = H / 2 + 10, R = 140;
    const pair = [];
    A.forEach((ga) => {
      B.forEach((gb) => {
        const x = model.samples.map((s, si) => model.mat[model.genes.indexOf(ga)][si]);
        const y = model.samples.map((s, si) => model.mat[model.genes.indexOf(gb)][si]);
        const r = pearson(x, y);
        if (isFinite(r)) pair.push({ a: ga, b: gb, r });
      });
    });
    let s = T(12, 18, o.title || '相关性弦图：两个基因集之间的相关结构', { size: 11.5, weight: 600, fill: '#2b3444' })
      + T(12, 34, '只画 |r| ≥ 0.6 的基因对；红线正相关、蓝线负相关，线宽 ∝ |r|。', { size: 9.5, fill: '#8b94a5' });
    const drawn = pair.filter((p) => Math.abs(p.r) >= 0.6).sort((x, y) => Math.abs(y.r) - Math.abs(x.r)).slice(0, 40);
    const angA = {}, angB = {};
    A.forEach((g, i) => { angA[g] = -Math.PI / 2 + Math.PI * (i + 0.5) / A.length; });
    B.forEach((g, i) => { angB[g] = -Math.PI / 2 + Math.PI * (i + 0.5) / B.length; });
    A.forEach((g) => {
      s += '<circle cx="' + (cxL + Math.cos(angA[g]) * R) + '" cy="' + (cy + Math.sin(angA[g]) * R)
        + '" r="4" fill="#C44E52"></circle>'
        + T(cxL + Math.cos(angA[g]) * (R + 12), cy + Math.sin(angA[g]) * (R + 12), g,
          { anchor: 'start', size: 9, fill: '#3c4657' });
    });
    B.forEach((g) => {
      s += '<circle cx="' + (cxR + Math.cos(angB[g]) * R) + '" cy="' + (cy + Math.sin(angB[g]) * R)
        + '" r="4" fill="#4C72B0"></circle>'
        + T(cxR + Math.cos(angB[g]) * (R + 12), cy + Math.sin(angB[g]) * (R + 12), g,
          { anchor: 'end', size: 9, fill: '#3c4657' });
    });
    drawn.forEach((p) => {
      const x1 = cxL + Math.cos(angA[p.a]) * R, y1 = cy + Math.sin(angA[p.a]) * R;
      const x2 = cxR + Math.cos(angB[p.b]) * R, y2 = cy + Math.sin(angB[p.b]) * R;
      s += '<path d="M' + x1 + ',' + y1 + ' C' + (x1 + 110) + ',' + y1 + ' ' + (x2 - 110) + ',' + y2 + ' ' + x2 + ',' + y2
        + '" fill="none" stroke="' + (p.r > 0 ? '#C44E52' : '#4C72B0') + '" stroke-opacity="0.35" stroke-width="'
        + (1 + Math.abs(p.r) * 3) + '"></path>';
    });
    s += T(12, H - 12, '左：' + A.length + ' 个集合 A 基因；右：' + B.length + ' 个集合 B 基因；共 '
      + drawn.length + ' 条相关边（|r| ≥ 0.6）', { size: 9.5, fill: '#8b94a5' });
    return { svg: svgWrap(W, H, s), pairs: drawn };
  }

  /* ---------------- GSEA 曲线 ---------------- */
  function figGsea(res, o) {
    o = o || {};
    const terms = res.terms.slice(0, o.top || 4);
    if (!terms.length) return svgWrap(560, 140, T(24, 66, '没有可画的 GSEA 结果', { size: 12, fill: '#8b94a5' }));
    const W = 640, H = 120 + terms.length * 100;
    const padL = 60, padR = 150;
    let s = T(12, 18, o.title || 'GSEA：通路在排序基因表上的富集轨迹', { size: 11.5, weight: 600, fill: '#2b3444' })
      + T(12, 34, '置换 ' + res.perms + ' 次；排序依据 ' + (res.rankBy === 'p' ? '−log10 p × 方向' : 'log2FC') + '。',
        { size: 9.5, fill: '#8b94a5' });
    terms.forEach((t, i) => {
      const top = 50 + i * 100;
      const y0 = top + 64, y1 = top + 10;
      const minV = Math.min.apply(null, t.curve), maxV = Math.max.apply(null, t.curve);
      const Y = (v) => y0 - (v - minV) / ((maxV - minV) || 1) * (y0 - y1);
      s += '<line x1="' + padL + '" y1="' + (y0 - (0 - minV) / ((maxV - minV) || 1) * (y0 - y1))
        + '" x2="' + (W - padR) + '" y2="' + (y0 - (0 - minV) / ((maxV - minV) || 1) * (y0 - y1))
        + '" stroke="#eef1f7"></line>';
      let d = '';
      const N = t.curve.length;
      t.curve.forEach((v, k) => {
        const x = padL + k / (N - 1) * (W - padR - padL);
        d += (k ? ' L' : 'M') + x.toFixed(1) + ',' + Y(v).toFixed(1);
      });
      s += '<path d="' + d + '" fill="none" stroke="' + PAL[i % PAL.length] + '" stroke-width="1.6"></path>'
        + '<line x1="' + padL + '" y1="' + y0 + '" x2="' + (W - padR) + '" y2="' + y0 + '" stroke="#c9d0dd"></line>'
        + T(12, top + 16, shortTerm(t.term), { size: 9.5, weight: 600, fill: '#3c4657' })
        + T(W - padR + 8, top + 26, 'NES ' + t.nes.toFixed(2), { size: 9.5, fill: '#5b6472' })
        + T(W - padR + 8, top + 40, 'p ' + (t.p < 0.001 ? '<0.001' : t.p.toFixed(3)), { size: 9.5, fill: '#7b8496' })
        + T(W - padR + 8, top + 54, 'padj ' + (t.padj < 0.001 ? '<0.001' : t.padj.toFixed(3)), { size: 9.5, fill: '#7b8496' });
    });
    s += T((padL + W - padR) / 2, H - 10, '基因排序（左：上调 → 右：下调）', { anchor: 'middle', size: 9.5, fill: '#7b8496' });
    return svgWrap(W, H, s);
  }

  /* ---------------- 示例数据 ---------------- */
  function demoExpr() {
    const r = rng(20261123);
    const groups = ['Control', 'TreatA', 'TreatB'];
    const samples = [];
    groups.forEach((g) => { for (let i = 1; i <= 8; i++) samples.push(g + i); });
    const genes = [];
    Object.keys(PATHWAYS).forEach((t) => PATHWAYS[t].forEach((g) => {
      if (genes.indexOf(g) < 0) genes.push(g);
    }));
    const filler = 470;
    for (let i = 0; i < filler; i++) genes.push('GENE' + String(i + 1).padStart(4, '0'));

    // 组效应：TreatA 上调细胞周期/氧化磷酸化，下调细胞因子与抗原加工
    const upA = new Set([].concat(PATHWAYS['细胞周期 Cell cycle'], PATHWAYS['氧化磷酸化 Oxidative phosphorylation']));
    const dnA = new Set([].concat(PATHWAYS['细胞因子信号 Cytokine signaling'], PATHWAYS['抗原加工 Antigen processing']));
    const upB = new Set([].concat(PATHWAYS['补体与凝血 Complement & coagulation'], PATHWAYS['黏着斑 Focal adhesion']));

    const rows = [['Gene'].concat(samples).join('\t')];
    genes.forEach((g) => {
      const base = 6 + r() * 2;
      const vals = samples.map((s) => {
        const grp = s.replace(/\d+$/, '');
        let mu = base;
        if (grp === 'TreatA') {
          if (upA.has(g)) mu += 1.5;
          if (dnA.has(g)) mu -= 1.4;
        } else if (grp === 'TreatB') {
          if (upB.has(g)) mu += 1.6;
          if (dnA.has(g)) mu -= 0.7;
        }
        if (r() < 0.04) mu -= 2.2;          // 偶发低表达
        return Math.max(0, mu + gauss(r) * 0.55).toFixed(2);
      });
      rows.push([g].concat(vals).join('\t'));
    });
    return rows.join('\n');
  }

  const API = {
    PAL, PATHWAYS,
    parseExpr, deriveGroups, groupLevels,
    diff, sigGenes, diffMulti, enrichment, hypergeom, bhFdr, tTwoSided,
    ssgsea, gsea, clusterOrder, upgma, median, quantile, pearson,
    figVolcano, figVolcanoMulti, figDiffBar, figDiffBubble, figHeatmap,
    figSsGsea, figGsea, figEnrichBubble, figEnrichCircle, figEnrichNetwork,
    figEnrichChord, figCorrChord, svgWrap, T, legend, niceTicks, fmtAxis,
    demoExpr,
  };
  root.TREngine = API;
  if (typeof module !== 'undefined' && module.exports) module.exports = API;
})(typeof globalThis !== 'undefined' ? globalThis : this);
