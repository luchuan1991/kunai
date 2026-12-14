/* 热力图内核（heatmap）
 *
 * 形态（对齐平台卡片）：
 *   规则矩阵，每格填一个颜色 + 数值文字；左侧 y 标签、底部 x 标签；
 *   右侧一根竖色标（上高下低），色标上下各标一个数（最大值 / 最小值）。
 *
 * 口径（从平台截图逐格反推）：
 *   配色 = RdYlBu 三段渐变，**低值红、高值蓝**（不是常见的红=高）；
 *   映射在 [min, max] 上线性，实测 14→#D72F26、60→#E1EDEF、87→#4371B2、109→#313695，
 *   与色标条上 21 个采样点逐点吻合，故直接把这 21 档作为「原图配色」。
 *   格子之间有一条极细的半透明白线；格内文字按底色亮度自动反白。
 */
(function (root) {
  'use strict';

  /* 原图配色：从卡片色标条 21 点采样，低 → 高 */
  const RAMP_ORIGINAL = ['#D72F26', '#DD4731', '#E55E3C', '#EC7947', '#F49554', '#FAAA5E',
    '#F6BA7C', '#F0C99D', '#EBD6B9', '#E5E3D8', '#E0EFF3', '#C2DAEA',
    '#A1C0DB', '#85A8CF', '#648EC2', '#4473B3', '#4067AD', '#3C5AA6',
    '#374D9F', '#35439B', '#313695'];

  const PALETTES = {
    original: { name: '原图配色（低红高蓝）', colors: RAMP_ORIGINAL },
    rdylbu: {
      name: 'RdYlBu 十档',
      colors: ['#D73027', '#F46D43', '#FDAE61', '#FEE090', '#FFFFBF', '#E0F3F8',
        '#ABD9E9', '#74ADD1', '#4575B4', '#313695'],
    },
    viridis: {
      name: 'Viridis（低暗高亮）',
      colors: ['#440154', '#414487', '#2A788E', '#22A884', '#7AD151', '#FDE725'],
    },
    blue: {
      name: '单色蓝（低浅高深）',
      colors: ['#F7FBFF', '#DEEBF7', '#C6DBEF', '#9ECAE1', '#6BAED6', '#4292C6', '#2171B5', '#08519C', '#08306B'],
    },
  };
  const PALETTE_NAMES = Object.keys(PALETTES).reduce((o, k) => { o[k] = PALETTES[k].name; return o; }, {});

  const DEFAULT_STYLE = {
    palette: 'original',
    ramp: [],              /* 逐档覆盖色；空 = 用配色方案 */
    vmin: null,            /* 留空 = 数据最小值 */
    vmax: null,            /* 留空 = 数据最大值 */
    showText: true,
    textSize: 9,
    textAuto: true,        /* 深底自动反白 */
    textColor: '#333333',
    cellBorder: 1,
    borderColor: '#FFFFFF',
    borderOpacity: 0.55,
    gap: 0,                /* 格子内缩，做出"间隙"效果 */
    xLabel: true,
    xLabelSize: 10,
    xPos: 'bottom',        /* bottom | top */
    xAngle: 0,
    yLabel: true,
    yLabelSize: 10,
    yPos: 'left',          /* left | right */
    yOrder: 'asc',         /* asc = 第一行在最下面（原图）；desc = 第一行在最上面 */
    legend: true,
    legendSize: 9,
    legendW: 14,
    legendH: 0.28,         /* 色标高度占绘图区高度的比例 */
    titleText: '',
    titleSize: 15,
    titleColor: '#2B2F45',
    pad: 10,
    width: 900,
    height: 560,
  };

  const esc = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const isNum = (v) => v !== null && v !== '' && v !== undefined && isFinite(+v);

  function hex2rgb(h) {
    const s = String(h).replace('#', '');
    return [parseInt(s.slice(0, 2), 16), parseInt(s.slice(2, 4), 16), parseInt(s.slice(4, 6), 16)];
  }
  function rgb2hex(c) {
    return '#' + c.map((v) => ('0' + Math.max(0, Math.min(255, Math.round(v))).toString(16)).slice(-2)).join('');
  }
  /* 在色带上按 t∈[0,1] 取色（线性插值） */
  function rampAt(colors, t) {
    if (!colors || !colors.length) return '#FFFFFF';
    const f = Math.max(0, Math.min(1, t)) * (colors.length - 1);
    const i = Math.floor(f);
    const j = Math.min(colors.length - 1, i + 1);
    const k = f - i;
    const a = hex2rgb(colors[i]);
    const b = hex2rgb(colors[j]);
    return rgb2hex([0, 1, 2].map((q) => a[q] + (b[q] - a[q]) * k));
  }
  function lum(hex) {
    const c = hex2rgb(hex);
    return (0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]) / 255;
  }
  function fmtNum(v) {
    if (!isFinite(v)) return '';
    if (Math.abs(v - Math.round(v)) < 1e-9) return String(Math.round(v));
    return String(Math.round(v * 100) / 100);
  }

  /* 宽表：第一列行名，表头其余是列名（与原图 name / 2010…2019 一致） */
  function parse(obj, headerMode) {
    const st_header = headerMode;
    let rows = Array.isArray(obj) ? obj : (obj && obj.rows) || [];
    rows = rows.map((r) => (Array.isArray(r) ? r.slice() : r));
    if (!rows.length) return { rowNames: [], colNames: [], mat: [], vmin: 0, vmax: 0, nRow: 0, nCol: 0, skipped: 0, empty: true };

    const head = rows[0] || [];
    /* 表头判定：
     * ① 第二格是文字 → 表头；
     * ② 列名是「年份」这类数字时（2010、2011…），数值会远大于正文，也要认成表头 ——
     *    否则 2010 会被当成一个数据点，把色标拉到 14~2019，整张图全糊成一头。
     *    判据：首行除首格外全是数字，且最小值 > 正文最大值 × 2。
     * 也可以手动指定 headerMode = 'yes' / 'no'。 */
    const row0Nums = head.slice(1).filter((v) => isNum(v)).map(Number);
    let hasHead = head.length >= 2 && !isNum(head[1]);
    if (!hasHead && row0Nums.length === head.length - 1 && row0Nums.length > 0) {
      let bodyMax = 0;
      rows.slice(1).forEach((r) => r.slice(1).forEach((v) => { if (isNum(v) && +v > bodyMax) bodyMax = +v; }));
      if (bodyMax > 0 && Math.min.apply(null, row0Nums) > bodyMax * 2) hasHead = true;
    }
    if (st_header === 'yes') hasHead = true;
    if (st_header === 'no') hasHead = false;
    const body = hasHead ? rows.slice(1) : rows;
    const nCol = Math.max(...rows.map((r) => r.length)) - 1;

    const colNames = [];
    for (let j = 0; j < nCol; j++) {
      colNames.push(hasHead ? String(head[j + 1] == null ? '' : head[j + 1]).trim() || ('c' + (j + 1)) : 'c' + (j + 1));
    }
    const rowNames = [];
    const mat = [];
    let skipped = 0;
    body.forEach((r) => {
      const nm = String(r[0] == null ? '' : r[0]).trim();
      if (!nm) { skipped++; return; }
      rowNames.push(nm);
      const line = [];
      for (let j = 0; j < nCol; j++) line.push(isNum(r[j + 1]) ? +r[j + 1] : NaN);
      mat.push(line);
    });

    let vmin = Infinity;
    let vmax = -Infinity;
    let n = 0;
    mat.forEach((ln) => ln.forEach((v) => {
      if (!isFinite(v)) return;
      n++;
      if (v < vmin) vmin = v;
      if (v > vmax) vmax = v;
    }));
    if (!n) { vmin = 0; vmax = 1; }

    return {
      rowNames, colNames, mat, nRow: rowNames.length, nCol: colNames.length,
      vmin, vmax, nVal: n, skipped, empty: !rowNames.length || !colNames.length,
    };
  }

  function render(data, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(320, +st.width || 900);
    const H = Math.max(240, +st.height || 560);
    const pal = PALETTES[st.palette] || PALETTES.original;
    const ramp = (Array.isArray(st.ramp) && st.ramp.length >= 2) ? st.ramp : pal.colors;
    const out = [];

    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial, Helvetica, sans-serif">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');

    if (data.empty) {
      out.push('<text x="' + (W / 2) + '" y="' + (H / 2) + '" font-size="14" fill="#999999"'
        + ' text-anchor="middle">没有可画的数据（第一列行名，其余每列一组数值）</text></svg>');
      return out.join('');
    }

    /* 值域 */
    const auto = (v) => v == null || v === '' || !isFinite(+v);
    const vmin = auto(st.vmin) ? data.vmin : +st.vmin;
    const vmax = auto(st.vmax) ? data.vmax : +st.vmax;
    const span = Math.max(1e-9, vmax - vmin);

    let top = 14;
    if (st.titleText) {
      out.push('<text x="' + (W / 2) + '" y="' + (top + st.titleSize) + '" font-size="' + st.titleSize
        + '" fill="' + st.titleColor + '" text-anchor="middle" font-weight="600">'
        + esc(st.titleText) + '</text>');
      top += st.titleSize * 1.9;
    }

    const pad = Math.max(0, +st.pad || 0);
    /* 左侧给 y 标签留位（按最长标签估） */
    const yLabW = st.yLabel
      ? Math.max(...data.rowNames.map((s) => String(s).length)) * st.yLabelSize * 0.62 + 10 : 0;
    const xLabH = st.xLabel ? st.xLabelSize * 1.9 + Math.abs(Math.sin((+st.xAngle || 0) * Math.PI / 180))
      * Math.max(...data.colNames.map((s) => String(s).length)) * st.xLabelSize * 0.62 : 0;
    const legendW = st.legend ? (+st.legendW || 14) + 34 : 0;

    const left = pad + (st.yPos === 'left' ? yLabW : 0);
    const right = pad + (st.yPos === 'right' ? yLabW : 0) + legendW;
    const tPad = top + pad + (st.xLabel && st.xPos === 'top' ? xLabH : 0);
    const bPad = pad + (st.xLabel && st.xPos !== 'top' ? xLabH : 0);

    const plotW = Math.max(40, W - left - right);
    const plotH = Math.max(40, H - tPad - bPad);
    const cw = plotW / data.nCol;
    const ch = plotH / data.nRow;
    const gap = Math.max(0, Math.min(0.45, +st.gap || 0));

    /* 行序：asc = 第一行画在最下面 */
    const rowY = (i) => (st.yOrder === 'desc'
      ? tPad + i * ch
      : tPad + (data.nRow - 1 - i) * ch);

    const border = (+st.cellBorder > 0)
      ? ' stroke="' + st.borderColor + '" stroke-opacity="' + (st.borderOpacity == null ? 1 : st.borderOpacity)
        + '" stroke-width="' + st.cellBorder + '"' : '';

    data.mat.forEach((line, i) => {
      line.forEach((v, j) => {
        const x = left + j * cw;
        const y = rowY(i);
        const t = isFinite(v) ? (v - vmin) / span : 0;
        const fill = isFinite(v) ? rampAt(ramp, t) : '#F2F2F2';
        const ix = x + gap * cw / 2;
        const iy = y + gap * ch / 2;
        const iw = cw * (1 - gap);
        const ih = ch * (1 - gap);
        out.push('<rect x="' + ix.toFixed(2) + '" y="' + iy.toFixed(2) + '" width="' + Math.max(0, iw).toFixed(2)
          + '" height="' + Math.max(0, ih).toFixed(2) + '" fill="' + fill + '"' + border + '/>');

        if (!st.showText || !isFinite(v)) return;
        let size = st.textSize;
        const txt = fmtNum(v);
        while (size > 4 && txt.length * size * 0.6 > iw - 4) size *= 0.9;
        if (txt.length * size * 0.6 > iw - 2) return;
        const ink = st.textAuto ? (lum(fill) < 0.55 ? '#FFFFFF' : st.textColor) : st.textColor;
        out.push('<text x="' + (x + cw / 2).toFixed(2) + '" y="' + (y + ch / 2 + size * 0.35).toFixed(2)
          + '" font-size="' + size.toFixed(1) + '" fill="' + ink + '" text-anchor="middle">'
          + esc(txt) + '</text>');
      });
    });

    /* x 标签 */
    if (st.xLabel) {
      const ly = st.xPos === 'top' ? tPad - st.xLabelSize * 0.7 : tPad + plotH + st.xLabelSize * 1.5;
      const ang = +st.xAngle || 0;
      data.colNames.forEach((c, j) => {
        const cx = left + (j + 0.5) * cw;
        if (ang) {
          out.push('<text x="' + cx.toFixed(2) + '" y="' + ly.toFixed(2) + '" font-size="' + st.xLabelSize
            + '" fill="#333333" text-anchor="end" transform="rotate(' + ang + ' ' + cx.toFixed(2) + ' '
            + ly.toFixed(2) + ')">' + esc(c) + '</text>');
        } else {
          out.push('<text x="' + cx.toFixed(2) + '" y="' + ly.toFixed(2) + '" font-size="' + st.xLabelSize
            + '" fill="#333333" text-anchor="middle">' + esc(c) + '</text>');
        }
      });
    }

    /* y 标签 */
    if (st.yLabel) {
      data.rowNames.forEach((r, i) => {
        const cy = rowY(i) + ch / 2 + st.yLabelSize * 0.35;
        if (st.yPos === 'right') {
          out.push('<text x="' + (left + plotW + 6).toFixed(2) + '" y="' + cy.toFixed(2) + '" font-size="'
            + st.yLabelSize + '" fill="#333333" text-anchor="start">' + esc(r) + '</text>');
        } else {
          out.push('<text x="' + (left - 6).toFixed(2) + '" y="' + cy.toFixed(2) + '" font-size="'
            + st.yLabelSize + '" fill="#333333" text-anchor="end">' + esc(r) + '</text>');
        }
      });
    }

    /* 色标：竖条 + 上下两个数 */
    if (st.legend) {
      const lw = +st.legendW || 14;
      const lh = plotH * Math.max(0.08, Math.min(1, +st.legendH || 0.28));
      const lx = W - pad - legendW + 4;
      const ly = tPad + (plotH - lh) / 2;
      const N = 60;
      for (let k = 0; k < N; k++) {
        const t0 = 1 - k / N;            /* 上 = 高值 */
        const yy = ly + (k / N) * lh;
        out.push('<rect x="' + lx.toFixed(2) + '" y="' + yy.toFixed(2) + '" width="' + lw
          + '" height="' + (lh / N + 0.7).toFixed(2) + '" fill="' + rampAt(ramp, t0) + '"/>');
      }
      out.push('<rect x="' + lx.toFixed(2) + '" y="' + ly.toFixed(2) + '" width="' + lw + '" height="' + lh.toFixed(2)
        + '" fill="none" stroke="#BBBBBB" stroke-width="0.8"/>');
      out.push('<text x="' + (lx + lw / 2).toFixed(2) + '" y="' + (ly - 4).toFixed(2) + '" font-size="'
        + st.legendSize + '" fill="#333333" text-anchor="middle">' + fmtNum(vmax) + '</text>');
      out.push('<text x="' + (lx + lw / 2).toFixed(2) + '" y="' + (ly + lh + st.legendSize + 3).toFixed(2)
        + '" font-size="' + st.legendSize + '" fill="#333333" text-anchor="middle">' + fmtNum(vmin) + '</text>');
    }

    out.push('</svg>');
    data.vminUsed = vmin;
    data.vmaxUsed = vmax;
    data.cellW = cw;
    data.cellH = ch;
    return out.join('');
  }

  function toCsv(data) {
    const lines = [['name'].concat(data.colNames).join(',')];
    data.rowNames.forEach((r, i) => {
      lines.push([r].concat(data.mat[i].map((v) => (isFinite(v) ? v : ''))).join(','));
    });
    return lines.join('\n');
  }

  root.HTM = { fmtNum, DEFAULT_STYLE, PALETTES, PALETTE_NAMES, parse, render, toCsv, rampAt, lum, RAMP_ORIGINAL };
})(typeof window !== 'undefined' ? window : this);
