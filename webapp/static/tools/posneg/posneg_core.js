/* 正负柱状图（内嵌）—— positive / negative bar chart with an embedded net segment
 *
 * 一根柱子上下两段：零线以上是「正属性」（原卡：收入），零线以下是「负属性」（支出）；
 * 第三列（利润）不是叠加，而是**嵌在零线处的一小块灰色短条**，从 0 画到利润本身
 * （正数往上、负数往下），高度就是 |利润|，比柱子窄一截，正好压在零线上。
 *
 * 版式（对齐平台原卡片「正负柱状图（内嵌）」）
 * --------------------------------------------
 *   实测截图 1664×740，图形区折算到设计稿 700×470（截图坐标减 (235,234)）：
 *   纵轴 x=40（截图 275），零线 y=277.4（511.4），y=60 在 20（254）、y=-40 在 449（683）
 *   → 100 个单位铺 429px = 4.29px/单位；绘图区右边界 681（零线画到 916）。
 *   7 根柱：类目带宽 91.571，柱宽 48.5（宽比 0.53），灰块宽 19（柱宽的 0.39）。
 *
 * 两处看着像"画错"的地方（原卡就是这样）
 * --------------------------------------
 *   1) **柱体比刻度中心偏左 7.3px**。x 轴刻度与年份标签都在类目中心（320.5 / 321），
 *      柱心却在 313.5。默认照原卡偏移，把「柱位偏移」调成 0 就是标准居中。
 *   2) **没有横轴基线**，横向只有 y=0 那条浅灰线（#ADAEB0）；纵向只有左边一条轴，
 *      没有右边框、没有网格线、没有图例。
 *
 * 数值口径
 * --------
 *   收入按正方向画（取绝对值，用户填 10 或 +10 一样）、支出按负方向画（取绝对值再加负号，
 *   填 -18 或 18 一样）、利润按原符号画且标签带符号（原卡 2021 是 -9，与 42-35=7 并不相等，
 *   说明这一列是独立给定的，不做 收入+支出 的推算）。
 *
 * 返回纯 SVG 字符串，无 canvas / 无 WebGL，导出即矢量。
 */
