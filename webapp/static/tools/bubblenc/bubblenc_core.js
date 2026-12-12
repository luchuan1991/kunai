/* 气泡图（NC）内核：分类 × 分类 的气泡矩阵
 *
 * 结构
 * ----
 * 三列 x / y / value。x、y 都是**分类**（不是连续数值），交叉处放一个泡泡：
 * 半径 ∝ √value，颜色按 value 走色带。横轴是类别，纵轴是等级（可自下而上排）。
 *
 * 口径
 * ----
 * 1. 分类轴等距：每列/每行宽度一样，间距不编码数值，只做网格分隔。
 * 2. 半径按 √value（面积编码），色带按 value 线性映射到 0–1。
 * 3. 同一个 (x, y) 出现多行时按**求和**合并（计数类数据最常见的口径），状态栏会报合并了几对。
 * 4. 空格子留白但不省略行列 —— 缺数据本身是信息（"这类没有发生"）。
 * 5. render() 返回纯 SVG 字符串，交给 VExport 出 PNG / PDF / TIFF。
 */
(function (root) {
  'use strict';

  const RAMPS = {
    nc: ['#7CC4F0', '#3FBF77', '#F5813C', '#EE2A63'],
    cool: ['#DCEBFB', '#8FB8E8', '#4F7FBF', '#1F3F7F'],
    warm: ['#FFF3D6', '#FBC26B', '#EE7B3C', '#C0272D'],
    viridis: ['#440154', '#3B528B', '#21918C', '#5EC962', '#FDE725'],
  };
  const RAMP_NAMES = { nc: 'NC 四段（蓝→绿→橙→玫红）', cool: '冷色', warm: '暖色', viridis: 'viridis' };

  const DEFAULT_STYLE = {
    width: 760, height: 560,
    ramp: 'nc', opacity: 1,
    rMin: 7, rMax: 26,
    grid: true, gridColor: '#e6eaf2', frame: true, frameColor: '#cfd6e2',
    xlab: '', ylab: 'y', tickSize: 10.5, tickColor: '#2f3542',
    order: 'bottom',              /* bottom：首次出现排在最下；top：首次出现最上 */
    title: '', titleSize: 15, titleColor: '#1c2230', titleBold: true,
    font: 'Arial',
    legend: true, legendSize: 9.5, legendTitle: '',
    showVal: false, valSize: 8, valColor: '#ffffff',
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
    return '<text x="' + (+x).toFixed(1) + '" y="' + (+y).toFixed(1) + '"'
      + ' font-family="' + esc(fam(o.font)) + '" font-size="' + (o.size || 10) + '"'
      + ' fill="' + (o.fill || '#333') + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + '>' + esc(s) + '</text>';
  }
  function r2(v) { return Math.round(v * 100) / 100; }
  function isNum(v) { return v != null && String(v).trim() !== '' && isFinite(parseFloat(v)); }
  function hex2rgb(h) {
    const s = String(h || '#888').replace('#', '');
    return [parseInt(s.slice(0, 2), 16) || 0, parseInt(s.slice(2, 4), 16) || 0, parseInt(s.slice(4, 6), 16) || 0];
  }
  function rgbStr(c) { return 'rgb(' + Math.round(c[0]) + ',' + Math.round(c[1]) + ',' + Math.round(c[2]) + ')'; }
  function rampColor(stops, t) {
    t = Math.max(0, Math.min(1, t));
    const n = stops.length - 1;
    const f = t * n;
    const i = Math.min(n - 1, Math.floor(f));
    const k = f - i;
    const a = hex2rgb(stops[i]), b = hex2rgb(stops[i + 1]);
    return rgbStr([a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k]);
  }
  function fmtVal(v) {
    if (!isFinite(v)) return '';
    return Math.abs(v - Math.round(v)) < 1e-9 ? String(Math.round(v)) : String(Math.round(v * 100) / 100);
  }

  /* ---------------- 解析 ---------------- */
  function parseRows(rows) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (t.length < 2) throw new Error('至少要有表头 + 1 行数据');
    const head = t[0].map((c) => String(c == null ? '' : c).trim());
    const find = (re) => head.findIndex((h) => re.test(h));
    let iX = find(/^(x|x轴|横轴|分类)$/i);
    let iY = find(/^(y|y轴|纵轴|等级|类别)$/i);
    let iV = find(/^(value|size|数值|值|count)$/i);
    if (iX < 0) iX = 0;
    if (iY < 0) iY = 1;
    if (iV < 0) iV = 2;

    const xs = [], ys = [], cells = new Map();
    let dup = 0, skipped = 0;
    for (let i = 1; i < t.length; i++) {
      const r = t[i];
      if (!isNum(r[iV])) { skipped++; continue; }
      const x = String(r[iX] == null ? '' : r[iX]).trim() || '未命名';
      const y = String(r[iY] == null ? '' : r[iY]).trim() || '未命名';
      if (xs.indexOf(x) < 0) xs.push(x);
      if (ys.indexOf(y) < 0) ys.push(y);
      const key = x + '\u0001' + y;
      if (cells.has(key)) { dup++; cells.get(key).v += parseFloat(r[iV]); }
      else cells.set(key, { x: x, y: y, v: parseFloat(r[iV]) });
    }
    if (!cells.size) throw new Error('没有可用的数值行');
    const vs = Array.from(cells.values()).map((c) => c.v);
    return {
      xs: xs, ys: ys, cells: Array.from(cells.values()), n: cells.size,
      dup: dup, skipped: skipped,
      vmin: Math.min.apply(null, vs), vmax: Math.max.apply(null, vs),
      head: head,
    };
  }

  /* ---------------- 出图 ---------------- */
  function render(data, stIn) {
    const st = Object.assign({}, DEFAULT_STYLE, stIn || {});
    const W = Math.max(400, +st.width || 760), H = Math.max(320, +st.height || 560);
    const font = st.font || 'Arial';
    const stops = RAMPS[st.ramp] || RAMPS.nc;
    const nx = data.xs.length, ny = data.ys.length;

    /* 纵轴顺序：默认让**首次出现**的那一类落在最下面（数据通常按"低→高"录入），
       这样"低等级"在底部、"高等级"在顶部，与常识一致 */
    const yOrder = st.order === 'top' ? data.ys.slice().reverse() : data.ys.slice();
    const yIndex = (v) => yOrder.indexOf(v);

    const labelPad = 74;              /* 左侧给 y 标签 */
    const legendW = st.legend === false ? 16 : 78;
    const ml = labelPad, mr = legendW, mt = st.title ? 44 : 24, mb = 62;
    const L = ml, R = W - mr, Tp = mt, Bt = H - mb;
    const cw = (R - L) / nx, ch = (Bt - Tp) / ny;
    const cx = (i) => L + cw * (i + 0.5);
    const cy = (j) => Bt - ch * (j + 0.5);

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(font)) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#ffffff"/>');

    /* 网格：每格一条分界线，等价于"格子"，不是数值刻度 */
    if (st.grid !== false) {
      const gc = st.gridColor || '#e6eaf2';
      for (let i = 1; i < nx; i++) {
        out.push('<line x1="' + r2(L + cw * i) + '" y1="' + Tp + '" x2="' + r2(L + cw * i)
          + '" y2="' + Bt + '" stroke="' + esc(gc) + '" stroke-width="1"/>');
      }
      for (let j = 1; j < ny; j++) {
        out.push('<line x1="' + L + '" y1="' + r2(Bt - ch * j) + '" x2="' + R + '" y2="' + r2(Bt - ch * j)
          + '" stroke="' + esc(gc) + '" stroke-width="1"/>');
      }
    }

    /* 外框 */
    if (st.frame !== false) {
      out.push('<rect x="' + L + '" y="' + Tp + '" width="' + r2(R - L) + '" height="' + r2(Bt - Tp)
        + '" fill="none" stroke="' + esc(st.frameColor || '#cfd6e2') + '" stroke-width="1"/>');
    }

    /* 刻度标签 */
    const ts = +st.tickSize || 10.5;
    const tc = st.tickColor || '#2f3542';
    data.xs.forEach((x, i) => {
      out.push(T(cx(i), Bt + ts * 1.9, x, { size: ts, font: font, fill: tc, anchor: 'middle' }));
    });
    yOrder.forEach((y, j) => {
      out.push(T(L - 12, cy(j) + ts * 0.35, y, { size: ts, font: font, fill: tc, anchor: 'end' }));
    });
    if (st.xlab) out.push(T((L + R) / 2, H - 12, st.xlab, { size: ts + 0.5, font: font, fill: '#3a4252', anchor: 'middle' }));
    if (st.ylab) {
      out.push('<text x="16" y="' + r2((Tp + Bt) / 2) + '" font-family="' + esc(fam(font))
        + '" font-size="' + (ts + 0.5) + '" fill="#3a4252" text-anchor="middle" transform="rotate(-90 16 '
        + r2((Tp + Bt) / 2) + ')">' + esc(st.ylab) + '</text>');
    }

    /* 气泡 */
    const vspan = (data.vmax - data.vmin) || 1;
    const op = Math.max(0.2, Math.min(1, st.opacity == null ? 1 : +st.opacity));
    const rOf = (v) => {
      const f = Math.sqrt(Math.max(0, (v - data.vmin) / vspan));
      return (+st.rMin || 7) + f * ((+st.rMax || 26) - (+st.rMin || 7));
    };
    const cap = Math.min(cw, ch) * 0.46;   /* 再大就压到隔壁格子了 */
    data.cells.forEach((c) => {
      const i = data.xs.indexOf(c.x), j = yIndex(c.y);
      if (i < 0 || j < 0) return;
      const R2 = Math.min(cap, rOf(c.v));
      const col = rampColor(stops, (c.v - data.vmin) / vspan);
      out.push('<circle cx="' + r2(cx(i)) + '" cy="' + r2(cy(j)) + '" r="' + r2(R2)
        + '" fill="' + col + '" fill-opacity="' + op + '">'
        + '<title>' + esc(c.x + ' · ' + c.y + ' · ' + fmtVal(c.v)) + '</title></circle>');
      if (st.showVal) {
        out.push(T(cx(i), cy(j) + (+st.valSize || 8) * 0.35, fmtVal(c.v), {
          size: +st.valSize || 8, font: font, fill: st.valColor || '#ffffff',
          anchor: 'middle', weight: '600',
        }));
      }
    });

    /* 色带图例 */
    if (st.legend !== false) {
      const lx = R + 22, ly0 = Tp + 18, lh = Math.min(120, (Bt - Tp) * 0.45);
      const steps = 24;
      for (let s = 0; s < steps; s++) {
        const t0 = s / steps, t1 = (s + 1) / steps;
        out.push('<rect x="' + lx + '" y="' + r2(ly0 + lh * (1 - t1)) + '" width="10" height="'
          + r2(lh / steps + 0.6) + '" fill="' + rampColor(stops, (t0 + t1) / 2) + '"/>');
      }
      const fs = +st.legendSize || 9.5;
      out.push(T(lx + 15, ly0 + fs * 0.4, fmtVal(data.vmax), { size: fs, font: font, fill: '#4a5262' }));
      out.push(T(lx + 15, ly0 + lh + fs * 0.4, fmtVal(data.vmin), { size: fs, font: font, fill: '#4a5262' }));
      if (st.legendTitle) {
        out.push(T(lx, ly0 - 8, st.legendTitle, { size: fs - 0.5, font: font, fill: '#8b94a5' }));
      }
    }

    if (st.title) {
      out.push(T(W / 2, 26, st.title, {
        size: +st.titleSize || 15, font: font, fill: st.titleColor || '#1c2230',
        anchor: 'middle', weight: st.titleBold ? '700' : '400',
      }));
    }
    out.push('</svg>');
    return out.join('');
  }

  function toCsv(data) {
    const out = [['x', 'y', 'value'].join(',')];
    data.cells.forEach((c) => out.push([c.x, c.y, c.v].join(',')));
    return '\ufeff' + out.join('\n');
  }

  root.NCB = {
    DEFAULT_STYLE: DEFAULT_STYLE, RAMPS: RAMPS, RAMP_NAMES: RAMP_NAMES,
    parseRows: parseRows, render: render, toCsv: toCsv,
  };
})(typeof window !== 'undefined' ? window : this);
