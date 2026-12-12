/* 基础条形图内核（sorted bar chart）
 *
 * 结构
 * ----
 * 两列：name / value。按数值排序后一根柱子一个变量，柱长表示大小，柱顶写数值，
 * 每个变量一种颜色（颜色是身份标识，不编码数值）。
 *
 * 口径
 * ----
 * 1. 排序是为了"看清谁大谁小"，默认升序（最矮的在左）—— 排序会改变变量顺序，
 *    但不会改变数值，图注里应说明"bars sorted by value"。
 * 2. 名字重名时按**行**画柱，不合并：两行就是两根柱子（同名不同值在原始表里本就存在）。
 * 3. 颜色循环取自调色板，变量多于颜色数时会重复，重复不代表同组。
 * 4. render() 返回纯 SVG 字符串，交给 VExport 出 PNG / PDF / TIFF。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    nature: ['#D2691E', '#B8471B', '#3FBF3F', '#2AB5A0', '#6E7378', '#7D8FD1',
      '#5FD35F', '#E3A57A', '#8A4F6B', '#7FA88F', '#9BC4D9', '#5B8C5A',
      '#E8262B', '#2B4BEF', '#B05BE8', '#E39BC8', '#2E7DD1', '#2F7D32'],
    soft: ['#E07A5F', '#F2CC8F', '#81B29A', '#8E9AAF', '#B5838D', '#6D9DC5',
      '#A8C686', '#D9A5B3', '#7A9E9F', '#C6A15B'],
    mono: ['#08306b', '#14508f', '#2171b5', '#4292c6', '#6baed6', '#9ecae1',
      '#c6dbef', '#deebf7'],
  };
  const PALETTE_NAMES = { nature: '复刻原图（多彩 18 色）', soft: '柔和', mono: '蓝色梯度' };

  const DEFAULT_STYLE = {
    width: 980, height: 520,
    palette: 'nature',
    order: 'asc',                /* asc 升序 | desc 降序 | data 原顺序 */
    barRatio: 0.62,              /* 柱宽占槽位比例 */
    edge: '#ffffff', edgeW: 0,
    showVal: true, valSize: 9, valColor: '#2f3542',
    grid: true, gridColor: '#eceff4', tickCount: 6, tickSize: 9.5, tickColor: '#3a4252',
    labelRotate: -45, labelSize: 9, labelColor: '#3a4252',
    xlab: '', ylab: '',
    title: '', titleSize: 15, titleColor: '#1c2230', titleBold: true,
    font: 'Arial',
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
      + ' font-family="' + esc(fam(o.font)) + '" font-size="' + (o.size || 9) + '"'
      + ' fill="' + (o.fill || '#333') + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + (o.rotate ? ' transform="rotate(' + o.rotate + ' ' + (+x).toFixed(1) + ' ' + (+y).toFixed(1) + ')"' : '')
      + '>' + esc(s) + '</text>';
  }
  function r2(v) { return Math.round(v * 100) / 100; }
  function isNum(v) { return v != null && String(v).trim() !== '' && isFinite(parseFloat(v)); }
  function niceStep(span, target) {
    if (!(span > 0)) return 1;
    const raw = span / Math.max(1, target);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const f = raw / mag;
    return mag * (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10);
  }
  function ticksOf(lo, hi, target) {
    if (!(hi > lo)) hi = lo + 1;
    const step = niceStep(hi - lo, target || 6);
    const out = [];
    for (let v = Math.ceil(lo / step - 1e-9) * step; v <= hi + 1e-9; v += step) out.push(+v.toFixed(10));
    return out.length ? out : [lo, hi];
  }
  function fmtNum(v) {
    if (!isFinite(v)) return '';
    const s = String(Math.round(v * 100) / 100);
    const p = s.split('.');
    p[0] = p[0].replace(/\B(?=(\d{3})+(?!\d))/g, ' ');
    return p.join('.');
  }

  /* ---------------- 解析 ---------------- */
  function parseRows(rows) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (t.length < 2) throw new Error('至少要有表头 + 1 行数据');
    const head = t[0].map((c) => String(c == null ? '' : c).trim());
    const find = (re) => head.findIndex((h) => re.test(h));
    let iN = find(/^(name|变量|名称|id|item|gene)$/i);
    let iV = find(/^(value|数值|值|count)$/i);
    if (iN < 0) iN = 0;
    if (iV < 0) iV = 1;

    const items = [];
    let skipped = 0;
    for (let i = 1; i < t.length; i++) {
      const r = t[i];
      if (!isNum(r[iV])) { skipped++; continue; }
      items.push({ name: String(r[iN] == null ? '' : r[iN]).trim() || ('R' + i), v: parseFloat(r[iV]) });
    }
    if (!items.length) throw new Error('没有可用的数值行');
    const vs = items.map((o) => o.v);
    return {
      items: items, n: items.length, skipped: skipped,
      vmin: Math.min.apply(null, vs), vmax: Math.max.apply(null, vs),
      nameHeader: head[iN] || 'name', valueHeader: head[iV] || 'value',
    };
  }

  /* ---------------- 出图 ---------------- */
  function render(data, stIn) {
    const st = Object.assign({}, DEFAULT_STYLE, stIn || {});
    const W = Math.max(480, +st.width || 980), H = Math.max(320, +st.height || 520);
    const font = st.font || 'Arial';
    const pal = PALETTES[st.palette] || PALETTES.nature;

    const order = st.order || 'asc';
    const items = data.items.slice();
    if (order === 'asc') items.sort((a, b) => a.v - b.v);
    else if (order === 'desc') items.sort((a, b) => b.v - a.v);

    const rotate = st.labelRotate == null ? -45 : +st.labelRotate;
    const needRot = Math.abs(rotate) > 1;
    /* 斜标签要额外的下方空间 */
    const labelH = needRot ? 54 : 26;

    const ml = 58, mr = 20, mt = (st.title ? 46 : 22) + (st.showVal ? 16 : 0), mb = labelH + 16;
    const L = ml, R = W - mr, Tp = mt, Bt = H - mb;
    const slot = (R - L) / items.length;
    const bw = Math.max(2, slot * Math.max(0.1, Math.min(0.95, +st.barRatio || 0.62)));

    const ymax = data.vmax * 1.06;
    const yOf = (v) => Bt - (v / (ymax || 1)) * (Bt - Tp);

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(font)) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#ffffff"/>');

    /* 网格与 y 刻度 */
    const ts = +st.tickSize || 9.5;
    const tk = ticksOf(0, ymax, +st.tickCount || 6);
    tk.forEach((v) => {
      const y = yOf(v);
      if (st.grid !== false) {
        out.push('<line x1="' + L + '" y1="' + r2(y) + '" x2="' + R + '" y2="' + r2(y)
          + '" stroke="' + esc(st.gridColor || '#eceff4') + '" stroke-width="1"/>');
      }
      out.push(T(L - 8, y + ts * 0.33, fmtNum(v), {
        size: ts, font: font, fill: st.tickColor || '#3a4252', anchor: 'end',
      }));
    });

    /* 坐标轴 */
    out.push('<line x1="' + L + '" y1="' + Tp + '" x2="' + L + '" y2="' + Bt + '" stroke="#c9ced8" stroke-width="1"/>');
    out.push('<line x1="' + L + '" y1="' + Bt + '" x2="' + R + '" y2="' + Bt + '" stroke="#c9ced8" stroke-width="1"/>');

    /* 柱子 + 数值 + 变量名 */
    items.forEach((it, i) => {
      const x = L + slot * i + (slot - bw) / 2;
      const y = yOf(it.v);
      const col = pal[i % pal.length];
      out.push('<rect x="' + r2(x) + '" y="' + r2(y) + '" width="' + r2(bw) + '" height="' + r2(Bt - y)
        + '" fill="' + esc(col) + '"'
        + ((+st.edgeW || 0) > 0 ? ' stroke="' + esc(st.edge || '#fff') + '" stroke-width="' + (+st.edgeW) + '"' : '')
        + '><title>' + esc(it.name + ' = ' + it.v) + '</title></rect>');

      if (st.showVal !== false) {
        out.push(T(x + bw / 2, y - 5, fmtNum(it.v), {
          size: +st.valSize || 9, font: font, fill: st.valColor || '#2f3542', anchor: 'middle',
        }));
      }
      const lx = x + bw / 2;
      const ly = Bt + (needRot ? 10 : ts * 1.9);
      out.push(T(lx, ly, it.name, {
        size: +st.labelSize || 9, font: font, fill: st.labelColor || '#3a4252',
        anchor: needRot ? 'end' : 'middle', rotate: needRot ? rotate : 0,
      }));
    });

    if (st.xlab) out.push(T((L + R) / 2, H - 8, st.xlab, { size: ts + 0.5, font: font, fill: '#4a5262', anchor: 'middle' }));
    if (st.ylab) {
      out.push('<text x="15" y="' + r2((Tp + Bt) / 2) + '" font-family="' + esc(fam(font))
        + '" font-size="' + (ts + 0.5) + '" fill="#4a5262" text-anchor="middle" transform="rotate(-90 15 '
        + r2((Tp + Bt) / 2) + ')">' + esc(st.ylab) + '</text>');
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
    const out = [[data.nameHeader, data.valueHeader].join(',')];
    data.items.forEach((o) => out.push([o.name, o.v].join(',')));
    return '\ufeff' + out.join('\n');
  }

  root.BRB = {
    DEFAULT_STYLE: DEFAULT_STYLE, PALETTES: PALETTES, PALETTE_NAMES: PALETTE_NAMES,
    parseRows: parseRows, render: render, toCsv: toCsv,
  };
})(typeof window !== 'undefined' ? window : this);
