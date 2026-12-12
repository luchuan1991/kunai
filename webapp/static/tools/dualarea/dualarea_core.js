/* 双面面积图内核（two-sided step area chart）
 *
 * 形态（对齐平台卡片截图）：
 *   · 一张面板被中轴一分为二，左右各一根纵轴（刻度相同 → 同一量纲）；
 *   · 每个分组是一块**阶梯面积**（hv step：先水平后垂直），从基线 0 填到曲线，闭合描边；
 *   · 横轴刻度贴边那两个不标（左右两端都要让位给纵轴刻度）；
 *   · 中轴顶部带一个「‹」角标，横向浅灰网格，面板边框很淡。
 *
 * 口径（从截图反推，不是拍脑袋）：
 *   图例圆点是实色、面积大、最可信：A #03A7A8、B #FC5857；
 *   两块的填充实测为 A (206,237,239)、B (253,222,220)，正好是这两个基色以 alpha≈0.20
 *   压在白底上的结果（逐通道误差 ≤1.4/255），所以基色就用 #03A7A8 / #FC5857，
 *   填充 alpha 默认 0.20，描边直接用基色（截图竖边最暗像素 (48,156,156) 是 1px 线抗锯齿后的值）。
 *   纵轴 0~300（步长 50）与数据最大 242.52 的关系：242.52 × 1.1 = 266.8 → 取整到 300，
 *   即 niceStep(266.8, 6)=50，所以默认余量倍数 1.1。
 *   横轴 0.1425~0.1625 由 0.1435~0.1608 外扩 4% 再对 0.0025 取整得到，中轴 0.1525 正是量程中点。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    original: {
      name: '原图配色（青 / 粉）',
      colors: ['#03A7A8', '#FC5857', '#619CFF', '#7CAE00', '#C77CFF', '#F564E3', '#B79F00', '#00BA38'],
    },
    tab10: {
      name: '分类十色',
      colors: ['#1F77B4', '#FF7F0E', '#2CA02C', '#D62728', '#9467BD',
        '#8C564B', '#E377C2', '#7F7F7F', '#BCBD22', '#17BECF'],
    },
    muted: {
      name: '柔和四色',
      colors: ['#5BA8A0', '#D98A80', '#7E8FB8', '#C7A76B'],
    },
  };
  const PALETTE_NAMES = Object.keys(PALETTES).reduce((o, k) => { o[k] = PALETTES[k].name; return o; }, {});

  const DEFAULT_STYLE = {
    palette: 'original',
    colors: [],            /* 逐分组覆盖色 */
    fillAlpha: 0.2,        /* 截图反推值：基色 #03A7A8 0.20 压白 → (206,237,239) */
    strokeWidth: 1.2,
    strokeAlpha: 0.95,
    baseline: 0,
    yHeadroom: 1.1,        /* 1.1 → 242.52 的峰值顶到 0~300（与截图一致） */
    grid: true,
    gridColor: '#EBEBEB',
    frame: true,
    frameColor: '#DCE2E8',
    frameWidth: 1,
    divider: true,
    dividerColor: '#2F3640',
    dividerWidth: 1.1,
    dividerMark: true,     /* 中轴顶部「‹」角标 */
    center: '',            /* 空 = 取横轴量程中点；填数字可手动挪中轴 */
    ySplit: false,         /* 两侧各自取刻度（默认共用，读图才不会误判） */
    tickSize: 8,
    tickColor: '#1A1A1A',
    tickLen: 4,
    xlab: 'X',
    ylab: 'Y',
    axisSize: 8,
    dropEdgeX: true,       /* 贴边刻度不标（截图如此） */
    legend: true,
    legendSize: 9,
    titleText: '',
    titleSize: 15,
    titleColor: '#2B2F45',
    width: 820,
    height: 560,
  };

  const esc = (s) => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const isNum = (v) => v !== null && v !== '' && v !== undefined && isFinite(+v);
  const n2 = (v) => (Math.round(v * 100) / 100).toString();

  function niceStep(span, target) {
    if (!(span > 0)) return 1;
    const raw = span / Math.max(1, target);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const f = raw / mag;
    return mag * (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10);
  }
  /* 步长可能带小数（0.0025），按步长自身的有效小数位定精度，别用 log10 估（0.1525 会被截成 0.152） */
  function decimalsOf(step) {
    for (let d = 0; d <= 8; d++) {
      const k = step * Math.pow(10, d);
      if (Math.abs(k - Math.round(k)) < 1e-7) return d;
    }
    return 8;
  }
  function fmtTick(v, step) {
    const s = v.toFixed(decimalsOf(step));
    return s.indexOf('.') >= 0 ? s.replace(/0+$/, '').replace(/\.$/, '') : s;
  }
  function median(arr) {
    if (!arr.length) return NaN;
    const a = arr.slice().sort((x, y) => x - y);
    const m = a.length >> 1;
    return a.length % 2 ? a[m] : (a[m - 1] + a[m]) / 2;
  }

  /* 长表 three 列：group / X / Y；两列则当成单组 X / Y */
  function parse(obj) {
    let rows = Array.isArray(obj) ? obj : (obj && obj.rows) || [];
    rows = rows.map((r) => (Array.isArray(r) ? r.slice() : []));
    const empty = { series: [], names: [], nGroups: 0, nPts: 0, xmin: 0, xmax: 0, ymax: 0, skipped: 0, empty: true };
    if (!rows.length) return empty;

    const nCol = Math.max.apply(null, rows.map((r) => r.length));
    const head = rows[0] || [];
    const hasHead = !isNum(head[nCol >= 3 ? 1 : 0]) || !isNum(head[nCol >= 3 ? 2 : 1]);
    const body = hasHead ? rows.slice(1) : rows;
    const three = nCol >= 3;

    const map = new Map();
    let skipped = 0;
    let xmin = Infinity, xmax = -Infinity, ymax = -Infinity;

    body.forEach((r) => {
      let g, x, y;
      if (three) { g = String(r[0] == null ? '' : r[0]).trim() || '组1'; x = r[1]; y = r[2]; }
      else { g = 'A'; x = r[0]; y = r[1]; }
      if (!isNum(x) || !isNum(y)) { skipped++; return; }
      x = +x; y = +y;
      if (!map.has(g)) map.set(g, { name: g, x: [], y: [] });
      const s = map.get(g);
      s.x.push(x); s.y.push(y);
      if (x < xmin) xmin = x;
      if (x > xmax) xmax = x;
      if (y > ymax) ymax = y;
    });

    const series = [];
    map.forEach((s) => {
      const idx = s.x.map((v, i) => i).sort((a, b) => (s.x[a] - s.x[b]) || (a - b));
      const uniq = {};
      const X = [], Y = [];
      idx.forEach((i) => {
        if (uniq[s.x[i]] != null) return;   /* 同一 x 重复点只留第一个，避免阶梯回折 */
        uniq[s.x[i]] = 1;
        X.push(s.x[i]); Y.push(s.y[i]);
      });
      series.push({ name: s.name, x: X, y: Y, pmax: Math.max.apply(null, Y.concat([0])) });
    });

    if (!series.length) return empty;
    return {
      series, names: series.map((s) => s.name), nGroups: series.length,
      nPts: series.reduce((a, s) => a + s.x.length, 0),
      xmin, xmax, ymax, skipped, empty: false,
    };
  }

  function render(data, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(360, +st.width || 820);
    const H = Math.max(260, +st.height || 560);
    const pal = PALETTES[st.palette] || PALETTES.original;
    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial, Helvetica, sans-serif">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');

    if (data.empty) {
      out.push('<text x="' + (W / 2) + '" y="' + (H / 2) + '" font-size="14" fill="#999999"'
        + ' text-anchor="middle">没有可画的数据（三列：分组 / X / Y）</text></svg>');
      return out.join('');
    }

    const base = isFinite(+st.baseline) ? +st.baseline : 0;

    /* ---- 横轴量程：数据范围外扩 4%，再对整齐步长取整 ---- */
    const xspan = (data.xmax - data.xmin) || Math.abs(data.xmin) * 0.1 || 1;
    const xstep = niceStep(xspan * 1.12, 8);
    let xlo = Math.floor((data.xmin - xspan * 0.04) / xstep + 1e-9) * xstep;
    let xhi = Math.ceil((data.xmax + xspan * 0.04) / xstep - 1e-9) * xstep;
    if (!(xhi > xlo)) { xlo -= xstep; xhi += xstep; }
    const xTicks = [];
    for (let v = xlo; v <= xhi + xstep * 1e-6; v += xstep) xTicks.push(+v.toFixed(10));
    const center = isNum(st.center) ? +st.center : (xlo + xhi) / 2;

    /* ---- 分组分边：按各组分 x 中位数落在中轴哪侧 ---- */
    data.series.forEach((s) => { s.side = median(s.x) < center ? 'L' : 'R'; });
    const maxL = Math.max.apply(null, data.series.filter((s) => s.side === 'L').map((s) => s.pmax).concat([base]));
    const maxR = Math.max.apply(null, data.series.filter((s) => s.side === 'R').map((s) => s.pmax).concat([base]));
    const hr = isFinite(+st.yHeadroom) && +st.yHeadroom >= 1 ? +st.yHeadroom : 1;

    function yAxis(vmax) {
      const top0 = Math.max(base + 1e-9, vmax * hr);
      const step = niceStep(top0 - base, 6);
      const yMax = Math.ceil((top0 - base) / step - 1e-9) * step + base;
      const ticks = [];
      for (let v = base; v <= yMax + step * 1e-6; v += step) ticks.push(+v.toFixed(10));
      return { yMax, step, ticks };
    }
    const yl = yAxis(st.ySplit ? maxL : Math.max(maxL, maxR));
    const yr = st.ySplit ? yAxis(maxR) : yl;

    /* ---- 版式 ---- */
    let top = 14;
    if (st.titleText) {
      out.push('<text x="' + (W / 2) + '" y="' + (top + st.titleSize) + '" font-size="' + st.titleSize
        + '" fill="' + st.titleColor + '" text-anchor="middle" font-weight="600">'
        + esc(st.titleText) + '</text>');
      top += st.titleSize * 1.9;
    }
    const pad = 14;
    const yTitleW = st.ylab ? st.axisSize * 1.7 : 0;
    const ylabTxt = (yy) => yy.ticks.map((v) => fmtTick(v, yy.step));
    const tickW = Math.max.apply(null, ylabTxt(yl).concat(ylabTxt(yr)).map((s) => String(s).length))
      * st.tickSize * 0.6;
    const xTitleH = st.xlab ? st.axisSize * 2.1 : 0;
    const legendH = st.legend ? st.legendSize * 2.4 + 10 : 0;

    const left = pad + yTitleW + tickW + st.tickLen + 6;
    const right = W - pad - tickW - st.tickLen - 6;
    const topPad = top + pad;
    const plotTop = topPad;
    const plotBot = H - pad - xTitleH - legendH - st.tickSize - st.tickLen - 6;
    const plotW = Math.max(40, right - left);
    const plotH = Math.max(40, plotBot - plotTop);
    const dx = left + ((center - xlo) / (xhi - xlo)) * plotW;

    const px = (v) => left + ((v - xlo) / (xhi - xlo)) * plotW;
    const pyL = (v) => plotBot - ((v - base) / (yl.yMax - base)) * plotH;
    const pyR = (v) => plotBot - ((v - base) / (yr.yMax - base)) * plotH;
    const pyOf = (side) => (side === 'R' ? pyR : pyL);

    /* ---- 横向网格：两半各按自己的刻度画 ---- */
    if (st.grid) {
      const gline = (xv, y, x1, x2) => out.push('<line x1="' + n2(x1) + '" y1="' + n2(y) + '" x2="' + n2(x2)
        + '" y2="' + n2(y) + '" stroke="' + st.gridColor + '" stroke-width="1"/>');
      yl.ticks.forEach((v) => gline(0, pyL(v), left, st.ySplit ? dx : right));
      if (st.ySplit) yr.ticks.forEach((v) => gline(0, pyR(v), dx, right));
    }

    /* ---- 阶梯面积 ---- */
    data.series.forEach((s, si) => {
      const color = (Array.isArray(st.colors) && st.colors[si]) || pal.colors[si % pal.colors.length];
      if (!s.x.length) return;
      const py = pyOf(s.side);
      const d = [];
      d.push('M' + n2(px(s.x[0])) + ' ' + n2(py(base)));
      d.push('L' + n2(px(s.x[0])) + ' ' + n2(py(s.y[0])));
      for (let i = 1; i < s.x.length; i++) {
        d.push('L' + n2(px(s.x[i])) + ' ' + n2(py(s.y[i - 1])));
        d.push('L' + n2(px(s.x[i])) + ' ' + n2(py(s.y[i])));
      }
      const last = s.x.length - 1;
      d.push('L' + n2(px(s.x[last])) + ' ' + n2(py(base)));
      d.push('Z');
      const path = d.join(' ');
      out.push('<path d="' + path + '" fill="' + color + '" fill-opacity="'
        + Math.max(0, Math.min(1, +st.fillAlpha)) + '" stroke="none"/>');
      if (+st.strokeWidth > 0) {
        out.push('<path d="' + path + '" fill="none" stroke="' + color + '" stroke-width="' + st.strokeWidth
          + '" stroke-opacity="' + Math.max(0, Math.min(1, +st.strokeAlpha))
          + '" stroke-linejoin="miter" stroke-linecap="butt"/>');
      }
    });

    /* ---- 面板边框 ---- */
    if (st.frame) {
      out.push('<rect x="' + n2(left) + '" y="' + n2(plotTop) + '" width="' + n2(plotW) + '" height="' + n2(plotH)
        + '" fill="none" stroke="' + st.frameColor + '" stroke-width="' + st.frameWidth + '"/>');
    }

    /* ---- 中轴 + 「‹」角标 ---- */
    if (st.divider) {
      out.push('<line x1="' + n2(dx) + '" y1="' + n2(plotTop) + '" x2="' + n2(dx) + '" y2="' + n2(plotBot)
        + '" stroke="' + st.dividerColor + '" stroke-width="' + st.dividerWidth + '"/>');
      if (st.dividerMark) {
        const s0 = Math.max(4, st.tickSize * 0.55);
        const cx = dx + s0 * 1.6;
        const cy = plotTop + s0 * 1.7;
        out.push('<path d="M' + n2(cx + s0) + ' ' + n2(cy - s0) + ' L' + n2(cx - s0 * 0.35) + ' ' + n2(cy)
          + ' L' + n2(cx + s0) + ' ' + n2(cy + s0) + '" fill="none" stroke="' + st.dividerColor
          + '" stroke-width="' + Math.max(1, st.dividerWidth) + '" stroke-linecap="round" stroke-linejoin="round"/>');
      }
    }

    /* ---- 纵轴刻度：左右各一根 ---- */
    function yTicks(yy, xEdge, anchor, dir) {
      yy.ticks.forEach((v) => {
        const y = plotBot - ((v - base) / (yy.yMax - base)) * plotH;
        out.push('<line x1="' + n2(xEdge) + '" y1="' + n2(y) + '" x2="' + n2(xEdge + dir * st.tickLen)
          + '" y2="' + n2(y) + '" stroke="' + st.frameColor + '" stroke-width="' + st.frameWidth + '"/>');
        out.push('<text x="' + n2(xEdge + dir * (st.tickLen + 4)) + '" y="' + n2(y + st.tickSize * 0.35)
          + '" font-size="' + st.tickSize + '" fill="' + st.tickColor + '" text-anchor="' + anchor + '">'
          + fmtTick(v, yy.step) + '</text>');
      });
    }
    yTicks(yl, left, 'end', -1);
    yTicks(yr, right, 'start', 1);

    /* ---- 横轴刻度 ---- */
    const eps = 1.5;
    xTicks.forEach((v, i) => {
      const x = px(v);
      out.push('<line x1="' + n2(x) + '" y1="' + n2(plotBot) + '" x2="' + n2(x) + '" y2="' + n2(plotBot + st.tickLen)
        + '" stroke="' + st.frameColor + '" stroke-width="' + st.frameWidth + '"/>');
      const atEdge = (i === 0 && x - left < eps) || (i === xTicks.length - 1 && right - x < eps);
      if (st.dropEdgeX && atEdge) return;
      out.push('<text x="' + n2(x) + '" y="' + n2(plotBot + st.tickLen + st.tickSize + 4)
        + '" font-size="' + st.tickSize + '" fill="' + st.tickColor + '" text-anchor="middle">'
        + fmtTick(v, xstep) + '</text>');
    });

    /* ---- 轴标题 ---- */
    if (st.xlab) {
      out.push('<text x="' + n2((left + right) / 2) + '" y="' + n2(plotBot + st.tickLen + st.tickSize + 4
        + axisGap(st) + st.axisSize) + '" font-size="' + st.axisSize + '" fill="#222222" text-anchor="middle">'
        + esc(st.xlab) + '</text>');
    }
    if (st.ylab) {
      const cx = pad + st.axisSize * 0.75;
      const cy = (plotTop + plotBot) / 2;
      out.push('<text x="' + n2(cx) + '" y="' + n2(cy) + '" font-size="' + st.axisSize
        + '" fill="#222222" text-anchor="middle" transform="rotate(-90 ' + n2(cx) + ' ' + n2(cy) + ')">'
        + esc(st.ylab) + '</text>');
    }

    /* ---- 图例：底部横排，圆点 + 名称 ---- */
    if (st.legend) {
      const fs = st.legendSize;
      const items = data.series.map((s, si) => ({
        name: s.name,
        color: (Array.isArray(st.colors) && st.colors[si]) || pal.colors[si % pal.colors.length],
      }));
      const gap = fs * 1.8;
      const widths = items.map((it) => fs * 1.15 + 5 + String(it.name).length * fs * 0.62);
      const totalW = widths.reduce((a, b) => a + b, 0) + gap * (items.length - 1);
      let lx = (left + right) / 2 - totalW / 2;
      const ly = plotBot + st.tickLen + st.tickSize + 4 + axisGap(st) + (st.xlab ? st.axisSize : 0) + fs * 2.4;
      const r = fs * 0.42;
      items.forEach((it, i) => {
        out.push('<circle cx="' + n2(lx + r) + '" cy="' + n2(ly - fs * 0.32) + '" r="' + n2(r)
          + '" fill="' + it.color + '"/>');
        out.push('<text x="' + n2(lx + r * 2 + 5) + '" y="' + n2(ly) + '" font-size="' + fs
          + '" fill="#4A5262">' + esc(it.name) + '</text>');
        lx += widths[i] + gap;
      });
    }

    out.push('</svg>');

    data.xlo = xlo; data.xhi = xhi; data.xStep = xstep; data.center = center;
    data.yMax = Math.max(yl.yMax, yr.yMax); data.yStep = yl.step;
    data.yMaxL = yl.yMax; data.yMaxR = yr.yMax;
    return out.join('');
  }

  /* X 轴标题与刻度之间的固定空隙 */
  function axisGap(st) { return Math.max(6, st.axisSize * 0.9); }

  function toCsv(data) {
    const lines = ['group,X,Y'];
    data.series.forEach((s) => {
      s.x.forEach((x, i) => lines.push([s.name, x, s.y[i]].join(',')));
    });
    return lines.join('\n');
  }

  root.DLA = { DEFAULT_STYLE, PALETTES, PALETTE_NAMES, parse, render, toCsv, niceStep };
})(typeof window !== 'undefined' ? window : this);
