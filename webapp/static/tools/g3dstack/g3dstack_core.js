/* 3D 分组堆叠柱状图（3D grouped stacked bars，斜投影）
 *
 * 数据：第 1 列 ID、第 2 列 group、其余每列一个段（A…E）。
 *
 * 摆法：**group 在横轴**，同一 group 下的多个 ID 沿**深度方向**依次排开，
 *      每根柱由若干段叠成。所以「组间差异」看横轴、「组内个体差异」看前后排。
 *
 * 投影：斜投影（oblique），深度向量 (dx, dy) 固定，不随方位角旋转 ——
 *   这样 x 轴刻度永远是水平的，读者不用先在脑子里转一遍坐标系。
 *   代价是深度方向不保真：前后排的同一高度看起来有位移，**别拿斜向距离当数值**。
 *
 * 绘制顺序：从最远一排（zi 最大）往最近一排画，近排自然盖住远排。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    original: { name: '原图五色', colors: ['#4A7EBB', '#E8A33D', '#7FB069', '#C9707A', '#8E7CC3', '#4DB6AC', '#B08968'] },
    nature: { name: 'Nature 亮色', colors: ['#3C6E9F', '#E07B39', '#5AA469', '#B5546A', '#7E6BAA', '#2F9E9E', '#C9A227'] },
    warm: { name: '暖色系', colors: ['#D1603D', '#E8A33D', '#C9A227', '#A65A3A', '#8C5E58', '#B98B73', '#D9A05B'] },
    cool: { name: '冷色系', colors: ['#2E5E8C', '#4C8FBD', '#6FB3B8', '#8FC0A9', '#A8C5DA', '#5C7A99', '#7FA8C9'] },
    gray: { name: '灰阶', colors: ['#3A3F4B', '#5A616B', '#7A818C', '#9AA1AC', '#B7BCC5', '#D2D6DC', '#E4E7EB'] },
  };

  const DEFAULT_STYLE = {
    width: 880, height: 560,
    palette: 'original',
    colors: null,
    /* 柱与投影 */
    barRatio: 0.46,        /* 柱宽 / 槽位宽 */
    depthX: 26,            /* 每前进一排，向右偏多少 px */
    depthY: 15,            /* 每前进一排，向上抬多少 px（负值向下） */
    whiteEdge: 1.2,
    topShade: 1.18,        /* 顶面提亮系数 */
    sideShade: 0.82,       /* 侧面压暗系数 */
    /* 轴 */
    yTicks: 5,
    axisSize: 9,
    axisColor: '#2B2F45',
    gridColor: '#EDF0F5',
    showGrid: true,
    floorOn: true,         /* 画一块浅色"地板"托住柱子 */
    floorColor: '#F7F9FC',
    /* 标签 */
    xLabelSize: 10,
    zLabelSize: 9,
    showTotal: true,
    totalSize: 8,
    /* 图例 */
    showLegend: true,
    legendSize: 9,
    /* 标题 */
    titleText: '',
    titleSize: 14,
    titleColor: '#1F2430',
    yTitle: '',
    zTitle: '',
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  const n2 = (v) => Math.round(v * 100) / 100;
  const isNum = (v) => v !== '' && v != null && isFinite(+v);

  /* 颜色明暗：用于顶面/侧面 */
  function shade(hex, k) {
    const h = String(hex).replace('#', '');
    const n = h.length === 3 ? h[0] + h[0] + h[1] + h[1] + h[2] + h[2] : h;
    const rgb = [parseInt(n.slice(0, 2), 16), parseInt(n.slice(2, 4), 16), parseInt(n.slice(4, 6), 16)];
    return '#' + rgb.map((c) => {
      const v = Math.max(0, Math.min(255, Math.round(k >= 1 ? c + (255 - c) * (k - 1) : c * k)));
      return ('0' + v.toString(16)).slice(-2);
    }).join('').toUpperCase();
  }

  /* ---------------- 解析 ---------------- */
  function parse(rows) {
    if (!rows || rows.length < 2) throw new Error('至少要有表头 + 一行数据');
    const head = (rows[0] || []).map((v) => String(v == null ? '' : v).trim());
    if (head.length < 3) throw new Error('至少要三列：ID / group / 一个段');

    const segs = [];
    for (let c = 2; c < head.length; c++) {
      if (!head[c]) continue;
      let hit = 0, miss = 0;
      for (let r = 1; r < rows.length; r++) {
        const v = (rows[r] || [])[c];
        if (v === '' || v == null) continue;
        if (isNum(v)) hit++; else miss++;
      }
      if (hit > 0 && hit >= miss) segs.push({ name: head[c], col: c });
    }
    if (!segs.length) throw new Error('没认出数值列：第 3 列起至少要有一列是数字');

    const groups = [];        /* 横轴：group */
    const idsByGroup = {};    /* group → [ID…]（深度方向顺序） */
    const cellMap = {};       /* group||id → {seg: v} */
    let skipped = 0;

    for (let r = 1; r < rows.length; r++) {
      const row = rows[r] || [];
      const id = String(row[0] == null ? '' : row[0]).trim();
      const g = String(row[1] == null ? '' : row[1]).trim();
      if (!id || !g) { skipped++; continue; }
      const vals = segs.map((s) => row[s.col]);
      /* 整行没有正数（空、0、负）就没柱子可画，直接跳过并报数 */
      if (vals.every((v) => v === '' || v == null || !isNum(v) || +v <= 0)) { skipped++; continue; }
      if (groups.indexOf(g) < 0) { groups.push(g); idsByGroup[g] = []; }
      if (idsByGroup[g].indexOf(id) < 0) idsByGroup[g].push(id);
      const key = g + '\u0001' + id;
      if (!cellMap[key]) cellMap[key] = {};
      segs.forEach((s, i) => {
        const v = vals[i];
        if (v === '' || v == null || !isNum(v)) return;
        cellMap[key][s.name] = (cellMap[key][s.name] || 0) + +v;
      });
    }
    if (!groups.length) throw new Error('没读到有效行：前两列要填 ID 与 group');

    const layers = Math.max.apply(null, groups.map((g) => idsByGroup[g].length));
    const cells = [];         /* { g, id, zi, items, total } */
    let maxTotal = 0, nBars = 0;
    groups.forEach((g) => {
      idsByGroup[g].forEach((id, zi) => {
        const rec = cellMap[g + '\u0001' + id] || {};
        const items = segs.map((s) => ({ name: s.name, v: rec[s.name] || 0 })).filter((it) => it.v > 0);
        const total = items.reduce((a, it) => a + it.v, 0);
        if (!items.length) return;
        maxTotal = Math.max(maxTotal, total);
        nBars++;
        cells.push({ g, id, zi, items, total });
      });
    });
    if (!cells.length) throw new Error('所有格子都是空或 0，没有可画的柱');

    return {
      segs: segs.map((s) => s.name), groups, idsByGroup, cells,
      nGroups: groups.length, layers, nBars, maxTotal, skipped,
      nSegs: segs.length,
    };
  }

  /* 先按目标格数选一个「整档」，再把轴顶拉到档位的整数倍：
   * 2993 的数据配 5000 的轴会留下 40% 的空白，配 3600（600 一格）才贴合。
   */
  function niceAxis(maxV, targetTicks) {
    if (!(maxV > 0)) return { yMax: 1, step: 1, ticks: 1 };
    const t = Math.max(2, targetTicks || 6);
    const raw = maxV / t;
    const mag = Math.pow(10, Math.floor(Math.log(raw) / Math.LN10));
    const list = [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10];
    const norm = raw / mag;
    let step = list[list.length - 1] * mag;
    for (let i = 0; i < list.length; i++) {
      if (norm <= list[i] + 1e-9) { step = list[i] * mag; break; }
    }
    const ticks = Math.max(1, Math.ceil((maxV * 1.02) / step));
    return { yMax: step * ticks, step, ticks };
  }

  /* ---------------- 出图 ---------------- */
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

    /* 图例（底部） */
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

    const yAxis = niceAxis(d.maxTotal, Math.max(2, +st.yTicks || 6));
    const yMax = yAxis.yMax;
    /* 深度偏移跟着柱宽走：偏移 < 半个柱宽时后排会被前排完全挡住 */
    const dxBase = +st.depthX || 0;
    const dyBase = +st.depthY || 0;
    const yTitleW = st.yTitle ? (+st.axisSize + 10) : 0;
    const labW = Math.max(24, String(n2(yMax)).length * (+st.axisSize) * 0.62);
    /* 深度方向要往右上抬，所以左边距还要留出 layers*dx 的余地 */
    const depthShift = Math.max(0, d.layers - 1);
    const zLabelW = Math.min(130, Math.max.apply(null, d.groups.map((g) => Math.max.apply(null,
      d.idsByGroup[g].map((s2) => String(s2).length)))) * (+st.zLabelSize) * 0.62 + 14);
    /* 先按「无深度偏移」估一个柱宽，再用它定偏移量：偏移小于 0.6 个柱宽时后排会被遮掉一半 */
    const slotGuess = Math.max(40, (W - 180) / Math.max(1, d.nGroups));
    const barGuess = Math.max(6, Math.min(64, slotGuess * Math.max(0.2, Math.min(0.8, +st.barRatio || 0.46))));
    const dx = Math.max(18, Math.min(72, Math.max(dxBase, barGuess * 0.88)));
    const dy = Math.max(8, dyBase * (dx / Math.max(1, dxBase)));
    const L = 12 + yTitleW + labW;
    const R = 16 + depthShift * dx + zLabelW;
    const B = (+st.axisSize) + 10 + legendH + (+st.zLabelSize) * 2;
    const plotTop = top + 16;
    const plotBot = H - B;
    const ph = Math.max(40, plotBot - plotTop);
    const pw = Math.max(80, W - L - R);

    /* 槽位：横轴 group 数 */
    const slot = pw / Math.max(1, d.nGroups);
    const barW = Math.max(6, Math.min(64, slot * Math.max(0.2, Math.min(0.8, +st.barRatio || 0.46))));
    const Y = (v) => plotBot - (v / yMax) * ph;

    /* 地板：把每排的基线连成一块浅色平行四边形 */
    if (st.floorOn) {
      const fx0 = L - 6;
      const fx1 = L + pw + 2;
      const by0 = plotBot + 2;
      out.push('<polygon points="' + [fx0, by0, fx1, by0,
        fx1 + depthShift * dx, by0 - depthShift * dy,
        fx0 + depthShift * dx, by0 - depthShift * dy].map((v, i) => n2(v)).join(' ')
        + '" fill="' + st.floorColor + '"/>');
    }

    /* 网格：只画在前排（zi=0）平面上，避免多层线互相干扰 */
    const ticks = Math.max(1, yAxis.ticks);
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
    /* 纵轴 */
    out.push('<line x1="' + n2(L) + '" y1="' + n2(plotTop) + '" x2="' + n2(L) + '" y2="' + n2(plotBot + 2)
      + '" stroke="' + st.axisColor + '" stroke-width="1.2"/>');
    if (st.yTitle) {
      const ty = plotTop + ph / 2;
      out.push('<text x="10" y="' + n2(ty) + '" font-size="' + st.axisSize + '" fill="' + st.axisColor
        + '" text-anchor="middle" transform="rotate(-90 10 ' + n2(ty) + ')">' + esc(st.yTitle) + '</text>');
    }

    /* 横轴（前排基线） */
    out.push('<line x1="' + n2(L) + '" y1="' + n2(plotBot) + '" x2="' + n2(L + pw)
      + '" y2="' + n2(plotBot) + '" stroke="' + st.axisColor + '" stroke-width="1.2"/>');

    /* 柱：从远排画到近排 */
    const byZi = {};
    d.cells.forEach((c) => {
      if (!byZi[c.zi]) byZi[c.zi] = [];
      byZi[c.zi].push(c);
    });
    const order = Object.keys(byZi).map(Number).sort((a, b) => b - a);
    const totalLabels = [];

    order.forEach((zi) => {
      const ox = zi * dx;
      const oy = zi * dy;
      byZi[zi].forEach((cell) => {
        const gi = d.groups.indexOf(cell.g);
        const cx = L + slot * (gi + 0.5) + ox;
        const baseY = plotBot - oy;
        let acc = 0;
        cell.items.forEach((it, k) => {
          const si = d.segs.indexOf(it.name);
          const col = colorOf(si);
          const h = (it.v / yMax) * ph;
          const y0 = baseY - (acc / yMax) * ph;
          const y1 = y0 - h;
          acc += it.v;
          const x0 = cx - barW / 2;
          /* 正面 */
          out.push('<rect x="' + n2(x0) + '" y="' + n2(y1) + '" width="' + n2(barW) + '" height="' + n2(h)
            + '" fill="' + col + '"'
            + (+st.whiteEdge > 0 ? ' stroke="#FFFFFF" stroke-width="' + (+st.whiteEdge) + '"' : '')
            + '><title>' + esc(cell.g) + ' · ' + esc(cell.id) + ' · ' + esc(it.name) + '：' + it.v
            + '（占该柱 ' + (it.v / cell.total * 100).toFixed(1) + '%）</title></rect>');
          /* 右侧面 */
          out.push('<polygon points="' + [x0 + barW, y1, x0 + barW + dx, y1 - dy, x0 + barW + dx, y1 - dy + h,
            x0 + barW, y1 + h].map((v) => n2(v)).join(' ')
            + '" fill="' + shade(col, +st.sideShade) + '"/>');
          /* 顶面：只有最上面那一段画 */
          if (k === cell.items.length - 1) {
            out.push('<polygon points="' + [x0, y1, x0 + barW, y1, x0 + barW + dx, y1 - dy, x0 + dx, y1 - dy]
              .map((v) => n2(v)).join(' ') + '" fill="' + shade(col, +st.topShade) + '"/>');
          }
        });
        /* 合计留到第二遍再画，免得被近排柱身盖住 */
        if (st.showTotal) {
          const topY = baseY - (cell.total / yMax) * ph;
          totalLabels.push('<text x="' + n2(cx + dx / 2) + '" y="' + n2(topY - dy - 3) + '" font-size="'
            + st.totalSize + '" fill="#6B7280" text-anchor="middle" stroke="#FFFFFF" stroke-width="2.4"'
            + ' paint-order="stroke">' + Math.round(cell.total) + '</text>');
        }
      });
    });

    totalLabels.forEach((t) => out.push(t));

    /* 横轴标签（group） */
    d.groups.forEach((g, gi) => {
      out.push('<text x="' + n2(L + slot * (gi + 0.5)) + '" y="' + n2(plotBot + (+st.axisSize) + 7)
        + '" font-size="' + st.xLabelSize + '" fill="' + st.axisColor + '" text-anchor="middle">'
        + esc(g) + '</text>');
    });

    /* 深度轴：在绘图区右外侧按层标 ID（每层一个），短横线指回该层的基线 */
    /* 深度轴：同一层的多个 ID 在图上共用一条基线，逐个标会叠在一起，
     * 所以改成图上方的「排号说明」：①②… 每排一行，列出这一排有哪些 ID。
     */
    const layerIds = [];
    for (let zi = 0; zi < d.layers; zi++) {
      const ids = [];
      d.groups.forEach((g) => { if (d.idsByGroup[g][zi]) ids.push(d.idsByGroup[g][zi]); });
      layerIds.push(ids);
    }
    const keyX = W - 10;
    const keyY0 = top + (+st.zLabelSize);
    layerIds.forEach((ids, zi) => {
      if (!ids.length) return;
      const label = (zi === 0 ? '近 ' : (zi === d.layers - 1 ? '远 ' : '')) + ids.join(' · ');
      out.push('<text x="' + n2(keyX) + '" y="' + n2(keyY0 + zi * ((+st.zLabelSize) + 4))
        + '" font-size="' + st.zLabelSize + '" fill="#8B94A5" text-anchor="end" stroke="#FFFFFF"'
        + ' stroke-width="2.2" paint-order="stroke">' + esc(label) + '</text>');
    });

    if (st.zTitle) {
      out.push('<text x="' + n2(W - 8) + '" y="' + n2(plotBot + (+st.axisSize) + 7) + '" font-size="' + st.axisSize
        + '" fill="#8B94A5" text-anchor="end">' + esc(st.zTitle) + '</text>');
    }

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
      const y0 = plotBot + (+st.axisSize) + (+st.zLabelSize) + 18;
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
    d.geo = { L, R, plotTop, plotBot, ph, pw, slot, barW, dx, dy, yMax, ticks, legendRows };
    return out.join('');
  }

  /* ---------------- CSV ---------------- */
  function toCsv(d) {
    const rows = ['group,id,' + d.segs.join(',') + ',total'];
    d.cells.forEach((c) => {
      const map = {};
      c.items.forEach((it) => { map[it.name] = it.v; });
      rows.push([c.g, c.id].concat(d.segs.map((s) => (map[s] == null ? 0 : map[s]))).concat([c.total]).join(','));
    });
    return rows.join('\n');
  }

  root.B3G = { parse, render, toCsv, DEFAULT_STYLE, PALETTES, shade };
})(typeof window !== 'undefined' ? window : globalThis);
