/* 折线柱状复合图内核（左侧堆叠面积 + 右侧堆叠百分比柱）
 *
 * 输入：首列组名，其余列为类别（如 Jan~May）数值，宽表。每行一个组。
 * 出图：左侧按组自下而上堆叠的面积图（X=类别、Y=累计值）；
 *       右侧一根堆叠百分比柱，显示最后一个类别的组别构成，柱内标百分比；图例在最右。
 *
 * 口径
 * ----
 * 1. 堆叠顺序：按数据行顺序，第一行在最底。累计高度为各组之和。
 * 2. 百分比柱：取最后一个类别各组数值 / 该类别总和，四舍五入取整显示；
 *    柱子高度与左侧面积图同高（Y 轴同一量程），柱内各段按百分比分配高度。
 * 3. 配色：Plotly 定性八色（蓝/青/橙/粉/紫/黄褐…），可按组单独覆盖。
 * 4. fig() 返回纯 SVG 字符串，交给 VExport 出 PNG / PDF / TIFF。
 */
(function (root) {
  'use strict';

  const PALETTE = ['#2196ff', '#12b8b3', '#ff7f43', '#e367f0', '#6f5bf5', '#b08a1c', '#8c564b', '#7f7f7f'];

  const DEFAULT_STYLE = {
    width: 900, height: 560,
    title: '', font: 'Arial', titleSize: 14, titleColor: '#1c2230', titleBold: false,
    xlab: '', ylab: '',
    axisColor: '#888888', labelColor: '#444444', labelSize: 11, axisTitleSize: 12,
    legend: true, legendSize: 11,
    colors: null, lw: 1.2, fillOpacity: 1,
    barWidth: 92, showPercent: true, percentSize: 11,
    grid: true, gridColor: '#eef0f5',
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
    if (t.length < 3) throw new Error('至少要有表头 + 2 行数据');
    const head = t[0].map((c) => String(c == null ? '' : c).trim());
    const body = t.slice(1);
    const cats = head.slice(1);
    if (cats.length < 2) throw new Error('数值类别列至少需要 2 列（首列为组名）');
    const groups = [];
    for (const r of body) {
      const name = String(r[0] == null || String(r[0]).trim() === '' ? 'G' + (groups.length + 1) : r[0]).trim();
      const v = cats.map((__, i) => (isNum(r[i + 1]) ? parseFloat(r[i + 1]) : 0));
      groups.push({ name: name, v: v });
    }
    const nCat = cats.length;
    const totals = Array.from({ length: nCat }, (__, j) => groups.reduce((s, g) => s + g.v[j], 0));
    const maxTotal = Math.max.apply(null, totals);
    return { groups: groups, cats: cats, nCat: nCat, totals: totals, maxTotal: maxTotal };
  }

  /* ---------------- 出图 ---------------- */
  function render(data, stIn) {
    const st = Object.assign({}, DEFAULT_STYLE, stIn || {});
    const W = Math.max(500, +st.width || 900), H = Math.max(360, +st.height || 560);
    const font = st.font || 'Arial';
    const showLegend = st.legend !== false;
    const showPct = st.showPercent !== false;
    const ng = data.groups.length, nc = data.nCat;
    const colorOf = (i) => (st.colors && st.colors[i]) || PALETTE[i % PALETTE.length];

    const ml = 62, legendW = showLegend ? 76 : 20;
    const mr = st.barWidth + 26 + legendW;
    const mt = (st.title ? 50 : 30), mb = 52;
    const L = ml, Rr = W - mr, Tp = mt, Bt = H - mb;
    const ymax = Math.max(1, data.maxTotal) * 1.04;
    const px = (j) => nc > 1 ? L + j / (nc - 1) * (Rr - L) : (L + Rr) / 2;
    const py = (v) => Bt - v / ymax * (Bt - Tp);
    const tSize = +st.labelSize || 11;

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H + '" viewBox="0 0 ' + W + ' ' + H
      + '" font-family="' + esc(fam(font)) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#fff"/>');

    /* 水平网格 + Y 刻度 */
    const ty = ticksOf(0, ymax, 6);
    if (st.grid) {
      ty.ticks.forEach((v) => out.push('<line x1="' + L + '" y1="' + py(v).toFixed(1) + '" x2="' + Rr
        + '" y2="' + py(v).toFixed(1) + '" stroke="' + esc(st.gridColor) + '" stroke-width="1"/>'));
    }
    ty.ticks.forEach((v) => out.push(T(L - 9, py(v) + tSize * 0.35, fmt(v, ty.step),
      { size: tSize, font: font, fill: st.labelColor, anchor: 'end' })));
    /* X 类别标签 */
    data.cats.forEach((c, j) => out.push(T(px(j), Bt + 8 + tSize, c,
      { size: tSize, font: font, fill: st.labelColor, anchor: 'middle', rotate: +st.xRotate || 0 })));
    /* 轴线 */
    out.push('<line x1="' + L + '" y1="' + Tp + '" x2="' + L + '" y2="' + Bt
      + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');
    out.push('<line x1="' + L + '" y1="' + Bt + '" x2="' + Rr + '" y2="' + Bt
      + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');
    if (st.xlab) out.push(T((L + Rr) / 2, Bt + 8 + tSize * 2.4, st.xlab,
      { size: +st.axisTitleSize || 12, font: font, fill: st.labelColor, anchor: 'middle' }));
    if (st.ylab) out.push(T(18, (Tp + Bt) / 2, st.ylab,
      { size: +st.axisTitleSize || 12, font: font, fill: st.labelColor, anchor: 'middle', rotate: 90 }));

    /* ---- 堆叠面积：逐组累加，从底到顶画多边形 ---- */
    const lower = Array(nc).fill(0);
    const op = st.fillOpacity == null ? 1 : Math.max(0, Math.min(1, +st.fillOpacity));
    data.groups.forEach((g, i) => {
      const upper = lower.map((v, j) => v + g.v[j]);
      const topPts = upper.map((v, j) => px(j).toFixed(1) + ' ' + py(v).toFixed(1));
      const botPts = lower.map((v, j) => px(j).toFixed(1) + ' ' + py(v).toFixed(1)).reverse();
      const d = 'M' + topPts.join('L') + 'L' + botPts.join('L') + 'Z';
      const col = colorOf(i);
      out.push('<path d="' + d + '" fill="' + esc(col) + '" fill-opacity="' + op
        + '" stroke="' + esc(col) + '" stroke-width="' + (+st.lw || 1.2) + '"/>');
      for (let j = 0; j <= nc - 1; j++) lower[j] = upper[j];
    });

    /* ---- 右侧堆叠百分比柱（最后一个类别的构成） ---- */
    const bw = +st.barWidth || 92;
    const bx = Rr + 16;
    const lastTot = data.totals[nc - 1] || 1;
    let accH = 0;
    data.groups.forEach((g, i) => {
      const pct = g.v[nc - 1] / lastTot;
      const segH = pct * (Bt - Tp);
      const yTop = py(accH + g.v[nc - 1]);
      const yBot = py(accH);
      const col = colorOf(i);
      out.push('<rect x="' + bx + '" y="' + yTop.toFixed(1) + '" width="' + bw + '" height="'
        + (yBot - yTop).toFixed(1) + '" fill="' + esc(col) + '"/>');
      if (showPct && (yBot - yTop) > 14) {
        out.push(T(bx + bw / 2, (yTop + yBot) / 2 + tSize * 0.35, Math.round(pct * 100) + '%',
          { size: +st.percentSize || tSize, font: font, fill: '#222', anchor: 'middle' }));
      }
      accH += g.v[nc - 1];
    });

    /* ---- 图例 ---- */
    if (showLegend) {
      const lx = bx + bw + 18, ly0 = Tp + (Bt - Tp) / 2 - ng * 16;
      data.groups.forEach((g, i) => {
        const cy = ly0 + i * 32;
        out.push('<rect x="' + lx + '" y="' + (cy - 9) + '" width="11" height="11" fill="' + esc(colorOf(i)) + '"/>');
        out.push(T(lx + 17, cy + tSize * 0.35, g.name, { size: tSize, font: font, fill: st.labelColor }));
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
    out.push(['group'].concat(data.cats).join(','));
    data.groups.forEach((g) => out.push([g.name].concat(g.v).join(',')));
    return '\ufeff' + out.join('\n');
  }

  root.COMBO = { DEFAULT_STYLE: DEFAULT_STYLE, PALETTE: PALETTE,
    parseRows: parseRows, render: render, toCsv: toCsv };
})(typeof window !== 'undefined' ? window : this);
