/* 3D 散点图内核（Three-axis scatter, 正交投影版）
 *
 * 输入：3 列 —— X / Y / Z，一行一个点
 *   三个变量各占一根轴，点的空间位置就是三个数值；点按行号循环取色。
 *
 * 版式（对齐平台原卡片）
 * ----------------------
 *   白底；三块浅灰面板（左墙 u=0、后墙 v=max、地板 w=0）上铺白色网格；
 *   竖轴（Z）在最左侧、刻度和数字贴左缘；X 沿前下棱走、数字在棱下方；
 *   Y 沿右下棱往右上走、数字在棱外侧；轴线细灰、刻度线短、无图例。
 *
 * 投影（正交，落笔即所见的视角）
 * ----------------------------
 *   sx = u*cosA - v*sinA
 *   sy = -(u*sinA + v*cosA)*sinE - w*cosE
 *   方位角 A（-90~0）：X 往右下、Y 往右上；俯仰角 E（0~60）：抬得越高越像俯视。
 *   深度用视线向量点积算，远的先画，近的盖在上面。
 *
 * 返回纯 SVG 字符串（无 canvas / 无 WebGL，导出即矢量）。
 */
(function (root) {
  'use strict';

  /* 逐点循环配色：取自原卡片点的观感（蓝/红/橙/青/紫/绿/粉/橄榄/深蓝/黑） */
  const PALETTE = ['#4E79A7', '#E15759', '#F28E2B', '#76B7B2', '#7B6FD0',
    '#59A14F', '#D37295', '#B6992D', '#1F4E79', '#2B2B2B'];

  const DEFAULT_STYLE = {
    width: 660, height: 500,
    /* 视角 */
    azim: -30, elev: 12, zoom: 1, zScale: 1.2,
    /* 字 */
    font: 'Arial', baseSize: 12, tickColor: '#3d3d3d',
    title: '', titleOn: false, titleSize: 17, titleColor: '#1c2230', titleBold: true,
    /* 点 */
    dotR: 5, dotAlpha: 1, dotStrokeW: 0, dotStroke: '#ffffff', dotPersp: 0,
    colorMode: 'cycle', color: '#4e79a7',
    /* 面板与网格 */
    paneColor: '#eceef2', floorColor: '#f7f8fa',
    gridOn: true, gridColor: '#ffffff', gridW: 1.1,
    axisColor: '#9aa0ad', axisW: 1, tickLen: 4, tickW: 1, tickDir: 'out',
    /* 轴标题 */
    xTitle: '', yTitle: '', zTitle: '',
    axisTitleSize: 13, axisTitleColor: '#3d3d3d',
    /* 范围：留空即按数据自动取整齐档 */
    xMin: '', xMax: '', xStep: '',
    yMin: '', yMax: '', yStep: '',
    zMin: '', zMax: '', zStep: '',
    bg: '#ffffff',
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function fam(f) {
    if (!f || f === 'Arial') return '"Arial", "Helvetica Neue", "Liberation Sans", "Microsoft YaHei", sans-serif';
    if (f === 'Times') return '"Times New Roman", "Nimbus Roman", "Songti SC", "SimSun", serif';
    return '"' + f + '", "Arial", sans-serif';
  }
  function T(x, y, s, o) {
    o = o || {};
    const ang = o.rotate
      ? ' transform="rotate(' + (+o.rotate).toFixed(1) + ' ' + (+x).toFixed(1) + ' ' + (+y).toFixed(1) + ')"' : '';
    return '<text x="' + (+x).toFixed(1) + '" y="' + (+y).toFixed(1) + '"'
      + ' font-family="' + esc(fam(o.font)) + '" font-size="' + (o.size || 10) + '"'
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
  function trim(s) {
    if (s.indexOf('.') >= 0) s = s.replace(/0+$/, '').replace(/\.$/, '');
    return s === '-0' ? '0' : s;
  }
  function fmt(v) {
    const a = Math.abs(v);
    if (a >= 1e5) return String(Math.round(v));
    let s;
    if (Math.abs(v - Math.round(v)) < 1e-9) s = String(Math.round(v));
    else if (a >= 1) s = v.toFixed(2);
    else s = v.toFixed(3);
    return trim(s);
  }
  /* 字符宽度粗估（Arial 系）：用来算左侧 / 右侧留白，别让数字被画布切掉 */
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

  /* ---------------- 数据 ---------------- */
  function parseRows(rows) {
    if (!rows || !rows.length) throw new Error('表是空的');
    let start = 0;
    /* 首行是列名（任一格不是数字）就跳过 */
    const head = rows[0] || [];
    if (head.slice(0, 3).some((c) => num(c) == null && String(c == null ? '' : c).trim() !== '')) start = 1;
    const pts = [];
    let skipped = 0;
    for (let i = start; i < rows.length; i++) {
      const r = rows[i] || [];
      const x = num(r[0]), y = num(r[1]), z = num(r[2]);
      if (x == null || y == null || z == null) { skipped++; continue; }
      pts.push({ x: x, y: y, z: z, i0: i + 1 });
    }
    if (!pts.length) throw new Error('前三列必须是数字：X / Y / Z');
    const xs = pts.map((p) => p.x), ys = pts.map((p) => p.y), zs = pts.map((p) => p.z);
    return {
      pts: pts, n: pts.length, skipped: skipped,
      xMin: Math.min.apply(null, xs), xMax: Math.max.apply(null, xs),
      yMin: Math.min.apply(null, ys), yMax: Math.max.apply(null, ys),
      zMin: Math.min.apply(null, zs), zMax: Math.max.apply(null, zs),
    };
  }

  /* 整齐步长：跨度落在 4~8 段最顺眼 */
  function niceStep(span, target) {
    target = target || 6;
    if (!(span > 0)) return 1;
    const raw = span / target;
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const cands = [1, 2, 2.5, 5, 10];
    let best = cands[0], bestErr = Infinity;
    for (const c of cands) {
      const s = c * mag;
      const err = Math.abs(span / s - target);
      if (err < bestErr) { bestErr = err; best = s; }
    }
    return best;
  }
  /* 一根轴的范围与步长：手动优先，缺哪项补哪项 */
  function axisRange(vmin, vmax, sMin, sMax, sStep, target) {
    const mn = num(sMin), mx = num(sMax), st = num(sStep);
    let lo = mn == null ? Math.min(0, vmin) : mn;
    let hi = mx == null ? Math.max(0, vmax) : mx;
    if (!(hi > lo)) hi = lo + 1;
    let step = st;
    if (step == null) {
      const span = hi - lo;
      step = span <= 12 && Math.abs(span / Math.round(span) - 1) < 1e-9 && Math.round(span) <= 12
        ? 1 : niceStep(span, target || 6);
      if (mn == null) lo = Math.floor(lo / step + 1e-9) * step;
      if (mx == null) hi = Math.ceil(hi / step - 1e-9) * step;
      if (!(hi > lo)) hi = lo + step;
    }
    if (step <= 0) step = 1;
    const ticks = [];
    const nT = Math.min(60, Math.floor((hi - lo) / step + 1e-9) + 1);
    for (let i = 0; i < nT; i++) ticks.push(+(lo + i * step).toFixed(10));
    return { lo: lo, hi: hi, step: step, ticks: ticks };
  }

  /* ---------------- 投影 ---------------- */
  function makeCam(s) {
    const A = (+s.azim) * Math.PI / 180;
    const E = Math.max(1, Math.min(80, +s.elev)) * Math.PI / 180;
    const ca = Math.cos(A), sa = Math.sin(A), se = Math.sin(E), ce = Math.cos(E);
    return {
      ca: ca, sa: sa, se: se, ce: ce,
      /* 视图向量（朝屏幕里）：越大越远 */
      view: [sa * ce, ca * ce, -se],
      zs: Math.max(0.5, Math.min(2.2, +(s.zScale || 1.1))),
    };
  }
  function pj(cam, u, v, w) {
    /* zs = 竖轴相对水平轴的伸长比：只改视觉比例（同 matplotlib 的 box aspect），
     * 不改数据映射，刻度仍按各自范围线性分 */
    return [u * cam.ca - v * cam.sa, -(u * cam.sa + v * cam.ca) * cam.se - w * cam.zs * cam.ce];
  }

  function render(d, style) {
    const s = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(320, +s.width || 720), H = Math.max(300, +s.height || 520);
    const fs = +s.baseSize || 12;
    const cam = makeCam(s);
    const ar = axisRange(d.xMin, d.xMax, s.xMin, s.xMax, s.xStep);
    const br = axisRange(d.yMin, d.yMax, s.yMin, s.yMax, s.yStep);
    const cr = axisRange(d.zMin, d.zMax, s.zMin, s.zMax, s.zStep);
    const x0 = ar.lo, xs = ar.hi - ar.lo;
    const y0 = br.lo, ys = br.hi - br.lo;
    const z0 = cr.lo, zs = cr.hi - cr.lo;

    /* 归一化 → 单位立方 → 投影（先量边界再定缩放） */
    const N = (x, y, z) => [(x - x0) / xs, (y - y0) / ys, (z - z0) / zs];
    const corners = [];
    for (let i = 0; i < 8; i++) {
      const u = i & 1 ? 1 : 0, v = i & 2 ? 1 : 0, w = i & 4 ? 1 : 0;
      const p = pj(cam, u, v, w);
      corners.push([p[0], p[1]]);
    }
    const xsx = corners.map((c) => c[0]), ysy = corners.map((c) => c[1]);
    const bx0 = Math.min.apply(null, xsx), bx1 = Math.max.apply(null, xsx);
    const by0 = Math.min.apply(null, ysy), by1 = Math.max.apply(null, ysy);

    /* 留白：左给 Z 刻度+标题，右给 Y 刻度+标题，下给 X 刻度+标题 */
    const zLabW = Math.max.apply(null, cr.ticks.map((t) => textW(fmt(t), fs)));
    const yLabW = Math.max.apply(null, br.ticks.map((t) => textW(fmt(t), fs)));
    const aTs = +s.axisTitleSize || fs;
    const mL = (s.zTitle ? +s.axisTitleSize + 8 : 0) + zLabW + s.tickLen + 8;
    const mR = yLabW + s.tickLen + 10 + (s.yTitle ? aTs + 6 : 0);
    const titleH = s.titleOn && s.title ? (+s.titleSize || 17) * 1.5 : 0;
    const mT = 12 + titleH;
    const mB = fs * 1.35 + s.tickLen + 6 + (s.xTitle ? aTs * 1.5 : 0);
    const availW = W - mL - mR, availH = H - mT - mB;
    const bw = bx1 - bx0 || 1, bh = by1 - by0 || 1;
    const k = Math.min(availW / bw, availH / bh) * (Math.max(0.3, Math.min(2.5, +s.zoom || 1)));
    const ox = mL + (availW - bw * k) / 2 - bx0 * k;
    const oy = mT + (availH - bh * k) / 2 - by0 * k;
    /* 单位立方坐标 → 屏幕 */
    const P = (u, v, w) => {
      const p = pj(cam, u, v, w);
      return [ox + p[0] * k, oy + p[1] * k];
    };
    const PT = (x, y, z) => {
      const n = N(x, y, z);
      return P(n[0], n[1], n[2]);
    };
    const pt = (a) => a[0].toFixed(1) + ',' + a[1].toFixed(1);

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(s.font)) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="' + esc(s.bg) + '"/>');

    /* 1) 三块面板：远处先画（地板 → 左墙 → 后墙） */
    const paneFloor = [P(0, 0, 0), P(1, 0, 0), P(1, 1, 0), P(0, 1, 0)];
    const paneLeft = [P(0, 0, 0), P(0, 1, 0), P(0, 1, 1), P(0, 0, 1)];
    const paneBack = [P(0, 1, 0), P(1, 1, 0), P(1, 1, 1), P(0, 1, 1)];
    const poly = (pts, fill) => '<polygon points="' + pts.map(pt).join(' ')
      + '" fill="' + esc(fill) + '" stroke="none"/>';
    out.push(poly(paneFloor, s.floorColor || s.paneColor));
    out.push(poly(paneLeft, s.paneColor));
    out.push(poly(paneBack, s.paneColor));

    /* 2) 网格：每块面板上按刻度铺线（白线，浅于面板） */
    if (s.gridOn) {
      const gC = esc(s.gridColor), gW = +s.gridW || 1;
      /* 一条线要写成 x1/y1/x2/y2 四个数：把投影点拆开，别整串塞进 x1 */
      const gl = (a, b) => '<line x1="' + a[0].toFixed(1) + '" y1="' + a[1].toFixed(1)
        + '" x2="' + b[0].toFixed(1) + '" y2="' + b[1].toFixed(1) + '" stroke="' + gC
        + '" stroke-width="' + gW + '"/>';
      /* 地板：沿 X 与沿 Y 两组线 */
      ar.ticks.forEach((t) => out.push(gl(P((t - x0) / xs, 0, 0), P((t - x0) / xs, 1, 0))));
      br.ticks.forEach((t) => out.push(gl(P(0, (t - y0) / ys, 0), P(1, (t - y0) / ys, 0))));
      /* 水平网格：每个 Z 刻度在地板上一条、在后墙上一条 */
      cr.ticks.forEach((t) => {
        const w = (t - z0) / zs;
        out.push(gl(P(0, 1, w), P(1, 1, w)));
        out.push(gl(P(0, 0, w), P(0, 1, w)));
      });
      /* 竖线：后墙上沿 X 铺、左墙上沿 Y 铺 */
      ar.ticks.forEach((t) => out.push(gl(P((t - x0) / xs, 1, 0), P((t - x0) / xs, 1, 1))));
      br.ticks.forEach((t) => out.push(gl(P(0, (t - y0) / ys, 0), P(0, (t - y0) / ys, 1))));
    }

    /* 3) 轴与刻度：竖轴（左前棱）、X（前下棱）、Y（右下棱） */
    const aC = esc(s.axisColor), aW = +s.axisW || 1;
    const tl = +s.tickLen || 4, tw = +s.tickW || 1;
    const fsz = fs;
    const line = (a, b, col, w) => '<line x1="' + a[0].toFixed(1) + '" y1="' + a[1].toFixed(1)
      + '" x2="' + b[0].toFixed(1) + '" y2="' + b[1].toFixed(1) + '" stroke="' + (col || aC)
      + '" stroke-width="' + (w || aW) + '" stroke-linecap="round"/>';

    /* 竖轴在 (0,0) 棱上，从地到顶 */
    out.push(line(P(0, 0, 0), P(0, 0, 1), aC, aW));
    /* X 轴：前下棱 (0,0,0)→(1,0,0) */
    out.push(line(P(0, 0, 0), P(1, 0, 0), aC, aW));
    /* Y 轴：右下棱 (1,0,0)→(1,1,0) */
    out.push(line(P(1, 0, 0), P(1, 1, 0), aC, aW));

    /* Z 刻度：向左（-x）画短横 */
    cr.ticks.forEach((t) => {
      const w = (t - z0) / zs;
      const p = P(0, 0, w);
      out.push(line([p[0], p[1]], [p[0] - tl, p[1]], aC, tw));
      out.push(T(p[0] - tl - 4, p[1] + fsz * 0.34, fmt(t), {
        size: fsz, fill: s.tickColor, anchor: 'end', font: s.font,
      }));
    });
    /* X 刻度：沿棱的垂直方向往下偏，数字贴棱下方 */
    const xDir = [P(1, 0, 0)[0] - P(0, 0, 0)[0], P(1, 0, 0)[1] - P(0, 0, 0)[1]];
    const xLen = Math.hypot(xDir[0], xDir[1]) || 1;
    const xPerp = [xDir[1] / xLen, -xDir[0] / xLen];
    const xSign = xPerp[1] > 0 ? 1 : -1;   /* 取朝下的一侧 */
    ar.ticks.forEach((t) => {
      const u = (t - x0) / xs;
      const p = P(u, 0, 0);
      out.push(line([p[0], p[1]], [p[0] + xPerp[0] * xSign * tl, p[1] + xPerp[1] * xSign * tl], aC, tw));
      out.push(T(p[0] + xPerp[0] * xSign * (tl + 3), p[1] + xPerp[1] * xSign * (tl + 3) + fsz * 0.34, fmt(t), {
        size: fsz, fill: s.tickColor, anchor: 'middle', font: s.font,
      }));
    });
    /* Y 刻度：沿右下棱，垂直往外偏 */
    const yA = P(1, 0, 0), yB = P(1, 1, 0);
    const yDir = [yB[0] - yA[0], yB[1] - yA[1]];
    const yLen = Math.hypot(yDir[0], yDir[1]) || 1;
    const yPerp = [yDir[1] / yLen, -yDir[0] / yLen];
    const ySign = yPerp[0] > 0 ? 1 : -1;   /* 取朝右的一侧 */
    br.ticks.forEach((t) => {
      const v = (t - y0) / ys;
      const p = P(1, v, 0);
      out.push(line([p[0], p[1]], [p[0] + yPerp[0] * ySign * tl, p[1] + yPerp[1] * ySign * tl], aC, tw));
      /* 沿轴再窜 0.6em：否则 x 轴最后一个刻度和 y 轴的 0 会挨成「80」 */
      const o = tl + 8, sh = fsz * 0.7;
      out.push(T(p[0] + yPerp[0] * ySign * o + yDir[0] / yLen * sh,
        p[1] + yPerp[1] * ySign * o + yDir[1] / yLen * sh + fsz * 0.34, fmt(t), {
        size: fsz, fill: s.tickColor, anchor: 'start', font: s.font,
      }));
    });

    /* 4) 轴标题（默认关闭，原卡片没有） */
    if (s.zTitle) {
      const p0 = P(0, 0, 0), p1 = P(0, 0, 1);
      out.push(T((p0[0] + p1[0]) / 2 - zLabW - tl - 14, (p0[1] + p1[1]) / 2, s.zTitle, {
        size: aTs, fill: s.axisTitleColor || s.tickColor, anchor: 'middle', font: s.font, rotate: -90,
      }));
    }
    if (s.xTitle) {
      const p0 = P(0, 0, 0), p1 = P(1, 0, 0);
      const ang = Math.atan2(p1[1] - p0[1], p1[0] - p0[0]) * 180 / Math.PI;
      out.push(T((p0[0] + p1[0]) / 2 + xPerp[0] * xSign * 0,
        (p0[1] + p1[1]) / 2 + fsz * 1.35 + aTs * 1.1 + tl, s.xTitle, {
          size: aTs, fill: s.axisTitleColor || s.tickColor, anchor: 'middle', font: s.font, rotate: ang,
        }));
    }
    if (s.yTitle) {
      const ang = Math.atan2(yB[1] - yA[1], yB[0] - yA[0]) * 180 / Math.PI;
      out.push(T((yA[0] + yB[0]) / 2 + yLabW * 0.9 + 16, (yA[1] + yB[1]) / 2 + aTs * 0.5, s.yTitle, {
        size: aTs, fill: s.axisTitleColor || s.tickColor, anchor: 'middle', font: s.font, rotate: ang,
      }));
    }

    /* 5) 点：按深度从远到近画，近的压在上面 */
    const dots = d.pts.map((p, i) => {
      const n = N(p.x, p.y, p.z);
      const sp = P(n[0], n[1], n[2]);
      const depth = n[0] * cam.view[0] + n[1] * cam.view[1] + n[2] * cam.view[2];
      return { sp: sp, depth: depth, i: i };
    });
    dots.sort((a, b) => b.depth - a.depth);
    const dMin = Math.min.apply(null, dots.map((o) => o.depth));
    const dMax = Math.max.apply(null, dots.map((o) => o.depth));
    const persp = Math.max(0, Math.min(1, +s.dotPersp || 0));
    const alpha = Math.max(0.05, Math.min(1, s.dotAlpha == null ? 1 : +s.dotAlpha));
    const r0 = Math.max(0.8, +s.dotR || 4.2);
    dots.forEach((o) => {
      const col = s.colorMode === 'single' ? (s.color || '#4e79a7')
        : PALETTE[o.i % PALETTE.length];
      const t = dMax > dMin ? (dMax - o.depth) / (dMax - dMin) : 0.5;  /* 1=最近 */
      const r = r0 * (1 - persp * 0.45 + persp * 0.9 * t);
      out.push('<circle cx="' + o.sp[0].toFixed(1) + '" cy="' + o.sp[1].toFixed(1)
        + '" r="' + r.toFixed(2) + '" fill="' + esc(col) + '"'
        + (alpha < 1 ? ' fill-opacity="' + alpha.toFixed(2) + '"' : '')
        + (s.dotStrokeW > 0 ? ' stroke="' + esc(s.dotStroke) + '" stroke-width="' + (+s.dotStrokeW) + '"' : '')
        + '/>');
    });

    /* 6) 标题 */
    if (s.titleOn && s.title) {
      out.push(T(W / 2, 8 + (+s.titleSize || 17) * 0.85, s.title, {
        size: +s.titleSize || 17, fill: s.titleColor, anchor: 'middle', font: s.font,
        weight: s.titleBold ? '700' : '',
      }));
    }

    out.push('</svg>');
    return out.join('');
  }

  function toCsv(d, style) {
    const s = Object.assign({}, DEFAULT_STYLE, style || {});
    const rows = [['row', 'X', 'Y', 'Z', 'Color']];
    d.pts.forEach((p, i) => {
      rows.push([p.i0, p.x, p.y, p.z,
        s.colorMode === 'single' ? (s.color || '#4e79a7') : PALETTE[i % PALETTE.length]]);
    });
    return rows.map((r) => r.map((c) => {
      const t = String(c == null ? '' : c);
      return /[",\n]/.test(t) ? '"' + t.replace(/"/g, '""') + '"' : t;
    }).join(',')).join('\n');
  }

  /* 页面状态行要用同一套范围，避免「状态写的和图上不一样」 */
  function ranges(d, style) {
    const s = Object.assign({}, DEFAULT_STYLE, style || {});
    return {
      x: axisRange(d.xMin, d.xMax, s.xMin, s.xMax, s.xStep),
      y: axisRange(d.yMin, d.yMax, s.yMin, s.yMax, s.yStep),
      z: axisRange(d.zMin, d.zMax, s.zMin, s.zMax, s.zStep),
    };
  }

  root.SC3D = {
    DEFAULT_STYLE: DEFAULT_STYLE,
    PALETTE: PALETTE,
    parseRows: parseRows,
    ranges: ranges,
    render: render,
    toCsv: toCsv,
    fmt: fmt,
    textW: textW,
  };
})(typeof window !== 'undefined' ? window : globalThis);
