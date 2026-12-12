/* 复合连线堆叠柱状图（faceted stacked bars + trend line）
 *
 * 数据：group1（分面）/ group2（分面内的 X 轴）/ group3（段）/ value。
 *
 * 读法：每个分面里若干根堆叠柱，柱高＝该点各组分之合；
 *   线连的是**每根柱的合计**（或指定某一段），所以「柱看构成、线看趋势」是两件事。
 *
 * 缺格处理：某分面某 X 缺数据（示例里 Apoc1 没有 8 mo.）就不画柱，线在该处**断开**，
 *   不用 0 顶上 —— 0 是个数值，缺失不是。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    original: { name: '原图双色', colors: ['#4A6E8A', '#C9A227', '#7FB069', '#C9707A', '#8E7CC3', '#4DB6AC'] },
    nature: { name: 'Nature 亮色', colors: ['#3C6E9F', '#E07B39', '#5AA469', '#B5546A', '#7E6BAA', '#2F9E9E'] },
    warm: { name: '暖色系', colors: ['#D1603D', '#E8A33D', '#C9A227', '#A65A3A', '#8C5E58', '#B98B73'] },
    cool: { name: '冷色系', colors: ['#2E5E8C', '#4C8FBD', '#6FB3B8', '#8FC0A9', '#A8C5DA', '#5C7A99'] },
    gray: { name: '灰阶', colors: ['#3A3F4B', '#6B7280', '#9AA1AC', '#C3C8D0', '#DDE0E5', '#8A8F99'] },
  };

  const DEFAULT_STYLE = {
    width: 900, height: 460,
    palette: 'original',
    colors: null,
    /* 柱 */
    barWidth: 0.58,
    whiteEdge: 1.2,
    /* 线 */
    lineMode: 'total',     /* total（连柱顶合计）| seg:<段名> */
    lineColor: '#C0392B',
    lineWidth: 1.8,
    showPoints: true,
    pointR: 2.6,
    lineDash: '',          /* 如 '5 3' */
    /* 分面 */
    facetTitle: true,
    facetTitleSize: 11,
    facetGap: 12,
    /* 轴 */
    yTicks: 5,
    axisSize: 9,
    axisColor: '#2B2F45',
    gridColor: '#EDF0F5',
    showGrid: true,
    yTitle: '',
    /* 文字 */
    titleText: '',
    titleSize: 14,
    titleColor: '#1F2430',
    xLabelSize: 9,
    xLabelRotate: 0,
    /* 图例 */
    showLegend: true,
    legendSize: 9,
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  const n2 = (v) => Math.round(v * 100) / 100;
  const isNum = (v) => v !== '' && v != null && isFinite(+v);

  /* ---------------- 解析 ---------------- */
  function parse(rows) {
    if (!rows || rows.length < 3) throw new Error('至少要有表头 + 两行数据');
    const head = (rows[0] || []).map((v) => String(v == null ? '' : v).trim());
    if (head.length < 4) throw new Error('至少要四列：group1 / group2 / group3 / value');

    /* 数值列：找唯一一列几乎全是数字的 */
    let vIdx = -1;
    for (let c = 3; c < head.length; c++) {
      let hit = 0, miss = 0;
      for (let r = 1; r < rows.length; r++) {
        const v = (rows[r] || [])[c];
        if (v === '' || v == null) continue;
        if (isNum(v)) hit++; else miss++;
      }
      if (hit > 0 && hit >= miss) { vIdx = c; break; }
    }
    if (vIdx < 0) throw new Error('没认出数值列：第 4 列起要有一列是数字');

    const facets = [];      /* group1 */
    const cats = [];        /* group2（全局并集，保证各分面 x 对齐） */
    const segs = [];        /* group3 */
    const map = {};         /* facet → cat → seg → v */
    let skipped = 0;

    for (let r = 1; r < rows.length; r++) {
      const row = rows[r] || [];
      const f = String(row[0] == null ? '' : row[0]).trim();
      const c2 = String(row[1] == null ? '' : row[1]).trim();
      const sg = String(row[2] == null ? '' : row[2]).trim();
      const v = row[vIdx];
      if (!f || !c2 || !sg || v === '' || v == null || !isNum(v)) { skipped++; continue; }
      if (facets.indexOf(f) < 0) facets.push(f);
      if (cats.indexOf(c2) < 0) cats.push(c2);
      if (segs.indexOf(sg) < 0) segs.push(sg);
      if (!map[f]) map[f] = {};
      if (!map[f][c2]) map[f][c2] = {};
      map[f][c2][sg] = (map[f][c2][sg] || 0) + +v;
    }
    if (!facets.length) throw new Error('没读到有效行：前三列要填 group1 / group2 / group3');

    /* 每格：段值、合计、是否缺 */
    let maxTotal = 0, nBars = 0, nMissing = 0;
    const grid = facets.map((f) => cats.map((c2) => {
      const rec = (map[f] || {})[c2] || null;
      if (!rec) { nMissing++; return { items: [], total: 0, empty: true }; }
      const items = segs.map((s) => ({ name: s, v: rec[s] == null ? 0 : rec[s] })).filter((it) => it.v > 0);
      const total = items.reduce((a, it) => a + it.v, 0);
      if (!items.length) { nMissing++; return { items: [], total: 0, empty: true }; }
      maxTotal = Math.max(maxTotal, total);
      nBars++;
      return { items, total, empty: false };
    }));

    return {
      facets, cats, segs, grid, nFacets: facets.length, nCats: cats.length,
      nSegs: segs.length, nBars, nMissing, maxTotal, skipped,
    };
  }

  function niceMax(v, ticks) {
    if (!(v > 0)) return 1;
    const raw = v / Math.max(1, ticks);
    const mag = Math.pow(10, Math.floor(Math.log(raw) / Math.LN10));
    const norm = raw / mag;
    const step = norm <= 1 ? 1 : norm <= 1.5 ? 1.5 : norm <= 2 ? 2 : norm <= 2.5 ? 2.5
      : norm <= 3 ? 3 : norm <= 5 ? 5 : norm <= 6 ? 6 : norm <= 8 ? 8 : 10;
    return Math.max(1, Math.ceil(v / (step * mag))) * step * mag;
  }

  /* ---------------- 出图 ---------------- */
  function render(d, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(520, +st.width || DEFAULT_STYLE.width);
    const H = Math.max(320, +st.height || DEFAULT_STYLE.height);
    const pal = PALETTES[st.palette] || PALETTES.original;
    const colorOf = (i) => (Array.isArray(st.colors) && st.colors[i]) || pal.colors[i % pal.colors.length];

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial, Helvetica, \'Microsoft YaHei\', sans-serif">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');

    if (!d || !d.nBars) {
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
    if (st.showLegend) {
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

    const yTitleW = st.yTitle ? (+st.axisSize + 10) : 0;
    const yMax = niceMax(d.maxTotal * 1.06, Math.max(2, +st.yTicks || 5));
    const labW = Math.max(26, String(n2(yMax)).length * (+st.axisSize) * 0.62);
    const L = 10 + yTitleW + labW + 6;
    const R = 14;
    const B = (+st.axisSize) + 10 + (+st.xLabelRotate ? 26 : 8) + legendH;
    const plotTop = top + (+st.facetTitleSize) + 12;
    const plotBot = H - B;
    const ph = Math.max(40, plotBot - plotTop);
    const pw = Math.max(80, W - L - R);

    const facetW = pw / Math.max(1, d.nFacets);
    const gap = +st.facetGap || 0;
    const inner = Math.max(20, facetW - gap);
    const slot = inner / Math.max(1, d.nCats);
    const barW = Math.max(4, Math.min(46, slot * Math.max(0.15, Math.min(0.9, +st.barWidth || 0.58))));
    const Y = (v) => plotBot - (v / yMax) * ph;

    /* 纵轴 + 网格（跨全图，分面共用一把尺） */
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
        + '" fill="' + st.axisColor + '" text-anchor="end">'
        + (Math.abs(v - Math.round(v)) < 1e-9 ? Math.round(v) : n2(v)) + '</text>');
    }
    out.push('<line x1="' + n2(L) + '" y1="' + n2(plotTop) + '" x2="' + n2(L) + '" y2="' + n2(plotBot)
      + '" stroke="' + st.axisColor + '" stroke-width="1.2"/>');
    if (st.yTitle) {
      const ty = plotTop + ph / 2;
      out.push('<text x="10" y="' + n2(ty) + '" font-size="' + st.axisSize + '" fill="' + st.axisColor
        + '" text-anchor="middle" transform="rotate(-90 10 ' + n2(ty) + ')">' + esc(st.yTitle) + '</text>');
    }

    /* 分面 */
    d.facets.forEach((f, fi) => {
      const fx = L + facetW * fi + gap / 2;
      /* 分面标题 */
      if (st.facetTitle) {
        out.push('<text x="' + n2(fx + inner / 2) + '" y="' + n2(plotTop - 8) + '" font-size="'
          + st.facetTitleSize + '" fill="#2B2F45" text-anchor="middle" font-weight="600">' + esc(f) + '</text>');
      }
      /* 基线（每段独立，中间留缝） */
      out.push('<line x1="' + n2(fx) + '" y1="' + n2(plotBot) + '" x2="' + n2(fx + inner) + '" y2="'
        + n2(plotBot) + '" stroke="' + st.axisColor + '" stroke-width="1.2"/>');

      /* 柱 */
      d.cats.forEach((c2, ci) => {
        const cell = d.grid[fi][ci];
        const cx = fx + slot * (ci + 0.5);
        if (cell.empty) return;
        let acc = 0;
        cell.items.forEach((it) => {
          const si = d.segs.indexOf(it.name);
          const y0 = Y(acc);
          acc += it.v;
          const y1 = Y(acc);
          const hh = Math.max(0.6, y0 - y1);
          out.push('<rect x="' + n2(cx - barW / 2) + '" y="' + n2(y1) + '" width="' + n2(barW) + '" height="'
            + n2(hh) + '" fill="' + colorOf(si) + '" stroke="#FFFFFF" stroke-width="' + (+st.whiteEdge)
            + '"><title>' + esc(f) + ' · ' + esc(c2) + ' · ' + esc(it.name) + '：' + n2(it.v)
            + '（占该柱 ' + (it.v / cell.total * 100).toFixed(1) + '%）</title></rect>');
        });
      });

      /* 线：逐点连线，缺格断开（连续段才连） */
      const pts = d.cats.map((c2, ci) => {
        const cell = d.grid[fi][ci];
        if (cell.empty) return null;
        let v = cell.total;
        if (st.lineMode && st.lineMode.indexOf('seg:') === 0) {
          const name = st.lineMode.slice(4);
          const found = cell.items.filter((it) => it.name === name)[0];
          v = found ? found.v : 0;
        }
        return { x: fx + slot * (ci + 0.5), y: Y(v), v };
      });
      let run = [];
      const flush = () => {
        if (run.length >= 2) {
          out.push('<polyline points="' + run.map((p) => n2(p.x) + ',' + n2(p.y)).join(' ')
            + '" fill="none" stroke="' + st.lineColor + '" stroke-width="' + (+st.lineWidth) + '"'
            + (+st.showPoints ? '' : ' stroke-linejoin="round"')
            + (st.lineDash ? ' stroke-dasharray="' + st.lineDash + '"' : '') + '/>');
        }
        run = [];
      };
      pts.forEach((p) => {
        if (!p) { flush(); return; }
        run.push(p);
        if (st.showPoints) {
          out.push('<circle cx="' + n2(p.x) + '" cy="' + n2(p.y) + '" r="' + (+st.pointR)
            + '" fill="#FFFFFF" stroke="' + st.lineColor + '" stroke-width="1.4"/>');
        }
      });
      flush();

      /* X 标签：分面共用同一套 X，只画在分面内 */
      d.cats.forEach((c2, ci) => {
        const cx = fx + slot * (ci + 0.5);
        const ly = plotBot + (+st.axisSize) + 6;
        if (+st.xLabelRotate) {
          out.push('<text x="' + n2(cx) + '" y="' + n2(ly) + '" font-size="' + st.xLabelSize
            + '" fill="' + st.axisColor + '" text-anchor="end" transform="rotate(-' + (+st.xLabelRotate) + ' '
            + n2(cx) + ' ' + n2(ly) + ')">' + esc(c2) + '</text>');
        } else {
          out.push('<text x="' + n2(cx) + '" y="' + n2(ly) + '" font-size="' + st.xLabelSize
            + '" fill="' + st.axisColor + '" text-anchor="middle">' + esc(c2) + '</text>');
        }
      });
    });

    /* 图例 */
    if (st.showLegend) {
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

    out.push('</svg>');
    d.geo = { L, R, plotTop, plotBot, ph, pw, facetW, inner, slot, barW, yMax, ticks, legendRows };
    return out.join('');
  }

  /* ---------------- CSV ---------------- */
  function toCsv(d) {
    const rows = ['facet,category,' + d.segs.join(',') + ',total'];
    d.facets.forEach((f, fi) => {
      d.cats.forEach((c2, ci) => {
        const cell = d.grid[fi][ci];
        const mm = {};
        cell.items.forEach((it) => { mm[it.name] = it.v; });
        rows.push([f, c2].concat(d.segs.map((s) => (mm[s] == null ? '' : mm[s]))).concat([cell.empty ? '' : cell.total]).join(','));
      });
    });
    return rows.join('\n');
  }

  root.FCL = { parse, render, toCsv, DEFAULT_STYLE, PALETTES, niceMax };
})(typeof window !== 'undefined' ? window : globalThis);
