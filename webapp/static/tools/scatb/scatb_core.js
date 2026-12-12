/* 基础散点图内核（Basic scatter，Nature 风格白底）
 *
 * 输入：3 列 —— 名称、X、Y（只有 2 列数值时按 X、Y 处理）
 *   每行一个观测；点落在 (X, Y) 上，靠点的分布走向与密集程度判断两变量是否相关。
 *
 * 版式（对齐平台原卡片）
 * ----------------------
 *   白底、浅灰网格、左轴带箭头、只画左/下两条轴；
 *   点默认实心圆，颜色与大小可调；轴范围可自动整刻度或手动指定。
 *
 * 可选叠加：最小二乘拟合线 + r 值标签（默认关闭，保持原卡片素图）。
 * 返回纯 SVG 字符串。
 */
(function (root) {
  'use strict';

  const DEFAULT_STYLE = {
    width: 640, height: 480,
    /* 文本样式 */
    font: 'Arial', baseSize: 12, labelBold: true,
    /* 标题 */
    title: '', titleOn: true, titleSize: 15, titleColor: '#1c2230', titleBold: true,
    /* 图形 */
    ptSize: 10, shape: 'circle', strokeW: 0, strokeColor: '#ffffff', alpha: 1,
    xTitle: 'X Lable', yTitle: 'value', axisTitleSize: 12, axisTitleBold: true,
    gridX: true, gridY: true, tickOn: true, arrowY: true,
    axMode: 'auto',
    xMin: null, xMax: null, xStep: null,
    yMin: null, yMax: null, yStep: null,
    fitOn: false, rLabel: false,
    /* 颜色 */
    color: '#ff3366', gridColor: '#ededed', axisColor: '#8f8f8f',
    textColor: '#1a1a1a', bg: '#ffffff', fitColor: '#4c72b0',
  };

  const SHAPES = {
    circle: '圆', square: '方', triangle: '三角', diamond: '菱形', cross: '十字',
  };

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
    const ang = o.rotate
      ? ' transform="rotate(' + o.rotate + ' ' + (+x).toFixed(1) + ' ' + (+y).toFixed(1) + ')"' : '';
    return '<text x="' + (+x).toFixed(1) + '" y="' + (+y).toFixed(1) + '"'
      + ' font-family="' + esc(fam(o.font)) + '" font-size="' + (o.size || 11) + '"'
      + ' fill="' + (o.fill || '#333') + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + ang + '>' + esc(s) + '</text>';
  }
  function num(v) {
    if (v == null || v === '') return null;
    if (typeof v === 'number') return isFinite(v) ? v : null;
    const s = String(v).trim().replace(/,/g, '');
    if (!/^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$/.test(s)) return null;
    const n = parseFloat(s);
    return isFinite(n) ? n : null;
  }
  function fmt(v, step) {
    if (v == null || !isFinite(v)) return '';
    const d = step ? Math.max(0, Math.min(6, -Math.floor(Math.log10(step)) + (step < 1 ? 0 : 0))) : 0;
    const s = v.toFixed(d);
    return s.replace(/\.?0+$/, (m) => (m.indexOf('.') === 0 ? '' : m));
  }
  /* 1/2/2.5/5/10 取整刻度 */
  function niceStep(range, target) {
    if (!(range > 0)) return 1;
    const raw = range / (target || 6);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const cands = [1, 2, 2.5, 5, 10];
    for (let i = 0; i < cands.length; i++) {
      const s = cands[i] * mag;
      if (s >= raw * 0.999) return s;
    }
    return 10 * mag;
  }
  function axisOf(min, max, fixedMin, fixedMax, fixedStep) {
    let step = fixedStep;
    if (!(step > 0)) step = niceStep(max - min, 6);
    const lo = fixedMin != null ? fixedMin : Math.floor((min - (max - min) * 0.05) / step) * step;
    const hi = fixedMax != null ? fixedMax : Math.ceil((max + (max - min) * 0.05) / step) * step;
    const ticks = [];
    if (step > 0) {
      for (let v = lo; v <= hi + step * 1e-6; v += step) ticks.push(Math.abs(v) < step * 1e-9 ? 0 : v);
    }
    return { lo: lo, hi: hi === lo ? lo + step : hi, step: step, ticks: ticks };
  }

  /* ---------------- 解析 ---------------- */
  function parseRows(rows) {
    if (!rows || !rows.length) throw new Error('没有数据');
    const body = rows.slice().filter((r) => r && r.length);
    if (!body.length) throw new Error('没有数据');

    const nCol = Math.max.apply(null, body.map((r) => r.length));
    const nameCol = nCol >= 3;
    const ix = nameCol ? 1 : 0, iy = nameCol ? 2 : 1;

    const h = body[0] || [];
    const nNum = body.slice(1, 21).filter((r) => num(r[ix]) != null && num(r[iy]) != null).length;
    const hasHead = body.length > 1 && (num(h[ix]) == null || num(h[iy]) == null) && nNum >= 3;
    const head = hasHead ? h : null;
    if (hasHead) body.shift();

    const pts = [];
    let skipped = 0;
    body.forEach((r, i) => {
      const x = num(r[ix]), y = num(r[iy]);
      if (x == null || y == null) { skipped++; return; }
      pts.push({ name: nameCol && r[0] != null ? String(r[0]).trim() : '#' + (i + 1), x: x, y: y });
    });
    if (!pts.length) throw new Error('没有可用的 X/Y 数值对');
    if (pts.length < 2) throw new Error('至少需要 2 个点才能看相关性');

    const xs = pts.map((p) => p.x), ys = pts.map((p) => p.y);
    const n = pts.length;
    const mx = xs.reduce((a, b) => a + b, 0) / n;
    const my = ys.reduce((a, b) => a + b, 0) / n;
    let sxy = 0, sxx = 0, syy = 0;
    for (let i = 0; i < n; i++) {
      const dx = xs[i] - mx, dy = ys[i] - my;
      sxy += dx * dy; sxx += dx * dx; syy += dy * dy;
    }
    const r = (sxx > 0 && syy > 0) ? sxy / Math.sqrt(sxx * syy) : 0;
    const slope = sxx > 0 ? sxy / sxx : 0;
    const intercept = my - slope * mx;

    return {
      pts: pts, n: n, head: head, nameCol: nameCol, skipped: skipped,
      xMin: Math.min.apply(null, xs), xMax: Math.max.apply(null, xs),
      yMin: Math.min.apply(null, ys), yMax: Math.max.apply(null, ys),
      r: r, r2: r * r, slope: slope, intercept: intercept, mx: mx, my: my,
    };
  }

  /* 两列相关系数的 t 检验 p 值（双尾），用不完全 beta 连分数 */
  function betaCf(a, b, x) {
    const MAXIT = 200, EPS = 3e-12, FPMIN = 1e-300;
    let qab = a + b, qap = a + 1, qam = a - 1;
    let c = 1, d = 1 - qab * x / qap;
    if (Math.abs(d) < FPMIN) d = FPMIN;
    d = 1 / d;
    let h = d;
    for (let m = 1; m <= MAXIT; m++) {
      const m2 = 2 * m;
      let aa = m * (b - m) * x / ((qam + m2) * (a + m2));
      d = 1 + aa * d; if (Math.abs(d) < FPMIN) d = FPMIN;
      c = 1 + aa / c; if (Math.abs(c) < FPMIN) c = FPMIN;
      d = 1 / d; h *= d * c;
      aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2));
      d = 1 + aa * d; if (Math.abs(d) < FPMIN) d = FPMIN;
      c = 1 + aa / c; if (Math.abs(c) < FPMIN) c = FPMIN;
      d = 1 / d;
      const del = d * c;
      h *= del;
      if (Math.abs(del - 1) < EPS) break;
    }
    return h;
  }
  function betai(a, b, x) {
    if (x <= 0) return 0;
    if (x >= 1) return 1;
    const lbeta = lgamma(a + b) - lgamma(a) - lgamma(b) + a * Math.log(x) + b * Math.log(1 - x);
    const bt = Math.exp(lbeta);
    if (x < (a + 1) / (a + b + 2)) return bt * betaCf(a, b, x) / a;
    return 1 - bt * betaCf(b, a, 1 - x) / b;
  }
  function lgamma(z) {
    const g = [676.5203681218851, -1259.1392167224028, 771.32342877765313,
      -176.61502916214059, 12.507343278686905, -0.13857109526572012,
      9.9843695780195716e-6, 1.5056327351493116e-7];
    if (z < 0.5) return Math.log(Math.PI / Math.sin(Math.PI * z)) - lgamma(1 - z);
    z -= 1;
    let x = 0.99999999999980993;
    for (let i = 0; i < g.length; i++) x += g[i] / (z + i + 1);
    const t = z + g.length - 0.5;
    return 0.5 * Math.log(2 * Math.PI) + (z + 0.5) * Math.log(t) - t + Math.log(x);
  }
  function pOfR(r, n) {
    if (n < 3) return NaN;
    const df = n - 2;
    const t = r * Math.sqrt(df / Math.max(1e-12, 1 - r * r));
    return betai(df / 2, 0.5, df / (df + t * t));
  }

  /* ---------------- 出图 ---------------- */
  function render(d, style) {
    const s = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(320, +s.width || 640);
    const H = Math.max(260, +s.height || 480);
    const fs = +s.baseSize || 12;
    const showTitle = !!s.titleOn && !!String(s.title || '').trim();

    const mt = showTitle ? 20 + (+s.titleSize || 15) : 16;
    const ml = 52, mr = 26;
    const mb = 24 + fs + (s.xTitle ? 18 : 0);
    const pw = W - ml - mr, ph = H - mt - mb;
    if (pw < 50 || ph < 50) throw new Error('画布太小，调大宽或高');

    const ax = axisOf(d.xMin, d.xMax, s.axMode === 'fixed' ? num(s.xMin) : null,
      s.axMode === 'fixed' ? num(s.xMax) : null, s.axMode === 'fixed' ? num(s.xStep) : null);
    const ay = axisOf(d.yMin, d.yMax, s.axMode === 'fixed' ? num(s.yMin) : null,
      s.axMode === 'fixed' ? num(s.yMax) : null, s.axMode === 'fixed' ? num(s.yStep) : null);
    /* 手动模式下若填反了，交换 */
    if (ax.hi < ax.lo) { const t = ax.lo; ax.lo = ax.hi; ax.hi = t; }
    if (ay.hi < ay.lo) { const t = ay.lo; ay.lo = ay.hi; ay.hi = t; }

    const X = (v) => ml + (v - ax.lo) / (ax.hi - ax.lo) * pw;
    const Y = (v) => mt + ph - (v - ay.lo) / (ay.hi - ay.lo) * ph;

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(s.font)) + '">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="' + esc(s.bg || '#fff') + '"/>');

    if (showTitle) {
      out.push(T(ml + pw / 2, 20, esc(s.title), {
        size: +s.titleSize || 15, fill: s.titleColor, anchor: 'middle',
        weight: s.titleBold ? '700' : '', font: s.font,
      }));
    }

    /* 网格（浅灰，先画，压在点下面） */
    const gc = esc(s.gridColor);
    if (s.gridY) ay.ticks.forEach((v) => {
      const y = Y(v);
      if (y < mt - 0.5 || y > mt + ph + 0.5) return;
      out.push('<line x1="' + ml + '" y1="' + y.toFixed(1) + '" x2="' + (ml + pw) + '" y2="'
        + y.toFixed(1) + '" stroke="' + gc + '" stroke-width="1"/>');
    });
    if (s.gridX) ax.ticks.forEach((v) => {
      const x = X(v);
      if (x < ml - 0.5 || x > ml + pw + 0.5) return;
      out.push('<line x1="' + x.toFixed(1) + '" y1="' + mt + '" x2="' + x.toFixed(1) + '" y2="'
        + (mt + ph) + '" stroke="' + gc + '" stroke-width="1"/>');
    });

    /* 轴：左 + 下，带刻度；左轴顶端加箭头 */
    const ac = esc(s.axisColor);
    out.push('<line x1="' + ml + '" y1="' + mt + '" x2="' + ml + '" y2="' + (mt + ph) + '" stroke="' + ac + '" stroke-width="1"/>');
    out.push('<line x1="' + ml + '" y1="' + (mt + ph) + '" x2="' + (ml + pw) + '" y2="' + (mt + ph) + '" stroke="' + ac + '" stroke-width="1"/>');
    if (s.arrowY) {
      out.push('<path d="M' + (ml - 5) + ' ' + (mt + 8) + ' L' + ml + ' ' + mt + ' L' + (ml + 5) + ' ' + (mt + 8)
        + ' Z" fill="' + ac + '"/>');
    }

    const tw = s.labelBold ? '700' : '';
    if (s.tickOn) {
      ay.ticks.forEach((v) => {
        const y = Y(v);
        if (y < mt - 0.5 || y > mt + ph + 0.5) return;
        out.push('<line x1="' + (ml - 6) + '" y1="' + y.toFixed(1) + '" x2="' + ml + '" y2="' + y.toFixed(1)
          + '" stroke="' + ac + '" stroke-width="1"/>');
      });
      ax.ticks.forEach((v) => {
        const x = X(v);
        if (x < ml - 0.5 || x > ml + pw + 0.5) return;
        out.push('<line x1="' + x.toFixed(1) + '" y1="' + (mt + ph) + '" x2="' + x.toFixed(1) + '" y2="'
          + (mt + ph + 6) + '" stroke="' + ac + '" stroke-width="1"/>');
      });
    }
    ay.ticks.forEach((v) => {
      const y = Y(v);
      if (y < mt - 0.5 || y > mt + ph + 0.5) return;
      out.push(T(ml - 9, y + fs * 0.35, fmt(v, ay.step), {
        size: fs, fill: s.textColor, anchor: 'end', font: s.font, weight: tw,
      }));
    });
    ax.ticks.forEach((v) => {
      const x = X(v);
      if (x < ml - 0.5 || x > ml + pw + 0.5) return;
      out.push(T(x, mt + ph + 9 + fs, fmt(v, ax.step), {
        size: fs, fill: s.textColor, anchor: 'middle', font: s.font, weight: tw,
      }));
    });

    /* 拟合线（可选） */
    if (s.fitOn) {
      out.push('<line x1="' + X(ax.lo).toFixed(1) + '" y1="' + Y(d.intercept + d.slope * ax.lo).toFixed(1)
        + '" x2="' + X(ax.hi).toFixed(1) + '" y2="' + Y(d.intercept + d.slope * ax.hi).toFixed(1)
        + '" stroke="' + esc(s.fitColor) + '" stroke-width="1.6" stroke-dasharray="6 4"/>');
    }

    /* 散点 */
    const r = Math.max(1, +s.ptSize || 8);
    const fill = esc(s.color);
    const sw = Math.max(0, +s.strokeW || 0);
    const sop = Math.max(0.15, Math.min(1, +s.alpha || 1));
    d.pts.forEach((p) => {
      const cx = X(p.x), cy = Y(p.y);
      const ex = ' cx="' + cx.toFixed(1) + '" cy="' + cy.toFixed(1) + '" fill="' + fill
        + '" fill-opacity="' + sop + '"' + (sw > 0 ? ' stroke="' + esc(s.strokeColor) + '" stroke-width="' + sw + '"' : '');
      if (s.shape === 'square') {
        const a = r * 0.92;
        out.push('<rect x="' + (cx - a).toFixed(1) + '" y="' + (cy - a).toFixed(1) + '" width="' + (2 * a).toFixed(1)
          + '" height="' + (2 * a).toFixed(1) + '" fill="' + fill + '" fill-opacity="' + sop + '"'
          + (sw > 0 ? ' stroke="' + esc(s.strokeColor) + '" stroke-width="' + sw + '"' : '') + '/>');
      } else if (s.shape === 'triangle') {
        const h = r * 1.1;
        out.push('<path d="M' + cx.toFixed(1) + ' ' + (cy - h).toFixed(1) + ' L' + (cx + h * 0.95).toFixed(1) + ' '
          + (cy + h * 0.7).toFixed(1) + ' L' + (cx - h * 0.95).toFixed(1) + ' ' + (cy + h * 0.7).toFixed(1)
          + ' Z" fill="' + fill + '" fill-opacity="' + sop + '"'
          + (sw > 0 ? ' stroke="' + esc(s.strokeColor) + '" stroke-width="' + sw + '"' : '') + '/>');
      } else if (s.shape === 'diamond') {
        const h = r * 1.15;
        out.push('<path d="M' + cx.toFixed(1) + ' ' + (cy - h).toFixed(1) + ' L' + (cx + h).toFixed(1) + ' ' + cy.toFixed(1)
          + ' L' + cx.toFixed(1) + ' ' + (cy + h).toFixed(1) + ' L' + (cx - h).toFixed(1) + ' ' + cy.toFixed(1)
          + ' Z" fill="' + fill + '" fill-opacity="' + sop + '"'
          + (sw > 0 ? ' stroke="' + esc(s.strokeColor) + '" stroke-width="' + sw + '"' : '') + '/>');
      } else if (s.shape === 'cross') {
        out.push('<path d="M' + cx.toFixed(1) + ' ' + (cy - r).toFixed(1) + ' L' + cx.toFixed(1) + ' ' + (cy + r).toFixed(1)
          + ' M' + (cx - r).toFixed(1) + ' ' + cy.toFixed(1) + ' L' + (cx + r).toFixed(1) + ' ' + cy.toFixed(1)
          + '" stroke="' + fill + '" stroke-width="' + Math.max(1.4, r * 0.32).toFixed(1)
          + '" stroke-opacity="' + sop + '" stroke-linecap="round"/>');
      } else {
        out.push('<circle' + ex + ' r="' + r.toFixed(2) + '"/>');
      }
    });

    /* r 值标签（可选） */
    if (s.rLabel) {
      out.push(T(ml + pw - 6, mt + fs + 4, 'r = ' + d.r.toFixed(3), {
        size: fs, fill: s.textColor, anchor: 'end', font: s.font, weight: tw,
      }));
    }

    /* 轴标题 */
    if (s.xTitle) {
      out.push(T(ml + pw / 2, H - 6, esc(s.xTitle), {
        size: +s.axisTitleSize || 12, fill: s.textColor, anchor: 'middle',
        weight: s.axisTitleBold ? '700' : '', font: s.font,
      }));
    }
    if (s.yTitle) {
      const cx = 14, cy = mt + ph / 2;
      out.push(T(cx, cy, esc(s.yTitle), {
        size: +s.axisTitleSize || 12, fill: s.textColor, anchor: 'middle',
        weight: s.axisTitleBold ? '700' : '', font: s.font, rotate: -90,
      }));
    }

    out.push('</svg>');
    return out.join('');
  }

  function toCsv(d) {
    const rows = [['Name', 'X', 'Y']];
    d.pts.forEach((p) => rows.push([p.name, p.x, p.y]));
    return rows.map((r) => r.map((c) => {
      const t = String(c == null ? '' : c);
      return /[",\n]/.test(t) ? '"' + t.replace(/"/g, '""') + '"' : t;
    }).join(',')).join('\n');
  }

  root.SCB = {
    DEFAULT_STYLE: DEFAULT_STYLE,
    SHAPES: SHAPES,
    parseRows: parseRows,
    pOfR: pOfR,
    render: render,
    toCsv: toCsv,
  };
})(typeof window !== 'undefined' ? window : globalThis);
