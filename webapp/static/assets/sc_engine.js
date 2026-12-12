/* 单细胞分析 · 计算与绘图内核（不碰 DOM）
 *
 * 数据约定：**一张细胞宽表**（每行一个细胞）。这样一次上传就能覆盖
 * 「降维图 → 组成 → 标记基因 → 细胞周期」整条链，不必让用户在
 * 「元数据表」和「表达矩阵」之间来回对齐 barcode。
 *
 *   必需列：细胞 ID、亚群（cluster / celltype）、UMAP1、UMAP2
 *   可选列：样本、分组、phase、nCount / nGene
 *   其余数值列一律当基因表达（已标准化或 log 化的值都行，图里只比较相对高低）
 *
 * 为什么不做标准 10x 矩阵：一个 5000 细胞 × 2000 基因的 mtx 转成文本是几十 MB，
 * 浏览器解析和内存都吃不消；而临床上真正要出的图（UMAP、组成、点图、周期）
 * 用「坐标 + 标记基因」表就够。需要全矩阵的分析（inferCNV、CIBERSORT、
 * 自动注释）明确标「需后端」。
 *
 * 术语边界
 * --------
 * 细胞周期用 marker 模块打分（AddModuleScore 的简化版），不是 Seurat 的完整
 * cc.genes.2019 打分；点图的颜色是「跨亚群 z 分数」，不是绝对表达量。
 */
'use strict';

