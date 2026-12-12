/* 分组 3D 折线图内核
 *
 * 输入：首列 group（组名），其余列为数值维度。每行是一个组的一条折线。
 * 出图：X = 数值维度序号（A→0, B→1, …），Y = 该组在各维度的数值，Z = 组别（按组分层）。
 *       正交投影 + 坐标盒；Z 轴刻度直接标组名，各组不同颜色，底部图例。
 *
 * 口径
 * ----
 * 1. 分组：每行一个组，行内数值按列序连成折线；不做插值、不重排。
 * 2. 投影：与 line3d / surface3d 同口径（matplotlib view_init 的 azim / elev）。
 *    right = (−sin az, cos az, 0)，up = (−cos az·sin el, −sin az·sin el, cos el)，
 *    depth = (cos az·cos el, sin az·cos el, sin el)。
 * 3. X 范围 = 列数−1；Y 范围 = 全体数值并集；Z 范围 = 组数−1，刻度用组名。
 * 4. fig() 返回纯 SVG 字符串，交给 VExport 出 PNG / PDF / TIFF。
 */
(function (root) {
  'use strict';

  const DEFAULT_COLORS = ['#56b4e9', '#6a5acd', '#888888', '#e69f00', '#009e73', '#cc79a7', '#d55e00', '#333333'];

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
  function isNum(v) { return v != null && String(v).trim() !== '' && isFinite(parseFloat(v)); }

  /* ---------------- 解析 ---------------- */
  function parseRows(rows) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (t.length < 2) throw new Error('至少要有表头 + 1 行数据');
    const head = t[0].map((c) => String(c == null ? '' : c).trim());
    const body = t.slice(1);
    const numericHead = head.filter((h) => h !== '' && isFinite(parseFloat(h))).length;
    let dimNames, start;
    if (numericHead <= 1) {
      dimNames = head.slice(1);
      start = 1;
    } else {
      const n = head.length;
      dimNames = Array.from({ length: n - 1 }, (__, i) => String.fromCharCode(65 + i));
      start = 0;
    }
    if (dimNames.length < 2) throw new Error('数值维度至少需要 2 列（首列为分组）');

    const groups = [];
    let ymin = Infinity, ymax = -Infinity;
    for (let i = start; i < t.length; i++) {
      const r = t[i];
      const vals = [];
      for (let c = 1; c < head.length; c++) {
        if (isNum(r[c])) vals.push(parseFloat(r[c]));
      }
      if (vals.length < 2) continue;
      const name = String(r[0] == null || String(r[0]).trim() === '' ? 'G' + (groups.length + 1) : r[0]).trim();
      groups.push({ name: name, v: vals });
      vals.forEach((v) => { ymin = Math.min(ymin, v); ymax = Math.max(ymax, v); });
    }
    if (!groups.length) throw new Error('没有解析到有效的分组折线');
    if (!(ymax > ymin)) { ymax = ymin + 1; }
    const nDim = Math.max.apply(null, groups.map((g) => g.v.length));
    return { groups: groups, nGroups: groups.length, nDim: nDim,
      dimNames: dimNames, ymin: ymin, ymax: ymax };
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
  function fig(data, stIn) {
    const st = stIn || {};
    const W = Math.max(400, +st.width || 800), H = Math.max(360, +st.height || 560);
    const font = st.font || 'Arial';
    const base = +st.fontSize || 10;
    const az = st.azim == null ? -120 : +st.azim;
    const el = st.elev == null ? 18 : +st.elev;
    const lw = +st.lw || 2.4;
    const markerR = +st.markerR || 0;
    const showLegend = st.legend !== false;
    const yAspect = st.yAspect == null ? 0.85 : +st.yAspect;

    const nd = data.nDim, ng = data.nGroups;
    const xs = data.groups.map((g, gi) => ({
      g: g, gi: gi,
      /* 分量顺序：[X=列序号, 深度=组, 垂直=数值]，使 Y 数值轴竖直、Z 组名轴斜向 */
      pts: g.v.map((v, k) => [
        nd > 1 ? k / (nd - 1) : 0.5,
        ng > 1 ? gi / (ng - 1) : 0.5,
        (v - data.ymin) / ((data.ymax - data.ymin) || 1) * yAspect,
      ]),
    }));

    const B = basis(az, el);
    const corners = [];
    for (const cx of [0, 1]) for (const cz of [0, 1]) for (const cyv of [0, yAspect]) {
      corners.push({ sx: dot([cx, cz, cyv], B.right), sy: -dot([cx, cz, cyv], B.up) });
    }
    let sxMin = Infinity, sxMax = -Infinity, syMin = Infinity, syMax = -Infinity;
    corners.forEach((c) => {
      sxMin = Math.min(sxMin, c.sx); sxMax = Math.max(sxMax, c.sx);
      syMin = Math.min(syMin, c.sy); syMax = Math.max(syMax, c.sy);
    });
    const ml = 58, mr = showLegend ? 116 : 34, mt = (st.title ? 46 : 26), mb = 56;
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

    /* ---- 坐标盒 12 条棱 ---- */
    const boxPts = {};
    for (const cx of [0, 1]) for (const cz of [0, 1]) for (const cyv of [0, yAspect]) {
      boxPts['' + cx + cz + cyv] = proj([cx, cz, cyv]);
    }
    const edges = [];
    /* X 方向的棱：固定 (cz, cyv) */
    for (const cz of [0, 1]) for (const cyv of [0, yAspect]) edges.push(['0' + cz + cyv, '1' + cz + cyv]);
    /* Z 方向的棱：固定 (cx, cyv) */
    for (const cx of [0, 1]) for (const cyv of [0, yAspect]) edges.push(['' + cx + '0' + cyv, '' + cx + '1' + cyv]);
    /* Y(数值) 方向的棱：固定 (cx, cz) */
    for (const cx of [0, 1]) for (const cz of [0, 1]) edges.push(['' + cx + cz + '0', '' + cx + cz + yAspect]);
    const frameCol = st.frameColor || '#c9ced8';
    edges.forEach((e) => {
      const a = boxPts[e[0]], b = boxPts[e[1]];
      out.push('<line x1="' + a[0].toFixed(2) + '" y1="' + a[1].toFixed(2) + '" x2="' + b[0].toFixed(2)
        + '" y2="' + b[1].toFixed(2) + '" stroke="' + esc(frameCol) + '" stroke-width="0.9"/>');
    });

    /* ---- 折线：按组分层绘制 ---- */
    const colorOf = (i) => (st.colors && st.colors[i]) || DEFAULT_COLORS[i % DEFAULT_COLORS.length];
    xs.forEach((o) => {
      const col = colorOf(o.gi);
      const pts = o.pts.map((p) => proj(p));
      const d = 'M' + pts.map((p) => p[0].toFixed(2) + ' ' + p[1].toFixed(2)).join('L');
      out.push('<path d="' + d + '" fill="none" stroke="' + esc(col) + '" stroke-width="' + lw
        + '" stroke-linejoin="round" stroke-linecap="round"/>');
      if (markerR > 0) {
        pts.forEach((p) => out.push('<circle cx="' + p[0].toFixed(2) + '" cy="' + p[1].toFixed(2)
          + '" r="' + markerR + '" fill="#fff" stroke="' + esc(col) + '" stroke-width="1.3"/>'));
      }
    });

    /* ---- 坐标轴：在候选棱里取离盒心投影最远的一条 ---- */
    const axisCol = st.axisColor || '#333b47';
    const tickSize = +st.labelSize || Math.max(6, base * 0.78);
    const boxCenter2 = proj([0.5, 0.5, yAspect / 2]);

    function drawAxis(key, lo, hi, labelOf, lab) {
      let best = null;
      /* 坐标分量：[0]=X列序号,[1]=Z组,[2]=Y数值 ∈[0,yAspect]
       * 枚举平行于该轴的 4 条棱（另两个分量取 0/1），取离盒心投影最远的一条。 */
      const candidates = [];
      if (key === 'x') {
        for (const zz of [0, 1]) for (const yy of [0, yAspect]) candidates.push([[0, zz, yy], [1, zz, yy]]);
      } else if (key === 'y') {
        for (const xx of [0, 1]) for (const zz of [0, 1]) candidates.push([[xx, zz, 0], [xx, zz, yAspect]]);
      } else { /* z：组方向 */
        for (const xx of [0, 1]) for (const yy of [0, yAspect]) candidates.push([[xx, 0, yy], [xx, 1, yy]]);
      }
      candidates.forEach(([a, b]) => {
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
      const dxs = pb[0] - pa[0], dys = pb[1] - pa[1];
      const len = Math.hypot(dxs, dys) || 1;
      const mid = [(pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2];
      let nxv = -(dys / len), nyv = dxs / len;
      if ((mid[0] - boxCenter2[0]) * nxv + (mid[1] - boxCenter2[1]) * nyv < 0) { nxv = -nxv; nyv = -nyv; }
      let maxLabelW = 0;
      labelOf(lo, hi).forEach((it) => {
        const px = pa[0] + dxs * it.f, py = pa[1] + dys * it.f;
        out.push('<line x1="' + px.toFixed(2) + '" y1="' + py.toFixed(2) + '" x2="' + (px + nxv * 4).toFixed(2)
          + '" y2="' + (py + nyv * 4).toFixed(2) + '" stroke="' + esc(axisCol) + '" stroke-width="0.8"/>');
        maxLabelW = Math.max(maxLabelW, it.txt.length * tickSize * 0.6);
        const lx2 = px + nxv * 8, ly2 = py + nyv * 8 + tickSize * 0.35;
        out.push(T(lx2, ly2, it.txt, {
          size: tickSize, font: font, fill: st.labelColor || '#26303f',
          anchor: Math.abs(nxv) < 0.4 ? 'middle' : (nxv > 0 ? 'start' : 'end'),
        }));
      });
      if (lab) {
        const off = (key === 'z' ? 16 : 12) + maxLabelW + 6;
        out.push(T((pa[0] + pb[0]) / 2 + nxv * off, (pa[1] + pb[1]) / 2 + nyv * off, lab, {
          size: +st.axisTitleSize || Math.max(8, base), font: font, fill: st.axisColor2 || '#1c2230',
          anchor: 'middle', rotate: key === 'z' ? 90 : 0,
        }));
      }
    }

    /* X：数值列序号 0..nd-1 */
    drawAxis('x', 0, nd - 1, (lo, hi) => {
      const tk = ticksOf(lo, hi, 6);
      return tk.ticks.map((v) => ({ f: (v - lo) / ((hi - lo) || 1), txt: fmt(v, tk.step) }));
    }, st.xlab || 'X');
    /* Y：数值 */
    drawAxis('y', data.ymin, data.ymax, (lo, hi) => {
      const tk = ticksOf(lo, hi, 6);
      return tk.ticks.map((v) => ({ f: (v - lo) / ((hi - lo) || 1), txt: fmt(v, tk.step) }));
    }, st.ylab || 'Y');
    /* Z：组名分类刻度 */
    drawAxis('z', 0, ng - 1, (lo, hi) => data.groups.map((g, i) => ({
      f: ng > 1 ? i / (ng - 1) : 0.5, txt: g.name,
    })), st.zlab || 'Z');

    /* ---- 底部图例 ---- */
    if (showLegend) {
      const ly = H - 16, n = data.groups.length;
      const totalW = n * 96;
      let lx0 = Math.max(L, (W - mr + L) / 2 - totalW / 2);
      data.groups.forEach((g, i) => {
        const col = colorOf(i);
        const xx = lx0 + i * 96;
        out.push('<circle cx="' + xx + '" cy="' + ly + '" r="4" fill="' + esc(col) + '"/>');
        out.push(T(xx + 9, ly + tickSize * 0.35, g.name, { size: tickSize, font: font, fill: st.labelColor || '#26303f' }));
      });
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

  function toCsv(data) {
    const out = [];
    out.push(['group'].concat(data.dimNames).join(','));
    data.groups.forEach((g) => out.push([g.name].concat(g.v).join(',')));
    return '\ufeff' + out.join('\n');
  }

  root.GL3 = {
    DEFAULT_COLORS: DEFAULT_COLORS,
    parseRows: parseRows, fig: fig, toCsv: toCsv,
  };
})(typeof window !== 'undefined' ? window : this);
