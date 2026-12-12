/* WGCNA 出图：软阈值四图 + 聚类树 + 模块相关热图 + 模块-性状热图 + MM/GS 散点 + 核心基因网络
 *
 * 全部纯 SVG。数据来自 WG.analyze() 的返回对象，本文件不做统计。
 */
(function (root) {
  'use strict';

  const MOD_COLORS = ['#2E8B8B', '#1F2A44', '#8C4A3C', '#E5C100', '#4C9A2A', '#C0392B',
    '#000000', '#F0A0B0', '#B06BC0', '#7D6BB0', '#A8C63A', '#C9A227'];

  const S = {
    width: 760,
    height: 520,
    font: 'Arial',
    axisSize: 10,
    labelSize: 9,
    titleSize: 13,
    pointSize: 3.2,
    pointColor: '#D6403A',
    background: '#FFFFFF',
    grid: true,
    heatLow: '#2C5F9E',
    heatMid: '#FFFFFF',
    heatHigh: '#C0392B',
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function fam(f) { return '"' + (f || 'Arial') + '", "Microsoft YaHei", "PingFang SC", sans-serif'; }
  function r1(v) { return Math.round(v * 10) / 10; }
  function T(x, y, text, o) {
    o = o || {};
    return '<text x="' + r1(x) + '" y="' + r1(y) + '"'
      + ' font-family="' + esc(fam(o.font)) + '" font-size="' + (o.size || 10) + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + ' fill="' + esc(o.fill || '#333') + '"'
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + (o.rotate ? ' transform="rotate(' + r1(o.rotate) + ' ' + r1(x) + ' ' + r1(y) + ')"' : '')
      + '>' + esc(text) + '</text>';
  }
  function hex2rgb(h) {
    h = String(h || '#000').replace('#', '');
    if (h.length === 3) h = h[0] + h[0] + h[1] + h[1] + h[2] + h[2];
    const n = parseInt(h, 16);
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  }
  function toHex(c) {
    return '#' + c.map((v) => {
      const s = Math.max(0, Math.min(255, Math.round(v))).toString(16);
      return s.length === 1 ? '0' + s : s;
    }).join('');
  }
  function diverge(t, lo, mid, hi) {
    const a = hex2rgb(lo), b = hex2rgb(mid), c = hex2rgb(hi);
    const k = Math.max(-1, Math.min(1, t));
    if (k < 0) return toHex([0, 1, 2].map((i) => b[i] * (1 + k) + a[i] * (-k)));
    return toHex([0, 1, 2].map((i) => b[i] * (1 - k) + c[i] * k));
  }
  function head(W, H) {
    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '">';
  }
  function bg(W, H, color) { return '<rect width="' + W + '" height="' + H + '" fill="' + esc(color) + '"/>'; }

  function niceTicks(min, max, n) {
    n = n || 5;
    if (!isFinite(min) || !isFinite(max) || min === max) { min = min || 0; max = (max || 1) * 1.2; }
    const raw = (max - min) / n;
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const k = raw / mag;
    const step = (k >= 7.5 ? 10 : k >= 3.5 ? 5 : k >= 1.5 ? 2 : 1) * mag;
    const lo = Math.floor(min / step) * step, hi = Math.ceil(max / step) * step;
    const ticks = [];
    for (let v = lo; v <= hi + step / 2; v += step) ticks.push(Math.abs(v) < step / 1e6 ? 0 : v);
    return { ticks, lo, hi, step };
  }
  function fmt(v, step) { return step >= 1 ? String(Math.round(v)) : v.toFixed(step >= 0.1 ? 1 : 2); }

  /* ------------------------------ 1/2. 软阈值散点 ------------------------------ */
  function figSft(r, opt) {
    const o = Object.assign({}, S, opt || {});
    const W = o.width, H = o.height;
    const M = { l: 62, r: 26, t: 42, b: 48 };
    const data = r.sft;
    const ys = data.map((d) => d[o.metric || 'r2']);
    const tk = niceTicks(Math.min.apply(null, ys.concat([0])), Math.max.apply(null, ys), 5);
    const tkX = niceTicks(1, data.length, 6);
    const X = (p) => M.l + (p - 1) / (data.length - 1) * (W - M.l - M.r);
    const Y = (v) => H - M.b - (v - tk.lo) / (tk.hi - tk.lo) * (H - M.t - M.b);
    const p = [head(W, H), bg(W, H, o.background)];
    const title = o.metric === 'meanK' ? 'Mean connectivity' : 'Scale independence';
    p.push(T(W / 2, 22, title, { size: o.titleSize, weight: 600, anchor: 'middle', font: o.font }));

    tk.ticks.forEach((t) => {
      const y = Y(t);
      if (o.grid) p.push('<line x1="' + M.l + '" y1="' + r1(y) + '" x2="' + (W - M.r) + '" y2="' + r1(y) + '" stroke="#EEE"/>');
      p.push(T(M.l - 8, y + 3.5, o.metric === 'meanK' ? String(Math.round(t)) : t.toFixed(1),
        { size: o.axisSize, anchor: 'end', fill: '#555', font: o.font }));
    });
    tkX.ticks.forEach((t) => {
      if (t < 1 || t > data.length) return;
      p.push(T(X(t), H - M.b + 16, String(t), { size: o.axisSize, anchor: 'middle', fill: '#555', font: o.font }));
    });
    p.push(T(W / 2, H - 12, 'Soft Threshold (power)', { size: o.axisSize + 1, anchor: 'middle', fill: '#333', font: o.font }));
    p.push('<text x="16" y="' + r1(H / 2) + '" font-family="' + esc(fam(o.font)) + '" font-size="' + (o.axisSize + 1)
      + '" fill="#333" text-anchor="middle" transform="rotate(-90 16 ' + r1(H / 2) + ')">'
      + esc(o.metric === 'meanK' ? 'Mean Connectivity' : 'Scale Free Topology Model Fit, signed R^2') + '</text>');

    /* 0.8 参考线（仅 R² 图） */
    if (o.metric !== 'meanK' && 0.8 >= tk.lo && 0.8 <= tk.hi) {
      p.push('<line x1="' + M.l + '" y1="' + r1(Y(0.8)) + '" x2="' + (W - M.r) + '" y2="' + r1(Y(0.8))
        + '" stroke="#E0A0A0" stroke-dasharray="4 3"/>');
      p.push(T(W - M.r - 4, Y(0.8) - 4, '0.8', { size: o.axisSize - 1, anchor: 'end', fill: '#C07070', font: o.font }));
    }

    data.forEach((d) => {
      const x = X(d.power), y = Y(d[o.metric || 'r2']);
      const isBest = d.power === r.power;
      p.push('<circle cx="' + r1(x) + '" cy="' + r1(y) + '" r="' + (isBest ? o.pointSize + 1.4 : o.pointSize)
        + '" fill="' + (isBest ? '#1F6FBF' : o.pointColor) + '"><title>power ' + d.power + '：'
        + (o.metric === 'meanK' ? '平均连接度 ' + Math.round(d.meanK) : 'R² ' + d.r2.toFixed(3)) + '</title></circle>');
      p.push(T(x, y - 6, String(d.power), { size: o.labelSize - 1, anchor: 'middle', fill: '#666', font: o.font }));
    });

    if (o.metric !== 'meanK') {
      p.push(T(M.l + 10, H - M.b - 12, '选中 power = ' + r.power + '（R² = ' + r.fit.r2.toFixed(2) + '）',
        { size: o.axisSize, fill: '#1F6FBF', font: o.font }));
    }
    p.push('</svg>');
    return p.join('');
  }

  /* ------------------------------ 3. 连接度直方图 ------------------------------ */
  function figHist(r, opt) {
    const o = Object.assign({}, S, opt || {});
    const W = o.width, H = o.height;
    const M = { l: 62, r: 26, t: 42, b: 48 };
    const k = Array.from(r.k).filter((x) => x > 0).sort((a, b) => a - b);
    const nb = Math.min(14, Math.max(6, Math.round(Math.sqrt(k.length))));
    const lo = 0, hi = k[k.length - 1] || 1;
    const bw = (hi - lo) / nb;
    const bins = new Array(nb).fill(0);
    k.forEach((v) => {
      let b = Math.floor((v - lo) / bw);
      if (b >= nb) b = nb - 1;
      if (b >= 0) bins[b] += 1;
    });
    const maxC = Math.max.apply(null, bins.concat([1]));
    const tkY = niceTicks(0, maxC, 4);
    const tkX = niceTicks(lo, hi, 5);
    const X = (v) => M.l + (v - tkX.lo) / (tkX.hi - tkX.lo) * (W - M.l - M.r);
    const Y = (v) => H - M.b - v / tkY.hi * (H - M.t - M.b);
    const p = [head(W, H), bg(W, H, o.background)];
    p.push(T(W / 2, 22, 'Histogram of Connectivity with Power:' + r.power,
      { size: o.titleSize, weight: 600, anchor: 'middle', font: o.font }));
    tkY.ticks.forEach((t) => {
      if (o.grid) p.push('<line x1="' + M.l + '" y1="' + r1(Y(t)) + '" x2="' + (W - M.r) + '" y2="' + r1(Y(t)) + '" stroke="#EEE"/>');
      p.push(T(M.l - 8, Y(t) + 3.5, String(Math.round(t)), { size: o.axisSize, anchor: 'end', fill: '#555', font: o.font }));
    });
    tkX.ticks.forEach((t) => {
      p.push(T(X(t), H - M.b + 16, String(Math.round(t)), { size: o.axisSize, anchor: 'middle', fill: '#555', font: o.font }));
    });
    p.push(T(W / 2, H - 12, 'Connectivity', { size: o.axisSize + 1, anchor: 'middle', fill: '#333', font: o.font }));
    p.push('<text x="16" y="' + r1(H / 2) + '" font-family="' + esc(fam(o.font)) + '" font-size="' + (o.axisSize + 1)
      + '" fill="#333" text-anchor="middle" transform="rotate(-90 16 ' + r1(H / 2) + ')">Frequency</text>');
    bins.forEach((c, i) => {
      const x0 = X(lo + i * bw), x1 = X(lo + (i + 1) * bw);
      p.push('<rect x="' + r1(x0 + 1) + '" y="' + r1(Y(c)) + '" width="' + r1(Math.max(x1 - x0 - 2, 1))
        + '" height="' + r1(H - M.b - Y(c)) + '" fill="none" stroke="#5A5A5A" stroke-width="1"><title>'
        + Math.round(lo + i * bw) + '–' + Math.round(lo + (i + 1) * bw) + '：' + c + ' 个基因</title></rect>');
    });
    p.push('</svg>');
    return p.join('');
  }

  /* ------------------------------ 4. 无尺度检验 ------------------------------ */
  function figSftCheck(r, opt) {
    const o = Object.assign({}, S, opt || {});
    const W = o.width, H = o.height;
    const M = { l: 66, r: 30, t: 52, b: 48 };
    const k = Array.from(r.k).filter((x) => x > 0);
    const lo = Math.min.apply(null, k), hi = Math.max.apply(null, k);
    const nb = Math.min(10, Math.max(4, Math.round(Math.sqrt(k.length))));
    const bw = (hi - lo) / nb;
    const xs = [], ys = [];
    for (let b = 0; b < nb; b++) {
      const cnt = k.filter((v) => v >= lo + b * bw && v < lo + (b + 1) * bw).length;
      if (!cnt) continue;
      xs.push(Math.log10(lo + (b + 0.5) * bw));
      ys.push(Math.log10(cnt / (k.length * bw)));
    }
    const tkX = niceTicks(Math.min.apply(null, xs), Math.max.apply(null, xs), 5);
    const tkY = niceTicks(Math.min.apply(null, ys), Math.max.apply(null, ys), 5);
    const X = (v) => M.l + (v - tkX.lo) / (tkX.hi - tkX.lo) * (W - M.l - M.r);
    const Y = (v) => H - M.b - (v - tkY.lo) / (tkY.hi - tkY.lo) * (H - M.t - M.b);
    const p = [head(W, H), bg(W, H, o.background)];
    p.push(T(W / 2, 24, 'Check Scale Free Topology with Power:' + r.power,
      { size: o.titleSize, weight: 600, anchor: 'middle', font: o.font }));
    p.push(T(W / 2, 42, 'scale R^2=' + r.fit.r2.toFixed(2) + ', slope=' + r.fit.slope.toFixed(2),
      { size: o.axisSize, anchor: 'middle', fill: '#555', font: o.font }));
    tkX.ticks.forEach((t) => p.push(T(X(t), H - M.b + 16, t.toFixed(1), { size: o.axisSize, anchor: 'middle', fill: '#555', font: o.font })));
    tkY.ticks.forEach((t) => p.push(T(M.l - 8, Y(t) + 3.5, t.toFixed(1), { size: o.axisSize, anchor: 'end', fill: '#555', font: o.font })));
    p.push(T(W / 2, H - 12, 'log10(k)', { size: o.axisSize + 1, anchor: 'middle', fill: '#333', font: o.font }));
    p.push('<text x="18" y="' + r1(H / 2) + '" font-family="' + esc(fam(o.font)) + '" font-size="' + (o.axisSize + 1)
      + '" fill="#333" text-anchor="middle" transform="rotate(-90 18 ' + r1(H / 2) + ')">log10(p(k))</text>');

    /* 回归线 */
    const mx = xs.reduce((a, b) => a + b, 0) / xs.length;
    const my = ys.reduce((a, b) => a + b, 0) / ys.length;
    let sxy = 0, sxx = 0;
    xs.forEach((x, i) => { sxy += (x - mx) * (ys[i] - my); sxx += (x - mx) ** 2; });
    const b1 = sxx ? sxy / sxx : 0, b0 = my - b1 * mx;
    p.push('<line x1="' + r1(X(tkX.lo)) + '" y1="' + r1(Y(b0 + b1 * tkX.lo)) + '" x2="' + r1(X(tkX.hi))
      + '" y2="' + r1(Y(b0 + b1 * tkX.hi)) + '" stroke="#333" stroke-width="1.2"/>');
    xs.forEach((x, i) => {
      p.push('<circle cx="' + r1(X(x)) + '" cy="' + r1(Y(ys[i])) + '" r="' + o.pointSize + '" fill="none" stroke="'
        + o.pointColor + '" stroke-width="1.2"><title>log10(k)=' + x.toFixed(2) + ', log10(p)=' + ys[i].toFixed(2) + '</title></circle>');
    });
    p.push('</svg>');
    return p.join('');
  }

  /* ------------------------------ 5. 聚类树 + 模块色条 ------------------------------ */
  function figDendro(r, opt) {
    const o = Object.assign({}, S, opt || {});
    const W = o.width, H = Math.max(360, o.height);
    const M = { l: 60, r: 24, t: 36, b: 76 };
    const root = r.tree;
    const leaves = [];
    (function collect(nd) { if (nd.leaf) leaves.push(nd); else { collect(nd.left); collect(nd.right); } })(root);
    /* 叶序 = 从左到右，与成员索引对齐 */
    leaves.forEach((lf, i) => { lf.x = i; });
    const nLeaf = leaves.length;
    const maxH = root.h || 1;
    const xOf = (x) => M.l + (x + 0.5) / nLeaf * (W - M.l - M.r);
    const yOf = (h) => M.t + (1 - h / maxH) * (H - M.t - M.b - 26);   // 根在上、叶在下

    const p = [head(W, H), bg(W, H, o.background)];
    p.push(T(W / 2, 20, 'Cluster Dendrogram', { size: o.titleSize, weight: 600, anchor: 'middle', font: o.font }));
    /* y 轴刻度 */
    niceTicks(0, maxH, 4).ticks.forEach((t) => {
      p.push(T(M.l - 8, yOf(t) + 3.5, t.toFixed(2), { size: o.axisSize, anchor: 'end', fill: '#666', font: o.font }));
    });

    /* 画树（后序，先子后父） */
    (function draw(nd) {
      if (nd.leaf) { nd._x = nd.x; return nd._x; }
      const xl = draw(nd.left), xr = draw(nd.right);
      const y = yOf(nd.h);
      const yl = nd.left.leaf ? y : yOf(nd.left.h);
      const yr = nd.right.leaf ? y : yOf(nd.right.h);
      p.push('<path d="M' + r1(xOf(xl)) + ' ' + r1(yl) + 'L' + r1(xOf(xl)) + ' ' + r1(y)
        + 'L' + r1(xOf(xr)) + ' ' + r1(y) + 'L' + r1(xOf(xr)) + ' ' + r1(yr) + '" fill="none" stroke="#5A5A5A" stroke-width="0.7"/>');
      nd._x = (xl + xr) / 2;
      return nd._x;
    })(root);

    /* 模块色条 */
    const modOf = new Map();
    r.modules.forEach((md, i) => md.members.forEach((g) => modOf.set(g, i)));
    const barY = H - M.b + 6, barH = 16;
    leaves.forEach((lf) => {
      const mi = modOf.has(lf.id) ? modOf.get(lf.id) : -1;
      const color = mi >= 0 ? MOD_COLORS[mi % MOD_COLORS.length] : '#BFC4CE';
      p.push('<rect x="' + r1(M.l + (lf.x) / nLeaf * (W - M.l - M.r)) + '" y="' + barY
        + '" width="' + r1((W - M.l - M.r) / nLeaf + 0.6) + '" height="' + barH + '" fill="' + color + '"/>');
    });
    p.push(T(M.l - 8, barY + barH * 0.7, 'Merged', { size: o.labelSize, anchor: 'end', fill: '#444', font: o.font }));
    /* 图例：标出每个模块在叶序上分成几段——模块合并是跨分支的，段数 > 1 属正常 */
    const segCount = r.modules.map(() => 0);
    {
      let prev = -2;
      leaves.forEach((lf) => {
        const mi = modOf.has(lf.id) ? modOf.get(lf.id) : -1;
        if (mi >= 0 && mi !== prev) segCount[mi] += 1;
        prev = mi;
      });
    }
    let lx = M.l, ly = barY + barH + 16;
    r.modules.forEach((md, i) => {
      if (lx > W - 176) { lx = M.l; ly += 13; }
      p.push('<rect x="' + r1(lx) + '" y="' + r1(ly - 8) + '" width="9" height="9" fill="'
        + MOD_COLORS[i % MOD_COLORS.length] + '"/>');
      const seg = segCount[i] > 1 ? '，' + segCount[i] + ' 段' : '';
      p.push(T(lx + 12, ly, 'M' + (i + 1) + '（' + md.size + seg + '）', { size: o.labelSize, fill: '#333', font: o.font }));
      lx += 96;
    });
    p.push('</svg>');
    return p.join('');
  }

  /* ------------------------------ 6/7. 热图（通用） ------------------------------ */
  function figHeat(mat, rowLabels, colLabels, opt) {
    const o = Object.assign({}, S, opt || {});
    const W = o.width, H = o.height;
    const M = { l: o.marginLeft || 70, r: 92, t: 44, b: 34 };
    const nr = mat.length, nc = mat[0].length;
    const cw = (W - M.l - M.r) / nc, ch = (H - M.t - M.b) / nr;
    const p = [head(W, H), bg(W, H, o.background)];
    if (o.title) p.push(T(W / 2, 22, o.title, { size: o.titleSize, weight: 600, anchor: 'middle', font: o.font }));
    for (let i = 0; i < nr; i++) {
      for (let j = 0; j < nc; j++) {
        const v = mat[i][j];
        const color = diverge(v, o.heatLow, o.heatMid, o.heatHigh);
        p.push('<rect x="' + r1(M.l + j * cw) + '" y="' + r1(M.t + i * ch) + '" width="' + r1(cw)
          + '" height="' + r1(ch) + '" fill="' + color + '"><title>' + esc(rowLabels[i] + ' × ' + colLabels[j]
          + '：' + v.toFixed(2)) + '</title></rect>');
        if (o.showValue !== false && cw > 34 && ch > 20) {
          const note = o.notes && o.notes[i] ? o.notes[i][j] : null;
          const txt = note != null ? v.toFixed(2) + ' (' + note + ')' : v.toFixed(2);
          p.push(T(M.l + j * cw + cw / 2, M.t + i * ch + ch / 2 + 4, txt,
            { size: o.labelSize, anchor: 'middle', fill: Math.abs(v) > 0.55 ? '#FFFFFF' : '#222', font: o.font }));
        }
      }
      p.push(T(M.l - 8, M.t + i * ch + ch / 2 + 4, rowLabels[i],
        { size: o.labelSize + 0.5, anchor: 'end', fill: '#333', font: o.font }));
    }
    colLabels.forEach((c, j) => {
      p.push(T(M.l + j * cw + cw / 2, M.t + nr * ch + 16, c,
        { size: o.labelSize + 1, anchor: 'middle', fill: '#333', font: o.font }));
    });
    p.push('<rect x="' + M.l + '" y="' + M.t + '" width="' + r1(cw * nc) + '" height="' + r1(ch * nr)
      + '" fill="none" stroke="#DDD" stroke-width="0.8"/>');

    /* 色标 */
    const cbX = W - M.r + 20, cbY = M.t, cbH = Math.min(H - M.t - M.b, 150), cbW = 11;
    for (let i = 0; i < 30; i++) {
      const t = 1 - (i + 0.5) / 30 * 2;
      p.push('<rect x="' + cbX + '" y="' + r1(cbY + cbH * i / 30) + '" width="' + cbW + '" height="' + r1(cbH / 30 + 0.5)
        + '" fill="' + diverge(t, o.heatLow, o.heatMid, o.heatHigh) + '"/>');
    }
    [-1, -0.5, 0, 0.5, 1].forEach((v, k) => {
      p.push(T(cbX + cbW + 4, cbY + cbH * k / 4 + 3.5, v.toFixed(1),
        { size: o.labelSize - 1, fill: '#555', font: o.font }));
    });
    p.push(T(cbX + cbW / 2, cbY - 8, o.legendTitle || '', { size: o.labelSize, anchor: 'middle', fill: '#333', font: o.font }));
    p.push('</svg>');
    return p.join('');
  }

  /* ------------------------------ 8. MM vs GS 散点 ------------------------------ */
  function figMmGs(r, moduleIdx, opt) {
    const o = Object.assign({}, S, opt || {});
    const W = o.width, H = o.height;
    const M = { l: 66, r: 30, t: 52, b: 50 };
    const rows = r.mmGs[moduleIdx] || [];
    const trait = r.traits[0] ? r.traits[0].name : 'trait';
    const xs = rows.map((d) => Math.abs(d.mm));
    const ys = rows.map((d) => Math.abs(d.gs));
    const tkX = niceTicks(0, Math.max.apply(null, xs.concat([0.1])), 5);
    const tkY = niceTicks(0, Math.max.apply(null, ys.concat([0.1])), 5);
    const X = (v) => M.l + (v - tkX.lo) / (tkX.hi - tkX.lo) * (W - M.l - M.r);
    const Y = (v) => H - M.b - (v - tkY.lo) / (tkY.hi - tkY.lo) * (H - M.t - M.b);
    const p = [head(W, H), bg(W, H, o.background)];
    p.push(T(W / 2, 26, 'Module membership vs. gene significance', { size: o.titleSize, weight: 600, anchor: 'middle', font: o.font }));
    tkX.ticks.forEach((t) => {
      if (o.grid) p.push('<line x1="' + r1(X(t)) + '" y1="' + M.t + '" x2="' + r1(X(t)) + '" y2="' + (H - M.b) + '" stroke="#F2F2F2"/>');
      p.push(T(X(t), H - M.b + 16, t.toFixed(1), { size: o.axisSize, anchor: 'middle', fill: '#555', font: o.font }));
    });
    tkY.ticks.forEach((t) => {
      if (o.grid) p.push('<line x1="' + M.l + '" y1="' + r1(Y(t)) + '" x2="' + (W - M.r) + '" y2="' + r1(Y(t)) + '" stroke="#F2F2F2"/>');
      p.push(T(M.l - 8, Y(t) + 3.5, t.toFixed(1), { size: o.axisSize, anchor: 'end', fill: '#555', font: o.font }));
    });
    const modName = 'M' + (moduleIdx + 1);
    p.push(T(W / 2, H - 12, 'Module Membership in ' + modName + ' module',
      { size: o.axisSize + 1, anchor: 'middle', fill: '#333', font: o.font }));
    p.push('<text x="18" y="' + r1(H / 2) + '" font-family="' + esc(fam(o.font)) + '" font-size="' + (o.axisSize + 1)
      + '" fill="#333" text-anchor="middle" transform="rotate(-90 18 ' + r1(H / 2) + ')">'
      + esc('Gene significance for ' + trait) + '</text>');
    p.push('<rect x="' + M.l + '" y="' + M.t + '" width="' + (W - M.l - M.r) + '" height="' + (H - M.t - M.b)
      + '" fill="none" stroke="#999" stroke-width="1"/>');
    const color = MOD_COLORS[moduleIdx % MOD_COLORS.length];
    rows.forEach((d) => {
      p.push('<circle cx="' + r1(X(Math.abs(d.mm))) + '" cy="' + r1(Y(Math.abs(d.gs))) + '" r="' + o.pointSize
        + '" fill="' + color + '" fill-opacity="0.85"><title>' + esc(d.gene + '：MM ' + d.mm.toFixed(2)
        + ', GS ' + d.gs.toFixed(2) + ', k ' + d.k.toFixed(0)) + '</title></circle>');
    });
    p.push('</svg>');
    return p.join('');
  }

  /* ------------------------------ 9. 核心基因网络 ------------------------------ */
  function figNetwork(r, moduleIdx, opt) {
    const o = Object.assign({}, S, opt || {});
    const W = o.width, H = o.height;
    const topN = o.topNode || 30, wCut = o.edgeCut == null ? 0.1 : o.edgeCut;
    const md = r.modules[moduleIdx];
    if (!md) return head(W, H) + bg(W, H, o.background) + '</svg>';
    const rows = (r.mmGs[moduleIdx] || []).slice(0, topN);
    const n = rows.length;
    const idx = {};
    rows.forEach((d, i) => { idx[d.gene] = i; });

    /* 圆环布局：按连接度排 */
    const cx = W / 2, cy = H / 2 + 6, R = Math.min(W, H) * 0.36;
    const pos = rows.map((d, i) => {
      const a = -Math.PI / 2 + 2 * Math.PI * i / n;
      return { x: cx + R * Math.cos(a), y: cy + R * Math.sin(a) };
    });
    const p = [head(W, H), bg(W, H, o.background)];
    p.push(T(W / 2, 22, 'Core genes in M' + (moduleIdx + 1) + '（top ' + topN + '，权重 > ' + wCut + '）',
      { size: o.titleSize, weight: 600, anchor: 'middle', font: o.font }));

    /* 边：用邻接矩阵 A 的权重（同一模块内） */
    const gi = {};
    r.genes.forEach((g, i) => { gi[g] = i; });
    let nEdge = 0;
    for (let i = 0; i < n; i++) {
      const ai = gi[rows[i].gene];
      for (let j = i + 1; j < n; j++) {
        const aj = gi[rows[j].gene];
        if (ai == null || aj == null) continue;
        const w = r.A[ai * r.nGenes + aj];
        if (w < wCut) continue;
        nEdge += 1;
        p.push('<line x1="' + r1(pos[i].x) + '" y1="' + r1(pos[i].y) + '" x2="' + r1(pos[j].x) + '" y2="' + r1(pos[j].y)
          + '" stroke="#9AA3B2" stroke-width="' + r1(0.3 + w * 2) + '" opacity="' + r1(0.15 + w * 0.7) + '"/>');
      }
    }
    const color = MOD_COLORS[moduleIdx % MOD_COLORS.length];
    const maxK = Math.max.apply(null, rows.map((d) => d.k).concat([1]));
    rows.forEach((d, i) => {
      const rad = 3 + 6 * Math.sqrt(d.k / maxK);
      p.push('<circle cx="' + r1(pos[i].x) + '" cy="' + r1(pos[i].y) + '" r="' + r1(rad) + '" fill="' + color
        + '" stroke="#fff" stroke-width="0.8"><title>' + esc(d.gene + '：k=' + d.k.toFixed(0)
        + ', MM=' + d.mm.toFixed(2) + ', GS=' + d.gs.toFixed(2)) + '</title></circle>');
      p.push(T(pos[i].x, pos[i].y - rad - 4, d.gene, { size: o.labelSize - 1, anchor: 'middle', fill: '#444', font: o.font }));
    });
    p.push(T(W / 2, H - 12, n + ' 个节点 / ' + nEdge + ' 条边（权重阈值 ' + wCut + '）',
      { size: o.axisSize, anchor: 'middle', fill: '#666', font: o.font }));
    p.push('</svg>');
    return p.join('');
  }

  root.WF = {
    S, MOD_COLORS,
    figSft, figHist, figSftCheck, figDendro, figHeat, figMmGs, figNetwork,
  };
})(typeof window !== 'undefined' ? window : globalThis);
