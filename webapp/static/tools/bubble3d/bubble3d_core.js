/* 3D 气泡图内核（3D bubble scatter）
 *
 * 输入：五列 name / x / y / z / value。name 是分组（决定颜色），x/y/z 是空间坐标，
 * value 决定球的半径（面积 ∝ value）。正交投影 + 画家算法（远的先画）。
 *
 * 口径
 * ----
 * 1. 投影与 line3d / surface3d 同一套：azim / elev 语义对齐 matplotlib 的 view_init。
 * 2. 半径按 √value 映射（面积编码），不是按 value 线性 —— 否则大值球会吃掉半张图。
 * 3. 深度排序用画家算法：按 depth 升序画，近的压住远的；球之间不做遮挡裁剪。
 * 4. 球体"立体感"来自径向渐变 + 左上偏移高光，是纯视觉修饰，不编码任何数据。
 * 5. 导出是静态视角；旋转交互只在页面里生效。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    ocean: ['#2F6FB5', '#2FA8A0', '#E07B39', '#8E6BB5', '#C0504D', '#7F7F3F'],
    vivid: ['#1F6FE0', '#12B886', '#F59F00', '#AE3EC9', '#E03131', '#5C7CFA'],
    muted: ['#5B7FA6', '#6FAE9E', '#D19A66', '#9B7BA6', '#B5706E', '#8A8A6A'],
  };
  const PALETTE_NAMES = {
    ocean: '复刻原图（蓝 / 青 / 橙）', vivid: '鲜明', muted: '低饱和',
  };

  const DEFAULT_STYLE = {
    width: 820, height: 620,
    azim: -62, elev: 22,
    zoom: 1,
    rMin: 3, rMax: 15,
    palette: 'ocean',
    groupColors: {},             /* {'A':'#2F6FB5', ...} 由页面按分组写回 */
    grid: true, gridColor: '#e3e7ee',
    frame: true, frameColor: '#c9d0da',
    axis: true, axisColor: '#3a4252', labelSize: 8, axisTitleSize: 8,
    shape: 'sphere',          /* sphere 球面高光 | circle 平面圆 | square 方块 */
    xlab: 'x', ylab: 'y', zlab: 'z',
    legend: true, legendSize: 10,
    gloss: 0.55,                 /* 高光强度 */
    strokeW: 0.6, strokeColor: '#ffffff',
    font: 'Arial',
    title: '', titleSize: 15, titleColor: '#1c2230', titleBold: true,
    opacity: 1,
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
      + ' font-family="' + esc(fam(o.font)) + '" font-size="' + (o.size || 9) + '"'
      + ' fill="' + (o.fill || '#333') + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + (o.rotate ? ' transform="rotate(' + o.rotate + ' ' + (+x).toFixed(1) + ' ' + (+y).toFixed(1) + ')"' : '')
      + '>' + esc(s) + '</text>';
  }
  function isNum(v) { return v != null && String(v).trim() !== '' && isFinite(parseFloat(v)); }
  function r2(v) { return Math.round(v * 100) / 100; }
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
    if (Math.abs(v) >= 1000 && step >= 1) return String(Math.round(v));
    let dec = Math.max(0, -Math.floor(Math.log10(step) + 1e-9));
    while (dec < 6 && Math.abs(+(step * Math.pow(10, dec)).toFixed(6) - Math.round(step * Math.pow(10, dec))) > 1e-9) dec++;
    const s = (Math.abs(v) < step * 1e-9 ? 0 : v).toFixed(dec);
    return s === '-0' ? '0' : s;
  }
  function hex2rgb(h) {
    const s = String(h || '#888').replace('#', '');
    return [parseInt(s.slice(0, 2), 16) || 0, parseInt(s.slice(2, 4), 16) || 0, parseInt(s.slice(4, 6), 16) || 0];
  }
  function rgb2hex(c) {
    return '#' + c.map((v) => Math.max(0, Math.min(255, Math.round(v))).toString(16).padStart(2, '0')).join('');
  }
  function lighten(hex, k) {
    const c = hex2rgb(hex);
    return rgb2hex(c.map((v) => v + (255 - v) * k));
  }
  function darken(hex, k) {
    const c = hex2rgb(hex);
    return rgb2hex(c.map((v) => v * (1 - k)));
  }

  /* ---------------- 解析 ---------------- */
  function parseRows(rows) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (t.length < 2) throw new Error('至少要有表头 + 1 行数据');
    const head = t[0].map((c) => String(c == null ? '' : c).trim());
    const find = (re) => head.findIndex((h) => re.test(h));

    let iG = find(/^(name|group|分组|组别|类别)$/i);
    let iX = find(/^x$/i), iY = find(/^y$/i), iZ = find(/^z$/i);
    let iV = find(/^(value|size|数值|值)$/i);
    if (iG < 0) iG = 0;
    if (iX < 0) iX = 1;
    if (iY < 0) iY = 2;
    if (iZ < 0) iZ = 3;
    if (iV < 0) iV = 4;

    const pts = [];
    const groups = [];
    let skipped = 0;
    for (let i = 1; i < t.length; i++) {
      const r = t[i];
      if (!isNum(r[iX]) || !isNum(r[iY]) || !isNum(r[iZ])) { skipped++; continue; }
      const g = String(r[iG] == null ? '' : r[iG]).trim() || '未分组';
      if (groups.indexOf(g) < 0) groups.push(g);
      pts.push({
        g: g, x: parseFloat(r[iX]), y: parseFloat(r[iY]), z: parseFloat(r[iZ]),
        v: isNum(r[iV]) ? parseFloat(r[iV]) : 1,
      });
    }
    if (!pts.length) throw new Error('没有可用的 x / y / z 三元组');

    const rng = (key) => {
      let lo = Infinity, hi = -Infinity;
      pts.forEach((p) => { lo = Math.min(lo, p[key]); hi = Math.max(hi, p[key]); });
      return [lo, hi];
    };
    const [xmin, xmax] = rng('x'), [ymin, ymax] = rng('y'), [zmin, zmax] = rng('z');
    const [vmin, vmax] = rng('v');
    return {
      pts: pts, groups: groups, n: pts.length, skipped: skipped,
      xmin: xmin, xmax: xmax, ymin: ymin, ymax: ymax, zmin: zmin, zmax: zmax,
      vmin: vmin, vmax: vmax,
      labs: [head[iX] || 'x', head[iY] || 'y', head[iZ] || 'z'],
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
    const W = Math.max(380, +st.width || 820), H = Math.max(340, +st.height || 620);
    const font = st.font || 'Arial';
    const pal = PALETTES[st.palette] || PALETTES.ocean;
    const colorOf = (g) => {
      const i = data.groups.indexOf(g);
      const custom = st.groupColors && st.groupColors[g];
      return custom || pal[i % pal.length];
    };

    const xspan = (data.xmax - data.xmin) || 1;
    const yspan = (data.ymax - data.ymin) || 1;
    const zspan = (data.zmax - data.zmin) || 1;
    const zAspect = 0.8;

    const B = basis(+st.azim, +st.elev);
    const ml = 24, mr = st.legend === false ? 24 : 96, mt = st.title ? 42 : 22, mb = 26;
    const L = ml, R = W - mr, Tp = mt, Bt = H - mb;

    /* 归一化后求投影包围盒 */
    const corners = [];
    for (const cx of [0, 1]) for (const cy of [0, 1]) for (const cz of [0, zAspect]) {
      corners.push([cx, cy, cz]);
    }
    let sxMin = Infinity, sxMax = -Infinity, syMin = Infinity, syMax = -Infinity;
    corners.forEach((c) => {
      const sx = dot(c, B.right), sy = -dot(c, B.up);
      sxMin = Math.min(sxMin, sx); sxMax = Math.max(sxMax, sx);
      syMin = Math.min(syMin, sy); syMax = Math.max(syMax, sy);
    });
    const sc = Math.min((R - L) / ((sxMax - sxMin) || 1), (Bt - Tp) / ((syMax - syMin) || 1))
      * 0.92 * (+st.zoom || 1);
    const ox = (L + R) / 2 - ((sxMin + sxMax) / 2) * sc;
    const oy = (Tp + Bt) / 2 - ((syMin + syMax) / 2) * sc;
    const proj = (p) => [ox + dot(p, B.right) * sc, oy - dot(p, B.up) * sc, dot(p, B.depth)];

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(font)) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#ffffff"/>');

    /* 球体渐变：每个分组一套（高光偏左上，边缘压暗） */
    out.push('<defs>');
    data.groups.forEach((g, i) => {
      const col = colorOf(g);
      out.push('<radialGradient id="dbg' + i + '" cx="34%" cy="30%" r="72%">'
        + '<stop offset="0%" stop-color="' + esc(lighten(col, 0.55 + 0.25 * (+st.gloss || 0))) + '"/>'
        + '<stop offset="45%" stop-color="' + esc(col) + '"/>'
        + '<stop offset="100%" stop-color="' + esc(darken(col, 0.32)) + '"/>'
        + '</radialGradient>');
    });
    out.push('</defs>');

    /* ---- 虚线网格：画在离视点最远的三面墙上 ---- */
    if (st.grid !== false) {
      const farX = dot([0, 0, 0], B.depth) < dot([1, 0, 0], B.depth) ? 0 : 1;
      const farY = dot([0, 0, 0], B.depth) < dot([0, 1, 0], B.depth) ? 0 : 1;
      const xt = ticksOf(data.xmin, data.xmax, 5);
      const yt = ticksOf(data.ymin, data.ymax, 5);
      const zt = ticksOf(data.zmin, data.zmax, 5);
      const gcol = st.gridColor || '#e3e7ee';
      const norm = (v, lo, hi) => (v - lo) / ((hi - lo) || 1);
      const seg = (a, b) => {
        const pa = proj(a), pb = proj(b);
        out.push('<line x1="' + pa[0].toFixed(1) + '" y1="' + pa[1].toFixed(1) + '" x2="' + pb[0].toFixed(1)
          + '" y2="' + pb[1].toFixed(1) + '" stroke="' + esc(gcol) + '" stroke-width="0.7" stroke-dasharray="2 3"/>');
      };
      /* 底面（z = 0）：x 与 y 的刻线 */
      xt.ticks.forEach((v) => {
        const f = norm(v, data.xmin, data.xmax);
        seg([f, 0, 0], [f, 1, 0]);
      });
      yt.ticks.forEach((v) => {
        const f = norm(v, data.ymin, data.ymax);
        seg([0, f, 0], [1, f, 0]);
      });
      /* 后墙 x = farX：y × z */
      yt.ticks.forEach((v) => {
        const f = norm(v, data.ymin, data.ymax);
        seg([farX, f, 0], [farX, f, zAspect]);
      });
      zt.ticks.forEach((v) => {
        const f = norm(v, data.zmin, data.zmax) * zAspect;
        seg([farX, 0, f], [farX, 1, f]);
      });
      /* 侧墙 y = farY：x × z */
      xt.ticks.forEach((v) => {
        const f = norm(v, data.xmin, data.xmax);
        seg([f, farY, 0], [f, farY, zAspect]);
      });
      zt.ticks.forEach((v) => {
        const f = norm(v, data.zmin, data.zmax) * zAspect;
        seg([0, farY, f], [1, farY, f]);
      });
    }

    /* ---- 坐标盒 12 条棱 ---- */
    const P = (cx, cy, cz) => proj([cx, cy, cz]);
    if (st.frame !== false) {
      const fcol = st.frameColor || '#c9d0da';
      const edges = [];
      for (const cy of [0, 1]) for (const cz of [0, zAspect]) edges.push([[0, cy, cz], [1, cy, cz]]);
      for (const cx of [0, 1]) for (const cz of [0, zAspect]) edges.push([[cx, 0, cz], [cx, 1, cz]]);
      for (const cx of [0, 1]) for (const cy of [0, 1]) edges.push([[cx, cy, 0], [cx, cy, zAspect]]);
      edges.forEach((e) => {
        const a = P(e[0][0], e[0][1], e[0][2]), b = P(e[1][0], e[1][1], e[1][2]);
        out.push('<line x1="' + a[0].toFixed(1) + '" y1="' + a[1].toFixed(1) + '" x2="' + b[0].toFixed(1)
          + '" y2="' + b[1].toFixed(1) + '" stroke="' + esc(fcol) + '" stroke-width="0.9"/>');
      });
    }

    /* ---- 气泡：画家算法，远的先画 ---- */
    const vspan = (data.vmax - data.vmin) || 1;
    const rOf = (v) => {
      const f = Math.sqrt(Math.max(0, (v - data.vmin) / vspan));
      return (+st.rMin || 4) + f * ((+st.rMax || 26) - (+st.rMin || 4));
    };
    const drawList = data.pts.map((p) => {
      const q = proj([(p.x - data.xmin) / xspan, (p.y - data.ymin) / yspan,
        (p.z - data.zmin) / zspan * zAspect]);
      return { p: p, sx: q[0], sy: q[1], d: q[2], r: rOf(p.v) };
    }).sort((a, b) => a.d - b.d);

    const op = Math.max(0.2, Math.min(1, st.opacity == null ? 1 : +st.opacity));
    const shape = st.shape || 'sphere';
    drawList.forEach((o) => {
      const gi = data.groups.indexOf(o.p.g);
      const fill = shape === 'sphere' ? 'url(#dbg' + gi + ')' : esc(colorOf(o.p.g));
      const ttl = '<title>' + esc(o.p.g + ' · x=' + o.p.x + ' y=' + o.p.y + ' z=' + o.p.z + ' · value=' + o.p.v)
        + '</title>';
      const stroke = (+st.strokeW || 0) > 0
        ? ' stroke="' + esc(st.strokeColor || '#fff') + '" stroke-width="' + (+st.strokeW) + '"' : '';
      if (shape === 'square') {
        const a = o.r * 1.6;
        out.push('<rect x="' + r2(o.sx - a / 2) + '" y="' + r2(o.sy - a / 2) + '" width="' + r2(a)
          + '" height="' + r2(a) + '" rx="' + r2(a * 0.12) + '" fill="' + fill + '" opacity="' + op + '"'
          + stroke + '>' + ttl + '</rect>');
      } else {
        out.push('<circle cx="' + r2(o.sx) + '" cy="' + r2(o.sy) + '" r="' + r2(o.r)
          + '" fill="' + fill + '" opacity="' + (shape === 'circle' ? Math.min(1, op * 0.92) : op) + '"'
          + stroke + '>' + ttl + '</circle>');
      }
    });

    /* ---- 轴：取离盒心最远的棱 ---- */
    if (st.axis !== false) {
      const axCol = st.axisColor || '#3a4252';
      const ls = +st.labelSize || 9;
      const cfg = [
        { key: 'x', lab: st.xlab || data.labs[0], lo: data.xmin, hi: data.xmax },
        { key: 'y', lab: st.ylab || data.labs[1], lo: data.ymin, hi: data.ymax },
        { key: 'z', lab: st.zlab || data.labs[2], lo: data.zmin, hi: data.zmax },
      ];
      const boxC = P(0.5, 0.5, zAspect / 2);
      cfg.forEach((ax) => {
        let best = null;
        const cands = ax.key === 'z'
          ? [[0, 0], [0, 1]] : [[0], [1]];
        cands.forEach((pp) => {
          let a, b;
          if (ax.key === 'x') { a = [0, pp[0], 0]; b = [1, pp[0], 0]; }
          else if (ax.key === 'y') { a = [pp[0], 0, 0]; b = [pp[0], 1, 0]; }
          else { a = [0, 0, 0]; b = [0, 0, zAspect]; }
          const pa = proj(a), pb = proj(b);
          const dx = pb[0] - pa[0], dy = pb[1] - pa[1];
          const len = Math.hypot(dx, dy) || 1;
          const mx = (pa[0] + pb[0]) / 2, my = (pa[1] + pb[1]) / 2;
          const score = Math.abs((mx - boxC[0]) * (-dy / len) + (my - boxC[1]) * (dx / len));
          if (!best || score > best.score) best = { pa: pa, pb: pb, score: score };
        });
        const pa = best.pa, pb = best.pb;
        out.push('<line x1="' + pa[0].toFixed(1) + '" y1="' + pa[1].toFixed(1) + '" x2="' + pb[0].toFixed(1)
          + '" y2="' + pb[1].toFixed(1) + '" stroke="' + esc(axCol) + '" stroke-width="0.9"/>');
        const tk = ticksOf(ax.lo, ax.hi, 5);
        const dx = pb[0] - pa[0], dy = pb[1] - pa[1], len = Math.hypot(dx, dy) || 1;
        let nx = -dy / len, ny = dx / len;
        const mx = (pa[0] + pb[0]) / 2, my = (pa[1] + pb[1]) / 2;
        if ((mx - boxC[0]) * nx + (my - boxC[1]) * ny < 0) { nx = -nx; ny = -ny; }
        tk.ticks.forEach((v) => {
          const f = (v - ax.lo) / ((ax.hi - ax.lo) || 1);
          const px = pa[0] + dx * f, py = pa[1] + dy * f;
          out.push('<line x1="' + px.toFixed(1) + '" y1="' + py.toFixed(1) + '" x2="' + (px + nx * 3).toFixed(1)
            + '" y2="' + (py + ny * 3).toFixed(1) + '" stroke="' + esc(axCol) + '" stroke-width="0.7"/>');
          out.push(T(px + nx * 7, py + ny * 7 + ls * 0.33, fmt(v, tk.step), {
            size: ls, font: font, fill: '#5b6472',
            anchor: Math.abs(nx) < 0.4 ? 'middle' : (nx > 0 ? 'start' : 'end'),
          }));
        });
        const off = 16;
        out.push(T(mx + nx * off + (ax.key === 'z' ? 4 : 0), my + ny * off + (ax.key === 'z' ? 0 : 8), ax.lab, {
          size: +st.axisTitleSize || ls, font: font, fill: axCol, anchor: 'middle',
        }));
      });
    }

    /* ---- 图例 ---- */
    if (st.legend !== false) {
      const lx = W - mr + 22;
      let ly = Tp + 10;
      const fs = +st.legendSize || 10;
      data.groups.forEach((g, i) => {
        out.push('<circle cx="' + (lx + 5) + '" cy="' + (ly - 3.4) + '" r="5.5" fill="url(#dbg' + i + ')"/>');
        out.push(T(lx + 15, ly, g, { size: fs, font: font, fill: '#3a4252' }));
        ly += fs * 1.9;
      });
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
    const out = [['name', 'x', 'y', 'z', 'value'].join(',')];
    data.pts.forEach((p) => out.push([p.g, p.x, p.y, p.z, p.v].join(',')));
    return '\ufeff' + out.join('\n');
  }

  root.TBC = {
    DEFAULT_STYLE: DEFAULT_STYLE, PALETTES: PALETTES, PALETTE_NAMES: PALETTE_NAMES,
    parseRows: parseRows, render: render, toCsv: toCsv,
  };
})(typeof window !== 'undefined' ? window : this);
