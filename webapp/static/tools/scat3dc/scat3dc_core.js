/* 三维散点图·色阶与尺寸（3D scatter with colour classes, bubble size, three-plane shadow）
 *
 * 输入：5 列 —— X / Y / Z / Color / Size（后两列可省）
 *   X/Y/Z 决定点的空间位置；Color 决定落在哪一档颜色；Size 决定气泡半径。
 *
 * 版式（对齐平台原卡片「三维散点图」）
 * ----------------------------------
 *   整幅是上蓝下橄榄的竖向渐变，三面墙只画白色网格、不填色；
 *   三根轴线是深灰实线（Y 沿左下棱、X 沿右下棱、Z 沿右侧竖棱），刻度短线朝外；
 *   气泡实心、五档配色、浅灰 1px 描边；三面墙上各有一层小点，是同一批点在三个
 *   坐标面上的投影（地板红、左墙绿、右墙蓝）；右下角是「区间 - 色块」图例。
 *
 * 相机
 * ----
 *   原卡片是透视（近大远小），不能转动。下面这个 3×4 矩阵是从原图六条可见棱的
 *   像素坐标反解出来的，视角固定；改画布尺寸时按 660×660 设计稿等比缩放，
 *   所以图不会变形。
 *
 * 返回纯 SVG 字符串（无 canvas / 无 WebGL，导出即矢量）。
 */
