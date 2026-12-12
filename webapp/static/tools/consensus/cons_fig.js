/* 一致性聚类的四张图：共识矩阵热图、CDF、Delta area、tracking plot
 *
 * 四张图共用一套字体与配色，切换视图不会跳版。
 */
(function (root) {
  'use strict';

  const FONT = {
    Arial: 'Arial, Helvetica, sans-serif',
    Times: "'Times New Roman', Times, serif",
    Georgia: 'Georgia, serif',
    SimHei: "SimHei, 'Microsoft YaHei', sans-serif",
    'Microsoft YaHei': "'Microsoft YaHei', 'PingFang SC', sans-serif",
  };

  /* 热图色板：0 → 浅，1 → 深 */
  const RAMPS = {
    blue: ['#f7fbff', '#deebf7', '#c6dbef', '#9ecae1', '#6baed6', '#4292c6', '#2171b5', '#08306b'],
    red: ['#fff5f0', '#fee0d2', '#fcbba1', '#fc9272', '#fb6a4a', '#ef3b2c', '#cb181d', '#67000d'],
    green: ['#f7fcf5', '#e5f5e0', '#c7e9c0', '#a1d99b', '#74c476', '#41ab5d', '#238b45', '#005a32'],
    viridis: ['#fde725', '#a8db34', '#7ad151', '#22a884', '#2a788e', '#414487', '#440154', '#2a0a4a'],
  };

  const CL_PAL = ['#1f78b4', '#33a02c', '#e31a1c', '#ff7f00', '#6a3d9a', '#a6cee3',
    '#b15928', '#fb9a99', '#b2df8a', '#fdbf6f', '#cab2d6', '#8dd3c7'];

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }

  function hex2rgb(h) {
    const s = h.replace('#', '');
    return [parseInt(s.slice(0, 2), 16), parseInt(s.slice(2, 4), 16), parseInt(s.slice(4, 6), 16)];
  }

  function colorAt(stops, t) {
    const x = Math.max(0, Math.min(1, t)) * (stops.length - 1);
    const i = Math.min(stops.length - 2, Math.floor(x));
    const f = x - i;
    const a = hex2rgb(stops[i]), b = hex2rgb(stops[i + 1]);
    return 'rgb(' + Math.round(a[0] + (b[0] - a[0]) * f) + ','
      + Math.round(a[1] + (b[1] - a[1]) * f) + ','
      + Math.round(a[2] + (b[2] - a[2]) * f) + ')';
  }

  function base(st) {
    const S = st || {};
    const W = Math.max(360, S.width || 760);
    const H = Math.max(320, S.height || 700);
    const hasTitle = !!String(S.title || '').trim() && S.showTitle !== false;
    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="一致性聚类">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="' + (S.bg || '#ffffff') + '"/>');
    const fam = FONT[S.font] || FONT.Arial;
    if (hasTitle) {
      out.push('<text x="' + (W / 2) + '" y="22" text-anchor="middle" font-family="' + fam
        + '" font-size="' + (S.titleSize || 14) + '" font-weight="600" fill="' + (S.ink || '#333') + '">'
        + esc(S.title) + '</text>');
    }
    return {
      W: W, H: H, fam: fam, out: out,
      ink: S.ink || '#333333', bg: S.bg || '#ffffff',
      tSize: S.tickSize || 9, aSize: S.axisSize || 11,
      padT: hasTitle ? (S.titleSize || 14) + 26 : 16,
    };
  }

  /* 简易树：给一组 y 位置与高度画线段（横向：根在左） */
  function drawTree(out, hc, yOf, xOf, lw, color) {
    const n = hc.n;
    const pos = new Float64Array(2 * n - 1);
    const order = [];
    (function walk(id) {
      if (id < n) { order.push(id); pos[id] = order.length - 1; return pos[id]; }
      const mg = hc.merges[id - n];
      const y1 = walk(mg.a), y2 = walk(mg.b);
      pos[id] = (y1 + y2) / 2;
      return pos[id];
    })(2 * n - 2);

    for (let id = n; id < 2 * n - 1; id++) {
      const mg = hc.merges[id - n];
      const x = xOf(hc.height[id]);
      const ya = yOf(pos[mg.a]), yb = yOf(pos[mg.b]);
      const xa = xOf(hc.height[mg.a]), xb = xOf(hc.height[mg.b]);
      out.push('<line x1="' + x.toFixed(1) + '" y1="' + Math.min(ya, yb).toFixed(1) + '" x2="' + x.toFixed(1)
        + '" y2="' + Math.max(ya, yb).toFixed(1) + '" stroke="' + color + '" stroke-width="' + lw + '"/>');
      out.push('<line x1="' + x.toFixed(1) + '" y1="' + ya.toFixed(1) + '" x2="' + xa.toFixed(1) + '" y2="'
        + ya.toFixed(1) + '" stroke="' + color + '" stroke-width="' + lw + '"/>');
      out.push('<line x1="' + x.toFixed(1) + '" y1="' + yb.toFixed(1) + '" x2="' + xb.toFixed(1) + '" y2="'
        + yb.toFixed(1) + '" stroke="' + color + '" stroke-width="' + lw + '"/>');
    }
    return { pos: pos, order: order };
  }

  /* ====================== 图一：共识矩阵热图 ====================== */
  function heatmap(res, k, st) {
    const S = st || {};
    const b = base(S);
    const n = res.n;
    const M = res.M[k];
    const lab = res.assign[k];
    const hc = res.dendro[k];
    const ramp = RAMPS[S.ramp] || RAMPS.blue;

    const padL = 40, padR = S.showLegend === false ? 24 : 100;
    const denH = 56, barH = 9, gap = 3;
    const padB = 62;
    const padT = b.padT + denH + barH + gap * 2;
    const size = Math.min(b.W - padL - padR, b.H - padT - padB);
    const cell = size / n;
    const hx = padL, hy = padT;

    /* 顶部树：高度向上 */
    const maxH = hc.merges.length ? Math.max.apply(null, hc.merges.map((m) => m.h)) : 1;
    const pos = new Float64Array(2 * n - 1);
    const order = [];
    (function walk(id) {
      if (id < n) { order.push(id); pos[id] = order.length - 1; return pos[id]; }
      const mg = hc.merges[id - n];
      const y1 = walk(mg.a), y2 = walk(mg.b);
      pos[id] = (y1 + y2) / 2;
      return pos[id];
    })(2 * n - 2);

    const barY = hy - gap - barH;
    const yBase = barY - gap;                       /* 树的基线 */
    const yTop = b.padT;
    const xOfL = (i) => hx + (i + 0.5) * cell;
    const yOfH = (h) => yBase - (h / (maxH || 1)) * Math.max(6, yBase - yTop);
    for (let id = n; id < 2 * n - 1; id++) {
      const mg = hc.merges[id - n];
      const y = yOfH(hc.height[id]);
      const xa = xOfL(pos[mg.a]), xb = xOfL(pos[mg.b]);
      b.out.push('<line x1="' + Math.min(xa, xb).toFixed(1) + '" y1="' + y.toFixed(1) + '" x2="'
        + Math.max(xa, xb).toFixed(1) + '" y2="' + y.toFixed(1) + '" stroke="#777" stroke-width="0.6"/>');
      b.out.push('<line x1="' + xa.toFixed(1) + '" y1="' + y.toFixed(1) + '" x2="' + xa.toFixed(1) + '" y2="'
        + yOfH(hc.height[mg.a]).toFixed(1) + '" stroke="#777" stroke-width="0.6"/>');
      b.out.push('<line x1="' + xb.toFixed(1) + '" y1="' + y.toFixed(1) + '" x2="' + xb.toFixed(1) + '" y2="'
        + yOfH(hc.height[mg.b]).toFixed(1) + '" stroke="#777" stroke-width="0.6"/>');
    }

    /* 按树的叶序重排：不重排的话对角线上没有方块，整张图看不出结构 */
    const perm = new Int32Array(n);
    order.forEach((orig, i) => { perm[i] = orig; });

    /* 顶部与左侧簇色条 */
    for (let i = 0; i < n; i++) {
      const c = CL_PAL[lab[perm[i]] % CL_PAL.length];
      const x0 = Math.round(hx + i * cell), x1 = Math.round(hx + (i + 1) * cell);
      const y0 = Math.round(hy + i * cell), y1 = Math.round(hy + (i + 1) * cell);
      b.out.push('<rect x="' + x0 + '" y="' + barY + '" width="' + (x1 - x0 + 0.4).toFixed(1)
        + '" height="' + barH + '" shape-rendering="crispEdges" fill="' + c + '"/>');
      b.out.push('<rect x="' + (hx - barH - 3) + '" y="' + y0 + '" width="' + barH
        + '" height="' + (y1 - y0 + 0.4).toFixed(1) + '" shape-rendering="crispEdges" fill="' + c + '"/>');
    }

    /* 矩阵用整数边界：相邻格共用同一条边界，才不会因为小数取整露出白缝 */
    const edge = new Int32Array(n + 1);
    for (let i = 0; i <= n; i++) edge[i] = Math.round(hx + i * cell);
    for (let a = 0; a < n; a++) {
      const ra = perm[a];
      const y0 = Math.round(hy + a * cell);
      const hgt = Math.round(hy + (a + 1) * cell) - y0 + 1.0;
      for (let c = 0; c < n; c++) {
        b.out.push('<rect x="' + edge[c] + '" y="' + y0 + '" width="' + (edge[c + 1] - edge[c] + 1.0)
          + '" height="' + hgt.toFixed(1) + '" shape-rendering="crispEdges" fill="'
          + colorAt(ramp, M[ra * n + perm[c]]) + '"/>');
      }
    }

    /* 样本名：竖排，间距不够时隔几个标一个 */
    if (S.showLabels !== false) {
      const lSize = S.labelSize || 4.6;
      const everyN = Math.max(1, Math.ceil((lSize + 1.2) / cell));
      for (let i = 0; i < n; i += everyN) {
        const x = hx + (i + 0.5) * cell;
        b.out.push('<text x="' + x.toFixed(1) + '" y="' + (hy + size + 6) + '" transform="rotate(-90 ' + x.toFixed(1)
          + ' ' + (hy + size + 6) + ')" text-anchor="end" font-family="' + b.fam + '" font-size="' + lSize
          + '" fill="' + b.ink + '">' + esc(res.items[perm[i]]) + '</text>');
      }
    }

    if (S.showLegend !== false) {
      const lx = hx + size + 14;
      let ly = hy + 2;
      let kk = 0;
      for (let i = 0; i < n; i++) kk = Math.max(kk, lab[i] + 1);
      b.out.push('<text x="' + lx + '" y="' + ly + '" font-family="' + b.fam + '" font-size="' + (b.tSize - 1)
        + '" fill="' + b.ink + '">k = ' + k + '</text>');
      ly += 9;
      for (let c = 0; c < kk; c++) {
        b.out.push('<rect x="' + lx + '" y="' + ly + '" width="9" height="9" fill="'
          + CL_PAL[c % CL_PAL.length] + '"/>');
        b.out.push('<text x="' + (lx + 12) + '" y="' + (ly + 8) + '" font-family="' + b.fam + '" font-size="'
          + (b.tSize - 1) + '" fill="' + b.ink + '">cluster ' + (c + 1) + '</text>');
        ly += 13;
      }

      const bx = lx, by = ly + 18, bw = 11;
      const bh = Math.max(40, Math.min(130, size - (ly + 30)));
      const seg = 40;
      for (let s = 0; s < seg; s++) {
        const t = s / (seg - 1);
        b.out.push('<rect x="' + bx + '" y="' + (by + bh - (s + 1) * bh / seg).toFixed(1) + '" width="' + bw
          + '" height="' + (bh / seg + 0.8).toFixed(1) + '" fill="' + colorAt(ramp, t) + '"/>');
      }
      b.out.push('<rect x="' + bx + '" y="' + by + '" width="' + bw + '" height="' + bh
        + '" fill="none" stroke="#999" stroke-width="0.6"/>');
      [0, 0.5, 1].forEach((f) => {
        const yy = by + bh - f * bh;
        b.out.push('<text x="' + (bx + bw + 3) + '" y="' + (yy + 3).toFixed(1) + '" font-family="' + b.fam
          + '" font-size="' + (b.tSize - 2) + '" fill="' + b.ink + '">' + f.toFixed(1) + '</text>');
      });
    }

    b.out.push('</svg>');
    return b.out.join('');
  }

  /* ====================== 图二：CDF ====================== */
  function cdf(res, st) {
    const S = st || {};
    const b = base(S);
    const padL = 60, padR = 110, padT = b.padT + 12, padB = 50;
    const pw = b.W - padL - padR, ph = b.H - padT - padB;
    const xOf = (v) => padL + v * pw;
    const yOf = (v) => padT + ph - v * ph;

    b.out.push('<rect x="' + padL + '" y="' + padT + '" width="' + pw + '" height="' + ph
      + '" fill="none" stroke="#333" stroke-width="0.8"/>');

    [0, 0.25, 0.5, 0.75, 1].forEach((v) => {
      b.out.push('<line x1="' + padL + '" y1="' + yOf(v).toFixed(1) + '" x2="' + (padL + pw) + '" y2="'
        + yOf(v).toFixed(1) + '" stroke="#f0f0f0" stroke-width="1"/>');
      b.out.push('<text x="' + (padL - 6) + '" y="' + (yOf(v) + b.tSize * 0.35).toFixed(1)
        + '" text-anchor="end" font-family="' + b.fam + '" font-size="' + b.tSize + '" fill="' + b.ink + '">'
        + v.toFixed(2) + '</text>');
    });
    [0, 0.2, 0.4, 0.6, 0.8, 1].forEach((v) => {
      b.out.push('<text x="' + xOf(v).toFixed(1) + '" y="' + (padT + ph + 5 + b.tSize) + '" text-anchor="middle" '
        + 'font-family="' + b.fam + '" font-size="' + b.tSize + '" fill="' + b.ink + '">' + v.toFixed(1) + '</text>');
    });

    res.ks.forEach((k, idx) => {
      const pts = res.CDF[k];
      let d = '';
      pts.forEach((p, i) => { d += (i ? 'L' : 'M') + xOf(p.x).toFixed(1) + ' ' + yOf(p.y).toFixed(1); });
      b.out.push('<path d="' + d + '" fill="none" stroke="' + CL_PAL[idx % CL_PAL.length]
        + '" stroke-width="1.4"/>');
    });

    /* 图例 */
    const lx = padL + pw + 14;
    res.ks.forEach((k, idx) => {
      const ly = padT + 8 + idx * 15;
      b.out.push('<line x1="' + lx + '" y1="' + (ly + 4) + '" x2="' + (lx + 14) + '" y2="' + (ly + 4)
        + '" stroke="' + CL_PAL[idx % CL_PAL.length] + '" stroke-width="1.6"/>');
      b.out.push('<text x="' + (lx + 18) + '" y="' + (ly + 8) + '" font-family="' + b.fam + '" font-size="'
        + b.tSize + '" fill="' + b.ink + '">' + k + '</text>');
    });
    b.out.push('<text x="' + lx + '" y="' + (padT + 8 + res.ks.length * 15 + 10) + '" font-family="' + b.fam
      + '" font-size="' + (b.tSize - 1) + '" fill="' + b.ink + '">k</text>');

    b.out.push('<text x="' + (padL + pw / 2) + '" y="' + (b.H - 12) + '" text-anchor="middle" font-family="'
      + b.fam + '" font-size="' + b.aSize + '" fill="' + b.ink + '">'
      + esc(S.xlab || 'consensus index') + '</text>');
    const yx = 16, yy = padT + ph / 2;
    b.out.push('<text x="' + yx + '" y="' + yy + '" text-anchor="middle" transform="rotate(-90 ' + yx + ' ' + yy
      + ')" font-family="' + b.fam + '" font-size="' + b.aSize + '" fill="' + b.ink + '">'
      + esc(S.ylab || 'CDF') + '</text>');

    b.out.push('</svg>');
    return b.out.join('');
  }

  /* ====================== 图三：Delta area ====================== */
  function delta(res, st) {
    const S = st || {};
    const b = base(S);
    const padL = 64, padR = 26, padT = b.padT + 14, padB = 48;
    const pw = b.W - padL - padR, ph = b.H - padT - padB;

    const ks = res.ks;
    const vals = ks.map((k) => res.delta[k]);
    const lo = Math.min(0, Math.min.apply(null, vals));
    const hi = Math.max.apply(null, vals);
    const span = Math.max(1e-9, hi - lo);
    const y0 = lo, y1 = hi + span * 0.1;

    const xOf = (i) => padL + (ks.length > 1 ? (i / (ks.length - 1)) * pw : pw / 2);
    const yOf = (v) => padT + ph - ((v - y0) / (y1 - y0)) * ph;

    b.out.push('<rect x="' + padL + '" y="' + padT + '" width="' + pw + '" height="' + ph
      + '" fill="none" stroke="#333" stroke-width="0.8"/>');

    const ticks = 5;
    for (let i = 0; i <= ticks; i++) {
      const v = y0 + (y1 - y0) * i / ticks;
      b.out.push('<line x1="' + padL + '" y1="' + yOf(v).toFixed(1) + '" x2="' + (padL + pw) + '" y2="'
        + yOf(v).toFixed(1) + '" stroke="#f2f2f2" stroke-width="1"/>');
      b.out.push('<text x="' + (padL - 6) + '" y="' + (yOf(v) + b.tSize * 0.35).toFixed(1)
        + '" text-anchor="end" font-family="' + b.fam + '" font-size="' + b.tSize + '" fill="' + b.ink + '">'
        + v.toFixed(2) + '</text>');
    }

    let d = '';
    vals.forEach((v, i) => { d += (i ? 'L' : 'M') + xOf(i).toFixed(1) + ' ' + yOf(v).toFixed(1); });
    b.out.push('<path d="' + d + '" fill="none" stroke="' + (S.lineColor || '#333333') + '" stroke-width="1.3"/>');
    vals.forEach((v, i) => {
      b.out.push('<circle cx="' + xOf(i).toFixed(1) + '" cy="' + yOf(v).toFixed(1) + '" r="2.6" fill="'
        + (S.lineColor || '#333333') + '"/>');
      b.out.push('<text x="' + xOf(i).toFixed(1) + '" y="' + (padT + ph + 5 + b.tSize) + '" text-anchor="middle" '
        + 'font-family="' + b.fam + '" font-size="' + b.tSize + '" fill="' + b.ink + '">' + ks[i] + '</text>');
    });

    /* 建议的 k 标一下 */
    const bi = ks.indexOf(res.bestK);
    if (bi >= 0) {
      const x = xOf(bi), y = yOf(vals[bi]);
      b.out.push('<line x1="' + x.toFixed(1) + '" y1="' + padT + '" x2="' + x.toFixed(1) + '" y2="'
        + (padT + ph) + '" stroke="#C43B3B" stroke-width="0.9" stroke-dasharray="4 3"/>');
      b.out.push('<text x="' + x.toFixed(1) + '" y="' + (padT - 5) + '" text-anchor="middle" font-family="'
        + b.fam + '" font-size="' + (b.tSize - 1) + '" fill="#C43B3B">k=' + res.bestK + '</text>');
    }

    b.out.push('<text x="' + (padL + pw / 2) + '" y="' + (b.H - 10) + '" text-anchor="middle" font-family="'
      + b.fam + '" font-size="' + b.aSize + '" fill="' + b.ink + '">' + esc(S.xlab2 || 'k') + '</text>');
    const yx = 18, yy = padT + ph / 2;
    b.out.push('<text x="' + yx + '" y="' + yy + '" text-anchor="middle" transform="rotate(-90 ' + yx + ' ' + yy
      + ')" font-family="' + b.fam + '" font-size="' + b.aSize + '" fill="' + b.ink + '">'
      + esc(S.ylab2 || 'Relative change in area under CDF') + '</text>');

    b.out.push('</svg>');
    return b.out.join('');
  }

  /* ====================== 图四：tracking plot ====================== */
  function tracking(res, st) {
    const S = st || {};
    const b = base(S);
    const n = res.n;
    const ks = res.ks;
    const padL = 56, padR = 22, padT = b.padT + 16, padB = 70;
    const pw = b.W - padL - padR;
    const rowH = Math.max(14, Math.min(88, (b.H - padT - padB) / ks.length));
    const cell = pw / n;

    ks.forEach((k, r) => {
      const y = padT + r * rowH;
      const lab = res.assign[k];
      for (let i = 0; i < n; i++) {
        b.out.push('<rect x="' + (padL + i * cell).toFixed(1) + '" y="' + y.toFixed(1) + '" width="'
          + (cell + 0.4).toFixed(1) + '" height="' + (rowH - 1.5).toFixed(1) + '" shape-rendering="crispEdges" fill="'
          + CL_PAL[lab[i] % CL_PAL.length] + '"/>');
      }
      b.out.push('<text x="' + (padL - 8) + '" y="' + (y + rowH / 2 + b.tSize * 0.35).toFixed(1)
        + '" text-anchor="end" font-family="' + b.fam + '" font-size="' + b.tSize + '" fill="' + b.ink + '">'
        + k + '</text>');
    });

    b.out.push('<text x="' + (padL + pw / 2) + '" y="' + (b.H - 8) + '" text-anchor="middle" font-family="'
      + b.fam + '" font-size="' + b.aSize + '" fill="' + b.ink + '">'
      + esc(S.xlab3 || 'item') + '</text>');
    const yx = 16, yy = padT + rowH * ks.length / 2;
    b.out.push('<text x="' + yx + '" y="' + yy + '" text-anchor="middle" transform="rotate(-90 ' + yx + ' ' + yy
      + ')" font-family="' + b.fam + '" font-size="' + b.aSize + '" fill="' + b.ink + '">k</text>');

    /* 底部样本名（尽量小、隔几个标一个） */
    if (S.showLabels !== false) {
      const lSize = S.labelSize || 4.6;
      const everyN = Math.max(1, Math.ceil((lSize + 1.2) / cell));
      const yb = padT + rowH * ks.length + 6;
      for (let i = 0; i < n; i += everyN) {
        const x = padL + (i + 0.5) * cell;
        b.out.push('<text x="' + x.toFixed(1) + '" y="' + yb + '" transform="rotate(-90 ' + x.toFixed(1) + ' ' + yb
          + ')" text-anchor="end" font-family="' + b.fam + '" font-size="' + lSize + '" fill="' + b.ink + '">'
          + esc(res.items[i]) + '</text>');
      }
    }

    b.out.push('</svg>');
    return b.out.join('');
  }

  root.CONSFIG = { heatmap: heatmap, cdf: cdf, delta: delta, tracking: tracking, RAMPS: RAMPS, CL_PAL: CL_PAL };
})(window);
