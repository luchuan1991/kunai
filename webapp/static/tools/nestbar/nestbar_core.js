/* 嵌套误差柱状图内核
 *
 * 形态（对齐平台卡片截图）：
 *   · 每组只允许两个水平：外层（宽、浅青底）套内层（窄、米黄）；
 *   · 两根柱都从 0 起画，各自带 ±误差（标准误 / 标准差 / 95%CI）；
 *   · 横轴是变量名，纵轴 0 起、整齐步长，浅灰横网格；图例在右侧，色块 + 文字。
 *
 * 口径（从 1658×755 原图量的）：
 *   外层 #8CD4C8、内层 #FCFCB4（浅青 / 米黄）；外柱占槽 0.62、内柱 0.33；误差棒黑 1.2 带竖帽。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    original: { name: '原图（浅青 / 米黄）', colors: ['#8CD4C8', '#FCFCB4'] },
    blueorange: { name: '蓝 / 橙', colors: ['#8CC4DE', '#FBD3A0'] },
    purple: { name: '紫 / 浅绿', colors: ['#B9A6D8', '#CFE6B8'] },
  };
  const PALETTE_NAMES = Object.keys(PALETTES).reduce((o, k) => { o[k] = PALETTES[k].name; return o; }, {});

  const DEFAULT_STYLE = {
    palette: 'original',
    colors: [],
    errType: 'se',        /* se | sd | ci */
    outerRatio: 0.62,
    innerRatio: 0.33,
    slotRatio: 0.72,
    outerAlpha: 1,
    errWidth: 1.2,
    errColor: '#222222',
    capPx: 7,
    axisShow: true,
    axisColor: '#333333',
    tickSize: 11,
    tickColor: '#333333',
    tickLen: 4,
    step: 0,
    grid: true,
    gridColor: '#E8E8E8',
    catSize: 12,
    catBold: true,
    xTitle: '',
    yTitle: '',
    axisTitleSize: 13,
    legend: true,
    legendSize: 12,
    legendPos: 'right',
    titleText: '',
    titleSize: 15,
    titleColor: '#2B2F45',
    width: 760,
    height: 520,
  };

  const esc = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const isNum = (v) => v !== null && v !== '' && v !== undefined && isFinite(+v);
  const n2 = (v) => (Math.round(v * 100) / 100).toString();

  function niceStep(span, target) {
    if (!(span > 0)) return 1;
    const raw = span / Math.max(1, target);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const f = raw / mag;
    const cand = [1, 1.5, 2, 2.5, 3, 4, 5, 10];
    let pick = 10;
    for (let i = 0; i < cand.length; i++) { if (cand[i] >= f - 1e-9) { pick = cand[i]; break; } }
    return mag * pick;
  }
  function fmtNum(v, step) {
    let dec = 0;
    for (let d = 0; d <= 6; d++) {
      const k = step * Math.pow(10, d);
      if (Math.abs(k - Math.round(k)) < 1e-7) { dec = d; break; }
    }
    return v.toFixed(Math.min(dec, 2)).replace(/\.0+$/, '');
  }
  /* 小样本 t 值（双侧 95%），只覆盖 n=2..30，够用 */
  const T95 = [12.71, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228, 2.201, 2.179,
    2.16, 2.145, 2.131, 2.12, 2.11, 2.101, 2.093, 2.086, 2.08, 2.074, 2.069, 2.064, 2.06, 2.056,
    2.052, 2.048, 2.045];
  const t95 = (n) => (n >= 31 ? 1.96 : (T95[Math.max(0, n - 2)] || 1.96));

  /* 宽表：首列分组（只取前两个水平），其余每列一个变量；同格多行 = 重复观测 */
  function parse(obj) {
    let rows = Array.isArray(obj) ? obj : (obj && obj.rows) || [];
    rows = rows.map((r) => (Array.isArray(r) ? r.slice() : []));
    const empty = { groups: [], vars: [], cells: [], empty: true, skipped: 0, vmax: 0 };
    if (!rows.length) return empty;

    const head = (rows[0] || []).map((x) => String(x == null ? '' : x).trim());
    const nCol = Math.max.apply(null, rows.map((r) => r.length));
    const rest = head.slice(1).filter((h) => h !== '');
    const hasHead = rest.length > 0 && rest.filter((h) => isNum(h)).length <= rest.length / 2;
    const body = hasHead ? rows.slice(1) : rows;

    const vars = [];
    for (let j = 1; j < nCol; j++) vars.push(hasHead && head[j] ? head[j] : ('V' + j));
    const groups = [];
    const acc = new Map();
    let skipped = 0;
    body.forEach((r) => {
      const g = String(r[0] == null ? '' : r[0]).trim();
      if (!g) { skipped++; return; }
      if (groups.indexOf(g) < 0) groups.push(g);
      vars.forEach((v, j) => {
        const x = r[j + 1];
        if (!isNum(x)) return;
        const k = g + '\u0001' + v;
        if (!acc.has(k)) acc.set(k, { g, v, n: 0, sum: 0, sq: 0 });
        const a = acc.get(k);
        a.n++; a.sum += +x; a.sq += (+x) * (+x);
      });
    });
    if (!acc.size) return empty;

    const cells = [];
    let vmax = 0;
    acc.forEach((a) => {
      const mean = a.sum / a.n;
      const sd = a.n > 1 ? Math.sqrt(Math.max(0, (a.sq - a.n * mean * mean) / (a.n - 1))) : 0;
      const se = sd / Math.sqrt(Math.max(1, a.n));
      const ci = t95(a.n) * se;
      cells.push({ g: a.g, v: a.v, n: a.n, mean, sd, se, ci });
      const top = mean + Math.max(sd, se, ci);
      if (top > vmax) vmax = top;
    });
    return { groups: groups.slice(0, 2), allGroups: groups, vars, cells, vmax, skipped, empty: false };
  }

  function render(data, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(340, +st.width || 760);
    const H = Math.max(300, +st.height || 520);
    const pal = PALETTES[st.palette] || PALETTES.original;
    const c1 = (Array.isArray(st.colors) && st.colors[0]) || pal.colors[0];
    const c2 = (Array.isArray(st.colors) && st.colors[1]) || pal.colors[1];
    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial, Helvetica, sans-serif">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');
    if (data.empty) {
      out.push('<text x="' + (W / 2) + '" y="' + (H / 2) + '" font-size="14" fill="#999999"'
        + ' text-anchor="middle">没有可画的数据（首列两个分组，其余每列一个变量）</text></svg>');
      return out.join('');
    }

    const errOf = (c) => (st.errType === 'sd' ? c.sd : (st.errType === 'ci' ? c.ci : c.se));
    let vmax = 0;
    data.cells.forEach((c) => { const t = c.mean + errOf(c); if (t > vmax) vmax = t; });
    const step = +st.step > 0 ? +st.step : niceStep(Math.max(vmax, 1), 6);
    const axisMax = Math.max(step, Math.ceil(Math.max(vmax, 1e-9) / step - 1e-9) * step);
    const ticks = [];
    for (let v = 0; v <= axisMax + step * 1e-6; v += step) ticks.push(+v.toFixed(10));

    let top = 12;
    if (st.titleText) {
      out.push('<text x="' + (W / 2) + '" y="' + (top + st.titleSize) + '" font-size="' + st.titleSize
        + '" fill="' + st.titleColor + '" text-anchor="middle" font-weight="600">'
        + esc(st.titleText) + '</text>');
      top += st.titleSize * 1.9;
    }
    const legW = st.legend ? Math.round(st.legendSize * 5.2) : 0;
    const padL = Math.ceil(10 + String(Math.round(axisMax)).length * st.tickSize * 0.62 + 10);
    const padB = st.tickSize + (st.xTitle ? st.axisTitleSize * 2 : 0) + 18;
    const x0 = padL;
    const x1 = W - (st.legend ? legW + 16 : 18);
    const yBot = H - padB;
    const plotH = Math.max(40, yBot - top - 10);
    const yOf = (v) => yBot - (v / axisMax) * plotH;
    const slot = (x1 - x0) / data.vars.length;
    const cxOf = (i) => x0 + (i + 0.5) * slot;
    const slotW = slot * Math.max(0.2, Math.min(1, +st.slotRatio || 0.72));
    const outerW = slotW;
    const innerW = slotW * Math.max(0.1, Math.min(1, (+st.innerRatio || 0.33) / (+st.outerRatio || 0.62)));

    /* 网格 + 刻度 */
    if (st.grid) {
      ticks.forEach((v) => {
        if (v === 0) return;
        out.push('<line x1="' + n2(x0) + '" y1="' + n2(yOf(v)) + '" x2="' + n2(x1) + '" y2="'
          + n2(yOf(v)) + '" stroke="' + st.gridColor + '" stroke-width="1"/>');
      });
    }
    if (st.axisShow) {
      out.push('<line x1="' + n2(x0) + '" y1="' + n2(top) + '" x2="' + n2(x0) + '" y2="' + n2(yBot)
        + '" stroke="' + st.axisColor + '" stroke-width="1"/>');
      out.push('<line x1="' + n2(x0) + '" y1="' + n2(yBot) + '" x2="' + n2(x1) + '" y2="' + n2(yBot)
        + '" stroke="' + st.axisColor + '" stroke-width="1"/>');
      ticks.forEach((v) => {
        out.push('<line x1="' + n2(x0 - (+st.tickLen)) + '" y1="' + n2(yOf(v)) + '" x2="' + n2(x0)
          + '" y2="' + n2(yOf(v)) + '" stroke="' + st.axisColor + '" stroke-width="1"/>');
        out.push('<text x="' + n2(x0 - (+st.tickLen) - 4) + '" y="' + n2(yOf(v) + st.tickSize * 0.34)
          + '" font-size="' + st.tickSize + '" fill="' + st.tickColor + '" text-anchor="end">'
          + fmtNum(v, step) + '</text>');
      });
    }

    /* 柱：外层（宽）+ 内层（窄），各自带误差棒 */
    const cellOf = (g, v) => data.cells.find((c) => c.g === g && c.v === v);
    data.vars.forEach((v, i) => {
      const cx = cxOf(i);
      const g1 = data.groups[0];
      const g2 = data.groups[1];
      const draw = (c, w, color, op) => {
        if (!c) return;
        const y = yOf(c.mean);
        out.push('<rect x="' + n2(cx - w / 2) + '" y="' + n2(y) + '" width="' + n2(w) + '" height="'
          + n2(Math.max(0.6, yBot - y)) + '" fill="' + color + '"'
          + (op < 1 ? ' fill-opacity="' + op + '"' : '') + '><title>' + esc(c.g) + ' · ' + esc(v)
          + '：均值 ' + c.mean.toFixed(3) + '，n=' + c.n + '，' + st.errType + '='
          + errOf(c).toFixed(3) + '</title></rect>');
        const e = errOf(c);
        if (e > 0 && +st.errWidth > 0) {
          const yA = yOf(c.mean - e);
          const yB = yOf(c.mean + e);
          const cap = +st.capPx || 0;
          out.push('<line x1="' + n2(cx) + '" y1="' + n2(yA) + '" x2="' + n2(cx) + '" y2="' + n2(yB)
            + '" stroke="' + st.errColor + '" stroke-width="' + st.errWidth + '"/>');
          if (cap > 0) {
            out.push('<line x1="' + n2(cx - cap) + '" y1="' + n2(yA) + '" x2="' + n2(cx + cap) + '" y2="'
              + n2(yA) + '" stroke="' + st.errColor + '" stroke-width="' + st.errWidth + '"/>');
            out.push('<line x1="' + n2(cx - cap) + '" y1="' + n2(yB) + '" x2="' + n2(cx + cap) + '" y2="'
              + n2(yB) + '" stroke="' + st.errColor + '" stroke-width="' + st.errWidth + '"/>');
          }
        }
      };
      draw(cellOf(g1, v), outerW, c1, +st.outerAlpha);
      draw(cellOf(g2, v), innerW, c2, 1);
      out.push('<text x="' + n2(cx) + '" y="' + n2(yBot + st.tickSize + 8) + '" font-size="' + st.catSize
        + '" fill="#222222" text-anchor="middle"' + (st.catBold ? ' font-weight="700"' : '') + '>'
        + esc(v) + '</text>');
    });

    /* 图例 */
    if (st.legend) {
      const lx = x1 + 12;
      const rows2 = [[data.groups[0] || '外层', c1], [data.groups[1] || '内层', c2]];
      let ly = (top + yBot) / 2 - (rows2.length - 1) * st.legendSize * 1.1;
      rows2.forEach(([nm, col]) => {
        out.push('<rect x="' + n2(lx) + '" y="' + n2(ly - st.legendSize * 0.75) + '" width="'
          + n2(st.legendSize) + '" height="' + n2(st.legendSize) + '" fill="' + col
          + '" stroke="#555555" stroke-width="0.8"/>');
        out.push('<text x="' + n2(lx + st.legendSize + 6) + '" y="' + n2(ly) + '" font-size="'
          + st.legendSize + '" fill="#222222">' + esc(nm) + '</text>');
        ly += st.legendSize * 2.2;
      });
    }

    if (st.xTitle) {
      out.push('<text x="' + n2((x0 + x1) / 2) + '" y="' + n2(H - 6) + '" font-size="' + st.axisTitleSize
        + '" fill="#222222" text-anchor="middle" font-weight="600">' + esc(st.xTitle) + '</text>');
    }
    if (st.yTitle) {
      const ty = (top + yBot) / 2;
      out.push('<text x="14" y="' + n2(ty) + '" font-size="' + st.axisTitleSize + '" fill="#222222"'
        + ' text-anchor="middle" font-weight="600" transform="rotate(-90 14 ' + n2(ty) + ')">'
        + esc(st.yTitle) + '</text>');
    }

    out.push('</svg>');
    data.axisMax = axisMax; data.stepUsed = step; data.ticks = ticks;
    return out.join('');
  }

  function toCsv(data) {
    const lines = ['group,var,n,mean,sd,se,ci95'];
    data.cells.forEach((c) => lines.push([c.g, c.v, c.n, c.mean.toFixed(4), c.sd.toFixed(4),
      c.se.toFixed(4), c.ci.toFixed(4)].join(',')));
    return lines.join('\n');
  }

  root.NEB = { DEFAULT_STYLE, PALETTES, PALETTE_NAMES, parse, render, toCsv };
})(typeof window !== 'undefined' ? window : this);
