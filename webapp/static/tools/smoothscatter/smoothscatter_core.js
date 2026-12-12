/* 带平滑线散点图内核（smooth-line scatter）
 *
 * 输入：三列 Group / X / Y。同一组内按 X 升序用 Catmull-Rom 样条连成平滑曲线，
 *       每个点上方标「X{值}Y{值}」（与平台卡片一致）。
 * 出图：多组散点 + 平滑插值线（不是回归拟合：线一定穿过每个点）。
 *
 * 口径
 * ----
 * 1. 平滑线是**插值**，不是拟合：Catmull-Rom 样条转三次贝塞尔，线必过每个数据点。
 *    要"拟合趋势（可能不过点）"请用 scatter_multi_fit / fit_scatter_group 两张卡。
 * 2. 组内按 X 升序排；X 重复的点会导致同一 x 上两点，样条仍能画但会出现竖直段。
 * 3. 每组各自成一条线、一个颜色；组顺序 = 表中首次出现顺序。
 * 4. 缺 X 或 Y 的行整行跳过，状态栏报实际点数。
 * 5. render() 返回纯 SVG 字符串，交给 VExport 出 PNG / PDF / TIFF。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    set1: ['#e41a1c', '#377eb8', '#4daf4a', '#984ea3', '#ff7f00', '#a65628', '#f781bf', '#999999'],
    set2: ['#66c2a5', '#fc8d62', '#8da0cb', '#e78ac3', '#a6d854', '#ffd92f', '#e5c494', '#b3b3b3'],
    dark: ['#1f77b4', '#d62728', '#2ca02c', '#9467bd', '#ff7f0e', '#8c564b', '#e377c2', '#7f7f7f'],
    pastel: ['#fb8072', '#80b1d3', '#b3de69', '#fccde5', '#bc80bd', '#ccebc5', '#ffed6f', '#8dd3c7'],
    classics: ['#e31a1c', '#1f78b4', '#33a02c', '#ff7f00', '#6a3d9a', '#b15928', '#a6cee3', '#b2df8a'],
  };
  const PALETTE_NAMES = {
    set1: 'Set1（明亮八色）', set2: 'Set2（柔和八色）', dark: 'Dark（深色）',
    pastel: 'Pastel（粉彩）', classics: 'Classics（经典）',
  };
  const DEFAULT_STYLE = {
    width: 820, height: 560,
    title: '', font: 'Arial', titleSize: 14, titleColor: '#1c2230', titleBold: false,
    xlab: '', ylab: '', xlabSize: 11, ylabSize: 11,
    axisColor: '#4d4d4d', axisTicks: 5, grid: true, gridColor: '#eef0f4',
    labelSize: 10, labelColor: '#8b94a5',
    legend: true, legendSize: 10, legendPos: 'right',
    palette: 'set1', lw: 1.6, pointR: 5.5, pointOpacity: 1,
    showPtLabel: true, ptLabelSize: 8, ptLabelColor: null,  /* null=跟随组色 */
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
    return '<text x="' + (+x).toFixed(1) + '" y="' + (+y).toFixed(1) + '"'
      + ' font-family="' + esc(fam(o.font)) + '" font-size="' + (o.size || 11) + '"'
      + ' fill="' + (o.fill || '#333') + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + '>' + esc(s) + '</text>';
  }
  function r2(v) { return Math.round(v * 100) / 100; }
  function isNum(v) { return v != null && String(v).trim() !== '' && isFinite(parseFloat(v)); }
  function niceStep(span, target) {
    if (!(span > 0)) return 1;
    const raw = span / Math.max(1, target);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const f = raw / mag;
    return mag * (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10);
  }
  function ticksOf(lo, hi, target) {
    if (!(hi > lo)) hi = lo + 1;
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
  /* 数字转标签用：去掉多余的尾零 */
  function numTxt(v) {
    const s = String(Math.round(v * 1e6) / 1e6);
    return s;
  }

  /* ---------------- 解析 ---------------- */
  function parseRows(rows) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (t.length < 3) throw new Error('至少要有表头 + 2 行数据');
    const head = t[0].map((c) => String(c == null ? '' : c).trim());
    const findCol = (re) => head.findIndex((h) => re.test(h));

    let ig = findCol(/^(group|groups|分组|组别|类别)$/i);
    let ix = findCol(/^(x|x值|横坐标)$/i);
    let iy = findCol(/^(y|y值|纵坐标)$/i);
    /* 退化：没认出来就按位置取 组/ X / Y */
    if (ig < 0) ig = 0;
    if (ix < 0) ix = ig === 0 ? 1 : 0;
    if (iy < 0) iy = (ix === 1 ? 2 : 1);

    const groups = [];
    const series = {};
    let skipped = 0;
    for (let i = 1; i < t.length; i++) {
      const r = t[i];
      const xv = parseFloat(r[ix]), yv = parseFloat(r[iy]);
      if (!isFinite(xv) || !isFinite(yv)) { skipped++; continue; }
      const g = r[ig] != null && String(r[ig]).trim() !== '' ? String(r[ig]).trim() : '未分组';
      if (groups.indexOf(g) < 0) { groups.push(g); series[g] = []; }
      series[g].push({ x: xv, y: yv });
    }
    if (!groups.length) throw new Error('没有可用的 X / Y 数值行');
    groups.forEach((g) => series[g].sort((a, b) => a.x - b.x));

    let xmin = Infinity, xmax = -Infinity, ymin = Infinity, ymax = -Infinity;
    groups.forEach((g) => series[g].forEach((p) => {
      if (p.x < xmin) xmin = p.x; if (p.x > xmax) xmax = p.x;
      if (p.y < ymin) ymin = p.y; if (p.y > ymax) ymax = p.y;
    }));
    const n = groups.reduce((s, g) => s + series[g].length, 0);
    return {
      groups: groups, series: series, n: n, skipped: skipped,
      xmin: xmin, xmax: xmax, ymin: ymin, ymax: ymax,
      xname: head[ix] || 'X', yname: head[iy] || 'Y',
    };
  }

  /* ---------------- 平滑路径：Catmull-Rom → 三次贝塞尔 ---------------- */
  function smoothPath(pts, X, Y) {
    const n = pts.length;
    if (!n) return '';
    if (n === 1) return '';
    const P = pts.map((p) => [X(p.x), Y(p.y)]);
    let d = 'M' + r2(P[0][0]) + ' ' + r2(P[0][1]);
    for (let i = 0; i < n - 1; i++) {
      const p0 = P[i - 1] || P[i];
      const p1 = P[i], p2 = P[i + 1];
      const p3 = P[i + 2] || P[i + 1];
      /* Catmull-Rom 张力 1/6 */
      const c1x = p1[0] + (p2[0] - p0[0]) / 6;
      const c1y = p1[1] + (p2[1] - p0[1]) / 6;
      const c2x = p2[0] - (p3[0] - p1[0]) / 6;
      const c2y = p2[1] - (p3[1] - p1[1]) / 6;
      d += ' C' + r2(c1x) + ' ' + r2(c1y) + ' ' + r2(c2x) + ' ' + r2(c2y)
        + ' ' + r2(p2[0]) + ' ' + r2(p2[1]);
    }
    return d;
  }

  /* ---------------- 出图 ---------------- */
  function render(data, stIn) {
    const st = Object.assign({}, DEFAULT_STYLE, stIn || {});
    const W = Math.max(420, +st.width || 820), H = Math.max(340, +st.height || 560);
    const font = st.font || 'Arial';
    const showLegend = st.legend !== false;

    /* 边距：图例在右侧时留宽一些 */
    const ml = 58, mr = showLegend ? (st.legendPos === 'right' ? 104 : 32) : 32;
    const mt = st.title ? 52 : 34, mb = 52;
    const L = ml, R = W - mr, Tp = mt, Bt = H - mb;

    /* 坐标范围：留 6% 余量，且从 0 起（截图口径 Y 从 0 开始） */
    const xr = (data.xmax - data.xmin) || 1, yr = (data.ymax - data.ymin) || 1;
    const x0 = Math.min(0, data.xmin), x1 = data.xmax + xr * 0.06;
    const y0 = Math.min(0, data.ymin), y1 = data.ymax + yr * 0.08;
    const X = (v) => L + (v - x0) / ((x1 - x0) || 1) * (R - L);
    const Y = (v) => Bt - (v - y0) / ((y1 - y0) || 1) * (Bt - Tp);

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(font)) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#fff"/>');

    /* 网格 */
    const yt = ticksOf(y0, y1, +st.axisTicks || 5);
    const xt = ticksOf(x0, x1, +st.axisTicks || 5);
    if (st.grid) {
      yt.ticks.forEach((v) => {
        out.push('<line x1="' + L + '" y1="' + r2(Y(v)) + '" x2="' + R + '" y2="' + r2(Y(v))
          + '" stroke="' + esc(st.gridColor || '#eef0f4') + '" stroke-width="0.9"/>');
      });
      xt.ticks.forEach((v) => {
        out.push('<line x1="' + r2(X(v)) + '" y1="' + Tp + '" x2="' + r2(X(v)) + '" y2="' + Bt
          + '" stroke="' + esc(st.gridColor || '#eef0f4') + '" stroke-width="0.9"/>');
      });
    }

    /* 轴 */
    const axCol = st.axisColor || '#4d4d4d';
    out.push('<line x1="' + L + '" y1="' + Bt + '" x2="' + R + '" y2="' + Bt
      + '" stroke="' + esc(axCol) + '" stroke-width="1.1"/>');
    out.push('<line x1="' + L + '" y1="' + Tp + '" x2="' + L + '" y2="' + Bt
      + '" stroke="' + esc(axCol) + '" stroke-width="1.1"/>');
    const tSize = +st.labelSize || 10;
    yt.ticks.forEach((v) => {
      out.push('<line x1="' + (L - 4) + '" y1="' + r2(Y(v)) + '" x2="' + L + '" y2="' + r2(Y(v))
        + '" stroke="' + esc(axCol) + '" stroke-width="0.9"/>');
      out.push(T(L - 8, Y(v) + tSize * 0.35, fmt(v, yt.step),
        { size: tSize, font: font, fill: '#555', anchor: 'end' }));
    });
    xt.ticks.forEach((v) => {
      out.push('<line x1="' + r2(X(v)) + '" y1="' + Bt + '" x2="' + r2(X(v)) + '" y2="' + (Bt + 4)
        + '" stroke="' + esc(axCol) + '" stroke-width="0.9"/>');
      out.push(T(X(v), Bt + tSize * 1.7, fmt(v, xt.step),
        { size: tSize, font: font, fill: '#555', anchor: 'middle' }));
    });

    /* 轴标题 */
    if (st.xlab) out.push(T((L + R) / 2, H - 10, st.xlab, { size: +st.xlabSize || 11, font: font, fill: '#333', anchor: 'middle' }));
    if (st.ylab) out.push(T(14, (Tp + Bt) / 2, st.ylab, { size: +st.ylabSize || 11, font: font, fill: '#333', anchor: 'middle' }));

    /* 颜色 */
    const pal = PALETTES[st.palette] || PALETTES.set1;
    const colorOf = (g) => pal[data.groups.indexOf(g) % pal.length];

    /* 平滑线（先画线，点压在上面） */
    const lw = +st.lw || 1.6;
    data.groups.forEach((g) => {
      const d = smoothPath(data.series[g], X, Y);
      if (d) {
        out.push('<path d="' + d + '" fill="none" stroke="' + esc(colorOf(g))
          + '" stroke-width="' + lw + '" stroke-linecap="round" stroke-linejoin="round"/>');
      }
    });

    /* 点 + 标签 */
    const pr = +st.pointR || 5.5;
    const pop = Math.max(0.2, Math.min(1, st.pointOpacity == null ? 1 : +st.pointOpacity));
    data.groups.forEach((g) => {
      const col = colorOf(g);
      data.series[g].forEach((p) => {
        out.push('<circle cx="' + r2(X(p.x)) + '" cy="' + r2(Y(p.y)) + '" r="' + pr
          + '" fill="' + esc(col) + '" fill-opacity="' + pop + '" stroke="#fff" stroke-width="1.2"/>');
        if (st.showPtLabel) {
          out.push(T(X(p.x), Y(p.y) - pr - 4, 'X' + numTxt(p.x) + 'Y' + numTxt(p.y), {
            size: +st.ptLabelSize || 8, font: font,
            fill: st.ptLabelColor || col, anchor: 'middle',
          }));
        }
      });
    });

    /* 图例 */
    if (showLegend) {
      const lgR = [+st.legendSize || 10];
      if (st.legendPos === 'right') {
        let ly = Tp + 12;
        const gap = Math.max(20, lgR[0] + 10);
        data.groups.forEach((g) => {
          out.push('<circle cx="' + (R + 16) + '" cy="' + r2(ly - 3.5) + '" r="4.5" fill="' + esc(colorOf(g)) + '"/>');
          out.push(T(R + 26, ly, g, { size: lgR[0], font: font, fill: '#333' }));
          ly += gap;
        });
      } else {
        let lx = L + 8;
        const ly = Tp + 12;
        data.groups.forEach((g) => {
          out.push('<circle cx="' + lx + '" cy="' + r2(ly - 3.5) + '" r="4.5" fill="' + esc(colorOf(g)) + '"/>');
          out.push(T(lx + 10, ly, g, { size: lgR[0], font: font, fill: '#333' }));
          lx += 26 + g.length * lgR[0] * 0.62;
        });
      }
    }

    if (st.title) {
      out.push(T(W / 2, 26, st.title, {
        size: +st.titleSize || 14, font: font, fill: st.titleColor || '#1c2230',
        anchor: 'middle', weight: st.titleBold ? '700' : '',
      }));
    }
    out.push('</svg>');
    return out.join('');
  }

  function toCsv(data) {
    const out = [['_group', 'X', 'Y'].join(',')];
    data.groups.forEach((g) => {
      data.series[g].forEach((p) => out.push([g, p.x, p.y].join(',')));
    });
    return '\ufeff' + out.join('\n');
  }

  root.SSC = {
    DEFAULT_STYLE: DEFAULT_STYLE, PALETTES: PALETTES, PALETTE_NAMES: PALETTE_NAMES,
    parseRows: parseRows, render: render, toCsv: toCsv,
  };
})(typeof window !== 'undefined' ? window : this);
