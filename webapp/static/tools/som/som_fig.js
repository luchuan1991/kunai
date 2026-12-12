/* SOM 的六个视图：训练进度、节点计数、邻居距离、层间距离、权重向量、热图
 *
 * 网格单元按 shape 画成六边形或矩形；颜色一律走同一个连续色板（左对齐竖直色标）。
 * 所有视图共用一套字号 / 字体 / 画布尺寸，切换视图不会跳版。
 */
(function (root) {
  'use strict';

  const FONT = {
    Arial: 'Arial, Helvetica, sans-serif',
    Times: "'Times New Roman', Times, serif",
    Georgia: 'Georgia, serif',
    SimHei: "SimHei, 'Microsoft YaHei', sans-serif",
    'Microsoft YaHei': "'Microsoft YaHei', 'PingFang SC', sans-serif",
  };

  const RAMPS = {
    ylorrd: ['#ffffcc', '#ffeda0', '#fed976', '#feb24c', '#fd8d3c', '#fc4e2a', '#e31a1c', '#b10026'],
    spectral: ['#3288bd', '#99d594', '#e6f598', '#ffffbf', '#fee08b', '#fc8d59', '#d53e4f'],
    viridis: ['#440154', '#414487', '#2a788e', '#22a884', '#7ad151', '#a8db34', '#d8e219', '#fde725'],
    blues: ['#f7fbff', '#deebf7', '#c6dbef', '#9ecae1', '#6baed6', '#4292c6', '#2171b5', '#08306b'],
  };

  const PIE_COLORS = ['#F8766D', '#00BA38', '#619CFF', '#C77CFF', '#F564E3', '#DE8C00',
    '#7CAE00', '#00BFC4', '#B79F00', '#F8766D'];

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }

  function hex2rgb(h) {
    const s = h.replace('#', '');
    return [parseInt(s.slice(0, 2), 16), parseInt(s.slice(2, 4), 16), parseInt(s.slice(4, 6), 16)];
  }

  function colorAt(stops, t) {
    const x = Math.max(0, Math.min(1, t)) * (stops.length - 1);
    const i = Math.min(stops.length - 2, Math.floor(x));
    const f = x - i;
    const a = hex2rgb(stops[i]), b = hex2rgb(stops[i + 1]);
    return 'rgb(' + Math.round(a[0] + (b[0] - a[0]) * f) + ','
      + Math.round(a[1] + (b[1] - a[1]) * f) + ','
      + Math.round(a[2] + (b[2] - a[2]) * f) + ')';
  }

  /* 小数位跟着步长走：步长 3.5 给 0 位、0.092 给 2 位，标签才不会一半科学计数法 */
  function decOf(step) {
    let d = 0;
    while (d < 4 && Math.abs(step * Math.pow(10, d) - Math.round(step * Math.pow(10, d))) > 1e-9) d++;
    return d;
  }

  function fmtAxis(v, dec) {
    const s = v.toFixed(dec);
    return s === '-0' || s === '-0.0' || s === '-0.00' ? s.replace('-', '') : s;
  }

  function niceTicks(lo, hi, want) {
    const span = Math.max(1e-12, hi - lo);
    const raw = span / Math.max(1, want);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const nz = raw / mag;
    const step = (nz <= 1 ? 1 : nz <= 2 ? 2 : nz <= 2.5 ? 2.5 : nz <= 5 ? 5 : 10) * mag;
    const y0 = Math.floor(lo / step + 1e-9) * step;
    const y1 = Math.ceil(hi / step - 1e-9) * step;
    const ticks = [];
    for (let v = y0; v <= y1 + step * 1e-9; v += step) ticks.push(Math.round(v / step) * step);
    return { lo: y0, hi: y1, step: step, ticks: ticks, dec: decOf(step) };
  }

  /* ---------- 网格几何 ---------- */
  function makeGeom(model, box) {
    const GW = model.GW, GH = model.GH;
    if (model.shape === 'hex') {
      const s = Math.min(box.w / (Math.sqrt(3) * (GW + 0.5)), box.h / (1.5 * (GH - 1) + 2));
      const hw = Math.sqrt(3) * s, hh = 2 * s;
      const totalW = hw * (GW + 0.5), totalH = 1.5 * s * (GH - 1) + hh;
      const ox = box.x + (box.w - totalW) / 2 + hw / 2;
      const oy = box.y + (box.h - totalH) / 2 + s;
      return {
        s: s, cw: hw, ch: hh,
        cx: (i, j) => ox + (i + 0.5 * (j & 1)) * hw,
        cy: (i, j) => oy + j * 1.5 * s,
        path: (i, j) => {
          const x = ox + (i + 0.5 * (j & 1)) * hw, y = oy + j * 1.5 * s, q = hw / 2;
          return 'M' + x + ' ' + (y - s) + 'L' + (x + q) + ' ' + (y - s / 2)
            + 'L' + (x + q) + ' ' + (y + s / 2) + 'L' + x + ' ' + (y + s)
            + 'L' + (x - q) + ' ' + (y + s / 2) + 'L' + (x - q) + ' ' + (y - s / 2) + 'Z';
        },
        rect: (i, j) => {
          const x = ox + (i + 0.5 * (j & 1)) * hw, y = oy + j * 1.5 * s;
          return { x: x - hw / 2, y: y - hh / 2, w: hw, h: hh };
        },
      };
    }
    const cw = Math.min(box.w / GW, box.h / GH);
    const ox = box.x + (box.w - cw * GW) / 2;
    const oy = box.y + (box.h - cw * GH) / 2;
    return {
      s: cw, cw: cw, ch: cw,
      cx: (i) => ox + (i + 0.5) * cw,
      cy: (i, j) => oy + (j + 0.5) * cw,
      path: (i, j) => {
        const x = ox + i * cw, y = oy + j * cw;
        return 'M' + x + ' ' + y + 'h' + cw + 'v' + cw + 'h' + -cw + 'Z';
      },
      rect: (i, j) => ({ x: ox + i * cw, y: oy + j * cw, w: cw, h: cw }),
    };
  }

  function base(st) {
    const S = st || {};
    const W = Math.max(360, S.width || 760);
    const H = Math.max(280, S.height || 560);
    const hasTitle = !!String(S.title || '').trim() && S.showTitle !== false;
    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="SOM">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="' + (S.bg || '#ffffff') + '"/>');
    const fam = FONT[S.font] || FONT.Arial;
    if (hasTitle) {
      out.push('<text x="' + (W / 2) + '" y="' + (S.titleSize || 14) + 12 + '" text-anchor="middle" font-family="'
        + fam + '" font-size="' + (S.titleSize || 14) + '" font-weight="600" fill="' + (S.ink || '#333') + '">'
        + esc(S.title) + '</text>');
    }
    return {
      W: W, H: H, fam: fam, out: out,
      ink: S.ink || '#333333',
      bg: S.bg || '#ffffff',
      tSize: S.tickSize || 10,
      aSize: S.axisSize || 11,
      padT: hasTitle ? (S.titleSize || 14) + 26 : 18,
      ramps: RAMPS,
    };
  }

  function colorbar(out, x, y, w, h, lo, hi, ramp, fam, tSize, ink, axisC) {
    const seg = 72;
    for (let k = 0; k < seg; k++) {
      const t = k / (seg - 1);
      out.push('<rect x="' + x + '" y="' + (y + h - (k + 1) * h / seg).toFixed(1) + '" width="' + w
        + '" height="' + (h / seg + 0.8).toFixed(1) + '" fill="' + colorAt(ramp, t) + '"/>');
    }
    out.push('<rect x="' + x + '" y="' + y + '" width="' + w + '" height="' + h
      + '" fill="none" stroke="' + (axisC || '#bbbbbb') + '" stroke-width="0.8"/>');
    /* 刻在整齐的数值上（0/5/10 而不是 3.5），标签也只有一位到两位小数 */
    const nt = niceTicks(lo, hi, 5);
    /* 刻度线画在整齐数值上；标签除整齐值外，两端一定标出真实的最小/最大值，
     * 否则「最大到底是多少」在图上看不出来 */
    const cand = [{ v: lo, always: true }];
    nt.ticks.forEach((v) => { if (v > lo + 1e-9 && v < hi - 1e-9) cand.push({ v: v }); });
    cand.push({ v: hi, always: true });
    cand.sort((a, b) => a.v - b.v);

    let lastY = 1e9;
    cand.forEach((c) => {
      const f = (c.v - lo) / (hi - lo);
      const yy = y + h - f * h;
      out.push('<line x1="' + (x + w) + '" y1="' + yy.toFixed(1) + '" x2="' + (x + w + 3)
        + '" y2="' + yy.toFixed(1) + '" stroke="' + (axisC || '#bbb') + '" stroke-width="1"/>');
      if (lastY - yy < 11 && !c.always) return;
      if (lastY - yy < 11 && c.always) return;
      lastY = yy;
      out.push('<text x="' + (x + w + 5) + '" y="' + (yy + tSize * 0.35).toFixed(1)
        + '" font-family="' + fam + '" font-size="' + tSize + '" fill="' + ink + '">'
        + fmtAxis(c.v, nt.dec) + '</text>');
    });
  }

  /* ====================== 1. 训练进度 ====================== */
  function progress(model, st) {
    const S = st || {};
    const b = base(S);
    const hist = model.hist;
    const padL = 78, padR = 22, padT = b.padT + 14, padB = 52;
    const pw = b.W - padL - padR, ph = b.H - padT - padB;

    let lo = Infinity, hi = -Infinity;
    hist.forEach((v) => { if (v < lo) lo = v; if (v > hi) hi = v; });
    if (!isFinite(lo)) { lo = 0; hi = 1; }
    const span = Math.max(1e-9, hi - lo);
    const yt = niceTicks(Math.max(0, lo - span * 0.12), hi + span * 0.12, 5);
    const y0 = yt.lo, y1 = yt.hi;

    const xOf = (k) => padL + (hist.length > 1 ? (k / (hist.length - 1)) * pw : pw / 2);
    const yOf = (v) => padT + ph - ((v - y0) / (y1 - y0)) * ph;

    b.out.push('<rect x="' + padL + '" y="' + padT + '" width="' + pw + '" height="' + ph
      + '" fill="none" stroke="#333333" stroke-width="0.8"/>');

    /* x 轴刻度 */
    const xTicks = [];
    const maxIt = hist.length;
    const rawStep = maxIt / 5;
    const mag = Math.pow(10, Math.floor(Math.log10(Math.max(1, rawStep))));
    const nz = rawStep / mag;
    const step = (nz <= 1 ? 1 : nz <= 2 ? 2 : nz <= 5 ? 5 : 10) * mag;
    for (let v = 0; v <= maxIt; v += step) xTicks.push(v);
    xTicks.forEach((v) => {
      const x = padL + (v / Math.max(1, maxIt - 1)) * pw;
      if (x > padL + pw + 0.5) return;
      b.out.push('<line x1="' + x.toFixed(1) + '" y1="' + (padT + ph) + '" x2="' + x.toFixed(1)
        + '" y2="' + (padT + ph + 4) + '" stroke="#333" stroke-width="0.8"/>');
      b.out.push('<text x="' + x.toFixed(1) + '" y="' + (padT + ph + 5 + b.tSize) + '" text-anchor="middle" font-family="'
        + b.fam + '" font-size="' + b.tSize + '" fill="' + b.ink + '">' + v + '</text>');
    });

    /* y 轴刻度：用整齐的步长，而不是把数据范围五等分 */
    yt.ticks.forEach((v) => {
      if (v < y0 - 1e-12 || v > y1 + 1e-12) return;
      const y = yOf(v);
      b.out.push('<line x1="' + (padL - 4) + '" y1="' + y.toFixed(1) + '" x2="' + padL + '" y2="' + y.toFixed(1)
        + '" stroke="#333" stroke-width="0.8"/>');
      b.out.push('<text x="' + (padL - 7) + '" y="' + (y + b.tSize * 0.35).toFixed(1) + '" text-anchor="end" font-family="'
        + b.fam + '" font-size="' + b.tSize + '" fill="' + b.ink + '">'
        + fmtAxis(v, yt.dec) + '</text>');
    });

    /* 折线 */
    let d = '';
    hist.forEach((v, k) => { d += (k ? 'L' : 'M') + xOf(k).toFixed(1) + ' ' + yOf(v).toFixed(1); });
    b.out.push('<path d="' + d + '" fill="none" stroke="' + (S.lineColor || '#4a4a4a') + '" stroke-width="'
      + (S.lineWidth || 1.2) + '" stroke-linejoin="round"/>');

    /* 轴标题 */
    b.out.push('<text x="' + (padL + pw / 2) + '" y="' + (b.H - 14) + '" text-anchor="middle" font-family="' + b.fam
      + '" font-size="' + b.aSize + '" fill="' + b.ink + '">' + esc(S.xlab || 'Iteration') + '</text>');
    const yx = 16, yy = padT + ph / 2;
    b.out.push('<text x="' + yx + '" y="' + yy + '" text-anchor="middle" transform="rotate(-90 ' + yx + ' ' + yy
      + ')" font-family="' + b.fam + '" font-size="' + b.aSize + '" fill="' + b.ink + '">'
      + esc(S.ylab || 'Mean distance to closest unit') + '</text>');

    b.out.push('</svg>');
    return b.out.join('');
  }

  /* ====================== 2/3/6. 网格热图 ====================== */
  function gridMap(model, values, st, opts) {
    const S = st || {};
    const O = opts || {};
    const b = base(S);
    const ramp = RAMPS[S.ramp] || RAMPS.ylorrd;

    let lo = O.lo, hi = O.hi;
    if (lo == null || hi == null) {
      const r = root.SOM.rangeOf(values);
      lo = r.lo; hi = r.hi;
    }
    if (!(hi > lo)) hi = lo + 1;

    const padL = 92, padR = 24, padT = b.padT, padB = 26;
    const box = { x: padL, y: padT, w: b.W - padL - padR, h: b.H - padT - padB };
    const g = makeGeom(model, box);
    const strokeC = S.cellStroke || '#ffffff';
    const strokeW = S.cellStrokeW == null ? 1 : S.cellStrokeW;

    for (let j = 0; j < model.GH; j++) {
      for (let i = 0; i < model.GW; i++) {
        const u = j * model.GW + i;
        const t = (values[u] - lo) / (hi - lo);
        b.out.push('<path d="' + g.path(i, j) + '" fill="' + colorAt(ramp, t) + '" stroke="' + strokeC
          + '" stroke-width="' + strokeW + '"/>');
      }
    }

    colorbar(b.out, 18, padT + 6, 15, Math.max(80, box.h - 12), lo, hi, ramp, b.fam, b.tSize, b.ink, '#999');

    b.out.push('</svg>');
    return b.out.join('');
  }

  /* ====================== 4. 层间距离（各层小多图） ====================== */
  function layers(model, cols, st) {
    const S = st || {};
    const b = base(S);
    const ramp = RAMPS[S.ramp] || RAMPS.ylorrd;
    const p = Math.min(cols.length, 12);

    /* 每层的邻居距离，共用一条色标便于横向比较 */
    const mats = [];
    let lo = Infinity, hi = -Infinity;
    for (let c = 0; c < p; c++) {
      const m = root.SOM.layerU(model, c);
      mats.push(m);
      for (let u = 0; u < m.length; u++) {
        if (m[u] < lo) lo = m[u];
        if (m[u] > hi) hi = m[u];
      }
    }
    if (!(hi > lo)) hi = lo + 1;

    const padL = 92, padR = 24, padT = b.padT, padB = 26;
    const ncol = Math.ceil(Math.sqrt(p * 1.35));
    const nrow = Math.ceil(p / ncol);
    const gapX = 14, gapY = 24;
    const areaW = b.W - padL - padR;
    const areaH = b.H - padT - padB;
    const cellW = (areaW - gapX * (ncol - 1)) / ncol;
    const cellH = (areaH - gapY * (nrow - 1)) / nrow;

    const strokeC = S.cellStroke || '#ffffff';
    const strokeW = S.cellStrokeW == null ? 0.7 : S.cellStrokeW;

    for (let c = 0; c < p; c++) {
      const ci = c % ncol, ri = Math.floor(c / ncol);
      const x = padL + ci * (cellW + gapX);
      const y = padT + ri * (cellH + gapY);
      const capH = Math.max(12, b.tSize + 5);
      b.out.push('<text x="' + (x + cellW / 2).toFixed(1) + '" y="' + (y + b.tSize) + '" text-anchor="middle" '
        + 'font-family="' + b.fam + '" font-size="' + b.tSize + '" fill="' + b.ink + '">'
        + esc(cols[c]) + '</text>');
      /* 盒子高度就给到网格实际高度，makeGeom 居中时等于顶部对齐，
       * 否则小图会被垂直居中，和上方的层名之间空出一块 */
      const availH = cellH - capH;
      const unit = model.shape === 'hex'
        ? Math.min(cellW / (Math.sqrt(3) * (model.GW + 0.5)), availH / (1.5 * (model.GH - 1) + 2))
        : Math.min(cellW / model.GW, availH / model.GH);
      const gridH = model.shape === 'hex' ? (1.5 * unit * (model.GH - 1) + 2 * unit) : unit * model.GH;
      const box = { x: x, y: y + capH, w: cellW, h: gridH };
      const g = makeGeom(model, box);
      for (let j = 0; j < model.GH; j++) {
        for (let i = 0; i < model.GW; i++) {
          const u = j * model.GW + i;
          const t = (mats[c][u] - lo) / (hi - lo);
          b.out.push('<path d="' + g.path(i, j) + '" fill="' + colorAt(ramp, t) + '" stroke="' + strokeC
            + '" stroke-width="' + strokeW + '"/>');
        }
      }
    }

    colorbar(b.out, 18, padT + 6, 15, Math.max(80, areaH * 0.55), lo, hi, ramp, b.fam, b.tSize, b.ink, '#999');

    b.out.push('</svg>');
    return b.out.join('');
  }

  /* ====================== 5. 权重向量（饼图） ====================== */
  function pies(model, counts, st) {
    const S = st || {};
    const b = base(S);
    const padL = 20;
    const padR = 132;
    const padT = b.padT, padB = 24;
    const box = { x: padL, y: padT, w: b.W - padL - padR, h: b.H - padT - padB };
    const g = makeGeom(model, box);
    const p = model.p;
    const colors = (S.pieColors && S.pieColors.length) ? S.pieColors : PIE_COLORS;
    const maxR = g.s * 0.40;

    let maxCnt = 1;
    for (let u = 0; u < counts.length; u++) if (counts[u] > maxCnt) maxCnt = counts[u];

    for (let j = 0; j < model.GH; j++) {
      for (let i = 0; i < model.GW; i++) {
        const u = j * model.GW + i;
        const cx = g.cx(i, j), cy = g.cy(i, j);
        const cnt = counts[u];
        /* 半径编码落在该节点的样本数：空节点只留一个小点 */
        const r = cnt > 0 ? maxR * (0.42 + 0.58 * Math.sqrt(cnt / maxCnt)) : Math.max(1.2, maxR * 0.1);

        b.out.push('<circle cx="' + cx.toFixed(1) + '" cy="' + cy.toFixed(1) + '" r="' + r.toFixed(1)
          + '" fill="' + (S.bg || '#fff') + '" stroke="#333333" stroke-width="0.7"/>');
        if (cnt <= 0) continue;

        /* 权重经 softmax 折算成占比：六个方向的相对强弱 */
        const off = u * p;
        let mx = -Infinity;
        for (let k = 0; k < p; k++) if (model.W[off + k] > mx) mx = model.W[off + k];
        const ex = [];
        let sum = 0;
        for (let k = 0; k < p; k++) { const e = Math.exp(model.W[off + k] - mx); ex.push(e); sum += e; }

        let ang = -Math.PI / 2;
        for (let k = 0; k < p; k++) {
          const frac = ex[k] / sum;
          const a2 = ang + frac * Math.PI * 2;
          if (frac > 0.001) {
            const x1 = cx + r * Math.cos(ang), y1 = cy + r * Math.sin(ang);
            const x2 = cx + r * Math.cos(a2), y2 = cy + r * Math.sin(a2);
            const large = (a2 - ang) > Math.PI ? 1 : 0;
            b.out.push('<path d="M' + cx.toFixed(1) + ' ' + cy.toFixed(1) + 'L' + x1.toFixed(1) + ' '
              + y1.toFixed(1) + 'A' + r.toFixed(1) + ' ' + r.toFixed(1) + ' 0 ' + large + ' 1 '
              + x2.toFixed(1) + ' ' + y2.toFixed(1) + 'Z" fill="' + colors[k % colors.length]
              + '" stroke="none"/>');
          }
          ang = a2;
        }
      }
    }

    /* 图例 */
    const lx = b.W - padR + 18;
    let ly = padT + 8;
    for (let k = 0; k < p; k++) {
      b.out.push('<rect x="' + lx + '" y="' + ly + '" width="11" height="11" fill="' + colors[k % colors.length]
        + '"/>');
      b.out.push('<text x="' + (lx + 16) + '" y="' + (ly + 9.5) + '" font-family="' + b.fam + '" font-size="'
        + b.tSize + '" fill="' + b.ink + '">' + esc((S.pieLabels && S.pieLabels[k]) || 'group' + (k + 1)) + '</text>');
      ly += 17;
    }

    b.out.push('</svg>');
    return b.out.join('');
  }

  root.SOMFIG = { progress: progress, gridMap: gridMap, layers: layers, pies: pies, RAMPS: RAMPS, PIE_COLORS: PIE_COLORS };
})(window);
