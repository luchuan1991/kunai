/* 分组点棒图内核（grouped dot-stick / pathway lollipop）
 *
 * 输入：四列 name / Pathway Category / DA Score / log2(Annotated metabolites)。
 *   一行一条通路：横坐标是 DA Score，细棒从 x=0 连到该点；
 *   点的大小按 log2 值映射，颜色按通路分类；通路名标在绘图区右侧、字色随分类。
 *
 * 口径
 * ----
 * 1. y 方向按**数据行序**自上而下排（不重排），以便同分类的条目连成一段、颜色成带。
 * 2. 细棒从 x=0 画到 DA Score：正值向右、负值向左，一眼能看出方向与强弱。
 * 3. 点半径按 log2 值线性映射到 [minR, maxR]；同一值视觉上一致，跨图不可比。
 * 4. 通路名放右侧而非左侧：名字长（如 Glutathione metabolism），左侧放不下会压到点上。
 * 5. render() 返回纯 SVG 字符串，交给 VExport 出 PNG / PDF / TIFF。
 */
(function (root) {
  'use strict';

  /* 默认配色对齐原卡（KEGG 通路大类，九色） */
  const PALETTES = {
    kegg: ['#E8A0E0', '#F2DD73', '#F08FBE', '#EEC220', '#7FDCC0',
      '#B665EC', '#EC3C45', '#2FA84F', '#8FE0B0', '#6FA8DC', '#C9A227'],
    set1: ['#e41a1c', '#377eb8', '#4daf4a', '#984ea3', '#ff7f00', '#a65628', '#f781bf', '#999999'],
    set2: ['#66c2a5', '#fc8d62', '#8da0cb', '#e78ac3', '#a6d854', '#ffd92f', '#e5c494', '#b3b3b3'],
    dark: ['#1f77b4', '#d62728', '#2ca02c', '#9467bd', '#ff7f0e', '#8c564b', '#e377c2', '#7f7f7f'],
    pastel: ['#fb8072', '#80b1d3', '#b3de69', '#fccde5', '#bc80bd', '#ccebc5', '#ffed6f', '#8dd3c7'],
  };
  const PALETTE_NAMES = {
    kegg: 'KEGG 通路九色（原卡）', set1: 'Set1（明亮）', set2: 'Set2（柔和）',
    dark: 'Dark（深色）', pastel: 'Pastel（粉彩）',
  };
  const DEFAULT_STYLE = {
    width: 980, height: 640,
    title: '', font: 'Arial', titleSize: 14, titleColor: '#1c2230', titleBold: false,
    xlab: 'DA Score', xlabSize: 11, ylabSize: 10,
    axisColor: '#4d4d4d', axisTicks: 6, grid: true, gridColor: '#eef0f4',
    labelSize: 9, pathLabelSize: 6.2,
    legend: true, legendSize: 8,
    palette: 'kegg', stickColor: '#999999', stickWidth: 0.8,
    minR: 2.2, maxR: 8.5, pointOpacity: 0.95,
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
      + ' font-family="' + esc(fam(o.font)) + '" font-size="' + (o.size || 11) + '"'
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
    return mag * (f <= 1 ? 1 : f <= 2.5 ? 2 : f <= 5 ? 5 : 10);
  }
  function ticksOf(lo, hi, target) {
    if (!(hi > lo)) hi = lo + 1;
    const step = niceStep(hi - lo, target || 6);
    const out = [];
    for (let v = Math.ceil(lo / step - 1e-9) * step; v <= hi + 1e-9; v += step) out.push(+v.toFixed(10));
    if (!out.length) out.push(lo, hi);
    return { ticks: out, step: step };
  }
  function fmt(v, step) {
    if (Math.abs(v - Math.round(v)) < 1e-9) return String(Math.round(v));
    let dec = Math.max(0, -Math.floor(Math.log10(step) + 1e-9));
    while (dec < 6 && Math.abs(+(step * Math.pow(10, dec)).toFixed(6) - Math.round(step * Math.pow(10, dec))) > 1e-9) dec++;
    const s = (Math.abs(v) < step * 1e-9 ? 0 : v).toFixed(dec);
    return s === '-0' ? '0' : s;
  }

  /* ---------------- 解析 ---------------- */
  function parseRows(rows) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (t.length < 3) throw new Error('至少要有表头 + 2 行数据');
    const head = t[0].map((c) => String(c == null ? '' : c).trim());
    const findCol = (re) => head.findIndex((h) => re.test(h));

    let iname = findCol(/^(name|pathway|通路|名称)$/i);
    let icat = findCol(/^(pathway[\s_]*category|category|分类|类别)$/i);
    let ida = findCol(/^(da[\s_]*score|da|得分)$/i);
    let ilog = findCol(/^log2|log2\(/i);
    if (iname < 0) iname = 0;
    if (icat < 0) icat = 1;
    if (ida < 0) ida = 2;
    if (ilog < 0) ilog = 3;

    const items = [];
    const cats = [];
    let skipped = 0;
    for (let i = 1; i < t.length; i++) {
      const r = t[i];
      const nm = r[iname] == null ? '' : String(r[iname]).trim();
      const da = parseFloat(r[ida]);
      if (!nm || !isFinite(da)) { skipped++; continue; }
      const cat = r[icat] == null || String(r[icat]).trim() === '' ? '未分类' : String(r[icat]).trim();
      const lg = isNum(r[ilog]) ? parseFloat(r[ilog]) : NaN;
      if (cats.indexOf(cat) < 0) cats.push(cat);
      items.push({ name: nm, cat: cat, da: da, log2: lg });
    }
    if (!items.length) throw new Error('没有可用的通路行');

    const vals = items.map((d) => d.log2).filter((v) => isFinite(v));
    return {
      items: items, cats: cats, skipped: skipped,
      daMin: Math.min.apply(null, items.map((d) => d.da)),
      daMax: Math.max.apply(null, items.map((d) => d.da)),
      log2Min: vals.length ? Math.min.apply(null, vals) : NaN,
      log2Max: vals.length ? Math.max.apply(null, vals) : NaN,
      xname: head[ida] || 'DA Score',
      sizename: head[ilog] || 'log2',
    };
  }

  /* ---------------- 出图 ---------------- */
  function render(data, stIn) {
    const st = Object.assign({}, DEFAULT_STYLE, stIn || {});
    const W = Math.max(520, +st.width || 980), H = Math.max(360, +st.height || 640);
    const font = st.font || 'Arial';
    const showLegend = st.legend !== false;

    const N = data.items.length;
    const ml = 62, mt = st.title ? 52 : 34;
    const legendH = showLegend ? 96 : 26;
    const mb = legendH + 34;               /* 底部留给 X 轴标题 + 图例 */
    /* 右侧留通路名：按最长名字估宽（Arial 6.2px 约 0.55em/字符） */
    const maxNameLen = Math.max.apply(null, data.items.map((d) => d.name.length));
    const nameW = Math.min(W * 0.46, 30 + maxNameLen * (+st.pathLabelSize || 6.2) * 0.56);
    const R = W - nameW - 12;
    const Tp = mt, Bt = H - mb;

    const x0 = Math.min(0, data.daMin) - Math.abs(data.daMax - data.daMin) * 0.04;
    const x1 = Math.max(0, data.daMax) + Math.abs(data.daMax - data.daMin) * 0.04;
    const X = (v) => ml + (v - x0) / ((x1 - x0) || 1) * (R - ml);

    const rowH = (Bt - Tp) / Math.max(1, N);
    const yOf = (i) => Tp + rowH * (i + 0.5);

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(font)) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#fff"/>');

    /* X 网格与刻度 */
    const xt = ticksOf(x0, x1, +st.axisTicks || 6);
    if (st.grid) {
      xt.ticks.forEach((v) => {
        out.push('<line x1="' + r2(X(v)) + '" y1="' + Tp + '" x2="' + r2(X(v)) + '" y2="' + Bt
          + '" stroke="' + esc(st.gridColor || '#eef0f4') + '" stroke-width="0.9"/>');
      });
    }
    const axCol = st.axisColor || '#4d4d4d';
    out.push('<line x1="' + ml + '" y1="' + Bt + '" x2="' + R + '" y2="' + Bt
      + '" stroke="' + esc(axCol) + '" stroke-width="1.1"/>');
    /* x=0 参考线（点棒的原点） */
    out.push('<line x1="' + r2(X(0)) + '" y1="' + Tp + '" x2="' + r2(X(0)) + '" y2="' + Bt
      + '" stroke="#888" stroke-width="0.9" stroke-dasharray="3 3"/>');

    const tSize = +st.labelSize || 9;
    xt.ticks.forEach((v) => {
      out.push('<line x1="' + r2(X(v)) + '" y1="' + Bt + '" x2="' + r2(X(v)) + '" y2="' + (Bt + 4)
        + '" stroke="' + esc(axCol) + '" stroke-width="0.9"/>');
      out.push(T(X(v), Bt + tSize * 1.6, fmt(v, xt.step),
        { size: tSize, font: font, fill: '#333', anchor: 'middle' }));
    });

    /* 颜色 */
    const pal = PALETTES[st.palette] || PALETTES.kegg;
    const colorOf = (c) => pal[data.cats.indexOf(c) % pal.length];

    /* 点半径映射 */
    const minR = +st.minR || 2.2, maxR = +st.maxR || 8.5;
    const lo = data.log2Min, hi = data.log2Max;
    const radiusOf = (v) => {
      if (!isFinite(v)) return (minR + maxR) / 2;
      const f = hi > lo ? (v - lo) / (hi - lo) : 0.5;
      return minR + f * (maxR - minR);
    };

    /* 点棒 + 点 + 右侧通路名 */
    const sw = +st.stickWidth || 0.8;
    const op = Math.max(0.2, Math.min(1, st.pointOpacity == null ? 0.95 : +st.pointOpacity));
    const plS = +st.pathLabelSize || 6.2;
    data.items.forEach((d, i) => {
      const cy = yOf(i), cx = X(d.da), xz = X(0);
      const col = colorOf(d.cat);
      out.push('<line x1="' + r2(xz) + '" y1="' + r2(cy) + '" x2="' + r2(cx) + '" y2="' + r2(cy)
        + '" stroke="' + esc(st.stickColor || '#999') + '" stroke-width="' + sw + '"/>');
      out.push('<circle cx="' + r2(cx) + '" cy="' + r2(cy) + '" r="' + r2(radiusOf(d.log2))
        + '" fill="' + esc(col) + '" fill-opacity="' + op + '" stroke="' + esc(col)
        + '" stroke-width="0.4"/>');
      out.push(T(R + 8, cy + plS * 0.34, d.name, {
        size: plS, font: font, fill: col, anchor: 'start',
      }));
    });

    /* X 轴标题 */
    if (st.xlab) out.push(T((ml + R) / 2, Bt + tSize * 3.4, st.xlab,
      { size: +st.xlabSize || 11, font: font, fill: '#222', anchor: 'middle', weight: '600' }));

    /* 底部双图例：分类（多列）+ 点大小 */
    if (showLegend) {
      const lgTop = H - legendH + 8;
      const lgS = +st.legendSize || 8;
      /* 分类图例：每行 3 个 */
      out.push(T(ml, lgTop, 'Pathway Category', { size: lgS + 1, font: font, fill: '#222', weight: '600' }));
      const perRow = 3;
      data.cats.forEach((c, i) => {
        const col = i % perRow, row = Math.floor(i / perRow);
        const lx = ml + col * 178, ly = lgTop + 15 + row * 14;
        out.push('<circle cx="' + (lx + 4) + '" cy="' + r2(ly - 3) + '" r="4" fill="' + esc(colorOf(c)) + '"/>');
        out.push(T(lx + 13, ly, c, { size: lgS, font: font, fill: '#333' }));
      });
      /* 点大小图例：右半区 */
      const sx = ml + 560;
      out.push(T(sx, lgTop, data.sizename, { size: lgS + 1, font: font, fill: '#222', weight: '600' }));
      const shows = [lo, (lo + hi) / 2, hi];
      let cx2 = sx + 10;
      shows.forEach((v) => {
        const rr = radiusOf(v);
        cx2 += rr + 6;
        out.push('<circle cx="' + r2(cx2) + '" cy="' + r2(lgTop + 22) + '" r="' + r2(rr)
          + '" fill="#333"/>');
        out.push(T(cx2, lgTop + 44, (Math.round(v * 100) / 100).toString(),
          { size: lgS - 0.5, font: font, fill: '#333', anchor: 'middle' }));
        cx2 += rr + 12;
      });
    }

    if (st.title) {
      out.push(T(W / 2, 26, st.title, {
        size: +st.titleSize || 14, font: font, fill: st.titleColor || '#1c2230',
        anchor: 'middle', weight: st.titleBold ? '700' : '',
      }));
    }
    out.push('</svg>');
    return out.join('');
  }

  function toCsv(data) {
    const out = [['name', 'Pathway Category', 'DA Score', 'log2(Annotated metabolites)'].join(',')];
    data.items.forEach((d) => {
      out.push([d.name, d.cat, d.da, isFinite(d.log2) ? d.log2 : ''].join(','));
    });
    return '\ufeff' + out.join('\n');
  }

  root.GDS = {
    DEFAULT_STYLE: DEFAULT_STYLE, PALETTES: PALETTES, PALETTE_NAMES: PALETTE_NAMES,
    parseRows: parseRows, render: render, toCsv: toCsv,
  };
})(typeof window !== 'undefined' ? window : this);
