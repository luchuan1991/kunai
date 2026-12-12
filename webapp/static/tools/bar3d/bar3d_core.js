/* 3D 柱状图内核（3D bar / 矩阵柱）
 *
 * 输入：首列行名（ID），其余列为系列。每个格子立一根柱子，高度 = 数值，
 * 颜色按高度走色带（低迷蓝 → 高亮红），配一条色标。
 *
 * 口径
 * ----
 * 1. 正交投影（与 line3d / surface3d 同一套 azim / elev），等比例缩放，格子保持方形。
 * 2. 柱子是"体"不是"点"：每根画顶面 + 朝向观察者的两个侧面，按深度从远到近绘制。
 * 3. 颜色编码的是**高度本身**，所以越红越高是必然的，不构成额外信息，别当第二变量读。
 * 4. 数值 0 或缺失不画柱，但行列保留（缺一根柱就是缺一根，不用别的颜色暗示）。
 * 5. render() 返回纯 SVG 字符串，交给 VExport 出 PNG / PDF / TIFF。
 */
(function (root) {
  'use strict';

  const RAMPS = {
    rdylbu: ['#313695', '#4575b4', '#74add1', '#abd9e9', '#ffffbf', '#fdae61', '#f46d43', '#d73027', '#a50026'],
    viridis: ['#440154', '#414487', '#2a788e', '#22a884', '#7ad151', '#fde725'],
    coolwarm: ['#3b4cc0', '#8fb0f5', '#dddddd', '#f2a582', '#b40426'],
    blues: ['#f7fbff', '#c6dbef', '#6baed6', '#2171b5', '#08306b'],
  };
  const RAMP_NAMES = {
    rdylbu: '蓝→黄→红（原图）', viridis: 'viridis', coolwarm: 'coolwarm', blues: '蓝色梯度',
  };

  const DEFAULT_STYLE = {
    width: 900, height: 560,
    azim: -58, elev: 34,
    zScale: 6.5,                /* 最高柱 = 多少个格子高 */
    gap: 0.32,                  /* 柱间隙（占格子比例） */
    ramp: 'rdylbu', opacity: 1,
    edge: '#ffffff', edgeW: 0.5,
    grid: true, gridColor: '#e8ebf1',
    walls: true, wallColor: '#f7f8fa',
    axis: true, axisColor: '#9aa3b2', labelSize: 8, axisTitleSize: 9,
    xlab: '', ylab: '', zlab: '',
    legend: true, legendSize: 8.5, legendTitle: '',
    title: '', titleSize: 15, titleColor: '#1c2230', titleBold: true,
    font: 'Arial',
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
      + ' font-family="' + esc(fam(o.font)) + '" font-size="' + (o.size || 8) + '"'
      + ' fill="' + (o.fill || '#333') + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + (o.rotate ? ' transform="rotate(' + o.rotate + ' ' + (+x).toFixed(1) + ' ' + (+y).toFixed(1) + ')"' : '')
      + '>' + esc(s) + '</text>';
  }
  function r2(v) { return Math.round(v * 100) / 100; }
  function isNum(v) { return v != null && String(v).trim() !== '' && isFinite(parseFloat(v)); }
  function hex2rgb(h) {
    const s = String(h || '#888').replace('#', '');
    return [parseInt(s.slice(0, 2), 16) || 0, parseInt(s.slice(2, 4), 16) || 0, parseInt(s.slice(4, 6), 16) || 0];
  }
  function rgb2hex(c) {
    return '#' + c.map((v) => Math.max(0, Math.min(255, Math.round(v))).toString(16).padStart(2, '0')).join('');
  }
  function shade(hex, k) {
    const c = hex2rgb(hex);
    const t = k < 0 ? 0 : 255;
    const p = Math.abs(k);
    return rgb2hex(c.map((v) => v + (t - v) * p));
  }
  function rampColor(stops, t) {
    t = Math.max(0, Math.min(1, t));
    const n = stops.length - 1;
    const f = t * n;
    const i = Math.min(n - 1, Math.floor(f));
    const k = f - i;
    const a = hex2rgb(stops[i]), b = hex2rgb(stops[i + 1]);
    return rgb2hex([a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k]);
  }

  /* ---------------- 解析 ---------------- */
  function parseRows(rows) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (t.length < 2) throw new Error('至少要有表头 + 1 行数据');
    const head = t[0].map((c) => String(c == null ? '' : c).trim());
    const colIdx = [];
    for (let j = 1; j < head.length; j++) {
      let ok = 0, tot = 0;
      for (let i = 1; i < t.length; i++) {
        const v = t[i][j];
        if (v == null || String(v).trim() === '') continue;
        tot++;
        if (isNum(v)) ok++;
      }
      if (tot && ok / tot >= 0.6) colIdx.push(j);
    }
    if (!colIdx.length) throw new Error('除首列外没找到数值列');

    const cols = colIdx.map((j) => head[j] || ('C' + j));
    const rowsOut = [];
    let skipped = 0;
    for (let i = 1; i < t.length; i++) {
      const name = String(t[i][0] == null ? '' : t[i][0]).trim();
      const vals = colIdx.map((j) => (isNum(t[i][j]) ? parseFloat(t[i][j]) : NaN));
      if (!name || vals.every((v) => !isFinite(v))) { skipped++; continue; }
      rowsOut.push({ name: name, vals: vals });
    }
    if (!rowsOut.length) throw new Error('没有可用的数据行');
    const flat = [].concat.apply([], rowsOut.map((r) => r.vals)).filter(isFinite);
    return {
      rows: rowsOut.map((r) => r.name), cols: cols, mat: rowsOut.map((r) => r.vals),
      nR: rowsOut.length, nC: cols.length, n: rowsOut.length * cols.length,
      vmin: Math.min.apply(null, flat), vmax: Math.max.apply(null, flat),
      skipped: skipped, idHeader: head[0] || 'ID',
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
  function render(data, stIn) {
    const st = Object.assign({}, DEFAULT_STYLE, stIn || {});
    const W = Math.max(460, +st.width || 900), H = Math.max(340, +st.height || 560);
    const font = st.font || 'Arial';
    const stops = RAMPS[st.ramp] || RAMPS.rdylbu;
    const B = basis(+st.azim, +st.elev);

    const nC = data.nC, nR = data.nR;
    const zMax = Math.max(1e-9, data.vmax) * 0;
    const zScale = Math.max(0.5, +st.zScale || 9);
    const z1 = (v) => (v / (data.vmax || 1)) * zScale;

    /* 场景包围盒（网格 + 最高柱）→ 等比例缩放到画布 */
    const pad = 34;
    const L0 = pad + (st.legend === false ? 0 : 54), R0 = W - 26, T0 = st.title ? pad + 26 : pad, B0 = H - 58;
    let sxMin = Infinity, sxMax = -Infinity, syMin = Infinity, syMax = -Infinity;
    [[0, 0, 0], [nC, 0, 0], [0, nR, 0], [nC, nR, 0], [0, 0, zScale], [nC, 0, zScale],
      [0, nR, zScale], [nC, nR, zScale]].forEach((p) => {
      const sx = dot(p, B.right), sy = -dot(p, B.up);
      sxMin = Math.min(sxMin, sx); sxMax = Math.max(sxMax, sx);
      syMin = Math.min(syMin, sy); syMax = Math.max(syMax, sy);
    });
    const sc = Math.min((R0 - L0) / ((sxMax - sxMin) || 1), (B0 - T0) / ((syMax - syMin) || 1)) * 0.98;
    const ox = (L0 + R0) / 2 - ((sxMin + sxMax) / 2) * sc;
    const oy = (T0 + B0) / 2 - ((syMin + syMax) / 2) * sc;
    const P = (p) => [ox + dot(p, B.right) * sc, oy - dot(p, B.up) * sc];
    const D = (p) => dot(p, B.depth);

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(font)) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#ffffff"/>');

    const q = (pts, fill, stroke, sw) => {
      const d = pts.map((p, i) => (i ? 'L' : 'M') + r2(P(p)[0]) + ' ' + r2(P(p)[1])).join(' ') + ' Z';
      return '<path d="' + d + '" fill="' + fill + '"' + (stroke ? ' stroke="' + stroke + '" stroke-width="' + (sw || 0.5) + '"' : '') + '/>';
    };

    /* 背墙（离视点最远的两面）+ 地面网格 */
    const farX = D([0, 0, 0]) < D([nC, 0, 0]) ? 0 : nC;
    const farY = D([0, 0, 0]) < D([0, nR, 0]) ? 0 : nR;
    if (st.walls !== false) {
      const wc = st.wallColor || '#f7f8fa';
      out.push(q([[farX, 0, 0], [farX, nR, 0], [farX, nR, zScale], [farX, 0, zScale]], wc, 'none'));
      out.push(q([[0, farY, 0], [nC, farY, 0], [nC, farY, zScale], [0, farY, zScale]], wc, 'none'));
    }
    if (st.grid !== false) {
      const gc = st.gridColor || '#e8ebf1';
      for (let j = 0; j <= nC; j++) {
        out.push(q([[j, 0, 0], [j, nR, 0]], 'none', gc, 0.8));
      }
      for (let i = 0; i <= nR; i++) {
        out.push(q([[0, i, 0], [nC, i, 0]], 'none', gc, 0.8));
      }
      for (let t = 0; t <= 4; t++) {
        const zz = (zScale * t) / 4;
        out.push(q([[0, farY, zz], [nC, farY, zz]], 'none', gc, 0.6));
        out.push(q([[farX, 0, zz], [farX, nR, zz]], 'none', gc, 0.6));
      }
    }

    /* 柱子：按柱心深度从远到近 */
    const gap = Math.max(0, Math.min(0.6, st.gap == null ? 0.26 : +st.gap));
    const e = gap / 2;
    const bars = [];
    for (let i = 0; i < nR; i++) {
      for (let j = 0; j < nC; j++) {
        const v = data.mat[i][j];
        if (!isFinite(v) || v <= 0) continue;
        const x0 = j + e, x1 = j + 1 - e, y0 = i + e, y1 = i + 1 - e;
        bars.push({
          i: i, j: j, v: v, x0: x0, x1: x1, y0: y0, y1: y1, z: z1(v),
          d: D([(x0 + x1) / 2, (y0 + y1) / 2, z1(v) / 2]),
        });
      }
    }
    bars.sort((a, b) => a.d - b.d);

    const op = Math.max(0.2, Math.min(1, st.opacity == null ? 1 : +st.opacity));
    const edge = st.edge ? esc(st.edge) : 'none';
    const ew = +st.edgeW || 0.5;
    bars.forEach((b) => {
      const t = (b.v - data.vmin) / ((data.vmax - data.vmin) || 1);
      const base = rampColor(stops, t);
      const zz = b.z;
      /* 顶面 */
      out.push(q([[b.x0, b.y0, zz], [b.x1, b.y0, zz], [b.x1, b.y1, zz], [b.x0, b.y1, zz]],
        base, edge, ew));
      /* 两个朝向观察者的侧面：法线 · 深度 > 0 */
      if (dot([0, -1, 0], B.depth) > 0) {
        out.push(q([[b.x0, b.y0, 0], [b.x1, b.y0, 0], [b.x1, b.y0, zz], [b.x0, b.y0, zz]],
          shade(base, -0.18), edge, ew));
      }
      if (dot([0, 1, 0], B.depth) > 0) {
        out.push(q([[b.x0, b.y1, 0], [b.x1, b.y1, 0], [b.x1, b.y1, zz], [b.x0, b.y1, zz]],
          shade(base, -0.22), edge, ew));
      }
      if (dot([-1, 0, 0], B.depth) > 0) {
        out.push(q([[b.x0, b.y0, 0], [b.x0, b.y1, 0], [b.x0, b.y1, zz], [b.x0, b.y0, zz]],
          shade(base, -0.28), edge, ew));
      }
      if (dot([1, 0, 0], B.depth) > 0) {
        out.push(q([[b.x1, b.y0, 0], [b.x1, b.y1, 0], [b.x1, b.y1, zz], [b.x1, b.y0, zz]],
          shade(base, -0.32), edge, ew));
      }
    });

    /* 轴与标签：行名沿 y、列名沿 x、z 刻度在最左前角 */
    if (st.axis !== false) {
      const ls = +st.labelSize || 8;
      const ac = st.axisColor || '#9aa3b2';
      const zAnchorX = farX === 0 ? 0 : nC;
      const zAnchorY = farY === 0 ? nR : 0;
      /* z 轴刻度 */
      for (let t = 0; t <= 4; t++) {
        const zz = (zScale * t) / 4;
        const p = P([zAnchorX, zAnchorY, zz]);
        out.push(T(p[0] - 6, p[1] + ls * 0.33, String(Math.round((data.vmax * t) / 4)), {
          size: ls, font: font, fill: '#6b7280', anchor: 'end',
        }));
      }
      /* 行名沿 y 轴方向旋转铺开，20 行也不会挤成一团 */
      const rowX = farX === 0 ? nC + 0.45 : -0.45;
      const py0 = P([0, 0, 0]), py1 = P([0, 1, 0]);
      const angY = Math.atan2(py1[1] - py0[1], py1[0] - py0[0]) * 180 / Math.PI;
      for (let i = 0; i < nR; i++) {
        const p = P([rowX, i + 0.5, 0]);
        out.push(T(p[0] + 2, p[1] + ls * 0.32, data.rows[i], {
          size: ls - 0.5, font: font, fill: '#6b7280', anchor: 'start',
          rotate: Math.abs(angY) > 2 ? angY : 0,
        }));
      }
      /* 列名沿 x 轴方向 */
      const colY = farY === 0 ? nR + 0.45 : -0.45;
      const px0 = P([0, 0, 0]), px1 = P([1, 0, 0]);
      const angX = Math.atan2(px1[1] - px0[1], px1[0] - px0[0]) * 180 / Math.PI;
      for (let j = 0; j < nC; j++) {
        const p = P([j + 0.5, colY, 0]);
        out.push(T(p[0], p[1] + ls * 0.45, data.cols[j], {
          size: ls, font: font, fill: '#4a5262', anchor: 'middle', weight: '600',
          rotate: Math.abs(angX) > 2 ? angX : 0,
        }));
      }
      if (st.xlab) {
        const p = P([nC / 2, colY + 1.4, 0]);
        out.push(T(p[0], p[1], st.xlab, { size: +st.axisTitleSize || ls, font: font, fill: ac, anchor: 'middle' }));
      }
      if (st.ylab) {
        const p = P([rowX + 1.6, nR / 2, 0]);
        out.push(T(p[0], p[1], st.ylab, { size: +st.axisTitleSize || ls, font: font, fill: ac, anchor: 'middle' }));
      }
      if (st.zlab) {
        const p = P([zAnchorX, zAnchorY, zScale * 1.06]);
        out.push(T(p[0] - 8, p[1], st.zlab, { size: +st.axisTitleSize || ls, font: font, fill: ac, anchor: 'end' }));
      }
    }

    /* 色标 */
    if (st.legend !== false) {
      const lx = 26, ly0 = T0 + 24, lh = Math.min(160, (B0 - T0) * 0.5);
      const steps = 28;
      for (let s = 0; s < steps; s++) {
        const t0 = s / steps, t1 = (s + 1) / steps;
        out.push('<rect x="' + lx + '" y="' + r2(ly0 + lh * (1 - t1)) + '" width="11" height="'
          + r2(lh / steps + 0.6) + '" fill="' + rampColor(stops, (t0 + t1) / 2) + '"/>');
      }
      const fs = +st.legendSize || 8.5;
      out.push(T(lx + 16, ly0 + fs * 0.4, String(data.vmax), { size: fs, font: font, fill: '#4a5262' }));
      out.push(T(lx + 16, ly0 + lh + fs * 0.4, String(data.vmin), { size: fs, font: font, fill: '#4a5262' }));
      if (st.legendTitle) {
        out.push(T(lx, ly0 - 8, st.legendTitle, { size: fs - 0.5, font: font, fill: '#8b94a5' }));
      }
    }

    if (st.title) {
      out.push(T(W / 2, 26, st.title, {
        size: +st.titleSize || 15, font: font, fill: st.titleColor || '#1c2230',
        anchor: 'middle', weight: st.titleBold ? '700' : '400',
      }));
    }
    out.push('</svg>');
    return out.join('');
  }

  function toCsv(data) {
    const out = [[data.idHeader].concat(data.cols).join(',')];
    data.rows.forEach((r, i) => out.push([r].concat(data.mat[i].map((v) => (isFinite(v) ? v : ''))).join(',')));
    return '\ufeff' + out.join('\n');
  }

  root.B3D = {
    DEFAULT_STYLE: DEFAULT_STYLE, RAMPS: RAMPS, RAMP_NAMES: RAMP_NAMES,
    parseRows: parseRows, render: render, toCsv: toCsv,
  };
})(typeof window !== 'undefined' ? window : this);
