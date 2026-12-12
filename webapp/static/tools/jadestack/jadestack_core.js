/* 堆叠玉块图（堆叠玉珏图 / 环形堆叠柱状图）内核 —— JSK
 *
 * 一行一个环、环内按列从 0° 起顺时针叠；每段的角宽 = 该列值 / 轴顶 × 360°。
 * 也就是说**同一份数据在不同环上角度相同**，但外环的弧长明显更长 —— 这正是它
 * 用来放大「小差异」的原因（也是它的视觉陷阱，说明里要讲清楚）。
 *
 * 结构（截图逐项量的，外径归一到 1.0）：
 *   - 六个环：内沿 0.018、环宽 0.134、缝 0.030（pitch 0.164），外沿到 1.0；
 *   - 环间白缝正中各压一道**浅灰虚线同心圆**，最外一道虚线圆就是外框；
 *   - 刻度数字（0/200/…/1,800）在外框外面，水平放；每个刻度处有一条虚线径向辐条；
 *   - 环名（A01…）写在 12 点竖线左侧、本环中径处，右对齐；
 *   - 段与段之间有白色缝（按角度给，默认 2.2°），段端平口。
 *
 * 配色实测（ECharts 默认色板，取样为大色块内部）：
 *   #5470C6 #91CC75 #FAC858 #EE6666 #73C0DE #3BA272
 */
