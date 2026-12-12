/* 三元图内核（ternary plot）
 *
 * 输入：三列成分（XX / YY / ZZ，或 X/Y/Z、A/B/C），可选一列 size（点大小）、
 *       一列 group（着色分组）；首列若是物质 ID 会被忽略。
 * 出图：等边三角形内定位——XX 左下、YY 右下、ZZ 顶点；每条样本按三分量占比落点，
 *       点的颜色按 group、半径按 size。三轴 20% 一档的刻度与网格。
 *
 * 口径
 * ----
 * 1. **按行归一化**：share = v / (xx+yy+zz)，三分量和不为 100 也能画。
 *    平台后端卡同样按行归一（kunai_std.viz.extra._ternary: mat.div(sum)）。
 * 2. 三分量须都 > 0 才纳入（与后端卡一致：`(mat > 0).all(axis=1)`）；
 *    有 0 的行会被跳过，状态栏显示实际点数与跳过的行数。
 * 3. size 只影响点半径，不影响落点；缺 size 列时所有点等大。
 * 4. fig() 返回纯 SVG 字符串，交给 VExport 出 PNG / PDF / TIFF。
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
    width: 720, height: 660,
    title: '', font: 'Arial', titleSize: 14, titleColor: '#1c2230', titleBold: false,
    axisColor: '#9aa4b5', gridColor: '#e6ebf4', labelColor: '#8b94a5', labelSize: 10,
    apexSize: 11.5,            /* 顶点标签字号 */
    legend: true, legendSize: 10, showSizeLegend: true,
    palette: 'set1', opacity: 0.85, minR: 3, maxR: 13,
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
  function isNum(v) { return v != null && String(v).trim() !== '' && isFinite(parseFloat(v)); }
  function r2(v) { return Math.round(v * 100) / 100; }

  const H = Math.sqrt(3) / 2;   /* 等边三角形高 */
  const VA = [0, 0], VB = [1, 0], VC = [0.5, H];   /* XX 左下 / YY 右下 / ZZ 顶点 */

  /* 重心坐标 → 平面坐标（a 对应左下、b 右下、c 顶点，已归一到 1） */
  function bary(a, b, c) { return [b + c * 0.5, c * H]; }

  /* ---------------- 解析 ---------------- */
  function parseRows(rows) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (t.length < 3) throw new Error('至少要有表头 + 2 行数据');
    const head = t[0].map((c) => String(c == null ? '' : c).trim());
    const body = t.slice(1);

    const findCol = (re) => head.findIndex((h) => re.test(h));
    /* 先认分组、size，避免被当成成分列 */
    let ig = findCol(/^(group|groups|分组|组别|类别)$/i);
    let isz = findCol(/^(size|bubble|点大小|大小|气泡)$/i);

    /* 三分量列：优先列名 XX/YY/ZZ（含 X/Y/Z、A/B/C） */
    let ix = findCol(/^(xx?|a)$/i);
    let iy = findCol(/^(yy?|b)$/i);
    let iz = findCol(/^(zz?|c)$/i);
    if (ix < 0 || iy < 0 || iz < 0) {
      /* 退化：在「既不是 group 也不是 size」的列里，取前 3 个数值列 */
      const cand = [];
      for (let j = 0; j < head.length; j++) {
        if (j === ig || j === isz) continue;
        const ok = body.some((r) => isNum(r[j]));
        if (ok) cand.push(j);
      }
      if (cand.length < 3) throw new Error('至少要 3 列数值成分（XX/YY/ZZ）');
      ix = cand[0]; iy = cand[1]; iz = cand[2];
    }
    const cnames = [head[ix] || 'X', head[iy] || 'Y', head[iz] || 'Z'];

    const pts = [];
    let skipped = 0;
    for (let i = 0; i < body.length; i++) {
      const r = body[i];
      const a = parseFloat(r[ix]), b = parseFloat(r[iy]), c = parseFloat(r[iz]);
      if (![a, b, c].every((v) => isFinite(v) && v > 0)) { skipped++; continue; }
      const s = a + b + c;
      const g = ig >= 0 && r[ig] != null && String(r[ig]).trim() !== ''
        ? String(r[ig]).trim() : '';
      const sz = isz >= 0 && isNum(r[isz]) ? parseFloat(r[isz]) : NaN;
      pts.push({ a: a / s, b: b / s, c: c / s, g: g, size: sz, raw: [a, b, c] });
    }
    if (pts.length < 1) throw new Error('三分量都 > 0 的样本为 0 行，无法落点');

    const groups = [];
    pts.forEach((p) => { if (p.g && groups.indexOf(p.g) < 0) groups.push(p.g); });
    const sizes = pts.map((p) => p.size).filter((v) => isFinite(v));
    return {
      names: cnames, n: pts.length, skipped: skipped, pts: pts, groups: groups,
      hasSize: sizes.length > 0,
      sizeMin: sizes.length ? Math.min.apply(null, sizes) : 0,
      sizeMax: sizes.length ? Math.max.apply(null, sizes) : 0,
      hasGroup: groups.length > 0,
    };
  }

  /* ---------------- 出图 ---------------- */
  function render(data, stIn) {
    const st = Object.assign({}, DEFAULT_STYLE, stIn || {});
    const W = Math.max(360, +st.width || 720), Hh = Math.max(360, +st.height || 660);
    const font = st.font || 'Arial';
    const showLegend = st.legend !== false;
    const op = Math.max(0.1, Math.min(1, st.opacity == null ? 0.85 : +st.opacity));

    /* 画布内缩：右侧留图例位，底部留轴刻度与顶点标签位 */
    const padL = 54, padR = showLegend ? 150 : 46, padT = st.title ? 56 : 30, padB = 62;
    const availW = W - padL - padR, availH = Hh - padT - padB;
    /* 等边三角形按宽高比取较小者 */
    const scale = Math.min(availW, availH / H);
    const ox = padL + (availW - scale) / 2, oy = padT + (availH - scale * H);
    const P = (pt) => [ox + pt[0] * scale, oy - pt[1] * scale];  /* 统一 y 翻转 */

    const A = P(VA), B = P(VB), C = P(VC);
    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + Hh
      + '" viewBox="0 0 ' + W + ' ' + Hh + '" font-family="' + esc(fam(font)) + '">');
    out.push('<rect width="' + W + '" height="' + Hh + '" fill="#fff"/>');

    /* 20% 三方向网格 */
    const gridCol = st.gridColor || '#e6ebf4';
    for (let k = 1; k <= 4; k++) {
      const t = k / 5;
      /* a = t（平行右边，从左下往顶点） */
      let p1 = P(bary(t, 0, 1 - t)), p2 = P(bary(t, 1 - t, 0));
      out.push('<line x1="' + r2(p1[0]) + '" y1="' + r2(p1[1]) + '" x2="' + r2(p2[0])
        + '" y2="' + r2(p2[1]) + '" stroke="' + esc(gridCol) + '" stroke-width="0.8"/>');
      /* b = t */
      p1 = P(bary(0, t, 1 - t)); p2 = P(bary(1 - t, t, 0));
      out.push('<line x1="' + r2(p1[0]) + '" y1="' + r2(p1[1]) + '" x2="' + r2(p2[0])
        + '" y2="' + r2(p2[1]) + '" stroke="' + esc(gridCol) + '" stroke-width="0.8"/>');
      /* c = t */
      p1 = P(bary(1 - t, 0, t)); p2 = P(bary(0, 1 - t, t));
      out.push('<line x1="' + r2(p1[0]) + '" y1="' + r2(p1[1]) + '" x2="' + r2(p2[0])
        + '" y2="' + r2(p2[1]) + '" stroke="' + esc(gridCol) + '" stroke-width="0.8"/>');
    }

    /* 三角形边框 */
    out.push('<polygon points="' + [A, B, C].map((q) => r2(q[0]) + ',' + r2(q[1])).join(' ')
      + '" fill="none" stroke="' + esc(st.axisColor || '#9aa4b5') + '" stroke-width="1.2"/>');

    /* 三轴刻度数字（20% 一档） */
    const lc = st.labelColor || '#8b94a5', lsz = +st.labelSize || 10;
    for (let k = 1; k <= 4; k++) {
      const t = k / 5, pc = t * 100;
      /* 底边：b 从左到右增大（b=t） */
      let q = P(bary(0, t, 1 - t));
      out.push(T(q[0], q[1] + lsz * 1.15, String(pc), { size: lsz, font: font, fill: lc, anchor: 'middle' }));
      /* 左边：a 从下到上减小（a=1-t → 标 a 的值 t*100 在 a=t 处） */
      q = P(bary(t, 0, 1 - t));
      out.push(T(q[0] - 6, q[1] + lsz * 0.35, String(pc), { size: lsz, font: font, fill: lc, anchor: 'end' }));
      /* 右边：c 从下到上增大（c=t） */
      q = P(bary(0, 1 - t, t));
      out.push(T(q[0] + 6, q[1] + lsz * 0.35, String(pc), { size: lsz, font: font, fill: lc, anchor: 'start' }));
    }

    /* 顶点标签 */
    const apS = +st.apexSize || 11.5;
    out.push(T(A[0], A[1] + apS * 1.9, data.names[0], { size: apS, font: font, fill: '#222', anchor: 'middle' }));
    out.push(T(B[0], B[1] + apS * 1.9, data.names[1], { size: apS, font: font, fill: '#222', anchor: 'middle' }));
    out.push(T(C[0], C[1] - apS * 0.9, data.names[2], { size: apS, font: font, fill: '#222', anchor: 'middle' }));

    /* 颜色表 */
    const pal = PALETTES[st.palette] || PALETTES.set1;
    const colorOf = (g, i) => {
      if (!data.hasGroup) return pal[0];
      const gi = data.groups.indexOf(g);
      return pal[(gi < 0 ? 0 : gi) % pal.length];
    };

    /* 点半径映射 */
    const minR = +st.minR || 3, maxR = +st.maxR || 13;
    const radiusOf = (p) => {
      if (!data.hasSize || !isFinite(p.size)) return (minR + maxR) / 2;
      const lo = data.sizeMin, hi = data.sizeMax;
      const f = hi > lo ? (p.size - lo) / (hi - lo) : 0.5;
      return minR + f * (maxR - minR);
    };

    /* 画点：按组顺序画，避免同色重叠时互相切割不一致 */
    const order = data.pts.map((p, i) => i).sort((i, j) => {
      const gi = data.groups.indexOf(data.pts[i].g), gj = data.groups.indexOf(data.pts[j].g);
      return gi - gj;
    });
    order.forEach((i) => {
      const p = data.pts[i];
      const q = P(bary(p.a, p.b, p.c));
      const col = colorOf(p.g, i);
      out.push('<circle cx="' + r2(q[0]) + '" cy="' + r2(q[1]) + '" r="' + r2(radiusOf(p))
        + '" fill="' + esc(col) + '" fill-opacity="' + op + '" stroke="#fff" stroke-width="0.6"/>');
    });

    /* 图例：分组 + 大小 */
    if (showLegend) {
      const lx = W - padR + 26;
      let ly = padT + 8;
      const gap = Math.max(20, (+st.legendSize || 10) + 10);
      if (data.hasGroup) {
        out.push(T(lx, ly, 'group', { size: +st.legendSize || 10, font: font, fill: '#555', weight: '600' }));
        ly += gap * 0.85;
        data.groups.forEach((g) => {
          out.push('<circle cx="' + (lx + 6) + '" cy="' + r2(ly - 3.5) + '" r="5" fill="' + esc(colorOf(g, 0)) + '"/>');
          out.push(T(lx + 18, ly, g, { size: +st.legendSize || 10, font: font, fill: '#333' }));
          ly += gap;
        });
        ly += gap * 0.4;
      }
      if (st.showSizeLegend !== false && data.hasSize) {
        out.push(T(lx, ly, 'size', { size: +st.legendSize || 10, font: font, fill: '#555', weight: '600' }));
        ly += gap * 0.85;
        /* 三档：min / 中 / max */
        const lo = data.sizeMin, hi = data.sizeMax;
        const mids = hi > lo ? [lo, (lo + hi) / 2, hi] : [lo];
        mids.forEach((sv) => {
          const rr = maxR * 0.85 * (hi > lo ? 0.35 + 0.65 * (sv - lo) / (hi - lo) : 0.6);
          out.push('<circle cx="' + (lx + 6) + '" cy="' + r2(ly - 3) + '" r="' + r2(rr)
            + '" fill="none" stroke="#888" stroke-width="1"/>');
          out.push(T(lx + 18, ly, String(Math.round(sv * 100) / 100),
            { size: (+st.legendSize || 10) - 0.5, font: font, fill: '#333' }));
          ly += gap;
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
    const out = [['_group', '_size', ...data.names, '_a_share', '_b_share', '_c_share'].join(',')];
    data.pts.forEach((p) => {
      out.push([p.g, isFinite(p.size) ? p.size : '', p.raw[0], p.raw[1], p.raw[2],
        (p.a * 100).toFixed(4), (p.b * 100).toFixed(4), (p.c * 100).toFixed(4)].join(','));
    });
    return '\ufeff' + out.join('\n');
  }

  root.TERN = {
    DEFAULT_STYLE: DEFAULT_STYLE, PALETTES: PALETTES, PALETTE_NAMES: PALETTE_NAMES,
    parseRows: parseRows, render: render, toCsv: toCsv,
  };
})(typeof window !== 'undefined' ? window : this);
