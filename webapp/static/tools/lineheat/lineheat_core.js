/* 线型热图内核（line / ribbon heatmap）
 *
 * 形态（对齐平台卡片）：
 *   每行一根胶囊状的横带，带内颜色沿 x 方向连续渐变（相邻列之间线性插值），
 *   行与行之间留白；左侧行名、底部数值轴、右侧竖直色标。
 *
 * 色板：从平台卡片色标条逐段采样（matplotlib Spectral 截去紫色端），
 *       高值深枣红 → 橙 → 淡黄 → 淡绿 → 青 → 蓝（低值）。
 */
(function (root) {
  'use strict';

  /* 采样得到的 11 个停靠点（t=1 为最高值） */
  const SPECTRAL = [
    [1.00, '#A60843'], [0.90, '#A60843'], [0.80, '#A60843'], [0.70, '#C94449'],
    [0.60, '#EF8450'], [0.50, '#F8BC7E'], [0.40, '#FDF2B3'], [0.30, '#D4EBB3'],
    [0.20, '#9FD7A8'], [0.10, '#73B2AA'], [0.00, '#4885B2'],
  ];
  const RDYLBU = [
    [1.00, '#A50026'], [0.85, '#D73027'], [0.70, '#F46D43'], [0.55, '#FDAE61'],
    [0.45, '#FEE090'], [0.40, '#FFFFBF'], [0.30, '#E0F3F8'], [0.20, '#ABD9E9'],
    [0.10, '#74ADD1'], [0.00, '#4575B4'],
  ];
  const VIRIDIS = [
    [1.00, '#FDE725'], [0.80, '#7AD151'], [0.60, '#22A884'], [0.40, '#2A788E'],
    [0.20, '#414487'], [0.00, '#440154'],
  ];
  const PALETTES = {
    spectral: { name: 'Spectral（原图）', stops: SPECTRAL },
    rdylbu: { name: '红黄蓝 RdYlBu', stops: RDYLBU },
    viridis: { name: 'Viridis', stops: VIRIDIS },
  };
  const PALETTE_NAMES = Object.keys(PALETTES).reduce((o, k) => { o[k] = PALETTES[k].name; return o; }, {});

  const DEFAULT_STYLE = {
    bandRatio: 0.72,     /* 带高 / 行距 */
    round: 1,            /* 端点圆角系数（1 = 完全胶囊） */
    smooth: true,        /* 列间线性插值（关掉就是硬边色块） */
    palette: 'spectral',
    reverse: false,      /* 反转色标 */
    vmin: null,          /* 留空 = 用数据最小值；填 0 就是真的从 0 起 */
    vmax: null,
    cbTicks: 5,
    legend: true,        /* 显示色标条 */
    titleText: '',
    titleSize: 14,
    titleColor: '#2B2F45',
    rowSize: 11,
    xSize: 10,
    tickSize: 9,
    width: 940,
    height: 620,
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

  /* t ∈ [0,1] → 颜色（在停靠点之间线性插值） */
  function colorAt(t, stops, reverse) {
    let k = Math.max(0, Math.min(1, t));
    if (reverse) k = 1 - k;
    const s = stops;
    if (k >= s[0][0]) return s[0][1];
    for (let i = 0; i < s.length - 1; i++) {
      const a = s[i], b = s[i + 1];
      if (k <= a[0] && k >= b[0]) {
        const f = (a[0] - k) / ((a[0] - b[0]) || 1);
        const ca = hex2rgb(a[1]), cb = hex2rgb(b[1]);
        return rgb2hex([ca[0] + (cb[0] - ca[0]) * f, ca[1] + (cb[1] - ca[1]) * f, ca[2] + (cb[2] - ca[2]) * f]);
      }
    }
    return s[s.length - 1][1];
  }

  /* ---------------- 解析 ---------------- */
  function parse(rows) {
    if (!rows || rows.length < 2) throw new Error('至少需要表头 + 1 行');
    const head = rows[0] || [];
    const cols = [];
    for (let j = 1; j < head.length; j++) {
      const h = head[j];
      if (h === null || h === undefined || String(h).trim() === '') continue;
      const n = parseFloat(String(h).replace(/,/g, ''));
      cols.push({ name: String(h).trim(), x: isFinite(n) ? n : cols.length, col: j });
    }
    if (!cols.length) throw new Error('表头第一列之后至少要有 1 个数值列');

    const nums = cols.map((c) => c.x);
    const useHeaderX = nums.every((v) => isFinite(v)) && (nums[nums.length - 1] !== nums[0]);
    if (!useHeaderX) cols.forEach((c, i) => { c.x = i; });

    const items = [];
    let skipped = 0, vmin = Infinity, vmax = -Infinity;
    for (let i = 1; i < rows.length; i++) {
      const r = rows[i];
      if (!r) { skipped++; continue; }
      const name = String(r[0] == null ? '' : r[0]).trim();
      if (!name) { skipped++; continue; }
      const vals = [];
      let any = false;
      for (let j = 0; j < cols.length; j++) {
        const raw = r[cols[j].col];
        const v = raw === null || raw === undefined || raw === '' ? NaN : parseFloat(String(raw).replace(/,/g, ''));
        const ok = isFinite(v);
        vals.push(ok ? v : NaN);
        if (ok) { any = true; if (v < vmin) vmin = v; if (v > vmax) vmax = v; }
      }
      if (!any) { skipped++; continue; }
      items.push({ name: name, vals: vals });
    }
    if (!items.length) throw new Error('没有可用行（名称不能为空，且至少有一个数值）');

    return {
      xs: cols.map((c) => c.x),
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
    const W = Math.max(480, Math.round(st.width));
    const H = Math.max(320, Math.round(st.height));
    const pal = PALETTES[st.palette] || PALETTES.spectral;
    const auto = (v) => v == null || v === '' || !isFinite(+v);
    const vmin = auto(st.vmin) ? data.vmin : +st.vmin;
    const vmax = auto(st.vmax) ? data.vmax : +st.vmax;
    const span = (vmax - vmin) || 1;
    const tOf = (v) => (isNaN(v) ? 0.5 : (v - vmin) / span);
    const colOf = (v) => colorAt(tOf(v), pal.stops, st.reverse);

    const titleText = String(st.titleText || '').trim();
    const titleH = titleText ? st.titleSize + 12 : 0;
    const nR = data.nRow;
    const rowLabW = Math.min(70, 8 + Math.max(...data.items.map((r) => r.name.length)) * st.rowSize * 0.62);
    const cbW = st.legend ? 74 : 0;
    const padL = 12, padR = 14;
    const xLabelH = st.tickSize + 14;

    const plotW = W - padL - padR - rowLabW - cbW;
    const plotH = H - 14 - titleH - xLabelH;
    const pitch = plotH / nR;
    const bandH = pitch * st.bandRatio;
    const x0 = padL + rowLabW;
    const x1 = x0 + plotW;
    const yTop = 8 + titleH;
    const yBot = yTop + plotH;

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Helvetica,Arial,\'PingFang SC\',\'Microsoft YaHei\',sans-serif">');
    const defs = [];
    out.push('<rect width="' + W + '" height="' + H + '" fill="#ffffff"/>');
    if (titleText) {
      out.push('<text x="' + (W / 2).toFixed(2) + '" y="' + (titleH * 0.8).toFixed(2) + '" font-size="'
        + st.titleSize + '" font-weight="600" fill="' + st.titleColor + '" text-anchor="middle">'
        + esc(titleText) + '</text>');
    }

    /* 每行一个渐变（列位置 + 相邻中点，共 2n-1 个停靠点） */
    const xs = data.xs;
    const xmin = Math.min(...xs), xmax = Math.max(...xs);
    const xr = (xmax - xmin) || 1;
    const posOf = (v) => (v - xmin) / xr;

    data.items.forEach((row, ri) => {
      const y = yBot - (ri + 0.5) * pitch;
      const gid = 'glh-' + ri;
      const stops = [];
      if (st.smooth) {
        for (let j = 0; j < row.vals.length; j++) {
          stops.push([posOf(xs[j]), colOf(row.vals[j])]);
          if (j < row.vals.length - 1) {
            const midX = (xs[j] + xs[j + 1]) / 2;
            const a = row.vals[j], b = row.vals[j + 1];
            const midV = isNaN(a) && isNaN(b) ? NaN : (isNaN(a) ? b : (isNaN(b) ? a : (a + b) / 2));
            stops.push([posOf(midX), colOf(midV)]);
          }
        }
      } else {
        row.vals.forEach((v, j) => stops.push([posOf(xs[j]), colOf(v)]));
      }
      defs.push('<linearGradient id="' + gid + '" x1="0" y1="0" x2="1" y2="0">'
        + stops.map((s) => '<stop offset="' + (s[0] * 100).toFixed(2) + '%" stop-color="' + s[1] + '"/>').join('')
        + '</linearGradient>');
      const rx = Math.max(0, Math.min(bandH / 2, bandH / 2 * st.round));
      out.push('<rect x="' + x0.toFixed(2) + '" y="' + (y - bandH / 2).toFixed(2) + '" width="' + plotW.toFixed(2)
        + '" height="' + bandH.toFixed(2) + '" rx="' + rx.toFixed(2) + '" fill="url(#' + gid + ')"/>');
      /* 行名（左侧，靠右对齐） */
      out.push('<text x="' + (x0 - 8).toFixed(2) + '" y="' + (y + st.rowSize * 0.36).toFixed(2)
        + '" font-size="' + st.rowSize + '" font-weight="600" fill="#2B2F45" text-anchor="end">'
        + esc(row.name) + '</text>');
    });

    /* 坐标轴：左 + 下 */
    out.push('<line x1="' + x0.toFixed(2) + '" y1="' + yTop.toFixed(2) + '" x2="' + x0.toFixed(2)
      + '" y2="' + yBot.toFixed(2) + '" stroke="#333333" stroke-width="1"/>');
    out.push('<line x1="' + x0.toFixed(2) + '" y1="' + yBot.toFixed(2) + '" x2="' + x1.toFixed(2)
      + '" y2="' + yBot.toFixed(2) + '" stroke="#333333" stroke-width="1"/>');

    /* X 刻度：整数位置，标签自动抽稀到 ~6 个 */
    const ints = [];
    for (let v = Math.ceil(Math.min(...xs)); v <= Math.max(...xs); v++) ints.push(v);
    const step = Math.max(1, Math.ceil(ints.length / 6));
    let lastLab = -Infinity;
    ints.forEach((v) => {
      const px = x0 + posOf(v) * plotW;
      out.push('<line x1="' + px.toFixed(2) + '" y1="' + yBot.toFixed(2) + '" x2="' + px.toFixed(2)
        + '" y2="' + (yBot + 4).toFixed(2) + '" stroke="#333333" stroke-width="1"/>');
      /* 末尾那个刻度只在离前一个标签足够远时才补，避免 9 和 10 挤在一起 */
      const periodic = (v - ints[0]) % step === 0;
      const tail = v === ints[ints.length - 1] && (v - lastLab) >= step * 0.6;
      if (periodic || tail) {
        lastLab = v;
        out.push('<text x="' + px.toFixed(2) + '" y="' + (yBot + 4 + st.tickSize + 3).toFixed(2)
          + '" font-size="' + st.tickSize + '" fill="#2B2F45" text-anchor="middle">' + v + '</text>');
      }
    });

    /* 色标 */
    if (st.legend) {
      const cbx = x1 + 30;
      const cbh = plotH;
      const cby = yTop;
      const gid = 'cb-lh';
      const stops = pal.stops.slice().sort((a, b) => b[0] - a[0]);
      /* 顶部 = 最大值 */
      defs.push('<linearGradient id="' + gid + '" x1="0" y1="0" x2="0" y2="1">'
        + stops.map((s) => '<stop offset="' + ((1 - s[0]) * 100).toFixed(2) + '%" stop-color="'
          + colorAt(s[0], pal.stops, st.reverse) + '"/>').join('') + '</linearGradient>');
      out.push('<rect x="' + cbx.toFixed(2) + '" y="' + cby.toFixed(2) + '" width="14" height="' + cbh.toFixed(2)
        + '" fill="url(#' + gid + ')" stroke="#333333" stroke-width="0.8"/>');
      const nT = Math.max(2, Math.round(st.cbTicks));
      for (let i = 0; i < nT; i++) {
        const f = i / (nT - 1);                 /* 0 = 顶部（最大值） */
        const yy = cby + cbh * f;
        const val = vmax - (vmax - vmin) * f;
        const shown = Math.abs(val) < 0.05 ? 0 : Math.round(val * 10) / 10;
        out.push('<line x1="' + (cbx + 14).toFixed(2) + '" y1="' + yy.toFixed(2) + '" x2="' + (cbx + 17).toFixed(2)
          + '" y2="' + yy.toFixed(2) + '" stroke="#333333" stroke-width="0.8"/>');
        out.push('<text x="' + (cbx + 20).toFixed(2) + '" y="' + (yy + st.tickSize * 0.36).toFixed(2)
          + '" font-size="' + st.tickSize + '" fill="#2B2F45">'
          + (Number.isInteger(shown) ? shown.toFixed(1) : String(shown)) + '</text>');
      }
    }

    out.splice(1, 0, '<defs>' + defs.join('') + '</defs>');
    out.push('</svg>');
    data.vminUsed = vmin;
    data.vmaxUsed = vmax;
    data.bandH = bandH;
    return out.join('');
  }

  function toCsv(data) {
    const head = ['name'].concat(data.colNames);
    const lines = [head.join(',')];
    data.items.forEach((r) => lines.push([r.name].concat(r.vals.map((v) => (isNaN(v) ? '' : v))).join(',')));
    return lines.join('\n');
  }

  root.LHM = { DEFAULT_STYLE, PALETTES, PALETTE_NAMES, parse, render, toCsv, colorAt };
})(typeof window !== 'undefined' ? window : this);
