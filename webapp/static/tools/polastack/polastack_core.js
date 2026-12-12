/* 堆叠柱形图（极坐标）内核 —— PST
 *
 * 两层结构（截图逐项量的）：
 *   内层 = 极坐标堆叠柱：7 个星期各占一格，柱内按行顺序（A/B/C）从圆心往外叠；
 *   外层 = 一圈「分组总计」环：把 A/B/C 的合计按比例铺满 360°，并在外面标「A : 19 (33.93%)」。
 *
 * 口径：
 *   - 径向轴 0…12 落在 12 点方向，刻度 0/2/…/12，网格圆压在柱子上（截图如此）；
 *   - 柱总高 = 该列 (星期) 三个分组之和，最高 Wed = 12 → 轴顶 12；
 *   - 外环内径 1.17R、外径 1.29R，起点 0° 顺时针，A→B→C；
 *   - 百分比 = 该组合计 / 全体总计（19/56 = 33.93%、18/56 = 32.14%），与截图标注逐位吻合。
 *
 * 配色：A #C23531 / B #2F4554 / C #61A0A8（大色块取样，ECharts 风格的深红-藏青-青）。
 */
(function (root) {
  'use strict';

  const DEFAULT_STYLE = {
    width: 820,
    height: 720,
    /* 柱 */
    startDeg: 0,
    clockwise: true,
    barWidth: 0.96,       /* 柱子几乎是贴着的，靠细白线分隔（截图如此） */
    segEdge: 1.1,          /* 段间白线 */
    /* 外环（分组总计） */
    ring: true,
    ringInner: 1.17,       /* 相对内层半径 */
    ringOuter: 1.29,
    ringLabel: true,
    ringLabelSize: 11,
    ringLabelColor: '#2A2F3A',
    ringPctDigits: 2,
    /* 轴 */
    axisMax: null,
    axisStep: null,
    grid: true,
    gridColor: '#DCE0E6',
    gridWidth: 0.8,
    frame: true,
    showTick: true,
    tickSize: 11,
    tickColor: '#3A3F4A',
    /* 标签 */
    catSize: 12,
    catColor: '#6E7480',
    catR: 1.05,
    catRotate: false,
    /* 图例 */
    legend: true,
    legendSize: 12,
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
    original: ['#C23531', '#2F4554', '#61A0A8', '#D48265', '#91C7AE', '#749F83'],
    nrc: ['#E64B35', '#3C5488', '#00A087', '#F39B7F', '#8491B4', '#91D1C2'],
    vivid: ['#E41A1C', '#377EB8', '#4DAF4A', '#984EA3', '#FF7F00', '#A65628'],
    soft: ['#E88C8A', '#8FA6B8', '#A6CDD4', '#E8B79A', '#B9DCC8', '#C7D3DD'],
  };
  const PALETTE_NAMES = {
    original: '原图取色（深红 / 藏青 / 青）',
    nrc: 'NRC 常用六色',
    vivid: '高对比六色',
    soft: '柔和六色',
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
    let d = 0;
    if (step && step < 1) {
      const s0 = String(Math.round(step * 1e6) / 1e6);
      d = s0.indexOf('.') >= 0 ? s0.split('.')[1].length : 0;
    }
    let s = (+v).toFixed(d);
    if (s.indexOf('.') >= 0) s = s.replace(/0+$/, '').replace(/\.$/, '');
    return s;
  }

  function niceStep(max, cap) {
    const mx = Math.max(+max || 1, 1e-9);
    const rat = [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10];
    for (const c of [cap || 6, 4]) {
      const mag = Math.pow(10, Math.floor(Math.log10(mx / c)));
      for (let i = 0; i < rat.length; i++) {
        const stp = rat[i] * mag;
        if (Math.ceil(mx / stp - 1e-9) + 1 <= c) return Math.round(stp * 1e6) / 1e6;
      }
    }
    return Math.round((mx / 4) * 1e6) / 1e6;
  }

  /* ---------------- 解析 ----------------
   * 宽表：第 1 列是分组（A/B/C…），其余每列是一个类别（Mon/Tue/…）。
   * 注意与「极坐标堆叠柱状图」相反：这里**行是系列、列是圆周上的类别**。
   */
  function parse(rows) {
    if (!rows || !rows.length) throw new Error('没有数据');
    const head = rows[0] || [];
    const nCol = head.length;
    if (nCol < 3) throw new Error('至少要 3 列：第 1 列分组，其余每列一个类别');

    const hasHead = !isNum(head[1]);
    const body = hasHead ? rows.slice(1) : rows.slice();
    const cats = [];
    for (let j = 1; j < nCol; j++) {
      cats.push(hasHead && String(head[j] || '').trim() !== '' ? String(head[j]).trim() : '类别' + j);
    }

    const series = [];       /* 行 = 系列 */
    const rowsData = [];
    let skipped = 0;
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
      series.push(nm);
      rowsData.push(vals);
    });
    if (!series.length) throw new Error('没有可用的行：每行至少要有 1 个数值');

    /* 每列（类别）一根柱，柱内按行顺序堆叠 */
    const bars = cats.map((c, j) => {
      const segs = [];
      let cum = 0;
      rowsData.forEach((vals, i) => {
        const v = vals[j] || 0;
        segs.push({ name: series[i], v, c0: cum, c1: cum + v });
        cum += v;
      });
      return { name: c, segs, total: cum };
    });

    /* 每个分组的合计 = 该行的所有列之和（行是系列、列是类别，别把它跟按列的合计搞混） */
    const seriesTotal = rowsData.map((vals) => vals.reduce((a, b) => a + b, 0));
    const grand = seriesTotal.reduce((a, b) => a + b, 0);
    const maxTotal = bars.reduce((a, b) => Math.max(a, b.total), 0);

    return {
      cats, bars, series, seriesTotal, grand, maxTotal,
      nCat: cats.length, nSeries: series.length, skipped, hasHead,
    };
  }

  function axisOf(data, st) {
    const step = +st.axisStep > 0 ? +st.axisStep : niceStep(data.maxTotal, 7);
    const axisMax = +st.axisMax > 0 ? +st.axisMax : Math.max(step, Math.ceil(data.maxTotal / step - 1e-9) * step);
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

    let top = 10;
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

    const legH = st.legend ? (+st.legendSize || 12) * 2.6 : 0;
    const ringOut = st.ring ? (+st.ringOuter || 1.29) : 1;
    const labelPad = (+st.catSize || 12) * 1.5 + 10
      + (st.ringLabel ? (+st.ringLabelSize || 11) * 5.2 : 0);
    const cx = W / 2;
    const cy = top + (H - top - 8 - legH) / 2;
    const avail = Math.min(W / 2 - labelPad, (H - top - 8 - legH) / 2 - (+st.catSize || 12) * 1.4);
    const R = Math.max(50, avail / ringOut) * s;

    const A0 = +st.startDeg || 0;
    const dir = st.clockwise === false ? -1 : 1;
    const sector = 360 / Math.max(1, data.nCat);
    const rOf = (v) => (v / ax.axisMax) * R;

    const ptOf = (a, r) => {
      const th = (a * Math.PI) / 180;
      return [cx + r * Math.sin(th), cy - r * Math.cos(th)];
    };
    const wedge = (rr0, rr1, a0, a1) => {
      const A = ptOf(a0, rr1), B = ptOf(a1, rr1), C = ptOf(a1, rr0), D = ptOf(a0, rr0);
      const large = Math.abs(a1 - a0) > 180 ? 1 : 0;
      const sweep = a1 > a0 ? 1 : 0;
      if (!(rr0 > 0.4)) {   /* 从圆心起 */
        return 'M' + n2(cx) + ' ' + n2(cy) + 'L' + n2(A[0]) + ' ' + n2(A[1])
          + 'A' + n2(rr1) + ' ' + n2(rr1) + ' 0 ' + large + ' ' + sweep + ' ' + n2(B[0]) + ' ' + n2(B[1]) + 'Z';
      }
      return 'M' + n2(A[0]) + ' ' + n2(A[1])
        + 'A' + n2(rr1) + ' ' + n2(rr1) + ' 0 ' + large + ' ' + sweep + ' ' + n2(B[0]) + ' ' + n2(B[1])
        + 'L' + n2(C[0]) + ' ' + n2(C[1])
        + 'A' + n2(rr0) + ' ' + n2(rr0) + ' 0 ' + large + ' ' + (1 - sweep) + ' ' + n2(D[0]) + ' ' + n2(D[1]) + 'Z';
    };

    /* ---- 堆叠柱 ---- */
    data.bars.forEach((bar, i) => {
      const mid = A0 + dir * (i + 0.5) * sector;
      const half = (sector * Math.max(0.2, Math.min(1, +st.barWidth || 0.96))) / 2;
      const a0 = mid - dir * half, a1 = mid + dir * half;
      bar.segs.forEach((sg, k) => {
        if (!(sg.v > 0)) return;
        const r0 = rOf(sg.c0), r1 = rOf(Math.min(sg.c1, ax.axisMax));
        out.push('<path d="' + wedge(r0, r1, a0, a1) + '" fill="' + colors[k % colors.length]
          + '" stroke="#FFFFFF" stroke-width="' + (+st.segEdge || 0) + '"><title>' + esc(bar.name) + ' · '
          + esc(sg.name) + '：' + sg.v + '</title></path>');
      });
    });

    /* ---- 网格圆 + 外框（压在柱子上，截图如此） ---- */
    if (st.grid) {
      ax.ticks.forEach((v) => {
        if (v <= 0) return;
        out.push('<circle cx="' + n2(cx) + '" cy="' + n2(cy) + '" r="' + n2(rOf(v)) + '" fill="none" stroke="'
          + st.gridColor + '" stroke-width="' + (+st.gridWidth || 0.8) + '"/>');
      });
    }
    if (st.frame) {
      out.push('<circle cx="' + n2(cx) + '" cy="' + n2(cy) + '" r="' + n2(R) + '" fill="none" stroke="'
        + st.gridColor + '" stroke-width="' + Math.max(0.8, (+st.gridWidth || 0.8)) + '"/>');
    }

    /* ---- 径向刻度：沿 12 点方向，数字在轴左侧 ---- */
    if (st.showTick) {
      const aRad = (A0 * Math.PI) / 180;
      ax.ticks.forEach((v) => {
        const p = ptOf(A0, rOf(v));
        const off = (+st.tickSize || 11) * 0.55;
        const nx = -Math.cos(aRad) * dir;
        out.push('<text x="' + n2(p[0] + nx * off) + '" y="' + n2(p[1] + (+st.tickSize || 11) * 0.34)
          + '" font-size="' + (+st.tickSize || 11) + '" fill="' + st.tickColor
          + '" text-anchor="end" stroke="#FFFFFF" stroke-width="2.6" stroke-linejoin="round" paint-order="stroke">'
          + fmtNum(v, ax.step) + '</text>');
      });
    }

    /* ---- 类别名（星期） ---- */
    data.bars.forEach((bar, i) => {
      const mid = A0 + dir * (i + 0.5) * sector;
      const p = ptOf(mid, R * (+st.catR || 1.05));
      let rot = st.catRotate ? mid : 0;
      if (rot > 90 && rot < 270) rot -= 180;
      const tf = rot ? ' transform="rotate(' + n2(rot) + ' ' + n2(p[0]) + ' ' + n2(p[1]) + ')"' : '';
      out.push('<text x="' + n2(p[0]) + '" y="' + n2(p[1] + (+st.catSize || 12) * 0.34) + '" font-size="'
        + (+st.catSize || 12) + '" fill="' + st.catColor + '" text-anchor="middle"' + tf + '>'
        + esc(bar.name) + '</text>');
    });

    /* ---- 外层：分组总计环 + 标注 ---- */
    if (st.ring && data.grand > 0) {
      const ri = R * (+st.ringInner || 1.17);
      const ro = R * (+st.ringOuter || 1.29);
      let a = A0;
      data.series.forEach((nm, k) => {
        const frac = data.seriesTotal[k] / data.grand;
        const a1 = a + dir * 360 * frac;
        out.push('<path d="' + wedge(ri, ro, a, a1) + '" fill="' + colors[k % colors.length]
          + '"><title>' + esc(nm) + '：' + data.seriesTotal[k] + '（'
          + (frac * 100).toFixed(+st.ringPctDigits || 2) + '%）</title></path>');
        if (st.ringLabel && frac > 0.02) {
          const midA = (a + a1) / 2;
          const lp = ptOf(midA, (ri + ro) / 2);
          const outP = ptOf(midA, ro + (+st.ringLabelSize || 11) * 0.9);
          const sgn = Math.cos(((midA - 90) * Math.PI) / 180) >= 0 ? 1 : -1;
          const tx = outP[0] + sgn * (+st.ringLabelSize || 11) * 1.6;
          out.push('<line x1="' + n2(lp[0]) + '" y1="' + n2(lp[1]) + '" x2="' + n2(outP[0]) + '" y2="'
            + n2(outP[1]) + '" stroke="#B8BEC8" stroke-width="0.9"/>');
          out.push('<text x="' + n2(tx) + '" y="' + n2(outP[1] + (+st.ringLabelSize || 11) * 0.34)
            + '" font-size="' + (+st.ringLabelSize || 11) + '" fill="' + st.ringLabelColor
            + '" text-anchor="' + (sgn > 0 ? 'start' : 'end') + '">' + esc(nm) + ' : '
            + data.seriesTotal[k] + ' (' + (frac * 100).toFixed(+st.ringPctDigits || 2) + '%)</text>');
        }
        a = a1;
      });
    }

    /* ---- 图例（底部横排） ---- */
    if (st.legend) {
      const fs = Math.max(7, +st.legendSize || 12);
      const items = data.series.map((nm, i) => ({ nm, c: colors[i % colors.length] }));
      const itemW = items.map((it) => fs * 1.05 + 5 + String(it.nm).length * fs * 0.62 + fs * 1.2);
      const totalW = itemW.reduce((p, q) => p + q, 0);
      let x = cx - totalW / 2;
      const y = H - legH / 2;
      items.forEach((it, i) => {
        out.push('<rect x="' + n2(x) + '" y="' + n2(y - fs * 0.5) + '" width="' + n2(fs)
          + '" height="' + n2(fs) + '" rx="1.5" fill="' + it.c + '"/>');
        out.push('<text x="' + n2(x + fs + 5) + '" y="' + n2(y + fs * 0.34) + '" font-size="' + fs
          + '" fill="#2A2F3A">' + esc(it.nm) + '</text>');
        x += itemW[i];
      });
    }

    out.push('</svg>');
    return out.join('');
  }

  function toCsv(data) {
    const head = ['group'].concat(data.cats);
    const lines = [head.join(',')];
    data.series.forEach((nm, i) => {
      lines.push([nm].concat(data.bars.map((b) => b.segs[i].v)).join(','));
    });
    return '\ufeff' + lines.join('\n');
  }

  root.PST = {
    DEFAULT_STYLE, PALETTES, PALETTE_NAMES,
    parse, axisOf, render, toCsv, fmtNum, niceStep, colorsOf,
  };
})(typeof window !== 'undefined' ? window : this);
