/* 带 P 值的线柱组合图：数据一折线（末时间点两两检验）+ 数据二柱状（组间两两检验）
 * 复用 difflin_core.js 的 DIFFLINE.compute / DIFFLINE.render 处理折线面板，
 * 本文件负责数据二柱状面板与组合布局。
 * 脚本顺序：corrheat_core → difflin_core → linebar_core。
 */
(function (root) {
  'use strict';

  const DEFAULT_STYLE = {
    font: 'Arial', fontSize: 9,
    colors: ['#D62728', '#1F3FA5', '#2CA02C', '#9467BD', '#8C564B'],
    width: 760, height: 620,
    curvature: 0, lineWidth: 2, pointSize: 3.4, errorWidth: 1.1, capSize: 3,
    barWidth: 0.58, showBand: true, bandFrom: 0.42, bandAlpha: 0.20,
    showLineError: true, showPoints: true,
    leftFmt: 'value', rightFmt: 'star', bracketSize: 8,
    title: '', titleSize: 13, titleColor: '#1c2230',
    xTitle: 'Age', yTitle: 'Weight', barYTitle: '', labelSize: 9, axisColor: '#333333',
    showLegend: true, legendSize: 9,
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function family(f) { return '"' + (f || 'Arial') + '", "Microsoft YaHei", sans-serif'; }
  function r2(v) { return Math.round(v * 100) / 100; }
  function mean(a) { return a.reduce((s, x) => s + x, 0) / (a.length || 1); }
  function sd(a) {
    if (a.length < 2) return 0;
    const m = mean(a);
    return Math.sqrt(a.reduce((s, x) => s + (x - m) ** 2, 0) / (a.length - 1));
  }
  function tCrit(df) {
    const z = 1.959963984540054;
    if (df > 120) return z;
    const inv = 1 / df;
    return z + (z ** 3 + z) / 4 * inv + (5 * z ** 5 + 16 * z ** 3 + 3 * z) / 96 * inv * inv;
  }
  function stars(p) {
    if (!isFinite(p)) return 'ns';
    return p < 0.001 ? '***' : p < 0.01 ? '**' : p < 0.05 ? '*' : 'ns';
  }
  function num(v) {
    const s = String(v == null ? '' : v).trim().replace(/,/g, '');
    if (s === '' || /^(na|nan|null|-)$/i.test(s)) return NaN;
    const x = Number(s);
    return isFinite(x) ? x : NaN;
  }
  function rankAvg(a) {
    const idx = a.map((v, i) => i).sort((x, y) => a[x] - a[y]);
    const r = new Array(a.length);
    let i = 0;
    while (i < idx.length) {
      let j = i;
      while (j + 1 < idx.length && a[idx[j + 1]] === a[idx[i]]) j++;
      for (let k = i; k <= j; k++) r[idx[k]] = (i + j) / 2 + 1;
      i = j + 1;
    }
    return r;
  }
  function tTest(a, b, paired) {
    if (paired) {
      const n = Math.min(a.length, b.length), d = [];
      for (let i = 0; i < n; i++) d.push(a[i] - b[i]);
      if (d.length < 2) return { stat: NaN, p: NaN };
      const t = mean(d) / (sd(d) / Math.sqrt(d.length)), df = d.length - 1;
      if (typeof CH === 'undefined' || typeof CH.ibeta !== 'function') return { stat: t, p: NaN };
      return { stat: t, p: CH.ibeta(df / 2, 0.5, df / (df + t * t)) };
    }
    const n1 = a.length, n2 = b.length;
    if (n1 < 2 || n2 < 2) return { stat: NaN, p: NaN };
    const s2 = ((n1 - 1) * sd(a) ** 2 + (n2 - 1) * sd(b) ** 2) / (n1 + n2 - 2);
    const se = Math.sqrt(s2 * (1 / n1 + 1 / n2));
    if (!(se > 0)) return { stat: NaN, p: NaN };
    const t = (mean(a) - mean(b)) / se, df = n1 + n2 - 2;
    if (typeof CH === 'undefined' || typeof CH.ibeta !== 'function') return { stat: t, p: NaN };
    return { stat: t, p: CH.ibeta(df / 2, 0.5, df / (df + t * t)) };
  }
  function mwu(a, b) {
    const n1 = a.length, n2 = b.length;
    if (!n1 || !n2) return { stat: NaN, p: NaN };
    const all = a.concat(b), r = rankAvg(all);
    let R1 = 0;
    for (let i = 0; i < n1; i++) R1 += r[i];
    const U = R1 - n1 * (n1 + 1) / 2, counts = {};
    all.forEach((v) => { counts[v] = (counts[v] || 0) + 1; });
    let tie = 0;
    Object.keys(counts).forEach((k) => { const t = counts[k]; tie += t ** 3 - t; });
    const N = n1 + n2, varU = n1 * n2 / 12 * ((N + 1) - tie / (N * (N - 1)));
    if (!(varU > 0) || typeof CH === 'undefined' || typeof CH.normSF !== 'function') return { stat: U, p: NaN };
    const zRaw = (U - n1 * n2 / 2) / Math.sqrt(varU);
    const cc = Math.max(0, Math.abs(zRaw) - 0.5 / Math.sqrt(varU));
    return { stat: U, p: Math.min(1, 2 * CH.normSF(cc)) };
  }
  function test(a, b, method, paired) {
    return method === 'wilcoxon' ? mwu(a, b) : tTest(a, b, paired);
  }

  /* 数据二：首列分组名、第二列数值 */
  function computeBar(rows, method, paired, error) {
    if (!rows || rows.length < 3) throw new Error('数据二至少表头 + 2 行');
    const groups = [], vals = [];
    for (let i = 1; i < rows.length; i++) {
      const r = rows[i] || [], g = String(r[0] == null ? '' : r[0]).trim(), v = num(r[1]);
      if (!g || !isFinite(v)) continue;
      let gi = groups.indexOf(g);
      if (gi < 0) { groups.push(g); gi = groups.length - 1; vals.push([]); }
      vals[gi].push(v);
    }
    if (groups.length < 2) throw new Error('数据二至少要有 2 个分组');
    const means = vals.map(mean);
    const errs = vals.map((a) => {
      if (a.length < 2) return 0;
      const s = sd(a), n = a.length;
      return error === 'sd' ? s : error === 'ci' ? tCrit(n - 1) * s / Math.sqrt(n) : s / Math.sqrt(n);
    });
    const tests = [];
    for (let i = 0; i < groups.length; i++) {
      for (let j = i + 1; j < groups.length; j++) {
        let a = vals[i], b = vals[j];
        if (paired) { const n = Math.min(a.length, b.length); a = a.slice(0, n); b = b.slice(0, n); }
        const t = test(a, b, method, paired);
        tests.push({ i, j, g1: groups[i], g2: groups[j], stat: t.stat, p: t.p, star: stars(t.p) });
      }
    }
    const yMax = Math.max.apply(null, means.map((m, i) => m + errs[i]));
    return { groups, vals, means, errs, tests, yMax,
      varName: String(rows[0][1] == null ? '' : rows[0][1]).trim() };
  }

  function compute(rows1, rows2, method, kind, paired, error, curvature) {
    if (!rows2 || rows2.length < 3) throw new Error('请先载入数据二（柱状图数据）');
    const line = DIFFLINE.compute(rows1, method, kind, paired, error, curvature);
    const bar = computeBar(rows2, method, paired, error);
    /* 组名一致性核对（数据二组名须在数据一中） */
    const warn = bar.groups.filter((g) => line.names.indexOf(g) < 0);
    return { line, bar, method, paired, error, warn };
  }

  /* Catmull-Rom 折线 */
  function curvePath(pts, curv) {
    if (!pts.length) return '';
    if (curv < 0 || pts.length < 3) return 'M' + pts.map((q) => r2(q[0]) + ' ' + r2(q[1])).join(' L');
    const tension = 0.5 + 0.5 * Math.min(1, curv);
    let d = 'M' + r2(pts[0][0]) + ' ' + r2(pts[0][1]);
    for (let i = 0; i < pts.length - 1; i++) {
      const p0 = pts[i - 1] || pts[i], p1 = pts[i], p2 = pts[i + 1], p3 = pts[i + 2] || p2;
      d += ' C' + r2(p1[0] + (p2[0] - p0[0]) / 6 * tension) + ' ' + r2(p1[1] + (p2[1] - p0[1]) / 6 * tension)
        + ' ' + r2(p2[0] - (p3[0] - p1[0]) / 6 * tension) + ' ' + r2(p2[1] - (p3[1] - p1[1]) / 6 * tension)
        + ' ' + r2(p2[0]) + ' ' + r2(p2[1]);
    }
    return d;
  }

  function bracket(p, x1, x2, y1, y2, label, st) {
    const tick = 5;
    p.push('<path d="M' + r2(x1) + ' ' + r2(y1) + ' L' + r2(x1) + ' ' + r2(y2)
      + ' M' + r2(x1) + ' ' + r2(y1) + ' L' + r2(x1 + tick) + ' ' + r2(y1)
      + ' M' + r2(x1) + ' ' + r2(y2) + ' L' + r2(x1 + tick) + ' ' + r2(y2)
      + '" fill="none" stroke="#222222" stroke-width="0.9"/>');
    p.push('<text x="' + r2(x1 + tick + 2) + '" y="' + r2((y1 + y2) / 2 + st.bracketSize * 0.35)
      + '" font-size="' + st.bracketSize + '" fill="#222222">' + esc(label) + '</text>');
  }

  function render(data, styleIn) {
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    if (!data || !data.line) {
      return '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="60"><text x="10" y="35">无数据</text></svg>';
    }
    const W = Math.max(720, Number(st.width) || 1080), H = Math.max(400, Number(st.height) || 620);
    const titleH = st.title ? Number(st.titleSize) + 10 : 0;
    const legendH = st.showLegend ? 30 : 8;
    const gap = 14, panelW = (W - gap * 3) / 2;
    const panelH = H - titleH - legendH - gap * 2;
    const p = [];
    p.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(family(st.font)) + '">');
    p.push('<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');
    if (st.title) {
      p.push('<text x="' + r2(W / 2) + '" y="' + r2(Number(st.titleSize) + 2)
        + '" font-size="' + st.titleSize + '" font-weight="600" fill="' + esc(st.titleColor)
        + '" text-anchor="middle">' + esc(st.title) + '</text>');
    }

    /* ============ 左：折线面板 ============ */
    const L = data.line;
    const lx = gap, ly = titleH + gap;
    const ml = 56, mr = 64, mt = 12, mb = 46 + (st.xTitle ? 14 : 0);
    const lw = panelW - ml - mr, lh = panelH - mt - mb;
    const xLo = Math.min.apply(null, L.xs), xHi = Math.max.apply(null, L.xs);
    const xSpan = (xHi - xLo) || 1;
    const ySpan = (L.yMax - L.yMin) || 1;
    const yLo = L.yMin - ySpan * 0.05, yHi = L.yMax + ySpan * 0.17;
    const mX = (x) => lx + ml + (x - xLo) / xSpan * lw;
    const mY = (v) => ly + mt + lh - (v - yLo) / (yHi - yLo) * lh;
    p.push('<g>');
    if (st.showBand) {
      const bx = mX(xLo + xSpan * Number(st.bandFrom));
      p.push('<rect x="' + r2(bx) + '" y="' + r2(ly + mt) + '" width="' + r2(mX(xHi) - bx)
        + '" height="' + r2(lh) + '" fill="' + (st.background === false ? '#BFBFBF' : '#D9D9D9')
        + '" opacity="' + Number(st.bandAlpha) + '"/>');
    }
    const stepY = Math.pow(10, Math.floor(Math.log10(yHi - yLo))) / 2;
    for (let v = Math.ceil(yLo / stepY) * stepY; v <= yHi + 1e-9; v += stepY) {
      const y = r2(mY(v));
      p.push('<line x1="' + r2(lx + ml) + '" y1="' + y + '" x2="' + r2(lx + ml + lw)
        + '" y2="' + y + '" stroke="#F2F2F2" stroke-width="0.8"/>');
      p.push('<text x="' + r2(lx + ml - 6) + '" y="' + r2(y + st.fontSize * 0.35) + '" font-size="'
        + st.fontSize + '" fill="#333" text-anchor="end">' + esc(String(Number(v.toFixed(3)))) + '</text>');
    }
    L.xs.forEach((xv, i) => {
      if (i % 2 && i !== L.xs.length - 1) return;
      const cx = r2(mX(xv)), by = r2(mY(yLo));
      p.push('<text x="' + cx + '" y="' + r2(by + st.labelSize + 11) + '" font-size="'
        + st.labelSize + '" fill="#222" text-anchor="middle">' + esc(L.labels[i]) + '</text>');
    });
    p.push('<line x1="' + r2(lx + ml) + '" y1="' + r2(mY(yLo)) + '" x2="' + r2(lx + ml + lw)
      + '" y2="' + r2(mY(yLo)) + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');
    p.push('<line x1="' + r2(lx + ml) + '" y1="' + r2(ly + mt) + '" x2="' + r2(lx + ml)
      + '" y2="' + r2(mY(yLo)) + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');
    const markers = ['circle', 'rect', 'tri', 'diamond', 'vtri'];
    L.names.forEach((g, gi) => {
      const color = st.colors[gi % st.colors.length];
      const pts = L.xs.map((xv, j) => [mX(xv), mY(L.means[gi][j])]).filter((q) => isFinite(q[1]));
      p.push('<path d="' + curvePath(pts, st.curvature) + '" fill="none" stroke="' + esc(color)
        + '" stroke-width="' + st.lineWidth + '"/>');
      if (st.showLineError) {
        L.xs.forEach((xv, j) => {
          const mv = L.means[gi][j];
          if (!isFinite(mv)) return;
          const cx = r2(mX(xv)), t = r2(mY(mv + L.errs[gi][j])), b = r2(mY(mv - L.errs[gi][j]));
          p.push('<line x1="' + cx + '" y1="' + t + '" x2="' + cx + '" y2="' + b
            + '" stroke="' + esc(color) + '" stroke-width="' + st.errorWidth + '"/>');
          p.push('<line x1="' + r2(cx - st.capSize) + '" y1="' + t + '" x2="' + r2(cx + st.capSize)
            + '" y2="' + t + '" stroke="' + esc(color) + '" stroke-width="' + st.errorWidth + '"/>');
          p.push('<line x1="' + r2(cx - st.capSize) + '" y1="' + b + '" x2="' + r2(cx + st.capSize)
            + '" y2="' + b + '" stroke="' + esc(color) + '" stroke-width="' + st.errorWidth + '"/>');
        });
      }
      if (st.showPoints) {
        L.xs.forEach((xv, j) => {
          const mv = L.means[gi][j];
          if (!isFinite(mv)) return;
          const cx = r2(mX(xv)), cy = r2(mY(mv)), s = Number(st.pointSize);
          if (markers[gi % 5] === 'circle') p.push('<circle cx="' + cx + '" cy="' + cy + '" r="' + s + '" fill="' + esc(color) + '"/>');
          else if (markers[gi % 5] === 'rect') p.push('<rect x="' + r2(cx - s) + '" y="' + r2(cy - s) + '" width="' + 2 * s + '" height="' + 2 * s + '" fill="' + esc(color) + '"/>');
          else p.push('<polygon points="' + cx + ',' + r2(cy - s * 1.15) + ' ' + r2(cx - s) + ',' + r2(cy + s) + ' ' + r2(cx + s) + ',' + r2(cy + s) + '" fill="' + esc(color) + '"/>');
        });
      }
    });
    if (st.xTitle) p.push('<text x="' + r2(lx + ml + lw / 2) + '" y="' + r2(ly + panelH - 6)
      + '" font-size="' + st.labelSize + '" fill="#222" text-anchor="middle">' + esc(st.xTitle) + '</text>');
    if (st.yTitle) {
      const ty = ly + mt + lh / 2;
      p.push('<text x="' + (lx + 10) + '" y="' + r2(ty) + '" font-size="' + st.labelSize
        + '" fill="#222" text-anchor="middle" transform="rotate(-90,' + (lx + 10) + ',' + r2(ty) + ')">'
        + esc(st.yTitle) + '</text>');
    }
    L.tests.forEach((t, k) => {
      const y1 = mY(L.means[t.i][L.last]), y2 = mY(L.means[t.j][L.last]);
      const label = st.leftFmt === 'value'
        ? (isFinite(t.p) ? (t.p < 1e-4 ? t.p.toExponential(1) : t.p.toFixed(3)) : 'NA') : t.star;
      bracket(p, mX(xHi) + 3 + k * 12, mX(xHi) + 3 + k * 12, y1, y2, label, st);
    });
    p.push('</g>');

    /* ============ 右：柱状面板 ============ */
    const B = data.bar;
    const rx = gap * 2 + panelW, ry = titleH + gap;
    const brMl = 58, brMr = 18, brMt = 12, brMb = 52;
    const bw = panelW - brMl - brMr, bh = panelH - brMt - brMb;
    const bMax = B.yMax * 1.30;
    const bX = (i) => rx + brMl + bw * (i + 0.5) / B.groups.length;
    const bY = (v) => ry + brMt + bh - v / bMax * bh;
    p.push('<g>');
    const bStep = Math.pow(10, Math.floor(Math.log10(bMax))) / 2;
    for (let v = 0; v <= bMax + 1e-9; v += bStep) {
      const y = r2(bY(v));
      p.push('<line x1="' + (rx + brMl) + '" y1="' + y + '" x2="' + r2(rx + brMl + bw)
        + '" y2="' + y + '" stroke="#F2F2F2" stroke-width="0.8"/>');
      p.push('<text x="' + (rx + brMl - 6) + '" y="' + r2(y + st.fontSize * 0.35)
        + '" font-size="' + st.fontSize + '" fill="#333" text-anchor="end">'
        + esc(String(Number(v.toFixed(3)))) + '</text>');
    }
    B.groups.forEach((g, i) => {
      const cx = bX(i), c = st.colors[i % st.colors.length];
      const w = bw / B.groups.length * Number(st.barWidth);
      p.push('<rect x="' + r2(cx - w / 2) + '" y="' + r2(bY(B.means[i])) + '" width="' + r2(w)
        + '" height="' + r2(bY(0) - bY(B.means[i])) + '" fill="' + esc(c)
        + '" stroke="#333333" stroke-width="0.6"/>');
      p.push('<line x1="' + r2(cx) + '" y1="' + r2(bY(B.means[i] + B.errs[i])) + '" x2="' + r2(cx)
        + '" y2="' + r2(bY(Math.max(0, B.means[i] - B.errs[i]))) + '" stroke="#333333" stroke-width="1"/>');
      B.vals[i].forEach((v, k) => {
        const jx = (k - (B.vals[i].length - 1) / 2) * w * 0.06;
        p.push('<circle cx="' + r2(cx + jx) + '" cy="' + r2(bY(v)) + '" r="' + Number(st.pointSize)
          + '" fill="' + esc(c) + '" stroke="#333333" stroke-width="0.5"/>');
      });
      p.push('<text x="' + r2(cx) + '" y="' + r2(bY(0) + st.labelSize + 10) + '" font-size="'
        + st.labelSize + '" fill="#222" text-anchor="middle">' + esc(g) + '</text>');
    });
    p.push('<line x1="' + (rx + brMl) + '" y1="' + r2(bY(0)) + '" x2="' + r2(rx + brMl + bw)
      + '" y2="' + r2(bY(0)) + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');
    if (st.barYTitle || B.varName) {
      const ty = ry + brMt + bh / 2, lab = st.barYTitle || B.varName;
      p.push('<text x="' + (rx + 10) + '" y="' + r2(ty) + '" font-size="' + st.labelSize
        + '" fill="#222" text-anchor="middle" transform="rotate(-90,' + (rx + 10) + ',' + r2(ty) + ')">'
        + esc(lab) + '</text>');
    }
    B.tests.forEach((t, k) => {
      const x1 = bX(t.i), x2 = bX(t.j), y = bY(B.yMax * (1.04 + 0.07 * k));
      const tick = 5;
      p.push('<path d="M' + r2(x1) + ' ' + r2(y + tick) + ' L' + r2(x1) + ' ' + r2(y)
        + ' L' + r2(x2) + ' ' + r2(y) + ' L' + r2(x2) + ' ' + r2(y + tick)
        + '" fill="none" stroke="#222" stroke-width="0.9"/>');
      const label = st.rightFmt === 'value'
        ? (isFinite(t.p) ? (t.p < 1e-4 ? t.p.toExponential(1) : t.p.toFixed(3)) : 'NA') : t.star;
      p.push('<text x="' + r2((x1 + x2) / 2) + '" y="' + r2(y - 2) + '" font-size="'
        + st.bracketSize + '" fill="#222" text-anchor="middle">' + esc(label) + '</text>');
    });
    p.push('</g>');

    /* 底部共享图例（折线图分组顺序） */
    if (st.showLegend) {
      const ly2 = H - legendH + 6, n = L.names.length, each = W / (n + 1);
      L.names.forEach((g, gi) => {
        const cx = each * (gi + 0.5), c = st.colors[gi % st.colors.length];
        p.push('<circle cx="' + r2(cx - 18) + '" cy="' + r2(ly2) + '" r="3.5" fill="' + esc(c) + '"/>');
        p.push('<line x1="' + r2(cx - 12) + '" y1="' + r2(ly2) + '" x2="' + r2(cx - 2) + '" y2="'
          + r2(ly2) + '" stroke="' + esc(c) + '" stroke-width="2"/>');
        p.push('<text x="' + r2(cx + 4) + '" y="' + r2(ly2 + 3) + '" font-size="' + st.legendSize
          + '" fill="#222">' + esc(g) + '</text>');
      });
    }
    p.push('</svg>');
    return p.join('');
  }

  function toCsv(data) {
    if (!data) return '';
    const lines = ['panel,variable,group1,group2,method,paired,statistic,p,significance'];
    data.line.tests.forEach((t) => lines.push(['line', data.line.labels[data.line.last], t.g1, t.g2,
      data.method, data.paired, isFinite(t.stat) ? t.stat.toFixed(6) : '',
      isFinite(t.p) ? t.p.toExponential(6) : '', t.star].join(',')));
    data.bar.tests.forEach((t) => lines.push(['bar', data.bar.varName, t.g1, t.g2,
      data.method, data.paired, isFinite(t.stat) ? t.stat.toFixed(6) : '',
      isFinite(t.p) ? t.p.toExponential(6) : '', t.star].join(',')));
    return lines.join('\n');
  }

  root.LINEBAR = { DEFAULT_STYLE, compute, render, toCsv };
})(window);
