/* 基因突变瀑布图（Oncoplot）出图：MAF → 基因×样本矩阵 + TMB 条 + 右侧频率条
 *
 * 输入：MAF 行（需 Hugo_Symbol、Tumor_Sample_Barcode、Variant_Classification）
 *      可选生存表（样本、组别、时间、事件）——只取组别画顶部注释条，不在这里做生存分析。
 *
 * 与「基因突变热图」的分工：
 *   热图吃的是已整理好的矩阵（格内写类型名）；
 *   本图吃原始 MAF，自动按突变样本数挑 top N 基因、自动排样本、自动算 TMB 与频率。
 */
(function (root) {
  'use strict';

  const TYPE_COLORS = {
    Missense_Mutation: '#E23B2E',
    Nonsense_Mutation: '#8E2B20',
    Frame_Shift_Del: '#F0A03C',
    Frame_Shift_Ins: '#4C9A2A',
    In_Frame_Del: '#6BAED6',
    In_Frame_Ins: '#7BC96F',
    Splice_Site: '#7D6BB0',
    Multi_Hit: '#2B2B2B',
    Nonstop_Mutation: '#B5651D',
    Translation_Start_Site: '#C0392B',
  };

  const DEFAULT_STYLE = {
    width: 760,
    height: 600,
    topN: 10,
    sortSamples: 'count',    // count=按突变数降序 | name=按样本名 | input=输入顺序
    cellW: 0,
    cellH: 0,
    minCellW: 4,
    minCellH: 8,
    tmbH: 28,
    groupH: 10,
    showTmb: true,
    showGroup: true,
    showPct: true,
    pctDigits: 0,
    geneFontSize: 9,
    axisSize: 9,
    legendSize: 9,
    titleSize: 11,
    title: '',               // 留空自动用 "Altered in X (Y%) of Z samples."
    font: 'Arial',
    background: '#FFFFFF',
    tmbColor: '#4CAF50',
    emptyColor: '#F7F7F7',
    typePalette: [],
    groupColors: ['#4C72B0', '#D6403A', '#4C9A2A', '#F2C14E', '#7D6BB0', '#8A93A6'],
    margins: { left: 76, right: 128, top: 22, bottom: 58 },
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
      + ' font-family="' + esc(family(o.font)) + '" font-size="' + (o.size || 9) + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + ' fill="' + esc(o.fill || '#333') + '"'
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + '>' + esc(text) + '</text>';
  }
  function textW(s, size) {
    let w = 0;
    for (const ch of String(s)) w += /[\u3400-\u9FFF]/.test(ch) ? size : size * 0.55;
    return w;
  }

  /* ------------------------------ 解析 ------------------------------ */
  function parseMaf(text) {
    const lines = String(text || '').replace(/^\ufeff/, '').split(/\r?\n/);
    let header = null;
    const rows = [];
    for (const line of lines) {
      if (!line.trim() || line[0] === '#') continue;
      const cells = line.split('\t').map((s) => s.trim());
      if (!header) { header = cells; continue; }
      const obj = {};
      header.forEach((h, i) => { obj[h] = cells[i] == null ? '' : cells[i]; });
      rows.push(obj);
    }
    if (!header) throw new Error('文件为空或不是 MAF');
    const need = ['Hugo_Symbol', 'Variant_Classification'];
    const miss = need.filter((c) => header.indexOf(c) < 0);
    if (miss.length) throw new Error('MAF 缺少必需列：' + miss.join(', '));
    if (header.indexOf('Tumor_Sample_Barcode') < 0) {
      throw new Error('MAF 缺少 Tumor_Sample_Barcode 列：瀑布图必须知道每条突变属于哪个样本');
    }
    return rows;
  }

  function parseSurvival(text) {
    const lines = String(text || '').replace(/^\ufeff/, '').split(/\r?\n/).filter((l) => l.trim());
    if (lines.length < 2) return {};
    const head = lines[0].split(/\t|,/).map((s) => s.trim());
    const iS = head.findIndex((h) => /sample|样本|barcode|id/i.test(h));
    const iG = head.findIndex((h) => /group|组|class/i.test(h));
    const out = {};
    if (iS < 0 || iG < 0) return out;
    lines.slice(1).forEach((l) => {
      const c = l.split(/\t|,/).map((s) => s.trim());
      if (c[iS]) out[c[iS]] = c[iG] || '';
    });
    return out;
  }

  /* MAF → 结构；topN 基因按突变样本数排序 */
  function build(rows, opts) {
    opts = opts || {};
    const topN = Math.max(1, Math.min(60, Number(opts.topN) || 10));
    const groupOf = opts.groupOf || {};
    const geneSamples = new Map();     // gene → Set(sample)
    const geneTypeCount = new Map();   // gene → {type: nMut}
    const sampleMut = new Map();       // sample → nMut
    const cellMap = new Map();         // "gene\u0001sample" → [types]

    rows.forEach((r) => {
      const gene = String(r.Hugo_Symbol || '').trim();
      const smp = String(r.Tumor_Sample_Barcode || '').trim();
      const vc = String(r.Variant_Classification || '').trim();
      if (!gene || !smp || !vc) return;
      if (!geneSamples.has(gene)) { geneSamples.set(gene, new Set()); geneTypeCount.set(gene, {}); }
      geneSamples.get(gene).add(smp);
      const tc = geneTypeCount.get(gene);
      tc[vc] = (tc[vc] || 0) + 1;
      sampleMut.set(smp, (sampleMut.get(smp) || 0) + 1);
      const key = gene + '\u0001' + smp;
      if (!cellMap.has(key)) cellMap.set(key, []);
      cellMap.get(key).push(vc);
    });

    const genes = Array.from(geneSamples.keys())
      .map((g) => ({ gene: g, n: geneSamples.get(g).size, types: geneTypeCount.get(g) }))
      .sort((a, b) => b.n - a.n || a.gene.localeCompare(b.gene, 'en'))
      .slice(0, topN);

    const allSamples = Array.from(sampleMut.keys());
    const altered = allSamples.length;
    // 只保留在 top 基因里有突变的样本（其余样本对这张图无信息）
    const keep = new Set();
    genes.forEach((g) => geneSamples.get(g.gene).forEach((s) => keep.add(s)));
    return {
      genes, samples: allSamples, keep, cellMap, sampleMut, groupOf,
      nSamplesTotal: new Set(rows.map((r) => String(r.Tumor_Sample_Barcode || '').trim())).size,
      altered,
      pct: altered / Math.max(new Set(rows.map((r) => String(r.Tumor_Sample_Barcode || '').trim())).size, 1),
    };
  }

  /* ------------------------------ 渲染 ------------------------------ */
  function render(d, style) {
    style = Object.assign({}, DEFAULT_STYLE, style || {});
    const s = style;
    const W = Math.max(460, Number(s.width) || 1000);
    const H = Math.max(300, Number(s.height) || 600);
    const m = Object.assign({}, DEFAULT_STYLE.margins, s.margins || {});
    const head = '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '">';
    if (!d || !d.genes.length) return head + '</svg>';

    const types = Object.keys(TYPE_COLORS);
    const palette = (s.typePalette && s.typePalette.length) ? s.typePalette : null;
    const seen = [];
    d.genes.forEach((g) => Object.keys(g.types).forEach((t) => { if (seen.indexOf(t) < 0) seen.push(t); }));
    seen.sort((a, b) => a.localeCompare(b, 'en'));
    const colorOf = (t) => palette ? palette[Math.max(0, seen.indexOf(t)) % palette.length]
      : (TYPE_COLORS[t] || '#9AA3B2');

    /* 样本顺序 */
    let samples = d.samples.filter((x) => d.keep.has(x));
    if (s.sortSamples === 'count') samples = samples.slice().sort((a, b) => (d.sampleMut.get(b) || 0) - (d.sampleMut.get(a) || 0));
    else if (s.sortSamples === 'name') samples = samples.slice().sort((a, b) => a.localeCompare(b, 'en'));

    const hasGroup = s.showGroup && Object.keys(d.groupOf || {}).length > 0
      && samples.some((x) => d.groupOf[x]);
    const groupCats = [];
    if (hasGroup) samples.forEach((x) => {
      const g = d.groupOf[x];
      if (g && groupCats.indexOf(g) < 0) groupCats.push(g);
    });

    const nG = d.genes.length, nS = samples.length;
    const titleH = 20;
    const topH = (s.showTmb ? s.tmbH : 0) + (hasGroup ? s.groupH + 4 : 0);
    const plotX = m.left;
    const plotY = m.top + titleH + topH + 6;
    const plotW = W - m.left - m.right;
    const plotH = H - plotY - m.bottom;
    const cw = s.cellW > 0 ? s.cellW : Math.max(s.minCellW, Math.min(24, plotW / Math.max(nS, 1)));
    const chh = s.cellH > 0 ? s.cellH : Math.max(s.minCellH, Math.min(46, plotH / Math.max(nG, 1)));
    const gridW = cw * nS;

    const p = [];
    p.push(head);
    p.push('<rect width="' + W + '" height="' + H + '" fill="' + esc(s.background) + '"/>');

    /* 标题：Altered in X (Y%) of Z samples. */
    const title = s.title || ('Altered in ' + d.altered + ' (' + (d.pct * 100).toFixed(2) + '%) of '
      + d.nSamplesTotal + ' samples.');
    p.push(T(W / 2, m.top - 2, title, { size: s.titleSize, weight: 600, anchor: 'middle', font: s.font }));

    /* TMB 条 */
    let ty = m.top + titleH;
    if (s.showTmb) {
      const maxMut = Math.max.apply(null, samples.map((x) => d.sampleMut.get(x) || 1).concat([1]));
      p.push(T(plotX - 4, ty + s.tmbH / 2 + 3, 'TMB', { size: s.axisSize - 1, anchor: 'end', fill: '#666', font: s.font }));
      samples.forEach((smp, k) => {
        const n = d.sampleMut.get(smp) || 0;
        const h = Math.max(0.6, (n / maxMut) * (s.tmbH - 2));
        p.push('<rect x="' + r1(plotX + k * cw) + '" y="' + r1(ty + s.tmbH - h) + '" width="' + r1(Math.max(cw - 0.4, 1))
          + '" height="' + r1(h) + '" fill="' + esc(s.tmbColor) + '"><title>'
          + esc(smp + '：' + n + ' 个突变') + '</title></rect>');
      });
      ty += s.tmbH;
    }

    /* 分组注释条 */
    if (hasGroup) {
      ty += 4;
      samples.forEach((smp, k) => {
        const g = d.groupOf[smp];
        const color = g ? s.groupColors[groupCats.indexOf(g) % s.groupColors.length] : '#EEEEEE';
        p.push('<rect x="' + r1(plotX + k * cw) + '" y="' + r1(ty) + '" width="' + r1(Math.max(cw - 0.4, 1))
          + '" height="' + s.groupH + '" fill="' + color + '"><title>' + esc(smp + '：' + (g || '—')) + '</title></rect>');
      });
      p.push(T(plotX - 4, ty + s.groupH / 2 + 3, 'Group', { size: s.axisSize - 1, anchor: 'end', fill: '#666', font: s.font }));
      ty += s.groupH;
    }

    /* 矩阵 */
    const cellIndex = new Map(samples.map((x, k) => [x, k]));
    d.genes.forEach((g, i) => {
      const y = plotY + i * chh;
      p.push(T(plotX - 4, y + chh / 2 + s.geneFontSize * 0.36, g.gene, {
        size: s.geneFontSize, anchor: 'end', fill: '#222', font: s.font,
      }));
      samples.forEach((smp, k) => {
        const arr = d.cellMap.get(g.gene + '\u0001' + smp);
        const x = plotX + k * cw;
        if (!arr || !arr.length) {
          if (s.emptyColor) {
            p.push('<rect x="' + r1(x) + '" y="' + r1(y) + '" width="' + r1(cw) + '" height="' + r1(chh)
              + '" fill="' + esc(s.emptyColor) + '"/>');
          }
          return;
        }
        /* 同一格多个突变：按类型并排细条（maftools 的做法） */
        const bw = cw / arr.length;
        arr.forEach((t, j) => {
          p.push('<rect x="' + r1(x + j * bw) + '" y="' + r1(y) + '" width="' + r1(Math.max(bw, 0.8))
            + '" height="' + r1(chh) + '" fill="' + colorOf(t) + '"><title>'
            + esc(g.gene + ' · ' + smp + '：' + arr.join(' + ')) + '</title></rect>');
        });
      });
    });

    /* 右侧：该基因的突变样本数 + 百分比 */
    d.genes.forEach((g, i) => {
      const y = plotY + i * chh;
      const barMax = plotW * 0.12;
      const w = (g.n / Math.max(nS, 1)) * (m.right - 52);
      p.push('<rect x="' + r1(plotX + gridW + 6) + '" y="' + r1(y + chh * 0.18) + '" width="' + r1(Math.max(w, 0.8))
        + '" height="' + r1(chh * 0.64) + '" fill="#4C4C4C"/>');
      if (s.showPct) {
        p.push(T(plotX + gridW + 6 + Math.max(w, 0.8) + 4, y + chh / 2 + 3,
          Math.round((g.n / Math.max(nS, 1)) * 100) + '%', { size: s.axisSize - 1, fill: '#333', font: s.font }));
      }
    });
    p.push(T(plotX + gridW + 6 + (m.right - 52) / 2, plotY - 16, 'No. of samples',
      { size: s.axisSize - 1, anchor: 'middle', fill: '#666', font: s.font }));
    p.push(T(plotX + gridW + 6, plotY - 4, '0', { size: s.axisSize - 2, anchor: 'middle', fill: '#888', font: s.font }));

    /* 图例（底部，两行：类型 + 分组） */
    let ly = plotY + nG * chh + 16;
    let lx = plotX;
    seen.forEach((t) => {
      const w = textW(t, s.legendSize) + 16;
      if (lx + w > W - 20) { lx = plotX; ly += 14; }
      p.push('<rect x="' + r1(lx) + '" y="' + r1(ly - 7) + '" width="9" height="9" rx="1" fill="' + colorOf(t) + '"/>');
      p.push(T(lx + 12, ly, t, { size: s.legendSize, fill: '#333', font: s.font }));
      lx += w + 8;
    });
    if (hasGroup) {
      lx = plotX;
      ly += 15;
      groupCats.forEach((c, i) => {
        const w = textW(c, s.legendSize) + 16;
        if (lx + w > W - 20) { lx = plotX; ly += 14; }
        p.push('<rect x="' + r1(lx) + '" y="' + r1(ly - 7) + '" width="9" height="9" rx="1" fill="'
          + s.groupColors[i % s.groupColors.length] + '"/>');
        p.push(T(lx + 12, ly, c, { size: s.legendSize, fill: '#333', font: s.font }));
        lx += w + 8;
      });
    }

    p.push('</svg>');
    return p.join('');
  }

  function toCsv(d) {
    const head = ['Gene', 'nSamples', 'pct'].concat(Object.keys(d.genes[0] && d.genes[0].types || {}));
    const lines = ['gene,n_samples,pct,types'];
    d.genes.forEach((g) => {
      lines.push([g.gene, g.n, (g.n / Math.max(d.altered, 1)).toFixed(4),
        Object.keys(g.types).map((k) => k + ':' + g.types[k]).join('|')].join(','));
    });
    return lines.join('\n');
  }

  root.OP = {
    DEFAULT_STYLE: DEFAULT_STYLE, TYPE_COLORS: TYPE_COLORS,
    parseMaf: parseMaf, parseSurvival: parseSurvival, build: build, render: render, toCsv: toCsv,
  };
})(typeof window !== 'undefined' ? window : globalThis);