(function (root) {
  'use strict';

  /* 投影矩阵：p = M·[u,v,w,1]ᵀ，屏幕 x = p0/p3、y = p1/p3；p3 越小越靠前 */
  const MAT = [
    -226.02138, 121.18416, -15.45851, 296.39693,
    -45.37860, -36.74235, -249.91237, 390.56544,
    -0.24612, -0.19928, -0.04925, 1.00000,
  ];

  /* 五档配色：低 → 高，取自原卡片图例色块实测像素 */
  const PALETTE = ['#0761dd', '#815d9b', '#fa5858', '#de3232', '#c10b0b'];

  const DW = 660, DH = 660;   /* 设计稿尺寸，缩放都以它为准 */

  const DEFAULT_STYLE = {
    width: DW, height: DH,
    /* 背景 */
    bgMode: 'grad', bg1: '#15a6ea', bg2: '#8b8b73', bg: '#ffffff',
    /* 点 */
    colors: PALETTE.slice(),
    bubbleStroke: '#ccd2dc', bubbleStrokeW: 1, dotAlpha: 1,
    sizeK: 1.26, sizeByRange: true, sizeMin: 3.8, sizeMax: 11.5, sortMode: 'row',
    /* 阴影（三面投影） */
    shadowOn: true,
    shadowFloor: true, shadowWallV: true, shadowWallU: true,
    shadowFloorColor: '#ff0000', shadowWallVColor: '#00e000', shadowWallUColor: '#0000ff',
    shadowR: 1.9,
    /* 字 */
    font: 'Arial', baseSize: 11, tickColor: '#2b2b2b',
    title: '', titleOn: false, titleSize: 17, titleColor: '#1c2230', titleBold: true,
    /* 轴 */
    xTitle: 'X', yTitle: 'Y', zTitle: 'Z',
    axisTitleSize: 12.5, axisTitleColor: '#2b2b2b',
    axisColor: '#3b4448', axisW: 1.8, tickOn: true, tickLen: 7, tickW: 1.3,
    gridOn: true, gridColor: '#ffffff', gridAlpha: 0.45, gridW: 1.05,
    xMin: '', xMax: '', xStep: '',
    yMin: '', yMax: '', yStep: '',
    zMin: '', zMax: '', zStep: '',
    /* 图例 */
    legendOn: true, legendSize: 10, legendDec: 5, legendPos: 'br',
  };

  /* ---------------- 小工具 ---------------- */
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
    return '<text x="' + (+x).toFixed(1) + '" y="' + (+y).toFixed(1) + '"'
      + ' font-family="' + esc(fam(o.font)) + '" font-size="' + (o.size || 11) + '"'
      + ' fill="' + (o.fill || '#333') + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + '>' + esc(s) + '</text>';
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
  /* 千分位：Z 轴原卡片写 6,000 */
  function fmtGroup(v) {
    const s = fmt(v);
    const p = s.split('.');
    p[0] = p[0].replace(/\B(?=(\d{3})+(?!\d))/g, ',');
    return p.join('.');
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

  /* ---------------- 投影 ---------------- */
  function P(u, v, w) {
    const dn = MAT[8] * u + MAT[9] * v + MAT[10] * w + MAT[11];
    return {
      x: (MAT[0] * u + MAT[1] * v + MAT[2] * w + MAT[3]) / dn,
      y: (MAT[4] * u + MAT[5] * v + MAT[6] * w + MAT[7]) / dn,
      d: dn,
    };
  }
  const A = () => P(1, 0, 0);    /* 左前下 */
  const Ap = () => P(1, 0, 1);   /* 左前上 */
  const C = () => P(0, 1, 0);    /* 右后下（Z 轴脚） */
  const Cp = () => P(0, 1, 1);   /* 右后上 */
  const F = () => P(1, 1, 0);    /* 最前下角 */
  const D = () => P(0, 0, 0);    /* 最远下角 */
  const Dp = () => P(0, 0, 1);   /* 最远上角 */

  /* ---------------- 数据 ---------------- */
  function parseRows(rows) {
    if (!rows || !rows.length) throw new Error('表是空的');
    let start = 0;
    const head = rows[0] || [];
    if (head.slice(0, 3).some((c) => num(c) == null && String(c == null ? '' : c).trim() !== '')) start = 1;

    const pts = [];
    let skipped = 0;
    for (let i = start; i < rows.length; i++) {
      const r = rows[i] || [];
      const x = num(r[0]), y = num(r[1]), z = num(r[2]);
      if (x == null || y == null || z == null) { skipped++; continue; }
      const c = num(r[3]);
      const s = num(r[4]);
      pts.push({ x: x, y: y, z: z, c: c, s: s, i0: i });
    }
    if (!pts.length) throw new Error('没有一行凑齐 X / Y / Z 三个数字');

    const cs = pts.filter((p) => p.c != null).map((p) => p.c);
    const ss = pts.filter((p) => p.s != null).map((p) => p.s);
    const d = {
      pts: pts, n: pts.length, skipped: skipped,
      hasColor: cs.length >= Math.max(2, pts.length * 0.5),
      hasSize: ss.length >= Math.max(2, pts.length * 0.5),
      xMin: Math.min.apply(null, pts.map((p) => p.x)),
      xMax: Math.max.apply(null, pts.map((p) => p.x)),
      yMin: Math.min.apply(null, pts.map((p) => p.y)),
      yMax: Math.max.apply(null, pts.map((p) => p.y)),
      zMin: Math.min.apply(null, pts.map((p) => p.z)),
      zMax: Math.max.apply(null, pts.map((p) => p.z)),
      cMin: cs.length ? Math.min.apply(null, cs) : 0,
      cMax: cs.length ? Math.max.apply(null, cs) : 1,
      sMin: ss.length ? Math.min.apply(null, ss) : 1,
      sMax: ss.length ? Math.max.apply(null, ss) : 1,
      nBin: 5,
    };
    /* 五段等宽的边界（原卡片 8 → 24.8 分成 5 段，每段 3.36） */
    d.edges = [];
    for (let i = 0; i <= d.nBin; i++) {
      d.edges.push(d.cMin + (d.cMax - d.cMin) * i / d.nBin);
    }
    return d;
  }

  /* 一档一步的整齐刻度 */
  function niceAxis(min, max, want) {
    want = want || 5;
    if (!(max > min)) { max = min + 1; }
    const raw = (max - min) / want;
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    let step = mag * 10;
    const cands = [1, 2, 2.5, 5, 10];
    for (let i = 0; i < cands.length; i++) {
      if (cands[i] * mag >= raw - 1e-9) { step = cands[i] * mag; break; }
    }
    let lo = Math.floor(min / step + 1e-9) * step;
    let hi = Math.ceil(max / step - 1e-9) * step;
    /* 下界离 0 不远就直接从 0 起（原卡片 Z 轴数据 1613~5140 也画成 0~6000） */
    if (lo > 0 && lo <= (hi - lo) * 0.35) lo = 0;
    if (hi < 0 && -hi <= (hi - lo) * 0.35) hi = 0;
    return { min: lo, max: hi, step: step };
  }
  /* 手填的最小 / 最大值 / 步长各自独立生效，留空的走自动档 */
  function axisOf(dMin, dMax, sMin, sMax, sStep) {
    const auto = niceAxis(dMin, dMax);
    const lo = num(sMin), hi = num(sMax), sp = num(sStep);
    const min = lo == null ? auto.min : lo;
    let max = hi == null ? auto.max : hi;
    if (!(max > min)) max = min + (auto.max - auto.min || 1);
    const step = (sp && sp > 0) ? sp
      : ((lo == null && hi == null) ? auto.step : niceAxis(min, max).step);
    return { min: min, max: max, step: step };
  }
  function ranges(d, style) {
    const s = Object.assign({}, DEFAULT_STYLE, style || {});
    return {
      x: axisOf(d.xMin, d.xMax, s.xMin, s.xMax, s.xStep),
      y: axisOf(d.yMin, d.yMax, s.yMin, s.yMax, s.yStep),
      z: axisOf(d.zMin, d.zMax, s.zMin, s.zMax, s.zStep),
    };
  }
  function ticksOf(r) {
    const out = [];
    const n = Math.round((r.max - r.min) / r.step);
    for (let i = 0; i <= n; i++) out.push(r.min + i * r.step);
    return out;
  }

  /* ---------------- 画图 ---------------- */
  function render(d, style) {
    const s = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(360, +s.width || DW);
    const H = Math.max(360, +s.height || DH);
    const k = Math.min(W / DW, H / DH);
    const tx = (W - DW * k) / 2, ty = (H - DH * k) / 2;
    const fs = Math.max(6, +s.baseSize || 11);
    const aTs = Math.max(6, +s.axisTitleSize || 12.5);
    const R = ranges(d, s);
    const ux = ticksOf(R.x), uy = ticksOf(R.y), uz = ticksOf(R.z);
    const NU = (x) => (x - R.x.min) / (R.x.max - R.x.min || 1);
    const NV = (y) => (y - R.y.min) / (R.y.max - R.y.min || 1);
    const NW = (z) => (z - R.z.min) / (R.z.max - R.z.min || 1);
    const out = [];

    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '">');
    out.push('<defs><linearGradient id="s3dc-bg" x1="0" y1="0" x2="0" y2="1">'
      + '<stop offset="0" stop-color="' + esc(s.bg1) + '"/>'
      + '<stop offset="1" stop-color="' + esc(s.bg2) + '"/></linearGradient></defs>');
    out.push('<rect width="' + W + '" height="' + H + '" fill="'
      + (s.bgMode === 'grad' ? 'url(#s3dc-bg)' : esc(s.bg)) + '"/>');
    out.push('<g transform="translate(' + tx.toFixed(2) + ',' + ty.toFixed(2)
      + ') scale(' + k.toFixed(4) + ')">');

    /* 1) 三面墙的网格：白线，不填色 */
    if (s.gridOn) {
      const gcol = s.gridColor, gw = +s.gridW || 1, ga = Math.max(0.05, Math.min(1, +s.gridAlpha));
      const seg = (p, q) => '<line x1="' + p.x.toFixed(1) + '" y1="' + p.y.toFixed(1)
        + '" x2="' + q.x.toFixed(1) + '" y2="' + q.y.toFixed(1)
        + '" stroke="' + esc(gcol) + '" stroke-width="' + gw + '" stroke-opacity="' + ga.toFixed(2) + '"/>';
      out.push('<g>');
      /* 左墙 v=0 */
      ux.forEach((t) => out.push(seg(P(NU(t), 0, 0), P(NU(t), 0, 1))));
      uz.forEach((t) => out.push(seg(P(0, 0, NW(t)), P(1, 0, NW(t)))));
      /* 右墙 u=0 */
      uy.forEach((t) => out.push(seg(P(0, NV(t), 0), P(0, NV(t), 1))));
      uz.forEach((t) => out.push(seg(P(0, 0, NW(t)), P(0, 1, NW(t)))));
      /* 地板 w=0 */
      ux.forEach((t) => out.push(seg(P(NU(t), 0, 0), P(NU(t), 1, 0))));
      uy.forEach((t) => out.push(seg(P(0, NV(t), 0), P(1, NV(t), 0))));
      out.push('</g>');
    }

    /* 2) 三面投影（阴影）：同一批点按坐标面压扁，各自一种颜色 */
    if (s.shadowOn) {
      const r = Math.max(0.5, +s.shadowR || 1.9);
      const layer = (u, v, w, col) => {
        const buf = [];
        d.pts.forEach((p) => {
          const q = P(u != null ? u : NU(p.x), v != null ? v : NV(p.y), w != null ? w : NW(p.z));
          buf.push('<circle cx="' + q.x.toFixed(1) + '" cy="' + q.y.toFixed(1) + '" r="' + r.toFixed(2)
            + '" fill="' + esc(col) + '"/>');
        });
        out.push('<g>' + buf.join('') + '</g>');
      };
      if (s.shadowWallV) layer(null, 0, null, s.shadowWallVColor);   /* 左墙 y=min */
      if (s.shadowWallU) layer(0, null, null, s.shadowWallUColor);   /* 右墙 x=min */
      if (s.shadowFloor) layer(null, null, 0, s.shadowFloorColor);   /* 地板 z=min */
    }

    /* 3) 气泡：按远近排序，远的先画 */
    const cols = (s.colors && s.colors.length) ? s.colors : PALETTE;
    const span = d.cMax - d.cMin;
    const cls = (c) => {
      if (c == null) return -1;
      if (!(span > 0)) return 0;
      const i = Math.floor((c - d.cMin) / span * d.nBin);
      return Math.max(0, Math.min(d.nBin - 1, i));
    };
    const rOf = (p) => {
      const kk = +s.sizeK || 1.26;
      if (!d.hasSize || p.s == null) return Math.max(2, kk * 5);
      if (s.sizeByRange) {
        const t = d.sMax > d.sMin ? (p.s - d.sMin) / (d.sMax - d.sMin) : 0.5;
        return +s.sizeMin + t * (+s.sizeMax - +s.sizeMin);
      }
      return Math.max(1.5, Math.min(24, kk * p.s));
    };
    const alpha = Math.max(0.05, Math.min(1, s.dotAlpha == null ? 1 : +s.dotAlpha));
    const dots = d.pts.map((p) => {
      const q = P(NU(p.x), NV(p.y), NW(p.z));
      return { q: q, p: p };
    });
    if (s.sortMode === 'row') { dots.sort((a, b) => a.p.i0 - b.p.i0); }
    else { dots.sort((a, b) => b.q.d - a.q.d); }
    const sw = +s.bubbleStrokeW || 0;
    out.push('<g>');
    dots.forEach((o) => {
      const ci = d.hasColor ? cls(o.p.c) : 0;
      const col = d.hasColor ? cols[((ci % cols.length) + cols.length) % cols.length] : (cols[0] || PALETTE[0]);
      out.push('<circle cx="' + o.q.x.toFixed(1) + '" cy="' + o.q.y.toFixed(1)
        + '" r="' + rOf(o.p).toFixed(2) + '" fill="' + esc(col) + '"'
        + (alpha < 1 ? ' fill-opacity="' + alpha.toFixed(2) + '"' : '')
        + (sw > 0 ? ' stroke="' + esc(s.bubbleStroke) + '" stroke-width="' + sw + '"' : '')
        + '/>');
    });
    out.push('</g>');

    /* 4) 三根轴 + 刻度 + 数字 */
    const pA = A(), pF = F(), pC = C(), pCp = Cp();
    const axisW = Math.max(0.3, +s.axisW || 1.8);
    const axisCol = s.axisColor;
    const line = (p, q, w, c) => '<line x1="' + p.x.toFixed(1) + '" y1="' + p.y.toFixed(1)
      + '" x2="' + q.x.toFixed(1) + '" y2="' + q.y.toFixed(1)
      + '" stroke="' + esc(c) + '" stroke-width="' + w + '" stroke-linecap="round"/>';
    out.push(line(pA, pF, axisW, axisCol));
    out.push(line(pF, pC, axisW, axisCol));
    out.push(line(pC, pCp, axisW, axisCol));

    /* 轴外法向：取垂直方向里 y 分量为正的那一支（数字在轴下方） */
    const norm = (p, q) => {
      const dx = q.x - p.x, dy = q.y - p.y;
      const L = Math.hypot(dx, dy) || 1;
      let nx = dy / L, ny = -dx / L;
      if (ny < 0) { nx = -nx; ny = -ny; }
      return { x: nx, y: ny };
    };
    const nY = norm(pA, pF);
    const nX = norm(pF, pC);
    const tl = +s.tickLen || 7, tw = Math.max(0.3, +s.tickW || 1.3);
    const tickFmt = (v, g) => (g ? fmtGroup(v) : fmt(v));

    /* Z 轴的数字位置先算出来，X 轴末端（X=0 那一档）跟它撞了就不画 */
    const zLab = uz.map((t) => {
      const q = P(0, 1, NW(t));
      return { q: q, y: q.y + fs * 0.36, x: q.x + tl + fs * 1.15, w: textW(tickFmt(t, true), fs) };
    });

    /* X 轴（沿 前下角 → 右后角） */
    out.push('<g>');
    ux.forEach((t) => {
      const q = P(NU(t), 1, 0);
      if (s.tickOn) out.push(line(q, { x: q.x + nX.x * tl, y: q.y + nX.y * tl }, tw, axisCol));
      const lx = q.x + fs * 2.65, ly = q.y + fs * 0.75;
      let hit = false;
      zLab.forEach((z) => {
        if (Math.abs(ly - z.y) < fs * 0.9 && lx + textW(tickFmt(t), fs) / 2 > z.x - 2
          && lx - textW(tickFmt(t), fs) / 2 < z.x + z.w + 2) hit = true;
      });
      if (hit) return;
      out.push(T(lx, ly, tickFmt(t), {
        size: fs, fill: s.tickColor, anchor: 'middle', font: s.font,
      }));
    });
    out.push('</g>');

    /* Y 轴（沿 左前角 → 前下角） */
    out.push('<g>');
    uy.forEach((t) => {
      const q = P(1, NV(t), 0);
      if (s.tickOn) out.push(line(q, { x: q.x + nY.x * tl, y: q.y + nY.y * tl }, tw, axisCol));
      out.push(T(q.x - fs * 2.05, q.y + fs * 1.35, tickFmt(t), {
        size: fs, fill: s.tickColor, anchor: 'middle', font: s.font,
      }));
    });
    out.push('</g>');

    /* Z 轴（右后竖棱，数字右置、千分位） */
    out.push('<g>');
    zLab.forEach((z) => {
      if (s.tickOn) out.push(line(z.q, { x: z.q.x + tl, y: z.q.y }, tw, axisCol));
      out.push(T(z.x, z.y, tickFmt(uz[zLab.indexOf(z)], true), {
        size: fs, fill: s.tickColor, anchor: 'start', font: s.font,
      }));
    });
    out.push('</g>');

    /* 轴标题 */
    if (s.xTitle) {
      out.push(T(pC.x - 2, pC.y + fs * 6.0, s.xTitle, {
        size: aTs, fill: s.axisTitleColor, anchor: 'middle', font: s.font,
      }));
    }
    if (s.yTitle) {
      const q = { x: pA.x + (pF.x - pA.x) * 0.26, y: pA.y + (pF.y - pA.y) * 0.26 };
      out.push(T(q.x + 4, q.y + fs * 4.7, s.yTitle, {
        size: aTs, fill: s.axisTitleColor, anchor: 'middle', font: s.font,
      }));
    }
    if (s.zTitle) {
      out.push(T(pC.x + fs * 8.2, (pC.y + pCp.y) / 2 - fs * 2.7, s.zTitle, {
        size: aTs, fill: s.axisTitleColor, anchor: 'start', font: s.font,
      }));
    }

    /* 5) 图例：右下一列「区间 - 色块」，高档在上 */
    if (s.legendOn && d.hasColor && span > 0) {
      const lf = Math.max(5, +s.legendSize || 9);
      const dec = Math.max(0, Math.min(8, s.legendDec == null ? 5 : +s.legendDec));
      const swW = lf * 1.55, swH = lf * 1.05, gap = lf * 0.9, rowH = lf * 1.9;
      const right = DW - 7, swX = right - swW;
      const n = d.nBin;
      const top = (s.legendPos === 'tr') ? 26
        : (s.legendPos === 'mr' ? (DH - ((n - 1) * rowH + swH)) / 2 : DH - 1 - ((n - 1) * rowH + swH));
      out.push('<g>');
      for (let i = n - 1; i >= 0; i--) {
        const y = top + (n - 1 - i) * rowH;
        const ci = Math.min(cols.length - 1, i);
        out.push(T(swX - gap, y + swH * 0.86, d.edges[i].toFixed(dec) + ' - ' + d.edges[i + 1].toFixed(dec), {
          size: lf, fill: s.tickColor, anchor: 'end', font: s.font,
        }));
        out.push('<rect x="' + swX.toFixed(1) + '" y="' + y.toFixed(1) + '" width="' + swW.toFixed(1)
          + '" height="' + swH.toFixed(1) + '" rx="' + (swW * 0.18).toFixed(1) + '" fill="' + esc(cols[ci])
          + '" stroke="rgba(0,0,0,0.18)" stroke-width="0.6"/>');
      }
      out.push('</g>');
    }

    /* 6) 标题 */
    if (s.titleOn && String(s.title || '').trim()) {
      out.push(T(DW / 2, 8 + (+s.titleSize || 17) * 0.85, s.title, {
        size: +s.titleSize || 17, fill: s.titleColor, anchor: 'middle', font: s.font,
        weight: s.titleBold ? '700' : '',
      }));
    }

    out.push('</g></svg>');
    return out.join('');
  }

  function toCsv(d, style) {
    const s = Object.assign({}, DEFAULT_STYLE, style || {});
    const cols = (s.colors && s.colors.length) ? s.colors : PALETTE;
    const span = d.cMax - d.cMin;
    const rows = [['row', 'X', 'Y', 'Z', 'Color', 'ColorClass', 'Size', 'ColorHex']];
    d.pts.forEach((p) => {
      const ci = (span > 0 && p.c != null)
        ? Math.max(0, Math.min(d.nBin - 1, Math.floor((p.c - d.cMin) / span * d.nBin))) : -1;
      rows.push([p.i0, p.x, p.y, p.z, p.c == null ? '' : p.c, ci < 0 ? '' : ci + 1,
        p.s == null ? '' : p.s, ci < 0 ? '' : cols[ci % cols.length]]);
    });
    return rows.map((r) => r.map((c) => {
      const t = String(c == null ? '' : c);
      return /[",\n]/.test(t) ? '"' + t.replace(/"/g, '""') + '"' : t;
    }).join(',')).join('\n');
  }

  root.SCAT3DC = {
    DEFAULT_STYLE: DEFAULT_STYLE,
    PALETTE: PALETTE,
    parseRows: parseRows,
    ranges: ranges,
    niceAxis: niceAxis,
    render: render,
    toCsv: toCsv,
    fmt: fmt,
    fmtGroup: fmtGroup,
    textW: textW,
    P: P,
  };
})(typeof window !== 'undefined' ? window : globalThis);