(function (root) {
  'use strict';

  const DEFAULT_STYLE = {
    width: 820,
    height: 720,
    /* 图形 */
    startDeg: 0,          /* 0 = 12 点方向 */
    clockwise: true,
    holeR: 0.02,          /* 内圈内沿 / 外径（截图几乎没有孔） */
    ringWRatio: 0.78,     /* 环宽 / 节距，剩下的是缝 */
    segGapDeg: 2.2,       /* 段与段之间的白缝（角度） */
    /* 轴 */
    axisMax: null,        /* 空 = 自动（最大行合计 ÷ fillRatio，再向上取到步长整数倍） */
    fillRatio: 0.9,       /* 最长那个环占满圈的比例（截图实测 324/360 = 0.9，留出缺口才像玉玦） */
    axisStep: null,       /* 空 = 自动 */
    showTick: true,
    tickSize: 11,
    tickColor: '#333333',
    tickRotate: false,
    labelAxisMax: false,  /* 轴顶正好转到 0° 那条线上，标了会跟「0」叠字，默认不标 */
    frame: true,          /* 最外那道虚线圆 */
    /* 网格 */
    gridRing: true,       /* 环缝里的虚线同心圆 */
    gridSpoke: true,      /* 刻度处的虚线径向辐条 */
    gridColor: '#D0D3D9',
    gridDash: '4 4',
    /* 环名 */
    showRingLabel: true,
    labelSize: 11,
    labelColor: '#2A2F3A',
    labelDx: 6,
    /* 图例 */
    legend: true,
    legendSize: 11,
    /* 标题 */
    titleText: '',
    titleSize: 15,
    titleColor: '#2A2F3A',
    subText: '',
    subSize: 11,
    /* 颜色 */
    palette: 'original',
    seriesColors: [],
    /* 其它 */
    plotScale: 1,
  };

  const PALETTES = {
    original: ['#5470C6', '#91CC75', '#FAC858', '#EE6666', '#73C0DE', '#3BA272', '#FC8452', '#9A60B4'],
    soft: ['#8ECAE6', '#A2D2FF', '#BDE0FE', '#CDB4DB', '#FFC8DD', '#FFAFCC', '#FFB703', '#FB8500'],
    cns: ['#E64B35', '#4DBBD5', '#00A087', '#3C5488', '#F39B7F', '#8491B4', '#91D1C2', '#DC0000'],
    mono: ['#08306B', '#08519C', '#2171B5', '#4292C6', '#6BAED6', '#9ECAE1', '#C6DBEF', '#DEEBF7'],
  };
  const PALETTE_NAMES = {
    original: '原图取色（ECharts 默认六色）',
    soft: '柔和粉彩',
    cns: 'NRC 常用八色',
    mono: '单色渐变（深→浅）',
  };

  const isNum = (v) => {
    if (v == null || v === '') return false;
    if (typeof v === 'number') return isFinite(v);
    const s = String(v).trim().replace(/,/g, '');
    return s !== '' && isFinite(+s);
  };
  const num = (v) => (typeof v === 'number' ? v : +String(v).trim().replace(/,/g, ''));
  const n2 = (v) => { const r = Math.round(v * 100) / 100; return Object.is(r, -0) ? 0 : r; };
  const esc = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

  function fmtNum(v, step) {
    let s;
    const d = step && step < 1 ? Math.min(3, String(step).split('.')[1] ? String(step).split('.')[1].length : 0) : 0;
    s = (+v).toFixed(d);
    if (s.indexOf('.') >= 0) s = s.replace(/0+$/, '').replace(/\.$/, '');
    const neg = s.charAt(0) === '-';
    if (neg) s = s.slice(1);
    const p = s.split('.');
    p[0] = p[0].replace(/\B(?=(\d{3})+(?!\d))/g, ',');
    return (neg ? '-' : '') + p.join('.');
  }

  /* 步长：让刻度数落在 8~10 个之间（截图 0/200/…/1,800 共 10 个）。
   * 两段式：先按 ≤10 挑最细的整齐档，挑不到再放宽到 ≤6。 */
  function niceStep(max) {
    const mx = Math.max(+max || 1, 1e-9);
    const rat = [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10];
    for (const cap of [10, 6]) {
      const mag = Math.pow(10, Math.floor(Math.log10(mx / cap)));
      for (let i = 0; i < rat.length; i++) {
        const stp = rat[i] * mag;
        if (Math.ceil(mx / stp - 1e-9) + 1 <= cap) return Math.round(stp * 1e6) / 1e6;
      }
    }
    return Math.round((mx / 5) * 1e6) / 1e6;
  }

  /* ---------------- 解析 ---------------- */
  function parse(rows) {
    if (!rows || !rows.length) throw new Error('没有数据');
    const head = rows[0] || [];
    const nCol = head.length;
    if (nCol < 3) throw new Error('至少要 3 列：第 1 列样本名，其余每列一个系列');

    const hasHead = !isNum(head[1]);
    const body = hasHead ? rows.slice(1) : rows.slice();
    const cols = [];
    for (let j = 1; j < nCol; j++) {
      cols.push(hasHead && String(head[j] || '').trim() !== '' ? String(head[j]).trim() : '系列' + j);
    }

    const rings = [];
    let skipped = 0, maxTotal = 0;
    body.forEach((r) => {
      if (!r || !r.length) { skipped++; return; }
      const nm = String(r[0] == null ? '' : r[0]).trim();
      if (!nm) { skipped++; return; }
      const vals = [];
      let any = false;
      for (let j = 1; j < nCol; j++) {
        const okv = isNum(r[j]);
        if (okv) any = true;
        vals.push(okv ? Math.max(0, num(r[j])) : 0);
      }
      if (!any) { skipped++; return; }
      const segs = [];
      let cum = 0;
      vals.forEach((v, k) => { segs.push({ col: cols[k], v, c0: cum, c1: cum + v }); cum += v; });
      if (!(cum > 0)) { skipped++; return; }
      rings.push({ name: nm, segs, total: cum });
      if (cum > maxTotal) maxTotal = cum;
    });
    if (!rings.length) throw new Error('没有可用的行：每行至少要有 1 个数值');
    return { rings, n: rings.length, cols, nSeries: cols.length, maxTotal, skipped, hasHead };
  }

  function axisOf(data, st) {
    const fr = Math.max(0.3, Math.min(1, +st.fillRatio || 0.9));
    const need = data.maxTotal / fr;                 /* 让最长那个环只占 fr 圈 */
    const step = +st.axisStep > 0 ? +st.axisStep : niceStep(need);
    const axisMax = +st.axisMax > 0 ? +st.axisMax : Math.max(step, Math.ceil(need / step - 1e-9) * step);
    const ticks = [];
    for (let v = 0; v <= axisMax + 1e-9; v += step) ticks.push(Math.round(v * 1e6) / 1e6);
    return { axisMax, step, ticks };
  }

  function colorsOf(st, n) {
    const pal = PALETTES[st.palette] || PALETTES.original;
    const out = [];
    for (let i = 0; i < n; i++) {
      const c = Array.isArray(st.seriesColors) ? st.seriesColors[i] : null;
      out.push(c || pal[i % pal.length]);
    }
    return out;
  }

  /* ---------------- 渲染 ---------------- */
  function render(data, style, opt) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const o = opt || {};
    const W = Math.max(320, +st.width || 820);
    const H = Math.max(320, +st.height || 720);
    const s = Math.max(0.3, +st.plotScale || 1);
    const ax = axisOf(data, st);
    const colors = colorsOf(st, data.nSeries);
    const out = [];

    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + n2(W) + '" height="' + n2(H)
      + '" viewBox="0 0 ' + n2(W) + ' ' + n2(H) + '" font-family="Arial, Helvetica, sans-serif">');
    out.push('<rect width="' + n2(W) + '" height="' + n2(H) + '" fill="#FFFFFF"/>');

    let top = 12;
    const titleText = st.titleText || o.title || '';
    if (titleText) {
      out.push('<text x="' + n2(W / 2) + '" y="' + n2(top + (+st.titleSize || 15) * 0.95) + '" font-size="'
        + (+st.titleSize || 15) + '" fill="' + st.titleColor + '" text-anchor="middle" font-weight="700">'
        + esc(titleText) + '</text>');
      top += (+st.titleSize || 15) * 1.6;
    }
    if (st.subText) {
      out.push('<text x="' + n2(W / 2) + '" y="' + n2(top + (+st.subSize || 11) * 0.9) + '" font-size="'
        + (+st.subSize || 11) + '" fill="#8B94A5" text-anchor="middle">' + esc(st.subText) + '</text>');
      top += (+st.subSize || 11) * 1.7;
    }

    /* 半径：外面要放刻度数字 */
    const legW = st.legend ? Math.max(74, Math.round((+st.legendSize || 11) * 7.4)) : 0;
    const tickPad = (+st.tickSize || 11) * 2.4;
    const cx = (W - legW) / 2;
    const cy = top + (H - top - 8) / 2;
    const R = Math.max(60, Math.min((W - legW) / 2, (H - top - 8) / 2) - tickPad) * s;

    const rHole = R * Math.max(0, Math.min(0.4, +st.holeR || 0.02));
    /* 环宽按「n 个环 + (n−1) 道缝正好铺满 R−孔」反解，否则最后一圈会离外框差一截 */
    const wRatio = Math.max(0.4, Math.min(0.95, +st.ringWRatio || 0.78));
    const ringW = (R - rHole) / (data.n + (data.n - 1) * (1 - wRatio) / wRatio);
    const pitch = ringW / wRatio;
    const gapDeg = Math.max(0, Math.min(8, +st.segGapDeg || 0));

    const A0 = +st.startDeg || 0;
    const dir = st.clockwise === false ? -1 : 1;
    const ptOf = (a, r) => {
      const th = (a * Math.PI) / 180;
      return [cx + r * Math.sin(th), cy - r * Math.cos(th)];
    };
    const arcPath = (r, a0, a1) => {
      const A = ptOf(a0, r), B = ptOf(a1, r);
      const large = Math.abs(a1 - a0) > 180 ? 1 : 0;
      const sweep = a1 > a0 ? 1 : 0;
      return 'M' + n2(A[0]) + ' ' + n2(A[1]) + 'A' + n2(r) + ' ' + n2(r) + ' 0 ' + large + ' ' + sweep
        + ' ' + n2(B[0]) + ' ' + n2(B[1]);
    };

    /* ---- 虚线同心圆（环缝 + 外框） ---- */
    const dash = ' stroke-dasharray="' + (st.gridDash || '4 4') + '"';
    if (st.gridRing) {
      for (let k = 1; k < data.n; k++) {
        const rr = rHole + k * pitch;
        out.push('<circle cx="' + n2(cx) + '" cy="' + n2(cy) + '" r="' + n2(rr) + '" fill="none" stroke="'
          + st.gridColor + '" stroke-width="0.9"' + dash + '/>');
      }
    }
    if (st.frame) {
      out.push('<circle cx="' + n2(cx) + '" cy="' + n2(cy) + '" r="' + n2(R) + '" fill="none" stroke="'
        + st.gridColor + '" stroke-width="1"' + dash + '/>');
    }
    /* 辐条画在弧**下面**：只在段与段的缝里露出来（原图如此），不压在颜色上 */
    if (st.gridSpoke) {
      ax.ticks.forEach((v) => {
        const a = A0 + dir * (v / ax.axisMax) * 360;
        const p0 = ptOf(a, rHole);
        const p1 = ptOf(a, R);
        out.push('<line x1="' + n2(p0[0]) + '" y1="' + n2(p0[1]) + '" x2="' + n2(p1[0]) + '" y2="' + n2(p1[1])
          + '" stroke="' + st.gridColor + '" stroke-width="0.9"' + dash + '/>');
      });
    }

    /* ---- 环 + 段 ---- */
    data.rings.forEach((rg, i) => {
      /* 第一行在最内圈：内沿 = 孔 + i×节距，中径再往里半个环宽 */
      const rMid = rHole + i * pitch + ringW / 2;
      rg.segs.forEach((sg, k) => {
        if (!(sg.v > 0)) return;
        const a0 = A0 + dir * (sg.c0 / ax.axisMax) * 360;
        const a1 = A0 + dir * (sg.c1 / ax.axisMax) * 360;
        const g = Math.min(gapDeg, Math.abs(a1 - a0) * 0.5);
        const b0 = a0 + dir * g / 2;
        const b1 = a1 - dir * g / 2;
        if (Math.abs(b1 - b0) < 0.25) return;
        out.push('<path d="' + arcPath(rMid, b0, b1) + '" fill="none" stroke="' + colors[k % colors.length]
          + '" stroke-width="' + n2(ringW) + '" stroke-linecap="butt"><title>' + esc(rg.name) + ' · '
          + esc(sg.col) + '：' + sg.v + '</title></path>');
      });
    });

    /* ---- 刻度：虚线辐条 + 外圈数字 ---- */
    if (st.showTick) {
      ax.ticks.forEach((v) => {
        /* 轴顶那个刻度正好落在 360°（和 0° 同一条线），标签会跟「0」叠在一起 ——
         * 原图也没标轴顶（只到 1,800），这里同样跳过；想标就把 labelAxisMax 打开 */
        if (Math.abs(v - ax.axisMax) < 1e-9 && !st.labelAxisMax) return;
        const a = A0 + dir * (v / ax.axisMax) * 360;
        const pt = ptOf(a, R + (+st.tickSize || 11) * 1.15);
        let rot = st.tickRotate ? a : 0;
        if (rot > 90 && rot < 270) rot -= 180;
        const tf = rot ? ' transform="rotate(' + n2(rot) + ' ' + n2(pt[0]) + ' ' + n2(pt[1]) + ')"' : '';
        out.push('<text x="' + n2(pt[0]) + '" y="' + n2(pt[1] + (+st.tickSize || 11) * 0.34)
          + '" font-size="' + (+st.tickSize || 11) + '" fill="' + st.tickColor + '" text-anchor="middle"'
          + tf + '>' + fmtNum(v, ax.step) + '</text>');
      });
    }

    /* ---- 环名：12 点竖线左侧、本环中径、右对齐 ---- */
    if (st.showRingLabel) {
      data.rings.forEach((rg, i) => {
        const rMid = rHole + i * pitch + ringW / 2;
        const p = ptOf(A0, rMid);
        out.push('<text x="' + n2(p[0] - (+st.labelDx || 6)) + '" y="' + n2(p[1] + (+st.labelSize || 11) * 0.34)
          + '" font-size="' + (+st.labelSize || 11) + '" fill="' + st.labelColor + '" text-anchor="end">'
          + esc(rg.name) + '</text>');
      });
    }

    /* ---- 图例（右侧竖排、圆点） ---- */
    if (st.legend) {
      const fs = Math.max(7, +st.legendSize || 11);
      const x0 = W - legW + 4;
      const blockH = data.nSeries * (fs * 1.75);
      let y = cy - blockH / 2 + fs;
      data.cols.forEach((name, i) => {
        out.push('<circle cx="' + n2(x0 + fs * 0.42) + '" cy="' + n2(y - fs * 0.32) + '" r="' + n2(fs * 0.42)
          + '" fill="' + colors[i % colors.length] + '"/>');
        out.push('<text x="' + n2(x0 + fs * 1.15) + '" y="' + n2(y) + '" font-size="' + fs
          + '" fill="#2A2F3A">' + esc(name) + '</text>');
        y += fs * 1.75;
      });
    }

    out.push('</svg>');
    return out.join('');
  }

  function toCsv(data) {
    const head = ['样本'].concat(data.cols);
    const lines = [head.join(',')];
    data.rings.forEach((r) => lines.push([r.name].concat(r.segs.map((s) => s.v)).join(',')));
    return '\ufeff' + lines.join('\n');
  }

  root.JSK = {
    DEFAULT_STYLE, PALETTES, PALETTE_NAMES,
    parse, axisOf, render, toCsv, fmtNum, niceStep, colorsOf,
  };
})(typeof window !== 'undefined' ? window : this);
