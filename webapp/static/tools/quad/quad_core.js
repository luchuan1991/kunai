/* 四象限图内核（分组折线散点 + 十字分割 + 四象限色块）
 *
 * 输入：3 列 —— group（组名）、X、Y
 *   每行一个观测点；同一 group 的行按行序连成一条折线。
 *
 * 出图：以 (splitX, splitY) 为十字分割线，把绘图区分成四个象限，
 *   每象限从外角到中心做浅色渐变；每组一条彩色折线 + 小圆点，
 *   组名直接标在曲线旁（不用图例），四角可写象限标签。
 *
 * 口径
 * ----
 * 1. 分割线默认取 X / Y 的中位数（四象限图的常规做法），可手工指定。
 * 2. 折线按行序连接，不排序；同组内行序即轨迹顺序。
 * 3. 坐标轴范围按数据 min/max 向外扩到整齐刻度。
 * 4. 返回纯 SVG 字符串。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    quad: ['#c8a13a', '#2f6fbf', '#3aa35a', '#e05a5a', '#8e6bbf', '#3aa3a3', '#e08a3a', '#7a7a7a'],
    set1: ['#4e79a7', '#f28e2b', '#59a14f', '#e15759', '#b07aa1', '#76b7b2', '#edc948', '#9c755f'],
    set2: ['#66c2a5', '#fc8d62', '#8da0cb', '#e78ac3', '#a6d854', '#ffd92f', '#e5c494', '#b3b3b3'],
  };
  const PALETTE_NAMES = { quad: '四象限（金/蓝/绿/红）', set1: 'Set1（明亮八色）', set2: 'Set2（柔和八色）' };

  const DEFAULT_STYLE = {
    width: 700, height: 600,
    title: '', font: 'Arial', titleSize: 14, titleColor: '#1c2230', titleBold: false,
    xlab: 'X', ylab: 'Y',
    labelColor: '#555555', labelSize: 11, axisTitleSize: 13,
    palette: 'quad', colors: null,
    lw: 1.4, pt: 2.6, line: true,
    splitX: null, splitY: null,
    /* 四象限背景与角标 */
    bg: true, bgAlpha: 1,
    corner: true, cornerSize: 12,
    cLT: '紧急的', cRT: '重要的', cLB: '不重要', cRB: '不紧急',
    cornerColor: '#3a4252',
    grid: false, gridColor: '#eef0f4',
    legend: false, legendSize: 11,
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function fam(f) {
    if (!f || f === 'Arial') return '"Arial", "Helvetica Neue", "Microsoft YaHei", sans-serif';
    if (f === 'Times') return '"Times New Roman", "Songti SC", "SimSun", serif';
    return '"' + f + '", "Arial", "Microsoft YaHei", sans-serif';
  }
  function T(x, y, s, o) {
    o = o || {};
    const ang = o.rotate
      ? ' transform="rotate(' + o.rotate + ' ' + (+x).toFixed(1) + ' ' + (+y).toFixed(1) + ')"' : '';
    return '<text x="' + (+x).toFixed(1) + '" y="' + (+y).toFixed(1) + '"'
      + ' font-family="' + esc(fam(o.font)) + '" font-size="' + (o.size || 11) + '"'
      + ' fill="' + (o.fill || '#333') + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + ang + '>' + esc(s) + '</text>';
  }
  function niceStep(span, target) {
    if (!(span > 0)) return 1;
    const raw = span / Math.max(1, target);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const f = raw / mag;
    return mag * (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10);
  }
  function ticksOf(lo, hi, target) {
    if (!(hi > lo)) hi = lo + 1;
    const step = niceStep(hi - lo, target || 5);
    const out = [];
    for (let v = Math.ceil(lo / step - 1e-9) * step; v <= hi + 1e-9; v += step) out.push(+v.toFixed(10));
    if (!out.length) out.push(lo, hi);
    return { ticks: out, step: step };
  }
  function fmt(v, step) {
    let dec = Math.max(0, -Math.floor(Math.log10(step) + 1e-9));
    while (dec < 6 && Math.abs(+(step * Math.pow(10, dec)).toFixed(6)
      - Math.round(step * Math.pow(10, dec))) > 1e-9) dec++;
    const s = (Math.abs(v) < step * 1e-9 ? 0 : v).toFixed(dec);
    return s === '-0' ? '0' : s;
  }
  function num(v) {
    if (v == null || v === '') return null;
    const n = typeof v === 'number' ? v : parseFloat(String(v).replace(/,/g, ''));
    return isFinite(n) ? n : null;
  }
  function padAxis(lo, hi, target) {
    if (!(hi > lo)) { hi = lo + 1; }
    const st = niceStep(hi - lo, target || 5);
    return { lo: +((Math.floor(lo / st) * st).toFixed(10)), hi: +((Math.ceil(hi / st) * st).toFixed(10)), step: st };
  }

  /* ---------------- 解析 ---------------- */
  function parseRows(rows) {
    if (!rows || !rows.length) throw new Error('没有数据');
    const body = rows.slice();
    const h = body[0] || [];
    if (num(h[1]) == null || num(h[2]) == null) body.shift();

    const map = {}, order = [];
    body.forEach((r) => {
      if (!r) return;
      const x = num(r[1]), y = num(r[2]);
      if (x == null || y == null) return;
      let g = r[0];
      if (g == null || g === '') g = '组1';
      g = String(g);
      if (!map[g]) { map[g] = []; order.push(g); }
      map[g].push([x, y]);
    });
    if (!order.length) throw new Error('第 2、3 列里没有可用的 X / Y 数值');

    const groups = order.map((k) => ({ name: k, pts: map[k], n: map[k].length }));
    const allX = [], allY = [];
    groups.forEach((g) => g.pts.forEach((p) => { allX.push(p[0]); allY.push(p[1]); }));
    const med = (a) => {
      const s = a.slice().sort((p, q) => p - q);
      const m = Math.floor(s.length / 2);
      return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
    };
    return {
      groups: groups, nGroups: groups.length, n: allX.length,
      ax: padAxis(Math.min.apply(null, allX), Math.max.apply(null, allX), 4),
      ay: padAxis(Math.min.apply(null, allY), Math.max.apply(null, allY), 4),
      medX: +med(allX).toFixed(4), medY: +med(allY).toFixed(4),
      xmin: +Math.min.apply(null, allX).toFixed(4), xmax: +Math.max.apply(null, allX).toFixed(4),
      ymin: +Math.min.apply(null, allY).toFixed(4), ymax: +Math.max.apply(null, allY).toFixed(4),
    };
  }

  /* ---------------- 出图 ---------------- */
  function render(d, st0) {
    const st = Object.assign({}, DEFAULT_STYLE, st0 || {});
    const W = +st.width || 700, H = +st.height || 600;
    const L = 62, R = 30, Tp = (st.title ? 52 : 30), B = 54;
    const x0 = L, x1 = W - R, y0 = Tp, y1 = H - B, iw = x1 - x0, ih = y1 - y0;

    const X = (v) => x0 + ((v - d.ax.lo) / ((d.ax.hi - d.ax.lo) || 1)) * iw;
    const Y = (v) => y1 - ((v - d.ay.lo) / ((d.ay.hi - d.ay.lo) || 1)) * ih;

    const font = st.font, lc = st.labelColor;
    const sx = st.splitX == null || st.splitX === '' ? d.medX : +st.splitX;
    const sy = st.splitY == null || st.splitY === '' ? d.medY : +st.splitY;
    const cx = X(sx), cy = Y(sy);
    const pal = PALETTES[st.palette] || PALETTES.quad;

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(font)) + '">');
    out.push('<defs>');
    const quads = [
      { id: 'qlt', a: [x0, y0], col: '#dcc9ef' },
      { id: 'qrt', a: [x1, y0], col: '#cfead8' },
      { id: 'qlb', a: [x0, y1], col: '#f8d7d7' },
      { id: 'qrb', a: [x1, y1], col: '#fbf3cf' },
    ];
    quads.forEach((q) => {
      out.push('<linearGradient id="' + q.id + '" gradientUnits="userSpaceOnUse" '
        + 'x1="' + q.a[0].toFixed(1) + '" y1="' + q.a[1].toFixed(1) + '" '
        + 'x2="' + cx.toFixed(1) + '" y2="' + cy.toFixed(1) + '">'
        + '<stop offset="0" stop-color="' + q.col + '" stop-opacity="' + (+st.bgAlpha || 1) + '"/>'
        + '<stop offset="1" stop-color="#ffffff" stop-opacity="' + (+st.bgAlpha || 1) + '"/>'
        + '</linearGradient>');
    });
    out.push('</defs>');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#ffffff"/>');

    /* 四象限色块 */
    if (st.bg) {
      out.push('<rect x="' + x0 + '" y="' + y0 + '" width="' + (cx - x0).toFixed(1) + '" height="'
        + (cy - y0).toFixed(1) + '" fill="url(#qlt)"/>');
      out.push('<rect x="' + cx.toFixed(1) + '" y="' + y0 + '" width="' + (x1 - cx).toFixed(1) + '" height="'
        + (cy - y0).toFixed(1) + '" fill="url(#qrt)"/>');
      out.push('<rect x="' + x0 + '" y="' + cy.toFixed(1) + '" width="' + (cx - x0).toFixed(1) + '" height="'
        + (y1 - cy).toFixed(1) + '" fill="url(#qlb)"/>');
      out.push('<rect x="' + cx.toFixed(1) + '" y="' + cy.toFixed(1) + '" width="' + (x1 - cx).toFixed(1) + '" height="'
        + (y1 - cy).toFixed(1) + '" fill="url(#qrb)"/>');
    }

    /* 网格 */
    const xt = ticksOf(d.ax.lo, d.ax.hi, 4), yt = ticksOf(d.ay.lo, d.ay.hi, 4);
    if (st.grid) {
      xt.ticks.forEach((v) => out.push('<line x1="' + X(v).toFixed(1) + '" y1="' + y0 + '" x2="'
        + X(v).toFixed(1) + '" y2="' + y1 + '" stroke="' + esc(st.gridColor) + '" stroke-width="1"/>'));
      yt.ticks.forEach((v) => out.push('<line x1="' + x0 + '" y1="' + Y(v).toFixed(1) + '" x2="' + x1 + '" y2="'
        + Y(v).toFixed(1) + '" stroke="' + esc(st.gridColor) + '" stroke-width="1"/>'));
    }

    /* 十字分割线 */
    out.push('<line x1="' + cx.toFixed(1) + '" y1="' + y0 + '" x2="' + cx.toFixed(1) + '" y2="' + y1
      + '" stroke="#6b7280" stroke-width="1.1"/>');
    out.push('<line x1="' + x0 + '" y1="' + cy.toFixed(1) + '" x2="' + x1 + '" y2="' + cy.toFixed(1)
      + '" stroke="#6b7280" stroke-width="1.1"/>');

    /* 各组折线 + 点 + 组名 */
    d.groups.forEach((g, i) => {
      const col = (st.colors && st.colors[i]) || pal[i % pal.length];
      const pts = g.pts.map((p) => [X(p[0]), Y(p[1])]);
      if (st.line && pts.length > 1) {
        out.push('<path d="' + pts.map((p, k) => (k ? 'L' : 'M') + p[0].toFixed(1) + ' ' + p[1].toFixed(1)).join(' ')
          + '" fill="none" stroke="' + esc(col) + '" stroke-width="' + (+st.lw || 1.4)
          + '" stroke-linejoin="round" stroke-linecap="round"/>');
      }
      pts.forEach((p) => out.push('<circle cx="' + p[0].toFixed(1) + '" cy="' + p[1].toFixed(1)
        + '" r="' + (+st.pt || 2.6) + '" fill="' + esc(col) + '"/>'));
      /* 组名：标在该组离十字中心最远的那个点外侧，最不容易压住其他曲线 */
      let far = 0, best = -1;
      pts.forEach((p, k) => {
        const dd = Math.hypot(p[0] - cx, p[1] - cy);
        if (dd > best) { best = dd; far = k; }
      });
      const a = pts[far];
      const right = a[0] >= cx;
      out.push(T(a[0] + (right ? 8 : -8), a[1] - 7, g.name, {
        size: +st.labelSize, fill: col, font: font, weight: '600',
        anchor: right ? 'start' : 'end',
      }));
    });

    /* 四角象限文字 */
    if (st.corner) {
      const cs = +st.cornerSize || 12, cc = st.cornerColor || '#3a4252';
      const p = 10;
      out.push(T(x0 + p, y0 + p + cs, st.cLT || '', { size: cs, fill: cc, font: font, weight: '600' }));
      out.push(T(x1 - p, y0 + p + cs, st.cRT || '', { size: cs, fill: cc, font: font, weight: '600', anchor: 'end' }));
      out.push(T(x0 + p, y1 - p, st.cLB || '', { size: cs, fill: cc, font: font, weight: '600' }));
      out.push(T(x1 - p, y1 - p, st.cRB || '', { size: cs, fill: cc, font: font, weight: '600', anchor: 'end' }));
    }

    /* 轴与刻度 */
    xt.ticks.forEach((v) => {
      out.push('<line x1="' + X(v).toFixed(1) + '" y1="' + y1 + '" x2="' + X(v).toFixed(1) + '" y2="'
        + (y1 + 4) + '" stroke="#9aa2b1" stroke-width="1"/>');
      out.push(T(X(v), y1 + 16, fmt(v, xt.step), { size: +st.labelSize, fill: lc, anchor: 'middle', font: font }));
    });
    yt.ticks.forEach((v) => {
      out.push('<line x1="' + (x0 - 4) + '" y1="' + Y(v).toFixed(1) + '" x2="' + x0 + '" y2="'
        + Y(v).toFixed(1) + '" stroke="#9aa2b1" stroke-width="1"/>');
      out.push(T(x0 - 8, Y(v) + 3.6, fmt(v, yt.step), { size: +st.labelSize, fill: lc, anchor: 'end', font: font }));
    });
    out.push('<line x1="' + x0 + '" y1="' + y1 + '" x2="' + x1 + '" y2="' + y1 + '" stroke="#3a4252" stroke-width="1.2"/>');
    out.push('<line x1="' + x0 + '" y1="' + y0 + '" x2="' + x0 + '" y2="' + y1 + '" stroke="#3a4252" stroke-width="1.2"/>');

    if (st.xlab) out.push(T((x0 + x1) / 2, y1 + 38, st.xlab, { size: +st.axisTitleSize, fill: lc, anchor: 'middle', font: font }));
    if (st.ylab) out.push(T(x0 - 40, (y0 + y1) / 2, st.ylab, { size: +st.axisTitleSize, fill: lc, anchor: 'middle', font: font, rotate: -90 }));

    /* 图例（可选） */
    if (st.legend) {
      let ly = y0 + 14;
      d.groups.forEach((g, i) => {
        const col = (st.colors && st.colors[i]) || pal[i % pal.length];
        out.push('<circle cx="' + (x1 - 96) + '" cy="' + (ly - 3.5) + '" r="3.4" fill="' + esc(col) + '"/>');
        out.push(T(x1 - 86, ly, g.name, { size: +st.legendSize, fill: lc, font: font }));
        ly += 16;
      });
    }

    if (st.title) {
      out.push(T(W / 2, 30, st.title, {
        size: +st.titleSize || 14, fill: st.titleColor || '#1c2230',
        anchor: 'middle', font: font, weight: st.titleBold ? '700' : '400',
      }));
    }

    out.push('</svg>');
    return out.join('\n');
  }

  function toCsv(d) {
    let s = 'group,X,Y\n';
    d.groups.forEach((g) => g.pts.forEach((p) => { s += g.name + ',' + p[0] + ',' + p[1] + '\n'; }));
    return s;
  }

  root.QUAD = {
    DEFAULT_STYLE: DEFAULT_STYLE, PALETTES: PALETTES, PALETTE_NAMES: PALETTE_NAMES,
    parseRows: parseRows, render: render, toCsv: toCsv, fmt: fmt,
  };
})(typeof window !== 'undefined' ? window : global);
