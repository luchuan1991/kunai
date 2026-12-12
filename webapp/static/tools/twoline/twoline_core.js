/* 两组显著性折线图：长数据三列（分组 / 变量 / 数值），
 * 每个 X 位置对两组做一次检验（t 或 Mann-Whitney U），
 * 均值用直线段连接并带误差棒（标准误 / 标准差 / 95% 置信区间），显著位置标星号。
 * p 值复用 corrheat_core.js 的 CH.ibeta / CH.normSF，须先加载。
 */
(function (root) {
  'use strict';

  const DEFAULT_STYLE = {
    font: 'Arial', fontSize: 9.5, labelSize: 10,
    colors: ['#D62728', '#2B3FD4'],
    width: 760, height: 500,
    lineWidth: 1.5, pointSize: 3.2, capSize: 3, errorWidth: 1,
    showStars: true, starSize: 11, showGrid: false,
    showLegend: true, legendSize: 9.5,
    title: '', titleSize: 13, titleColor: '#1A1A1A',
    xTitle: 'X', yTitle: 'Y', axisColor: '#333333',
  };
  const ERRORS = [{ id: 'sem', name: '标准误' }, { id: 'sd', name: '标准差' }, { id: 'ci95', name: '置信度(95%)' }];
  const TESTS = [
    { id: 't_test', name: 't_test', note: '比较两组均值，要求数据近似正态；方差不齐时用 Welch 校正' },
    { id: 'wilcox_test', name: 'wilcox_test', note: 'Mann-Whitney U 秩和检验，比较分布/中位数，不要求正态' },
  ];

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
  function starOf(p) {
    if (!isFinite(p)) return 'ns';
    if (p < 0.001) return '***';
    if (p < 0.01) return '**';
    if (p < 0.05) return '*';
    return 'ns';
  }
  /* 95% 双侧 t 临界值（Cornish-Fisher 近似，df>=1） */
  function tCrit(df) {
    const z = 1.959963984540054;
    if (df > 120) return z;
    const inv = 1 / df;
    return z + (z ** 3 + z) / 4 * inv + (5 * z ** 5 + 16 * z ** 3 + 3 * z) / 96 * inv * inv;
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
  /* Welch t 检验（方差不齐校正，与 R t.test 默认一致） */
  function tWelch(a, b) {
    const n1 = a.length, n2 = b.length;
    if (n1 < 2 || n2 < 2) return { stat: NaN, p: NaN };
    const v1 = sd(a) ** 2 / n1, v2 = sd(b) ** 2 / n2;
    const se = Math.sqrt(v1 + v2);
    if (!(se > 0)) return { stat: NaN, p: NaN };
    const t = (mean(a) - mean(b)) / se;
    const df = (v1 + v2) ** 2 / (v1 ** 2 / (n1 - 1) + v2 ** 2 / (n2 - 1));
    if (typeof CH === 'undefined' || typeof CH.ibeta !== 'function') return { stat: t, p: NaN };
    return { stat: t, df, p: CH.ibeta(df / 2, 0.5, df / (df + t * t)) };
  }
  function tPaired(a, b) {
    const n = Math.min(a.length, b.length), d = [];
    for (let i = 0; i < n; i++) d.push(a[i] - b[i]);
    if (d.length < 2) return { stat: NaN, p: NaN };
    const se = sd(d) / Math.sqrt(d.length);
    if (!(se > 0)) return { stat: NaN, p: NaN };
    const t = mean(d) / se, df = d.length - 1;
    if (typeof CH === 'undefined' || typeof CH.ibeta !== 'function') return { stat: t, p: NaN };
    return { stat: t, df, p: CH.ibeta(df / 2, 0.5, df / (df + t * t)) };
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
    const z = (U - n1 * n2 / 2) / Math.sqrt(varU);
    const cc = Math.max(0, Math.abs(z) - 0.5 / Math.sqrt(varU));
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
    const z = (W - m) / Math.sqrt(varW);
    const cc = Math.max(0, Math.abs(z) - 0.5 / Math.sqrt(varW));
    return { stat: W, p: Math.min(1, 2 * CH.normSF(cc)) };
  }
  function test(a, b, method, paired) {
    if (method === 'wilcox_test') return paired ? wilcoxPaired(a, b) : wilcoxIndep(a, b);
    return paired ? tPaired(a, b) : tWelch(a, b);
  }

  /* 长数据：分组 / 变量 / 数值；无表头时首行若两列为空或全数值则当数据行 */
  function parseRows(rows) {
    if (!rows || rows.length < 2) throw new Error('至少要有 2 行数据');
    let start = 1;
    const h = (rows[0] || []).map((x) => String(x == null ? '' : x).trim());
    const numericH = h.slice(1).every((x) => x === '' || isFinite(Number(x)));
    if (numericH && h[0] !== '' && rows.length > 2) start = 0;   // 无表头
    const map = {}, names = [], xs = [];
    for (let i = start; i < rows.length; i++) {
      const r = rows[i] || [];
      const g = String(r[0] == null ? '' : r[0]).trim();
      const x = String(r[1] == null ? '' : r[1]).trim();
      const v = num(r[2]);
      if (!g || !x || !isFinite(v)) continue;
      if (names.indexOf(g) < 0) { names.push(g); map[g] = {}; }
      if (xs.indexOf(x) < 0) xs.push(x);
      (map[g][x] = map[g][x] || []).push(v);
    }
    if (names.length < 2) throw new Error('分组数不足 2 组');
    if (xs.length < 2) throw new Error('变量（X）个数不足 2 个');
    const extra = names.slice(2);
    const use = names.slice(0, 2);
    const mat = use.map((g) => xs.map((x) => map[g][x] || []));
    return { names: use, dropped: extra, xs, mat };
  }

  function compute(rows, opt) {
    opt = opt || {};
    const method = opt.test === 'wilcox_test' ? 'wilcox_test' : 't_test';
    const paired = !!opt.paired;
    const err = ERRORS.some((e) => e.id === opt.err) ? opt.err : 'sem';
    const { names, dropped, xs, mat } = parseRows(rows);
    const means = mat.map((row) => row.map((a) => (a.length ? mean(a) : NaN)));
    const errs = mat.map((row) => row.map((a) => {
      if (a.length < 2) return 0;
      const s = sd(a), n = a.length;
      if (err === 'sd') return s;
      if (err === 'ci95') return tCrit(n - 1) * s / Math.sqrt(n);
      return s / Math.sqrt(n);
    }));
    const tests = xs.map((x, xi) => {
      let a = mat[0][xi], b = mat[1][xi];
      if (paired) { const n = Math.min(a.length, b.length); a = a.slice(0, n); b = b.slice(0, n); }
      const t = test(a, b, method, paired);
      return {
        x, i: xi, g1: names[0], g2: names[1], n1: a.length, n2: b.length,
        mean1: a.length ? mean(a) : NaN, mean2: b.length ? mean(b) : NaN,
        stat: t.stat, df: t.df, p: t.p, star: starOf(t.p),
      };
    });
    let hi = 0;
    means.forEach((row, gi) => row.forEach((v, j) => {
      if (isFinite(v)) hi = Math.max(hi, v + errs[gi][j]);
    }));
    return {
      names, dropped, xs, mat, means, errs, tests, method, paired, err,
      nObs: mat.reduce((s, row) => s + row.reduce((t, a) => t + a.length, 0), 0),
      yMin: 0, yMax: hi || 1,
    };
  }

  /* 取整刻度：1/2/5 × 10^k，目标 4~6 格 */
  function niceTicks(lo, hi, want) {
    const span = (hi - lo) || 1;
    const raw = span / (want || 5);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const cands = [1, 2, 2.5, 5, 10].map((m) => m * mag);
    let step = cands[0];
    for (let i = 0; i < cands.length; i++) {
      if (cands[i] >= raw) { step = cands[i]; break; }
    }
    const out = [];
    for (let v = Math.ceil(lo / step) * step; v <= hi + step * 1e-6; v += step) {
      out.push(Number(v.toFixed(10)));
    }
    return out;
  }

  function render(data, styleIn) {
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    if (!data || !data.xs || !data.xs.length) {
      return '<svg xmlns="http://www.w3.org/2000/svg" width="240" height="60"><text x="10" y="34" font-size="12">无数据</text></svg>';
    }
    const W = Math.max(480, Number(st.width) || 760), H = Math.max(320, Number(st.height) || 500);
    const titleH = st.title ? Number(st.titleSize) + 12 : 0;
    const ml = Math.max(46, Number(st.labelSize) * 4.6);
    const mr = st.showLegend ? 86 : 26;
    const top = titleH + 18 + (st.showStars ? Number(st.starSize) * 1.5 : 0);
    const bottom = 40 + (st.xTitle ? 20 : 0);
    const plotW = Math.max(160, W - ml - mr), plotH = Math.max(140, H - top - bottom);
    const n = data.xs.length;
    const xLo = -0.45, xHi = n - 1 + 0.45;
    const yLo = 0, yHi = (data.yMax || 1) * 1.14;
    const mapX = (i) => ml + (i - xLo) / (xHi - xLo) * plotW;
    const mapY = (v) => top + plotH - (v - yLo) / (yHi - yLo) * plotH;

    const p = [];
    p.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(family(st.font)) + '">');
    p.push('<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');
    if (st.title) {
      p.push('<text x="' + r2(W / 2) + '" y="' + r2(titleH) + '" font-size="' + st.titleSize
        + '" font-weight="600" fill="' + esc(st.titleColor) + '" text-anchor="middle">' + esc(st.title) + '</text>');
    }

    /* Y 刻度与短刻度线 */
    const ticks = niceTicks(yLo, yHi, 5);
    ticks.forEach((v) => {
      const y = r2(mapY(v));
      if (st.showGrid) {
        p.push('<line x1="' + ml + '" y1="' + y + '" x2="' + r2(ml + plotW) + '" y2="' + y
          + '" stroke="#EDEDED" stroke-width="0.8"/>');
      }
      p.push('<line x1="' + r2(ml - 3.2) + '" y1="' + y + '" x2="' + ml + '" y2="' + y
        + '" stroke="' + esc(st.axisColor) + '" stroke-width="0.9"/>');
      p.push('<text x="' + r2(ml - 7) + '" y="' + r2(y + st.fontSize * 0.34) + '" font-size="'
        + st.fontSize + '" fill="#333333" text-anchor="end">' + esc(String(v)) + '</text>');
    });
    /* X 刻度线与标签 */
    data.xs.forEach((x, i) => {
      const cx = r2(mapX(i));
      p.push('<line x1="' + cx + '" y1="' + r2(mapY(yLo)) + '" x2="' + cx + '" y2="'
        + r2(mapY(yLo) + 3.2) + '" stroke="' + esc(st.axisColor) + '" stroke-width="0.9"/>');
      p.push('<text x="' + cx + '" y="' + r2(mapY(yLo) + st.fontSize + 10) + '" font-size="'
        + st.fontSize + '" fill="#222222" text-anchor="middle">' + esc(x) + '</text>');
    });
    /* 轴线：左 + 下 */
    p.push('<line x1="' + ml + '" y1="' + r2(mapY(yLo)) + '" x2="' + r2(ml + plotW) + '" y2="'
      + r2(mapY(yLo)) + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');
    p.push('<line x1="' + ml + '" y1="' + top + '" x2="' + ml + '" y2="' + r2(mapY(yLo))
      + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');

    /* 误差棒 → 折线 → 标记点（与平台层次一致：线在下、点在上） */
    const cap = Number(st.capSize), ew = Number(st.errorWidth), ms = Number(st.pointSize);
    data.names.forEach((g, gi) => {
      const color = st.colors[gi % st.colors.length];
      data.xs.forEach((x, j) => {
        const mv = data.means[gi][j];
        if (!isFinite(mv)) return;
        const cx = r2(mapX(j));
        const tY = r2(mapY(Math.min(yHi, mv + data.errs[gi][j])));
        const bY = r2(mapY(Math.max(yLo, mv - data.errs[gi][j])));
        p.push('<line x1="' + cx + '" y1="' + tY + '" x2="' + cx + '" y2="' + bY
          + '" stroke="' + esc(color) + '" stroke-width="' + ew + '"/>');
        p.push('<line x1="' + r2(mapX(j) - cap) + '" y1="' + tY + '" x2="' + r2(mapX(j) + cap)
          + '" y2="' + tY + '" stroke="' + esc(color) + '" stroke-width="' + ew + '"/>');
        p.push('<line x1="' + r2(mapX(j) - cap) + '" y1="' + bY + '" x2="' + r2(mapX(j) + cap)
          + '" y2="' + bY + '" stroke="' + esc(color) + '" stroke-width="' + ew + '"/>');
      });
      const pts = data.xs.map((x, j) => (isFinite(data.means[gi][j])
        ? [mapX(j), mapY(data.means[gi][j])] : null)).filter(Boolean);
      p.push('<path d="M' + pts.map((q) => r2(q[0]) + ' ' + r2(q[1])).join(' L')
        + '" fill="none" stroke="' + esc(color) + '" stroke-width="' + st.lineWidth
        + '" stroke-linejoin="round" stroke-linecap="round"/>');
      data.xs.forEach((x, j) => {
        const mv = data.means[gi][j];
        if (!isFinite(mv)) return;
        const cx = r2(mapX(j)), cy = r2(mapY(mv));
        if (gi === 1) {
          p.push('<rect x="' + r2(cx - ms) + '" y="' + r2(cy - ms) + '" width="' + r2(2 * ms)
            + '" height="' + r2(2 * ms) + '" fill="#FFFFFF" stroke="' + esc(color)
            + '" stroke-width="' + (st.lineWidth * 0.9) + '"/>');
        } else {
          p.push('<circle cx="' + cx + '" cy="' + cy + '" r="' + ms + '" fill="' + esc(color) + '"/>');
        }
      });
    });

    /* 星号：放在两组中较高的那一点上方，不显著不画 */
    if (st.showStars) {
      data.tests.forEach((t) => {
        if (!t.star || t.star === 'ns') return;
        const m1 = data.means[0][t.i], m2 = data.means[1][t.i];
        const e1 = data.errs[0][t.i], e2 = data.errs[1][t.i];
        const cand = [];
        if (isFinite(m1)) cand.push(m1 + e1);
        if (isFinite(m2)) cand.push(m2 + e2);
        if (!cand.length) return;
        const y = mapY(Math.max.apply(null, cand)) - 4.5;
        p.push('<text x="' + r2(mapX(t.i)) + '" y="' + r2(y) + '" font-size="' + st.starSize
          + '" fill="#1A1A1A" text-anchor="middle">' + esc(t.star) + '</text>');
      });
    }

    /* 轴标题 */
    if (st.xTitle) {
      p.push('<text x="' + r2(ml + plotW / 2) + '" y="' + (H - 8) + '" font-size="' + st.labelSize
        + '" fill="#222222" text-anchor="middle">' + esc(st.xTitle) + '</text>');
    }
    if (st.yTitle) {
      const ty = r2(top + plotH / 2);
      p.push('<text x="' + r2(ml - st.labelSize * 2.6) + '" y="' + ty + '" font-size="' + st.labelSize
        + '" fill="#222222" text-anchor="middle" transform="rotate(-90,' + r2(ml - st.labelSize * 2.6)
        + ',' + ty + ')">' + esc(st.yTitle) + '</text>');
    }

    /* 图例：右侧居中，与平台一致（线段 + 标记） */
    if (st.showLegend) {
      const lx = ml + plotW + 12, ly = top + plotH * 0.55;
      data.names.forEach((g, gi) => {
        const y = ly + gi * (st.legendSize * 2.2), color = st.colors[gi % st.colors.length];
        p.push('<line x1="' + r2(lx) + '" y1="' + r2(y) + '" x2="' + r2(lx + 14) + '" y2="' + r2(y)
          + '" stroke="' + esc(color) + '" stroke-width="' + st.lineWidth + '"/>');
        if (gi === 1) {
          p.push('<rect x="' + r2(lx + 5.5) + '" y="' + r2(y - 2.6) + '" width="5.2" height="5.2" fill="#FFFFFF" stroke="'
            + esc(color) + '" stroke-width="' + (st.lineWidth * 0.9) + '"/>');
        } else {
          p.push('<circle cx="' + r2(lx + 8) + '" cy="' + r2(y) + '" r="2.6" fill="' + esc(color) + '"/>');
        }
        p.push('<text x="' + r2(lx + 18) + '" y="' + r2(y + st.legendSize * 0.35) + '" font-size="'
          + st.legendSize + '" fill="#333333">' + esc(g) + '</text>');
      });
    }
    p.push('</svg>');
    return p.join('');
  }

  function toCsv(data) {
    if (!data) return '';
    const lines = ['X,' + data.names[0] + '_mean,' + data.names[0] + '_err,' + data.names[0] + '_n,'
      + data.names[1] + '_mean,' + data.names[1] + '_err,' + data.names[1] + '_n,method,paired,statistic,p,significance'];
    data.tests.forEach((t) => {
      lines.push([t.x,
        isFinite(t.mean1) ? t.mean1.toFixed(4) : '',
        isFinite(data.errs[0][t.i]) ? data.errs[0][t.i].toFixed(4) : '',
        t.n1,
        isFinite(t.mean2) ? t.mean2.toFixed(4) : '',
        isFinite(data.errs[1][t.i]) ? data.errs[1][t.i].toFixed(4) : '',
        t.n2,
        data.method, data.paired, isFinite(t.stat) ? t.stat.toFixed(6) : '',
        isFinite(t.p) ? t.p.toExponential(6) : '', t.star].join(','));
    });
    return lines.join('\n');
  }

  root.TWOLINE = { ERRORS, TESTS, DEFAULT_STYLE, compute, render, toCsv, starOf };
})(window);
