/* GO 富集（基因版）出图：柱状图 / 气泡图 / 和弦图 / 圈图 + 结果表
 *
 * 行结构与 KEGG 富集一致（compounds 放叶子节点），柱/气泡/圈图复用 KG；
 * 和弦图复用 DO.figChord（只依赖 name/hits/symbols）。
 * GO 比 KEGG 多一个 BP/CC/MF 分类，所以默认按分类上色。
 */
(function (root) {
  'use strict';

  const ASPECT_COLORS = { BP: '#C0392B', CC: '#2C5F9E', MF: '#2E8B57' };

  const DEFAULTS = Object.assign({}, (typeof KG !== 'undefined' ? KG.DEFAULT_STYLE : {}), {
    width: 760,
    height: 720,
    maxItems: 20,        // 柱/气泡/圈图条数（平台默认 p 值前 20）
    networkTop: 5,       // 和弦图术语数（平台默认 p 值前 5）
    chordGenes: 30,
    chordRing: 13,
    title: '',
    unitLabel: 'GO 术语',
    colorBy: 'aspect',   // aspect=按 BP/CC/MF | padj=按显著性 | fc=按平均 log2FC | none=单色
    aspectColors: ASPECT_COLORS,
    fcCap: 2,
    colorUp: '#C0392B',
    colorDown: '#2C5F9E',
    leafLabel: true,
  });

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }

  function asKegg(res) {
    const rows = (res && res.rows) || [];
    return Object.assign({}, res, {
      rows: rows.map((r) => Object.assign({}, r, {
        compounds: r.symbols || r.compounds || [],
      })),
    });
  }

  function fcCapFor(res, st) {
    if (st.fcCapAuto === false) return st.fcCap;
    const rows = ((res && res.rows) || []).slice(0, Math.max(3, st.maxItems || 20));
    const m = Math.max.apply(null, rows.map((r) => Math.abs(r.meanFC || 0)).concat([0]));
    return Math.max(0.1, Math.min(st.fcCap || 2, m || 1));
  }

  /* 三类 + 显著性/FC 的图例：KG 的柱状图本身不画色标，这里补上，否则读者猜不到颜色含义 */
  function appendLegend(svg, st, res) {
    const W = Math.round(st.width);
    const x = W - 150, y = st.title ? 74 : 46;
    const line = (dy, color, text) => '<rect x="' + x + '" y="' + (y + dy - 8) + '" width="10" height="10" rx="2" fill="'
      + color + '"/><text x="' + (x + 15) + '" y="' + (y + dy) + '" font-family="Arial, sans-serif"'
      + ' font-size="11" fill="#4A5262">' + esc(text) + '</text>';
    let g = '';
    if (st.colorBy === 'aspect') {
      g = line(0, st.aspectColors.BP, 'BP 生物学过程')
        + line(15, st.aspectColors.CC, 'CC 细胞组分')
        + line(30, st.aspectColors.MF, 'MF 分子功能');
    } else if (st.colorBy === 'fc') {
      g = line(0, st.colorUp || '#C0392B', '通路/术语上调')
        + line(15, st.colorDown || '#2C5F9E', '通路/术语下调')
        + '<text x="' + x + '" y="' + (y + 34) + '" font-family="Arial, sans-serif" font-size="10"'
        + ' fill="#8b94a5">饱和度 ∝ |平均 log2FC|</text>';
    } else {
      return svg;
    }
    return svg.replace('</svg>', g + '</svg>');
  }

  function prep(res, style) {
    const st = Object.assign({}, DEFAULTS, style || {});
    if (st.colorBy === 'fc') st.fcCap = fcCapFor(res, st);
    return st;
  }
  function withLegendLabel(st) {
    return Object.assign({}, st, {
      legendColorLabel: st.colorBy === 'fc' ? '平均 log2FC' : '−log10(padj)',
    });
  }

  function figBar(res, style) {
    const st = prep(res, style);
    return appendLegend(KG.figBar(asKegg(res), withLegendLabel(st)), st, res);
  }
  function figBubble(res, style) {
    const st = prep(res, style);
    return KG.figBubble(asKegg(res), withLegendLabel(st));
  }
  function figCircle(res, style) {
    const st = prep(res, style);
    return KG.figCircle(asKegg(res), Object.assign({ unitLabel: DEFAULTS.unitLabel }, withLegendLabel(st)));
  }
  function figChord(res, style) {
    const st = Object.assign({}, DEFAULTS, style || {});
    if (typeof DO !== 'undefined' && DO.figChord) return DO.figChord(res, st);
    return KG.figNetwork(asKegg(res), st);
  }

  function tableCsv(res) {
    const head = ['GOID', 'term', 'aspect', 'hits', 'term_size', 'GeneRatio', 'BgRatio', 'RichFactor',
      'pvalue', 'padj', 'nUp', 'nDown', 'mean_log2FC', 'genes', 'ensembl'];
    const body = ((res && res.rows) || []).map((r) => [
      r.id, '"' + String(r.name).replace(/"/g, '""') + '"', r.aspect,
      r.hits, r.size, r.geneRatio, r.bgRatio, r.richFactor.toFixed(4),
      r.p.toExponential(3), r.padj.toExponential(3),
      r.nUp == null ? '' : r.nUp, r.nDown == null ? '' : r.nDown,
      r.meanFC == null ? '' : r.meanFC.toFixed(3),
      '"' + (r.symbols || []).join(' ') + '"',
      '"' + (r.ensembl || []).filter(Boolean).join(' ') + '"',
    ].join(','));
    return '\ufeff' + [head.join(',')].concat(body).join('\n');
  }

  root.GG = { figBar, figBubble, figChord, figCircle, tableCsv, DEFAULTS, ASPECT_COLORS, asKegg };
})(typeof globalThis !== 'undefined' ? globalThis : this);
