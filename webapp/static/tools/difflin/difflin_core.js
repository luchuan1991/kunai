/* 差异折线图：每组每时间点均值±误差棒，末时间点对全部组别两两检验，
 * 括号画在曲线右端。支持宽/长数据、配对检验、t/Wilcoxon、SEM/SD/CI、曲率。
 * p 值复用 corrheat_core.js 的 CH.ibeta / CH.normSF，须先加载。
 */
(function (root) {
  'use strict';

  const DEFAULT_STYLE = {
    font: 'Arial', fontSize: 9,
    colors: ['#D62728', '#1F3FA5', '#2CA02C', '#9467BD', '#8C564B', '#17BECF'],
    width: 760, height: 560,
    lineWidth: 2, pointSize: 3.4, capSize: 3, errorWidth: 1.1,
    showBrackets: true, bracketSize: 10, bracketStep: 0.18,
    curvature: 0.5,
    title: '', titleSize: 13, titleColor: '#1c2230',
    xTitle: 'Age', yTitle: 'Weight', labelSize: 9, axisColor: '#333333',
    showLegend: true, legendSize: 9,
  };
  const ERRORS = [{ id: 'sem', name: '标准误' }, { id: 'sd', name: '标准差' }, { id: 'ci', name: '置信度(95%)' }];

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function family(f) { return '"' + (f || 'Arial') + '", "Microsoft YaHei", sans-serif'; }
  function r2(v) { return Math.round(v * 100) / 100; }
  function num(v) {
    const s = String(v == null ? '' : v).trim().replace(/,/g, '');
    if (s === '' || /^(na|nan|null|-)$/i.test(s)) return NaN;
    const x = Number(s);
    return isFinite(x) ? x : NaN;
  }
  function mean(a) { return a.reduce((s, x) => s + x, 0) / (a.length || 1); }
  function sd(a) {
    if (a.length < 2) return 0;
    const m = mean(a);
    return Math.sqrt(a.reduce((s, x) => s + (x - m) ** 2, 0) / (a.length - 1));
  }
  function tCrit(df) {
    /* 95% 双侧 t 临界值近似（df>=1） */
    const z = 1.959963984540054;
    if (df > 120) return z;
    const inv = 1 / df;
    return z + (z ** 3 + z) / 4 * inv + (5 * z ** 5 + 16 * z ** 3 + 3 * z) / 96 * inv * inv;
  }
  function stars(p) {
    if (!isFinite(p)) return 'ns';
    if (p < 0.001) return '***';
    if (p < 0.01) return '**';
    if (p < 0.05) return '*';
    return 'ns';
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
  function tIndep(a, b) {
    const n1 = a.length, n2 = b.length;
    if (n1 < 2 || n2 < 2) return { stat: NaN, p: NaN };
    const s2 = ((n1 - 1) * sd(a) ** 2 + (n2 - 1) * sd(b) ** 2) / (n1 + n2 - 2);
    const se = Math.sqrt(s2 * (1 / n1 + 1 / n2));
    if (!(se > 0)) return { stat: NaN, p: NaN };
    const t = (mean(a) - mean(b)) / se, df = n1 + n2 - 2;
    if (typeof CH === 'undefined' || typeof CH.ibeta !== 'function') return { stat: t, p: NaN };
    return { stat: t, p: CH.ibeta(df / 2, 0.5, df / (df + t * t)) };
  }
  function tPaired(a, b) {
    const n = Math.min(a.length, b.length), d = [];
    for (let i = 0; i < n; i++) d.push(a[i] - b[i]);
    if (d.length < 2) return { stat: NaN, p: NaN };
    const md = mean(d), s = sd(d), se = s / Math.sqrt(d.length);
    if (!(se > 0)) return { stat: NaN, p: NaN };
    const t = md / se, df = d.length - 1;
    if (typeof CH === 'undefined' || typeof CH.ibeta !== 'function') return { stat: t, p: NaN };
    return { stat: t, p: CH.ibeta(df / 2, 0.5, df / (df + t * t)) };
  }
  function wilcoxIndep(a, b) {
    const n1 = a.length, n2 = b.length;
    if (!n1 || !n2) return { stat: NaN, p: NaN };
    const all = a.concat(b), r = rankAvg(all);
    let R1 = 0;
    for (let i = 0; i < n1; i++) R1 += r[i];
    const U = R1 - n1 * (n1 + 1) / 2;
    const counts = {};
    all.forEach((v) => { counts[v] = (counts[v] || 0) + 1; });
    let tie = 0;
    Object.keys(counts).forEach((k) => { const t = counts[k]; tie += t ** 3 - t; });
    const N = n1 + n2;
    const varU = n1 * n2 / 12 * ((N + 1) - tie / (N * (N - 1)));
    if (!(varU > 0) || typeof CH === 'undefined' || typeof CH.normSF !== 'function') return { stat: U, p: NaN };
    const zRaw = (U - n1 * n2 / 2) / Math.sqrt(varU);
    const cc = Math.max(0, Math.abs(zRaw) - 0.5 / Math.sqrt(varU));
    return { stat: U, p: Math.min(1, 2 * CH.normSF(cc)) };
  }
  function wilcoxPaired(a, b) {
    const n = Math.min(a.length, b.length), d = [];
    for (let i = 0; i < n; i++) { const v = a[i] - b[i]; if (v !== 0) d.push(v); }
    if (!d.length) return { stat: NaN, p: 1 };
    const r = rankAvg(d.map(Math.abs));
    let W = 0;
    d.forEach((v, i) => { if (v > 0) W += r[i]; });
    const m = d.length * (d.length + 1) / 4;
    const counts = {};
    d.map(Math.abs).forEach((v) => { counts[v] = (counts[v] || 0) + 1; });
    let tie = 0;
    Object.keys(counts).forEach((k) => { const t = counts[k]; tie += t ** 3 - t; });
    const varW = d.length * (d.length + 1) * (2 * d.length + 1) / 24 - tie / 48;
    if (!(varW > 0) || typeof CH === 'undefined' || typeof CH.normSF !== 'function') return { stat: W, p: NaN };
    const zRaw = (W - m) / Math.sqrt(varW);
    const cc = Math.max(0, Math.abs(zRaw) - 0.5 / Math.sqrt(varW));
    return { stat: W, p: Math.min(1, 2 * CH.normSF(cc)) };
  }
  function test(a, b, method, paired) {
    if (method === 'wilcoxon') return paired ? wilcoxPaired(a, b) : wilcoxIndep(a, b);
    return paired ? tPaired(a, b) : tIndep(a, b);
  }

  /* 宽数据：首列组别、其余列时间点；长数据：分类 / 变量 / 数值 */
  function parseRows(rows, kind) {
    if (!rows || rows.length < 3) throw new Error('至少表头 + 2 行数据');
    const head = (rows[0] || []).map((x) => String(x == null ? '' : x).trim());
    let names, labels, mat;
    if (kind === 'long') {
      const map = {}, xsSet = [];
      names = [];
      for (let i = 1; i < rows.length; i++) {
        const r = rows[i] || [], g = String(r[0] == null ? '' : r[0]).trim();
        const x = String(r[1] == null ? '' : r[1]).trim(), v = num(r[2]);
        if (!g || !x || !isFinite(v)) continue;
        if (!map[g]) { map[g] = {}; names.push(g); }
        if (xsSet.indexOf(x) < 0) xsSet.push(x);
        (map[g][x] = map[g][x] || []).push(v);
      }
      /* 时间点按数值排序（不可转数值则按出现顺序） */
      const numeric = xsSet.every((x) => isFinite(Number(x)));
      xsSet.sort((a, b) => numeric ? Number(a) - Number(b) : a.localeCompare(b));
      labels = xsSet;
      mat = names.map((g) => xsSet.map((x) => map[g][x] || []));
    } else {
      names = [], mat = [];
      labels = head.slice(1).filter(Boolean);
      for (let i = 1; i < rows.length; i++) {
        const r = rows[i] || [], g = String(r[0] == null ? '' : r[0]).trim();
        if (!g) continue;
        let gi = names.indexOf(g);
        if (gi < 0) { names.push(g); gi = names.length - 1; mat.push(labels.map(() => [])); }
        labels.forEach((_, j) => { const v = num(r[j + 1]); if (isFinite(v)) mat[gi][j].push(v); });
      }
      labels = labels.slice();
    }
    if (names.length < 2) throw new Error('至少要有 2 个分组');
    if (labels.length < 2) throw new Error('至少要有 2 个时间点');
    return { names, labels, mat };
  }

  function compute(rows, method, kind, paired, error, curvature) {
    method = method === 'wilcoxon' ? 'wilcoxon' : 't_test';
    kind = kind === 'long' ? 'long' : 'wide';
    paired = !!paired;
    error = ERRORS.some((e) => e.id === error) ? error : 'sem';
    curvature = isFinite(Number(curvature)) ? Math.max(-1, Math.min(1, Number(curvature))) : 0.5;
    const { names, labels, mat } = parseRows(rows, kind);
    const xs = labels.map((l, i) => isFinite(Number(l)) ? Number(l) : i + 1);
    const means = mat.map((row) => row.map((a) => a.length ? mean(a) : NaN));
    const errs = mat.map((row) => row.map((a) => {
      if (a.length < 2) return 0;
      const s = sd(a), n = a.length;
      return error === 'sd' ? s : error === 'ci' ? tCrit(n - 1) * s / Math.sqrt(n) : s / Math.sqrt(n);
    }));
    /* 末时间点两两检验 */
    const last = labels.length - 1, tests = [];
    for (let i = 0; i < names.length; i++) {
      for (let j = i + 1; j < names.length; j++) {
        let a = mat[i][last], b = mat[j][last];
        if (paired) { const n = Math.min(a.length, b.length); a = a.slice(0, n); b = b.slice(0, n); }
        const t = test(a, b, method, paired);
        tests.push({ i, j, g1: names[i], g2: names[j], stat: t.stat, p: t.p, star: stars(t.p) });
      }
    }
    let gmin = Infinity, gmax = -Infinity;
    means.forEach((row) => row.forEach((v, j) => {
      if (isFinite(v)) { gmin = Math.min(gmin, v - errs[means.indexOf(row)][j]); gmax = Math.max(gmax, v + errs[means.indexOf(row)][j]); }
    }));
    return { names, labels, xs, mat, means, errs, tests, method, kind, paired, error, curvature,
      last, nObs: mat.reduce((s, row) => s + row.reduce((t, a) => t + a.length, 0), 0),
      yMin: isFinite(gmin) ? gmin : 0, yMax: isFinite(gmax) ? gmax : 1 };
  }

  /* Catmull-Rom 样条转成 SVG path（curvature<0 走折线） */
  function curvePath(pts, curv) {
    if (!pts.length) return '';
    if (curv < 0 || pts.length < 3) {
      return 'M' + pts.map((q) => r2(q[0]) + ' ' + r2(q[1])).join(' L');
    }
    const tension = 0.5 + 0.5 * Math.min(1, curv);   // 0.5~1
    let d = 'M' + r2(pts[0][0]) + ' ' + r2(pts[0][1]);
    for (let i = 0; i < pts.length - 1; i++) {
      const p0 = pts[i - 1] || pts[i], p1 = pts[i], p2 = pts[i + 1], p3 = pts[i + 2] || p2;
      const c1x = p1[0] + (p2[0] - p0[0]) / 6 * tension;
      const c1y = p1[1] + (p2[1] - p0[1]) / 6 * tension;
      const c2x = p2[0] - (p3[0] - p1[0]) / 6 * tension;
      const c2y = p2[1] - (p3[1] - p1[1]) / 6 * tension;
      d += ' C' + r2(c1x) + ' ' + r2(c1y) + ' ' + r2(c2x) + ' ' + r2(c2y)
        + ' ' + r2(p2[0]) + ' ' + r2(p2[1]);
    }
    return d;
  }

  function render(data, styleIn) {
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    if (!data || !data.names.length) {
      return '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="60"><text x="10" y="35">无数据</text></svg>';
    }
    const W = Math.max(500, Number(st.width) || 860), H = Math.max(360, Number(st.height) || 560);
    const titleH = st.title ? Number(st.titleSize) + 12 : 0;
    const ml = 66, mr = st.showLegend ? 140 : 30;
    const top = titleH + 22, bottom = 56 + (st.xTitle ? 18 : 0);
    const plotW = Math.max(200, W - ml - mr), plotH = Math.max(180, H - top - bottom);
    const span = (data.yMax - data.yMin) || 1;
    const yLo = data.yMin - span * 0.06, yHi = data.yMax + span * 0.08;
    const xLo = Math.min.apply(null, data.xs), xHi = Math.max.apply(null, data.xs);
    const xSpan = (xHi - xLo) || 1;
    const bStep = Number(st.bracketStep);
    const rightPad = st.showBrackets ? xSpan * (0.06 + bStep * data.tests.length + 0.06) : 0;
    const mapX = (x) => ml + (x - xLo) / (xSpan + rightPad) * plotW;
    const mapY = (v) => top + plotH - (v - yLo) / (yHi - yLo) * plotH;

    const p = [];
    p.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(family(st.font)) + '">');
    p.push('<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');
    if (st.title) {
      p.push('<text x="' + r2(W / 2) + '" y="' + r2(titleH) + '" font-size="' + st.titleSize
        + '" font-weight="600" fill="' + esc(st.titleColor) + '" text-anchor="middle">' + esc(st.title) + '</text>');
    }
    /* Y 网格刻度 */
    const stepY = Math.pow(10, Math.floor(Math.log10(yHi - yLo))) / 2;
    for (let v = Math.ceil(yLo / stepY) * stepY; v <= yHi + 1e-9; v += stepY) {
      const y = r2(mapY(v));
      p.push('<line x1="' + ml + '" y1="' + y + '" x2="' + r2(ml + plotW) + '" y2="' + y
        + '" stroke="#F0F0F0" stroke-width="0.8"/>');
      p.push('<text x="' + (ml - 8) + '" y="' + r2(y + st.fontSize * 0.35) + '" font-size="'
        + st.fontSize + '" fill="#333333" text-anchor="end">' + esc(String(Number(v.toFixed(3)))) + '</text>');
    }
    /* X 刻度（每隔一个） */
    data.xs.forEach((xv, i) => {
      if (i % 2 !== 0 && i !== data.xs.length - 1) return;
      const cx = r2(mapX(xv));
      p.push('<line x1="' + cx + '" y1="' + r2(mapY(yLo)) + '" x2="' + cx + '" y2="'
        + r2(mapY(yLo) + 4) + '" stroke="' + esc(st.axisColor) + '" stroke-width="0.9"/>');
      p.push('<text x="' + cx + '" y="' + r2(mapY(yLo) + st.labelSize + 12) + '" font-size="'
        + st.labelSize + '" fill="#222222" text-anchor="middle">' + esc(data.labels[i]) + '</text>');
    });
    p.push('<line x1="' + ml + '" y1="' + r2(mapY(yLo)) + '" x2="' + r2(ml + plotW)
      + '" y2="' + r2(mapY(yLo)) + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');
    p.push('<line x1="' + ml + '" y1="' + top + '" x2="' + ml + '" y2="' + r2(mapY(yLo))
      + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');

    /* 曲线 + 误差棒 + marker */
    const markers = ['circle', 'rect', 'tri', 'diamond', 'vtri'];
    data.names.forEach((g, gi) => {
      const color = st.colors[gi % st.colors.length];
      const pts = data.xs.map((xv, j) => [mapX(xv), mapY(data.means[gi][j])])
        .filter((q) => isFinite(q[1]));
      p.push('<path d="' + curvePath(pts, st.curvature) + '" fill="none" stroke="'
        + esc(color) + '" stroke-width="' + st.lineWidth + '"/>');
      data.xs.forEach((xv, j) => {
        const mv = data.means[gi][j];
        if (!isFinite(mv)) return;
        const cx = r2(mapX(xv)), cy = r2(mapY(mv));
        const topY = r2(mapY(mv + data.errs[gi][j])), botY = r2(mapY(mv - data.errs[gi][j]));
        p.push('<line x1="' + cx + '" y1="' + topY + '" x2="' + cx + '" y2="' + botY
          + '" stroke="' + esc(color) + '" stroke-width="' + st.errorWidth + '"/>');
        const cap = Number(st.capSize);
        p.push('<line x1="' + r2(cx - cap) + '" y1="' + topY + '" x2="' + r2(cx + cap)
          + '" y2="' + topY + '" stroke="' + esc(color) + '" stroke-width="' + st.errorWidth + '"/>');
        p.push('<line x1="' + r2(cx - cap) + '" y1="' + botY + '" x2="' + r2(cx + cap)
          + '" y2="' + botY + '" stroke="' + esc(color) + '" stroke-width="' + st.errorWidth + '"/>');
        const m = markers[gi % markers.length], s = Number(st.pointSize);
        if (m === 'circle') {
          p.push('<circle cx="' + cx + '" cy="' + cy + '" r="' + s + '" fill="' + esc(color)
            + '" stroke="#FFFFFF" stroke-width="0.6"/>');
        } else if (m === 'rect') {
          p.push('<rect x="' + r2(cx - s) + '" y="' + r2(cy - s) + '" width="' + r2(2 * s) + '" height="'
            + r2(2 * s) + '" fill="' + esc(color) + '" stroke="#FFFFFF" stroke-width="0.6"/>');
        } else if (m === 'tri') {
          p.push('<polygon points="' + r2(cx) + ',' + r2(cy - s * 1.15) + ' ' + r2(cx - s * 1.1) + ','
            + r2(cy + s * 0.8) + ' ' + r2(cx + s * 1.1) + ',' + r2(cy + s * 0.8) + '" fill="'
            + esc(color) + '" stroke="#FFFFFF" stroke-width="0.6"/>');
        } else if (m === 'diamond') {
          p.push('<polygon points="' + r2(cx) + ',' + r2(cy - s * 1.2) + ' ' + r2(cx + s) + ',' + r2(cy)
            + ' ' + r2(cx) + ',' + r2(cy + s * 1.2) + ' ' + r2(cx - s) + ',' + r2(cy)
            + '" fill="' + esc(color) + '" stroke="#FFFFFF" stroke-width="0.6"/>');
        } else {
          p.push('<polygon points="' + r2(cx) + ',' + r2(cy + s * 1.15) + ' ' + r2(cx - s * 1.1) + ','
            + r2(cy - s * 0.8) + ' ' + r2(cx + s * 1.1) + ',' + r2(cy - s * 0.8) + '" fill="'
            + esc(color) + '" stroke="#FFFFFF" stroke-width="0.6"/>');
        }
      });
    });

    /* 末时间点两两比较括号（右侧阶梯） */
    if (st.showBrackets) {
      data.tests.forEach((t, k) => {
        const y1 = mapY(data.means[t.i][data.last]), y2 = mapY(data.means[t.j][data.last]);
        const bx = mapX(xHi) + (k + 0.7) * xSpan * bStep;
        const tick = Math.min(8, plotW * 0.010);
        /* 竖线在左、两端短横线朝右，星号明确落在横线右侧 */
        p.push('<path d="M' + r2(bx) + ' ' + r2(y1) + ' L' + r2(bx) + ' ' + r2(y2)
          + ' M' + r2(bx) + ' ' + r2(y1) + ' L' + r2(bx + tick) + ' ' + r2(y1)
          + ' M' + r2(bx) + ' ' + r2(y2) + ' L' + r2(bx + tick) + ' ' + r2(y2)
          + '" fill="none" stroke="#222222" stroke-width="0.9"/>');
        p.push('<text x="' + r2(bx + tick + 3) + '" y="' + r2((y1 + y2) / 2 + st.bracketSize * 0.35)
          + '" font-size="' + st.bracketSize + '" fill="#222222">' + esc(t.star) + '</text>');
      });
    }

    /* 轴标题与图例 */
    if (st.xTitle) {
      p.push('<text x="' + r2(ml + plotW / 2) + '" y="' + (H - 6) + '" font-size="' + st.labelSize
        + '" fill="#222222" text-anchor="middle">' + esc(st.xTitle) + '</text>');
    }
    if (st.yTitle) {
      const ty = top + plotH / 2;
      p.push('<text x="' + (ml - 52) + '" y="' + r2(ty) + '" font-size="' + st.labelSize
        + '" fill="#222222" text-anchor="middle" transform="rotate(-90,' + (ml - 52) + ',' + r2(ty) + ')">'
        + esc(st.yTitle) + '</text>');
    }
    if (st.showLegend) {
      const lx = ml + plotW + 14, ly = top + 10;
      data.names.forEach((g, gi) => {
        const y = ly + gi * 20, color = st.colors[gi % st.colors.length];
        const m = markers[gi % markers.length], s = 4;
        if (m === 'circle') p.push('<circle cx="' + (lx + 6) + '" cy="' + r2(y) + '" r="' + s + '" fill="' + esc(color) + '"/>');
        else if (m === 'rect') p.push('<rect x="' + (lx + 2) + '" y="' + r2(y - s) + '" width="' + 2 * s + '" height="' + 2 * s + '" fill="' + esc(color) + '"/>');
        else p.push('<polygon points="' + (lx + 6) + ',' + r2(y - s) + ' ' + (lx + 2) + ',' + r2(y + s) + ' ' + (lx + 10) + ',' + r2(y + s) + '" fill="' + esc(color) + '"/>');
        p.push('<text x="' + (lx + 18) + '" y="' + r2(y + 3) + '" font-size="' + st.legendSize
          + '" fill="#333333">' + esc(g) + '</text>');
      });
    }
    p.push('</svg>');
    return p.join('');
  }

  function toCsv(data) {
    if (!data) return '';
    const lines = ['variable,group1,group2,method,paired,statistic,p,significance'];
    data.tests.forEach((t) => lines.push([data.labels[data.last], t.g1, t.g2, data.method,
      data.paired, isFinite(t.stat) ? t.stat.toFixed(6) : '',
      isFinite(t.p) ? t.p.toExponential(6) : '', t.star].join(',')));
    return lines.join('\n');
  }

  root.DIFFLINE = { ERRORS, DEFAULT_STYLE, compute, render, toCsv };
})(window);
