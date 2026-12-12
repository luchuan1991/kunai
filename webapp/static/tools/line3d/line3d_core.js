/* 3D 折线图内核
 *
 * 输入：三列 X / Y / Z，按行顺序连成一条空间折线（数据路径）。
 * 出图：正交投影 + 线段按 Z 值渐变着色，配坐标盒、刻度、色带。
 *
 * 口径
 * ----
 * 1. 折线：第 i 行 → (x_i, y_i, z_i)，相邻点直线相连；不插值、不改采样顺序。
 *    颜色取该线段两端 Z 的均值，经 colormap 映射，沿整条路径渐变。
 * 2. 投影：与 surface3d 同口径（matplotlib view_init 的 azim / elev）。
 *    right = (−sin az, cos az, 0)，up = (−cos az·sin el, −sin az·sin el, cos el)，
 *    depth = (cos az·cos el, sin az·cos el, sin el)（越大越靠近观察者）。
 * 3. 折线不做画家算法排序：单条路径按采样顺序画，靠前的段自然压住靠后的段。
 * 4. 导出：fig() 返回纯 SVG 字符串，交给 VExport 出 PNG / PDF / TIFF。
 */
(function (root) {
  'use strict';

  /* ---------------- colormap（与 surface3d 对齐） ---------------- */
  const CMAPS = {
    jet: [[0, '#000080'], [0.11, '#0000ff'], [0.34, '#00ffff'], [0.5, '#80ff80'],
      [0.66, '#ffff00'], [0.89, '#ff0000'], [1, '#800000']],
    viridis: [[0, '#440154'], [0.25, '#3b528b'], [0.5, '#21918c'], [0.75, '#5ec962'], [1, '#fde725']],
    turbo: [[0, '#30123b'], [0.14, '#4145ab'], [0.28, '#4675ed'], [0.42, '#39a2fc'],
      [0.56, '#1bcfd4'], [0.7, '#62fc6b'], [0.84, '#d1e834'], [1, '#fb8022']],
    RdBu: [[0, '#053061'], [0.25, '#4393c3'], [0.5, '#f7f7f7'], [0.75, '#d6604d'], [1, '#67001f']],
    terrain: [[0, '#333399'], [0.18, '#00a0f0'], [0.36, '#00d0a0'], [0.52, '#8fd94a'],
      [0.7, '#e8d84a'], [0.85, '#c08a4a'], [1, '#ffffff']],
    coolwarm: [[0, '#3b4cc0'], [0.5, '#dddddd'], [1, '#b40426']],
    Spectral: [[0, '#5e4fa2'], [0.2, '#3288bd'], [0.4, '#66c2a5'], [0.6, '#ffffbf'],
      [0.8, '#f46d43'], [1, '#9e0142']],
  };
  const CMAP_NAMES = {
    jet: 'jet（蓝→青→黄→红）', viridis: 'viridis', turbo: 'turbo', RdBu: 'RdBu（蓝→红）',
    terrain: 'terrain（地形）', coolwarm: 'coolwarm', Spectral: 'Spectral',
  };

  function hex2rgb(h) {
    const s = String(h).replace('#', '');
    return [parseInt(s.slice(0, 2), 16), parseInt(s.slice(2, 4), 16), parseInt(s.slice(4, 6), 16)];
  }
  function rgbStr(c) {
    return 'rgb(' + Math.round(c[0]) + ',' + Math.round(c[1]) + ',' + Math.round(c[2]) + ')';
  }
  function cmapColor(name, t) {
    const stops = CMAPS[name] || CMAPS.jet;
    t = Math.max(0, Math.min(1, t));
    for (let i = 0; i < stops.length - 1; i++) {
      const a = stops[i], b = stops[i + 1];
      if (t <= b[0] || i === stops.length - 2) {
        const f = (t - a[0]) / Math.max(1e-9, b[0] - a[0]);
        const ca = hex2rgb(a[1]), cb = hex2rgb(b[1]);
        return [ca[0] + (cb[0] - ca[0]) * f, ca[1] + (cb[1] - ca[1]) * f, ca[2] + (cb[2] - ca[2]) * f];
      }
    }
    return [0, 0, 0];
  }

  /* ---------------- 小工具 ---------------- */
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function cjk(ch) { return /[3400-9FFF]/.test(ch); }
  function textW(s, size) {
    let w = 0;
    for (const ch of String(s)) {
      if (cjk(ch)) w += size;
      else if (/[A-Z]/.test(ch)) w += size * 0.68;
      else if (/[a-z]/.test(ch)) w += size * 0.52;
      else if (/[0-9]/.test(ch)) w += size * 0.56;
      else w += size * 0.32;
    }
    return w;
  }
  function fam(f) {
    if (!f || f === 'Arial') return '"Arial", "Helvetica Neue", "Microsoft YaHei", sans-serif';
    if (f === 'Times') return '"Times New Roman", "Songti SC", "SimSun", serif';
    return '"' + f + '", "Arial", "Microsoft YaHei", sans-serif';
  }
  function T(x, y, s, o) {
    o = o || {};
    const ang = o.rotate ? ' transform="rotate(' + o.rotate + ' ' + (+x).toFixed(1) + ' ' + (+y).toFixed(1) + ')"' : '';
    return '<text x="' + (+x).toFixed(1) + '" y="' + (+y).toFixed(1) + '"'
      + ' font-family="' + esc(fam(o.font)) + '" font-size="' + (o.size || 10) + '"'
      + ' fill="' + (o.fill || '#26303f') + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + ang + '>' + esc(s) + '</text>';
  }
  function niceStep(span, target) {
    if (!(span > 0)) return 1;
    const raw = span / Math.max(1, target);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const f = raw / mag;
    return mag * (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10);
  }
  function ticksOf(lo, hi, target) {
    if (!(hi > lo)) { hi = lo + 1; }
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

  /* ---------------- 解析（与 surface3d 同口径：三列数值） ---------------- */
  function parseTable(rows) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (t.length < 3) throw new Error('至少要有 3 行数据（表头 + 2 个点）');
    const head = t[0].map((c) => String(c == null ? '' : c).trim());
    let body = t, names = ['X', 'Y', 'Z'];
    const numericHead = head.filter((h) => h !== '' && isFinite(parseFloat(h))).length;
    if (numericHead >= 2) { body = t; }
    else { names = [head[0] || 'X', head[1] || 'Y', head[2] || 'Z']; body = t.slice(1); }
    if (body.length < 2) throw new Error('表里只有表头，没有数据行');
    const nCol = Math.max.apply(null, body.map((r) => r.length));
    const colOk = [];
    for (let j = 0; j < nCol; j++) {
      let num = 0, tot = 0;
      for (const r of body) {
        const v = String(r[j] == null ? '' : r[j]).trim();
        if (v === '') continue;
        tot++;
        if (isFinite(parseFloat(v))) num++;
      }
      if (tot && num / tot >= 0.9) colOk.push(j);
    }
    if (colOk.length < 3) throw new Error('找到 ' + colOk.length + ' 个数值列，至少需要 3 列（X、Y、Z）');
    const use = colOk.slice(0, 3);
    const xs = [], ys = [], zs = [];
    for (const r of body) {
      const a = parseFloat(r[use[0]]), b = parseFloat(r[use[1]]), c = parseFloat(r[use[2]]);
      if (!isFinite(a) || !isFinite(b) || !isFinite(c)) continue;
      xs.push(a); ys.push(b); zs.push(c);
    }
    if (xs.length < 2) throw new Error('有效的 X/Y/Z 三元组只有 ' + xs.length + ' 组');
    if (xs.length > 60000) throw new Error('数据有 ' + xs.length + ' 行，超过 6 万；请先抽稀');
    return {
      x: xs, y: ys, z: zs, n: xs.length,
      labs: [head[use[0]] || 'X', head[use[1]] || 'Y', head[use[2]] || 'Z'],
      cols: use.map((j) => j + 1),
    };
  }

  /* ---------------- 投影 ---------------- */
  function basis(azDeg, elDeg) {
    const az = azDeg * Math.PI / 180, el = elDeg * Math.PI / 180;
    return {
      right: [-Math.sin(az), Math.cos(az), 0],
      up: [-Math.cos(az) * Math.sin(el), -Math.sin(az) * Math.sin(el), Math.cos(el)],
      depth: [Math.cos(az) * Math.cos(el), Math.sin(az) * Math.cos(el), Math.sin(el)],
    };
  }
  function dot(a, b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }

  /* ---------------- 出图 ---------------- */
  function fig(d, st) {
    st = st || {};
    if (!d || d.n < 2) throw new Error('至少需要 2 个点');
    const W = Math.max(360, +st.width || 680);
    const H = Math.max(320, +st.height || 540);
    const font = st.font || 'Arial';
    const base = +st.fontSize || 10;
    const az = st.azim == null ? -60 : +st.azim;
    const el = st.elev == null ? 22 : +st.elev;
    const cmap = st.cmap || 'jet';
    const showCbar = st.colorbar !== false;
    const zAspect = st.zAspect == null ? 0.85 : +st.zAspect;
    const lw = +st.lw || 2.2;

    /* 真实数据范围 */
    let xmin = Infinity, xmax = -Infinity, ymin = Infinity, ymax = -Infinity, zmin = Infinity, zmax = -Infinity;
    for (let i = 0; i < d.n; i++) {
      xmin = Math.min(xmin, d.x[i]); xmax = Math.max(xmax, d.x[i]);
      ymin = Math.min(ymin, d.y[i]); ymax = Math.max(ymax, d.y[i]);
      zmin = Math.min(zmin, d.z[i]); zmax = Math.max(zmax, d.z[i]);
    }
    const xspan = (xmax - xmin) || 1, yspan = (ymax - ymin) || 1, zspan = (zmax - zmin) || 1;

    /* 归一化到单位立方体（z 按 zAspect 缩放） */
    const Xn = d.x.map((v) => (v - xmin) / xspan);
    const Yn = d.y.map((v) => (v - ymin) / yspan);
    const Zn = d.z.map((v) => (v - zmin) / zspan * zAspect);

    const B = basis(az, el);
    const corners = [];
    for (const cx of [0, 1]) for (const cy of [0, 1]) for (const cz of [0, zAspect]) {
      corners.push({ p: [cx, cy, cz], sx: dot([cx, cy, cz], B.right), sy: -dot([cx, cy, cz], B.up) });
    }
    let sxMin = Infinity, sxMax = -Infinity, syMin = Infinity, syMax = -Infinity;
    corners.forEach((c) => {
      sxMin = Math.min(sxMin, c.sx); sxMax = Math.max(sxMax, c.sx);
      syMin = Math.min(syMin, c.sy); syMax = Math.max(syMax, c.sy);
    });
    const ml = 56, mr = showCbar ? 96 : 30, mt = (st.title ? 44 : 26), mb = 54;
    const L = ml, R = W - mr, Tp = mt, Bt = H - mb;
    const pad = 0.06;
    const sc = Math.min((R - L) / ((sxMax - sxMin) || 1), (Bt - Tp) / ((syMax - syMin) || 1)) * (1 - pad);
    const ox = (L + R) / 2 - ((sxMin + sxMax) / 2) * sc;
    const oy = (Tp + Bt) / 2 - ((syMin + syMax) / 2) * sc;
    const proj = (p) => [ox + dot(p, B.right) * sc, oy + -dot(p, B.up) * sc, dot(p, B.depth)];

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H + '" viewBox="0 0 ' + W + ' ' + H
      + '" font-family="' + esc(fam(font)) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#ffffff"/>');

    /* ---- 坐标盒：12 条棱（浅灰），折线盖上去后自然被遮住 ---- */
    const boxPts = {};
    for (const cx of [0, 1]) for (const cy of [0, 1]) for (const cz of [0, zAspect]) {
      boxPts[cx + '' + cy + '' + cz] = proj([cx, cy, cz]);
    }
    const edges = [];
    for (const cy of [0, 1]) for (const cz of [0, zAspect]) edges.push(['0' + cy + cz, '1' + cy + cz]);
    for (const cx of [0, 1]) for (const cz of [0, zAspect]) edges.push([cx + '0' + cz, cx + '1' + cz]);
    for (const cx of [0, 1]) for (const cy of [0, 1]) edges.push(['' + cx + cy + '0', '' + cx + cy + zAspect]);
    const frameCol = st.frameColor || '#c3cad6';
    edges.forEach((e) => {
      const a = boxPts[e[0]], b = boxPts[e[1]];
      out.push('<line x1="' + a[0].toFixed(2) + '" y1="' + a[1].toFixed(2) + '" x2="' + b[0].toFixed(2)
        + '" y2="' + b[1].toFixed(2) + '" stroke="' + esc(frameCol) + '" stroke-width="0.8"/>');
    });

    /* ---- 折线：逐段按 Z 均值着色，沿路径渐变 ---- */
    const nSeg = d.n - 1;
    const lineCap = st.lineCap === false ? '' : ' stroke-linecap="round" stroke-linejoin="round"';
    for (let i = 0; i < nSeg; i++) {
      const a = proj([Xn[i], Yn[i], Zn[i]]);
      const b = proj([Xn[i + 1], Yn[i + 1], Zn[i + 1]]);
      const zc = (d.z[i] + d.z[i + 1]) / 2;
      const col = cmapColor(cmap, (zc - zmin) / zspan);
      out.push('<line x1="' + a[0].toFixed(2) + '" y1="' + a[1].toFixed(2) + '" x2="' + b[0].toFixed(2)
        + '" y2="' + b[1].toFixed(2) + '" stroke="' + rgbStr(col) + '" stroke-width="' + lw + '"' + lineCap + '/>');
    }

    /* ---- 坐标轴（与 surface3d 同口径：底面 x/y、左侧 z，取离盒心投影最远的棱） ---- */
    const axisCfg = [
      { key: 'x', lab: d.labs[0], lo: xmin, hi: xmax },
      { key: 'y', lab: d.labs[1], lo: ymin, hi: ymax },
      { key: 'z', lab: d.labs[2], lo: zmin, hi: zmax },
    ];
    const axisCol = st.axisColor || '#333b47';
    const tickSize = +st.labelSize || Math.max(6, base * 0.78);
    axisCfg.forEach((ax) => {
      let best = null;
      const boxCenter2 = proj([0.5, 0.5, zAspect / 2]);
      const perp = ax.key === 'z' ? [[0, 0], [0, 1]] : [[0], [1]];
      perp.forEach((pp) => {
        let a, b;
        if (ax.key === 'x') { a = [0, pp[0], 0]; b = [1, pp[0], 0]; }
        else if (ax.key === 'y') { a = [pp[0], 0, 0]; b = [pp[0], 1, 0]; }
        else { a = [0, 0, 0]; b = [0, pp[0], zAspect]; }
        const pa = proj(a), pb = proj(b);
        const dx = pb[0] - pa[0], dy = pb[1] - pa[1];
        const len = Math.hypot(dx, dy) || 1;
        const mvx = (pa[0] + pb[0]) / 2, mvy = (pa[1] + pb[1]) / 2;
        const score = Math.abs((mvx - boxCenter2[0]) * (-dy / len) + (mvy - boxCenter2[1]) * (dx / len));
        if (!best || score > best.score) best = { pa: pa, pb: pb, score: score };
      });
      const pa = best.pa, pb = best.pb;
      out.push('<line x1="' + pa[0].toFixed(2) + '" y1="' + pa[1].toFixed(2) + '" x2="' + pb[0].toFixed(2)
        + '" y2="' + pb[1].toFixed(2) + '" stroke="' + esc(axisCol) + '" stroke-width="1"/>');
      const tk = ticksOf(ax.lo, ax.hi, 6);
      const dxs = pb[0] - pa[0], dys = pb[1] - pa[1];
      const len = Math.hypot(dxs, dys) || 1;
      const mid = [(pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2];
      const boxC = proj([0.5, 0.5, zAspect / 2]);
      let nxv = -(dys / len), nyv = dxs / len;
      if ((mid[0] - boxC[0]) * nxv + (mid[1] - boxC[1]) * nyv < 0) { nxv = -nxv; nyv = -nyv; }
      let maxLabelW = 0;
      tk.ticks.forEach((v) => {
        const f = (v - ax.lo) / ((ax.hi - ax.lo) || 1);
        const px = pa[0] + dxs * f, py = pa[1] + dys * f;
        out.push('<line x1="' + px.toFixed(2) + '" y1="' + py.toFixed(2) + '" x2="' + (px + nxv * 4).toFixed(2)
          + '" y2="' + (py + nyv * 4).toFixed(2) + '" stroke="' + esc(axisCol) + '" stroke-width="0.8"/>');
        const txt = fmt(v, tk.step);
        maxLabelW = Math.max(maxLabelW, textW(txt, tickSize));
        const lx2 = px + nxv * 8, ly2 = py + nyv * 8 + tickSize * 0.35;
        out.push(T(lx2, ly2, txt, {
          size: tickSize, font: st.labelFont || font, fill: st.labelColor || '#26303f',
          anchor: Math.abs(nxv) < 0.4 ? 'middle' : (nxv > 0 ? 'start' : 'end'),
        }));
      });
      const off = (ax.key === 'z' ? 16 : 12) + maxLabelW + 6;
      const cx2 = (pa[0] + pb[0]) / 2 + nxv * off;
      const cy2 = (pa[1] + pb[1]) / 2 + nyv * off;
      out.push(T(cx2, cy2, ax.lab, {
        size: +st.axisTitleSize || Math.max(8, base), font: font, fill: st.axisColor2 || '#1c2230',
        anchor: 'middle', rotate: ax.key === 'z' ? 90 : 0,
      }));
    });

    /* ---- 色带 ---- */
    if (showCbar) {
      const cw = 16, ch = Math.min(220, (Bt - Tp) * 0.62);
      const cx = W - 62, cy = (Tp + Bt) / 2 - ch / 2;
      const N = 64;
      for (let k = 0; k < N; k++) {
        const t = 1 - k / (N - 1);
        out.push('<rect x="' + cx + '" y="' + (cy + ch * k / N).toFixed(2) + '" width="' + cw
          + '" height="' + (ch / N + 0.6).toFixed(2) + '" fill="' + rgbStr(cmapColor(cmap, t)) + '"/>');
      }
      out.push('<rect x="' + cx + '" y="' + cy.toFixed(2) + '" width="' + cw + '" height="' + ch.toFixed(2)
        + '" fill="none" stroke="#8d97a8" stroke-width="0.6"/>');
      const tk = ticksOf(zmin, zmax, 6);
      tk.ticks.forEach((v) => {
        const f = 1 - (v - zmin) / ((zmax - zmin) || 1);
        const ty = cy + ch * f;
        out.push('<line x1="' + (cx + cw) + '" y1="' + ty.toFixed(2) + '" x2="' + (cx + cw + 3)
          + '" y2="' + ty.toFixed(2) + '" stroke="#333b47" stroke-width="0.8"/>');
        out.push(T(cx + cw + 6, ty + tickSize * 0.35, fmt(v, tk.step), {
          size: +st.cbarSize || tickSize, font: st.labelFont || font, fill: '#26303f',
        }));
      });
      if (st.cbarTitle) {
        out.push(T(cx + cw / 2, cy - 8, st.cbarTitle, {
          size: Math.max(8, base), font: font, fill: '#1c2230', anchor: 'middle',
        }));
      }
    }

    if (st.title) {
      out.push(T(W / 2, mt - 18, st.title, {
        size: +st.titleSize || 13, font: font, fill: st.titleColor || '#1c2230',
        anchor: 'middle', weight: st.titleBold ? '700' : '',
      }));
    }
    out.push('</svg>');
    return out.join('');
  }

  function csvOf(d) {
    const rows = [['X', 'Y', 'Z']];
    for (let i = 0; i < d.n; i++) {
      rows.push([d.x[i], d.y[i], d.z[i]]);
    }
    return '\ufeff' + rows.map((r) => r.join(',')).join('\n');
  }

  root.L3 = {
    CMAPS: Object.keys(CMAPS), CMAP_NAMES: CMAP_NAMES,
    parseTable: parseTable, fig: fig, csvOf: csvOf, cmapColor: cmapColor,
  };
})(typeof window !== 'undefined' ? window : this);
