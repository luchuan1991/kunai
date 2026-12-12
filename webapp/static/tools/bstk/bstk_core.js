/* 计数型堆叠柱状图 / 截断堆积柱状图（同一内核，断轴可选）
 *
 * 数据：第 1 列分组名，其余每列一个段；柱高＝该组各段之和（原始计数，不做归一）。
 *
 * 断轴（截断）：把 [cutFrom, cutTo] 这一段压缩成一条窄带，用来处理「一根柱 10 万、其余 4 千」这种
 * 量级悬殊的数据 —— 不截断的话，除了那根巨柱，其余全被压成一条线。
 * 跨过断口的段会自动拆成上下两块，中间留白；轴上的断口画两道斜线。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    original: { name: '莫兰迪六色', colors: ['#4A6FBF', '#7CB342', '#F2B23C', '#E15759', '#8E7CC3', '#4DB6AC', '#C9707A', '#9FA8DA'] },
    nature: { name: 'Nature 亮色', colors: ['#3C6E9F', '#5AA469', '#E8A33D', '#B5546A', '#7E6BAA', '#2F9E9E', '#C9707A', '#8FA8B8'] },
    warm: { name: '暖色系', colors: ['#D1603D', '#E8A33D', '#C9A227', '#A65A3A', '#8C5E58', '#B98B73', '#D9A05B', '#C1744E'] },
    cool: { name: '冷色系', colors: ['#2E5E8C', '#4C8FBD', '#6FB3B8', '#8FC0A9', '#A8C5DA', '#5C7A99', '#7FA8C9', '#9BB8C9'] },
    gray: { name: '灰阶', colors: ['#2F343D', '#4B525E', '#6B7280', '#878E99', '#9AA1AC', '#B3B9C2', '#C7CCD3', '#D6DAE0'] },
  };

  const DEFAULT_STYLE = {
    width: 820, height: 520,
    palette: 'original',
    colors: null,
    /* 柱 */
    barWidth: 0.62,
    whiteEdge: 1.2,
    /* 断轴（null = 不截断） */
    cutFrom: null,
    cutTo: null,
    cutGap: 26,
    cutMark: true,
    autoCut: false,        /* true：自动挑「最大空隙」做断口 */
    /* 轴 */
    yMax: null,
    yTicks: 5,
    axisSize: 9,
    axisColor: '#2B2F45',
    gridColor: '#EDF0F5',
    showGrid: true,
    yTitle: '',
    /* 段内标签 */
    showSegLabel: false,
    segLabelSize: 8,
    thinCut: 12,
    /* 柱顶合计 */
    showTotal: true,
    totalSize: 9,
    /* 文字 */
    titleText: '',
    titleSize: 14,
    titleColor: '#1F2430',
    xLabelSize: 9,
    xLabelRotate: 0,
    /* 图例 */
    showLegend: true,
    legendPos: 'bottom',
    legendSize: 9,
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  const n2 = (v) => Math.round(v * 100) / 100;
  const isNum = (v) => v !== '' && v != null && isFinite(+v);

  function hexRgb(hex) {
    const h = String(hex).replace('#', '');
    const n = h.length === 3 ? h[0] + h[0] + h[1] + h[1] + h[2] + h[2] : h;
    return [parseInt(n.slice(0, 2), 16), parseInt(n.slice(2, 4), 16), parseInt(n.slice(4, 6), 16)];
  }
  function lum(hex) {
    const lin = (c) => { const x = c / 255; return x <= 0.03928 ? x / 12.92 : Math.pow((x + 0.055) / 1.055, 2.4); };
    const [r, g, b] = hexRgb(hex);
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b);
  }
  function isDark(hex) {
    const L = lum(hex);
    return 1.05 / (L + 0.05) > (L + 0.05) / 0.0725;
  }

  /* ---------------- 解析 ---------------- */
  function parse(rows) {
    if (!rows || rows.length < 2) throw new Error('至少要有表头 + 一行数据');
    const head = (rows[0] || []).map((v) => String(v == null ? '' : v).trim());
    if (head.length < 2) throw new Error('至少要两列：分组 + 一个段');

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
    if (!groups.length) throw new Error('没读到有效行：第 1 列要填分组名，其余列填数值');

    const cells = groups.map((g) => {
      const items = segs.map((s) => ({ name: s.name, v: map[g][s.name] || 0 })).filter((it) => it.v > 0);
      return { name: g, items, total: items.reduce((a, it) => a + it.v, 0) };
    });
    const totals = cells.map((c) => c.total);
    const maxTotal = Math.max.apply(null, totals);
    const minTotal = Math.min.apply(null, totals);

    return {
      groups, segs: segs.map((s) => s.name), cells, totals, maxTotal, minTotal,
      nGroups: groups.length, nSegs: segs.length, skipped,
      grand: totals.reduce((a, v) => a + v, 0),
    };
  }

  /* 自动挑断口：把所有段的累计边界排序，找最大的一个「空隙」并从中间截断 */
  function autoCutRange(d) {
    const bounds = [];
    d.cells.forEach((c) => {
      let acc = 0;
      c.items.forEach((it) => { acc += it.v; bounds.push(acc); });
    });
    bounds.sort((a, b) => a - b);
    let bestGap = 0, lo = 0, hi = 0;
    for (let i = 1; i < bounds.length; i++) {
      const gap = bounds[i] - bounds[i - 1];
      if (gap > bestGap) { bestGap = gap; lo = bounds[i - 1]; hi = bounds[i]; }
    }
    if (!(hi > lo)) return null;
    /* 断口只吃掉空隙的 70%，两端各留一点，读者还能看出量级 */
    const pad = (hi - lo) * 0.15;
    return { from: lo + pad, to: hi - pad };
  }

  /* 单步取整：1 / 2 / 2.5 / 5 × 10ⁿ */
  function niceStep(x) {
    if (!(x > 0)) return 1;
    const mag = Math.pow(10, Math.floor(Math.log(x) / Math.LN10));
    const n = x / mag;
    const list = [1, 2, 2.5, 5, 10];
    for (let i = 0; i < list.length; i++) if (n <= list[i] + 1e-9) return list[i] * mag;
    return 10 * mag;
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

  /* ---------------- 出图 ---------------- */
  function render(d, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(460, +st.width || DEFAULT_STYLE.width);
    const H = Math.max(320, +st.height || DEFAULT_STYLE.height);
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

    /* 断口：优先用样式里的，其次 autoCut */
    let cutFrom = isNum(st.cutFrom) ? +st.cutFrom : null;
    let cutTo = isNum(st.cutTo) ? +st.cutTo : null;
    if ((cutFrom == null || cutTo == null) && st.autoCut) {
      const r = autoCutRange(d);
      if (r) { cutFrom = r.from; cutTo = r.to; }
    }
    const cutOn = cutFrom != null && cutTo != null && cutTo > cutFrom;

    let top = 10;
    if (st.titleText) {
      out.push('<text x="' + n2(W / 2) + '" y="' + n2(top + +st.titleSize) + '" font-size="' + st.titleSize
        + '" fill="' + st.titleColor + '" text-anchor="middle" font-weight="600">' + esc(st.titleText) + '</text>');
      top += +st.titleSize * 1.8;
    }

    /* 图例 */
    const legendOn = st.showLegend && st.legendPos !== 'none';
    let legendH = 0, legendRows = 0, legendW = 0;
    if (legendOn && st.legendPos === 'bottom') {
      const ls = +st.legendSize;
      const unit = (s) => String(s).length * ls * 0.6 + ls + 14;
      const avail = W - 30;
      const total = d.segs.reduce((a, s) => a + unit(s), 0);
      let cols = d.segs.length;
      while (cols > 1 && (total / cols) * Math.ceil(d.segs.length / cols) > avail) cols--;
      cols = Math.max(1, cols);
      legendRows = Math.ceil(d.segs.length / cols);
      legendH = legendRows * (ls + 5) + 8;
    }
    if (legendOn && st.legendPos === 'right') {
      const longest = Math.max.apply(null, d.segs.map((s) => String(s).length));
      legendW = Math.max(52, Math.min(170, 24 + longest * (+st.legendSize) * 0.62));
    }

    const dataTop = isNum(st.yMax) && +st.yMax > 0 ? +st.yMax : niceMax(d.maxTotal * 1.04, Math.max(2, +st.yTicks || 5));
    const yTitleW = st.yTitle ? (+st.axisSize + 10) : 0;
    const labW = Math.max(26, String(Math.round(dataTop)).length * (+st.axisSize) * 0.62);
    const L = 12 + yTitleW + labW;
    const R = 14 + legendW;
    const B = (+st.axisSize) + 8 + (+st.xLabelRotate ? 26 : 8) + legendH;
    const plotTop = top + 14;
    const plotBot = H - B;
    const ph = Math.max(40, plotBot - plotTop);
    const pw = Math.max(60, W - L - R);

    /* 纵向映射：断口以上 / 以下分别线性，断口压成 gapH */
    const gapH = cutOn ? Math.max(8, +st.cutGap || 26) : 0;
    const cF = cutOn ? cutFrom : 0;
    const cT = cutOn ? cutTo : dataTop;
    const lowSpan = cF;                       /* 0 → cutFrom */
    const highSpan = Math.max(1e-6, dataTop - cT);
    const lowH = cutOn ? (ph - gapH) * (lowSpan / (lowSpan + highSpan)) : ph;
    const highH = cutOn ? (ph - gapH) - lowH : 0;
    const Y = (v) => {
      if (!cutOn) return plotBot - (v / dataTop) * ph;
      if (v <= cF) return plotBot - (v / Math.max(1e-6, lowSpan)) * lowH;
      if (v >= cT) return plotBot - lowH - gapH - ((v - cT) / highSpan) * highH;
      return plotBot - lowH - gapH;           /* 落在断口里：贴断口下沿 */
    };

    /* ---- 刻度 ---- */
    const ticks = Math.max(2, Math.min(10, +st.yTicks || 5));
    let tickVals;
    if (cutOn) {
      /* 断轴上下两段各自取「整齐档位」：等分出来的 3667、9333 这种数字没人读得下去 */
      const lowStep = niceStep(cF / 4);
      const highStep = niceStep(highSpan / 2);
      tickVals = [];
      for (let v = 0; v <= cF + 1e-9; v += lowStep) tickVals.push({ v, gap: false });
      for (let v = cT; v <= dataTop + 1e-9; v += highStep) tickVals.push({ v, gap: false });
    } else {
      tickVals = [];
      for (let k = 0; k <= ticks; k++) tickVals.push({ v: (dataTop / ticks) * k, gap: false });
    }

    tickVals.forEach((t) => {
      const yy = Y(t.v);
      if (st.showGrid) {
        out.push('<line x1="' + n2(L) + '" y1="' + n2(yy) + '" x2="' + n2(L + pw) + '" y2="' + n2(yy)
          + '" stroke="' + st.gridColor + '" stroke-width="1"/>');
      }
      out.push('<line x1="' + n2(L - 4) + '" y1="' + n2(yy) + '" x2="' + n2(L) + '" y2="' + n2(yy)
        + '" stroke="' + st.axisColor + '" stroke-width="1"/>');
      out.push('<text x="' + n2(L - 7) + '" y="' + n2(yy + (+st.axisSize) * 0.34) + '" font-size="' + st.axisSize
        + '" fill="' + st.axisColor + '" text-anchor="end">'
        + (Math.abs(t.v - Math.round(t.v)) < 1e-9 ? Math.round(t.v) : n2(t.v)) + '</text>');
    });

    /* 轴 + 断口斜线 */
    out.push('<line x1="' + n2(L) + '" y1="' + n2(plotTop) + '" x2="' + n2(L) + '" y2="' + n2(plotBot)
      + '" stroke="' + st.axisColor + '" stroke-width="1.2"/>');
    out.push('<line x1="' + n2(L) + '" y1="' + n2(plotBot) + '" x2="' + n2(L + pw) + '" y2="' + n2(plotBot)
      + '" stroke="' + st.axisColor + '" stroke-width="1.2"/>');
    if (cutOn && st.cutMark) {
      const gy = plotBot - lowH;
      [-2, 4].forEach((dx) => {
        out.push('<line x1="' + n2(L - 1 + dx) + '" y1="' + n2(gy + 1) + '" x2="' + n2(L + 6 + dx) + '" y2="'
          + n2(gy + gapH - 1) + '" stroke="#FFFFFF" stroke-width="4"/>');
        out.push('<line x1="' + n2(L - 1 + dx) + '" y1="' + n2(gy + 1) + '" x2="' + n2(L + 6 + dx) + '" y2="'
          + n2(gy + gapH - 1) + '" stroke="' + st.axisColor + '" stroke-width="1.1"/>');
      });
    }
    if (st.yTitle) {
      const ty = plotTop + ph / 2;
      out.push('<text x="10" y="' + n2(ty) + '" font-size="' + st.axisSize + '" fill="' + st.axisColor
        + '" text-anchor="middle" transform="rotate(-90 10 ' + n2(ty) + ')">' + esc(st.yTitle) + '</text>');
    }

    /* ---- 柱 ---- */
    const slot = pw / Math.max(1, d.nGroups);
    const barW = Math.max(3, Math.min(70, slot * Math.max(0.2, Math.min(0.95, +st.barWidth || 0.62))));

    d.cells.forEach((cell, gi) => {
      const cx = L + slot * (gi + 0.5);
      let acc = 0;
      cell.items.forEach((it) => {
        const si = d.segs.indexOf(it.name);
        const v0 = acc;
        const v1 = acc + it.v;
        acc = v1;
        /* 跨断口的段拆成上下两块 */
        const parts = [];
        if (!cutOn) parts.push([v0, v1]);
        else if (v1 <= cutFrom) parts.push([v0, v1]);
        else if (v0 >= cutTo) parts.push([v0, v1]);
        else {
          if (v0 < cutFrom) parts.push([v0, cutFrom]);
          if (v1 > cutTo) parts.push([cutTo, v1]);
        }
        const col = colorOf(si);
        parts.forEach((pp, pi) => {
          const y0 = Y(pp[0]);
          const y1 = Y(pp[1]);
          const hh = Math.max(0.5, y0 - y1);
          out.push('<rect x="' + n2(cx - barW / 2) + '" y="' + n2(y1) + '" width="' + n2(barW) + '" height="'
            + n2(hh) + '" fill="' + col + '" stroke="#FFFFFF" stroke-width="' + (+st.whiteEdge)
            + '"><title>' + esc(cell.name) + ' · ' + esc(it.name) + '：' + it.v
            + '（占该柱 ' + (it.v / cell.total * 100).toFixed(1) + '%）</title></rect>');
          if (st.showSegLabel && hh >= +st.thinCut && pi === 0) {
            out.push('<text x="' + n2(cx) + '" y="' + n2(y1 + hh / 2 + (+st.segLabelSize) * 0.36)
              + '" font-size="' + st.segLabelSize + '" fill="' + (isDark(col) ? '#FFFFFF' : '#1F2430')
              + '" text-anchor="middle">' + Math.round(it.v) + '</text>');
          }
        });
      });
      if (st.showTotal) {
        out.push('<text x="' + n2(cx) + '" y="' + n2(Y(cell.total) - 4) + '" font-size="' + st.totalSize
          + '" fill="#8B94A5" text-anchor="middle">' + Math.round(cell.total) + '</text>');
      }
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

    /* ---- 图例 ---- */
    if (legendOn && st.legendPos === 'bottom') {
      const ls = +st.legendSize;
      const unit = (s) => String(s).length * ls * 0.6 + ls + 14;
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
    if (legendOn && st.legendPos === 'right') {
      const ls = +st.legendSize;
      const lh = Math.max(12, ls + 6);
      const x0 = W - legendW + 8;
      d.segs.forEach((s, i) => {
        const ly = plotTop + 10 + i * lh;
        out.push('<rect x="' + n2(x0) + '" y="' + n2(ly - ls * 0.82) + '" width="' + ls + '" height="' + ls
          + '" rx="1.5" fill="' + colorOf(i) + '"/>');
        out.push('<text x="' + n2(x0 + ls + 5) + '" y="' + n2(ly) + '" font-size="' + ls
          + '" fill="#2B2F45">' + esc(s) + '</text>');
      });
    }

    out.push('</svg>');
    d.geo = { L, R, plotTop, plotBot, ph, pw, slot, barW, yMax: dataTop, ticks,
      cutOn, cutFrom, cutTo, lowH, highH, gapH, legendRows };
    return out.join('');
  }

  /* ---------------- CSV ---------------- */
  function toCsv(d) {
    const rows = ['group,' + d.segs.join(',') + ',total'];
    d.cells.forEach((c) => {
      const mm = {};
      c.items.forEach((it) => { mm[it.name] = it.v; });
      rows.push([c.name].concat(d.segs.map((s) => (mm[s] == null ? 0 : mm[s]))).concat([c.total]).join(','));
    });
    return rows.join('\n');
  }

  root.BST = { parse, render, toCsv, DEFAULT_STYLE, PALETTES, autoCutRange, isDark };
})(typeof window !== 'undefined' ? window : globalThis);
