/* 叠层连线箱线图
 * 首列颜色分组、首行 X 轴分组 → 每个 X 位置并列 k 个箱线图，同一样本跨 X 连线，
 * 每个 X 位置做组间检验并标星号。
 * 依赖 corrheat_core.js（CH.ibeta / CH.normSF）。
 */
(function (root) {
  'use strict';

  const TESTS2 = [
    { id: 't_test', name: 't-test', note: '两组时使用：双样本 t 检验（合并方差）。' },
    { id: 'wilcox_test', name: 'wilcox-test', note: '两组时使用：Mann-Whitney U 秩和检验（正态近似）。' },
  ];
  const TESTSK = [
    { id: 'anova', name: 'ANOVA', note: '三组及以上使用：单因素方差分析（F 检验）。' },
    { id: 'kruskal', name: 'Kruskal_Wallis', note: '三组及以上使用：Kruskal-Wallis 秩和检验。' },
  ];

  const DEFAULT_STYLE = {
    font: 'Arial', fontSize: 8.5, labelSize: 9,
    colors: ['#E8A87C', '#8B7BC8', '#C77B9E', '#6E9C93', '#9DB2CE'],
    width: 700, height: 480,
    boxWidth: 0.20, groupGap: 0.26, fillAlpha: 0.3,
    lineAlpha: 0.5, lineWidth: 0.9, showPoints: true, pointSize: 2.0,
    showStars: true, starSize: 9,
    xTitle: '', yTitle: 'Relative protein density',
    title: '', titleSize: 13, titleColor: '#1c2230',
    showLegend: true, legendSize: 9,
    axisColor: '#333333',
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function family(f) { return '"' + (f || 'Arial') + '", "Microsoft YaHei", sans-serif'; }
  function r2(v) { return Math.round(v * 100) / 100; }
  function num(v) {
    if (v == null) return NaN;
    const s = String(v).trim().replace(/,/g, '');
    if (!s || s === '-' || s.toLowerCase() === 'na') return NaN;
    const x = Number(s);
    return isFinite(x) ? x : NaN;
  }
  function mean(a) { return a.reduce((s, v) => s + v, 0) / a.length; }
  function sd(a) {
    if (a.length < 2) return 0;
    const m = mean(a);
    return Math.sqrt(a.reduce((s, v) => s + (v - m) * (v - m), 0) / (a.length - 1));
  }
  function quantile(sorted, q) {
    const n = sorted.length;
    if (!n) return NaN;
    const pos = (n - 1) * q;
    const lo = Math.floor(pos), hi = Math.ceil(pos);
    return lo === hi ? sorted[lo] : sorted[lo] + (sorted[hi] - sorted[lo]) * (pos - lo);
  }
  function boxStat(a) {
    const s = a.slice().sort((x, y) => x - y);
    const q1 = quantile(s, 0.25), q2 = quantile(s, 0.5), q3 = quantile(s, 0.75);
    const iqr = q3 - q1;
    const loF = q1 - 1.5 * iqr, hiF = q3 + 1.5 * iqr;
    const inl = s.filter((v) => v >= loF && v <= hiF);
    return { q1, q2, q3, lo: inl.length ? inl[0] : s[0], hi: inl.length ? inl[inl.length - 1] : s[s.length - 1] };
  }
  function tSF(t, df) {
    if (!(df > 0)) return 1;
    if (typeof CH !== 'undefined' && typeof CH.ibeta === 'function') return CH.ibeta(df / 2, 0.5, df / (df + t * t));
    return 1;
  }
  function fSF(f, df1, df2) {
    if (!(f >= 0) || !(df1 > 0) || !(df2 > 0)) return 1;
    if (typeof CH !== 'undefined' && typeof CH.ibeta === 'function') {
      return CH.ibeta(df2 / 2, df1 / 2, df2 / (df2 + df1 * f));
    }
    return 1;
  }
  function rankArr(all) {
    const idx = all.map((v, i) => i).sort((i, j) => all[i] - all[j]);
    const r = new Array(all.length);
    let i = 0;
    while (i < idx.length) {
      let j = i;
      while (j + 1 < idx.length && all[idx[j + 1]] === all[idx[i]]) j++;
      for (let k = i; k <= j; k++) r[idx[k]] = (i + j) / 2 + 1;
      i = j + 1;
    }
    return r;
  }
  function tieSum(all) {
    const counts = {};
    all.forEach((v) => { counts[v] = (counts[v] || 0) + 1; });
    let tie = 0;
    Object.keys(counts).forEach((k) => { const t = counts[k]; tie += t * t * t - t; });
    return tie;
  }
  /* Lanczos lgamma + 不完全伽马（卡方上尾用；t/F 的不完全 beta 不能替代） */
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
  function mannWhitneyP(a, b) {
    const all = a.concat(b);
    const r = rankArr(all);
    let R1 = 0;
    for (let k = 0; k < a.length; k++) R1 += r[k];
    const U = R1 - a.length * (a.length + 1) / 2;
    const n1 = a.length, n2 = b.length, N = n1 + n2;
    const varU = n1 * n2 / 12 * ((N + 1) - tieSum(all) / (N * (N - 1)));
    if (!(varU > 0) || typeof CH === 'undefined') return 1;
    const z = Math.abs(U - n1 * n2 / 2) - 0.5;
    return Math.min(1, 2 * CH.normSF(Math.max(0, z) / Math.sqrt(varU)));
  }
  /* Kruskal-Wallis：H 统计量 + 卡方近似 */
  function kruskalP(groups) {
    const all = [];
    groups.forEach((g) => all.push(...g));
    const N = all.length;
    if (N < 3) return 1;
    const r = rankArr(all);
    let off = 0, H = 0;
    const ties = tieSum(all);
    groups.forEach((g) => {
      let R = 0;
      for (let i = 0; i < g.length; i++) R += r[off + i];
      off += g.length;
      H += R * R / g.length;
    });
    H = 12 / (N * (N + 1)) * H - 3 * (N + 1);
    const corr = 1 - ties / (N * N * N - N);
    if (corr > 0) H /= corr;
    const df = groups.length - 1;
    if (!(H > 0)) return 1;
    return chi2SF(H, df);
  }
  function groupTest(arrays, test2, testK) {
    const k = arrays.length;
    if (k === 2) {
      const [a, b] = arrays;
      if (test2 === 'wilcox_test') return mannWhitneyP(a, b);
      const n1 = a.length, n2 = b.length;
      const sp2 = ((n1 - 1) * sd(a) ** 2 + (n2 - 1) * sd(b) ** 2) / (n1 + n2 - 2);
      const se = Math.sqrt(sp2 * (1 / n1 + 1 / n2));
      if (!(se > 0)) return mean(a) === mean(b) ? 1 : 0;
      return tSF(Math.abs(mean(a) - mean(b)) / se, n1 + n2 - 2);
    }
    if (testK === 'kruskal') return kruskalP(arrays);
    const all = [];
    arrays.forEach((g) => all.push(...g));
    const N = all.length, gm = mean(all);
    let ssb = 0, sst = 0;
    arrays.forEach((g) => {
      ssb += g.length * (mean(g) - gm) ** 2;
      g.forEach((v) => { sst += (v - gm) ** 2; });
    });
    const df1 = k - 1, df2 = N - k;
    const ssw = sst - ssb;
    if (!(ssw > 0) || df2 <= 0) return 1;
    const F = (ssb / df1) / (ssw / df2);
    return fSF(F, df1, df2);
  }
  function starOf(p) {
    if (!(p >= 0)) return '';
    if (p < 0.001) return '***';
    if (p < 0.01) return '**';
    if (p < 0.05) return '*';
    return 'ns';
  }
  function fmtP(p) {
    if (!(p >= 0)) return 'NA';
    if (p < 0.001) return p.toExponential(2);
    return p.toFixed(3);
  }

  function compute(rows, opt) {
    const o = opt || {};
    const test2 = o.test2 || 't_test';
    const testK = o.testK || 'anova';
    if (!rows || rows.length < 3) throw new Error('至少表头和两行数据');
    const head = rows[0] || [];
    const xs = head.slice(1).map((h, i) => { const t = String(h == null ? '' : h).trim(); return t || 'X' + (i + 1); });
    const order = [];
    const bucket = {};
    const raw = [];
    rows.slice(1).forEach((r) => {
      if (!r || !r.length) return;
      const g = r[0] == null ? '' : String(r[0]).trim();
      if (!g) return;
      if (!bucket[g]) { bucket[g] = xs.map(() => []); order.push(g); }
      const line = xs.map((_, i) => num(r[i + 1]));
      raw.push({ g, line });
      line.forEach((v, i) => { if (isFinite(v)) bucket[g][i].push(v); });
    });
    if (order.length < 2) throw new Error('颜色分组至少需要两组');

    const boxes = {};   /* boxes[g][x] = stat */
    const lines = {};   /* lines[g] = [{x: [..]}] */
    order.forEach((g) => {
      boxes[g] = xs.map((_, xi) => boxStat(bucket[g][xi].length ? bucket[g][xi] : [NaN]));
      lines[g] = raw.filter((d) => d.g === g).map((d) => d.line);
    });

    const tests = xs.map((x, xi) => {
      const arrays = order.map((g) => bucket[g][xi]).filter((a) => a.length >= 2);
      if (arrays.length < 2) return { x, p: NaN, star: '' };
      const p = groupTest(arrays, test2, testK);
      return { x, p, star: starOf(p) };
    });

    const allv = [];
    order.forEach((g) => bucket[g].forEach((a) => a.forEach((v) => { if (isFinite(v)) allv.push(v); })));
    return { xs, groups: order, boxes, lines, tests, min: Math.min.apply(null, allv), max: Math.max.apply(null, allv),
      test2, testK };
  }

  function niceTicks(lo, hi, want) {
    const span = hi - lo;
    if (!(span > 0)) return [lo];
    const raw = span / (want || 4);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const norm = raw / mag;
    const step = (norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 2.5 ? 2.5 : norm <= 5 ? 5 : 10) * mag;
    const out = [];
    for (let v = Math.ceil(lo / step) * step; v <= hi + 1e-9; v += step) out.push(r2(v));
    return out;
  }

  function render(data, styleIn) {
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    if (!data || !data.xs.length) {
      return '<svg xmlns="http://www.w3.org/2000/svg" width="240" height="60"><text x="10" y="34" font-size="12">无数据</text></svg>';
    }
    const W = Math.max(420, Number(st.width) || 700);
    const H = Math.max(300, Number(st.height) || 480);
    const titleH = st.title ? Number(st.titleSize) + 12 : 0;
    const ml = 56, mr = st.showLegend ? 96 : 20, mb = 58 + (st.xTitle ? 14 : 0);
    const mt = titleH + 16;
    const plotW = Math.max(160, W - ml - mr);
    const plotH = Math.max(120, H - mt - mb);
    const span = (data.max - data.min) || 1;
    const lo = data.min - span * 0.06, hi = data.max + span * 0.10;
    const yOf = (v) => mt + plotH - (v - lo) / (hi - lo) * plotH;
    const nX = data.xs.length, k = data.groups.length;
    const slot = plotW / nX;
    const gapPx = Math.min(slot * Number(st.groupGap), slot / (k + 0.5));
    const bwPx = Math.max(5, gapPx * Math.min(0.95, Number(st.boxWidth) * 4.2));
    const xOf = (xi, gi) => ml + slot * (xi + 0.5) + (gi - (k - 1) / 2) * gapPx;

    const p = [];
    p.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(family(st.font)) + '">');
    p.push('<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');
    if (st.title) {
      p.push('<text x="' + r2(W / 2) + '" y="' + r2(titleH) + '" font-size="' + st.titleSize
        + '" font-weight="600" fill="' + esc(st.titleColor) + '" text-anchor="middle">' + esc(st.title) + '</text>');
    }

    /* y 轴刻度与轴线 */
    const ticks = niceTicks(lo, hi, 5);
    ticks.forEach((t) => {
      p.push('<text x="' + r2(ml - 7) + '" y="' + r2(yOf(t) + st.fontSize * 0.35) + '" font-size="'
        + st.fontSize + '" fill="#333333" text-anchor="end">' + t + '</text>');
    });
    p.push('<line x1="' + ml + '" y1="' + r2(mt) + '" x2="' + ml + '" y2="' + r2(mt + plotH)
      + '" stroke="' + esc(st.axisColor) + '" stroke-width="0.9"/>');
    p.push('<line x1="' + ml + '" y1="' + r2(mt + plotH) + '" x2="' + r2(ml + plotW) + '" y2="'
      + r2(mt + plotH) + '" stroke="' + esc(st.axisColor) + '" stroke-width="0.9"/>');

    /* 连线（同一样本跨 X） */
    data.groups.forEach((g, gi) => {
      const col = st.colors[gi % st.colors.length];
      (data.lines[g] || []).forEach((line) => {
        const pts = [];
        line.forEach((v, xi) => { if (isFinite(v)) pts.push([r2(xOf(xi, gi)), r2(yOf(v))]); });
        if (pts.length < 2) return;
        p.push('<path d="M' + pts.map((q) => q[0] + ' ' + q[1]).join('L')
          + '" fill="none" stroke="' + esc(col) + '" stroke-width="' + st.lineWidth
          + '" stroke-opacity="' + st.lineAlpha + '"/>');
      });
    });

    /* 箱体 + 散点 */
    data.groups.forEach((g, gi) => {
      const col = st.colors[gi % st.colors.length];
      data.xs.forEach((x, xi) => {
        const bs = data.boxes[g][xi];
        if (!bs || !isFinite(bs.q2)) return;
        const cx = r2(xOf(xi, gi));
        const w = bwPx;
        const yq1 = yOf(bs.q1), yq3 = yOf(bs.q3), ymed = yOf(bs.q2);
        p.push('<line x1="' + cx + '" y1="' + r2(yOf(bs.hi)) + '" x2="' + cx + '" y2="' + r2(yq3)
          + '" stroke="' + esc(col) + '" stroke-width="0.9"/>');
        p.push('<line x1="' + cx + '" y1="' + r2(yq1) + '" x2="' + cx + '" y2="' + r2(yOf(bs.lo))
          + '" stroke="' + esc(col) + '" stroke-width="0.9"/>');
        p.push('<line x1="' + r2(cx - w * 0.32) + '" y1="' + r2(yOf(bs.hi)) + '" x2="'
          + r2(cx + w * 0.32) + '" y2="' + r2(yOf(bs.hi)) + '" stroke="' + esc(col) + '" stroke-width="0.9"/>');
        p.push('<line x1="' + r2(cx - w * 0.32) + '" y1="' + r2(yOf(bs.lo)) + '" x2="'
          + r2(cx + w * 0.32) + '" y2="' + r2(yOf(bs.lo)) + '" stroke="' + esc(col) + '" stroke-width="0.9"/>');
        p.push('<rect x="' + r2(cx - w / 2) + '" y="' + r2(yq3) + '" width="' + r2(w) + '" height="'
          + r2(Math.max(0.8, yq1 - yq3)) + '" fill="' + esc(col) + '" fill-opacity="' + st.fillAlpha
          + '" stroke="' + esc(col) + '" stroke-width="0.9"/>');
        p.push('<line x1="' + r2(cx - w / 2) + '" y1="' + r2(ymed) + '" x2="' + r2(cx + w / 2) + '" y2="'
          + r2(ymed) + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');
      });
    });
    if (st.showPoints) {
      data.groups.forEach((g, gi) => {
        const col = st.colors[gi % st.colors.length];
        (data.lines[g] || []).forEach((line) => {
          line.forEach((v, xi) => {
            if (!isFinite(v)) return;
            p.push('<circle cx="' + r2(xOf(xi, gi)) + '" cy="' + r2(yOf(v)) + '" r="' + st.pointSize
              + '" fill="' + esc(col) + '" fill-opacity="0.9"/>');
          });
        });
      });
    }

    /* 星号 */
    if (st.showStars) {
      data.tests.forEach((t, xi) => {
        if (!t.star) return;
        p.push('<text x="' + r2(ml + slot * (xi + 0.5)) + '" y="' + r2(mt + st.starSize * 0.9)
          + '" font-size="' + st.starSize + '" fill="#1A1A1A" text-anchor="middle">' + esc(t.star) + '</text>');
      });
    }

    /* x 轴标签（45°） */
    data.xs.forEach((x, xi) => {
      const px = ml + slot * (xi + 0.5), py = mt + plotH + 8;
      p.push('<text x="' + r2(px) + '" y="' + r2(py) + '" font-size="' + st.labelSize
        + '" fill="#333333" text-anchor="end" transform="rotate(-45 ' + r2(px) + ' ' + r2(py) + ')">'
        + esc(x) + '</text>');
    });
    if (st.xTitle) {
      p.push('<text x="' + r2(ml + plotW / 2) + '" y="' + r2(H - 8) + '" font-size="' + st.labelSize
        + '" fill="#333333" text-anchor="middle">' + esc(st.xTitle) + '</text>');
    }
    if (st.yTitle) {
      p.push('<text x="13" y="' + r2(mt + plotH / 2) + '" font-size="' + st.labelSize
        + '" fill="#333333" text-anchor="middle" transform="rotate(-90 13 ' + r2(mt + plotH / 2) + ')">'
        + esc(st.yTitle) + '</text>');
    }

    /* 图例 */
    if (st.showLegend) {
      const lx = W - mr + 18;
      data.groups.forEach((g, gi) => {
        const ly = mt + 10 + gi * (st.legendSize + 8);
        p.push('<rect x="' + lx + '" y="' + r2(ly) + '" width="9" height="9" fill="'
          + esc(st.colors[gi % st.colors.length]) + '"/>');
        p.push('<text x="' + r2(lx + 14) + '" y="' + r2(ly + 8) + '" font-size="' + st.legendSize
          + '" fill="#333333">' + esc(g) + '</text>');
      });
    }
    p.push('</svg>');
    return p.join('');
  }

  function toCsv(data) {
    const lines = ['X轴分组,颜色分组数,检验,P值,显著性'];
    data.tests.forEach((t) => {
      const lab = data.groups.length === 2 ? data.test2 : data.testK;
      lines.push([t.x, data.groups.length, lab, isFinite(t.p) ? t.p.toPrecision(6) : 'NA', t.star].join(','));
    });
    return lines.join('\n');
  }

  root.STACKBOX = { TESTS2, TESTSK, DEFAULT_STYLE, compute, render, toCsv };
})(typeof window !== 'undefined' ? window : globalThis);
