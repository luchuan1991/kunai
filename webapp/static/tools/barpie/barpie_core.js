/* 复合柱饼图（bar + pie：每根柱顶一个饼）
 *
 * 数据：第 1 列类别（年龄段），其余每列一个成分（病原）。
 *
 * 一根柱回答两件事：
 *   柱高＝该类的**合计**（绝对量，可横比）；
 *   柱顶的饼＝该类的**构成**（百分比，不可横比绝对量）。
 * 所以「哪一类最多」看柱，'这一类里谁占大头'看饼 —— 别拿饼的面积去比两类的大小。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    original: { name: '原图五色', colors: ['#4A6FBF', '#7CB342', '#F2B23C', '#E15759', '#8E7CC3', '#4DB6AC'] },
    nature: { name: 'Nature 亮色', colors: ['#3C6E9F', '#5AA469', '#E8A33D', '#B5546A', '#7E6BAA', '#2F9E9E'] },
    warm: { name: '暖色系', colors: ['#D1603D', '#E8A33D', '#C9A227', '#A65A3A', '#8C5E58', '#B98B73'] },
    cool: { name: '冷色系', colors: ['#2E5E8C', '#4C8FBD', '#6FB3B8', '#8FC0A9', '#A8C5DA', '#5C7A99'] },
    gray: { name: '灰阶', colors: ['#3A3F4B', '#5A616B', '#7A818C', '#9AA1AC', '#B7BCC5', '#D2D6DC'] },
  };

  const DEFAULT_STYLE = {
    width: 860, height: 560,
    palette: 'original',
    colors: null,
    /* 柱 */
    barWidth: 0.52,
    /* 饼 */
    pieSize: 'fixed',      /* fixed（每个饼一样大）| total（饼半径 ∝ √合计）*/
    pieR: 26,              /* fixed 模式的半径 */
    pieRatio: 0.42,        /* total 模式：最大饼半径 = 槽位 × 这个系数 */
    pieGap: 20,            /* 柱顶到饼心的距离 */
    pieEdge: '#FFFFFF',
    pieEdgeW: 1,
    showPiePct: false,     /* 在饼内写该成分百分比（只写最大的那块） */
    /* 轴 */
    yMax: null,
    yTicks: 5,
    axisSize: 9,
    axisColor: '#2B2F45',
    gridColor: '#EDF0F5',
    showGrid: true,
    yTitle: '',
    xLabelSize: 9,
    xLabelRotate: 0,
    /* 文字 */
    titleText: '',
    titleSize: 14,
    titleColor: '#1F2430',
    showTotal: true,
    totalSize: 9,
    /* 图例 */
    showLegend: true,
    legendSize: 9,
    legendPos: 'bottom',
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  const n2 = (v) => Math.round(v * 100) / 100;
  /* 中文按 1 个字宽算，英文按 0.6：图例里混排时用 0.6 会把中文挤成一团 */
  const textW = (s, size) => {
    let w = 0;
    for (let i = 0; i < String(s).length; i++) {
      w += /[\u4e00-\u9fa5\u3000-\u303f\uff00-\uffef]/.test(String(s)[i]) ? 1 : 0.6;
    }
    return w * size;
  };
  const isNum = (v) => v !== '' && v != null && isFinite(+v);

  function parse(rows) {
    if (!rows || rows.length < 2) throw new Error('至少要有表头 + 一行数据');
    const head = (rows[0] || []).map((v) => String(v == null ? '' : v).trim());
    if (head.length < 2) throw new Error('至少要两列：类别 + 一个成分');

    const segs = [];
    for (let c = 1; c < head.length; c++) {
      if (!head[c]) continue;
      let hit = 0, miss = 0;
      for (let r = 1; r < rows.length; r++) {
        const v = (rows[r] || [])[c];
        if (v === '' || v == null) continue;
        if (isNum(v)) hit++; else miss++;
      }
      if (hit > 0 && hit >= miss) segs.push({ name: head[c], col: c });
    }
    if (!segs.length) throw new Error('没认出数值列：第 2 列起至少要有一列是数字');

    const groups = [];
    const map = {};
    let skipped = 0;
    for (let r = 1; r < rows.length; r++) {
      const row = rows[r] || [];
      const name = String(row[0] == null ? '' : row[0]).trim();
      if (!name) { skipped++; continue; }
      const vals = segs.map((s) => row[s.col]);
      if (vals.every((v) => v === '' || v == null || !isNum(v) || +v <= 0)) { skipped++; continue; }
      if (!map[name]) { map[name] = {}; groups.push(name); }
      segs.forEach((s, i) => {
        const v = vals[i];
        if (v === '' || v == null || !isNum(v) || +v <= 0) return;
        map[name][s.name] = (map[name][s.name] || 0) + +v;
      });
    }
    if (!groups.length) throw new Error('没读到有效行：第 1 列要填类别，其余列填数值');

    const cells = groups.map((g) => {
      const items = segs.map((s) => ({ name: s.name, v: map[g][s.name] || 0 })).filter((it) => it.v > 0);
      const total = items.reduce((a, it) => a + it.v, 0);
      return { name: g, items, total };
    });

    return {
      groups, segs: segs.map((s) => s.name), cells,
      nGroups: groups.length, nSegs: segs.length, skipped,
      maxTotal: Math.max.apply(null, cells.map((c) => c.total)),
      grand: cells.reduce((a, c) => a + c.total, 0),
    };
  }

  function niceMax(v, ticks) {
    if (!(v > 0)) return 1;
    const raw = v / Math.max(1, ticks);
    const mag = Math.pow(10, Math.floor(Math.log(raw) / Math.LN10));
    const norm = raw / mag;
    const step = norm <= 1 ? 1 : norm <= 1.5 ? 1.5 : norm <= 2 ? 2 : norm <= 2.5 ? 2.5
      : norm <= 3 ? 3 : norm <= 4 ? 4 : norm <= 5 ? 5 : norm <= 6 ? 6 : norm <= 8 ? 8 : 10;
    return Math.max(1, Math.ceil(v / (step * mag))) * step * mag;
  }

  /* 扇形路径 */
  function arc(cx, cy, r0, r1, a0, a1) {
    const p = (r, a) => [cx + r * Math.cos(a), cy + r * Math.sin(a)];
    const large = Math.abs(a1 - a0) > Math.PI ? 1 : 0;
    const s0 = p(r1, a0);
    const e0 = p(r1, a1);
    const s1 = p(r0, a1);
    const e1 = p(r0, a0);
    return 'M' + n2(s0[0]) + ' ' + n2(s0[1])
      + ' A' + n2(r1) + ' ' + n2(r1) + ' 0 ' + large + ' 1 ' + n2(e0[0]) + ' ' + n2(e0[1])
      + ' L' + n2(s1[0]) + ' ' + n2(s1[1])
      + ' A' + n2(r0) + ' ' + n2(r0) + ' 0 ' + large + ' 0 ' + n2(e1[0]) + ' ' + n2(e1[1]) + ' Z';
  }

  function render(d, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(480, +st.width || DEFAULT_STYLE.width);
    const H = Math.max(340, +st.height || DEFAULT_STYLE.height);
    const pal = PALETTES[st.palette] || PALETTES.original;
    const colorOf = (i) => (Array.isArray(st.colors) && st.colors[i]) || pal.colors[i % pal.colors.length];

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial, Helvetica, \'Microsoft YaHei\', sans-serif">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');

    if (!d || !d.nGroups) {
      out.push('<text x="' + W / 2 + '" y="' + H / 2 + '" font-size="14" fill="#999" text-anchor="middle">'
        + '没有可画的数据</text></svg>');
      return out.join('');
    }

    let top = 10;
    if (st.titleText) {
      out.push('<text x="' + n2(W / 2) + '" y="' + n2(top + +st.titleSize) + '" font-size="' + st.titleSize
        + '" fill="' + st.titleColor + '" text-anchor="middle" font-weight="600">' + esc(st.titleText) + '</text>');
      top += +st.titleSize * 1.8;
    }

    /* 图例 */
    let legendH = 0, legendRows = 0;
    if (st.showLegend && st.legendPos !== 'none') {
      const ls = +st.legendSize;
      const unit = (s) => textW(s, ls) + ls + 16;
      const avail = W - 30;
      const total = d.segs.reduce((a, s) => a + unit(s), 0);
      let cols = d.segs.length;
      while (cols > 1 && (total / cols) * Math.ceil(d.segs.length / cols) > avail) cols--;
      cols = Math.max(1, cols);
      legendRows = Math.ceil(d.segs.length / cols);
      legendH = legendRows * (ls + 5) + 8;
    }

    const yMax = isNum(st.yMax) && +st.yMax > 0 ? +st.yMax : niceMax(d.maxTotal * 1.02, Math.max(2, +st.yTicks || 5));
    const yTitleW = st.yTitle ? (+st.axisSize + 10) : 0;
    const labW = Math.max(24, String(Math.round(yMax)).length * (+st.axisSize) * 0.62);
    const L = 12 + yTitleW + labW;
    const R = 14;
    const B = (+st.axisSize) + 8 + (+st.xLabelRotate ? 26 : 8) + legendH;
    const plotTop = top + (+st.pieR) * 2 + (+st.pieGap) + 10;   /* 顶部留给饼 */
    const plotBot = H - B;
    const ph = Math.max(40, plotBot - plotTop);
    const pw = Math.max(60, W - L - R);
    const slot = pw / Math.max(1, d.nGroups);
    const barW = Math.max(6, Math.min(70, slot * Math.max(0.2, Math.min(0.9, +st.barWidth || 0.52))));
    const Y = (v) => plotBot - (v / yMax) * ph;

    /* 轴 + 网格 */
    const ticks = Math.max(2, Math.min(10, +st.yTicks || 5));
    for (let k = 0; k <= ticks; k++) {
      const v = (yMax / ticks) * k;
      const yy = Y(v);
      if (st.showGrid && k > 0) {
        out.push('<line x1="' + n2(L) + '" y1="' + n2(yy) + '" x2="' + n2(L + pw) + '" y2="' + n2(yy)
          + '" stroke="' + st.gridColor + '" stroke-width="1"/>');
      }
      out.push('<line x1="' + n2(L - 4) + '" y1="' + n2(yy) + '" x2="' + n2(L) + '" y2="' + n2(yy)
        + '" stroke="' + st.axisColor + '" stroke-width="1"/>');
      out.push('<text x="' + n2(L - 7) + '" y="' + n2(yy + (+st.axisSize) * 0.34) + '" font-size="' + st.axisSize
        + '" fill="' + st.axisColor + '" text-anchor="end">' + Math.round(v) + '</text>');
    }
    out.push('<line x1="' + n2(L) + '" y1="' + n2(plotTop) + '" x2="' + n2(L) + '" y2="' + n2(plotBot)
      + '" stroke="' + st.axisColor + '" stroke-width="1.2"/>');
    out.push('<line x1="' + n2(L) + '" y1="' + n2(plotBot) + '" x2="' + n2(L + pw) + '" y2="' + n2(plotBot)
      + '" stroke="' + st.axisColor + '" stroke-width="1.2"/>');
    if (st.yTitle) {
      const ty = plotTop + ph / 2;
      out.push('<text x="10" y="' + n2(ty) + '" font-size="' + st.axisSize + '" fill="' + st.axisColor
        + '" text-anchor="middle" transform="rotate(-90 10 ' + n2(ty) + ')">' + esc(st.yTitle) + '</text>');
    }

    /* 柱 + 饼 */
    d.cells.forEach((cell, gi) => {
      const cx = L + slot * (gi + 0.5);
      const yTop = Y(cell.total);
      out.push('<rect x="' + n2(cx - barW / 2) + '" y="' + n2(yTop) + '" width="' + n2(barW) + '" height="'
        + n2(Math.max(0.6, plotBot - yTop)) + '" fill="' + colorOf(0) + '" fill-opacity="0.9"'
        + ' stroke="#FFFFFF" stroke-width="1"><title>' + esc(cell.name) + '：合计 ' + cell.total
        + '</title></rect>');

      if (st.showTotal) {
        out.push('<text x="' + n2(cx) + '" y="' + n2(yTop - 5) + '" font-size="' + st.totalSize
          + '" fill="#6B7280" text-anchor="middle" stroke="#FFFFFF" stroke-width="2.2" paint-order="stroke">'
          + cell.total + '</text>');
      }

      /* 饼：半径 */
      const r = st.pieSize === 'total'
        ? Math.max(6, (+st.pieRatio || 0.42) * slot * Math.sqrt(cell.total / Math.max(1, d.maxTotal)))
        : Math.max(6, +st.pieR || 26);
      const cy = yTop - (+st.pieGap || 12) - r;
      let a0 = -Math.PI / 2;
      cell.items.forEach((it) => {
        const frac = it.v / cell.total;
        const a1 = a0 + frac * Math.PI * 2;
        const si = d.segs.indexOf(it.name);
        out.push('<path d="' + arc(cx, cy, 0, r, a0, a1) + '" fill="' + colorOf(si) + '" stroke="'
          + st.pieEdge + '" stroke-width="' + (+st.pieEdgeW) + '"><title>' + esc(cell.name) + ' · '
          + esc(it.name) + '：' + it.v + '（' + (frac * 100).toFixed(1) + '%）</title></path>');
        if (st.showPiePct && frac >= 0.22) {
          const mid = (a0 + a1) / 2;
          out.push('<text x="' + n2(cx + Math.cos(mid) * r * 0.62) + '" y="' + n2(cy + Math.sin(mid) * r * 0.62 + 2.6)
            + '" font-size="' + Math.max(6, r * 0.26) + '" fill="#FFFFFF" text-anchor="middle" font-weight="600">'
            + Math.round(frac * 100) + '</text>');
        }
        a0 = a1;
      });

      /* X 标签 */
      const ly = plotBot + (+st.axisSize) + 6;
      if (+st.xLabelRotate) {
        out.push('<text x="' + n2(cx) + '" y="' + n2(ly) + '" font-size="' + st.xLabelSize + '" fill="' + st.axisColor
          + '" text-anchor="end" transform="rotate(-' + (+st.xLabelRotate) + ' ' + n2(cx) + ' ' + n2(ly) + ')">'
          + esc(cell.name) + '</text>');
      } else {
        out.push('<text x="' + n2(cx) + '" y="' + n2(ly) + '" font-size="' + st.xLabelSize + '" fill="' + st.axisColor
          + '" text-anchor="middle">' + esc(cell.name) + '</text>');
      }
    });

    /* 图例 */
    if (st.showLegend && st.legendPos !== 'none') {
      const ls = +st.legendSize;
      const unit = (s) => textW(s, ls) + ls + 16;
      const cols = Math.max(1, Math.ceil(d.segs.length / Math.max(1, legendRows)));
      let rowW = 0;
      for (let rI = 0; rI < legendRows; rI++) {
        let w = 0;
        d.segs.slice(rI * cols, (rI + 1) * cols).forEach((s) => { w += unit(s); });
        rowW = Math.max(rowW, w);
      }
      const y0 = plotBot + (+st.axisSize) + (+st.xLabelSize) + 16;
      for (let rI = 0; rI < legendRows; rI++) {
        const items = d.segs.slice(rI * cols, (rI + 1) * cols);
        let lx = Math.max(6, (W - rowW) / 2);
        const ly = y0 + rI * (ls + 5);
        items.forEach((s) => {
          const si = d.segs.indexOf(s);
          out.push('<rect x="' + n2(lx) + '" y="' + n2(ly - ls * 0.82) + '" width="' + ls + '" height="' + ls
            + '" rx="1.5" fill="' + colorOf(si) + '"/>');
          out.push('<text x="' + n2(lx + ls + 4) + '" y="' + n2(ly) + '" font-size="' + ls
            + '" fill="#2B2F45">' + esc(s) + '</text>');
          lx += unit(s);
        });
      }
    }

    out.push('</svg>');
    d.geo = { L, R, plotTop, plotBot, ph, pw, slot, barW, yMax, ticks };
    return out.join('');
  }

  function toCsv(d) {
    const rows = ['group,' + d.segs.join(',') + ',total' + d.segs.map((s) => ',' + s + '_pct').join('')];
    d.cells.forEach((c) => {
      const mm = {};
      c.items.forEach((it) => { mm[it.name] = it.v; });
      rows.push([c.name].concat(d.segs.map((s) => (mm[s] == null ? 0 : mm[s]))).concat([c.total])
        .concat(d.segs.map((s) => ((mm[s] == null ? 0 : mm[s]) / c.total * 100).toFixed(2))).join(','));
    });
    return rows.join('\n');
  }

  root.BPI = { parse, render, toCsv, DEFAULT_STYLE, PALETTES, arc };
})(typeof window !== 'undefined' ? window : globalThis);
