/* 连线柱状图（bar + spline over bar tops）
 *
 * 输入：3 列 —— A 变量名 / B 维度1 / C 维度2（首行是列名）
 *   C 列决定柱子的总高度，折线依次穿过各柱顶端中点；
 *   B 列在柱身内部划一道分界：0→B 段填主色，B→C 段填次色。
 *   所以一根柱子同时读出两个数值，折线走的是 C 列的趋势。
 *
 * 版式（对齐平台原卡片「连线柱状图」）
 * ----------------------------------
 *   绘图区是浅蓝灰细边框（#e2e7f3）的四边矩形，内部 #f0f0f0 淡网格
 *   （竖线落在每个类目的分界上、横线落在每个刻度上），没有深色轴线；
 *   柱子无描边、段与段之间留 1px 白缝；折线是穿过柱顶的平滑样条（Catmull-Rom），
 *   顶点有实心圆点；图例在绘图区右侧外面，第一行实心圆 = 柱、第二行线+点 = 折线。
 *
 * 返回纯 SVG 字符串（无 canvas / 无 WebGL，导出即矢量）。
 */
(function (root) {
  'use strict';

  const DW = 820, DH = 600;          /* 设计稿尺寸，等比缩放以它为准 */
  const PL = 62, PT = 26;            /* 绘图区左上角 */
  const PW = 666, PH = 506;          /* 绘图区宽高（比值 1.316，与原卡片一致） */

  /* 原卡片实测像素：柱主色 / 柱次色 / 折线 / 顶点 */
  const PALETTE = ['#df4af4', '#9b73eb', '#01c4af', '#e9c27e'];

  const DEFAULT_STYLE = {
    width: DW, height: DH,
    bg: '#ffffff',
    /* 柱 */
    barTotal: 'c',        /* c：柱总高取 C 列（原卡片）| b：取 B 列 | sum：B+C 堆叠 */
    barInner: 'b',        /* b：柱身内再分一段（0→B 主色）| none：单色柱 */
    barRatio: 0.656,       /* 柱宽 / 类目间距，原卡片实测 24/36.6 ≈ 0.656 */
    barGapOn: true, barGapColor: '#ffffff', barGapW: 1,
    bar1: PALETTE[0], bar2: PALETTE[1], barAlpha: 1,
    /* 折线 */
    lineFrom: 'c', lineOn: true,
    lineMode: 'smooth',   /* smooth 平滑 | straight 折线 | step 阶梯 */
    lineSmooth: 0.5,      /* 0 = 直线，0.5 = 标准 Catmull-Rom */
    lineW: 1.6, lineColor: PALETTE[2], lineAlpha: 1,
    /* 顶点 */
    dotOn: true, dotR: 3.35, dotColor: PALETTE[3],
    dotStrokeOn: false, dotStroke: '#ffffff', dotStrokeW: 1,
    /* 字 */
    font: 'Arial', baseSize: 12, tickColor: '#000000', tickWeight: '700',
    title: '', titleOn: false, titleSize: 16, titleColor: '#1c2230', titleBold: true,
    /* 轴 */
    xTitle: '', yTitle: '', axisTitleSize: 12, axisTitleColor: '#333333',
    yMin: '', yMax: '', yStep: '',
    frameOn: true, frameColor: '#e2e7f3', frameW: 1,
    gridOn: true, gridColor: '#f0f0f0', gridW: 1,
    /* 图例 */
    legendOn: true, legendPos: 'right', legendY: 0.81, legendSize: 12,
    legendColor: '#000000', legendMarkR: 6, legendRowH: 1.0,
    /* 数值标签 */
    valOn: false, valSize: 10, valColor: '#4a5262', valDec: 1,
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function fam(f) { return '"' + (f || 'Arial') + '", "Helvetica Neue", "Microsoft YaHei", sans-serif'; }
  function num(v) {
    if (v == null || v === '') return null;
    if (typeof v === 'number') return isFinite(v) ? v : null;
    const s = String(v).trim().replace(/,/g, '');
    if (!/^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$/.test(s)) return null;
    return parseFloat(s);
  }
  function fmt(v) {
    if (v == null || !isFinite(v)) return '';
    const a = Math.abs(v);
    if (a >= 1e5) return String(Math.round(v));
    if (Math.abs(v - Math.round(v)) < 1e-9) return String(Math.round(v));
    const s = (a >= 1 ? v.toFixed(2) : v.toFixed(3)).replace(/0+$/, '').replace(/\.$/, '');
    return s;
  }
  function fmtNR(v, dec) {
    if (v == null || !isFinite(v)) return '';
    const d = dec == null ? 1 : dec;
    return d <= 0 ? String(Math.round(v)) : v.toFixed(d).replace(/\.?0+$/, '');
  }
  function textW(s, size) {
    let w = 0;
    for (const ch of String(s)) {
      if (/[iIlj.,;:'!|]/.test(ch)) w += 0.28;
      else if (/[ \t]/.test(ch)) w += 0.28;
      else if (/[mwMW]/.test(ch)) w += 0.86;
      else if (/[A-Z]/.test(ch)) w += 0.68;
      else if (/[0-9]/.test(ch)) w += 0.56;
      else if (/[\u4e00-\u9fa5]/.test(ch)) w += 1;
      else w += 0.53;
    }
    return w * size;
  }
  function T(x, y, s, o) {
    o = o || {};
    return '<text x="' + (+x).toFixed(1) + '" y="' + (+y).toFixed(1) + '"'
      + ' font-family="' + esc(fam(o.font)) + '" font-size="' + (o.size || 11) + '"'
      + ' fill="' + (o.fill || '#000') + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + '>' + esc(s) + '</text>';
  }

  /* ---------------- 轴 ---------------- */
  function niceAxis(min, max, want) {
    want = want || 5;
    if (!isFinite(min)) min = 0;
    if (!isFinite(max)) max = min + 1;
    if (!(max > min)) max = min + 1;
    const raw = (max - min) / want;
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const cands = [1, 2, 2.5, 5, 10];
    let step = mag * 10;
    for (let i = 0; i < cands.length; i++) {
      if (cands[i] * mag >= raw - 1e-9) { step = cands[i] * mag; break; }
    }
    let lo = Math.floor(min / step + 1e-9) * step;
    let hi = Math.ceil(max / step - 1e-9) * step;
    if (lo > 0 && lo <= (hi - lo) * 0.35) lo = 0;
    if (hi < 0 && -hi <= (hi - lo) * 0.35) hi = 0;
    return { min: lo, max: hi, step: step };
  }

  /* 手填的最小 / 最大值 / 步长各自独立生效，留空的走自动档 */
  function axisOf(d, s) {
    const dataMax = Math.max(d.maxTotal, d.maxLine, 0.0001);
    const dataMin = Math.min(0, d.minTotal);
    /* 原卡片：数据顶到 47.66，轴顶画到 55 —— 留 15% 余量后取整档 */
    let auto = niceAxis(dataMin, dataMax * (dataMax > 0 ? 1.15 : 1), 11);
    if (!(auto.max > auto.min)) auto = niceAxis(0, 1, 5);
    const lo = num(s.yMin), hi = num(s.yMax), sp = num(s.yStep);
    const min = lo == null ? auto.min : lo;
    let max = hi == null ? auto.max : hi;
    if (!(max > min)) max = min + (auto.max - auto.min || 1);
    let usedAuto = false;
    if (lo != null || hi != null) { max = max; } else { usedAuto = true; }
    const step = (sp && sp > 0) ? sp
      : (usedAuto ? auto.step : niceAxis(min, max, 11).step);
    const n = Math.max(1, Math.round((max - min) / step));
    return { min: min, max: min + n * step, step: step, n: n };
  }

  /* ---------------- 解析 ---------------- */
  function parseRows(rows) {
    if (!rows || !rows.length) throw new Error('表是空的');
    const head = rows[0] || [];
    const lB = String(head[1] == null || head[1] === '' ? 'Value1' : head[1]);
    const lC = String(head[2] == null || head[2] === '' ? 'Value2' : head[2]);
    const out = { names: [], b: [], c: [], n: 0, skipped: 0, total: [], line: [], labels: [lB, lC] };
    let skipped = 0;
    for (let i = 1; i < rows.length; i++) {
      const r = rows[i] || [];
      const name = (r[0] == null ? '' : String(r[0])).trim();
      if (!name) { skipped++; continue; }
      const b = num(r[1]), c = num(r[2]);
      if (b == null || c == null) { skipped++; continue; }
      out.names.push(name);
      out.b.push(b);
      out.c.push(c);
      out.total.push(Math.max(b, c));
      out.line.push(c);
    }
    out.n = out.names.length;
    out.skipped = skipped;
    if (!out.n) throw new Error('没读到数值：A 列名、B 列与 C 列都要是数字');
    let mn = Infinity, mx = -Infinity, lm = -Infinity;
    out.total.forEach((v) => { if (v < mn) mn = v; if (v > mx) mx = v; });
    out.line.forEach((v) => { if (v > lm) lm = v; });
    out.minTotal = mn; out.maxTotal = mx; out.maxLine = lm;
    out.hasInner = out.b.some((v, i) => Math.abs(v - out.c[i]) > 1e-9);
    const sumB = out.b.reduce((a, v) => a + v, 0);
    const sumC = out.c.reduce((a, v) => a + v, 0);
    out.sumB = sumB; out.sumC = sumC;
    return out;
  }

  /* 某根柱子的总高与内层高度（按 style 的口径） */
  function barH(d, i, s) {
    const b = d.b[i], c = d.c[i];
    let total = c;
    if (s.barTotal === 'b') total = b;
    else if (s.barTotal === 'sum') total = b + c;
    let inner = null;
    if (s.barInner !== 'none') {
      inner = Math.min(b, total);
      if (inner <= 0) inner = null;
    }
    return { total: total, inner: inner };
  }
  function lineV(d, i, s) {
    if (s.lineFrom === 'b') return d.b[i];
    if (s.lineFrom === 'total') return barH(d, i, s).total;
    return d.c[i];
  }

  /* 平滑路径：Catmull-Rom 转三次贝塞尔，k=0.5 即标准 CR */
  function pathSmooth(p, k) {
    const n = p.length;
    if (n < 2) return '';
    if (n === 2 || k <= 0.001) {
      return p.map((q, i) => (i ? 'L' : 'M') + q.x.toFixed(1) + ' ' + q.y.toFixed(1)).join(' ');
    }
    let d = 'M' + p[0].x.toFixed(1) + ' ' + p[0].y.toFixed(1);
    const t = k / 3;
    for (let i = 0; i < n - 1; i++) {
      const p0 = p[i - 1] || p[i], p1 = p[i], p2 = p[i + 1], p3 = p[i + 2] || p[i + 1];
      const c1x = p1.x + (p2.x - p0.x) * t, c1y = p1.y + (p2.y - p0.y) * t;
      const c2x = p2.x - (p3.x - p1.x) * t, c2y = p2.y - (p3.y - p1.y) * t;
      d += ' C' + c1x.toFixed(1) + ' ' + c1y.toFixed(1)
        + ' ' + c2x.toFixed(1) + ' ' + c2y.toFixed(1)
        + ' ' + p2.x.toFixed(1) + ' ' + p2.y.toFixed(1);
    }
    return d;
  }
  function pathStep(p) {
    let d = 'M' + p[0].x.toFixed(1) + ' ' + p[0].y.toFixed(1);
    for (let i = 1; i < p.length; i++) {
      const mid = (p[i - 1].x + p[i].x) / 2;
      d += ' H' + mid.toFixed(1) + ' V' + p[i].y.toFixed(1) + ' H' + p[i].x.toFixed(1);
    }
    return d;
  }

  /* ---------------- 出图 ---------------- */
  function render(d, style) {
    const s = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = +s.width || DW, H = +s.height || DH;
    const kx = W / DW, ky = H / DH;
    const fs = +s.baseSize;

    const ax = axisOf(d, s);
    const x0 = PL, y0 = PT, pw = PW, ph = PH;
    const yBot = y0 + ph;
    const yOf = (v) => yBot - (v - ax.min) / (ax.max - ax.min) * ph;
    const n = d.n;
    const pitch = pw / n;
    const barW = Math.max(1, pitch * Math.max(0.05, Math.min(1, +s.barRatio || 0.65)));
    const cx = (i) => x0 + pitch * (i + 0.5);

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + DW + ' ' + DH + '">');
    out.push('<rect x="0" y="0" width="' + DW + '" height="' + DH + '" fill="' + s.bg + '"/>');
    out.push('<g>');

    /* 网格：竖线落在类目分界、横线落在刻度 */
    if (s.gridOn) {
      const gw = +s.gridW || 1;
      let g = '<g stroke="' + s.gridColor + '" stroke-width="' + gw + '">';
      for (let i = 0; i <= n; i++) {
        const X = x0 + pitch * i;
        g += '<line x1="' + X.toFixed(1) + '" y1="' + y0 + '" x2="' + X.toFixed(1) + '" y2="' + yBot + '"/>';
      }
      for (let i = 0; i <= ax.n; i++) {
        const Y = yBot - (i / ax.n) * ph;
        g += '<line x1="' + x0 + '" y1="' + Y.toFixed(1) + '" x2="' + (x0 + pw) + '" y2="' + Y.toFixed(1) + '"/>';
      }
      out.push(g + '</g>');
    }

    /* 柱子：先铺总高（次色），再压内层（主色），中间留白缝 */
    if (s.barAlpha !== 1) out.push('<g opacity="' + s.barAlpha + '">');
    for (let i = 0; i < n; i++) {
      const h = barH(d, i, s);
      const bx = cx(i) - barW / 2;
      const yTop = yOf(h.total);
      const hTot = Math.max(0, yBot - yTop);
      if (hTot <= 0.2) continue;
      /* 不分段时整根柱用主色；分段时先铺总高（次色）再压内层（主色） */
      out.push('<rect x="' + bx.toFixed(2) + '" y="' + yTop.toFixed(2) + '" width="' + barW.toFixed(2)
        + '" height="' + hTot.toFixed(2) + '" fill="' + (h.inner == null ? s.bar1 : s.bar2) + '"/>');
      if (h.inner != null && h.inner < h.total - 1e-9) {
        const yi = yOf(h.inner);
        out.push('<rect x="' + bx.toFixed(2) + '" y="' + yi.toFixed(2) + '" width="' + barW.toFixed(2)
          + '" height="' + Math.max(0, yBot - yi).toFixed(2) + '" fill="' + s.bar1 + '"/>');
        if (s.barGapOn) {
          out.push('<line x1="' + bx.toFixed(2) + '" y1="' + yi.toFixed(2) + '" x2="' + (bx + barW).toFixed(2)
            + '" y2="' + yi.toFixed(2) + '" stroke="' + s.barGapColor + '" stroke-width="' + (+s.barGapW || 1) + '"/>');
        }
      } else if (h.inner != null) {
        out.push('<rect x="' + bx.toFixed(2) + '" y="' + yTop.toFixed(2) + '" width="' + barW.toFixed(2)
          + '" height="' + hTot.toFixed(2) + '" fill="' + s.bar1 + '"/>');
      }
    }
    if (s.barAlpha !== 1) out.push('</g>');

    /* 折线 + 顶点（画在柱子上层，和原卡片一致） */
    const pts = [];
    for (let i = 0; i < n; i++) pts.push({ x: cx(i), y: yOf(lineV(d, i, s)) });
    if (s.lineOn) {
      const pd = s.lineMode === 'step' ? pathStep(pts)
        : (s.lineMode === 'straight' ? pathSmooth(pts, 0) : pathSmooth(pts, +s.lineSmooth));
      out.push('<path d="' + pd + '" fill="none" stroke="' + s.lineColor + '" stroke-width="' + (+s.lineW || 1.6)
        + '" stroke-opacity="' + (+s.lineAlpha) + '" stroke-linecap="round" stroke-linejoin="round"/>');
    }
    if (s.dotOn) {
      let g = '<g fill="' + s.dotColor + '"'
        + (s.dotStrokeOn ? ' stroke="' + s.dotStroke + '" stroke-width="' + (+s.dotStrokeW || 1) + '"' : '') + '>';
      pts.forEach((p) => {
        g += '<circle cx="' + p.x.toFixed(1) + '" cy="' + p.y.toFixed(1) + '" r="' + (+s.dotR || 3) + '"/>';
      });
      out.push(g + '</g>');
    }

    /* 数值标签 */
    if (s.valOn) {
      pts.forEach((p, i) => {
        out.push(T(p.x, p.y - (+s.dotR || 3) - 4, fmtNR(d.c[i], +s.valDec), {
          size: +s.valSize || 10, fill: s.valColor, anchor: 'middle', font: s.font,
        }));
      });
    }

    /* 边框（浅蓝灰四边框，无深色轴线） */
    if (s.frameOn) {
      out.push('<rect x="' + x0 + '" y="' + y0 + '" width="' + pw + '" height="' + ph
        + '" fill="none" stroke="' + s.frameColor + '" stroke-width="' + (+s.frameW || 1) + '"/>');
    }

    /* Y 刻度：右对齐在绘图区左侧 15px 处 */
    for (let i = 0; i <= ax.n; i++) {
      const v = ax.min + i * ax.step;
      const Y = yBot - (i / ax.n) * ph;
      out.push(T(x0 - 15, Y + fs * 0.53, fmt(v), {
        size: fs, fill: s.tickColor, anchor: 'end', font: s.font, weight: s.tickWeight,
      }));
    }

    /* X 类目名：居中在每根柱下，距底 13px */
    for (let i = 0; i < n; i++) {
      out.push(T(cx(i), yBot + 15 + fs * 0.5, d.names[i], {
        size: fs, fill: s.tickColor, anchor: 'middle', font: s.font, weight: s.tickWeight,
      }));
    }

    /* 轴标题 */
    if (s.xTitle) {
      out.push(T(x0 + pw / 2, yBot + 15 + fs * 0.5 + fs * 1.9, s.xTitle, {
        size: +s.axisTitleSize || 12, fill: s.axisTitleColor, anchor: 'middle', font: s.font,
      }));
    }
    if (s.yTitle) {
      const cyy = y0 + ph / 2;
      out.push('<text transform="translate(' + (x0 - 42) + ',' + cyy + ') rotate(-90)"'
        + ' font-family="' + esc(fam(s.font)) + '" font-size="' + (+s.axisTitleSize || 12)
        + '" fill="' + s.axisTitleColor + '" text-anchor="middle">' + esc(s.yTitle) + '</text>');
    }

    /* 图例：柱（实心圆）+ 折线（线段+点） */
    if (s.legendOn) {
      const lf = +s.legendSize || 11;
      const rowH = lf * 1.375 * (+s.legendRowH || 1);
      const mR = +s.legendMarkR || 4.5;
      let lx, ly;
      let anchor = 'start';
      if (s.legendPos === 'tr') { lx = x0 + pw - 12; ly = y0 + 14 + rowH * 0.5; anchor = 'end'; }
      else if (s.legendPos === 'tl') { lx = x0 + 12; ly = y0 + 14 + rowH * 0.5; }
      else { lx = x0 + pw + 21; ly = y0 + ph * (+s.legendY == null ? 0.81 : +s.legendY); }
      const lw = Math.max.apply(null, [textW(d.labels[0], lf), textW(d.labels[1], lf)]) + mR * 2.6 + 6;
      const gx = (s.legendPos === 'tr' || s.legendPos === 'tl') ? lx - lw : lx;
      const rows = [];
      rows.push({ y: ly - rowH / 2, kind: 'dot', text: d.labels[0] });
      rows.push({ y: ly + rowH / 2, kind: 'line', text: d.labels[1] });
      let g = '<g>';
      rows.forEach((r) => {
        const cxx = gx + mR * 1.3;
        if (r.kind === 'dot') {
          g += '<circle cx="' + cxx.toFixed(1) + '" cy="' + r.y.toFixed(1) + '" r="' + mR + '" fill="' + s.bar1 + '"/>';
        } else {
          g += '<line x1="' + (cxx - mR * 1.8).toFixed(1) + '" y1="' + r.y.toFixed(1) + '" x2="'
            + (cxx + mR * 1.8).toFixed(1) + '" y2="' + r.y.toFixed(1) + '" stroke="' + s.lineColor
            + '" stroke-width="' + Math.max(1, (+s.lineW || 1.6)) + '" stroke-linecap="round"/>'
            + '<circle cx="' + cxx.toFixed(1) + '" cy="' + r.y.toFixed(1) + '" r="' + (mR * 0.58).toFixed(1)
            + '" fill="' + s.dotColor + '"/>';
        }
        g += T(gx + mR * 3.25, r.y + lf * 0.36, r.text, {
          size: lf, fill: s.legendColor, font: s.font,
        });
      });
      out.push(g + '</g>');
    }

    /* 标题 */
    if (s.titleOn && s.title) {
      out.push(T(DW / 2, y0 - 8, s.title, {
        size: +s.titleSize || 16, fill: s.titleColor, anchor: 'middle', font: s.font,
        weight: s.titleBold ? '700' : '',
      }));
    }

    out.push('</g></svg>');
    return out.join('');
  }

  function toCsv(d, style) {
    const s = Object.assign({}, DEFAULT_STYLE, style || {});
    const rows = [[d.labels[0] + '_name', d.labels[0], d.labels[1], 'BarTotal', 'BarInner']];
    for (let i = 0; i < d.n; i++) {
      const h = barH(d, i, s);
      rows.push([d.names[i], d.b[i], d.c[i], h.total, h.inner == null ? '' : h.inner]);
    }
    return rows.map((r) => r.map((c) => {
      const t = String(c == null ? '' : c);
      return /[",\n]/.test(t) ? '"' + t.replace(/"/g, '""') + '"' : t;
    }).join(',')).join('\n');
  }

  root.LBAR = {
    DEFAULT_STYLE: DEFAULT_STYLE,
    PALETTE: PALETTE,
    parseRows: parseRows,
    axisOf: axisOf,
    barH: barH,
    lineV: lineV,
    render: render,
    toCsv: toCsv,
    fmt: fmt,
    fmtNR: fmtNR,
    textW: textW,
    niceAxis: niceAxis,
  };
})(typeof window !== 'undefined' ? window : globalThis);
