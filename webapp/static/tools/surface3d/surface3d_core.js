/* 3D 曲面图内核
 *
 * 输入：三列 X / Y / Z（散点或规则网格都行；不是网格就先插值到网格）。
 * 出图：正交投影 + 画家算法逐格填色，配 12 条棱的坐标盒、刻度、色带。
 *
 * 口径
 * ----
 * 1. 网格：若 X、Y 的唯一值数乘积等于行数，直接当规则网格；
 *    否则按单位桶索引找最近邻做反距离加权（IDW, k=4），并记下「插值过」。
 * 2. 投影：方位角 az、仰角 el（与 matplotlib view_init 同义）。
 *    right = (−sin az, cos az, 0)，up = (−cos az·sin el, −sin az·sin el, cos el)，
 *    depth = (cos az·cos el, sin az·cos el, sin el)（越大越靠近观察者）。
 * 3. 颜色：Z 值经 colormap 映射；可选按面法向做一点明暗（shading）增强立体感。
 * 4. 画家算法：按四边形平均深度从远到近画。单调高程面不会互相穿插，够用。
 */
(function (root) {
  'use strict';

  /* ---------------- colormap ---------------- */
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
  const CMAP_NAMES = { jet: 'jet（蓝→红）', viridis: 'viridis', turbo: 'turbo', RdBu: 'RdBu（蓝→红）', terrain: 'terrain（地形）', coolwarm: 'coolwarm', Spectral: 'Spectral' };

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
  function shade(c, k) {
    return [c[0] * k, c[1] * k, c[2] * k].map((v) => Math.max(0, Math.min(255, v)));
  }

  /* ---------------- 小工具 ---------------- */
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function cjk(ch) { return /[\u3400-\u9FFF]/.test(ch); }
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
  function mean(a) { let s = 0; for (let i = 0; i < a.length; i++) s += a[i]; return a.length ? s / a.length : 0; }

  /* ---------------- 解析 ---------------- */
  function parseTable(rows) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (t.length < 3) throw new Error('至少要有 3 行数据（表头 + 2 个点）');
    const head = t[0].map((c) => String(c == null ? '' : c).trim());
    /* 有表头就用表头的列名当轴标题；没有就 X1/Y1/Z1 */
    let body = t, names = ['X', 'Y', 'Z'];
    const numericHead = head.filter((h) => h !== '' && isFinite(parseFloat(h))).length;
    if (numericHead >= 2) { body = t; }
    else {
      names = [head[0] || 'X', head[1] || 'Y', head[2] || 'Z'];
      body = t.slice(1);
    }
    if (body.length < 2) throw new Error('表里只有表头，没有数据行');
    /* 找数值列：默认前三列；若中间夹了文字列（如 ID），按「能解析成数」筛 3 列 */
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
    if (xs.length < 3) throw new Error('有效的 X/Y/Z 三元组只有 ' + xs.length + ' 组');
    if (xs.length > 60000) throw new Error('数据有 ' + xs.length + ' 行，超过 6 万；请先抽稀或聚合');
    return {
      x: xs, y: ys, z: zs, n: xs.length,
      labs: [head[use[0]] || 'X', head[use[1]] || 'Y', head[use[2]] || 'Z'],
      cols: use.map((j) => j + 1),
    };
  }

  /* ---------------- 网格化 ---------------- */
  function uniqSorted(arr) {
    const s = arr.slice().sort((a, b) => a - b);
    const out = [];
    for (const v of s) if (!out.length || Math.abs(v - out[out.length - 1]) > 1e-9) out.push(v);
    return out;
  }
  function gridify(d, maxN) {
    const ux = uniqSorted(d.x), uy = uniqSorted(d.y);
    const nx = ux.length, ny = uy.length;
    const cap = maxN || 160;
    /* 正好是网格：行数 = nx·ny，且每个 (x,y) 只出现一次 */
    if (nx * ny === d.n && nx >= 3 && ny >= 3) {
      const idxX = new Map(ux.map((v, i) => [v, i]));
      const idxY = new Map(uy.map((v, i) => [v, i]));
      const Z = [];
      for (let j = 0; j < ny; j++) Z.push(new Array(nx).fill(NaN));
      let dup = 0;
      for (let k = 0; k < d.n; k++) {
        const i = idxX.get(d.x[k]), j = idxY.get(d.y[k]);
        if (isFinite(Z[j][i])) dup++;
        Z[j][i] = d.z[k];
      }
      /* 重采样到不超过 cap×cap，画起来才不卡 */
      const stepX = Math.max(1, Math.ceil(nx / cap));
      const stepY = Math.max(1, Math.ceil(ny / cap));
      const X2 = [], Y2 = [], Z2 = [];
      for (let i = 0; i < nx; i += stepX) X2.push(ux[i]);
      for (let j = 0; j < ny; j += stepY) Y2.push(uy[j]);
      for (let j = 0; j < ny; j += stepY) {
        const row = [];
        for (let i = 0; i < nx; i += stepX) row.push(Z[j][i]);
        Z2.push(row);
      }
      return { x: X2, y: Y2, z: Z2, nx: X2.length, ny: Y2.length, exact: true, dup: dup, nAll: d.n };
    }
    /* 不是网格：IDW(k=4) 插到 cap×cap 的规则格上 */
    const NX = Math.min(cap, 60), NY = Math.min(cap, 60);
    const X2 = [], Y2 = [], Z2 = [];
    for (let i = 0; i < NX; i++) X2.push(ux[0] + (ux[nx - 1] - ux[0]) * i / (NX - 1));
    for (let j = 0; j < NY; j++) Y2.push(uy[0] + (uy[ny - 1] - uy[0]) * j / (NY - 1));
    /* 桶索引加速最近邻 */
    const bx = 32, by = 32;
    const x0 = ux[0], x1 = ux[nx - 1], y0 = uy[0], y1 = uy[ny - 1];
    const buckets = new Map();
    const keyOf = (ix, iy) => ix * 1000 + iy;
    for (let k = 0; k < d.n; k++) {
      const ix = Math.min(bx - 1, Math.floor((d.x[k] - x0) / Math.max(1e-12, x1 - x0) * bx));
      const iy = Math.min(by - 1, Math.floor((d.y[k] - y0) / Math.max(1e-12, y1 - y0) * by));
      const kk = keyOf(ix, iy);
      if (!buckets.has(kk)) buckets.set(kk, []);
      buckets.get(kk).push(k);
    }
    for (let j = 0; j < NY; j++) {
      const row = [];
      for (let i = 0; i < NX; i++) {
        const px = X2[i], py = Y2[j];
        const cx = Math.min(bx - 1, Math.floor((px - x0) / Math.max(1e-12, x1 - x0) * bx));
        const cy = Math.min(by - 1, Math.floor((py - y0) / Math.max(1e-12, y1 - y0) * by));
        let best = [];
        for (let rad = 0; rad <= 6 && best.length < 4; rad++) {
          for (let dx = -rad; dx <= rad; dx++) {
            for (let dy = -rad; dy <= rad; dy++) {
              if (Math.max(Math.abs(dx), Math.abs(dy)) !== rad) continue;
              const arr = buckets.get(keyOf(cx + dx, cy + dy));
              if (!arr) continue;
              for (const k of arr) best.push(k);
            }
          }
        }
        if (!best.length) { row.push(NaN); continue; }
        best.sort((a, b) => (Math.abs(d.x[a] - px) + Math.abs(d.y[a] - py)) - (Math.abs(d.x[b] - px) + Math.abs(d.y[b] - py)));
        const near = best.slice(0, 4);
        let wsum = 0, zsum = 0;
        for (const k of near) {
          const dd = Math.hypot(d.x[k] - px, d.y[k] - py);
          if (dd < 1e-9) { wsum = 0; zsum = d.z[k]; wsum = 1; break; }
          const w = 1 / (dd * dd);
          wsum += w; zsum += w * d.z[k];
        }
        row.push(wsum > 0 ? zsum / wsum : NaN);
      }
      Z2.push(row);
    }
    return { x: X2, y: Y2, z: Z2, nx: NX, ny: NY, exact: false, dup: 0, nAll: d.n };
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
  function fig(grid, d, st) {
    st = st || {};
    const W = Math.max(360, +st.width || 680);
    const H = Math.max(320, +st.height || 540);
    const font = st.font || 'Arial';
    const base = +st.fontSize || 10;
    const az = st.azim == null ? -60 : +st.azim;
    const el = st.elev == null ? 22 : +st.elev;
    const cmap = st.cmap || 'jet';
    const showMesh = st.mesh !== false;
    const shadeOn = st.shade !== false;
    const showCbar = st.colorbar !== false;
    const zAspect = st.zAspect == null ? 0.75 : +st.zAspect;

    /* 归一化到单位立方体（z 按 zAspect 缩放） */
    const x0 = grid.x[0], x1 = grid.x[grid.nx - 1];
    const y0 = grid.y[0], y1 = grid.y[grid.ny - 1];
    let zmin = Infinity, zmax = -Infinity;
    grid.z.forEach((row) => row.forEach((v) => { if (isFinite(v)) { zmin = Math.min(zmin, v); zmax = Math.max(zmax, v); } }));
    if (!isFinite(zmin)) throw new Error('Z 列没有有效数值');
    const zspan = (zmax - zmin) || 1;

    const nx = grid.nx, ny = grid.ny;
    const Xn = grid.x.map((v) => (v - x0) / ((x1 - x0) || 1));
    const Yn = grid.y.map((v) => (v - y0) / ((y1 - y0) || 1));
    const Zn = grid.z.map((row) => row.map((v) => ((isFinite(v) ? v : zmin) - zmin) / zspan * zAspect));

    const B = basis(az, el);
    /* 先把 8 个角投影，算包围盒 */
    const corners = [];
    for (const cx of [0, 1]) for (const cy of [0, 1]) for (const cz of [0, zAspect]) {
      corners.push({ p: [cx, cy, cz], sx: dot([cx, cy, cz], B.right), sy: -dot([cx, cy, cz], B.up) });
    }
    let sxMin = Infinity, sxMax = -Infinity, syMin = Infinity, syMax = -Infinity;
    corners.forEach((c) => {
      sxMin = Math.min(sxMin, c.sx); sxMax = Math.max(sxMax, c.sx);
      syMin = Math.min(syMin, c.sy); syMax = Math.max(syMax, c.sy);
    });
    const ml = 58, mr = showCbar ? 96 : 30, mt = (st.title ? 44 : 26), mb = 56;
    const L = ml, R = W - mr, Tp = mt, Bt = H - mb;
    const pad = 0.06;
    const sc = Math.min((R - L) / ((sxMax - sxMin) || 1), (Bt - Tp) / ((syMax - syMin) || 1)) * (1 - pad);
    const ox = (L + R) / 2 - ((sxMin + sxMax) / 2) * sc;
    const oy = (Tp + Bt) / 2 - ((syMin + syMax) / 2) * sc;
    const proj = (p) => {
      const sx = dot(p, B.right), sy = -dot(p, B.up);
      return [ox + sx * sc, oy + sy * sc, dot(p, B.depth)];
    };

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H + '" viewBox="0 0 ' + W + ' ' + H
      + '" font-family="' + esc(fam(font)) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#ffffff"/>');

    /* ---- 坐标盒：先画盒子背面棱（浅灰），曲面盖上去后自然被遮住 ---- */
    const boxPts = {};
    for (const cx of [0, 1]) for (const cy of [0, 1]) for (const cz of [0, zAspect]) {
      boxPts[cx + '' + cy + '' + cz] = proj([cx, cy, cz]);
    }
    const edges = [];
    for (const cy of [0, 1]) for (const cz of [0, zAspect]) edges.push(['0' + cy + cz, '1' + cy + cz]);
    for (const cx of [0, 1]) for (const cz of [0, zAspect]) edges.push([cx + '0' + cz, cx + '1' + cz]);
    for (const cx of [0, 1]) for (const cy of [0, 1]) {
      edges.push(['' + cx + cy + '0', '' + cx + cy + zAspect]);
    }
    const frameCol = st.frameColor || '#b9c0cc';
    edges.forEach((e) => {
      const a = boxPts[e[0]], b = boxPts[e[1]];
      out.push('<line x1="' + a[0].toFixed(2) + '" y1="' + a[1].toFixed(2) + '" x2="' + b[0].toFixed(2)
        + '" y2="' + b[1].toFixed(2) + '" stroke="' + esc(frameCol) + '" stroke-width="0.8"/>');
    });

    /* ---- 曲面：画家算法 ---- */
    const quads = [];
    for (let j = 0; j < ny - 1; j++) {
      for (let i = 0; i < nx - 1; i++) {
        const z00 = Zn[j][i], z10 = Zn[j][i + 1], z11 = Zn[j + 1][i + 1], z01 = Zn[j + 1][i];
        const p00 = proj([Xn[i], Yn[j], z00]);
        const p10 = proj([Xn[i + 1], Yn[j], z10]);
        const p11 = proj([Xn[i + 1], Yn[j + 1], z11]);
        const p01 = proj([Xn[i], Yn[j + 1], z01]);
        const depth = (p00[2] + p10[2] + p11[2] + p01[2]) / 4;
        const zc = (grid.z[j][i] + grid.z[j][i + 1] + grid.z[j + 1][i + 1] + grid.z[j + 1][i]) / 4;
        quads.push({ i: i, j: j, pts: [p00, p10, p11, p01], depth: depth, zc: zc });
      }
    }
    quads.sort((a, b) => a.depth - b.depth);
    /* 明暗：用相邻格的高差近似法向 */
    const lx = 0.35, ly = -0.5, lz = 0.79;
    quads.forEach((q) => {
      const t = (q.zc - zmin) / zspan;
      let col = cmapColor(cmap, t);
      if (shadeOn) {
        const dzdx = (grid.z[q.j][q.i + 1] - grid.z[q.j][q.i]) / (grid.x[q.i + 1] - grid.x[q.i] || 1);
        const dzdy = (grid.z[q.j + 1][q.i] - grid.z[q.j][q.i]) / (grid.y[q.j + 1] - grid.y[q.j] || 1);
        const nrm = [-dzdx * 0.15, -dzdy * 0.15, 1];
        const len = Math.hypot(nrm[0], nrm[1], nrm[2]) || 1;
        const dotl = (nrm[0] * lx + nrm[1] * ly + nrm[2] * lz) / len;
        const k = 0.82 + 0.28 * Math.max(0, Math.min(1, dotl));
        col = shade(col, k);
      }
      const path = 'M' + q.pts.map((p) => p[0].toFixed(2) + ' ' + p[1].toFixed(2)).join('L') + 'Z';
      out.push('<path d="' + path + '" fill="' + rgbStr(col) + '"'
        + (showMesh ? ' stroke="' + rgbStr(shade(col, 0.72)) + '" stroke-width="0.25"' : ' stroke="none"')
        + '/>');
    });

    /* ---- 坐标轴：在每个轴的 4 条候选棱里挑离观察者最近的 ---- */
    const axisCfg = [
      { key: 'x', corners: [[0, 0, 0], [1, 0, 0]], alts: [[0, 0, 0], [0, 1, 0], [0, 0, zAspect], [0, 1, zAspect]], lab: d.labs[0], vals: grid.x, lo: x0, hi: x1 },
      { key: 'y', corners: [[0, 0, 0], [0, 1, 0]], alts: [[0, 0, 0], [1, 0, 0], [0, 0, zAspect], [1, 0, zAspect]], lab: d.labs[1], vals: grid.y, lo: y0, hi: y1 },
      { key: 'z', corners: [[0, 0, 0], [0, 0, zAspect]], alts: [[0, 0, 0], [1, 0, 0], [0, 1, 0], [1, 1, 0]], lab: d.labs[2], vals: [zmin, zmax], lo: zmin, hi: zmax },
    ];
    const axisCol = st.axisColor || '#333b47';
    const tickSize = +st.labelSize || Math.max(6, base * 0.78);
    axisCfg.forEach((ax) => {
      const dir = ax.key === 'z' ? [0, 0, 1] : (ax.key === 'x' ? [1, 0, 0] : [0, 1, 0]);
      /* 候选棱只取底面（x、y）与左侧（z），再按「离盒心投影最远」挑——
       * 这样轴一定落在投影轮廓上，刻度不会飘到曲面里。 */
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
        if (!best || score > best.score) best = { a: a, b: b, pa: pa, pb: pb, score: score };
      });
      const pa = best.pa, pb = best.pb;
      out.push('<line x1="' + pa[0].toFixed(2) + '" y1="' + pa[1].toFixed(2) + '" x2="' + pb[0].toFixed(2)
        + '" y2="' + pb[1].toFixed(2) + '" stroke="' + esc(axisCol) + '" stroke-width="1"/>');
      /* 刻度 */
      const tk = ticksOf(ax.lo, ax.hi, 6);
      const dxs = pb[0] - pa[0], dys = pb[1] - pa[1];
      const len = Math.hypot(dxs, dys) || 1;
      /* 刻度朝外：沿垂直于轴、背离盒心的方向 */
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
      /* 轴标题：再往外让开刻度数字，Z 轴竖排 */
      const off = (ax.key === 'z' ? 16 : 12) + maxLabelW + 6;
      const cx2 = (pa[0] + pb[0]) / 2 + nxv * off;
      const cy2 = (pa[1] + pb[1]) / 2 + nyv * off;
      out.push(T(cx2, cy2, ax.lab, {
        size: +st.axisTitleSize || Math.max(8, base), font: st.font, fill: st.axisColor2 || '#1c2230',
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

  function csvOf(grid, d) {
    const rows = [['X', 'Y', grid.exact ? d.labs[2] : d.labs[2] + '(插值)']];
    for (let j = 0; j < grid.ny; j++) {
      for (let i = 0; i < grid.nx; i++) {
        rows.push([grid.x[i], grid.y[j], isFinite(grid.z[j][i]) ? grid.z[j][i].toFixed(6) : '']);
      }
    }
    return '\ufeff' + rows.map((r) => r.join(',')).join('\n');
  }

  root.S3D = {
    CMAPS: Object.keys(CMAPS), CMAP_NAMES: CMAP_NAMES,
    parseTable: parseTable, gridify: gridify, fig: fig, csvOf: csvOf, cmapColor: cmapColor,
  };
})(typeof window !== 'undefined' ? window : this);
