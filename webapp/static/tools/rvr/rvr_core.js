/* 折纸河流图（origami river / streamgraph）
 *
 * 数据：第 1 列时间点（day01…），其余每列一个分类（A1…A10）。
 *
 * 两种叠法：
 *   stack  —— 基线在 0，向上堆（普通堆叠面积，适合读数）；
 *   stream —— 基线取各时间点合计的中点，上下对称铺开（河流观感，适合看此消彼长）。
 *
 * 两种笔触：
 *   fold   —— 段与段之间**直线相连**，折角分明，这就是"折纸"的来历；
 *   smooth —— 单调三次插值，柔化成河流。默认 fold，因为离散时间点画曲线会假装有连续观测。
 *
 * 折角处默认画一条细白竖线（折痕），让每段转折看得见；关掉就是纯色带。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    original: { name: '原图十色', colors: ['#5B8FC9', '#E8A33D', '#7FB069', '#C9707A', '#8E7CC3', '#4DB6AC',
      '#B08968', '#9FA8DA', '#C9A227', '#7A8B99'] },
    nature: { name: 'Nature 亮色', colors: ['#3C6E9F', '#E07B39', '#5AA469', '#B5546A', '#7E6BAA', '#2F9E9E',
      '#C9A227', '#6B8E9F', '#A0834A', '#8F7E9E'] },
    warm: { name: '暖色系', colors: ['#D1603D', '#E8A33D', '#C9A227', '#A65A3A', '#8C5E58', '#B98B73',
      '#D9A05B', '#C1744E', '#E5B769', '#8E5B3D'] },
    cool: { name: '冷色系', colors: ['#2E5E8C', '#4C8FBD', '#6FB3B8', '#8FC0A9', '#A8C5DA', '#5C7A99',
      '#7FA8C9', '#9BB8C9', '#6A8FA8', '#B7D3E0'] },
    gray: { name: '灰阶', colors: ['#2F343D', '#4B525E', '#6B7280', '#878E99', '#9AA1AC', '#B3B9C2',
      '#C7CCD3', '#D6DAE0', '#E3E6EA', '#8A8F99'] },
  };

  const DEFAULT_STYLE = {
    width: 900, height: 520,
    palette: 'original',
    colors: null,
    mode: 'stream',        /* stack | stream */
    curve: 'fold',         /* fold（直线折角）| smooth（单调三次） */
    bandGap: 0.8,          /* 色带之间的白边（px） */
    crease: true,          /* 折痕竖线 */
    creaseColor: '#FFFFFF',
    creaseWidth: 1,
    edge: true,            /* 色带描边 */
    edgeColor: '#FFFFFF',
    edgeWidth: 0.8,
    /* 轴 */
    showX: true,
    showY: true,
    yTicks: 4,
    axisSize: 9,
    axisColor: '#2B2F45',
    gridColor: '#EDF0F5',
    showGrid: true,
    yTitle: '',
    xTitle: '',
    xLabelSize: 9,
    /* 文字 */
    titleText: '',
    titleSize: 14,
    titleColor: '#1F2430',
    /* 图例 */
    showLegend: true,
    legendPos: 'right',    /* right | bottom | none */
    legendSize: 9,
    /* 标记某列的值（可选：在色带中间写数值） */
    showValue: false,
    valueSize: 7,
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
    if (!rows || rows.length < 2) throw new Error('至少要有表头 + 一行数据');
    const head = (rows[0] || []).map((v) => String(v == null ? '' : v).trim());
    if (head.length < 2) throw new Error('至少要两列：时间点 + 一个分类');

    const cats = [];
    for (let c = 1; c < head.length; c++) {
      if (!head[c]) continue;
      let hit = 0, miss = 0;
      for (let r = 1; r < rows.length; r++) {
        const v = (rows[r] || [])[c];
        if (v === '' || v == null) continue;
        if (isNum(v)) hit++; else miss++;
      }
      if (hit > 0 && hit >= miss) cats.push({ name: head[c], col: c });
    }
    if (!cats.length) throw new Error('没认出数值列：第 2 列起至少要有一列是数字');

    const xs = [];
    const series = cats.map(() => []);
    let skipped = 0;
    for (let r = 1; r < rows.length; r++) {
      const row = rows[r] || [];
      const name = String(row[0] == null ? '' : row[0]).trim();
      if (!name) { skipped++; continue; }
      const vals = cats.map((c) => row[c.col]);
      if (vals.every((v) => v === '' || v == null || !isNum(v))) { skipped++; continue; }
      xs.push(name);
      vals.forEach((v, i) => {
        series[i].push(v === '' || v == null || !isNum(v) || +v < 0 ? 0 : +v);
      });
    }
    if (!xs.length) throw new Error('没读到有效行：第 1 列要填时间点，其余列填数值');

    /* 每列合计、总合计 */
    const totals = xs.map((_, xi) => series.reduce((a, s) => a + s[xi], 0));
    let maxTotal = 0;
    totals.forEach((t) => { if (t > maxTotal) maxTotal = t; });
    const colTotals = cats.map((_, i) => series[i].reduce((a, v) => a + v, 0));

    return {
      xs, cats: cats.map((c) => c.name), series, totals, colTotals,
      nX: xs.length, nCats: cats.length, maxTotal, skipped,
      grand: colTotals.reduce((a, v) => a + v, 0),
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

  /* 单调三次插值（Fritsch–Carlson），保证不越过数据点、不出负值 */
  function monoSpline(xs, ys) {
    const n = xs.length;
    if (n < 3) return null;
    const dx = [], dy = [], m = [];
    for (let i = 0; i < n - 1; i++) {
      dx.push(xs[i + 1] - xs[i]);
      dy.push(ys[i + 1] - ys[i]);
      m.push(dy[i] / dx[i]);
    }
    const t = [m[0]];
    for (let i = 1; i < n - 1; i++) {
      if (m[i - 1] * m[i] <= 0) t.push(0);
      else {
        const w1 = 2 * dx[i] + dx[i - 1];
        const w2 = dx[i] + 2 * dx[i - 1];
        t.push((w1 + w2) / (w1 / m[i - 1] + w2 / m[i]));
      }
    }
    t.push(m[n - 2]);
    return (seg, u) => {
      const h = dx[seg];
      const h00 = 2 * u * u * u - 3 * u * u + 1;
      const h10 = u * u * u - 2 * u * u + u;
      const h01 = -2 * u * u * u + 3 * u * u;
      const h11 = u * u * u - u * u;
      return h00 * ys[seg] + h10 * h * t[seg] + h01 * ys[seg + 1] + h11 * h * t[seg + 1];
    };
  }

  /* ---------------- 出图 ---------------- */
  function render(d, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(480, +st.width || DEFAULT_STYLE.width);
    const H = Math.max(320, +st.height || DEFAULT_STYLE.height);
    const pal = PALETTES[st.palette] || PALETTES.original;
    const colorOf = (i) => (Array.isArray(st.colors) && st.colors[i]) || pal.colors[i % pal.colors.length];
    const stream = st.mode !== 'stack';

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial, Helvetica, \'Microsoft YaHei\', sans-serif">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');

    if (!d || !d.nX) {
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
    const legendOn = st.showLegend && st.legendPos !== 'none';
    let legendW = 0, legendH = 0, legendRows = 0;
    if (legendOn && st.legendPos === 'right') {
      const longest = Math.max.apply(null, d.cats.map((c) => String(c).length));
      legendW = Math.max(52, Math.min(170, 24 + longest * (+st.legendSize) * 0.62));
      legendRows = d.nCats;
    }
    if (legendOn && st.legendPos === 'bottom') {
      const ls = +st.legendSize;
      const unit = (s) => String(s).length * ls * 0.6 + ls + 14;
      const avail = W - 30;
      const total = d.cats.reduce((a, s) => a + unit(s), 0);
      let cols = d.nCats;
      while (cols > 1 && (total / cols) * Math.ceil(d.nCats / cols) > avail) cols--;
      cols = Math.max(1, cols);
      legendRows = Math.ceil(d.nCats / cols);
      legendH = legendRows * (ls + 5) + 8;
    }

    const yTitleW = st.yTitle ? (+st.axisSize + 10) : 0;
    const yMax = niceMax(d.maxTotal * 1.02, Math.max(2, +st.yTicks || 4));
    const labW = st.showY ? Math.max(26, String(n2(yMax)).length * (+st.axisSize) * 0.62) : 6;
    const L = 12 + yTitleW + labW;
    const R = 16 + legendW;
    const B = (st.showX ? (+st.axisSize) + 10 : 8) + (st.xTitle ? 16 : 0) + legendH;
    const plotTop = top + 8;
    const plotBot = H - B;
    const ph = Math.max(40, plotBot - plotTop);
    const pw = Math.max(60, W - L - R);

    /* 时间点 → x；两侧各留半格，避免首末点贴在轴上 */
    /* 每个时间点占半格边距，首末点不贴轴 */
    const stepX = pw / Math.max(1, d.nX);
    const X = (i) => L + stepX * (i + 0.5);

    /* 纵向基准：stack 从 0 起；stream 以合计中点为中心上下铺 */
    const half = ph / 2;
    const baseMid = plotTop + half;
    const scale = stream ? ph / (d.maxTotal || 1) : ph / yMax;
    const Y = (v, mid) => (stream ? mid - v * scale : plotBot - v * scale);

    /* ---- 各时间点的累计边界 ---- */
    /* cum[xi][k] = 前 k 个分类之和（k = 0…nCats） */
    const cum = d.totals.map((_, xi) => {
      const arr = [0];
      d.cats.forEach((_, ci) => { arr.push(arr[arr.length - 1] + d.series[ci][xi]); });
      return arr;
    });
    /* stream：每个时间点的起点 = -(total/2)，让带状图居中 */
    const startOf = (xi) => (stream ? -d.totals[xi] / 2 : 0);

    /* 采样点：fold 只在时间点取点；smooth 每段插 12 个 */
    const NSEG = st.curve === 'smooth' ? 12 : 1;
    const samples = [];      /* [{x, xi, u}] */
    for (let xi = 0; xi < d.nX - 1; xi++) {
      for (let k = 0; k < NSEG; k++) samples.push({ xi, u: k / NSEG });
    }
    samples.push({ xi: d.nX - 1, u: 1 });

    /* 每个分类画一条带 */
    d.cats.forEach((cat, ci) => {
      const upper = [];
      const lower = [];
      d.xs.forEach((_, xi) => {
        const s0 = startOf(xi) + cum[xi][ci];
        const s1 = startOf(xi) + cum[xi][ci + 1];
        upper.push(stream ? baseMid - s1 * scale : Y(s1, baseMid));
        lower.push(stream ? baseMid - s0 * scale : Y(s0, baseMid));
      });

      /* 折纸模式：直接连折线；平滑模式：上下边界各做单调插值 */
      let upPts = [], loPts = [];
      if (st.curve === 'smooth' && d.nX >= 3) {
        const xsPix = d.xs.map((_, i) => X(i));
        const fu = monoSpline(xsPix, upper);
        const fl = monoSpline(xsPix, lower);
        samples.forEach((s) => {
          if (s.xi >= d.nX - 1) { upPts.push([X(s.xi), upper[s.xi]]); loPts.push([X(s.xi), lower[s.xi]]); return; }
          const x0 = xsPix[s.xi];
          const dxs = xsPix[s.xi + 1] - x0;
          upPts.push([x0 + dxs * s.u, fu(s.xi, s.u)]);
          loPts.push([x0 + dxs * s.u, fl(s.xi, s.u)]);
        });
      } else {
        d.xs.forEach((_, i) => { upPts.push([X(i), upper[i]]); loPts.push([X(i), lower[i]]); });
      }

      const pts = upPts.concat(loPts.slice().reverse());
      out.push('<polygon points="' + pts.map((p) => n2(p[0]) + ',' + n2(p[1])).join(' ') + '" fill="'
        + colorOf(ci)
        + (st.edge ? '" stroke="' + st.edgeColor + '" stroke-width="' + (+st.edgeWidth) : '')
        + '"><title>' + esc(cat) + '：合计 ' + d.colTotals[ci] + '</title></polygon>');

      /* 折痕：每个时间点一条细白竖线，贯穿该带的上下边界 */
      if (st.crease && st.curve === 'fold') {
        d.xs.forEach((_, xi) => {
          const y1 = Math.min(upper[xi], lower[xi]);
          const y2 = Math.max(upper[xi], lower[xi]);
          if (y2 - y1 < 2) return;
          out.push('<line x1="' + n2(X(xi)) + '" y1="' + n2(y1) + '" x2="' + n2(X(xi)) + '" y2="' + n2(y2)
            + '" stroke="' + st.creaseColor + '" stroke-width="' + (+st.creaseWidth) + '"/>');
        });
      }

      /* 带中间写数值 */
      if (st.showValue) {
        d.xs.forEach((_, xi) => {
          const y1 = Math.min(upper[xi], lower[xi]);
          const y2 = Math.max(upper[xi], lower[xi]);
          if (y2 - y1 < (+st.valueSize) + 3) return;
          out.push('<text x="' + n2(X(xi)) + '" y="' + n2((y1 + y2) / 2 + (+st.valueSize) * 0.35)
            + '" font-size="' + st.valueSize + '" fill="#FFFFFF" text-anchor="middle" font-weight="600">'
            + d.series[ci][xi] + '</text>');
        });
      }
    });

    /* ---- 轴 ---- */
    if (st.showY && stream) {
      /* 河流模式的纵轴是「累计偏移」，读数没有意义（1360 不是任何一类的量），
       * 所以只画中线，不给刻度；要看数值请切到堆叠模式或打开"带内写值"。 */
      out.push('<line x1="' + n2(L) + '" y1="' + n2(baseMid) + '" x2="' + n2(L + pw) + '" y2="' + n2(baseMid)
        + '" stroke="' + st.gridColor + '" stroke-width="1"/>');
    } else if (st.showY) {
      const ticks = Math.max(2, Math.min(10, +st.yTicks || 4));
      for (let k = 0; k <= ticks; k++) {
        /* stream：顶部是 +合计/2、底部是 −合计/2（0 在中线）；
         * stack：底部 0、顶部 yMax。两种都按 k 从上往下数（k=0 在最上），
         * 否则河流模式的刻度会出现"上面负数、下面正数"的倒序。
         */
        const v = stream
          ? (d.maxTotal / 2) - (d.maxTotal / ticks) * k
          : yMax - (yMax / ticks) * k;
        const yy = plotTop + (ph / ticks) * k;   /* 两种模式都从顶部往下数第 k 格 */
        if (st.showGrid) {
          out.push('<line x1="' + n2(L) + '" y1="' + n2(yy) + '" x2="' + n2(L + pw) + '" y2="' + n2(yy)
            + '" stroke="' + st.gridColor + '" stroke-width="1"/>');
        }
        out.push('<text x="' + n2(L - 6) + '" y="' + n2(yy + (+st.axisSize) * 0.34) + '" font-size="' + st.axisSize
          + '" fill="' + st.axisColor + '" text-anchor="end">' + (Math.abs(v - Math.round(v)) < 1e-9
            ? Math.round(v) : n2(v)) + '</text>');
      }
      if (st.yTitle) {
        const ty = plotTop + ph / 2;
        out.push('<text x="10" y="' + n2(ty) + '" font-size="' + st.axisSize + '" fill="' + st.axisColor
          + '" text-anchor="middle" transform="rotate(-90 10 ' + n2(ty) + ')">' + esc(st.yTitle) + '</text>');
      }
    }

    if (st.showX) {
      d.xs.forEach((x, i) => {
        out.push('<text x="' + n2(X(i)) + '" y="' + n2(plotBot + (+st.axisSize) + 8) + '" font-size="'
          + st.xLabelSize + '" fill="' + st.axisColor + '" text-anchor="middle">' + esc(x) + '</text>');
      });
      if (st.xTitle) {
        out.push('<text x="' + n2(L + pw / 2) + '" y="' + n2(H - 4) + '" font-size="' + st.axisSize
          + '" fill="' + st.axisColor + '" text-anchor="middle">' + esc(st.xTitle) + '</text>');
      }
    }

    /* ---- 图例 ---- */
    if (legendOn && st.legendPos === 'right') {
      const ls = +st.legendSize;
      const lh = Math.max(12, ls + 6);
      const x0 = W - legendW + 8;
      d.cats.forEach((c, i) => {
        const ly = plotTop + 10 + i * lh;
        out.push('<rect x="' + n2(x0) + '" y="' + n2(ly - ls * 0.82) + '" width="' + ls + '" height="' + ls
          + '" rx="1.5" fill="' + colorOf(i) + '"/>');
        out.push('<text x="' + n2(x0 + ls + 5) + '" y="' + n2(ly) + '" font-size="' + ls
          + '" fill="#2B2F45">' + esc(c) + '</text>');
      });
    }
    if (legendOn && st.legendPos === 'bottom') {
      const ls = +st.legendSize;
      const unit = (s) => String(s).length * ls * 0.6 + ls + 14;
      const cols = Math.max(1, Math.ceil(d.nCats / Math.max(1, legendRows)));
      let rowW = 0;
      for (let rI = 0; rI < legendRows; rI++) {
        let w = 0;
        d.cats.slice(rI * cols, (rI + 1) * cols).forEach((s) => { w += unit(s); });
        rowW = Math.max(rowW, w);
      }
      const y0 = plotBot + (+st.axisSize) + (+st.xLabelSize) + 16;
      for (let rI = 0; rI < legendRows; rI++) {
        const items = d.cats.slice(rI * cols, (rI + 1) * cols);
        let lx = Math.max(6, (W - rowW) / 2);
        const ly = y0 + rI * (ls + 5);
        items.forEach((c) => {
          const i = d.cats.indexOf(c);
          out.push('<rect x="' + n2(lx) + '" y="' + n2(ly - ls * 0.82) + '" width="' + ls + '" height="' + ls
            + '" rx="1.5" fill="' + colorOf(i) + '"/>');
          out.push('<text x="' + n2(lx + ls + 4) + '" y="' + n2(ly) + '" font-size="' + ls
            + '" fill="#2B2F45">' + esc(c) + '</text>');
          lx += unit(c);
        });
      }
    }

    out.push('</svg>');
    d.geo = { L, R, plotTop, plotBot, ph, pw, stepX, yMax, legendRows, stream };
    return out.join('');
  }

  /* ---------------- CSV ---------------- */
  function toCsv(d) {
    const rows = ['x,' + d.cats.join(',') + ',total'];
    d.xs.forEach((x, xi) => {
      rows.push([x].concat(d.series.map((s) => s[xi])).concat([d.totals[xi]]).join(','));
    });
    rows.push(['total'].concat(d.colTotals).concat([d.grand]).join(','));
    return rows.join('\n');
  }

  root.RVR = { parse, render, toCsv, DEFAULT_STYLE, PALETTES, monoSpline };
})(typeof window !== 'undefined' ? window : globalThis);
