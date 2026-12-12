/* 肿瘤生信 · 计算与绘图内核（不碰 DOM）
 *
 * 与微生物模块同一套思路：能在浏览器里算的就在前端算，产物可下载；
 * 算不了的（NMF 突变特征、克隆演化、CNV、融合、新抗原）明确标「需后端」。
 *
 * 输入：MAF / 长表（每行一个突变）。列名做同义词归一，
 * 兼容 cBioPortal MAF、maftools 导出与常见中文表头：
 *   Tumor_Sample_Barcode | sample | 样本
 *   Hugo_Symbol | gene | 基因
 *   Variant_Classification | Mutation_Type | 突变类型
 *   HGVSp_Short | Protein_Change | 蛋白突变（用于棒棒糖图的氨基酸位置）
 *   Reference_Allele / Tumor_Seq_Allele2（用于 6 类碱基替换谱）
 *   group | subtype | 分组（可选；没有就从样本名前缀推）
 *
 * 术语边界
 * --------
 * TMB 默认按 30 Mb（WES 近似）折算，面板测序要自己改面板大小；
 * 共突变/互斥用 Fisher 精确检验（单侧取小×2），不做 MutComFocal 那套背景校正；
 * 6 类替换谱不是 96 通道 signature —— 后者需要三核苷酸上下文与 NMF，属后端。
 */
'use strict';