(function (root) {
  'use strict';

  const DW = 700, DH = 470;
  const PL = 40, PR = 681;      /* 纵轴 x / 绘图区右边界 */
  const PT = 20, PB = 449;      /* y=60 / y=-40 的屏幕 y */
  const BAND = (PR - PL) / 7;   /* 91.571 */
  const BW = 48.5;              /* 柱宽 */
  const NW = 19;                /* 内嵌灰块宽 */
  const SHIFT = -7.3;           /* 原卡柱体相对刻度中心的横向偏移 */

  const DEFAULT_STYLE = {
    width: DW, height: DH, bg: '#ffffff',
    /* 文字 */
    font: 'Arial',
    valSize: 13.5, valColor: '#333333', valBold: true, valGap: 6,
    netSize: 13, netColor: '#333333', netBold: true,
    ySize: 13.4, yColor: '#000000', yBold: true,
    xSize: 13, xColor: '#000000', xBold: true,
    /* 标题 */
    titleOn: false, title: '', titleSize: 15, titleColor: '#1a1a1a', titleBold: true,
    titleGap: 10,
    /* 柱 */
    barRatio: 0.53,               /* 柱宽 48.5 ÷ 带宽 91.57 */
    netRatio: 0.39,               /* 灰块 19 ÷ 柱宽 48.5 */
    barShift: SHIFT,
    up: '#576d84', down: '#b03633', net: '#bbbbbb',
    upOn: true, downOn: true, netOn: true,
    /* 轴 */
    yMin: '', yMax: '', yStep: '',
    axisOn: true, axisColor: '#6e6f74', axisW: 1,
    xAxisOn: true, xAxisColor: '#6e6f74',
    zeroOn: true, zeroColor: '#adaeb0', zeroW: 1,
    yTickOn: true, yTickLen: 5, yTickColor: '#8a8a8f',
    xTickOn: true, xTickLen: 5, xTickColor: '#8a8a8f',
    yLabGap: 7,                   /* 刻度数字右缘到纵轴 */
    xLabGap: 19.0,                  /* 年份基线到 y 轴底 */
    valDec: 0, xRot: 0
  };

  /* ---------- 数字格式 ---------- */
  function fmt(v, dec) {
    const d = Math.max(0, dec | 0);
    const s = Math.abs(v).toFixed(d);
    const out = d > 0 ? s.replace(/\.?0+$/, '') : s;
    return (v < 0 ? '-' : '') + out;
  }
  function n1(v) { return Math.round(v * 10) / 10; }
  function n2(v) { return Math.round(v * 100) / 100; }

  function num(v) {
    if (v === null || v === undefined || v === '') return NaN;
    if (typeof v === 'number') return v;
    const s = String(v).replace(/[\s,，%]/g, '').replace(/[−–—]/g, '-');
    return /^[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?$/.test(s) ? parseFloat(s) : NaN;
  }

  /* ---------- 读表 ---------- */
  /* A 列名称、B 收入、C 支出、D 利润；表头有就跳，缺列按 B 顺序补 */
  function parseRows(grid) {
    const rows = Array.isArray(grid) ? grid : [];
    let head = null, start = 0;
    if (rows.length) {
      const r = rows[0].map((c) => String(c === null || c === undefined ? '' : c).trim());
      if (r.slice(1).some((c) => c !== '' && !isFinite(num(c)))) { head = r; start = 1; }
    }
    const out = [];
    for (let i = start; i < rows.length; i++) {
      const r = rows[i] || [];
      const name = String(r[0] === null || r[0] === undefined ? '' : r[0]).trim();
      const up = num(r[1]), down = num(r[2]), net = num(r[3]);
      if (!name && !isFinite(up) && !isFinite(down) && !isFinite(net)) continue;
      out.push({
        name: name || ('#' + (out.length + 1)),
        up: isFinite(up) ? Math.abs(up) : 0,
        down: isFinite(down) ? -Math.abs(down) : 0,
        net: isFinite(net) ? net : 0,
        hasNet: isFinite(net)
      });
    }
    return { head: head, rows: out, n: out.length };
  }

  /* ---------- 轴 ---------- */
  function niceNum(x) {
    if (!isFinite(x) || x <= 0) return 1;
    const e = Math.floor(Math.log(x) / Math.LN10);
    const f = x / Math.pow(10, e);
    const c = [1, 2, 2.5, 5, 10];
    let best = c[0];
    for (let i = 0; i < c.length; i++) {
      if (Math.abs(c[i] - f) < Math.abs(best - f)) best = c[i];
    }
    return best * Math.pow(10, e);
  }

  function axisOf(data, style) {
    const s = Object.assign({}, DEFAULT_STYLE, style || {});
    const rows = (data && data.rows) || [];
    let lo = 0, hi = 0;
    rows.forEach((r) => {
      hi = Math.max(hi, r.up, r.net);
      lo = Math.min(lo, r.down, r.net);
    });
    if (hi === 0 && lo === 0) hi = 1;
    let step = num(s.yStep);
    if (!isFinite(step) || step <= 0) step = niceNum((hi - lo) / 4);
    let max = num(s.yMax), min = num(s.yMin);
    if (!isFinite(max)) max = Math.ceil(hi / step) * step;
    if (!isFinite(min)) min = Math.floor(lo / step) * step;
    if (max <= min) max = min + step;
    const n = Math.round((max - min) / step);
    const ticks = [];
    for (let i = 0; i <= n; i++) ticks.push(n1(min + i * step));
    return { min: min, max: max, step: step, ticks: ticks, n: n };
  }

  /* ---------- 几何 ---------- */
  function geom(d, s) {
    const ax = d.ax || axisOf(d, s);
    const plotH = PB - PT;
    return {
      pl: PL, pr: PR, pt: PT, pb: PB,
      zero: PT + (ax.max / (ax.max - ax.min)) * plotH,
      unit: plotH / (ax.max - ax.min),
      band: (PR - PL) / Math.max(1, d.rows.length),
      plotH: plotH
    };
  }

  function build(data, style) {
    const s = Object.assign({}, DEFAULT_STYLE, style || {});
    const d = (data && data.rows) ? data : parseRows(data);
    const chk = (data && data._style) || {};
    const ax = axisOf(d, Object.assign({}, s, chk));
    return { rows: d.rows, head: d.head, n: d.rows.length, ax: ax };
  }

  /* ---------- 渲染 ---------- */
  function render(data, style) {
    const s = Object.assign({}, DEFAULT_STYLE, style || {});
    const d = (data && data.rows) ? data : build(data, s);
    const ax = d.ax || axisOf(d, s);
    const g = geom(d, s);
    const F = ' font-family="' + s.font + '"';
    const yOf = (v) => g.zero - v * g.unit;
    const xs = d.rows.length ? (PR - PL) / d.rows.length : BAND;
    const bw = Math.max(1, xs * s.barRatio);
    const nw = Math.max(1, bw * s.netRatio);
    const sh = +s.barShift || 0;
    const out = [];

    out.push('<rect x="0" y="0" width="' + s.width + '" height="' + s.height + '" fill="' + s.bg + '"/>');

    /* ---- 标题 ---- */
    if (s.titleOn && s.title) {
      out.push('<text x="' + n1(PL) + '" y="' + n1(PT - s.titleGap) + '"' + F + ' font-size="' + s.titleSize
        + '" fill="' + s.titleColor + '"' + (s.titleBold ? ' font-weight="700"' : '') + '>'
        + String(s.title) + '</text>');
    }

    /* ---- 零线（在柱子下面，柱体自己会盖住它） ---- */
    if (s.zeroOn) {
      out.push('<line x1="' + n2(PL) + '" y1="' + n2(g.zero) + '" x2="' + n2(PR) + '" y2="' + n2(g.zero)
        + '" stroke="' + s.zeroColor + '" stroke-width="' + s.zeroW + '"/>');
    }

    /* ---- 底部横轴（原卡在 y 轴底有一条，从轴的左端 5px 处起） ---- */
    if (s.xAxisOn) {
      out.push('<line x1="' + n2(PL - s.yTickLen) + '" y1="' + n2(PB + 0.4) + '" x2="' + n2(PR) + '" y2="'
        + n2(PB + 0.4) + '" stroke="' + s.xAxisColor + '" stroke-width="1"/>');
    }

    /* ---- 柱 ---- */
    let bars = '<g>';
    d.rows.forEach((r, i) => {
      const cx = PL + xs * (i + 0.5) + sh;
      const x = cx - bw / 2;
      const yUp = yOf(Math.max(0, r.up));
      const yDn = yOf(Math.min(0, r.down));
      if (s.upOn && r.up > 0) {
        bars += '<rect x="' + n2(x) + '" y="' + n2(yUp) + '" width="' + n2(bw) + '" height="'
          + n2(g.zero - yUp) + '" fill="' + s.up + '"/>';
      }
      if (s.downOn && r.down < 0) {
        bars += '<rect x="' + n2(x) + '" y="' + n2(g.zero) + '" width="' + n2(bw) + '" height="'
          + n2(yDn - g.zero) + '" fill="' + s.down + '"/>';
      }
      if (s.netOn && r.hasNet && r.net !== 0) {
        const yN = yOf(r.net);
        const top = Math.min(g.zero, yN);
        const h = Math.max(1, Math.abs(yN - g.zero));
        bars += '<rect x="' + n2(cx - nw / 2) + '" y="' + n2(top) + '" width="' + n2(nw) + '" height="'
          + n2(h) + '" fill="' + s.net + '"/>';
      }
    });
    out.push(bars + '</g>');

    /* ---- 柱外数值 ---- */
    let vt = '<g>';
    d.rows.forEach((r, i) => {
      const cx = PL + xs * (i + 0.5) + sh;
      const yUp = yOf(Math.max(0, r.up));
      const yDn = yOf(Math.min(0, r.down));
      const cap = s.valSize * 0.72;
      if (r.up > 0) {
        vt += '<text x="' + n2(cx) + '" y="' + n2(yUp - s.valGap) + '" text-anchor="middle"' + F
          + ' font-size="' + s.valSize + '" fill="' + s.valColor + '"'
          + (s.valBold ? ' font-weight="700"' : '') + '>' + fmt(r.up, s.valDec) + '</text>';
      }
      if (r.down < 0) {
        vt += '<text x="' + n2(cx) + '" y="' + n2(yDn + s.valGap + cap) + '" text-anchor="middle"' + F
          + ' font-size="' + s.valSize + '" fill="' + s.valColor + '"'
          + (s.valBold ? ' font-weight="700"' : '') + '>' + fmt(r.down, s.valDec) + '</text>';
      }
    });
    out.push(vt + '</g>');

    /* ---- 内嵌灰块里的数字（居中） ---- */
    let nt = '<g>';
    d.rows.forEach((r, i) => {
      if (!s.netOn || !r.hasNet || r.net === 0) return;
      const cx = PL + xs * (i + 0.5) + sh;
      const yN = yOf(r.net);
      const mid = (g.zero + yN) / 2 + s.netSize * 0.36;
      nt += '<text x="' + n2(cx) + '" y="' + n2(mid) + '" text-anchor="middle"' + F
        + ' font-size="' + s.netSize + '" fill="' + s.netColor + '"'
        + (s.netBold ? ' font-weight="700"' : '') + '>' + fmt(r.net, s.valDec) + '</text>';
    });
    out.push(nt + '</g>');

    /* ---- 纵轴 + 刻度 ---- */
    let ya = '';
    if (s.axisOn) {
      ya += '<line x1="' + n2(PL + 0.5) + '" y1="' + n2(PT) + '" x2="' + n2(PL + 0.5) + '" y2="' + n2(PB)
        + '" stroke="' + s.axisColor + '" stroke-width="' + s.axisW + '"/>';
    }
    if (s.yTickOn) {
      let g2 = '';
      ax.ticks.forEach((t) => {
        const y = yOf(t);
        if (y < PT - 0.5 || y > PB + 0.5) return;
        g2 += '<line x1="' + n2(PL - s.yTickLen) + '" y1="' + n2(y) + '" x2="' + n2(PL) + '" y2="' + n2(y) + '"/>';
      });
      if (g2) ya += '<g stroke="' + s.yTickColor + '" stroke-width="1">' + g2 + '</g>';
    }
    if (s.yLabGap >= 0) {
      let g3 = '';
      ax.ticks.forEach((t) => {
        const y = yOf(t);
        if (y < PT - 0.5 || y > PB + 0.5) return;
        g3 += '<text x="' + n2(PL - s.yLabGap) + '" y="' + n2(y + s.ySize * 0.38) + '" text-anchor="end"' + F
          + ' font-size="' + s.ySize + '" fill="' + s.yColor + '"'
          + (s.yBold ? ' font-weight="700"' : '') + '>' + fmt(t, 0) + '</text>';
      });
      if (g3) ya += '<g>' + g3 + '</g>';
    }
    out.push(ya ? '<g>' + ya + '</g>' : '');

    /* ---- 类目名 + x 刻度 ---- */
    let xa = '';
    if (s.xTickOn) {
      let g4 = '';
      d.rows.forEach((r, i) => {
        const x = PL + xs * (i + 0.5);
        g4 += '<line x1="' + n2(x) + '" y1="' + n2(PB) + '" x2="' + n2(x) + '" y2="' + n2(PB + s.xTickLen) + '"/>';
      });
      if (g4) xa += '<g stroke="' + s.xTickColor + '" stroke-width="1">' + g4 + '</g>';
    }
    let g5 = '';
    d.rows.forEach((r, i) => {
      const x = PL + xs * (i + 0.5);
      if (s.xRot) {
        g5 += '<text transform="translate(' + n2(x + 4) + ',' + n2(PB + s.xLabGap) + ') rotate(' + s.xRot + ')"'
          + F + ' font-size="' + s.xSize + '" fill="' + s.xColor + '"'
          + (s.xBold ? ' font-weight="700"' : '') + '>' + r.name + '</text>';
      } else {
        g5 += '<text x="' + n2(x) + '" y="' + n2(PB + s.xLabGap) + '" text-anchor="middle"' + F
          + ' font-size="' + s.xSize + '" fill="' + s.xColor + '"'
          + (s.xBold ? ' font-weight="700"' : '') + '>' + r.name + '</text>';
      }
    });
    if (g5) xa += '<g>' + g5 + '</g>';
    out.push(xa ? '<g>' + xa + '</g>' : '');

    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + s.width + '" height="' + s.height
      + '" viewBox="0 0 ' + s.width + ' ' + s.height + '">' + out.join('') + '</svg>';
  }

  /* ---------- 导出用：把当前数据摊回 CSV ---------- */
  function toCsv(data) {
    const d = (data && data.rows) ? data : parseRows(data);
    const lines = ['名称,正,负,内嵌'];
    d.rows.forEach((r) => lines.push([r.name, r.up, r.down, r.net].join(',')));
    return lines.join('\n');
  }

  root.POSNEG = {
    DEFAULT_STYLE: DEFAULT_STYLE,
    parseRows: parseRows,
    axisOf: axisOf,
    geom: geom,
    build: build,
    render: render,
    fmt: fmt,
    toCsv: toCsv,
    DW: DW, DH: DH
  };
})(typeof window !== 'undefined' ? window : this);