(function (root) {
  const CL_PAL = ['#4C72B0', '#DD8452', '#55A868', '#C44E52', '#8172B3', '#937860',
    '#DA8BC3', '#7F7F7F', '#64B5CD', '#B07AA1', '#88A868', '#B87A5A',
    '#5B8FB9', '#C9A227', '#6C8EBF', '#B85450'];
  const PHASE_COLOR = { G1: '#9AA4B5', S: '#4C72B0', G2M: '#C44E52' };
  const FONT = "'PingFang SC','Microsoft YaHei','Noto Sans CJK SC',sans-serif";

  // Seurat cc.genes.2019 的常见子集（演示与打分都用这些基因名，大小写不敏感）
  const S_GENES = ['MCM5', 'PCNA', 'TYMS', 'FEN1', 'MCM2', 'MCM4', 'RRM1', 'UNG', 'GINS2',
    'MCM6', 'CDCA7', 'DTL', 'PRIM1', 'UHRF1', 'CENPU', 'HELLS', 'RFC2', 'RPA2', 'NASP',
    'RAD51AP1', 'GMNN', 'WDR76', 'SLBP', 'CCNE2', 'UBR7', 'POLD3', 'MSH2', 'ATAD2', 'RAD51',
    'RRM2', 'CDC45', 'CDC6', 'EXO1', 'TIPIN', 'DSCC1', 'BLM', 'CASP8AP2', 'USP1', 'CLSPN'];
  const G2M_GENES = ['HMGB2', 'CDK1', 'NUSAP1', 'UBE2C', 'BIRC5', 'TPX2', 'TOP2A', 'NDC80',
    'CKS2', 'NUF2', 'CKS1B', 'MKI67', 'TMPO', 'CENPF', 'TACC3', 'PIMREG', 'SMC4', 'CCNB2',
    'CKAP2L', 'CKAP2', 'AURKB', 'BUB1', 'KIF11', 'ANP32E', 'TUBB4B', 'GTSE1', 'KIF20B', 'HJURP',
    'CDCA3', 'JPT1', 'CDC20', 'TTK', 'CDC25C', 'KIF2C', 'RANGAP1', 'NCAPD2', 'DLGAP5', 'CDCA2'];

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
  function gauss(r) {   // Box-Muller
    let u = 0, v = 0;
    while (u === 0) u = r();
    while (v === 0) v = r();
    return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v);
  }
  function median(a) {
    if (!a.length) return NaN;
    const b = a.slice().sort((x, y) => x - y);
    return b.length % 2 ? b[(b.length - 1) / 2] : (b[b.length / 2 - 1] + b[b.length / 2]) / 2;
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
  const spearman = (x, y) => pearson(ranks(x), ranks(y));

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
    cols = cols || 1;
    gap = gap || 108;
    return items.map((it, i) => {
      const cx = x + (i % cols) * gap, cy = y + Math.floor(i / cols) * 16;
      return '<circle cx="' + (cx + 4) + '" cy="' + (cy - 3.5) + '" r="4" fill="' + it.color + '"></circle>'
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
    cell: ['cell', 'cellid', 'barcode', 'cellbarcode', '细胞', '细胞id'],
    sample: ['sample', 'sampleid', 'origident', 'patient', '样本', '样本id'],
    group: ['group', 'condition', 'treatment', '分组', '组别'],
    cluster: ['cluster', 'celltype', 'celltypeannotation', 'seuratclusters', '亚群', '细胞类型', '分群'],
    umap1: ['umap1', 'umap_1', 'umap1x', 'x', 'umapx', 'tsne1'],
    umap2: ['umap2', 'umap_2', 'umap2y', 'y', 'umapy', 'tsne2'],
    phase: ['phase', 'cellcycle', '细胞周期'],
  };
  function pick(header, field) {
    const norm = header.map(normKey);
    const list = ALIAS[field];
    for (let i = 0; i < list.length; i++) {
      const k = norm.indexOf(normKey(list[i]));
      if (k >= 0) return k;
    }
    return -1;
  }

  /**
   * 解析细胞宽表。数值列里除 UMAP 坐标与计数指标外都当基因。
   */
  function parseCells(text) {
    const lines = splitLines(text);
    if (lines.length < 2) throw new Error('表至少要有表头 + 1 行细胞');
    const d = sniff(lines[0]);
    const header = lines[0].split(d).map(unquote);
    const idx = {
      cell: pick(header, 'cell'), sample: pick(header, 'sample'),
      group: pick(header, 'group'), cluster: pick(header, 'cluster'),
      umap1: pick(header, 'umap1'), umap2: pick(header, 'umap2'),
      phase: pick(header, 'phase'),
    };
    if (idx.cluster < 0) throw new Error('找不到亚群列（cluster / celltype / 亚群）');
    if (idx.umap1 < 0 || idx.umap2 < 0) throw new Error('找不到 UMAP 坐标列（UMAP1 / UMAP2）');

    const rows = lines.slice(1).map((l) => l.split(d).map(unquote));
    // 基因列：全是数值、且不是坐标/计数/标签
    const skip = new Set([idx.cell, idx.sample, idx.group, idx.cluster, idx.umap1, idx.umap2, idx.phase]);
    const genes = [];
    header.forEach((h, i) => {
      if (skip.has(i)) return;
      if (/^(ncount|ngene|nfeature|percent\.mt|mito|ncount_rna|ngene_rna)$/i.test(normKey(h))) return;
      const vals = rows.slice(0, Math.min(rows.length, 20)).map((r) => parseFloat(r[i]));
      if (vals.every((v) => isFinite(v))) genes.push({ name: h, col: i });
    });

    const cells = [];
    const samples = [], clusters = [], groups = [];
    rows.forEach((r, ri) => {
      const cl = String(r[idx.cluster] || '').trim();
      if (!cl) return;
      const sm = idx.sample >= 0 ? String(r[idx.sample] || 'all').trim() : 'all';
      const gp = idx.group >= 0 ? String(r[idx.group] || sm).trim() : sm;
      const x = parseFloat(r[idx.umap1]), y = parseFloat(r[idx.umap2]);
      if (!isFinite(x) || !isFinite(y)) return;
      const expr = {};
      genes.forEach((g) => {
        const v = parseFloat(r[g.col]);
        expr[g.name] = isFinite(v) ? v : 0;
      });
      cells.push({
        id: idx.cell >= 0 ? String(r[idx.cell] || ('cell' + ri)) : 'cell' + ri,
        sample: sm, group: gp, cluster: cl, x, y,
        phase: idx.phase >= 0 ? String(r[idx.phase] || '') : '',
        expr,
      });
      if (samples.indexOf(sm) < 0) samples.push(sm);
      if (clusters.indexOf(cl) < 0) clusters.push(cl);
      if (groups.indexOf(gp) < 0) groups.push(gp);
    });
    if (cells.length < 20) throw new Error('有效细胞太少（' + cells.length + ' 个），至少 20 个才能画图');

    const model = {
      cells, samples, clusters, groups,
      genes: genes.map((g) => g.name),
      n: cells.length,
      columns: {
        cell: idx.cell >= 0 ? header[idx.cell] : '—',
        sample: idx.sample >= 0 ? header[idx.sample] : '—',
        cluster: header[idx.cluster],
        umap1: header[idx.umap1], umap2: header[idx.umap2],
        group: idx.group >= 0 ? header[idx.group] : '—',
      },
      source: '',
    };
    model.bounds = bounds(model);
    model.counts = {
      byCluster: countBy(model, 'cluster'),
      bySample: countBy(model, 'sample'),
      byGroup: countBy(model, 'group'),
    };
    return model;
  }

  function bounds(model) {
    let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
    model.cells.forEach((c) => {
      x0 = Math.min(x0, c.x); x1 = Math.max(x1, c.x);
      y0 = Math.min(y0, c.y); y1 = Math.max(y1, c.y);
    });
    const padX = (x1 - x0) * 0.06 || 1, padY = (y1 - y0) * 0.06 || 1;
    return { x0: x0 - padX, x1: x1 + padX, y0: y0 - padY, y1: y1 + padY };
  }

  function countBy(model, key) {
    const out = {};
    model.cells.forEach((c) => { out[c[key]] = (out[c[key]] || 0) + 1; });
    return out;
  }

  function colorOf(model, cluster) {
    const i = model.clusters.indexOf(cluster);
    return CL_PAL[(i < 0 ? 0 : i) % CL_PAL.length];
  }

  /* ---------------- 图：UMAP ---------------- */
  function figUmap(model, o) {
    o = o || {};
    const W = o.w || 620, H = o.h || 500;
    const pad = { l: 44, r: 168, t: 34, b: 46 };
    const b = model.bounds;
    const x0 = pad.l, x1 = W - pad.r, y0 = H - pad.b, y1 = pad.t;
    const X = (v) => x0 + (v - b.x0) / (b.x1 - b.x0) * (x1 - x0);
    const Y = (v) => y0 - (v - b.y0) / (b.y1 - b.y0) * (y0 - y1);
    const colorBy = o.colorBy || 'cluster';
    let s = '<rect x="' + x0 + '" y="' + y1 + '" width="' + (x1 - x0) + '" height="' + (y0 - y1)
      + '" fill="#fbfcfe" stroke="#e6e9f0" rx="6"></rect>';

    if (colorBy === 'expr' && o.gene) {
      const vals = model.cells.map((c) => c.expr[o.gene] || 0);
      const maxV = Math.max.apply(null, vals) || 1;
      const ramp = (v) => {
        const t = Math.min(1, v / maxV);
        // 灰 → 蓝 → 红，低表达留灰底，避免满屏饱和
        if (t < 0.5) {
          const u = t / 0.5;
          return 'rgb(' + Math.round(240 - u * 180) + ',' + Math.round(242 - u * 130) + ',' + Math.round(246 - u * 60) + ')';
        }
        const u = (t - 0.5) / 0.5;
        return 'rgb(' + Math.round(60 + u * 140) + ',' + Math.round(112 - u * 34) + ',' + Math.round(186 - u * 108) + ')';
      };
      model.cells.forEach((c) => {
        s += '<circle cx="' + X(c.x).toFixed(1) + '" cy="' + Y(c.y).toFixed(1) + '" r="' + (o.r || 2.4)
          + '" fill="' + ramp(c.expr[o.gene] || 0) + '"></circle>';
      });
      // 色标
      const gw = 120;
      for (let i = 0; i <= 24; i++) {
        s += '<rect x="' + (x1 - gw + i * (gw / 24)) + '" y="' + (y0 + 18) + '" width="' + (gw / 24)
          + '" height="8" fill="' + ramp(maxV * i / 24) + '"></rect>';
      }
      s += T(x1 - gw, y0 + 40, '0', { size: 9, fill: '#7b8496' })
        + T(x1, y0 + 40, 'max ' + maxV.toFixed(1), { anchor: 'end', size: 9, fill: '#7b8496' });
    } else {
      // 先画未着色的底，再看色，避免后面的点盖住前面的整片
      const key = colorBy === 'sample' ? 'sample' : colorBy === 'group' ? 'group' : 'cluster';
      const levels = colorBy === 'sample' ? model.samples : colorBy === 'group' ? model.groups : model.clusters;
      const color = (v) => (colorBy === 'cluster' ? colorOf(model, v)
        : CL_PAL[Math.max(0, levels.indexOf(v)) % CL_PAL.length]);
      model.cells.forEach((c) => {
        s += '<circle cx="' + X(c.x).toFixed(1) + '" cy="' + Y(c.y).toFixed(1) + '" r="' + (o.r || 2.6)
          + '" fill="' + color(c[key]) + '" fill-opacity="0.72"></circle>';
      });
      // 亚群名标在质心
      if (colorBy === 'cluster') {
        model.clusters.forEach((cl) => {
          const pts = model.cells.filter((c) => c.cluster === cl);
          const cx = X(mean(pts.map((p) => p.x))), cy = Y(mean(pts.map((p) => p.y)));
          s += T(cx, cy + 3.5, cl, { anchor: 'middle', size: 10, weight: 600, fill: '#2b3444' })
            .replace('<text', '<text stroke="#fff" stroke-width="3" paint-order="stroke"');
        });
      }
      s += legend(levels.map((v) => ({ label: v, color: color(v) })), x1 + 12, y1 + 14, 1, 0);
    }
    s += T((x0 + x1) / 2, H - 12, 'UMAP1', { anchor: 'middle', size: 10.5, fill: '#7b8496' })
      + T(12, (y0 + y1) / 2, 'UMAP2', { anchor: 'middle', size: 10.5, fill: '#7b8496', rotate: -90 });
    s += T(12, 18, o.title || ('UMAP：' + model.n + ' 个细胞，' + model.clusters.length + ' 个亚群'),
      { size: 11.5, weight: 600, fill: '#2b3444' });
    return svgWrap(W, H, s);
  }

  /* ---------------- 图：分组分面 UMAP ---------------- */
  function figUmapFacet(model, o) {
    o = o || {};
    const levels = o.by === 'sample' ? model.samples : model.groups;
    const cols = Math.min(2, levels.length);
    const rows = Math.ceil(levels.length / cols);
    const pw = 300, ph = 260, gapX = 12, gapY = 30;
    const W = 16 + cols * pw + (cols - 1) * gapX + 16;
    const H = 34 + rows * (ph + gapY) + 8;
    const b = model.bounds;
    let s = T(12, 18, o.title || ('分面 UMAP：按' + (o.by === 'sample' ? '样本' : '分组') + '拆分，灰色为其余细胞'),
      { size: 11.5, weight: 600, fill: '#2b3444' });
    levels.forEach((lv, i) => {
      const ox = 16 + (i % cols) * (pw + gapX);
      const oy = 34 + Math.floor(i / cols) * (ph + gapY);
      s += '<rect x="' + ox + '" y="' + oy + '" width="' + pw + '" height="' + ph
        + '" fill="#fbfcfe" stroke="#eef1f7" rx="6"></rect>'
        + T(ox + 8, oy + 16, lv + '（' + model.cells.filter((c) => (o.by === 'sample' ? c.sample : c.group) === lv).length + '）',
          { size: 9.5, fill: '#5b6472' });
      const X = (v) => ox + 12 + (v - b.x0) / (b.x1 - b.x0) * (pw - 24);
      const Y = (v) => oy + ph - 12 - (v - b.y0) / (b.y1 - b.y0) * (ph - 34);
      model.cells.forEach((c) => {
        const inLv = (o.by === 'sample' ? c.sample : c.group) === lv;
        s += '<circle cx="' + X(c.x).toFixed(1) + '" cy="' + Y(c.y).toFixed(1) + '" r="1.9" fill="'
          + (inLv ? colorOf(model, c.cluster) : '#d9dee7') + '" fill-opacity="' + (inLv ? 0.8 : 0.55) + '"></circle>';
      });
    });
    s += legend(model.clusters.map((cl) => ({ label: cl, color: colorOf(model, cl) })), 16, H - 6, Math.min(6, model.clusters.length), 90);
    return svgWrap(W, H, s);
  }

  /* ---------------- 组成：样本 × 亚群 ---------------- */
  function composition(model, by) {
    const rows = by === 'group' ? model.groups : model.samples;
    const mat = rows.map(() => model.clusters.map(() => 0));
    const totals = rows.map(() => 0);
    model.cells.forEach((c) => {
      const r = rows.indexOf(by === 'group' ? c.group : c.sample);
      const k = model.clusters.indexOf(c.cluster);
      if (r < 0 || k < 0) return;
      mat[r][k] += 1;
      totals[r] += 1;
    });
    return {
      rows, clusters: model.clusters, mat, totals,
      frac: mat.map((row, i) => row.map((v) => (totals[i] ? v / totals[i] : 0))),
    };
  }

  function figComposition(model, o) {
    o = o || {};
    const comp = composition(model, o.by || 'sample');
    const W = Math.max(480, 120 + comp.rows.length * 58 + 150), H = 400;
    const pad = { l: 54, r: 156, t: 46, b: 62 };
    const x0 = pad.l, x1 = W - pad.r, y0 = H - pad.b, y1 = pad.t;
    const bw = (x1 - x0) / comp.rows.length;
    let s = '';
    comp.rows.forEach((r, i) => {
      let acc = 0;
      comp.clusters.forEach((cl, k) => {
        const v = comp.frac[i][k];
        const yTop = y0 - (acc + v) * (y0 - y1);
        const yBot = y0 - acc * (y0 - y1);
        if (v > 0) {
          s += '<rect x="' + (x0 + i * bw + 2) + '" y="' + yTop + '" width="' + (bw - 4)
            + '" height="' + (yBot - yTop) + '" fill="' + colorOf(model, cl) + '"></rect>';
        }
        acc += v;
      });
      s += T(x0 + i * bw + bw / 2, y0 + 16, r, { anchor: 'end', size: 9.5, fill: '#5b6472', rotate: -35 })
        + T(x0 + i * bw + bw / 2, y0 + 34, 'n=' + comp.totals[i], { anchor: 'middle', size: 8.5, fill: '#8b94a5' });
    });
    [0, 0.25, 0.5, 0.75, 1].forEach((v) => {
      const y = y0 - v * (y0 - y1);
      s += '<line x1="' + x0 + '" y1="' + y + '" x2="' + x1 + '" y2="' + y + '" stroke="#eef1f7"></line>'
        + T(x0 - 6, y + 3.5, (v * 100).toFixed(0) + '%', { anchor: 'end', size: 9.5, fill: '#7b8496' });
    });
    s += '<line x1="' + x0 + '" y1="' + y0 + '" x2="' + x1 + '" y2="' + y0 + '" stroke="#c9d0dd"></line>'
      + T(14, (y0 + y1) / 2, '亚群占比', { anchor: 'middle', size: 10.5, fill: '#5b6472', rotate: -90 })
      + T(12, 18, o.title || ((o.by === 'group' ? '分组' : '样本') + '间细胞亚群组成'),
        { size: 11.5, weight: 600, fill: '#2b3444' });
    s += legend(model.clusters.map((cl) => ({ label: cl, color: colorOf(model, cl) })), x1 + 14, y1 + 8, 1, 0);
    return svgWrap(W, H, s);
  }

  /* ---------------- 亚群比例比较 + 卡方 ---------------- */
  function proportionStats(model) {
    const comp = composition(model, 'sample');
    const groups = model.groups;
    const rows = model.clusters.map((cl) => {
      const k = model.clusters.indexOf(cl);
      const per = comp.rows.map((s, i) => ({ sample: s, group: groupOfSample(model, s), frac: comp.frac[i][k], n: comp.totals[i] }));
      const byGroup = groups.map((g) => {
        const v = per.filter((p) => p.group === g).map((p) => p.frac);
        const m = mean(v);
        const se = v.length > 1 ? Math.sqrt(sum(v.map((x) => (x - m) * (x - m))) / (v.length - 1)) / Math.sqrt(v.length) : 0;
        return { group: g, mean: m, se, n: v.length };
      });
      return { cluster: cl, byGroup, per };
    });
    // 卡方：亚群 × 分组，检验整体构成是否随分组变化
    const a = model.clusters.length, b = groups.length;
    const obs = model.clusters.map(() => groups.map(() => 0));
    model.cells.forEach((c) => {
      const i = model.clusters.indexOf(c.cluster);
      const j = groups.indexOf(c.group);
      if (i >= 0 && j >= 0) obs[i][j] += 1;
    });
    const rowSum = obs.map((r) => sum(r));
    const colSum = groups.map((g, j) => obs.reduce((s2, r) => s2 + r[j], 0));
    const N = sum(rowSum);
    let chi2 = 0;
    for (let i = 0; i < a; i++) {
      for (let j = 0; j < b; j++) {
        const e = rowSum[i] * colSum[j] / (N || 1);
        if (e > 0) chi2 += Math.pow(obs[i][j] - e, 2) / e;
      }
    }
    const df = Math.max(1, (a - 1) * (b - 1));
    return { rows, groups, chi2, df, p: chi2sf(chi2, df), n: N };
  }

  function groupOfSample(model, sample) {
    const c = model.cells.find((x) => x.sample === sample);
    return c ? c.group : sample;
  }

  /** 卡方上尾概率（正则化上不完全伽马）。 */
  function chi2sf(x, df) {
    if (!isFinite(x) || x <= 0) return 1;
    const a = df / 2, z = x / 2;
    // 级数/连分式混合，够用即可
    function lgamma(v) {
      const g = 7;
      const c = [0.99999999999980993, 676.5203681218851, -1259.1392167224028,
        771.32342877765313, -176.61502916214059, 12.507343278686905,
        -0.13857109526572012, 9.9843695780195716e-6, 1.5056327351493116e-7];
      if (v < 0.5) return Math.log(Math.PI / Math.sin(Math.PI * v)) - lgamma(1 - v);
      v -= 1;
      let s2 = c[0];
      const t = v + g + 0.5;
      for (let i = 1; i < g + 2; i++) s2 += c[i] / (v + i);
      return 0.5 * Math.log(2 * Math.PI) + (v + 0.5) * Math.log(t) - t + Math.log(s2);
    }
    if (z < a + 1) {
      let ap = a, s2 = 1 / a, del = s2;
      for (let n = 0; n < 200; n++) {
        ap += 1; del *= z / ap; s2 += del;
        if (Math.abs(del) < Math.abs(s2) * 1e-12) break;
      }
      return 1 - s2 * Math.exp(-z + a * Math.log(z) - lgamma(a));
    }
    let b = z + 1 - a, c = 1e300, d = 1 / b, h = d;
    for (let i = 1; i < 200; i++) {
      const an = -i * (i - a);
      b += 2; d = an * d + b; if (Math.abs(d) < 1e-300) d = 1e-300;
      c = b + an / c; if (Math.abs(c) < 1e-300) c = 1e-300;
      d = 1 / d; const del = d * c; h *= del;
      if (Math.abs(del - 1) < 1e-12) break;
    }
    return Math.exp(-z + a * Math.log(z) - lgamma(a)) * h;
  }

  function figProportion(model, o) {
    o = o || {};
    const st = proportionStats(model);
    const W = Math.max(560, 110 + st.rows.length * 46 + 130), H = 380;
    const pad = { l: 58, r: 130, t: 44, b: 92 };
    const x0 = pad.l, x1 = W - pad.r, y0 = H - pad.b, y1 = pad.t;
    const maxRaw = Math.max.apply(null, st.rows.map((r) => Math.max.apply(null, r.byGroup.map((b) => b.mean + b.se)))) || 0.1;
    // 刻度取整百分比（5/10/20 个点），避免出现 9%、18% 这种不整齐的格线
    const step = maxRaw > 0.5 ? 0.2 : maxRaw > 0.2 ? 0.1 : 0.05;
    const maxV = Math.ceil(maxRaw / step) * step;
    let s = '';
    for (let v = 0; v <= maxV + 1e-9; v += step) {
      const y = y0 - (v / maxV) * (y0 - y1);
      s += '<line x1="' + x0 + '" y1="' + y + '" x2="' + x1 + '" y2="' + y + '" stroke="#eef1f7"></line>'
        + T(x0 - 6, y + 3.5, (v * 100).toFixed(0) + '%', { anchor: 'end', size: 9.5, fill: '#7b8496' });
    }
    const gw = (x1 - x0) / st.rows.length;
    st.rows.forEach((r, i) => {
      const bw = gw * 0.7 / st.groups.length;
      r.byGroup.forEach((bg, j) => {
        const cx = x0 + i * gw + gw * 0.15 + j * bw;
        const h = (bg.mean / maxV) * (y0 - y1);
        const col = CL_PAL[j % CL_PAL.length];
        s += '<rect x="' + cx + '" y="' + (y0 - h) + '" width="' + Math.max(bw - 2, 2) + '" height="' + h
          + '" fill="' + col + '" fill-opacity="0.82"></rect>'
          + '<line x1="' + (cx + bw / 2 - 1) + '" y1="' + (y0 - h - bg.se / maxV * (y0 - y1))
          + '" x2="' + (cx + bw / 2 - 1) + '" y2="' + (y0 - h + bg.se / maxV * (y0 - y1))
          + '" stroke="#5b6472" stroke-width="1"></line>';
      });
      s += T(x0 + i * gw + gw / 2, y0 + 16, r.cluster, { anchor: 'end', size: 9.5, fill: '#3c4657', rotate: -35 });
    });
    s += '<line x1="' + x0 + '" y1="' + y0 + '" x2="' + x1 + '" y2="' + y0 + '" stroke="#c9d0dd"></line>'
      + T(14, (y0 + y1) / 2, '亚群占比（组均值 ± SE）', { anchor: 'middle', size: 10.5, fill: '#5b6472', rotate: -90 })
      + T(12, 18, o.title || '亚群比例比较（每根柱是一个组的均值）', { size: 11.5, weight: 600, fill: '#2b3444' })
      + T(12, 34, '整体构成检验：χ² = ' + st.chi2.toFixed(1) + '，df = ' + st.df
        + '，p = ' + (st.p < 0.001 ? '<0.001' : st.p.toFixed(3)), { size: 9.5, fill: '#7b8496' });
    s += legend(st.groups.map((g, j) => ({ label: g, color: CL_PAL[j % CL_PAL.length] })), x1 + 12, y1 + 10, 1, 0);
    return { svg: svgWrap(W, H, s), stats: st };
  }

  /* ---------------- 图：亚群 × 样本 气泡 ---------------- */
  function figBubble(model, o) {
    o = o || {};
    const comp = composition(model, o.by || 'sample');
    const cellW = Math.max(34, Math.min(64, 420 / comp.rows.length));
    const padL = 104, padT = 66;
    const W = padL + comp.rows.length * cellW + 30;
    const H = padT + comp.clusters.length * 24 + 66;
    let maxF = 0;
    comp.frac.forEach((row) => row.forEach((v) => { maxF = Math.max(maxF, v); }));
    let s = '';
    comp.rows.forEach((r, i) => {
      s += T(padL + i * cellW + cellW / 2, padT - 12, r, { anchor: 'start', size: 9, fill: '#5b6472', rotate: -40 });
    });
    comp.clusters.forEach((cl, j) => {
      const y = padT + j * 24 + 12;
      s += T(padL - 8, y + 3, cl, { anchor: 'end', size: 9.5, fill: '#3c4657' });
      comp.rows.forEach((r, i) => {
        const v = comp.frac[i][j];
        if (v <= 0) return;
        s += '<circle cx="' + (padL + i * cellW + cellW / 2) + '" cy="' + y + '" r="' + (3 + Math.sqrt(v / maxF) * 11)
          + '" fill="' + colorOf(model, cl) + '" fill-opacity="0.65" stroke="' + colorOf(model, cl) + '"></circle>';
      });
    });
    s += T(12, 18, o.title || '亚群比例气泡图（点大小 = 该样本内占比）', { size: 11.5, weight: 600, fill: '#2b3444' });
    // 尺寸图例
    [0.1, 0.3, 0.6].forEach((v, i) => {
      s += '<circle cx="' + (padL + 20 + i * 46) + '" cy="' + (H - 30) + '" r="' + (3 + Math.sqrt(v) * 11)
        + '" fill="none" stroke="#9aa4b5"></circle>'
        + T(padL + 20 + i * 46, H - 10, (v * 100).toFixed(0) + '%', { anchor: 'middle', size: 9, fill: '#8b94a5' });
    });
    return svgWrap(W, H, s);
  }

  /* ---------------- 图：点图（基因 × 亚群） ---------------- */
  function clusterMeans(model, genes) {
    return model.clusters.map((cl) => {
      const cells = model.cells.filter((c) => c.cluster === cl);
      const row = {};
      genes.forEach((g) => {
        const vals = cells.map((c) => c.expr[g] || 0);
        row[g] = { mean: mean(vals), frac: vals.filter((v) => v > 0).length / (vals.length || 1) };
      });
      return row;
    });
  }

  function figDotplot(model, genes, o) {
    o = o || {};
    const genesUse = genes.filter((g) => model.genes.indexOf(g) >= 0).slice(0, o.maxGenes || 12);
    if (!genesUse.length) throw new Error('这些基因不在表里：' + genes.slice(0, 4).join('、'));
    const cm = clusterMeans(model, genesUse);
    const cell = Math.max(26, Math.min(44, 420 / genesUse.length));
    const padL = 108, padT = 74;
    const W = padL + genesUse.length * cell + 150;
    const H = padT + model.clusters.length * 26 + 48;
    // 每个基因跨亚群 z 分数，颜色才可比
    const z = genesUse.map((g) => {
      const v = cm.map((row) => row[g].mean);
      const m = mean(v);
      const sd = Math.sqrt(mean(v.map((x) => (x - m) * (x - m)))) || 1;
      return v.map((x) => (x - m) / sd);
    });
    let s = '';
    genesUse.forEach((g, i) => {
      s += T(padL + i * cell + cell / 2, padT - 10, g, { anchor: 'start', size: 9.5, fill: '#5b6472', rotate: -45 });
    });
    model.clusters.forEach((cl, j) => {
      const y = padT + j * 26 + 13;
      s += T(padL - 8, y + 3, cl, { anchor: 'end', size: 9.5, fill: '#3c4657' });
      genesUse.forEach((g, i) => {
        const gy = cm[j][g];
        const t = Math.max(-2.5, Math.min(2.5, z[i][j]));
        const col = t >= 0
          ? 'rgb(' + Math.round(246 - t * 30) + ',' + Math.round(247 - t * 150) + ',' + Math.round(250 - t * 120) + ')'
          : 'rgb(' + Math.round(246 + t * 40) + ',' + Math.round(247 + t * 36) + ',' + Math.round(250 - t * 40) + ')';
        s += '<circle cx="' + (padL + i * cell + cell / 2) + '" cy="' + y + '" r="'
          + (2.5 + Math.sqrt(gy.frac) * 9) + '" fill="' + col + '"></circle>';
      });
    });
    s += T(12, 18, o.title || ('点图：' + genesUse.length + ' 个基因 × ' + model.clusters.length + ' 个亚群'),
      { size: 11.5, weight: 600, fill: '#2b3444' })
      + T(12, 34, '颜色 = 跨亚群 z 分数（黄=高，蓝=低）；点大小 = 表达该基因的细胞比例。',
        { size: 9.5, fill: '#8b94a5' });
    // 图例：大小 + 色标
    const lx = padL + genesUse.length * cell + 16;
    [0.25, 0.5, 1].forEach((f, i) => {
      s += '<circle cx="' + lx + '" cy="' + (padT + 20 + i * 26) + '" r="' + (2.5 + Math.sqrt(f) * 9)
        + '" fill="none" stroke="#9aa4b5"></circle>'
        + T(lx + 14, padT + 23 + i * 26, Math.round(f * 100) + '%', { size: 9, fill: '#8b94a5' });
    });
    for (let i = 0; i <= 20; i++) {
      const t = -2.5 + 5 * i / 20;
      const col = t >= 0
        ? 'rgb(' + Math.round(246 - t * 30) + ',' + Math.round(247 - t * 150) + ',' + Math.round(250 - t * 120) + ')'
        : 'rgb(' + Math.round(246 + t * 40) + ',' + Math.round(247 + t * 36) + ',' + Math.round(250 - t * 40) + ')';
      s += '<rect x="' + (lx + i * 5) + '" y="' + (padT + 116) + '" width="5" height="8" fill="' + col + '"></rect>';
    }
    s += T(lx, padT + 138, 'z 分数', { size: 9, fill: '#8b94a5' })
      + T(lx, padT + 152, '−2.5', { size: 8.5, fill: '#8b94a5' })
      + T(lx + 100, padT + 152, '+2.5', { anchor: 'end', size: 8.5, fill: '#8b94a5' });
    return svgWrap(W, H, s);
  }

  /* ---------------- 图：多行多列小提琴 ---------------- */
  function violinPath(vals, cx, y0, h, width) {
    // 用 12 个分位点近似密度，避免实现完整 KDE
    const sorted = vals.slice().sort((a, b) => a - b);
    if (!sorted.length) return '';
    const lo = sorted[0], hi = sorted[sorted.length - 1] || lo + 1;
    const bins = 12;
    const counts = new Array(bins).fill(0);
    sorted.forEach((v) => {
      const k = Math.min(bins - 1, Math.floor((v - lo) / ((hi - lo) || 1) * bins));
      counts[k] += 1;
    });
    const maxC = Math.max.apply(null, counts) || 1;
    const pathL = [], pathR = [];
    for (let i = 0; i < bins; i++) {
      const y = y0 - (i / (bins - 1)) * h;
      const w = (counts[i] / maxC) * width / 2;
      pathL.push([cx - w, y]);
      pathR.push([cx + w, y]);
    }
    let d = 'M' + pathL[0][0].toFixed(1) + ',' + pathL[0][1].toFixed(1);
    pathL.slice(1).forEach((p) => { d += ' L' + p[0].toFixed(1) + ',' + p[1].toFixed(1); });
    pathR.slice().reverse().forEach((p) => { d += ' L' + p[0].toFixed(1) + ',' + p[1].toFixed(1); });
    return d + ' Z';
  }

  function figViolinGrid(model, genes, o) {
    o = o || {};
    const genesUse = genes.filter((g) => model.genes.indexOf(g) >= 0).slice(0, o.maxGenes || 6);
    if (!genesUse.length) throw new Error('这些基因不在表里：' + genes.slice(0, 4).join('、'));
    const rowH = 112, W = Math.max(520, 110 + model.clusters.length * 46);
    const H = 30 + genesUse.length * rowH;
    const padL = 80, padR = 20;
    let s = T(12, 16, o.title || '多基因小提琴图（每行一个基因，横轴为亚群）',
      { size: 11.5, weight: 600, fill: '#2b3444' });
    genesUse.forEach((g, gi) => {
      const top = 30 + gi * rowH;
      s += T(12, top + 12, g, { size: 10.5, weight: 600, fill: '#2b3444' });
      const allV = model.cells.map((c) => c.expr[g] || 0);
      const maxV = Math.max.apply(null, allV) || 1;
      const y0 = top + rowH - 18, h = rowH - 40;
      s += '<line x1="' + padL + '" y1="' + y0 + '" x2="' + (W - padR) + '" y2="' + y0 + '" stroke="#eef1f7"></line>';
      const gw = (W - padL - padR) / model.clusters.length;
      model.clusters.forEach((cl, i) => {
        const vals = model.cells.filter((c) => c.cluster === cl).map((c) => c.expr[g] || 0);
        const cx = padL + i * gw + gw / 2;
        s += '<path d="' + violinPath(vals, cx, y0, h, gw * 0.62) + '" fill="' + colorOf(model, cl)
          + '" fill-opacity="0.35" stroke="' + colorOf(model, cl) + '" stroke-width="1"></path>'
          + '<circle cx="' + cx + '" cy="' + (y0 - (median(vals) / maxV) * h) + '" r="2" fill="#2b3444"></circle>'
          + T(cx, y0 + 13, cl, { anchor: 'middle', size: 8.5, fill: '#7b8496' });
      });
    });
    return svgWrap(W, H, s);
  }

  /* ---------------- 图：丰度 × 表达相关 ---------------- */
  function abundanceExpr(model, gene, o) {
    o = o || {};
    if (model.genes.indexOf(gene) < 0) throw new Error('基因 ' + gene + ' 不在表里');
    const comp = composition(model, 'sample');
    const pts = [];
    comp.rows.forEach((s, i) => {
      model.clusters.forEach((cl, j) => {
        const cells = model.cells.filter((c) => c.sample === s && c.cluster === cl);
        if (cells.length < 3) return;
        pts.push({
          sample: s, cluster: cl,
          frac: comp.frac[i][j],
          expr: mean(cells.map((c) => c.expr[gene] || 0)),
          n: cells.length,
        });
      });
    });
    if (pts.length < 4) throw new Error('可用的「样本 × 亚群」格子太少（需至少 4 个，每格 ≥3 个细胞）');
    const r = spearman(pts.map((p) => p.frac), pts.map((p) => p.expr));

    const W = 600, H = 400, pad = { l: 58, r: 20, t: 46, b: 52 };
    const x0 = pad.l, x1 = W - pad.r, y0 = H - pad.b, y1 = pad.t;
    const xs = pts.map((p) => p.frac), ys = pts.map((p) => p.expr);
    const minX = Math.min.apply(null, xs), maxX = Math.max.apply(null, xs) || 1;
    const minY = Math.min.apply(null, ys), maxY = Math.max.apply(null, ys) || 1;
    const X = (v) => x0 + (v - 0) / (maxX * 1.08 || 1) * (x1 - x0);
    const Y = (v) => y0 - (v - 0) / (maxY * 1.12 || 1) * (y0 - y1);
    let s = '';
    [0, 0.25, 0.5, 0.75, 1].forEach((f) => {
      const y = y0 - f * (y0 - y1);
      s += '<line x1="' + x0 + '" y1="' + y + '" x2="' + x1 + '" y2="' + y + '" stroke="#eef1f7"></line>'
        + T(x0 - 6, y + 3.5, (maxY * 1.12 * f).toFixed(1), { anchor: 'end', size: 9.5, fill: '#7b8496' });
      const x = x0 + f * (x1 - x0);
      s += T(x, y0 + 14, (maxX * 1.08 * f * 100).toFixed(0) + '%', { anchor: 'middle', size: 9.5, fill: '#7b8496' });
    });
    s += '<line x1="' + x0 + '" y1="' + y0 + '" x2="' + x1 + '" y2="' + y0 + '" stroke="#c9d0dd"></line>'
      + '<line x1="' + x0 + '" y1="' + y0 + '" x2="' + x0 + '" y2="' + y1 + '" stroke="#c9d0dd"></line>';
    pts.forEach((p) => {
      s += '<circle cx="' + X(p.frac) + '" cy="' + Y(p.expr) + '" r="' + (3 + Math.sqrt(p.n) / 4)
        + '" fill="' + colorOf(model, p.cluster) + '" fill-opacity="0.7"></circle>';
    });
    s += T(12, 18, o.title || ('亚群丰度与 ' + gene + ' 平均表达的关系'), { size: 11.5, weight: 600, fill: '#2b3444' })
      + T(12, 34, '每个点 = 一个「样本 × 亚群」格子；Spearman ρ = ' + (isFinite(r) ? r.toFixed(3) : '—')
        + '（' + pts.length + ' 个格子）', { size: 9.5, fill: '#7b8496' })
      + T((x0 + x1) / 2, H - 12, '该亚群在样本中的占比', { anchor: 'middle', size: 10, fill: '#7b8496' })
      + T(12, (y0 + y1) / 2, gene + ' 平均表达', { anchor: 'middle', size: 10, fill: '#7b8496', rotate: -90 });
    s += legend(model.clusters.map((cl) => ({ label: cl, color: colorOf(model, cl) })), x1 - 120, y1 + 12, 2, 0);
    return { svg: svgWrap(W, H, s), r, points: pts };
  }

  /* ---------------- 细胞周期 ---------------- */
  function cellCycle(model) {
    const sGenes = S_GENES.filter((g) => model.genes.some((x) => x.toUpperCase() === g));
    const g2mGenes = G2M_GENES.filter((g) => model.genes.some((x) => x.toUpperCase() === g));
    if (!sGenes.length || !g2mGenes.length) {
      throw new Error('表里缺少细胞周期 marker 列（需要至少 1 个 S 期与 1 个 G2M 期基因，如 PCNA / TOP2A）');
    }
    const realS = sGenes.map((g) => model.genes.find((x) => x.toUpperCase() === g));
    const realG = g2mGenes.map((g) => model.genes.find((x) => x.toUpperCase() === g));
    const allMeans = model.cells.map((c) => mean(model.genes.map((g) => c.expr[g] || 0)));
    const sScore = model.cells.map((c, i) => mean(realS.map((g) => c.expr[g] || 0)) - allMeans[i]);
    const gScore = model.cells.map((c, i) => mean(realG.map((g) => c.expr[g] || 0)) - allMeans[i]);
    const phases = model.cells.map((c, i) => {
      const a = sScore[i], b = gScore[i];
      if (a <= 0 && b <= 0) return 'G1';
      if (a > 0 && b <= 0) return 'S';
      if (a <= 0 && b > 0) return 'G2M';
      return b > a ? 'G2M' : 'S';
    });
    const byPhase = { G1: 0, S: 0, G2M: 0 };
    phases.forEach((p) => { byPhase[p] += 1; });
    const byGroup = model.groups.map((g) => {
      const idx = model.cells.map((c, i) => (c.group === g ? i : -1)).filter((i) => i >= 0);
      const o = { group: g, n: idx.length, G1: 0, S: 0, G2M: 0 };
      idx.forEach((i) => { o[phases[i]] += 1; });
      ['G1', 'S', 'G2M'].forEach((p) => { o[p] = o.n ? o[p] / o.n : 0; });
      return o;
    });
    return { phases, sScore, gScore, byPhase, byGroup, sGenes: realS, g2mGenes: realG };
  }

  function figCellCycleUmap(model, cc, o) {
    o = o || {};
    const W = 620, H = 470;
    const pad = { l: 44, r: 150, t: 40, b: 46 };
    const b = model.bounds;
    const x0 = pad.l, x1 = W - pad.r, y0 = H - pad.b, y1 = pad.t;
    const X = (v) => x0 + (v - b.x0) / (b.x1 - b.x0) * (x1 - x0);
    const Y = (v) => y0 - (v - b.y0) / (b.y1 - b.y0) * (y0 - y1);
    const order = ['G1', 'S', 'G2M'];
    let s = '';
    // 先画 G1，再 S/G2M，保证周期细胞不被灰点淹没
    order.forEach((ph) => {
      model.cells.forEach((c, i) => {
        if (cc.phases[i] !== ph) return;
        s += '<circle cx="' + X(c.x).toFixed(1) + '" cy="' + Y(c.y).toFixed(1) + '" r="' + (ph === 'G1' ? 2.3 : 2.8)
          + '" fill="' + PHASE_COLOR[ph] + '" fill-opacity="' + (ph === 'G1' ? 0.4 : 0.8) + '"></circle>';
      });
    });
    s += legend(order.map((p) => ({ label: p + '（' + cc.byPhase[p] + '）', color: PHASE_COLOR[p] })), x1 + 12, y1 + 14, 1, 0)
      + T(12, 18, o.title || '细胞周期：按 S / G2M 模块分数判定', { size: 11.5, weight: 600, fill: '#2b3444' })
      + T(12, 32, 'S 基因 ' + cc.sGenes.length + ' 个，G2M 基因 ' + cc.g2mGenes.length + ' 个',
        { size: 9.5, fill: '#8b94a5' })
      + T((x0 + x1) / 2, H - 12, 'UMAP1', { anchor: 'middle', size: 10, fill: '#7b8496' })
      + T(12, (y0 + y1) / 2, 'UMAP2', { anchor: 'middle', size: 10, fill: '#7b8496', rotate: -90 });
    return svgWrap(W, H, s);
  }

  function figCellCycleBar(cc, o) {
    o = o || {};
    const W = Math.max(480, 120 + cc.byGroup.length * 92), H = 340;
    const pad = { l: 56, r: 120, t: 46, b: 56 };
    const x0 = pad.l, x1 = W - pad.r, y0 = H - pad.b, y1 = pad.t;
    let s = '';
    [0, 0.25, 0.5, 0.75, 1].forEach((f) => {
      const y = y0 - f * (y0 - y1);
      s += '<line x1="' + x0 + '" y1="' + y + '" x2="' + x1 + '" y2="' + y + '" stroke="#eef1f7"></line>'
        + T(x0 - 6, y + 3.5, (f * 100).toFixed(0) + '%', { anchor: 'end', size: 9.5, fill: '#7b8496' });
    });
    const gw = (x1 - x0) / cc.byGroup.length;
    cc.byGroup.forEach((g, i) => {
      let acc = 0;
      ['G1', 'S', 'G2M'].forEach((ph) => {
        const v = g[ph];
        const yTop = y0 - (acc + v) * (y0 - y1);
        const yBot = y0 - acc * (y0 - y1);
        if (v > 0) {
          s += '<rect x="' + (x0 + i * gw + gw * 0.18) + '" y="' + yTop + '" width="' + (gw * 0.64)
            + '" height="' + (yBot - yTop) + '" fill="' + PHASE_COLOR[ph] + '"></rect>';
        }
        acc += v;
      });
      s += T(x0 + i * gw + gw / 2, y0 + 16, g.group, { anchor: 'middle', size: 10, fill: '#3c4657' })
        + T(x0 + i * gw + gw / 2, y0 + 30, 'n=' + g.n, { anchor: 'middle', size: 8.5, fill: '#8b94a5' });
    });
    s += '<line x1="' + x0 + '" y1="' + y0 + '" x2="' + x1 + '" y2="' + y0 + '" stroke="#c9d0dd"></line>'
      + T(12, 18, o.title || '各组细胞周期分布', { size: 11.5, weight: 600, fill: '#2b3444' })
      + legend(['G1', 'S', 'G2M'].map((p) => ({ label: p, color: PHASE_COLOR[p] })), x1 + 12, y1 + 10, 1, 0);
    return svgWrap(W, H, s);
  }

  /* ---------------- 图：单细胞流程 ---------------- */
  function figPipeline() {
    const steps = [
      ['01', '读入与质控', '过滤低质量细胞与双细胞', 'nFeature / percent.mt'],
      ['02', '归一化与降维', 'LogNormalize → HVG → PCA', 'Seurat / Scanpy'],
      ['03', '聚类与 UMAP', 'Louvain / Leiden + UMAP', '0.4–1.2 分辨率'],
      ['04', '注释与标记', '点图 / 差异基因 / 参考图谱', '本页「表达与标记」'],
      ['05', '组成与状态', '亚群比例、细胞周期、CNV', '本页「组成比较」'],
    ];
    const W = 900, H = 210;
    let s = T(12, 20, '单细胞标准流程：每一步的输入、工具与平台对应的分析',
      { size: 11.5, weight: 600, fill: '#2b3444' });
    const bw = 156, gap = 26;
    steps.forEach((st, i) => {
      const x = 18 + i * (bw + gap);
      s += '<rect x="' + x + '" y="42" width="' + bw + '" height="132" rx="9" fill="#fbfcfe" stroke="#e6e9f0"></rect>'
        + '<rect x="' + x + '" y="42" width="' + bw + '" height="26" rx="9" fill="' + CL_PAL[i % CL_PAL.length] + '"></rect>'
        + '<rect x="' + x + '" y="58" width="' + bw + '" height="10" fill="' + CL_PAL[i % CL_PAL.length] + '"></rect>'
        + T(x + 10, 60, st[0] + '  ' + st[1], { size: 10.5, weight: 600, fill: '#fff' })
        + T(x + 10, 96, st[2], { size: 9.5, fill: '#3c4657' })
        + T(x + 10, 148, '工具：' + st[3], { size: 8.5, fill: '#8b94a5' });
      if (i < steps.length - 1) {
        s += '<path d="M' + (x + bw + 4) + ',108 L' + (x + bw + gap - 6) + ',108" stroke="#b9c2d4" stroke-width="1.4"></path>'
          + '<path d="M' + (x + bw + gap - 10) + ',104 L' + (x + bw + gap - 6) + ',108 L'
          + (x + bw + gap - 10) + ',112" fill="none" stroke="#b9c2d4" stroke-width="1.4"></path>';
      }
    });
    s += T(18, 196, '本页从第 04 步接起：需要「细胞坐标 + 亚群 + 标记基因」宽表；'
      + '建库、比对、定量请在上游完成。', { size: 9.5, fill: '#7b8496' });
    return svgWrap(W, H, s);
  }

  /* ---------------- 示例数据 ---------------- */
  const DEMO_TYPES = [
    ['CD4 T', ['CD3D', 'CD3E', 'CD4', 'IL7R'], '#4C72B0'],
    ['CD8 T', ['CD3D', 'CD3E', 'CD8A', 'GZMK'], '#DD8452'],
    ['NK', ['NKG7', 'GNLY', 'KLRD1'], '#55A868'],
    ['B', ['MS4A1', 'CD79A', 'CD19'], '#C44E52'],
    ['Mono', ['LYZ', 'CD14', 'FCGR3A', 'CST3'], '#8172B3'],
    ['DC', ['FCER1A', 'CLEC9A', 'CD1C'], '#937860'],
    ['Epi', ['EPCAM', 'KRT18', 'KRT8'], '#DA8BC3'],
    ['Prolif', ['MKI67'], '#7F7F7F'],
  ];
  const DEMO_GENES = ['CD3D', 'CD3E', 'CD4', 'CD8A', 'IL7R', 'GZMK', 'NKG7', 'GNLY', 'KLRD1',
    'MS4A1', 'CD79A', 'CD19', 'LYZ', 'CD14', 'FCGR3A', 'CST3', 'FCER1A', 'CLEC9A', 'CD1C',
    'EPCAM', 'KRT18', 'KRT8',
    'MCM5', 'PCNA', 'TYMS', 'MCM2', 'RRM1', 'MCM4', 'GINS2', 'CDCA7', 'DTL', 'PRIM1', 'UHRF1',
    'HMGB2', 'CDK1', 'NUSAP1', 'UBE2C', 'BIRC5', 'TPX2', 'TOP2A', 'NDC80', 'MKI67', 'CCNB2',
    'ACTB', 'GAPDH', 'B2M'];

  /** 生成可复现的示例：4 样本 × 2 组，8 个亚群，共约 1200 个细胞。 */
  function demoCells() {
    const r = rng(20261123);
    const samples = ['P1', 'P2', 'P3', 'P4'];
    const groupOf = { P1: 'Control', P2: 'Control', P3: 'Treated', P4: 'Treated' };
    // 让 Treated 组的增殖亚群更多，组成比较才有东西可看
    const baseFrac = [0.24, 0.2, 0.12, 0.14, 0.16, 0.05, 0.06, 0.03];
    const rows = [['cell', 'sample', 'group', 'cluster', 'UMAP1', 'UMAP2'].concat(DEMO_GENES).join('\t')];
    let cellNo = 0;
    samples.forEach((sm, si) => {
      const frac = baseFrac.slice();
      if (groupOf[sm] === 'Treated') {
        // 治疗组：增殖亚群与 CD8 T 升高，单核与 CD4 T 下降
        frac[0] *= 0.62; frac[1] *= 1.5; frac[4] *= 0.55; frac[7] *= 3.2;
      }
      const total = frac.reduce((a, b) => a + b, 0);
      DEMO_TYPES.forEach(([type, markers], ti) => {
        // 每个样本再抖 ±18%：否则同组两个样本比例完全一样，SE 恒为 0，图上像「没有变异」
        const nCells = Math.max(8, Math.round(1200 / samples.length * frac[ti] / total * (0.82 + r() * 0.36)));
        // 每个亚群一个离高斯中心，位置固定可复现
        const cx = Math.cos(ti / DEMO_TYPES.length * Math.PI * 2) * (2.6 + (ti % 2) * 0.9);
        const cy = Math.sin(ti / DEMO_TYPES.length * Math.PI * 2) * (2.2 + (ti % 3) * 0.7);
        for (let k = 0; k < nCells; k++) {
          cellNo += 1;
          const x = cx + gauss(r) * 0.42;
          const y = cy + gauss(r) * 0.42;
          // 周期状态：增殖亚群大部分在周期内，其余亚群少量细胞也会进入
          let program = '';
          if (type === 'Prolif') program = r() < 0.52 ? 'S' : 'G2M';
          else if (r() < 0.06) program = r() < 0.5 ? 'S' : 'G2M';
          const vals = DEMO_GENES.map((g) => {
            // 真实单细胞有大量 dropout：非表达基因多数是 0，而不是统一的小背景。
            // 背景如果全为正值，周期打分会在 0 附近对称抖动，一半细胞会被误判成 S/G2M。
            let mu = r() < 0.72 ? 0 : 0.18 + r() * 0.4;
            if (markers.indexOf(g) >= 0) mu = r() < 0.08 ? 0 : 1.7 + r() * 0.9;
            if (program === 'S' && S_GENES.indexOf(g) >= 0) mu = 1.5 + r() * 0.8;
            if (program === 'G2M' && G2M_GENES.indexOf(g) >= 0) mu = 1.5 + r() * 0.8;
            if (/^(ACTB|GAPDH|B2M)$/.test(g)) mu = 2.6 + r() * 0.4;
            const v = mu <= 0 ? 0 : mu + gauss(r) * 0.22;
            return Math.max(0, v).toFixed(2);
          });
          rows.push(['c' + cellNo + '_' + sm, sm, groupOf[sm], type, x.toFixed(3), y.toFixed(3)]
            .concat(vals).join('\t'));
        }
      });
    });
    return rows.join('\n');
  }

  const API = {
    CL_PAL, PHASE_COLOR, S_GENES, G2M_GENES,
    parseCells, composition, proportionStats, clusterMeans, cellCycle, abundanceExpr,
    figUmap, figUmapFacet, figComposition, figProportion, figBubble, figDotplot,
    figViolinGrid, figCellCycleUmap, figCellCycleBar, figPipeline,
    chi2sf, spearman, median, demoCells,
  };
  root.SCEngine = API;
  if (typeof module !== 'undefined' && module.exports) module.exports = API;
})(typeof globalThis !== 'undefined' ? globalThis : this);
