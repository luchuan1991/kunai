/* 正负分组柱状图（收入/支出/盈利三条）
 * 数据：首列年份，其后三列（收入 / 支出 / 盈利）。收入、盈利向上，支出向下（负方向）。
 * 口径：三色固定（蓝 / 绿 / 深蓝）；支出取绝对值向下画，柱底标绝对值。
 */
(function (root) {
  'use strict';
  const PAL = { original: { name: '原图（蓝/绿/深蓝）', colors: ['#4C7FD1', '#5B9E6B', '#1F3A6E'] } };
  const PALETTE_NAMES = { original: PAL.original.name };
  const D = {
    palette: 'original', colors: [], barRatio: 0.62, negIndex: 1,
    groupGap: 0.16, axisColor: '#333333', tickSize: 11, nameSize: 12,
    valueSize: 11, grid: true, gridColor: '#EDEDED',
    titleText: '', titleSize: 15, yTitle: '', xTitle: '',
    width: 720, height: 480,
  };
  const esc = (s) => String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
    .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const isNum = (v) => v !== null && v !== '' && v !== undefined && isFinite(+v);
  const n2 = (v) => (Math.round(v * 100) / 100).toString();
  const fmt = (v) => String(Math.round(v));
  function niceStep(span, t) {
    if (!(span > 0)) return 1;
    const raw = span / Math.max(1, t), mag = Math.pow(10, Math.floor(Math.log10(raw))), f = raw / mag;
    const c = [1, 1.5, 2, 2.5, 3, 4, 5, 10];
    let p = 10; for (let i = 0; i < c.length; i++) { if (c[i] >= f - 1e-9) { p = c[i]; break; } }
    return mag * p;
  }
  function parse(obj) {
    let rows = Array.isArray(obj) ? obj : (obj && obj.rows) || [];
    rows = rows.map((r) => (Array.isArray(r) ? r.slice() : []));
    const empty = { cats: [], series: [], data: [], empty: true, skipped: 0 };
    if (!rows.length) return empty;
    const head = (rows[0] || []).map((x) => String(x == null ? '' : x).trim());
    const nCol = Math.max.apply(null, rows.map((r) => r.length));
    const hasHead = head.length > 1 && !isNum(head[1]);
    const body = hasHead ? rows.slice(1) : rows;
    const series = [];
    for (let j = 1; j < nCol; j++) series.push(hasHead && head[j] ? head[j] : ('S' + j));
    const cats = [], data = [];
    let skipped = 0;
    body.forEach((r) => {
      const c = String(r[0] == null ? '' : r[0]).trim();
      if (!c) { skipped++; return; }
      cats.push(c);
      data.push(series.map((_, j) => (isNum(r[j + 1]) ? +r[j + 1] : 0)));
    });
    return cats.length ? { cats, series, data, skipped, empty: false } : empty;
  }
  function render(d, style) {
    const st = Object.assign({}, D, style || {});
    const W = Math.max(320, +st.width || 720), H = Math.max(280, +st.height || 480);
    const pal = PAL.original.colors;
    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial, Helvetica, sans-serif">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');
    if (d.empty) { out.push('<text x="' + W / 2 + '" y="' + H / 2 + '" font-size="14" fill="#999" text-anchor="middle">没有可画的数据（首列年份，其后 收入/支出/盈利）</text></svg>'); return out.join(''); }
    let top = 12;
    if (st.titleText) { out.push('<text x="' + W / 2 + '" y="' + (top + st.titleSize) + '" font-size="' + st.titleSize + '" fill="#2B2F45" text-anchor="middle" font-weight="600">' + esc(st.titleText) + '</text>'); top += st.titleSize * 1.8; }
    const nS = d.series.length, nC = d.cats.length;
    const up = Math.max.apply(null, d.data.map((r) => Math.max.apply(null, r.filter((v, j) => j !== st.negIndex))).concat([1]));
    const dn = Math.max.apply(null, d.data.map((r) => Math.abs(r[st.negIndex] || 0)).concat([1]));
    const step = niceStep(Math.max(up, dn), 4);
    const uMax = Math.ceil(up / step) * step, dMax = Math.ceil(dn / step) * step;
    const padL = 52, padR = 16, padB = 40;
    const x0 = padL, x1 = W - padR, yBot = H - padB, yTop = top + 6;
    const plotH = yBot - yTop, zero = yTop + plotH * (uMax / (uMax + dMax));
    const slot = (x1 - x0) / nC, groupW = slot * 0.72, bw = groupW / (nS + (nS - 1) * (+st.groupGap || 0));
    const yOf = (v) => zero - (v / uMax) * (zero - yTop);
    const yDn = (v) => zero + (Math.abs(v) / dMax) * (yBot - zero);
    if (st.grid) for (let v = step; v <= uMax; v += step) out.push('<line x1="' + n2(x0) + '" y1="' + n2(yOf(v)) + '" x2="' + n2(x1) + '" y2="' + n2(yOf(v)) + '" stroke="' + st.gridColor + '"/>');
    out.push('<line x1="' + n2(x0) + '" y1="' + n2(zero) + '" x2="' + n2(x1) + '" y2="' + n2(zero) + '" stroke="#333"/>');
    for (let v = 0; v <= uMax; v += step) out.push('<text x="' + (x0 - 6) + '" y="' + n2(yOf(v) + 4) + '" font-size="' + st.tickSize + '" fill="#666" text-anchor="end">' + fmt(v) + '</text>');
    for (let v = step; v <= dMax; v += step) out.push('<text x="' + (x0 - 6) + '" y="' + n2(yDn(v) + 4) + '" font-size="' + st.tickSize + '" fill="#666" text-anchor="end">-' + fmt(v) + '</text>');
    d.cats.forEach((c, i) => {
      const gx = x0 + slot * i + (slot - groupW) / 2;
      d.series.forEach((s, j) => {
        const v = d.data[i][j] || 0;
        const bx = gx + j * bw * (1 + (+st.groupGap || 0));
        const w = Math.max(1, bw * (1 - (+st.groupGap || 0)));
        const neg = j === st.negIndex;
        const y = neg ? zero : yOf(v), h = neg ? yDn(v) - zero : zero - yOf(v);
        out.push('<rect x="' + n2(bx) + '" y="' + n2(y) + '" width="' + n2(w) + '" height="' + n2(Math.max(0.5, h)) + '" fill="' + pal[j % pal.length] + '"><title>' + esc(c) + ' · ' + esc(s) + '：' + fmt(v) + '</title></rect>');
        out.push('<text x="' + n2(bx + w / 2) + '" y="' + n2(neg ? y + h + st.valueSize + 2 : y - 4) + '" font-size="' + st.valueSize + '" fill="#444" text-anchor="middle">' + fmt(neg ? Math.abs(v) : v) + '</text>');
      });
      out.push('<text x="' + n2(gx + groupW / 2) + '" y="' + (yBot + st.nameSize + 8) + '" font-size="' + st.nameSize + '" fill="#333" text-anchor="middle">' + esc(c) + '</text>');
    });
    let lgx = x1 - d.series.length * 78;
    d.series.forEach((s, j) => {
      out.push('<rect x="' + lgx + '" y="' + (top + 2) + '" width="10" height="10" fill="' + pal[j % pal.length] + '"/>');
      out.push('<text x="' + (lgx + 14) + '" y="' + (top + 11) + '" font-size="12" fill="#333">' + esc(s) + '</text>');
      lgx += 78;
    });
    out.push('</svg>');
    d.zero = zero; d.uMax = uMax; d.dMax = dMax;
    return out.join('');
  }
  function toCsv(d) { return [['year'].concat(d.series).join(',')].concat(d.cats.map((c, i) => [c].concat(d.data[i]).join(','))).join('\n'); }
  root.PNG2 = { DEFAULT_STYLE: D, PALETTES: PAL, PALETTE_NAMES, parse, render, toCsv };
})(typeof window !== 'undefined' ? window : this);
