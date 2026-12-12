/* 突变棒棒糖图出图：基因结构条 + 每突变位点一根棒棒糖（纯 SVG，无依赖）
 *
 * 输入：单个基因的 MAF 行（前端已按 Hugo_Symbol 过滤）+ 该基因的蛋白结构域注释。
 * 每根棒棒糖的高度 = 该位点突变总数；棒上的点按突变类型堆叠，颜色区分类型。
 * 同一位点既有 Missense 又有 Truncating 时，按类别依次堆叠（截图里 2+7 显示为 9）。
 */
(function (root) {
  'use strict';

  const CLASS_COLORS = {
    Missense: '#C77CAF',
    Truncating: '#D4DB6B',
    Inframe: '#F0A9B8',
    Other: '#9AA3B2',
  };
  const CLASS_ORDER = ['Truncating', 'Missense', 'Inframe', 'Other'];

  const DEFAULT_STYLE = {
    width: 760,
    height: 560,
    dotSize: 3.2,
    lineWidth: 0.9,
    lineColor: '#8E97A6',
    domainColors: ['#9AA3B2', '#F4A6A6', '#A9C7E8', '#F2C878', '#B9DCB0', '#C7B8EA'],
    domainH: 16,
    domainFontSize: 8,
    axisSize: 11,
    labelSize: 10,
    title: '',
    titleSize: 17,
    showLegend: true,
    showDomain: true,
    gridY: true,
    xLabel: 'Amino acid position',
    yLabel: 'Mutation count',
    font: 'Arial',
    background: '#FFFFFF',
    margins: { left: 56, right: 150, top: 30, bottom: 80 },
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function family(f) { return '"' + (f || 'Arial') + '", "Microsoft YaHei", "PingFang SC", sans-serif'; }
  function r1(v) { return Math.round(v * 10) / 10; }
  function T(x, y, text, o) {
    o = o || {};
    return '<text x="' + r1(x) + '" y="' + r1(y) + '"'
      + ' font-family="' + esc(family(o.font)) + '" font-size="' + (o.size || 10) + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + ' fill="' + esc(o.fill || '#333') + '"'
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + (o.rotate ? ' transform="rotate(' + r1(o.rotate) + ' ' + r1(x) + ' ' + r1(y) + ')"' : '')
      + '>' + esc(text) + '</text>';
  }
  function textW(s, size) {
    let w = 0;
    for (const ch of String(s)) w += /[\u3400-\u9FFF]/.test(ch) ? size : size * 0.55;
    return w;
  }
  function fitText(s, size, maxW) {
    s = String(s || '');
    if (textW(s, size) <= maxW) return s;
    let out = '';
    for (const ch of s) {
      if (textW(out + ch + '…', size) > maxW) break;
      out += ch;
    }
    return out + '…';
  }
  function niceTicks(min, max, n) {
    n = n || 5;
    if (!isFinite(min) || !isFinite(max) || min === max) { min = 0; max = (max || 1) * 1.2; }
    const raw = (max - min) / n;
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const k = raw / mag;
    const step = (k >= 7.5 ? 10 : k >= 3.5 ? 5 : k >= 1.5 ? 2 : 1) * mag;
    const lo = 0, hi = Math.ceil(max / step) * step;
    const ticks = [];
    for (let v = lo; v <= hi + step / 2; v += step) ticks.push(Math.abs(v) < 1e-9 ? 0 : v);
    return { ticks, lo, hi, step };
  }
  function fmtNum(v, step) { return step >= 1 ? String(Math.round(v)) : v.toFixed(step >= 0.1 ? 1 : 2); }

  /* ------------------------------ MAF 解析 ------------------------------ */
  const REQUIRED = ['Hugo_Symbol', 'Start_Position', 'Variant_Classification', 'HGVSp_Short'];

  function parseMaf(text) {
    const lines = String(text || '').replace(/^\ufeff/, '').split(/\r?\n/);
    let header = null;
    const rows = [];
    for (const line of lines) {
      if (!line.trim() || line[0] === '#') continue;      // MAF 的注释行以 # 开头
      const cells = line.split('\t').map((s) => s.trim());
      if (!header) { header = cells; continue; }
      const obj = {};
      header.forEach((h, i) => { obj[h] = cells[i] == null ? '' : cells[i]; });
      rows.push(obj);
    }
    if (!header) throw new Error('文件为空或不是 MAF');
    const missing = REQUIRED.filter((c) => header.indexOf(c) < 0);
    if (missing.length) throw new Error('MAF 缺少必需列：' + missing.join(', '));
    return rows;
  }

  /* 变异分类 → 三类（对齐 g3viz / maftools 的 Mutation_Class） */
  function classify(vc) {
    const s = String(vc || '').toLowerCase();
    if (!s) return 'Other';
    if (s.indexOf('missense') >= 0) return 'Missense';
    if (s.indexOf('nonsense') >= 0 || s.indexOf('frame_shift') >= 0 || s.indexOf('splice') >= 0
      || s.indexOf('nonstop') >= 0 || s.indexOf('translation_start') >= 0) return 'Truncating';
    if (s.indexOf('in_frame') >= 0) return 'Inframe';
    return 'Other';   // Silent / Intron / UTR 等，默认不进图（可在参数里打开）
  }

  /* p.E11K / p.Q52* / p.X33_splice → 11 / 52 / 33 */
  function posFromHgvsp(hgvsp) {
    const m = /p\.[A-Za-z*]?(\d+)/.exec(String(hgvsp || ''));
    return m ? Number(m[1]) : null;
  }

  /* 全量 MAF → {genes:[{gene, n, nSites}], byGene} */
  function groupByGene(rows, opts) {
    const keepOther = !!(opts && opts.keepOther);
    const byGene = new Map();
    let skipped = 0;
    rows.forEach((r) => {
      const gene = String(r.Hugo_Symbol || '').trim();
      if (!gene) return;
      const cls = classify(r.Variant_Classification);
      if (cls === 'Other' && !keepOther) { skipped += 1; return; }
      const pos = posFromHgvsp(r.HGVSp_Short);
      if (!pos) { skipped += 1; return; }
      if (!byGene.has(gene)) byGene.set(gene, new Map());
      const sites = byGene.get(gene);
      if (!sites.has(pos)) sites.set(pos, { Missense: 0, Truncating: 0, Inframe: 0, Other: 0 });
      sites.get(pos)[cls] += 1;
    });
    const genes = [];
    byGene.forEach((sites, gene) => {
      let n = 0;
      sites.forEach((c) => { n += c.Missense + c.Truncating + c.Inframe + c.Other; });
      genes.push({ gene, n, nSites: sites.size });
    });
    genes.sort((a, b) => b.n - a.n);
    return { genes, byGene, skipped };
  }

  /* 单基因 → 绘图数据 */
  function pickGene(grouped, gene) {
    const sites = grouped.byGene.get(gene) || new Map();
    const list = [];
    const totals = { Missense: 0, Truncating: 0, Inframe: 0, Other: 0 };
    sites.forEach((c, pos) => {
      const total = c.Missense + c.Truncating + c.Inframe + c.Other;
      list.push({ pos, counts: c, total });
      CLASS_ORDER.forEach((k) => { totals[k] += c[k] || 0; });
    });
    list.sort((a, b) => a.pos - b.pos);
    const maxPos = list.length ? Math.max.apply(null, list.map((s) => s.pos)) : 1;
    const maxCount = list.length ? Math.max.apply(null, list.map((s) => s.total)) : 1;
    return { gene, sites: list, totals, maxPos, maxCount, nMut: list.reduce((a, s) => a + s.total, 0) };
  }

  /* ------------------------------ 渲染 ------------------------------ */
  function render(data, domain, style) {
    style = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(460, Number(style.width) || 1000);
    const H = Math.max(300, Number(style.height) || 560);
    const m = Object.assign({}, DEFAULT_STYLE.margins, style.margins || {});
    const legendW = style.showLegend ? m.right : 16;
    const head = '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '">';
    if (!data || !data.sites.length) {
      return head + '<rect width="' + W + '" height="' + H + '" fill="' + esc(style.background) + '"/>'
        + T(W / 2, H / 2, '这个基因没有可绘制的突变', { size: 13, anchor: 'middle', fill: '#999', font: style.font }) + '</svg>';
    }

    /* 颜色可在样式页覆盖：style.classColors 优先于内置常量 */
    const COLOR = Object.assign({}, CLASS_COLORS, style.classColors || {});
    const titleH = style.title ? 32 : 0;
    const protLen = (domain && domain.length) || Math.max(data.maxPos, 1) * 1.06;
    const xHi = Math.max(protLen, data.maxPos) * 1.02;
    const tkX = niceTicks(0, xHi, 6);
    const tkY = niceTicks(0, data.maxCount, 5);

    const plotX = m.left;
    const plotY = m.top + titleH;
    const plotW = W - m.left - legendW;
    const plotH = H - plotY - m.bottom;
    const barY = plotY + plotH + 8;          // 基因结构条
    const barH = style.showDomain ? style.domainH : 0;
    const yBase = plotY + plotH;             // y=0 的基线

    const X = (p) => plotX + (p / tkX.hi) * plotW;
    const Y = (c) => yBase - (c / tkY.hi) * plotH;

    const p = [];
    p.push(head);
    p.push('<rect width="' + W + '" height="' + H + '" fill="' + esc(style.background) + '"/>');
    if (style.title) p.push(T(W / 2, 22, style.title, { size: style.titleSize, weight: 600, anchor: 'middle', font: style.font }));

    /* y 网格 */
    tkY.ticks.forEach((t) => {
      const y = Y(t);
      if (style.gridY && t > 0) {
        p.push('<line x1="' + plotX + '" y1="' + r1(y) + '" x2="' + r1(plotX + plotW) + '" y2="' + r1(y)
          + '" stroke="#EDEDED" stroke-width="0.8"/>');
      }
      p.push(T(plotX - 8, y + 4, fmtNum(t, tkY.step), { size: style.axisSize, anchor: 'end', fill: '#555', font: style.font }));
    });
    p.push('<text x="16" y="' + r1(plotY + plotH / 2) + '" font-family="' + esc(family(style.font))
      + '" font-size="' + (style.axisSize + 1) + '" fill="#333" text-anchor="middle" transform="rotate(-90 16 '
      + r1(plotY + plotH / 2) + ')">' + esc(style.yLabel) + '</text>');

    /* 轴 */
    p.push('<line x1="' + plotX + '" y1="' + r1(yBase) + '" x2="' + r1(plotX + plotW) + '" y2="' + r1(yBase)
      + '" stroke="#333" stroke-width="1"/>');

    /* 棒棒糖 */
    const dotR = style.dotSize;
    data.sites.forEach((s) => {
      const x = X(s.pos);
      p.push('<line x1="' + r1(x) + '" y1="' + r1(yBase) + '" x2="' + r1(x) + '" y2="' + r1(Y(s.total))
        + '" stroke="' + esc(style.lineColor) + '" stroke-width="' + style.lineWidth + '"/>');
      let level = 0;
      CLASS_ORDER.forEach((k) => {
        const n = s.counts[k] || 0;
        for (let i = 0; i < n; i++) {
          level += 1;
          p.push('<circle cx="' + r1(x) + '" cy="' + r1(Y(level)) + '" r="' + dotR
            + '" fill="' + COLOR[k] + '" stroke="#FFFFFF" stroke-width="0.5"><title>'
            + esc(data.gene + ' p.' + s.pos + ' · ' + k + ' · 累计 ' + level + ' 个突变') + '</title></circle>');
        }
      });
    });

    /* 基因结构条 */
    if (style.showDomain) {
      const x0 = X(0), x1 = X(protLen);
      p.push('<rect x="' + r1(x0) + '" y="' + r1(barY) + '" width="' + r1(x1 - x0) + '" height="' + barH
        + '" fill="#BFC4CE" stroke="#9AA3B2" stroke-width="0.6"/>');
      const doms = (domain && domain.domains) || [];
      doms.forEach((d, i) => {
        const dx0 = X(Math.max(0, d.start)), dx1 = X(Math.min(protLen, d.end));
        const color = style.domainColors[i % style.domainColors.length];
        p.push('<rect x="' + r1(dx0) + '" y="' + r1(barY) + '" width="' + r1(Math.max(dx1 - dx0, 1))
          + '" height="' + barH + '" fill="' + color + '" stroke="#FFFFFF" stroke-width="0.6"><title>'
          + esc(d.name + '：' + d.start + '–' + d.end) + '</title></rect>');
        const label = fitText(d.name, style.domainFontSize, Math.max(dx1 - dx0 - 4, 0));
        if (label && textW(label, style.domainFontSize) > 12) {
          p.push(T((dx0 + dx1) / 2, barY + barH / 2 + style.domainFontSize * 0.36, label,
            { size: style.domainFontSize, anchor: 'middle', fill: '#2B2B2B', font: style.font }));
        }
      });
    }

    /* x 轴刻度 */
    const xTickY = barY + barH + 20;
    tkX.ticks.forEach((t) => {
      p.push(T(X(t), xTickY, fmtNum(t, tkX.step),
        { size: style.axisSize, anchor: 'middle', fill: '#555', font: style.font }));
    });
    p.push(T(plotX + plotW / 2, xTickY + 26, style.xLabel,
      { size: style.axisSize + 1, anchor: 'middle', fill: '#333', font: style.font }));

    /* 图例：突变类型（带计数） */
    if (style.showLegend) {
      let lx = W - legendW + 12;
      let ly = plotY + 6;
      p.push(T(lx, ly, 'Mutation_Class', { size: style.labelSize + 1, weight: 600, font: style.font }));
      ly += 18;
      const totalAll = CLASS_ORDER.reduce((a, k) => a + (data.totals[k] || 0), 0);
      CLASS_ORDER.forEach((k) => {
        const n = data.totals[k] || 0;
        if (!n) return;
        p.push('<circle cx="' + r1(lx + 4) + '" cy="' + r1(ly - 3.5) + '" r="3.6" fill="' + COLOR[k]
          + '" stroke="#fff" stroke-width="0.6"/>');
        p.push(T(lx + 13, ly, k + '(' + n + ')', { size: style.labelSize, fill: '#333', font: style.font }));
        ly += 16;
      });
      ly += 4;
      p.push(T(lx, ly, '合计 ' + totalAll + ' 个突变', { size: style.labelSize - 0.5, fill: '#666', font: style.font }));
      ly += 16;
      p.push(T(lx, ly, '位点数 ' + data.sites.length, { size: style.labelSize - 0.5, fill: '#666', font: style.font }));
    }

    p.push('</svg>');
    return p.join('');
  }

  function toCsv(data) {
    const head = 'gene,aa_pos,total,Missense,Truncating,Inframe,Other';
    return [head].concat(data.sites.map((s) => [data.gene, s.pos, s.total,
      s.counts.Missense, s.counts.Truncating, s.counts.Inframe, s.counts.Other].join(','))).join('\n');
  }

  root.LP = {
    DEFAULT_STYLE: DEFAULT_STYLE, CLASS_COLORS: CLASS_COLORS, CLASS_ORDER: CLASS_ORDER,
    parseMaf: parseMaf, classify: classify, groupByGene: groupByGene, pickGene: pickGene,
    render: render, toCsv: toCsv,
  };
})(typeof window !== 'undefined' ? window : globalThis);
