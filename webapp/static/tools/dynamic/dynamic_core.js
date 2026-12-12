/* 动态折线图内核（多组共享 X 轴 + 末端数值标签）
 *
 * 输入：首列 group（组名），其余列为 X 刻度（一般是年份）与对应数值，宽表。
 *       每行一个组：第 1 列组名，后续每列是该组在对应 X 上的值。
 * 出图：多组折线共用一条 X 轴；每条线末端标「组名: 终值」，浅灰水平网格。
 *
 * 口径
 * ----
 * 1. 表头：第 1 列组名标签，其余列是 X 刻度（可为年份数字或字符）。
 *    X 数值为数字时按数值线性映射；为字符时按等距离散轴。
 * 2. 折线按列顺序（时间顺序）连，不按数值排序；缺值的点跳过该点。
 * 3. 末端标签取该组最后一个有效点的数值，格式「组名: 值」。
 * 4. fig() 返回纯 SVG 字符串，交给 VExport 出 PNG / PDF / TIFF。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    set1: ['#4e79a7', '#f28e2b', '#59a14f', '#e15759', '#b07aa1', '#76b7b2', '#edc948', '#9c755f'],
    set2: ['#66c2a5', '#fc8d62', '#8da0cb', '#e78ac3', '#a6d854', '#ffd92f', '#e5c494', '#b3b3b3'],
    dark: ['#1f77b4', '#d62728', '#2ca02c', '#9467bd', '#ff7f0e', '#8c564b', '#e377c2', '#7f7f7f'],
    tab10: ['#1f77b4', '#ff7f0e', '#2ca02c', '#d62728', '#9467bd', '#8c564b', '#e377c2', '#7f7f7f'],
  };
  const PALETTE_NAMES = {
    set1: 'Set1（明亮八色）', set2: 'Set2（柔和八色）', dark: 'Dark（深色）', tab10: 'Tab10（经典）',
  };
  const DEFAULT_STYLE = {
    width: 860, height: 560,
    title: '', font: 'Arial', titleSize: 14, titleColor: '#1c2230', titleBold: false,
    xlab: '', ylab: '',
    axisColor: '#cccccc', labelColor: '#555555', labelSize: 11, axisTitleSize: 12,
    legend: false, legendSize: 11,
    palette: 'set1', colors: null, lw: 2, smooth: false, tension: 1,
    endLabel: true, endLabelSize: 11,
    grid: true, gridColor: '#e8ebf0',
    xRotate: 0,
  };

  /* ---------------- 小工具 ---------------- */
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
    const ang = o.rotate ? ' transform="rotate(' + o.rotate + ' ' + (+x).toFixed(1) + ' ' + (+y).toFixed(1) + ')"' : '';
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
    if (!(hi > lo)) { hi = lo + 1; }
    const step = niceStep(hi - lo, target || 5);
    const out = [];
    for (let v = Math.ceil(lo / step - 1e-9) * step; v <= hi + 1e-9; v += step) out.push(+v.toFixed(10));
    if (!out.length) out.push(lo, hi);
    return { ticks: out, step: step };
  }
  function fmt(v, step) {
    let dec = Math.max(0, -Math.floor(Math.log10(step) + 1e-9));
    while (dec < 6 && Math.abs(+(step * Math.pow(10, dec)).toFixed(6) - Math.round(step * Math.pow(10, dec))) > 1e-9) dec++;
    const s = (Math.abs(v) < step * 1e-9 ? 0 : v).toFixed(dec);
    return s === '-0' ? '0' : s;
  }
  function isNum(v) { return v != null && String(v).trim() !== '' && isFinite(parseFloat(v)); }

  /* ---------------- 解析 ---------------- */
  function parseRows(rows) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (t.length < 2) throw new Error('至少要有表头 + 1 行数据');
    const head = t[0].map((c) => String(c == null ? '' : c).trim());
    const body = t.slice(1);
    const firstIsText = head[0] !== '' && !isFinite(parseFloat(head[0]));
    const numericRest = head.slice(1).filter((h) => h !== '' && isFinite(parseFloat(h))).length;
    let xs, names, start;
    /* 首列为文本标签（如 group）且其余多为数字 → 这是表头；否则首行即数据 */
    if (firstIsText && numericRest >= Math.max(1, (head.length - 1) - 2)) {
      xs = head.slice(1);
      names = xs.slice();
      start = 1;
    } else {
      const n = head.length;
      xs = Array.from({ length: n - 1 }, (__, i) => String(i + 1));
      names = xs.slice();
      start = 0;
      body.unshift(head);
    }
    const xNumeric = xs.every((x) => isFinite(parseFloat(x)));
    const xv = xs.map((x) => (xNumeric ? parseFloat(x) : 0));

    const groups = [];
    let ymin = Infinity, ymax = -Infinity;
    for (let i = start; i < t.length; i++) {
      const r = t[i];
      const name = String(r[0] == null || String(r[0]).trim() === '' ? 'G' + (groups.length + 1) : r[0]).trim();
      const pts = [];
      for (let c = 1; c < Math.max(head.length, r.length); c++) {
        if (!isNum(r[c])) continue;
        pts.push({ x: xNumeric ? xv[c - 1] : (c - 1), y: parseFloat(r[c]), lab: names[c - 1] });
      }
      if (pts.length < 2) continue;
      groups.push({ name: name, pts: pts });
      pts.forEach((p) => { ymin = Math.min(ymin, p.y); ymax = Math.max(ymax, p.y); });
    }
    if (!groups.length) throw new Error('没有解析到有效的数据行');
    if (!(ymax > ymin)) { ymax = ymin + 1; }
    return { groups: groups, nGroups: groups.length, xs: xs, xv: xv, xNumeric: xNumeric,
      xlab: head[0] === 'group' ? '' : (head[0] || ''),
      ymin: ymin, ymax: ymax };
  }

  /* 平滑路径（Catmull-Rom → Bezier） */
  function smoothPath(pts, tension) {
    if (pts.length < 3) return 'M' + pts.map((p) => p[0].toFixed(1) + ' ' + p[1].toFixed(1)).join('L');
    let d = 'M' + pts[0][0].toFixed(1) + ' ' + pts[0][1].toFixed(1);
    for (let i = 0; i < pts.length - 1; i++) {
      const p0 = pts[Math.max(0, i - 1)], p1 = pts[i], p2 = pts[i + 1], p3 = pts[Math.min(pts.length - 1, i + 2)];
      const c1x = p1[0] + (p2[0] - p0[0]) * tension / 6, c1y = p1[1] + (p2[1] - p0[1]) * tension / 6;
      const c2x = p2[0] - (p3[0] - p1[0]) * tension / 6, c2y = p2[1] - (p3[1] - p1[1]) * tension / 6;
      d += 'C' + c1x.toFixed(1) + ' ' + c1y.toFixed(1) + ' ' + c2x.toFixed(1) + ' ' + c2y.toFixed(1)
        + ' ' + p2[0].toFixed(1) + ' ' + p2[1].toFixed(1);
    }
    return d;
  }

  /* ---------------- 出图 ---------------- */
  function render(data, stIn) {
    const st = Object.assign({}, DEFAULT_STYLE, stIn || {});
    const W = Math.max(400, +st.width || 860), H = Math.max(320, +st.height || 560);
    const font = st.font || 'Arial';
    const smooth = st.smooth !== false;
    const endLabel = st.endLabel !== false;
    const showLegend = st.legend !== false;
    const lw = +st.lw || 2;

    const ml = 66, mr = (endLabel ? 130 : 30) + (showLegend ? 110 : 0);
    const mt = (st.title ? 50 : 30), mb = 50;
    const L = ml, Rr = W - mr, Tp = mt, Bt = H - mb;

    const xsAll = [];
    data.groups.forEach((g) => g.pts.forEach((p) => xsAll.push(p.x)));
    const xmin = Math.min.apply(null, xsAll), xmax = Math.max.apply(null, xsAll);
    const ypad = (data.ymax - data.ymin) * 0.03;
    const ylo = Math.max(0, data.ymin - ypad), yhi = data.ymax + ypad;
    const px = (v) => ((v - xmin) / ((xmax - xmin) || 1)) * (Rr - L) + L;
    const py = (v) => Bt - (v - ylo) / ((yhi - ylo) || 1) * (Bt - Tp);

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H + '" viewBox="0 0 ' + W + ' ' + H
      + '" font-family="' + esc(fam(font)) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#fff"/>');

    /* 水平网格（浅灰，截图口径） */
    const tSize = +st.labelSize || 11;
    const ty = ticksOf(ylo, yhi, 6);
    if (st.grid) {
      ty.ticks.forEach((v) => out.push('<line x1="' + L + '" y1="' + py(v).toFixed(1) + '" x2="' + Rr
        + '" y2="' + py(v).toFixed(1) + '" stroke="' + esc(st.gridColor) + '" stroke-width="1"/>'));
    }
    /* Y 轴刻度 */
    ty.ticks.forEach((v) => {
      out.push(T(L - 9, py(v) + tSize * 0.35, fmt(v, ty.step), { size: tSize, font: font, fill: st.labelColor, anchor: 'end' }));
    });
    /* X 轴刻度：按数据里出现的年份 */
    const stepX = Math.max(1, Math.ceil(data.xs.length / 12));
    data.groups[0].pts.forEach((p, i) => {
      if (i % stepX !== 0 && i !== data.groups[0].pts.length - 1) return;
      out.push(T(px(p.x), Bt + 8 + tSize, p.lab, {
        size: tSize, font: font, fill: st.labelColor, anchor: 'middle', rotate: +st.xRotate || 0,
      }));
    });
    /* 轴线 */
    out.push('<line x1="' + L + '" y1="' + Tp + '" x2="' + L + '" y2="' + Bt
      + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');
    out.push('<line x1="' + L + '" y1="' + Bt + '" x2="' + Rr + '" y2="' + Bt
      + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');

    /* 轴标题 */
    if (st.xlab) out.push(T((L + Rr) / 2, Bt + 8 + tSize * 2.4, st.xlab,
      { size: +st.axisTitleSize || 12, font: font, fill: st.labelColor, anchor: 'middle' }));
    if (st.ylab) out.push(T(18, (Tp + Bt) / 2, st.ylab,
      { size: +st.axisTitleSize || 12, font: font, fill: st.labelColor, anchor: 'middle', rotate: 90 }));

    /* 颜色表 */
    const pal = PALETTES[st.palette] || PALETTES.set1;
    const colorOf = (i) => (st.colors && st.colors[i]) || pal[i % pal.length];

    /* 折线 + 末端标签 */
    data.groups.forEach((g, i) => {
      const col = colorOf(i);
      const last = g.pts[g.pts.length - 1];
      const pts = g.pts.map((p) => [px(p.x), py(p.y)]);
      const d = smooth ? smoothPath(pts, +st.tension || 1)
        : 'M' + pts.map((p) => p[0].toFixed(1) + ' ' + p[1].toFixed(1)).join('L');
      out.push('<path d="' + d + '" fill="none" stroke="' + esc(col) + '" stroke-width="' + lw
        + '" stroke-linejoin="round" stroke-linecap="round"/>');
      if (endLabel) {
        out.push(T(pts[pts.length - 1][0] + 6, pts[pts.length - 1][1] + tSize * 0.35,
          g.name + ': ' + fmt(last.y, 1), { size: +st.endLabelSize || tSize, font: font, fill: col }));
      }
    });

    /* 图例（可选） */
    if (showLegend) {
      const lx = Rr + (endLabel ? 96 : 20), ly0 = Tp + 12, gap = Math.max(26, tSize + 14);
      data.groups.forEach((g, i) => {
        const cy = ly0 + i * gap;
        out.push('<line x1="' + lx + '" y1="' + cy + '" x2="' + (lx + 22) + '" y2="' + cy
          + '" stroke="' + esc(colorOf(i)) + '" stroke-width="' + lw + '"/>');
        out.push(T(lx + 30, cy + tSize * 0.35, g.name, { size: +st.legendSize || tSize, font: font, fill: st.labelColor }));
      });
    }

    if (st.title) {
      out.push(T(W / 2, 24, st.title, {
        size: +st.titleSize || 14, font: font, fill: st.titleColor || '#1c2230',
        anchor: 'middle', weight: st.titleBold ? '700' : '',
      }));
    }
    out.push('</svg>');
    return out.join('');
  }

  function toCsv(data) {
    const out = [];
    out.push(['group'].concat(data.xs).join(','));
    data.groups.forEach((g) => out.push([g.name].concat(g.pts.map((p) => p.y)).join(',')));
    return '\ufeff' + out.join('\n');
  }

  root.DYN = {
    DEFAULT_STYLE: DEFAULT_STYLE, PALETTES: PALETTES, PALETTE_NAMES: PALETTE_NAMES,
    parseRows: parseRows, render: render, toCsv: toCsv,
  };
})(typeof window !== 'undefined' ? window : this);