(function (root) {
  const CLS = ['Missense', 'Nonsense', 'Frameshift', 'Splice', 'In-frame', 'Silent', 'Other'];
  const CLS_CN = {
    Missense: '错义', Nonsense: '无义', Frameshift: '移码', Splice: '剪接',
    'In-frame': '整码', Silent: '同义', Other: '其他',
  };
  const CLS_COLOR = {
    Missense: '#4C72B0', Nonsense: '#C44E52', Frameshift: '#DD8452', Splice: '#8172B3',
    'In-frame': '#55A868', Silent: '#C3CAD5', Other: '#937860',
  };
  const PAL = ['#4C72B0', '#DD8452', '#55A868', '#C44E52', '#8172B3', '#937860',
    '#DA8BC3', '#7F7F7F', '#64B5CD', '#B07AA1'];
  const SUBS = ['C>A', 'C>G', 'C>T', 'T>A', 'T>C', 'T>G'];
  const SUB_COLOR = {
    'C>A': '#03BCEE', 'C>G': '#010101', 'C>T': '#E4312B', 'T>A': '#CECECE',
    'T>C': '#4ABE5A', 'T>G': '#EEC6C8',
  };
  const FONT = "'PingFang SC','Microsoft YaHei','Noto Sans CJK SC',sans-serif";

  /* ---------------- 基础工具 ---------------- */
  const sum = (a) => { let s = 0; for (let i = 0; i < a.length; i++) s += a[i]; return s; };
  const mean = (a) => (a.length ? sum(a) / a.length : 0);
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

  /** Fisher 精确检验（2×2），返回双侧 p 与单侧富集 p。 */
  function fisher(a, b, c, d) {
    const n = a + b + c + d;
    const r1 = a + b, r2 = c + d, c1 = a + c;
    const logp = (x) => lchoose(r1, x) + lchoose(r2, c1 - x) - lchoose(n, c1);
    const lo = Math.max(0, c1 - r2), hi = Math.min(r1, c1);
    const p0 = logp(a);
    let two = 0, up = 0;
    for (let x = lo; x <= hi; x++) {
      const p = logp(x);
      if (p <= p0 + 1e-9) two += Math.exp(p);
      if (x >= a) up += Math.exp(p);
    }
    return { pTwo: Math.min(1, two), pUp: Math.min(1, up) };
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
  const normKey = (s) => String(s).toLowerCase().replace(/[\s_\-.]/g, '');

  const ALIAS = {
    sample: ['tumorsamplebarcode', 'sampleid', 'sample', 'samplename', 'tumorsample', '样本', '样本id', '样本名'],
    gene: ['hugosymbol', 'gene', 'genename', 'symbol', '基因', '基因名'],
    cls: ['variantclassification', 'mutationtype', 'varianttypeannotation', 'class', '突变类型', '突变类别'],
    protein: ['hgvspshort', 'proteinchange', 'aminoacidchange', 'protein', '氨基酸变化', '蛋白突变'],
    pos: ['startposition', 'position', 'pos', '位置', '起始位置'],
    chrom: ['chromosome', 'chrom', 'chr', '染色体'],
    ref: ['referenceallele', 'ref', '参考碱基'],
    alt: ['tumorseqallele2', 'alt', 'alternateallele', '变异碱基', '突变碱基'],
    group: ['group', 'subtype', 'cohort', 'category', '分组', '亚型', '队列'],
    vtype: ['varianttype', 'type', '突变形式'],
  };

  function pickColumn(header, field) {
    const aliases = ALIAS[field];
    const norm = header.map(normKey);
    for (let i = 0; i < aliases.length; i++) {
      const idx = norm.indexOf(normKey(aliases[i]));
      if (idx >= 0) return idx;
    }
    return -1;
  }

  function classify(raw) {
    const s = String(raw || '').toLowerCase();
    if (/missense|错义/.test(s)) return 'Missense';
    if (/nonsense|stop_gained|无义/.test(s)) return 'Nonsense';
    if (/frame_shift|frameshift|移码/.test(s)) return 'Frameshift';
    if (/splice|剪接/.test(s)) return 'Splice';
    if (/in_frame|inframe|整码/.test(s)) return 'In-frame';
    if (/silent|synonymous|同义/.test(s)) return 'Silent';
    return 'Other';
  }

  /** 从 HGVSp（p.V600E）或蛋白列里取氨基酸位置。 */
  function proteinPos(protein, fallback) {
    const m = /[A-Za-z]{3}(\d+)|p\.[A-Za-z*]+(\d+)|^(\d+)$/.exec(String(protein || ''));
    if (m) {
      const v = parseInt(m[1] || m[2] || m[3], 10);
      if (isFinite(v)) return v;
    }
    const f = parseFloat(String(fallback || '').replace(/[^\d.]/g, ''));
    return isFinite(f) ? f : NaN;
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

  /**
   * 解析 MAF。返回记录级模型 + 预聚合。
   */
  function parseMaf(text) {
    const lines = splitLines(text);
    if (lines.length < 2) throw new Error('MAF 至少需要表头 + 1 行突变记录');
    const d = sniff(lines[0]);
    const header = lines[0].split(d).map(unquote);
    const idx = {
      sample: pickColumn(header, 'sample'),
      gene: pickColumn(header, 'gene'),
      cls: pickColumn(header, 'cls'),
      protein: pickColumn(header, 'protein'),
      pos: pickColumn(header, 'pos'),
      chrom: pickColumn(header, 'chrom'),
      ref: pickColumn(header, 'ref'),
      alt: pickColumn(header, 'alt'),
      group: pickColumn(header, 'group'),
    };
    if (idx.sample < 0) throw new Error('找不到样本列（Tumor_Sample_Barcode / Sample / 样本）');
    if (idx.gene < 0) throw new Error('找不到基因列（Hugo_Symbol / Gene / 基因）');

    const records = [];
    const groupCol = {};
    lines.slice(1).forEach((line) => {
      const c = line.split(d).map(unquote);
      const sample = String(c[idx.sample] || '').trim();
      const gene = String(c[idx.gene] || '').trim().toUpperCase();
      if (!sample || !gene) return;
      const rawCls = idx.cls >= 0 ? c[idx.cls] : '';
      const protein = idx.protein >= 0 ? c[idx.protein] : '';
      const pos = proteinPos(protein, idx.pos >= 0 ? c[idx.pos] : '');
      const ref = idx.ref >= 0 ? String(c[idx.ref] || '').toUpperCase() : '';
      const alt = idx.alt >= 0 ? String(c[idx.alt] || '').toUpperCase() : '';
      if (idx.group >= 0 && c[idx.group]) groupCol[sample] = String(c[idx.group]).trim();
      records.push({
        sample, gene, cls: classify(rawCls), rawCls: rawCls || '',
        protein: protein || '', pos, ref, alt,
        chrom: idx.chrom >= 0 ? c[idx.chrom] : '',
      });
    });
    if (!records.length) throw new Error('没有解析到有效突变行（样本或基因列有空值？）');

    const samples = [];
    const genes = [];
    records.forEach((r) => {
      if (samples.indexOf(r.sample) < 0) samples.push(r.sample);
      if (genes.indexOf(r.gene) < 0) genes.push(r.gene);
    });
    const derived = deriveGroups(samples);
    const groups = {}, levels = [];
    samples.forEach((s) => {
      const g = groupCol[s] || derived.groups[s];
      groups[s] = g;
      if (levels.indexOf(g) < 0) levels.push(g);
    });

    const model = {
      records, samples, genes, groups, levels,
      columns: {
        sample: idx.sample >= 0 ? header[idx.sample] : '—',
        gene: idx.gene >= 0 ? header[idx.gene] : '—',
        cls: idx.cls >= 0 ? header[idx.cls] : '—',
        protein: idx.protein >= 0 ? header[idx.protein] : '—',
        group: idx.group >= 0 ? header[idx.group] : '—',
      },
      nS: samples.length, nG: genes.length, nMutations: records.length,
      hasProtein: records.some((r) => isFinite(r.pos) && r.pos > 1),
      hasSubs: records.some((r) => /^[ACGT]$/.test(r.ref) && /^[ACGT]$/.test(r.alt) && r.ref !== r.alt),
      indexed: indexRecords(records),
      source: '',
    };
    model.stats = summarize(model);
    return model;
  }

  function indexRecords(records) {
    const map = {};   // gene|sample -> {n, cls:{}, list}
    records.forEach((r) => {
      const k = r.gene + '|' + r.sample;
      if (!map[k]) map[k] = { n: 0, cls: {}, list: [] };
      map[k].n += 1;
      map[k].cls[r.cls] = (map[k].cls[r.cls] || 0) + 1;
      map[k].list.push(r);
    });
    return map;
  }

  function summarize(model) {
    const perSample = {}, perGene = {}, clsTotal = {};
    model.records.forEach((r) => {
      perSample[r.sample] = (perSample[r.sample] || 0) + 1;
      perGene[r.gene] = (perGene[r.gene] || 0) + 1;
      clsTotal[r.cls] = (clsTotal[r.cls] || 0) + 1;
    });
    const geneRows = model.genes.map((g) => {
      const samplesWith = model.samples.filter((s) => model.indexed[g + '|' + s]).length;
      const cls = {};
      model.records.forEach((r) => { if (r.gene === g) cls[r.cls] = (cls[r.cls] || 0) + 1; });
      return { gene: g, samples: samplesWith, freq: samplesWith / model.nS, n: perGene[g] || 0, cls };
    }).sort((a, b) => b.samples - a.samples || b.n - a.n);
    return { perSample, perGene, clsTotal, geneRows };
  }

  /* ---------------- 聚合 ---------------- */
  function topGenes(model, n) {
    return model.stats.geneRows.slice(0, n || 20).map((r) => r.gene);
  }

  function tmb(model, panelMb) {
    const mb = panelMb && panelMb > 0 ? panelMb : 30;
    return model.samples.map((s) => {
      const n = model.stats.perSample[s] || 0;
      return { sample: s, group: model.groups[s] || 'NA', n, tmb: n / mb };
    }).sort((a, b) => b.tmb - a.tmb);
  }

  /** 6 类碱基替换谱（以嘧啶为参照），按组统计比例。 */
  function spectrum(model) {
    const counts = {};
    model.levels.forEach((g) => { counts[g] = {}; SUBS.forEach((k) => { counts[g][k] = 0; }); });
    let used = 0;
    model.records.forEach((r) => {
      if (!/^[ACGT]$/.test(r.ref) || !/^[ACGT]$/.test(r.alt) || r.ref === r.alt) return;
      let ref = r.ref, alt = r.alt;
      const comp = { A: 'T', C: 'G', G: 'C', T: 'A' };
      if (ref === 'A' || ref === 'G') { ref = comp[ref]; alt = comp[alt]; }
      const k = ref + '>' + alt;
      if (!SUB_COLOR[k]) return;
      const g = model.groups[r.sample] || 'NA';
      counts[g][k] += 1;
      used++;
    });
    const rows = model.levels.map((g) => {
      const tot = sum(SUBS.map((k) => counts[g][k])) || 1;
      const o = { group: g, total: sum(SUBS.map((k) => counts[g][k])) };
      SUBS.forEach((k) => { o[k] = counts[g][k] / tot; });
      return o;
    });
    return { rows, used, note: used ? '' : '缺少 Reference_Allele / Tumor_Seq_Allele2，无法计算替换谱' };
  }

  /** 共突变/互斥：对基因两两做 Fisher，返回 log2(OR) 与 p。 */
  function cooccur(model, o) {
    o = o || {};
    const genes = topGenes(model, o.topGenes || 15);
    const n = model.nS;
    const present = genes.map((g) => model.samples.map((s) => (model.indexed[g + '|' + s] ? 1 : 0)));
    const OR = [], P = [];
    for (let i = 0; i < genes.length; i++) {
      OR.push(new Array(genes.length).fill(NaN));
      P.push(new Array(genes.length).fill(NaN));
    }
    for (let i = 0; i < genes.length; i++) {
      for (let j = i + 1; j < genes.length; j++) {
        let a = 0, b = 0, c = 0, d = 0;
        for (let k = 0; k < n; k++) {
          const x = present[i][k], y = present[j][k];
          if (x && y) a++;
          else if (x) b++;
          else if (y) c++;
          else d++;
        }
        const f = fisher(a, b, c, d);
        const or = (a * d) / Math.max(b * c, 0.5);   // 0.5 连续性校正，避免 log(0)
        const val = Math.log2(or);
        OR[i][j] = val; OR[j][i] = val;      // 下三角也填上：接口返回时两边都能读
        P[i][j] = f.pTwo; P[j][i] = f.pTwo;
      }
    }
    return { genes, OR, P, n, counts: present.map((row) => sum(row)) };
  }

  /* ---------------- 绘图基础设施 ---------------- */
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
  function fmtAxis(v) {
    if (!isFinite(v)) return '—';
    const a = Math.abs(v);
    if (a >= 1e8) return (v / 1e8).toFixed(1) + '亿';
    if (a >= 1e4) return (v / 1e4).toFixed(a % 1e4 === 0 ? 0 : 1) + '万';
    if (a >= 1000) return String(Math.round(v));
    if (Number.isInteger(v)) return String(v);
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
  function frame(w, h, o) {
    const pad = Object.assign({ l: 54, r: 18, t: 16, b: 44 }, o.pad || {});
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
      s += T(x, y0 + 14, t.l, { anchor: t.anchor || 'middle', fill: '#7b8496', size: 10 });
    });
    if (o.xlab) s += T((x0 + x1) / 2, h - 8, o.xlab, { anchor: 'middle', fill: '#5b6472', size: 11 });
    if (o.ylab) s += T(13, (y0 + y1) / 2, o.ylab, { anchor: 'middle', fill: '#5b6472', size: 11, rotate: -90 });
    return { svg: s, x0, x1, y0, y1 };
  }
  function legend(items, x, y, cols, gap) {
    cols = cols || 1;
    gap = gap || 104;
    return items.map((it, i) => {
      const cx = x + (i % cols) * gap, cy = y + Math.floor(i / cols) * 16;
      return '<rect x="' + cx + '" y="' + (cy - 8) + '" width="9" height="9" rx="2" fill="' + it.color + '"></rect>'
        + T(cx + 13, cy, it.label, { fill: '#5b6472', size: 10 });
    }).join('');
  }
  function clsLegend(classes, x, y, cols, gap) {
    return legend(classes.map((c) => ({ label: CLS_CN[c] || c, color: CLS_COLOR[c] })), x, y, cols, gap);
  }
  function clsItems(classes) {
    const out = [];
    classes.forEach((c) => out.push({ label: CLS_CN[c] || c, color: CLS_COLOR[c] }));
    return out;
  }

  /* ---------------- 聚合矩阵：基因 × 样本 ---------------- */
  function matrix(model, o) {
    o = o || {};
    const genes = o.genes || topGenes(model, o.topGenes || 20);
    const cells = {};
    genes.forEach((g) => {
      model.samples.forEach((s) => {
        const hit = model.indexed[g + '|' + s];
        if (hit) cells[g + '|' + s] = hit;
      });
    });
    return { genes, samples: model.samples.slice(), cells, cellOf: (g, s) => cells[g + '|' + s] };
  }

  /* ---------------- 图：瀑布图（oncoplot） ---------------- */
  function figOncoplot(model, o) {
    o = o || {};
    const genes = o.genes || topGenes(model, o.topGenes || 20);
    const panelMb = o.panelMb || 30;
    const cell = Math.max(7, Math.min(13, Math.floor(560 / model.nS)));
    const padL = 96, padT = 104, padR = 96, padB = 100;
    const W = padL + model.nS * cell + padR;
    const H = padT + genes.length * cell + padB;
    const gx = padL, gy = padT;
    const order = tmb(model, panelMb).map((r) => r.sample);
    const levels = model.levels;

    // 顶部条形：每个样本的突变数
    const maxN = Math.max.apply(null, order.map((s) => model.stats.perSample[s] || 0)) || 1;
    const barH = 34, barBase = gy - 22;
    let s = '';
    order.forEach((sm, i) => {
      const n = model.stats.perSample[sm] || 0;
      const h = n / maxN * barH;
      const gi = Math.max(0, levels.indexOf(model.groups[sm] || 'NA'));
      s += '<rect x="' + (gx + i * cell + (cell > 10 ? 1 : 0)) + '" y="' + (barBase - h)
        + '" width="' + Math.max(cell - (cell > 10 ? 2 : 1), 2) + '" height="' + h
        + '" fill="' + PAL[gi % PAL.length] + '" fill-opacity="0.9"></rect>';
    });
    s += '<line x1="' + gx + '" y1="' + barBase + '" x2="' + (gx + model.nS * cell) + '" y2="' + barBase
      + '" stroke="#c9d0dd"></line>'
      + T(gx - 6, barBase, '0', { anchor: 'end', size: 9, fill: '#8b94a5' })
      + T(gx - 6, barBase - barH, fmtAxis(maxN), { anchor: 'end', size: 9, fill: '#8b94a5' });

    // 分组泳道
    order.forEach((sm, i) => {
      const gi = Math.max(0, levels.indexOf(model.groups[sm] || 'NA'));
      s += '<rect x="' + (gx + i * cell) + '" y="' + (gy - 10) + '" width="' + (cell - 1)
        + '" height="5" fill="' + PAL[gi % PAL.length] + '"></rect>';
    });

    // 矩阵
    genes.forEach((g, r) => {
      s += T(gx - 8, gy + r * cell + cell / 2 + 3.5, g, { anchor: 'end', size: 10, fill: '#3c4657' });
      const freq = model.stats.geneRows.find((x) => x.gene === g);
      order.forEach((sm, c) => {
        const hit = model.indexed[g + '|' + sm];
        const inside = hit && hit.n > 1 && cell >= 11;
        if (!hit) {
          s += '<rect x="' + (gx + c * cell) + '" y="' + (gy + r * cell) + '" width="' + (cell - 1)
            + '" height="' + (cell - 1) + '" fill="#f4f6fa"></rect>';
          return;
        }
        // 一个格子里有多种突变类型时，按主类型着色 + 分辨率够就写次数
        const main = Object.keys(hit.cls).sort((a, b) => hit.cls[b] - hit.cls[a])[0];
        s += '<rect x="' + (gx + c * cell) + '" y="' + (gy + r * cell) + '" width="' + (cell - 1)
          + '" height="' + (cell - 1) + '" fill="' + CLS_COLOR[main] + '"></rect>';
        if (inside) {
          s += T(gx + c * cell + cell / 2, gy + r * cell + cell / 2 + 3, String(hit.n),
            { anchor: 'middle', size: 8, fill: '#fff' });
        }
      });
      // 右侧频率条
      const x2 = gx + model.nS * cell + 6;
      const barW = 56;
      const fw = Math.max(2, (freq ? freq.freq : 0) * barW);
      s += '<rect x="' + x2 + '" y="' + (gy + r * cell + 1) + '" width="' + fw + '" height="' + (cell - 3)
        + '" fill="#c9d4e6"></rect>'
        + T(x2 + barW + 4, gy + r * cell + cell / 2 + 3, Math.round((freq ? freq.freq : 0) * 100) + '%',
          { size: 9, fill: '#7b8496' });
    });

    // 样本名（斜排）
    order.forEach((sm, i) => {
      if (model.nS <= 24 || i % Math.ceil(model.nS / 16) === 0) {
        s += T(gx + i * cell + cell / 2, gy + genes.length * cell + 10, sm,
          { anchor: 'end', size: 8, fill: '#8b94a5', rotate: -50 });
      }
    });
    s += T(12, 18, o.title || ('突变瀑布图 · 前 ' + genes.length + ' 个基因 × ' + model.nS + ' 个样本'),
      { size: 11.5, weight: 600, fill: '#2b3444' });
    s += T(padL, 32, '顶部：每样本突变数；右侧：该基因突变样本占比；格内数字为同格多条突变。',
      { size: 9.5, fill: '#8b94a5' });
    const usedCls = CLS.filter((c) => model.records.some((r) => r.cls === c));
    s += clsLegend(usedCls, 12, H - 44, Math.min(7, usedCls.length), 86);
    s += legend(levels.map((g, i) => ({ label: g, color: PAL[i % PAL.length] })), 12, H - 18, 4, 86);
    return svgWrap(W, H, s);
  }

  /* ---------------- 图：棒棒糖 ---------------- */
  function figLollipop(model, gene, o) {
    o = o || {};
    const recs = model.records.filter((r) => r.gene === gene && isFinite(r.pos) && r.pos > 1);
    if (!recs.length) throw new Error(gene + ' 没有可用的氨基酸坐标（需要 HGVSp_Short 形如 p.V600E）');
    const counts = {};   // pos -> {n, cls:{}}
    recs.forEach((r) => {
      const p = Math.round(r.pos);
      if (!counts[p]) counts[p] = { n: 0, cls: {} };
      counts[p].n += 1;
      counts[p].cls[r.cls] = (counts[p].cls[r.cls] || 0) + 1;
    });
    const xs = Object.keys(counts).map(Number).sort((a, b) => a - b);
    const maxPos = Math.max.apply(null, xs) * 1.06;
    const maxN = Math.max.apply(null, xs.map((x) => counts[x].n));
    const W = Math.max(560, o.w || 680), H = 380;
    const f = frame(W, H, {
      xmin: 0, xmax: maxPos, ymin: 0, ymax: Math.max(2, maxN * 1.18),
      xticks: niceTicks(0, maxPos, 6).ticks, yticks: niceTicks(0, Math.max(2, maxN * 1.18), 4).ticks,
      xlab: '氨基酸位置（aa）', ylab: '突变例数', pad: { l: 56, r: 20, t: 26, b: 82 },
    });
    const x0 = f.x0, x1 = f.x1, y0 = f.y0, y1 = f.y1;
    const X = (v) => x0 + v / maxPos * (x1 - x0);
    const Y = (v) => y0 - v / Math.max(2, maxN * 1.18) * (y0 - y1);
    let s = f.svg;
    // 基因模型条放在刻度数字下方，避免和 0/200/400 这些刻度压在一起
    s += '<rect x="' + x0 + '" y="' + (y0 + 22) + '" width="' + (x1 - x0) + '" height="7" rx="3.5" fill="#dfe6f2"></rect>'
      + T(x0, y0 + 46, gene + '（' + recs.length + ' 条突变，' + xs.length + ' 个位点）', { size: 10, fill: '#7b8496' });
    xs.forEach((p) => {
      const c = counts[p];
      const main = Object.keys(c.cls).sort((a, b) => c.cls[b] - c.cls[a])[0];
      const h = Y(c.n);
      s += '<line x1="' + X(p) + '" y1="' + y0 + '" x2="' + X(p) + '" y2="' + h
        + '" stroke="' + CLS_COLOR[main] + '" stroke-opacity="0.45" stroke-width="1.2"></line>'
        + '<circle cx="' + X(p) + '" cy="' + h + '" r="' + (4 + Math.min(6, Math.sqrt(c.n) * 1.6))
        + '" fill="' + CLS_COLOR[main] + '" fill-opacity="0.85" stroke="#fff" stroke-width="1"></circle>';
      if (c.n >= Math.max(2, maxN * 0.45)) {
        s += T(X(p) + 7, h - 6, 'p.' + p, { size: 9, fill: '#5b6472' });
      }
    });
    const usedCls = CLS.filter((c) => recs.some((r) => r.cls === c));
    s += clsLegend(usedCls, x0, 18, Math.min(6, usedCls.length));
    return svgWrap(W, H, s);
  }

  /* ---------------- 聚类（Jaccard + UPGMA） ---------------- */
  function jaccardSets(sets) {
    const n = sets.length;
    const D = [];
    for (let i = 0; i < n; i++) {
      D.push(new Array(n).fill(0));
      for (let j = 0; j < i; j++) {
        let inter = 0, uni = 0;
        sets[i].forEach((x) => { if (sets[j].has(x)) inter++; });
        uni = sets[i].size + sets[j].size - inter;
        const d = uni ? 1 - inter / uni : 0;
        D[i][j] = d; D[j][i] = d;
      }
    }
    return D;
  }
  function upgma(D) {
    const n = D.length;
    let clusters = D.map((_, i) => ({ members: [i], height: 0, id: i }));
    let k = 0;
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
      const merged = { members: A.members.concat(B.members), height: bd, id: n + (++k), a: A, b: B };
      clusters = clusters.filter((c, i) => i !== bi && i !== bj);
      clusters.push(merged);
    }
    return clusters[0];
  }
  function leafOrder(node, out) {
    out = out || [];
    if (!node.a || !node.b) { (node.members || []).forEach((m) => out.push(m)); return out; }
    leafOrder(node.a, out); leafOrder(node.b, out);
    return out;
  }

  /* ---------------- 图：突变热图（聚类） ---------------- */
  function figMutHeat(model, o) {
    o = o || {};
    const genes = o.genes || topGenes(model, o.topGenes || 20);
    const sets = model.samples.map((s) => {
      const st = new Set();
      genes.forEach((g) => { if (model.indexed[g + '|' + s]) st.add(g); });
      return st;
    });
    const D = jaccardSets(sets);
    const root = upgma(D);
    const order = leafOrder(root, []);
    const cell = Math.max(7, Math.min(14, Math.floor(560 / model.nS)));
    const padL = 92, padT = 108, padR = 84, padB = 96;
    const W = padL + model.nS * cell + padR;
    const H = padT + genes.length * cell + padB;
    const gx = padL, gy = padT;
    let s = '';

    // 顶部树（Jaccard/UPGMA）
    const leafY = gy - 26;
    (function draw(node) {
      if (!node.a) {
        return { x: gx + (order.indexOf(node.members[0]) + 0.5) * cell, y: leafY };
      }
      const A = draw(node.a), B = draw(node.b);
      const y = leafY - 6 - node.height * 40;
      s += '<path d="M' + A.x + ',' + A.y + ' L' + A.x + ',' + y + ' L' + B.x + ',' + y
        + ' L' + B.x + ',' + B.y + '" fill="none" stroke="#9aa4b5" stroke-width="1"></path>';
      return { x: (A.x + B.x) / 2, y };
    })(root);

    // 分组泳道
    order.forEach((oi, j) => {
      const sm = model.samples[oi];
      const gi = Math.max(0, model.levels.indexOf(model.groups[sm] || 'NA'));
      s += '<rect x="' + (gx + j * cell) + '" y="' + (gy - 10) + '" width="' + (cell - 1)
        + '" height="5" fill="' + PAL[gi % PAL.length] + '"></rect>';
    });

    genes.forEach((g, r) => {
      s += T(gx - 8, gy + r * cell + cell / 2 + 3.5, g, { anchor: 'end', size: 10, fill: '#3c4657' });
      order.forEach((oi, c) => {
        const hit = model.indexed[g + '|' + model.samples[oi]];
        const main = hit ? Object.keys(hit.cls).sort((a, b) => hit.cls[b] - hit.cls[a])[0] : null;
        s += '<rect x="' + (gx + c * cell) + '" y="' + (gy + r * cell) + '" width="' + (cell - 1)
          + '" height="' + (cell - 1) + '" fill="' + (hit ? CLS_COLOR[main] : '#f4f6fa') + '"></rect>';
      });
    });
    order.forEach((oi, j) => {
      if (model.nS <= 24 || j % Math.ceil(model.nS / 16) === 0) {
        s += T(gx + j * cell + cell / 2, gy + genes.length * cell + 10, model.samples[oi],
          { anchor: 'end', size: 8, fill: '#8b94a5', rotate: -50 });
      }
    });
    s += T(12, 18, o.title || '基因突变热图（样本按 Jaccard 距离 UPGMA 聚类）',
      { size: 11.5, weight: 600, fill: '#2b3444' });
    const usedCls = CLS.filter((c) => model.records.some((r) => r.cls === c));
    s += clsLegend(usedCls, 12, H - 44, Math.min(7, usedCls.length), 86);
    s += legend(model.levels.map((g, i) => ({ label: g, color: PAL[i % PAL.length] })), 12, H - 18, 4, 86);
    return svgWrap(W, H, s);
  }

  /* ---------------- 图：泳道图 ---------------- */
  function figSwimlane(model, o) {
    o = o || {};
    const genes = o.genes || topGenes(model, o.topGenes || 18);
    const laneH = Math.max(9, Math.min(16, Math.floor(520 / model.nS)));
    const padL = 92, padT = 74, padR = 24, padB = 82;
    const W = Math.max(560, padL + genes.length * 26 + padR);
    const H = padT + model.nS * laneH + padB;
    const gx = padL, gy = padT;
    const order = tmb(model, 30).map((r) => r.sample);
    const gw = (W - padL - padR) / genes.length;
    let s = '';
    // 基因轴
    genes.forEach((g, i) => {
      s += '<line x1="' + (gx + i * gw + gw / 2) + '" y1="' + gy + '" x2="' + (gx + i * gw + gw / 2)
        + '" y2="' + (gy + order.length * laneH) + '" stroke="#f0f3f8"></line>'
        + T(gx + i * gw + gw / 2, gy - 8, g, { anchor: 'start', size: 8.5, fill: '#7b8496', rotate: -55 });
    });
    order.forEach((sm, r) => {
      const gi = Math.max(0, model.levels.indexOf(model.groups[sm] || 'NA'));
      const y = gy + r * laneH;
      s += '<rect x="' + (gx - 6) + '" y="' + (y + 1) + '" width="4" height="' + (laneH - 2)
        + '" fill="' + PAL[gi % PAL.length] + '"></rect>'
        + T(gx - 12, y + laneH / 2 + 3, sm, { anchor: 'end', size: 8.5, fill: '#5b6472' });
      genes.forEach((g, i) => {
        const hit = model.indexed[g + '|' + sm];
        if (!hit) return;
        const main = Object.keys(hit.cls).sort((a, b) => hit.cls[b] - hit.cls[a])[0];
        // 同一条泳道里同一基因有多条突变时，用高度表示条数
        const ticks = Math.min(hit.n, 3);
        for (let k = 0; k < ticks; k++) {
          s += '<rect x="' + (gx + i * gw + gw / 2 - 1.6 + k * 1.6) + '" y="' + (y + 2 + k * 1.8)
            + '" width="2.6" height="' + (laneH - 4 - k * 1.8) + '" rx="1" fill="' + CLS_COLOR[main]
            + '" fill-opacity="' + (0.95 - k * 0.2) + '"></rect>';
        }
      });
    });
    s += T(12, 18, o.title || '泳道图：每行一个样本，竖线为突变，横轴为基因',
      { size: 11.5, weight: 600, fill: '#2b3444' })
      + T(12, 36, '行按突变负荷从高到低排序；左侧色块为分组。', { size: 9.5, fill: '#8b94a5' });
    const usedCls = CLS.filter((c) => model.records.some((r) => r.cls === c));
    s += clsLegend(usedCls, 12, 54, Math.min(6, usedCls.length));
    return svgWrap(W, H, s);
  }

  /* ---------------- 图：热图 + 泳道（样本 × 突变类型组成） ---------------- */
  function figHeatLane(model, o) {
    o = o || {};
    const classes = CLS.filter((c) => model.records.some((r) => r.cls === c));
    const panelMb = o.panelMb || 30;
    const rows = tmb(model, panelMb);            // 已按 TMB 降序
    const cellW = 48, cellH = Math.max(10, Math.min(16, Math.floor(470 / rows.length)));
    const padL = 108, padT = 112, padR = 104, padB = 44;
    const W = padL + classes.length * cellW + padR;
    const H = padT + rows.length * cellH + padB;
    const gx = padL, gy = padT;
    let s = '';

    // 顶部：分组泳道 + 各类型总量条
    rows.forEach((r, i) => {
      const gi = Math.max(0, model.levels.indexOf(r.group));
      s += '<rect x="' + (gx + i * 0) + '" y="' + 0 + '" width="0" height="0" fill="none"></rect>';
      void gi;
    });
    // 列头 + 每类总量
    classes.forEach((c, j) => {
      const tot = model.records.filter((r) => r.cls === c).length;
      s += T(gx + j * cellW + cellW / 2, gy - 34, CLS_CN[c] || c,
        { anchor: 'start', size: 9.5, fill: '#5b6472', rotate: -42 })
        + T(gx + j * cellW + cellW / 2, gy - 8, String(tot), { anchor: 'middle', size: 9, fill: '#8b94a5' });
    });

    rows.forEach((row, i) => {
      const y = gy + i * cellH;
      const gi = Math.max(0, model.levels.indexOf(row.group));
      s += '<rect x="' + (gx - 10) + '" y="' + (y + 1) + '" width="5" height="' + (cellH - 2)
        + '" fill="' + PAL[gi % PAL.length] + '"></rect>'
        + T(gx - 18, y + cellH / 2 + 3, row.sample, { anchor: 'end', size: 8.5, fill: '#5b6472' });
      const mx = Math.max.apply(null, rows.map((r2) => Math.max.apply(null,
        classes.map((c) => (model.records.filter((x) => x.sample === r2.sample && x.cls === c).length))))) || 1;
      classes.forEach((c, j) => {
        const n = model.records.filter((x) => x.sample === row.sample && x.cls === c).length;
        // sqrt 压缩：1 条与 60 条都要能看出深浅差异
        const a = n ? 0.16 + 0.84 * Math.sqrt(n / mx) : 0;
        s += '<rect x="' + (gx + j * cellW) + '" y="' + (y + 1) + '" width="' + (cellW - 3)
          + '" height="' + (cellH - 2) + '" rx="2" fill="' + (n ? CLS_COLOR[c] : '#f4f6fa') + '"'
          + ' fill-opacity="' + (n ? a : 1) + '"></rect>'
          + (n && cellH >= 13 ? T(gx + j * cellW + (cellW - 3) / 2, y + cellH / 2 + 3, String(n),
            { anchor: 'middle', size: 8.5, fill: a > 0.6 ? '#fff' : '#4b5563' }) : '');
      });
      s += '<rect x="' + (gx + classes.length * cellW + 8) + '" y="' + (y + 2) + '" width="'
        + Math.max(2, row.tmb / Math.max.apply(null, rows.map((r2) => r2.tmb)) * 56)
        + '" height="' + (cellH - 4) + '" rx="1.5" fill="#c9d4e6"></rect>'
        + T(gx + classes.length * cellW + 70, y + cellH / 2 + 3, row.tmb.toFixed(1),
          { size: 8.5, fill: '#7b8496' });
    });
    s += T(12, 18, o.title || '热图泳道：行为样本，列为突变类型，右侧为 TMB',
      { size: 11.5, weight: 600, fill: '#2b3444' })
      + T(gx + classes.length * cellW + 8, gy - 8, 'TMB/Mb', { size: 9, fill: '#7b8496' })
      + legend(model.levels.map((g, i) => ({ label: g, color: PAL[i % PAL.length] })), 12, 40, Math.min(4, model.levels.length));
    return svgWrap(W, H, s);
  }

  /* ---------------- 图：基因频率 ---------------- */
  function figGeneFreq(model, o) {
    o = o || {};
    const rows = model.stats.geneRows.slice(0, o.topGenes || 15).slice().reverse();
    const rowH = 22, W = 620, H = rows.length * rowH + 64;
    const padL = 96, padR = 70;
    const maxF = Math.max.apply(null, rows.map((r) => r.freq)) || 1;
    let s = '';
    rows.forEach((r, i) => {
      const y = 40 + i * rowH;
      let x = padL;
      const total = Math.max(2, r.freq / maxF * (W - padL - padR));
      const classes = CLS.filter((c) => r.cls[c]);
      classes.forEach((c) => {
        const w = total * (r.cls[c] / r.n);
        s += '<rect x="' + x + '" y="' + y + '" width="' + Math.max(w, 0.8) + '" height="' + (rowH - 8)
          + '" fill="' + CLS_COLOR[c] + '"></rect>';
        x += w;
      });
      s += T(padL - 8, y + rowH / 2, r.gene, { anchor: 'end', size: 10, fill: '#3c4657' })
        + T(x + 6, y + rowH / 2 + 3, Math.round(r.freq * 100) + '%', { size: 9, fill: '#7b8496' });
    });
    s += T(12, 16, o.title || ('驱动基因突变频率（前 ' + rows.length + ' 个，按样本占比）'),
      { size: 11.5, weight: 600, fill: '#2b3444' });
    const usedCls = CLS.filter((c) => model.records.some((r) => r.cls === c));
    s += clsLegend(usedCls, 12, 30, Math.min(7, usedCls.length));
    s += '<line x1="' + padL + '" y1="' + (H - 24) + '" x2="' + (W - padR) + '" y2="' + (H - 24)
      + '" stroke="#c9d0dd"></line>'
      + T(padL, H - 10, '0%', { size: 9, fill: '#8b94a5' })
      + T(W - padR, H - 10, Math.round(maxF * 100) + '%', { anchor: 'end', size: 9, fill: '#8b94a5' });
    return svgWrap(W, H, s);
  }

  /* ---------------- 图：TMB ---------------- */
  function figTMB(model, o) {
    o = o || {};
    const rows = tmb(model, o.panelMb || 30);
    const W = Math.max(560, 80 + rows.length * 15), H = 360;
    const pad = { l: 56, r: 20, t: 34, b: 82 };
    const f = frame(W, H, { xmin: 0, xmax: rows.length, ymin: 0, ymax: Math.max.apply(null, rows.map((r) => r.tmb)) * 1.15, xlab: '', ylab: 'TMB（突变/Mb）', pad, xticks: [], yticks: [] });
    const ymax = Math.max.apply(null, rows.map((r) => r.tmb)) * 1.15 || 1;
    const y0 = H - pad.b, y1 = pad.t, x0 = pad.l, x1 = W - pad.r;
    let s = f.svg;
    niceTicks(0, ymax, 4).ticks.forEach((t) => {
      const y = y0 - t.v / ymax * (y0 - y1);
      s += '<line x1="' + x0 + '" y1="' + y + '" x2="' + x1 + '" y2="' + y + '" stroke="#eef1f7"></line>'
        + T(x0 - 6, y + 3.5, t.l, { anchor: 'end', size: 10, fill: '#7b8496' });
    });
    const bw = (x1 - x0) / rows.length;
    rows.forEach((r, i) => {
      const gi = Math.max(0, model.levels.indexOf(r.group));
      const h = r.tmb / ymax * (y0 - y1);
      s += '<rect x="' + (x0 + i * bw + 1) + '" y="' + (y0 - h) + '" width="' + Math.max(bw - 2, 2)
        + '" height="' + h + '" fill="' + PAL[gi % PAL.length] + '" fill-opacity="0.9"></rect>';
      if (rows.length <= 30) {
        s += T(x0 + i * bw + bw / 2, y0 + 12, r.sample, { anchor: 'end', size: 8, fill: '#8b94a5', rotate: -55 });
      }
    });
    const med = median(rows.map((r) => r.tmb));
    const my = y0 - med / ymax * (y0 - y1);
    s += '<line x1="' + x0 + '" y1="' + my + '" x2="' + x1 + '" y2="' + my
      + '" stroke="#C44E52" stroke-dasharray="5 4"></line>'
      + T(x1, my - 6, '中位 ' + med.toFixed(1), { anchor: 'end', size: 9.5, fill: '#C44E52' });
    s += legend(model.levels.map((g, i) => ({ label: g, color: PAL[i % PAL.length] })), x0, 18, 4);
    return svgWrap(W, H, s);
  }
  function median(a) {
    if (!a.length) return NaN;
    const b = a.slice().sort((x, y) => x - y);
    return b.length % 2 ? b[(b.length - 1) / 2] : (b[b.length / 2 - 1] + b[b.length / 2]) / 2;
  }

  /* ---------------- 图：突变频谱（6 类） ---------------- */
  function figSpectrum(spec, o) {
    o = o || {};
    const W = 600, H = 340;
    // 纵轴不固定到 100%：构成比通常集中在 10–25%，固定 100% 会把柱子压成一条
    let maxP = 0;
    spec.rows.forEach((r) => SUBS.forEach((k) => { maxP = Math.max(maxP, r[k]); }));
    const ymax = Math.max(0.1, Math.ceil(maxP * 1.25 * 20) / 20);
    const yt = niceTicks(0, ymax, 4);
    const f = frame(W, H, {
      xmin: 0, xmax: SUBS.length, ymin: 0, ymax: ymax, xlab: '碱基替换（以嘧啶为参照）',
      ylab: '组内构成比', pad: { l: 56, r: 18, t: 30, b: 54 },
      xticks: SUBS.map((k, i) => ({ v: i + 0.5, l: k })),
      yticks: yt.ticks.map((t) => ({ v: t.v, l: Math.round(t.v * 100) + '%' })),
    });
    const x0 = f.x0, x1 = f.x1, y0 = f.y0, y1 = f.y1;
    let s = f.svg;
    const gw = (x1 - x0) / SUBS.length;
    const bw = gw * 0.72 / Math.max(spec.rows.length, 1);
    spec.rows.forEach((row, gi) => {
      SUBS.forEach((k, i) => {
        // 纵轴上限定在 ymax，柱高必须按同一比例换算，否则视觉上会矮 3 倍
        const h = (row[k] / ymax) * (y0 - y1);
        s += '<rect x="' + (x0 + i * gw + gw * 0.14 + gi * bw) + '" y="' + (y0 - h) + '" width="'
          + Math.max(bw - 1, 2) + '" height="' + h + '" fill="' + SUB_COLOR[k] + '" fill-opacity="'
          + (0.55 + 0.45 * (gi / Math.max(spec.rows.length - 1, 1))) + '"></rect>';
      });
    });
    s += legend(spec.rows.map((r, i) => ({ label: r.group + '（' + r.total + '）', color: PAL[i % PAL.length] })), 12, 18, Math.min(4, spec.rows.length));
    s += T(W - 18, 18, '共 ' + spec.used + ' 条可归类替换', { anchor: 'end', size: 9.5, fill: '#8b94a5' });
    return svgWrap(W, H, s);
  }

  /* ---------------- 图：共突变/互斥三角热图 ---------------- */
  function figCooccur(res, o) {
    o = o || {};
    const genes = res.genes;
    const cell = Math.max(14, Math.min(30, Math.floor(430 / genes.length)));
    const padL = 96, padT = 74;
    const W = padL + genes.length * cell + 26;
    const H = padT + genes.length * cell + 56;
    let maxAbs = 0;
    res.OR.forEach((row) => row.forEach((v) => { if (isFinite(v)) maxAbs = Math.max(maxAbs, Math.abs(v)); }));
    maxAbs = Math.max(maxAbs, 1);
    const color = (v) => {
      const t = Math.max(-1, Math.min(1, v / maxAbs));
      if (t >= 0) {
        const r = Math.round(255 - t * 60), g = Math.round(255 - t * 170), b = Math.round(255 - t * 160);
        return 'rgb(' + r + ',' + g + ',' + b + ')';
      }
      const u = -t;
      return 'rgb(' + Math.round(255 - u * 170) + ',' + Math.round(255 - u * 120) + ',' + Math.round(255 - u * 20) + ')';
    };
    let s = '';
    genes.forEach((g, i) => {
      s += T(padL - 8, padT + i * cell + cell / 2 + 3.5, g, { anchor: 'end', size: 9.5, fill: '#3c4657' })
        + T(padL + i * cell + cell / 2, padT - 10, g, { anchor: 'start', size: 9.5, fill: '#3c4657', rotate: -45 });
      for (let j = i + 1; j < genes.length; j++) {
        const v = res.OR[i][j];
        if (!isFinite(v)) continue;
        const p = res.P[i][j];
        s += '<rect x="' + (padL + j * cell) + '" y="' + (padT + i * cell) + '" width="' + (cell - 1)
          + '" height="' + (cell - 1) + '" rx="2" fill="' + color(v) + '"></rect>';
        if (p < 0.05 && cell >= 18) {
          s += T(padL + j * cell + cell / 2, padT + i * cell + cell / 2 + 4, '*',
            { anchor: 'middle', size: 12, fill: Math.abs(v) / maxAbs > 0.55 ? '#fff' : '#4b5563' });
        }
      }
    });
    s += T(12, 18, o.title || '共突变 / 互斥（上三角：log2 优势比，* p<0.05）',
      { size: 11.5, weight: 600, fill: '#2b3444' });
    // 色标
    for (let i = 0; i <= 20; i++) {
      const v = -maxAbs + (2 * maxAbs * i) / 20;
      s += '<rect x="' + (padL + i * 6) + '" y="' + (H - 34) + '" width="6" height="8" fill="' + color(v) + '"></rect>';
    }
    s += T(padL, H - 40, '互斥', { size: 9, fill: '#7b8496' })
      + T(padL + 126, H - 40, '共突变', { anchor: 'end', size: 9, fill: '#7b8496' })
      + T(padL + 60, H - 14, 'log2 优势比', { anchor: 'middle', size: 9.5, fill: '#7b8496' });
    return svgWrap(W, H, s);
  }

  /* ---------------- 示例数据 ---------------- */
  const GENES = [
    // [基因, 蛋白长度, 热点位置, 每样本基础突变概率, 偏好亚型(0/1/2)]
    ['TP53', 393, [175, 248, 273, 282], 0.52, 1],
    ['KRAS', 189, [12, 13, 61, 146], 0.38, 0],
    ['PIK3CA', 1068, [545, 1047, 420], 0.34, 0],
    ['APC', 2843, [1309, 1450, 1554], 0.30, 2],
    ['EGFR', 1210, [858, 719, 746], 0.26, 1],
    ['BRAF', 766, [600, 469], 0.22, 1],
    ['PTEN', 403, [130, 173, 233], 0.22, 2],
    ['RB1', 928, [320, 445, 787], 0.20, 2],
    ['NF1', 2818, [600, 1200, 1900], 0.18, 2],
    ['ARID1A', 2285, [500, 1500, 2100], 0.16, 0],
    ['BRCA1', 1863, [300, 900, 1500], 0.14, 1],
    ['BRCA2', 3418, [1000, 2000, 3000], 0.14, 1],
    ['CDKN2A', 156, [50, 80, 120], 0.12, 0],
    ['SMAD4', 552, [200, 350, 480], 0.12, 2],
    ['CTNNB1', 781, [33, 41, 45], 0.12, 0],
    ['ATM', 3056, [800, 1600, 2500], 0.12, 1],
    ['FBXW7', 707, [400, 465, 505], 0.10, 2],
    ['KMT2D', 5537, [1000, 3000, 5000], 0.10, 0],
    ['STK11', 433, [100, 200, 300], 0.08, 1],
    ['ERBB2', 1255, [755, 776], 0.08, 0],
  ];
  const PASSENGER = ['TTN', 'MUC16', 'OBSCN', 'RYR2', 'AHNAK', 'SYNE1', 'PLEC', 'DNAH5', 'CSMD3',
    'LRP1B', 'USH2A', 'GPR98', 'PCLO', 'MUC17', 'FAT3', 'APOB', 'XIRP2', 'HMCN1', 'ADGRV1', 'SPTA1',
    'COL11A1', 'FLG', 'NEB', 'MACF1', 'DMD', 'RNF213', 'TENM1', 'MUC5B', 'CELSR1', 'PKHD1L1',
    'SACS', 'PCDH15', 'GRIN2B', 'KMT2C', 'CHD4', 'NOTCH3', 'FAT4', 'ROBO2', 'PTPRT', 'ZFHX4',
    'LRRK2', 'MAGEC1', 'MAGEA3', 'OR5T1', 'CACNA1S', 'GPRIN2', 'SPAG17', 'HYDIN', 'MUC19', 'ZAN',
    'CDH23', 'PCDH15', 'AKAP9', 'BIRC6', 'PRKDC', 'TSC2', 'NFAT5', 'RPTOR', 'CHD9', 'MLL3'];
  const TUMOR_GROUPS = ['LU', 'BA', 'HE'];   // 三个亚型，样本前缀

  /** 生成一份可复现的 MAF：3 亚型 × 15 样本，20 个驱动基因 + 45 个乘客基因。 */
  function demoMaf() {
    const r = rng(20261123);
    const per = 15;
    const samples = [];
    TUMOR_GROUPS.forEach((g) => { for (let i = 1; i <= per; i++) samples.push(g + '-' + String(i).padStart(2, '0')); });
    const rows = [];
    const head = ['Hugo_Symbol', 'Tumor_Sample_Barcode', 'Variant_Classification', 'Chromosome',
      'Start_Position', 'Reference_Allele', 'Tumor_Seq_Allele2', 'HGVSp_Short'];
    rows.push(head.join('\t'));
    const classes = ['Missense_Mutation', 'Nonsense_Mutation', 'Frame_Shift_Del', 'Splice_Site',
      'In_Frame_Del', 'Silent'];
    const pickClass = () => {
      const u = r();
      return u < 0.62 ? classes[0] : u < 0.76 ? classes[1] : u < 0.85 ? classes[2]
        : u < 0.91 ? classes[3] : u < 0.96 ? classes[4] : classes[5];
    };
    const hotspot = (len, spots) => (r() < 0.72 && spots.length
      ? spots[Math.floor(r() * spots.length)] : 1 + Math.floor(r() * len));
    const aa = (p) => 'p.' + 'ACDEFGHIKLMNPQRSTVWY'[Math.floor(r() * 20)] + p
      + 'ACDEFGHIKLMNPQRSTVWY'[Math.floor(r() * 20)];
    const base = () => 'ACGT'[Math.floor(r() * 4)];
    const sampleRate = {};
    samples.forEach((s, i) => {
      // 两个超突变样本，用来演示 TMB 的离群值
      sampleRate[s] = (i === 3 || i === 28) ? 4.2 : 0.7 + r() * 0.9;
    });

    GENES.forEach(([gene, len, spots, rate, pref], gi) => {
      samples.forEach((s, si) => {
        const g = Math.floor(si / per);
        const p = rate * sampleRate[s] * (g === pref ? 1.7 : 0.85);
        if (r() < p) {
          const cls = pickClass();
          const pos = hotspot(len, spots);
          const nMut = r() < 0.18 ? 2 : 1;
          for (let k = 0; k < nMut; k++) {
            const ref = base(); let alt = base();
            while (alt === ref) alt = base();
            rows.push([gene, s, cls, 'chr' + (1 + (gi % 20)), 1000 + Math.floor(r() * 90000),
              ref, alt, aa(pos + k)].join('\t'));
          }
        }
      });
    });
    PASSENGER.forEach((gene) => {
      const len = 400 + Math.floor(r() * 2600);
      samples.forEach((s) => {
        if (r() < 0.11 * sampleRate[s]) {
          const cls = r() < 0.45 ? 'Missense_Mutation' : r() < 0.8 ? 'Silent' : 'Nonsense_Mutation';
          const pos = 1 + Math.floor(r() * len);
          const ref = base(); let alt = base();
          while (alt === ref) alt = base();
          rows.push([gene, s, cls, 'chr' + (1 + Math.floor(r() * 22)), 1000 + Math.floor(r() * 90000),
            ref, alt, aa(pos)].join('\t'));
        }
      });
    });
    return rows.join('\n');
  }

  function demoMafText() { return demoMaf(); }

  const API = {
    CLS, CLS_CN, CLS_COLOR, PAL, SUBS, SUB_COLOR,
    parseMaf, summarize, indexRecords, tmb, spectrum, cooccur, matrix,
    topGenes, deriveGroups, fisher, upgma, jaccardSets, median,
    figOncoplot, figLollipop, figMutHeat, figSwimlane, figHeatLane,
    figGeneFreq, figTMB, figSpectrum, figCooccur,
    demoMaf, demoMafText,
    svgWrap, T, frame, legend, clsLegend, clsItems, niceTicks, fmtAxis,
  };
  root.TBEngine = API;
  if (typeof module !== 'undefined' && module.exports) module.exports = API;
})(typeof globalThis !== 'undefined' ? globalThis : this);
