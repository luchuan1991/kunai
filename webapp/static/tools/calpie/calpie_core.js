/* 日历饼图内核
 *
 * 形态（对齐平台卡片截图）：
 *   · 按日历排：上方星期表头（Sun…Sat），下面每格一天，格内左上角写日号、中间一个饼；
 *   · 饼的各扇＝当天各项占比（本图 Work / Entertainment / Sleep），扇与扇之间留白色细缝；
 *   · 顶部写月份（取数据里第一个日期所在月），底部一行图例（色块 + 名称）。
 *
 * 口径（从 1678×804 原图量的）：蓝色 #6C8FE0 / 洋红 #C0399F / 橙 #F5A63C；饼半径≈格宽 0.32。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    original: { name: '原图三色（蓝 / 洋红 / 橙）', colors: ['#6C8FE0', '#C0399F', '#F5A63C', '#5CB85C', '#8E7CC3', '#B0B0B0'] },
    soft: { name: '柔和三色', colors: ['#7FA6D8', '#D48FB0', '#E8B96A', '#8FC08A', '#A99BC0', '#B9B9B9'] },
    vivid: { name: '鲜亮三色', colors: ['#2E86DE', '#C0269B', '#F39C12', '#27AE60', '#8E44AD', '#7F8C8D'] },
  };
  const PALETTE_NAMES = Object.keys(PALETTES).reduce((o, k) => { o[k] = PALETTES[k].name; return o; }, {});

  const DEFAULT_STYLE = {
    palette: 'original',
    colors: [],
    cellRatio: 0.98,
    pieR: 0.33,          /* 饼半径 / 格宽 */
    gapDeg: 1.2,         /* 扇之间白缝（度） */
    startDeg: 0,         /* 0 = 12 点起顺时针 */
    monthText: '',       /* 留空 = 用数据里的年月 */
    monthSize: 15,
    monthColor: '#111111',
    daySize: 9,
    dayColor: '#333333',
    legend: true,
    legendSize: 11,
    titleText: '',
    titleSize: 15,
    titleColor: '#2B2F45',
    width: 820,
    height: 700,
  };

  const esc = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const isNum = (v) => v !== null && v !== '' && v !== undefined && isFinite(+v);
  const n2 = (v) => (Math.round(v * 100) / 100).toString();
  const WD = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];

  function toDate(v) {
    if (v instanceof Date) return v;
    const s = String(v == null ? '' : v).trim();
    let m = s.match(/^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})/);
    if (m) return new Date(+m[1], +m[2] - 1, +m[3]);
    m = s.match(/^(\d{4})(\d{2})(\d{2})$/);
    if (m) return new Date(+m[1], +m[2] - 1, +m[3]);
    return null;
  }

  /* 宽表：首列日期，其余每列一项（Work / Entertainment / …） */
  function parse(obj) {
    let rows = Array.isArray(obj) ? obj : (obj && obj.rows) || [];
    rows = rows.map((r) => (Array.isArray(r) ? r.slice() : []));
    const empty = { days: [], parts: [], empty: true, skipped: 0, month: '' };
    if (!rows.length) return empty;

    const head = (rows[0] || []).map((x) => String(x == null ? '' : x).trim());
    const nCol = Math.max.apply(null, rows.map((r) => r.length));
    const hasHead = head.length > 1 && !toDate(head[0]);
    const body = hasHead ? rows.slice(1) : rows;
    const parts = [];
    for (let j = 1; j < nCol; j++) parts.push(hasHead && head[j] ? head[j] : ('S' + j));

    const days = [];
    let skipped = 0;
    body.forEach((r) => {
      const d = toDate(r[0]);
      if (!d) { skipped++; return; }
      const vals = parts.map((_, j) => (isNum(r[j + 1]) ? Math.max(0, +r[j + 1]) : 0));
      const sum = vals.reduce((a, b) => a + b, 0);
      days.push({ date: d, vals, sum });
    });
    if (!days.length) return empty;
    days.sort((a, b) => a.date - b.date);
    const d0 = days[0].date;
    const month = d0.getFullYear() + '-' + ('0' + (d0.getMonth() + 1)).slice(-2);
    return { days, parts, month, skipped, empty: false };
  }

  function render(data, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(400, +st.width || 820);
    const H = Math.max(320, +st.height || 700);
    const pal = PALETTES[st.palette] || PALETTES.original;
    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial, Helvetica, sans-serif">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');
    if (data.empty) {
      out.push('<text x="' + (W / 2) + '" y="' + (H / 2) + '" font-size="14" fill="#999999"'
        + ' text-anchor="middle">没有可画的数据（首列日期，其余每列一项）</text></svg>');
      return out.join('');
    }

    const d0 = data.days[0].date;
    const y = d0.getFullYear();
    const mo = d0.getMonth();
    const firstW = new Date(y, mo, 1).getDay();
    const nDay = new Date(y, mo + 1, 0).getDate();
    const nWeek = Math.ceil((firstW + nDay) / 7);

    let top = 12;
    if (st.titleText) {
      out.push('<text x="' + (W / 2) + '" y="' + (top + st.titleSize) + '" font-size="' + st.titleSize
        + '" fill="' + st.titleColor + '" text-anchor="middle" font-weight="600">' + esc(st.titleText) + '</text>');
      top += st.titleSize * 1.7;
    }
    out.push('<text x="' + (W / 2) + '" y="' + (top + st.monthSize) + '" font-size="' + st.monthSize
      + '" fill="' + st.monthColor + '" text-anchor="middle" font-weight="700">'
      + esc(st.monthText || data.month) + '</text>');
    top += st.monthSize * 2.2;

    const legH = st.legend ? st.legendSize * 2.4 : 0;
    const padX = 16;
    const gridW = W - padX * 2;
    const cellW = gridW / 7;
    const availH = H - top - 26 - legH;
    const cellH = Math.min(cellW, availH / nWeek);
    const gridH = cellH * nWeek;
    const gx = padX + (gridW - cellW * 7) / 2;
    const gy = top + 14;

    /* 星期表头 */
    WD.forEach((w, i) => {
      out.push('<text x="' + n2(gx + cellW * (i + 0.5)) + '" y="' + n2(top + 4) + '" font-size="'
        + Math.round(st.daySize * 1.1) + '" fill="#333333" text-anchor="middle" font-weight="700">'
        + w + '</text>');
    });

    /* 逐格画饼 */
    const byDay = {};
    data.days.forEach((d) => { byDay[d.date.getDate()] = d; });
    const colors = data.parts.map((_, j) => (Array.isArray(st.colors) && st.colors[j]) || pal.colors[j % pal.colors.length]);
    const R = cellW * Math.max(0.1, Math.min(0.48, +st.pieR || 0.33));
    for (let n = 1; n <= nDay; n++) {
      const idx = firstW + n - 1;
      const col = idx % 7;
      const row = Math.floor(idx / 7);
      const ccx = gx + cellW * (col + 0.5);
      const ccy = gy + cellH * row + cellH * 0.56;
      out.push('<text x="' + n2(ccx - R - 2) + '" y="' + n2(ccy - R + st.daySize * 0.2) + '" font-size="'
        + st.daySize + '" fill="' + st.dayColor + '" text-anchor="end">' + (n < 10 ? '0' + n : n) + '</text>');
      const d = byDay[n];
      if (!d || !(d.sum > 0)) continue;
      let a = +st.startDeg || 0;
      const gap = Math.max(0, +st.gapDeg || 0);
      d.vals.forEach((v, j) => {
        if (!(v > 0)) return;
        const sweep = (v / d.sum) * 360;
        const a0 = a + (gap / 2);
        const a1 = a + sweep - (gap / 2);
        a += sweep;
        if (a1 <= a0) return;
        const p0 = [ccx + R * Math.cos((a0 - 90) * Math.PI / 180), ccy + R * Math.sin((a0 - 90) * Math.PI / 180)];
        const p1 = [ccx + R * Math.cos((a1 - 90) * Math.PI / 180), ccy + R * Math.sin((a1 - 90) * Math.PI / 180)];
        const big = (a1 - a0) > 180 ? 1 : 0;
        const dpath = 'M' + n2(ccx) + ' ' + n2(ccy) + 'L' + n2(p0[0]) + ' ' + n2(p0[1])
          + 'A' + n2(R) + ' ' + n2(R) + ' 0 ' + big + ' 1 ' + n2(p1[0]) + ' ' + n2(p1[1]) + 'Z';
        out.push('<path d="' + dpath + '" fill="' + colors[j] + '"><title>'
          + esc(data.month) + '-' + (n < 10 ? '0' + n : n) + ' · ' + esc(data.parts[j]) + '：' + v
          + '（' + (v / d.sum * 100).toFixed(1) + '%）</title></path>');
      });
    }

    /* 图例 */
    if (st.legend) {
      const sz = st.legendSize;
      const items = data.parts.map((p, j) => ({ p, c: colors[j], w: sz * 0.86 + 5 + String(p).length * sz * 0.56 }));
      const total = items.reduce((s, it) => s + it.w, 0) + 18 * (items.length - 1);
      let lx = (W - total) / 2;
      const ly = H - legH / 2 - 4;
      items.forEach((it) => {
        out.push('<rect x="' + n2(lx) + '" y="' + n2(ly - sz * 0.8) + '" width="' + n2(sz * 0.86)
          + '" height="' + n2(sz * 0.86) + '" fill="' + it.c + '"/>');
        out.push('<text x="' + n2(lx + sz * 0.86 + 5) + '" y="' + n2(ly) + '" font-size="' + sz
          + '" fill="#222222">' + esc(it.p) + '</text>');
        lx += it.w + 18;
      });
    }

    out.push('</svg>');
    data.cellW = cellW; data.cellH = cellH; data.firstW = firstW;
    return out.join('');
  }

  function toCsv(data) {
    const lines = [['date'].concat(data.parts).join(',')];
    data.days.forEach((d) => {
      const s = d.date;
      const iso = s.getFullYear() + '-' + ('0' + (s.getMonth() + 1)).slice(-2) + '-' + ('0' + s.getDate()).slice(-2);
      lines.push([iso].concat(d.vals).join(','));
    });
    return lines.join('\n');
  }

  root.CLP = { DEFAULT_STYLE, PALETTES, PALETTE_NAMES, parse, render, toCsv };
})(typeof window !== 'undefined' ? window : this);
