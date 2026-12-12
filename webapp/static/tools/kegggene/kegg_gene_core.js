/* KEGG 通路富集（基因版）出图：柱状图 / 气泡图 / 和弦图 / 圈图 + 结果表
 *
 * 行结构与 KEGG 代谢物富集一致（compounds 放叶子节点），所以柱/气泡/圈图直接复用 KG；
 * 和弦图复用 DO 那一张（DO.figChord 只依赖 name/hits/symbols，与本体无关）。
 */
(function (root) {
  'use strict';

  const DEFAULTS = Object.assign({}, (typeof KG !== 'undefined' ? KG.DEFAULT_STYLE : {}), {
    width: 760,
    height: 700,
    maxItems: 20,
    networkTop: 5,       // 和弦图的通路数（平台默认 p 值前 5）
    chordGenes: 30,
    chordRing: 13,
    title: '',
    unitLabel: '通路',
    colorBy: 'padj',     // padj=按显著性 | fc=按平均 log2FC | none=单色
    fcCap: 2,            // |log2FC| 达到该值时颜色饱和
    colorUp: '#C0392B',
    colorDown: '#2C5F9E',
    legendColorLabel: '',
    leafLabel: true,
  });

  function asKegg(res) {
    const rows = (res && res.rows) || [];
    return Object.assign({}, res, {
      rows: rows.map((r) => Object.assign({}, r, {
        compounds: r.symbols || r.compounds || [],
      })),
    });
  }

  /* 平均 log2FC 通常在 ±0.5 以内，用固定 fcCap=2 会让整张图接近白色；
   * 所以默认按当前展示行的最大 |meanFC| 自适应，颜色才分得开。 */
  function fcCapFor(res, st) {
    if (st.fcCapAuto === false) return st.fcCap;
    const rows = ((res && res.rows) || []).slice(0, Math.max(3, st.maxItems || 20));
    const m = Math.max.apply(null, rows.map((r) => Math.abs(r.meanFC || 0)).concat([0]));
    return Math.max(0.1, Math.min(st.fcCap || 2, m || 1));
  }

  /* 柱状图没有色标，按 log2FC 上色时补一个小图例，否则读者不知道红蓝代表什么 */
  function appendFcLegend(svg, st) {
    const W = Math.round(st.width), H = Math.round(st.height);
    const x = W - 148, y = st.title ? 74 : 46;
    const item = (dy, color, text) => '<rect x="' + x + '" y="' + (y + dy - 8) + '" width="10" height="10" rx="2" fill="' + color
      + '"/><text x="' + (x + 15) + '" y="' + (y + dy) + '" font-family="Arial, sans-serif"'
      + ' font-size="11" fill="#4A5262">' + text + '</text>';
    const legend = item(0, st.colorUp || '#C0392B', '通路上调')
      + item(15, st.colorDown || '#2C5F9E', '通路下调')
      + '<text x="' + x + '" y="' + (y + 34) + '" font-family="Arial, sans-serif"'
      + ' font-size="10" fill="#8b94a5">饱和度 ∝ |平均 log2FC|</text>';
    return svg.replace('</svg>', legend + '</svg>');
  }

  /* 平均 log2FC 通常在 ±0.5 以内，用固定 fcCap=2 会让整张图接近白色；
   * 所以默认按当前展示行的最大 |meanFC| 自适应，颜色才分得开。 */
  function fcCapFor(res, st) {
    if (st.fcCapAuto === false) return st.fcCap;
    const rows = ((res && res.rows) || []).slice(0, Math.max(3, st.maxItems || 20));
    const m = Math.max.apply(null, rows.map((r) => Math.abs(r.meanFC || 0)).concat([0]));
    return Math.max(0.1, Math.min(st.fcCap || 2, m || 1));
  }

  /* 柱状图没有色标，按 log2FC 上色时补一个小图例，否则读者不知道红蓝代表什么 */
  function appendFcLegend(svg, st) {
    const W = Math.round(st.width), H = Math.round(st.height);
    const x = W - 148, y = st.title ? 74 : 46;
    const item = (dy, color, text) => '<rect x="' + x + '" y="' + (y + dy - 8) + '" width="10" height="10" rx="2" fill="' + color
      + '"/><text x="' + (x + 15) + '" y="' + (y + dy) + '" font-family="Arial, sans-serif"'
      + ' font-size="11" fill="#4A5262">' + text + '</text>';
    const legend = item(0, st.colorUp || '#C0392B', '通路上调')
      + item(15, st.colorDown || '#2C5F9E', '通路下调')
      + '<text x="' + x + '" y="' + (y + 34) + '" font-family="Arial, sans-serif"'
      + ' font-size="10" fill="#8b94a5">饱和度 ∝ |平均 log2FC|</text>';
    return svg.replace('</svg>', legend + '</svg>');
  }

  function withLegend(st) {
    /* 按 log2FC 上色时，气泡图右侧那个色标标题要跟着改，否则图例在撒谎 */
    if (st.colorBy === 'fc') return Object.assign({}, st, { legendColorLabel: '平均 log2FC' });
    return Object.assign({}, st, { legendColorLabel: '−log10(padj)' });
  }

  function figBar(res, style) {
    const st = withLegend(Object.assign({}, DEFAULTS, style));
    if (st.colorBy === 'fc') st.fcCap = fcCapFor(res, st);
    let svg = KG.figBar(asKegg(res), st);
    if (st.colorBy === 'fc') svg = appendFcLegend(svg, st);
    return svg;
  }
  function figBubble(res, style) {
    const st = withLegend(Object.assign({}, DEFAULTS, style));
    if (st.colorBy === 'fc') st.fcCap = fcCapFor(res, st);
    return KG.figBubble(asKegg(res), st);
  }
  function figCircle(res, style) {
    const st = withLegend(Object.assign({}, DEFAULTS, style));
    if (st.colorBy === 'fc') st.fcCap = fcCapFor(res, st);
    return KG.figCircle(asKegg(res), st);
  }

  function figChord(res, style) {
    const st = Object.assign({}, DEFAULTS, style);
    if (typeof DO !== 'undefined' && DO.figChord) return DO.figChord(res, st);
    return KG.figNetwork(asKegg(res), st);
  }

  function tableCsv(res) {
    const head = ['pathway', 'hits', 'pathway_size', 'GeneRatio', 'BgRatio', 'RichFactor',
      'pvalue', 'padj', 'nUp', 'nDown', 'mean_log2FC', 'genes', 'ensembl'];
    const body = ((res && res.rows) || []).map((r) => [
      '"' + String(r.name).replace(/"/g, '""') + '"',
      r.hits, r.size, r.geneRatio, r.bgRatio, r.richFactor.toFixed(4),
      r.p.toExponential(3), r.padj.toExponential(3),
      r.nUp == null ? '' : r.nUp, r.nDown == null ? '' : r.nDown,
      r.meanFC == null ? '' : r.meanFC.toFixed(3),
      '"' + (r.symbols || []).join(' ') + '"',
      '"' + (r.ensembl || []).filter(Boolean).join(' ') + '"',
    ].join(','));
    return '\ufeff' + [head.join(',')].concat(body).join('\n');
  }

  root.KGG = { figBar, figBubble, figChord, figCircle, tableCsv, DEFAULTS, asKegg };
})(typeof globalThis !== 'undefined' ? globalThis : this);
