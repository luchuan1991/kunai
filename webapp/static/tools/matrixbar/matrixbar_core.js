/* 矩阵柱状图（多组小柱状图铺成宫格）
 * 数据：GP / Gene / Weight（可选第 4 列 Tissue）。每个 GP 一格，格内按 Gene 画柱、按 Tissue 上色；
 * 格底一条色带标该格的组织顺序。宫格列数可调。
 */
(function (root) {
  'use strict';
  const PAL = { original: { name: '组织五色', colors: ['#2F6E63', '#8FC9A9', '#E9A33C', '#C0504D', '#5B7C99'] },
    vivid: { name: '鲜亮五色', colors: ['#1ABC9C', '#2ECC71', '#F39C12', '#E74C3C', '#3498DB'] } };
  const NAMES = { original: PAL.original.name, vivid: PAL.vivid.name };
  const D = { palette: 'original', colors: [], cols: 4, maxBars: 14, barRatio: 0.7,
    padGap: 12, titleSize: 11, axisSize: 8, stripH: 6, stripGap: 4,
    titleText: '', width: 900, height: 620 };
  const esc = (s) => String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  const n2 = (v) => (Math.round(v * 100) / 100).toString();
  const isNum = (v) => v !== null && v !== '' && v !== undefined && isFinite(+v);
  function parse(obj) {
    let rows = Array.isArray(obj) ? obj : (obj && obj.rows) || [];
    rows = rows.map((r) => (Array.isArray(r) ? r.slice() : []));
    const empty = { panels: [], tissues: [], empty: true, skipped: 0 };
    if (!rows.length) return empty;
    const head = (rows[0] || []).map((x) => String(x == null ? '' : x).trim());
    const hasHead = head.length > 2 && !isNum((rows[1] || [])[2]);
    const body = hasHead ? rows.slice(1) : rows;
    const panels = [], byGp = {}, tissues = [];
    let skipped = 0;
    body.forEach((r) => {
      const gp = String(r[0] == null ? '' : r[0]).trim();
      const gene = String(r[1] == null ? '' : r[1]).trim();
      const w = r[2];
      if (!gp || !gene || !isNum(w)) { skipped++; return; }
      const ts = String(r[3] == null ? 'Group' : r[3]).trim() || 'Group';
      if (tissues.indexOf(ts) < 0) tissues.push(ts);
      if (!byGp[gp]) { byGp[gp] = { gp, bars: [] }; panels.push(byGp[gp]); }
      byGp[gp].bars.push({ gene, w: +w, t: ts });
    });
    if (!panels.length) return empty;
    panels.forEach((p) => p.bars.sort((a, b) => b.w - a.w));
    return { panels, tissues, skipped, empty: false };
  }
  function render(d, style) {
    const st = Object.assign({}, D, style || {});
    const W = Math.max(320, +st.width || 900), H = Math.max(300, +st.height || 620);
    const cols = Math.max(1, Math.min(6, +st.cols || 4));
    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial, Helvetica, sans-serif">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');
    if (d.empty) { out.push('<text x="' + W / 2 + '" y="' + H / 2 + '" font-size="14" fill="#999" text-anchor="middle">没有可画的数据（GP / Gene / Weight [/ Tissue]）</text></svg>'); return out.join(''); }
    const pal = (PAL[st.palette] || PAL.original).colors;
    let top = 10;
    if (st.titleText) { out.push('<text x="' + W / 2 + '" y="' + (top + 14) + '" font-size="14" fill="#2B2F45" text-anchor="middle" font-weight="600">' + esc(st.titleText) + '</text>'); top += 24; }
    const rowsN = Math.ceil(d.panels.length / cols);
    const cellW = (W - 24) / cols, cellH = (H - top - 26) / rowsN;
    const tIdx = {};
    d.tissues.forEach((t, i) => { tIdx[t] = i; });
    d.panels.forEach((p, pi) => {
      const gx = 12 + (pi % cols) * cellW, gy = top + Math.floor(pi / cols) * cellH;
      const bars = p.bars.slice(0, Math.max(3, +st.maxBars || 14));
      const maxV = Math.max.apply(null, bars.map((b) => b.w).concat([1e-9]));
      const plotH = cellH - 26 - (+st.stripH || 6) - (+st.stripGap || 4);
      const slot = cellW / bars.length;
      out.push('<text x="' + n2(gx + cellW / 2) + '" y="' + n2(gy + st.titleSize + 2) + '" font-size="' + st.titleSize + '" fill="#222" text-anchor="middle" font-weight="700">' + esc(p.gp) + '</text>');
      const baseY = gy + cellH - 12 - (+st.stripH || 6);
      bars.forEach((b, i) => {
        const h = (b.w / maxV) * plotH * 0.86;
        const c = (Array.isArray(st.colors) && st.colors[tIdx[b.t]]) || pal[(tIdx[b.t] || 0) % pal.length];
        const bw = slot * Math.max(0.2, Math.min(1, +st.barRatio || 0.7));
        const bx = gx + i * slot + (slot - bw) / 2;
        out.push('<rect x="' + n2(bx) + '" y="' + n2(baseY - h) + '" width="' + n2(bw) + '" height="' + n2(Math.max(0.6, h)) + '" fill="' + c + '"><title>' + esc(p.gp) + ' · ' + esc(b.gene) + '（' + esc(b.t) + '）：' + b.w.toFixed(3) + '</title></rect>');
        out.push('<rect x="' + n2(bx) + '" y="' + n2(baseY + (+st.stripGap || 4)) + '" width="' + n2(bw) + '" height="' + n2(+st.stripH || 6) + '" fill="' + c + '"/>');
      });
      out.push('<line x1="' + n2(gx + 4) + '" y1="' + n2(baseY) + '" x2="' + n2(gx + cellW - 4) + '" y2="' + n2(baseY) + '" stroke="#CCC"/>');
    });
    let lx = 14;
    d.tissues.forEach((t, i) => {
      out.push('<rect x="' + lx + '" y="' + (H - 16) + '" width="10" height="10" fill="' + ((Array.isArray(st.colors) && st.colors[i]) || pal[i % pal.length]) + '"/>');
      out.push('<text x="' + (lx + 14) + '" y="' + (H - 7) + '" font-size="11" fill="#333">' + esc(t) + '</text>');
      lx += 14 + String(t).length * 7 + 16;
    });
    out.push('</svg>');
    return out.join('');
  }
  function toCsv(d) {
    const lines = ['GP,Gene,Weight,Tissue'];
    d.panels.forEach((p) => p.bars.forEach((b) => lines.push([p.gp, b.gene, b.w, b.t].join(','))));
    return lines.join('\n');
  }
  root.MXB = { DEFAULT_STYLE: D, PALETTES: PAL, PALETTE_NAMES: NAMES, parse, render, toCsv };
})(typeof window !== 'undefined' ? window : this);
