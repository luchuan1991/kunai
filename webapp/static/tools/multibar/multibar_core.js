/* 多元素柱状图内核（multi-element bar / marble bar）
 *
 * 结构
 * ----
 * 三列：名称 / 观测值1 / 观测值2。柱子沿 x 等距排开：
 * **高度 = 观测值1**，**宽度 = 观测值2**，一根柱子同时表达两个维度。
 *
 * 口径
 * ----
 * 1. 高度与宽度各自按本轮最大值归一，两把尺子互相独立 —— 别拿宽度当"第二根轴线"去读斜率。
 * 2. 宽度有上限（一个槽位的 92%），否则宽柱子会左右压到邻居；被截断时状态栏会说明。
 * 3. 颜色是**分类标识**（每个变量一色），不编码任何数值。
 * 4. 标签默认两行（value1 / value2），数值上万按三位分组，避免看错量级。
 * 5. render() 返回纯 SVG 字符串，交给 VExport 出 PNG / PDF / TIFF。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    vivid: ['#2E2A6B', '#2FBF71', '#F5722E', '#1F4FD8', '#F03B2F',
      '#C86BD8', '#35D0C0', '#E8534A', '#E8A33D', '#8E5BE8'],
    soft: ['#5C6BC0', '#66BB6A', '#FFA726', '#42A5F5', '#EF5350',
      '#AB47BC', '#26C6DA', '#EC407A', '#D4A24C', '#7E57C2'],
    mono: ['#1f3b73', '#2c5282', '#3b6ea5', '#4f8cc9', '#6aa5dd',
      '#86bce9', '#a3d0f2', '#bedcf8', '#d8e8fb', '#eef5fe'],
  };
  const PALETTE_NAMES = { vivid: '原图十色', soft: '柔和十色', mono: '单色梯度' };

  const DEFAULT_STYLE = {
    width: 900, height: 560,
    palette: 'vivid',
    wMode: 'sqrt',              /* sqrt：宽度 ∝ √值2（更均衡）；linear：线性 */
    maxWidthRatio: 0.92,        /* 最宽柱子占槽位比例 */
    minBarW: 6,
    opacity: 1, edge: '#ffffff', edgeW: 0,
    grid: true, gridColor: '#e9ecf2',
    xlab: '', ylab: '', tickSize: 9.5, tickColor: '#3a4252',
    tickCount: 6,
    labelShow: true, labelSize: 8.5, labelColor: '#2f3542',
    labelFmt: 'both',           /* both | v1 | v2 | none */
    legend: false,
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
  /* 上万按三位分组（原图用空格分组：335 504） */
  function fmtNum(v) {
    if (!isFinite(v)) return '';
    const s = String(Math.round(v * 100) / 100);
    const parts = s.split('.');
    parts[0] = parts[0].replace(/\B(?=(\d{3})+(?!\d))/g, ' ');
    return parts.join('.');
  }

  /* ---------------- 解析 ---------------- */
  function parseRows(rows) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (t.length < 2) throw new Error('至少要有表头 + 1 行数据');
    const head = t[0].map((c) => String(c == null ? '' : c).trim());
    const find = (re) => head.findIndex((h) => re.test(h));
    let iN = find(/^(name|变量|名称|id|item)$/i);
    let i1 = find(/^(value1|观测值1|值1|v1)$/i);
    let i2 = find(/^(value2|观测值2|值2|v2)$/i);
    if (iN < 0) iN = 0;
    if (i1 < 0) i1 = 1;
    if (i2 < 0) i2 = 2;

    const items = [];
    let skipped = 0, capHit = 0;
    for (let i = 1; i < t.length; i++) {
      const r = t[i];
      if (!isNum(r[i1]) || !isNum(r[i2])) { skipped++; continue; }
      items.push({
        name: String(r[iN] == null ? '' : r[iN]).trim() || ('R' + i),
        v1: parseFloat(r[i1]), v2: parseFloat(r[i2]),
      });
    }
    if (!items.length) throw new Error('没有可用的两列数值');
    const v1s = items.map((o) => o.v1), v2s = items.map((o) => o.v2);
    return {
      items: items, n: items.length, skipped: skipped,
      v1min: Math.min.apply(null, v1s), v1max: Math.max.apply(null, v1s),
      v2min: Math.min.apply(null, v2s), v2max: Math.max.apply(null, v2s),
    };
  }

  /* ---------------- 出图 ---------------- */
  function render(data, stIn) {
    const st = Object.assign({}, DEFAULT_STYLE, stIn || {});
    const W = Math.max(420, +st.width || 900), H = Math.max(320, +st.height || 560);
    const font = st.font || 'Arial';
    const pal = PALETTES[st.palette] || PALETTES.vivid;
    const n = data.n;

    /* 顶部要给两行标签留位置，否则最高的柱子标签会被画到画布外 */
    const ml = 58, mr = 16, mb = 52;
    const mt = (st.title ? 44 : 20) + (st.labelShow !== false && (st.labelFmt || 'both') !== 'none' ? 26 : 0);
    const L = ml, R = W - mr, Tp = mt, Bt = H - mb;
    const slot = (R - L) / n;
    const cx = (i) => L + slot * (i + 0.5);

    const v1max = data.v1max || 1;
    const v2max = data.v2max || 1;
    const maxW = slot * Math.max(0.2, Math.min(1, +st.maxWidthRatio || 0.92));
    const minW = Math.max(2, +st.minBarW || 6);

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(font)) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#ffffff"/>');

    /* 网格与 y 轴 */
    const yt = ticksOf(0, v1max * 1.12, +st.tickCount || 6);
    if (st.grid !== false) {
      yt.forEach((v) => {
        const y = Bt - (v / (v1max * 1.12)) * (Bt - Tp);
        out.push('<line x1="' + L + '" y1="' + r2(y) + '" x2="' + R + '" y2="' + r2(y)
          + '" stroke="' + esc(st.gridColor || '#e9ecf2') + '" stroke-width="1"/>');
      });
    }
    const ts = +st.tickSize || 9.5;
    yt.forEach((v) => {
      const y = Bt - (v / (v1max * 1.12)) * (Bt - Tp);
      out.push(T(L - 8, y + ts * 0.33, fmtNum(v), {
        size: ts, font: font, fill: st.tickColor || '#3a4252', anchor: 'end',
      }));
    });

    /* 柱子 */
    const op = Math.max(0.2, Math.min(1, st.opacity == null ? 1 : +st.opacity));
    data.items.forEach((it, i) => {
      const h = (it.v1 / v1max) * (Bt - Tp);
      const wf = (st.wMode || 'sqrt') === 'linear' ? (it.v2 / v2max) : Math.sqrt(it.v2 / v2max);
      let w = wf * maxW;
      if (w > maxW) w = maxW;
      w = Math.max(minW, w);
      const x = cx(i) - w / 2, y = Bt - h;
      const col = pal[i % pal.length];
      out.push('<rect x="' + r2(x) + '" y="' + r2(y) + '" width="' + r2(w) + '" height="' + r2(h)
        + '" fill="' + esc(col) + '" fill-opacity="' + op + '"'
        + ((+st.edgeW || 0) > 0 ? ' stroke="' + esc(st.edge || '#fff') + '" stroke-width="' + (+st.edgeW) + '"' : '')
        + '><title>' + esc(it.name + ' · value1=' + fmtNum(it.v1) + ' · value2=' + fmtNum(it.v2))
        + '</title></rect>');

      /* 标签：两行，写清楚哪个数对应哪一个维度 */
      const fmt = st.labelFmt || 'both';
      if (st.labelShow === false || fmt === 'none') return;
      const fs = +st.labelSize || 8.5;
      const lines = [];
      if (fmt === 'both') { lines.push('value1: ' + fmtNum(it.v1)); lines.push('value2: ' + fmtNum(it.v2)); }
      else if (fmt === 'v1') lines.push(fmtNum(it.v1));
      else lines.push(fmtNum(it.v2));
      lines.forEach((ln, k) => {
        out.push(T(cx(i), y - 6 - (lines.length - 1 - k) * (fs + 2), ln, {
          size: fs, font: font, fill: st.labelColor || '#2f3542', anchor: 'middle',
        }));
      });
    });

    /* x 轴 */
    out.push('<line x1="' + L + '" y1="' + Bt + '" x2="' + R + '" y2="' + Bt + '" stroke="#c9ced8" stroke-width="1"/>');
    data.items.forEach((it, i) => {
      out.push(T(cx(i), Bt + ts * 1.9, it.name, {
        size: ts, font: font, fill: st.tickColor || '#3a4252', anchor: 'middle',
      }));
    });
    if (st.xlab) out.push(T((L + R) / 2, H - 12, st.xlab, { size: ts + 0.5, font: font, fill: '#4a5262', anchor: 'middle' }));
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
    const out = [['Name', 'Value1', 'Value2'].join(',')];
    data.items.forEach((o) => out.push([o.name, o.v1, o.v2].join(',')));
    return '\ufeff' + out.join('\n');
  }

  root.MBR = {
    DEFAULT_STYLE: DEFAULT_STYLE, PALETTES: PALETTES, PALETTE_NAMES: PALETTE_NAMES,
    parseRows: parseRows, render: render, toCsv: toCsv,
  };
})(typeof window !== 'undefined' ? window : this);
