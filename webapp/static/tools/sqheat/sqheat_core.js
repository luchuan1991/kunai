/* 方块热图内核（block / square heatmap）
 *
 * 形态（对齐平台卡片，全部从截图量出来）：
 *   每个格子有个浅灰边框，格子中央一个方块；方块边长随数值**线性**变化
 *   （实测 26→66 px，格高 97 px ⇒ 0.28~0.71 × 格短边），颜色来自红→橙→米→淡蓝→靛的色板。
 *   左右轴用序号标注（0..n-1），右侧竖直色标。
 */
(function (root) {
  'use strict';

  /* 从截图方块中心采样得到的 11 个停靠点（t=1 最高） */
  const RYB = [
    [1.00, '#DF5852'], [0.90, '#E5705E'], [0.80, '#ED8667'], [0.70, '#FAB37D'],
    [0.62, '#FAC68D'], [0.52, '#F4D6B4'], [0.45, '#EBE9DD'], [0.38, '#D0E4EF'],
    [0.25, '#94B2D6'], [0.12, '#6680BB'], [0.00, '#5A5DAA'],
  ];
  /* 备用：经典 RdBu 反转（红高蓝低） */
  const RDBU = [
    [1.00, '#B2182B'], [0.85, '#D6604D'], [0.70, '#F4A582'], [0.55, '#FDDBC7'],
    [0.45, '#F7F7F7'], [0.35, '#D1E5F0'], [0.20, '#92C5DE'], [0.08, '#4393C3'],
    [0.00, '#2166AC'],
  ];
  const BLUER = [
    [1.00, '#08306B'], [0.75, '#2171B5'], [0.50, '#6BAED6'], [0.25, '#C6DBEF'],
    [0.00, '#F7FBFF'],
  ];
  const PALETTES = {
    ryb: { name: '红-橙-米-靛（原图）', stops: RYB },
    rdbu: { name: 'RdBu 反转', stops: RDBU },
    bluer: { name: '单色蓝', stops: BLUER },
  };
  const PALETTE_NAMES = Object.keys(PALETTES).reduce((o, k) => { o[k] = PALETTES[k].name; return o; }, {});

  const DEFAULT_STYLE = {
    minSize: 0.28,      /* 最小方块边长 / 格短边 */
    maxSize: 0.71,      /* 最大方块边长 / 格短边 */
    cellBorder: '#D9D9D9',
    showGrid: true,     /* 格子边框 */
    axisNames: false,   /* 轴标签用真实名称（默认用序号，和原图一致） */
    palette: 'ryb',
    reverse: false,
    vmin: null,         /* 留空 = 用数据最小值 */
    vmax: null,
    cbTicks: 5,
    legend: true,
    titleText: '',
    titleSize: 14,
    titleColor: '#2B2F45',
    axisSize: 10,
    tickSize: 9,
    width: 880,
    height: 640,
  };

  const esc = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

  function hex2rgb(h) {
    const s = String(h || '').replace('#', '');
    return [parseInt(s.slice(0, 2), 16) || 0, parseInt(s.slice(2, 4), 16) || 0, parseInt(s.slice(4, 6), 16) || 0];
  }
  function rgb2hex(c) {
    return '#' + c.map((v) => ('0' + Math.max(0, Math.min(255, Math.round(v))).toString(16)).slice(-2)).join('');
  }
  function colorAt(t, stops, reverse) {
    let k = Math.max(0, Math.min(1, t));
    if (reverse) k = 1 - k;
    if (k >= stops[0][0]) return stops[0][1];
    for (let i = 0; i < stops.length - 1; i++) {
      const a = stops[i], b = stops[i + 1];
      if (k <= a[0] && k >= b[0]) {
        const f = (a[0] - k) / ((a[0] - b[0]) || 1);
        const ca = hex2rgb(a[1]), cb = hex2rgb(b[1]);
        return rgb2hex([ca[0] + (cb[0] - ca[0]) * f, ca[1] + (cb[1] - ca[1]) * f, ca[2] + (cb[2] - ca[2]) * f]);
      }
    }
    return stops[stops.length - 1][1];
  }

  /* ---------------- 解析 ---------------- */
  function parse(rows) {
    if (!rows || rows.length < 2) throw new Error('至少需要表头 + 1 行');
    const head = rows[0] || [];
    const cols = [];
    for (let j = 1; j < head.length; j++) {
      const h = head[j];
      if (h === null || h === undefined || String(h).trim() === '') continue;
      cols.push({ name: String(h).trim(), col: j });
    }
    if (!cols.length) throw new Error('表头第一列之后至少要有 1 个数值列');

    const items = [];
    let skipped = 0, vmin = Infinity, vmax = -Infinity;
    for (let i = 1; i < rows.length; i++) {
      const r = rows[i];
      if (!r) { skipped++; continue; }
      const name = String(r[0] == null ? '' : r[0]).trim();
      if (!name) { skipped++; continue; }
      const vals = [];
      let any = false;
      cols.forEach((c) => {
        const raw = r[c.col];
        const v = raw === null || raw === undefined || raw === '' ? NaN : parseFloat(String(raw).replace(/,/g, ''));
        const ok = isFinite(v);
        vals.push(ok ? v : NaN);
        if (ok) { any = true; if (v < vmin) vmin = v; if (v > vmax) vmax = v; }
      });
      if (!any) { skipped++; continue; }
      items.push({ name: name, vals: vals });
    }
    if (!items.length) throw new Error('没有可用行（名称不能为空，且至少有一个数值）');

    return {
      colNames: cols.map((c) => c.name),
      items: items,
      nRow: items.length, nCol: cols.length,
      vmin: vmin, vmax: vmax,
      skipped: skipped,
    };
  }

  /* ---------------- 渲染 ---------------- */
  function render(data, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(460, Math.round(st.width));
    const H = Math.max(340, Math.round(st.height));
    const pal = PALETTES[st.palette] || PALETTES.ryb;
    const auto = (v) => v == null || v === '' || !isFinite(+v);
    const vmin = auto(st.vmin) ? data.vmin : +st.vmin;
    const vmax = auto(st.vmax) ? data.vmax : +st.vmax;
    const span = (vmax - vmin) || 1;
    const tOf = (v) => (isNaN(v) ? 0.5 : (v - vmin) / span);
    const colOf = (v) => colorAt(tOf(v), pal.stops, st.reverse);

    const titleText = String(st.titleText || '').trim();
    const titleH = titleText ? st.titleSize + 12 : 0;
    const nR = data.nRow, nC = data.nCol;

    const rowLabW = Math.max(18, String(nR - 1).length * st.axisSize * 0.7 + 12);
    const cbW = st.legend ? 76 : 0;
    const padL = 10, padR = 14;
    const xLabH = st.axisSize + 12;

    const gridW = W - padL - padR - rowLabW - cbW;
    const gridH = H - 14 - titleH - xLabH;
    const cellW = gridW / nC;
    const cellH = gridH / nR;
    const x0 = padL + rowLabW;
    const y0 = 8 + titleH;

    const out = [];
    const defs = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Helvetica,Arial,\'PingFang SC\',\'Microsoft YaHei\',sans-serif">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#ffffff"/>');
    if (titleText) {
      out.push('<text x="' + (W / 2).toFixed(2) + '" y="' + (titleH * 0.8).toFixed(2) + '" font-size="'
        + st.titleSize + '" font-weight="600" fill="' + st.titleColor + '" text-anchor="middle">'
        + esc(titleText) + '</text>');
    }

    const short = Math.min(cellW, cellH);
    const sMin = short * Math.max(0, Math.min(1, st.minSize));
    const sMax = short * Math.max(st.minSize, Math.min(1.2, st.maxSize));

    for (let ri = 0; ri < nR; ri++) {
      const row = data.items[ri];
      const cy = y0 + (nR - 1 - ri) * cellH;          /* 第一行在最下面 */
      for (let ci = 0; ci < nC; ci++) {
        const cx = x0 + ci * cellW;
        if (st.showGrid) {
          out.push('<rect x="' + cx.toFixed(2) + '" y="' + cy.toFixed(2) + '" width="' + cellW.toFixed(2)
            + '" height="' + cellH.toFixed(2) + '" fill="#ffffff" stroke="' + st.cellBorder + '" stroke-width="1"/>');
        }
        const v = row.vals[ci];
        const t = tOf(v);
        const side = sMin + (sMax - sMin) * Math.max(0, Math.min(1, t));
        const bx = cx + (cellW - side) / 2;
        const by = cy + (cellH - side) / 2;
        out.push('<rect x="' + bx.toFixed(2) + '" y="' + by.toFixed(2) + '" width="' + side.toFixed(2)
          + '" height="' + side.toFixed(2) + '" fill="' + colOf(v) + '"/>');
      }
      /* 行标签（左侧）：第一行在最下面，所以标签就是它的行号（0 在底） */
      const lab = st.axisNames ? row.name : String(ri);
      out.push('<text x="' + (x0 - 8).toFixed(2) + '" y="' + (cy + cellH / 2 + st.axisSize * 0.36).toFixed(2)
        + '" font-size="' + st.axisSize + '" fill="#2B2F45" text-anchor="end">' + esc(lab) + '</text>');
    }

    /* 列标签（底部） */
    for (let ci = 0; ci < nC; ci++) {
      const lab = st.axisNames ? data.colNames[ci] : String(ci);
      out.push('<text x="' + (x0 + ci * cellW + cellW / 2).toFixed(2) + '" y="' + (y0 + gridH + st.axisSize + 6).toFixed(2)
        + '" font-size="' + st.axisSize + '" fill="#2B2F45" text-anchor="middle">' + esc(lab) + '</text>');
    }

    /* 色标 */
    if (st.legend) {
      const cbx = x0 + gridW + 26;
      const cby = y0;
      const cbh = gridH;
      const stops = pal.stops.slice().sort((a, b) => b[0] - a[0]);
      defs.push('<linearGradient id="sqh-ramp" x1="0" y1="0" x2="0" y2="1">'
        + stops.map((s) => '<stop offset="' + ((1 - s[0]) * 100).toFixed(2) + '%" stop-color="'
          + colorAt(s[0], pal.stops, st.reverse) + '"/>').join('') + '</linearGradient>');
      out.push('<rect x="' + cbx.toFixed(2) + '" y="' + cby.toFixed(2) + '" width="20" height="' + cbh.toFixed(2)
        + '" fill="url(#sqh-ramp)"/>');
      const nT = Math.max(2, Math.round(st.cbTicks));
      for (let i = 0; i < nT; i++) {
        const f = i / (nT - 1);
        const yy = cby + cbh * f;
        const val = vmax - (vmax - vmin) * f;
        const shown = Math.abs(val) < 0.05 ? 0 : Math.round(val * 10) / 10;
        out.push('<line x1="' + (cbx + 20).toFixed(2) + '" y1="' + yy.toFixed(2) + '" x2="' + (cbx + 24).toFixed(2)
          + '" y2="' + yy.toFixed(2) + '" stroke="#333333" stroke-width="0.8"/>');
        out.push('<text x="' + (cbx + 27).toFixed(2) + '" y="' + (yy + st.tickSize * 0.36).toFixed(2)
          + '" font-size="' + st.tickSize + '" fill="#2B2F45">'
          + (Number.isInteger(shown) ? shown.toFixed(1) : String(shown)) + '</text>');
      }
    }

    out.splice(1, 0, '<defs>' + defs.join('') + '</defs>');
    out.push('</svg>');
    data.vminUsed = vmin;
    data.vmaxUsed = vmax;
    data.sideMax = sMax;
    data.sideMin = sMin;
    data.cellW = cellW;
    data.cellH = cellH;
    return out.join('');
  }

  function toCsv(data) {
    const head = ['name'].concat(data.colNames);
    const lines = [head.join(',')];
    data.items.forEach((r) => lines.push([r.name].concat(r.vals.map((v) => (isNaN(v) ? '' : v))).join(',')));
    return lines.join('\n');
  }

  root.SQH = { DEFAULT_STYLE, PALETTES, PALETTE_NAMES, parse, render, toCsv, colorAt };
})(typeof window !== 'undefined' ? window : this);
