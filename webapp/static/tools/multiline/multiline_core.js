/* 多组显著性折线图：长数据三列（分组 / 变量 / 数值），三组及以上。
 * 每个 X 位置对全部组做一次整体检验（单因素 ANOVA 或 Kruskal-Wallis），
 * 均值用直线段连接并带误差棒（标准误 / 标准差 / 95% 置信区间），
 * 显著位置在最高那一组上方标星号。
 * 不完全 beta 复用 corrheat_core.js 的 CH.ibeta，须先加载；χ² 上尾自带 gammq。
 */
(function (root) {
  'use strict';

  const DEFAULT_STYLE = {
    font: 'Arial', fontSize: 9.5, labelSize: 10,
    colors: ['#E1252F', '#1F2FBF', '#F5A21B', '#2CA02C', '#9467BD', '#8C564B'],
    width: 760, height: 520,
    lineWidth: 1.5, pointSize: 3.4, capSize: 3, errorWidth: 1,
    showStars: true, starSize: 11, showGrid: false,
    showLegend: true, legendSize: 9.5,
    title: '', titleSize: 13, titleColor: '#1A1A1A',
    xTitle: 'X', yTitle: 'Y', axisColor: '#333333',
  };
  const ERRORS = [{ id: 'sem', name: '标准误' }, { id: 'sd', name: '标准差' }, { id: 'ci95', name: '置信度(95%)' }];
  const TESTS = [
    { id: 'anova', name: 'ANOVA', note: '单因素方差分析，比较三组及以上均值，要求近似正态、方差齐' },
    { id: 'kruskal', name: 'Kruskal-Wallis', note: '秩和整体检验，比较中位数，不要求正态与方差齐' },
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
  function tCrit(df) {
    const z = 1.959963984540054;
    if (df > 120) return z;
    const inv = 1 / df;
    return z + (z ** 3 + z) / 4 * inv + (5 * z ** 5 + 16 * z ** 3 + 3 * z) / 96 * inv * inv;
  }
  /* Lanczos lgamma + 不完全伽马：Kruskal-Wallis 的 χ² 上尾必须用它 */
  function lgamma(z) {
    const cof = [76.18009172947146, -86.50532032941677, 24.01409824083091,
      -1.231739572450155, 0.1208650973866179e-2, -0.5395239384953e-5];
    let x = z, y = z, tmp = x + 5.5;
    tmp -= (x + 0.5) * Math.log(tmp);
    let ser = 1.000000000190015;
    for (let j = 0; j < 6; j++) { y += 1; ser += cof[j] / y; }
    return -tmp + Math.log(2.5066282746310005 * ser / x);
  }
  function gser(a, x) {
    const EPS = 1e-12, MAXIT = 500;
    let ap = a, sum = 1 / a, del = sum;
    for (let n = 1; n <= MAXIT; n++) {
      ap += 1; del *= x / ap; sum += del;
      if (Math.abs(del) < Math.abs(sum) * EPS) break;
    }
    return sum * Math.exp(-x + a * Math.log(x) - lgamma(a));
  }
  function gcf(a, x) {
    const EPS = 1e-12, MAXIT = 500, FPMIN = 1e-300;
    let b = x + 1 - a, c = 1 / FPMIN, d = 1 / b, h = d;
    for (let i = 1; i <= MAXIT; i++) {
      const an = -i * (i - a);
      b += 2;
      d = an * d + b; if (Math.abs(d) < FPMIN) d = FPMIN;
      c = b + an / c; if (Math.abs(c) < FPMIN) c = FPMIN;
      d = 1 / d;
      const del = d * c;
      h *= del;
      if (Math.abs(del - 1) < EPS) break;
    }
    return Math.exp(-x + a * Math.log(x) - lgamma(a)) * h;
  }
  function chi2SF(x, df) {
    if (!(x > 0)) return 1;
    const a = df / 2, xx = x / 2;
    return xx < a + 1 ? 1 - gser(a, xx) : gcf(a, xx);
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
  /* 单因素 ANOVA：F 的 p 用不完全 beta */
  function anova(groups) {
    const k = groups.length;
    const all = [].concat.apply([], groups);
    const N = all.length;
    if (k < 2 || N - k < 1) return { stat: NaN, p: NaN };
    const gm = mean(all);
    let ssb = 0, ssw = 0;
    groups.forEach((a) => {
      ssb += a.length * (mean(a) - gm) ** 2;
      ssw += a.reduce((s, x) => s + (x - mean(a)) ** 2, 0);
    });
    const df1 = k - 1, df2 = N - k;
    if (!(ssw > 0)) return { stat: NaN, p: NaN };
    const F = (ssb / df1) / (ssw / df2);
    if (typeof CH === 'undefined' || typeof CH.ibeta !== 'function') return { stat: F, p: NaN };
    return { stat: F, df1, df2, p: CH.ibeta(df2 / 2, df1 / 2, df2 / (df2 + df1 * F)) };
  }
  /* Kruskal-Wallis：H 含 ties 校正，p 用 χ² 上尾 */
  function kruskal(groups) {
    const all = [].concat.apply([], groups);
    const N = all.length, k = groups.length;
    if (k < 2 || N < 3) return { stat: NaN, p: NaN };
    const r = rankAvg(all);
    let off = 0, sum = 0;
    groups.forEach((a) => {
      let R = 0;
      for (let i = 0; i < a.length; i++) R += r[off + i];
      off += a.length;
      sum += R * R / a.length;
    });
    let H = 12 / (N * (N + 1)) * sum - 3 * (N + 1);
    const counts = {};
    all.forEach((v) => { counts[v] = (counts[v] || 0) + 1; });
    let tie = 0;
    Object.keys(counts).forEach((key) => { const t = counts[key]; tie += t ** 3 - t; });
    if (tie > 0) H = H / (1 - tie / (N ** 3 - N));
    return { stat: H, df: k - 1, p: chi2SF(H, k - 1) };
  }

  /* 长数据：分组 / 变量 / 数值；有表头则跳过首行 */
  function parseRows(rows) {
    if (!rows || rows.length < 2) throw new Error('至少要有 2 行数据');
    let start = 1;
    const h = (rows[0] || []).map((x) => String(x == null ? '' : x).trim());
    const numericH = h.slice(1).every((x) => x === '' || isFinite(Number(x)));
    if (numericH && h[0] !== '' && rows.length > 2) start = 0;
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
    const mat = names.map((g) => xs.map((x) => map[g][x] || []));
    return { names, xs, mat };
  }

  function compute(rows, opt) {
    opt = opt || {};
    const method = opt.test === 'kruskal' ? 'kruskal' : 'anova';
    const err = ERRORS.some((e) => e.id === opt.err) ? opt.err : 'sem';
    const { names, xs, mat } = parseRows(rows);
    const means = mat.map((row) => row.map((a) => (a.length ? mean(a) : NaN)));
    const errs = mat.map((row) => row.map((a) => {
      if (a.length < 2) return 0;
      const s = sd(a), n = a.length;
      if (err === 'sd') return s;
      if (err === 'ci95') return tCrit(n - 1) * s / Math.sqrt(n);
      return s / Math.sqrt(n);
    }));
    let ymax = 0;
    means.forEach((row, gi) => row.forEach((v, j) => {
      if (isFinite(v)) ymax = Math.max(ymax, v + errs[gi][j]);
    }));
    const tests = xs.map((x, xi) => {
      const arrs = names.map((g, gi) => mat[gi][xi]).filter((a) => a.length > 0);
      const r = method === 'kruskal' ? kruskal(arrs) : anova(arrs);
      let top = -Infinity, topGi = 0;
      names.forEach((g, gi) => {
        const v = means[gi][xi];
        if (isFinite(v) && v + errs[gi][xi] > top) { top = v + errs[gi][xi]; topGi = gi; }
      });
      return { x, i: xi, stat: r.stat, df1: r.df1, df: r.df, df2: r.df2,
        p: r.p, star: starOf(r.p), top, topGi,
        means: names.map((g, gi) => means[gi][xi]), errs: names.map((g, gi) => errs[gi][xi]),
        ns: names.map((g, gi) => mat[gi][xi].length) };
    });
    return {
      names, xs, mat, means, errs, tests, method, err,
      k: names.length,
      nObs: mat.reduce((s, row) => s + row.reduce((t, a) => t + a.length, 0), 0),
      yMin: 0, yMax: ymax || 1,
    };
  }

  /* 向上取整到 1/1.2/1.5/2/2.5/3/4/5/6/8/10 × 10^k */
  function niceCeil(v) {
    if (!isFinite(v) || v <= 0) return 1;
    const mag = Math.pow(10, Math.floor(Math.log10(v)));
    const cands = [1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10];
    for (let i = 0; i < cands.length; i++) {
      if (cands[i] * mag >= v - 1e-12) return cands[i] * mag;
    }
    return 10 * mag;
  }
  function niceTicks(lo, hi, want) {
    const raw = ((hi - lo) || 1) / (want || 6);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const cands = [1, 2, 2.5, 5, 10].map((m) => m * mag);
    let step = cands[0];
    for (let i = 0; i < cands.length; i++) if (cands[i] >= raw) { step = cands[i]; break; }
    const out = [];
    for (let v = Math.ceil(lo / step) * step; v <= hi + step * 1e-6; v += step) {
      out.push(Number(v.toFixed(10)));
    }
    return out;
  }

  function marker(gi, cx, cy, s, color, lw) {
    if (gi % 4 === 1) {
      return '<rect x="' + r2(cx - s) + '" y="' + r2(cy - s) + '" width="' + r2(2 * s)
        + '" height="' + r2(2 * s) + '" fill="' + esc(color) + '" stroke="' + esc(color)
        + '" stroke-width="0.5"/>';
    }
    if (gi % 4 === 2) {
      return '<polygon points="' + r2(cx) + ',' + r2(cy - s * 1.15) + ' ' + r2(cx - s * 1.12) + ','
        + r2(cy + s * 0.82) + ' ' + r2(cx + s * 1.12) + ',' + r2(cy + s * 0.82)
        + '" fill="' + esc(color) + '" stroke="' + esc(color) + '" stroke-width="0.5"/>';
    }
    if (gi % 4 === 3) {
      return '<polygon points="' + r2(cx) + ',' + r2(cy - s * 1.2) + ' ' + r2(cx + s) + ',' + r2(cy)
        + ' ' + r2(cx) + ',' + r2(cy + s * 1.2) + ' ' + r2(cx - s) + ',' + r2(cy)
        + '" fill="' + esc(color) + '" stroke="' + esc(color) + '" stroke-width="0.5"/>';
    }
    return '<circle cx="' + r2(cx) + '" cy="' + r2(cy) + '" r="' + s + '" fill="' + esc(color) + '"/>';
  }

  function render(data, styleIn) {
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    if (!data || !data.xs || !data.xs.length) {
      return '<svg xmlns="http://www.w3.org/2000/svg" width="240" height="60"><text x="10" y="34" font-size="12">无数据</text></svg>';
    }
    const W = Math.max(480, Number(st.width) || 760), H = Math.max(320, Number(st.height) || 520);
    const titleH = st.title ? Number(st.titleSize) + 12 : 0;
    const ml = Math.max(48, Number(st.labelSize) * 4.8);
    const mr = st.showLegend ? 96 : 26;
    const top = titleH + 18 + (st.showStars ? Number(st.starSize) * 1.6 : 0);
    const bottom = 40 + (st.xTitle ? 20 : 0);
    const plotW = Math.max(160, W - ml - mr), plotH = Math.max(140, H - top - bottom);
    const n = data.xs.length;
    const xLo = -0.45, xHi = n - 1 + 0.45;
    const yLo = 0, yHi = niceCeil((data.yMax || 1) * 1.12);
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

    niceTicks(yLo, yHi, 6).forEach((v) => {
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
    data.xs.forEach((x, i) => {
      const cx = r2(mapX(i));
      p.push('<line x1="' + cx + '" y1="' + r2(mapY(yLo)) + '" x2="' + cx + '" y2="'
        + r2(mapY(yLo) + 3.2) + '" stroke="' + esc(st.axisColor) + '" stroke-width="0.9"/>');
      p.push('<text x="' + cx + '" y="' + r2(mapY(yLo) + st.fontSize + 10) + '" font-size="'
        + st.fontSize + '" fill="#222222" text-anchor="middle">' + esc(x) + '</text>');
    });
    p.push('<line x1="' + ml + '" y1="' + r2(mapY(yLo)) + '" x2="' + r2(ml + plotW) + '" y2="'
      + r2(mapY(yLo)) + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');
    p.push('<line x1="' + ml + '" y1="' + top + '" x2="' + ml + '" y2="' + r2(mapY(yLo))
      + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');

    const cap = Number(st.capSize), ew = Number(st.errorWidth), ms = Number(st.pointSize);
    data.names.forEach((g, gi) => {
      const color = st.colors[gi % st.colors.length];
      data.xs.forEach((x, j) => {
        const mv = data.means[gi][j];
        if (!isFinite(mv)) return;
        const cx = mapX(j);
        const tY = r2(mapY(Math.min(yHi, mv + data.errs[gi][j])));
        const bY = r2(mapY(Math.max(yLo, mv - data.errs[gi][j])));
        p.push('<line x1="' + r2(cx) + '" y1="' + tY + '" x2="' + r2(cx) + '" y2="' + bY
          + '" stroke="' + esc(color) + '" stroke-width="' + ew + '"/>');
        p.push('<line x1="' + r2(cx - cap) + '" y1="' + tY + '" x2="' + r2(cx + cap)
          + '" y2="' + tY + '" stroke="' + esc(color) + '" stroke-width="' + ew + '"/>');
        p.push('<line x1="' + r2(cx - cap) + '" y1="' + bY + '" x2="' + r2(cx + cap)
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
        p.push(marker(gi, mapX(j), mapY(mv), ms, color, st.lineWidth));
      });
    });

    if (st.showStars) {
      data.tests.forEach((t) => {
        if (!t.star || t.star === 'ns') return;
        p.push('<text x="' + r2(mapX(t.i)) + '" y="' + r2(mapY(t.top) - 5) + '" font-size="' + st.starSize
          + '" fill="#1A1A1A" text-anchor="middle">' + esc(t.star) + '</text>');
      });
    }

    if (st.xTitle) {
      p.push('<text x="' + r2(ml + plotW / 2) + '" y="' + (H - 8) + '" font-size="' + st.labelSize
        + '" fill="#222222" text-anchor="middle">' + esc(st.xTitle) + '</text>');
    }
    if (st.yTitle) {
      const ty = r2(top + plotH / 2);
      p.push('<text x="' + r2(ml - st.labelSize * 2.8) + '" y="' + ty + '" font-size="' + st.labelSize
        + '" fill="#222222" text-anchor="middle" transform="rotate(-90,' + r2(ml - st.labelSize * 2.8)
        + ',' + ty + ')">' + esc(st.yTitle) + '</text>');
    }

    if (st.showLegend) {
      const lx = ml + plotW + 12;
      const stepPx = st.legendSize * 2.3;
      const ly = top + plotH * 0.44 - (data.names.length - 1) * stepPx / 2;
      data.names.forEach((g, gi) => {
        const y = ly + gi * stepPx, color = st.colors[gi % st.colors.length];
        p.push('<line x1="' + r2(lx) + '" y1="' + r2(y) + '" x2="' + r2(lx + 14) + '" y2="' + r2(y)
          + '" stroke="' + esc(color) + '" stroke-width="' + st.lineWidth + '"/>');
        p.push(marker(gi, lx + 7, y, 2.9, color, st.lineWidth));
        p.push('<text x="' + r2(lx + 19) + '" y="' + r2(y + st.legendSize * 0.35) + '" font-size="'
          + st.legendSize + '" fill="#333333">' + esc(g) + '</text>');
      });
    }
    p.push('</svg>');
    return p.join('');
  }

  function toCsv(data) {
    if (!data) return '';
    const head = ['X'];
    data.names.forEach((g) => { head.push(g + '_mean', g + '_err', g + '_n'); });
    head.push('method', 'statistic', 'p', 'significance');
    const lines = [head.join(',')];
    data.tests.forEach((t) => {
      const row = [t.x];
      data.names.forEach((g, gi) => {
        row.push(isFinite(t.means[gi]) ? t.means[gi].toFixed(4) : '',
          isFinite(t.errs[gi]) ? t.errs[gi].toFixed(4) : '', t.ns[gi]);
      });
      row.push(data.method, isFinite(t.stat) ? t.stat.toFixed(6) : '',
        isFinite(t.p) ? t.p.toExponential(6) : '', t.star);
      lines.push(row.join(','));
    });
    return lines.join('\n');
  }

  root.MULTILINE = { ERRORS, TESTS, DEFAULT_STYLE, compute, render, toCsv, starOf };
})(window);
