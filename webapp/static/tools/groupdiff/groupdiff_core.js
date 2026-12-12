/* 分组差异图：数据一（物质 × 样本丰度矩阵）+ 数据二（样本 → 分组，仅两组）
 * 同一行序三段式：
 *   左 = 两组均值横向柱（组1 / 组2 各自配色）
 *   中 = 均值差与 95% 置信区间，虚线为 0，点落在哪侧就是哪组更高
 *   右 = P 值（科学计数法，3 位有效数字）
 * 检验：t_test = Welch t（与 R t.test 默认一致）；wilcox_test = Mann-Whitney U。
 * 自实现 ibeta / t 分位数，不依赖外部库。
 */
(function (root) {
  'use strict';

  const DEFAULT_STYLE = {
    font: 'Arial', fontSize: 6.5, labelSize: 7.5,
    width: 760, height: 600,
    colG1: '#6B6B6B', colG2: '#B04A46',
    showBand: true, band: '#EFEFEF',
    barHeight: 0.34, barGap: 0.02,
    dotSize: 2.6, ciWidth: 0.7, capH: 0.16,
    showLegend: true, legendSize: 6.5, legendY: 0.1,
    showTitle2: true, title2: '95% confidence intervals', title2Size: 7,
    xTitle1: 'Mean', xTitle2: 'Difference in mean', xTitleSize: 7.5,
    axisColor: '#4D4D4D', axisWidth: 0.8,
  };
  const TESTS = [
    { id: 't_test', name: 't_test', note: 'Welch t 检验（方差不齐校正），与 R t.test 默认一致' },
    { id: 'wilcox_test', name: 'wilcox_test', note: 'Mann-Whitney U 秩和检验，不要求正态' },
  ];

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function family(f) { return (f || 'Arial') + ", 'Microsoft YaHei', sans-serif"; }
  function r2(v) { return Math.round(v * 100) / 100; }
  function num(v) {
    const s = String(v == null ? '' : v).trim().replace(/,/g, '');
    if (s === '' || /^(na|nan|null|-)$/i.test(s)) return NaN;
    const x = Number(s);
    return isFinite(x) ? x : NaN;
  }
  function mean(a) { return a.reduce((s, x) => s + x, 0) / (a.length || 1); }
  function variance(a) {
    if (a.length < 2) return 0;
    const m = mean(a);
    return a.reduce((s, x) => s + (x - m) ** 2, 0) / (a.length - 1);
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

  /* ---------- 不完全 beta / t 分布 ---------- */
  function gammaln(x) {
    const c = [76.18009172947146, -86.50532032941677, 24.01409824083091,
      -1.231739572450155, 0.1208650973866179e-2, -0.5395239384953e-5];
    let y = x, tmp = x + 5.5;
    tmp -= (x + 0.5) * Math.log(tmp);
    let ser = 1.000000000190015;
    for (let j = 0; j < 6; j++) { y += 1; ser += c[j] / y; }
    return -tmp + Math.log(2.5066282746310005 * ser / x);
  }
  function betacf(a, b, x) {
    const MAXIT = 200, EPS = 3e-12, FPMIN = 1e-300;
    let qab = a + b, qap = a + 1, qam = a - 1;
    let c = 1, d = 1 - qab * x / qap;
    if (Math.abs(d) < FPMIN) d = FPMIN;
    d = 1 / d;
    let h = d;
    for (let m = 1; m <= MAXIT; m++) {
      const m2 = 2 * m;
      let aa = m * (b - m) * x / ((qam + m2) * (a + m2));
      d = 1 + aa * d; if (Math.abs(d) < FPMIN) d = FPMIN;
      c = 1 + aa / c; if (Math.abs(c) < FPMIN) c = FPMIN;
      d = 1 / d; h *= d * c;
      aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2));
      d = 1 + aa * d; if (Math.abs(d) < FPMIN) d = FPMIN;
      c = 1 + aa / c; if (Math.abs(c) < FPMIN) c = FPMIN;
      d = 1 / d;
      const del = d * c;
      h *= del;
      if (Math.abs(del - 1) < EPS) break;
    }
    return h;
  }
  function ibeta(a, b, x) {
    if (!(x > 0)) return 0;
    if (x >= 1) return 1;
    const bt = Math.exp(gammaln(a + b) - gammaln(a) - gammaln(b)
      + a * Math.log(x) + b * Math.log(1 - x));
    if (x < (a + 1) / (a + b + 2)) return bt * betacf(a, b, x) / a;
    return 1 - bt * betacf(b, a, 1 - x) / b;
  }
  function tSF(t, df) {
    const x = df / (df + t * t);
    const p = 0.5 * ibeta(df / 2, 0.5, x);
    return t >= 0 ? p : 1 - p;
  }
  function tQuant(p, df) {
    let lo = 0, hi = 200;
    for (let i = 0; i < 80; i++) {
      const mid = (lo + hi) / 2;
      if (tSF(mid, df) > p) lo = mid; else hi = mid;
    }
    return (lo + hi) / 2;
  }
  function welch(a, b) {
    const n1 = a.length, n2 = b.length;
    const v1 = variance(a) / n1, v2 = variance(b) / n2;
    const se = Math.sqrt(v1 + v2);
    const d = mean(a) - mean(b);
    const df = (v1 + v2) ** 2 / (v1 ** 2 / (n1 - 1) + v2 ** 2 / (n2 - 1));
    const t = d / se;
    const p = 2 * tSF(Math.abs(t), df);
    const tc = tQuant(0.025, df);
    return { d, se, df, t, p, lo: d - tc * se, hi: d + tc * se };
  }
  function binom(n, k) {
    let r = 1;
    for (let i = 1; i <= k; i++) r = r * (n - k + i) / i;
    return Math.round(r);
  }
  /* Mann-Whitney U：小样本用精确置换分布（与 R wilcox.test exact=TRUE、
   * SciPy method='exact' 一致），组合数过大时退回正态近似（含连续性校正）。 */
  function mwuP(a, b) {
    const n1 = a.length, n2 = b.length;
    const all = a.concat(b), r = rankAvg(all);
    const N = n1 + n2;
    let S = 0;
    for (let i = 0; i < n1; i++) S += r[i];
    const mu = n1 * (N + 1) / 2;
    const dev = Math.abs(S - mu);
    const nComb = binom(N, n1);

    if (nComb <= 60000) {
      /* 枚举所有“哪 n1 个位置属于第 1 组”的组合，统计偏离不小于观测的个数 */
      let hit = 0, total = 0;
      const pick = new Array(n1);
      const walk = (start, depth, sum) => {
        if (depth === n1) {
          total += 1;
          if (Math.abs(sum - mu) >= dev - 1e-9) hit += 1;
          return;
        }
        for (let i = start; i <= N - (n1 - depth); i++) {
          pick[depth] = i;
          walk(i + 1, depth + 1, sum + r[i]);
        }
      };
      walk(0, 0, 0);
      return Math.min(1, hit / (total || 1));
    }

    /* 正态近似：U 的方差带结校正 */
    let tie = 0;
    const counts = {};
    all.forEach((v) => { counts[v] = (counts[v] || 0) + 1; });
    Object.keys(counts).forEach((k) => { const t = counts[k]; tie += t ** 3 - t; });
    const varU = n1 * n2 / 12 * ((N + 1) - tie / (N * (N - 1)));
    if (!(varU > 0)) return NaN;
    const U = S - n1 * (n1 + 1) / 2;
    const cc = Math.max(0, Math.abs(U - n1 * n2 / 2) - 0.5) / Math.sqrt(varU);
    const erfc = (x) => {
      const k = 1 / (1 + 0.3275911 * Math.abs(x));
      const poly = k * (0.254829592 + k * (-0.284496736 + k * (1.421413741
        + k * (-1.453152027 + k * 1.061405429))));
      return poly * Math.exp(-x * x);
    };
    return Math.min(1, erfc(cc / Math.SQRT2));
  }

  function fmtP(p) {
    if (!isFinite(p)) return 'NA';
    if (p <= 0) return '0';
    const s = p.toExponential(2);            // 3.44e-2
    const m = s.split('e');
    return m[0] + 'e' + String(parseInt(m[1], 10));
  }

  /* ---------- 解析 ---------- */
  function parseExpr(rows) {
    if (!rows || rows.length < 2) throw new Error('数据一至少要有表头和一行数据');
    const head = (rows[0] || []).map((x) => String(x == null ? '' : x).trim());
    if (head.length < 3) throw new Error('数据一至少要有 3 列（物质 ID + 两个样本）');
    const samples = head.slice(1).filter((x) => x !== '');
    const body = rows.slice(1).filter((r) => r && String(r[0] == null ? '' : r[0]).trim() !== '');
    if (!body.length) throw new Error('数据一没有数据行');
    return { samples, body };
  }
  function parseGroup(rows, sampleSet) {
    if (!rows || !rows.length) throw new Error('数据二为空');
    let start = 0;
    const h0 = String((rows[0] || [])[0] == null ? '' : rows[0][0]).trim();
    if (!sampleSet[h0]) start = 1;                     // 首行不是样本名 → 视为表头
    const map = {}, order = [];
    for (let i = start; i < rows.length; i++) {
      const s = String((rows[i] || [])[0] == null ? '' : rows[i][0]).trim();
      const g = String((rows[i] || [])[1] == null ? '' : rows[i][1]).trim();
      if (!s || !g) continue;
      if (order.indexOf(g) < 0) order.push(g);
      map[s] = g;
    }
    if (order.length < 2) throw new Error('分组不足 2 组：本图只能比较两组');
    if (order.length > 2) throw new Error('检测到 ' + order.length + ' 个分组（' + order.join('/')
      + '）：本图只支持两组比较，请先在分组表里只保留两组');
    return { map, order };
  }

  function compute(exprRows, grpRows, opt) {
    opt = opt || {};
    const ex = parseExpr(exprRows);
    const sampleSet = {};
    ex.samples.forEach((s) => { sampleSet[s] = 1; });
    const gp = parseGroup(grpRows, sampleSet);
    const g1 = gp.order[0], g2 = gp.order[1];
    const samples = ex.samples.filter((s) => gp.map[s]);
    const s1 = samples.filter((s) => gp.map[s] === g1);
    const s2 = samples.filter((s) => gp.map[s] === g2);
    if (s1.length < 2 || s2.length < 2) throw new Error('每组至少 2 个样本（需重复实验），当前 '
      + g1 + ':' + s1.length + ' / ' + g2 + ':' + s2.length);
    const i1 = s1.map((s) => ex.samples.indexOf(s) + 1);
    const i2 = s2.map((s) => ex.samples.indexOf(s) + 1);
    const method = opt.test === 'wilcox_test' ? 'wilcox_test' : 't_test';
    const pCut = Math.min(1, Math.max(0, num(opt.pCut) >= 0 && isFinite(num(opt.pCut)) ? num(opt.pCut) : 1));

    const all = [], shown = [];
    ex.body.forEach((r) => {
      const id = String(r[0] == null ? '' : r[0]).trim();
      const a = i1.map((i) => num(r[i])).filter((v) => isFinite(v));
      const b = i2.map((i) => num(r[i])).filter((v) => isFinite(v));
      if (a.length < 2 || b.length < 2) return;
      const w = welch(a, b);
      const p = method === 'wilcox_test' ? mwuP(a, b) : w.p;
      if (!isFinite(p)) return;
      const o = {
        id, m1: mean(a), m2: mean(b), diff: w.d, lo: w.lo, hi: w.hi,
        p, df: w.df, n1: a.length, n2: b.length, sig: p < 0.05,
      };
      all.push(o);
      if (p <= pCut) shown.push(o);
    });
    if (!all.length) throw new Error('没有可用的物质行（检查数值列是否为空）');
    if (!shown.length) throw new Error('按 P ≤ ' + pCut + ' 筛选后没有物质，请放宽阈值');
    const nSig = all.filter((o) => o.sig).length;
    return {
      rows: shown, all, g1, g2, s1, s2, method, pCut,
      n: shown.length, nAll: all.length, nSig,
      pMin: Math.min.apply(null, all.map((o) => o.p)),
      pMed: all.map((o) => o.p).sort((x, y) => x - y)[Math.floor(all.length / 2)],
    };
  }

  /* ---------- 刻度 ---------- */
  function niceTicks(lo, hi, want, integer) {
    const span = hi - lo || 1;
    const raw = span / Math.max(1, want);
    const p = Math.pow(10, Math.floor(Math.log(raw) / Math.LN10));
    const cand = [1, 2, 2.5, 5, 10].map((k) => k * p);
    let step = cand[0];
    cand.forEach((c) => { if (Math.abs(c - raw) < Math.abs(step - raw)) step = c; });
    if (integer) step = Math.max(1, Math.round(step));
    const out = [];
    for (let v = Math.ceil(lo / step - 1e-9) * step; v <= hi + step * 1e-6; v += step) {
      out.push(Math.abs(v) < step * 1e-6 ? 0 : Math.round(v * 1e6) / 1e6);
    }
    return out;
  }

  function render(data, styleIn) {
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    const W = Number(st.width), H = Number(st.height);
    const fam = family(st.font);
    const fs = Number(st.fontSize);
    const n = data.rows.length;
    const maxLab = data.rows.reduce((m, o) => Math.max(m, o.id.length), 4);

    const ml = Math.max(34, maxLab * fs * 0.62 + 10);
    const mt = st.showTitle2 ? 24 : 12;
    const mb = 64;
    const pColW = 84;
    const inner = Math.max(120, W - ml - pColW - 6);
    const ax1x = ml, ax1w = inner * 0.575;
    const ax2x = ml + inner * 0.640, ax2w = inner * 0.325;
    const ax1y = mt, ax2y = mt, plotH = Math.max(80, H - mt - mb);
    const rowH = plotH / n;

    const vMax = Math.max.apply(null, data.rows.map((o) => Math.max(o.m1, o.m2)));
    const x1Ticks = niceTicks(0, vMax * 1.02, 7, true);
    const x1Hi = Math.max(vMax, x1Ticks[x1Ticks.length - 1]) * 1.04 || 1;
    const map1 = (v) => ax1x + v / x1Hi * ax1w;

    const loRaw = Math.min.apply(null, data.rows.map((o) => o.lo));
    const hiRaw = Math.max.apply(null, data.rows.map((o) => o.hi));
    const x2Lo = Math.min(-1, Math.floor(loRaw) - 0.35);
    const x2Hi = Math.max(1, Math.ceil(hiRaw) + 0.35);
    const map2 = (v) => ax2x + (v - x2Lo) / (x2Hi - x2Lo) * ax2w;

    const rowY = (i) => ax1y + rowH * (i + 0.5);
    const p = [];

    p.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');

    /* 斑马纹：贯穿左面板、间隙与右面板 */
    if (st.showBand) {
      for (let i = 1; i < n; i += 2) {
        p.push('<rect x="' + r2(ax1x) + '" y="' + r2(ax1y + rowH * i) + '" width="'
          + r2(ax2x + ax2w - ax1x) + '" height="' + r2(rowH) + '" fill="' + st.band
          + '" shape-rendering="crispEdges"/>');
      }
    }

    /* 左：两组均值柱 */
    const bh = rowH * Number(st.barHeight);
    const gap = rowH * Number(st.barGap);
    data.rows.forEach((o, i) => {
      const y = rowY(i);
      p.push('<rect x="' + r2(ax1x) + '" y="' + r2(y - gap / 2 - bh) + '" width="'
        + r2(Math.max(0.4, map1(o.m1) - ax1x)) + '" height="' + r2(bh) + '" fill="' + st.colG1 + '"/>');
      p.push('<rect x="' + r2(ax1x) + '" y="' + r2(y + gap / 2) + '" width="'
        + r2(Math.max(0.4, map1(o.m2) - ax1x)) + '" height="' + r2(bh) + '" fill="' + st.colG2 + '"/>');
    });

    /* 左轴 */
    p.push('<line x1="' + r2(ax1x) + '" y1="' + r2(ax1y) + '" x2="' + r2(ax1x) + '" y2="'
      + r2(ax1y + plotH) + '" stroke="' + st.axisColor + '" stroke-width="' + st.axisWidth + '"/>');
    p.push('<line x1="' + r2(ax1x) + '" y1="' + r2(ax1y + plotH) + '" x2="' + r2(ax1x + ax1w)
      + '" y2="' + r2(ax1y + plotH) + '" stroke="' + st.axisColor + '" stroke-width="'
      + st.axisWidth + '"/>');
    x1Ticks.forEach((v) => {
      const x = r2(map1(v));
      p.push('<line x1="' + x + '" y1="' + r2(ax1y + plotH) + '" x2="' + x + '" y2="'
        + r2(ax1y + plotH + 3) + '" stroke="' + st.axisColor + '" stroke-width="' + st.axisWidth + '"/>');
      p.push('<text x="' + x + '" y="' + r2(ax1y + plotH + 12) + '" font-size="' + fs
        + '" font-family="' + fam + '" fill="#1A1A1A" text-anchor="middle">' + v + '</text>');
    });
    p.push('<text x="' + r2(ax1x + ax1w / 2) + '" y="' + r2(ax1y + plotH + 40)
      + '" font-size="' + st.xTitleSize + '" font-family="' + fam
      + '" fill="#1A1A1A" text-anchor="middle" font-weight="bold">' + esc(st.xTitle1) + '</text>');

    /* y 标签 */
    data.rows.forEach((o, i) => {
      p.push('<text x="' + r2(ax1x - 5) + '" y="' + r2(rowY(i) + fs * 0.36) + '" font-size="'
        + fs + '" font-family="' + fam + '" fill="#1A1A1A" text-anchor="end">'
        + esc(o.id) + '</text>');
    });

    /* 右：均值差 + 95% CI */
    p.push('<line x1="' + r2(map2(0)) + '" y1="' + r2(ax2y) + '" x2="' + r2(map2(0)) + '" y2="'
      + r2(ax2y + plotH) + '" stroke="#1A1A1A" stroke-width="0.8" stroke-dasharray="4.5 2.6"/>');
    data.rows.forEach((o, i) => {
      const y = rowY(i);
      const col = o.m2 > o.m1 ? st.colG2 : st.colG1;
      const xa = r2(map2(o.lo)), xb = r2(map2(o.hi)), xc = r2(map2(o.diff));
      const cap = rowH * Number(st.capH);
      p.push('<line x1="' + xa + '" y1="' + r2(y) + '" x2="' + xb + '" y2="' + r2(y)
        + '" stroke="' + st.axisColor + '" stroke-width="' + st.ciWidth + '"/>');
      p.push('<line x1="' + xa + '" y1="' + r2(y - cap) + '" x2="' + xa + '" y2="' + r2(y + cap)
        + '" stroke="' + st.axisColor + '" stroke-width="' + st.ciWidth + '"/>');
      p.push('<line x1="' + xb + '" y1="' + r2(y - cap) + '" x2="' + xb + '" y2="' + r2(y + cap)
        + '" stroke="' + st.axisColor + '" stroke-width="' + st.ciWidth + '"/>');
      p.push('<circle cx="' + xc + '" cy="' + r2(y) + '" r="' + st.dotSize + '" fill="' + col + '"/>');
      /* P 值文本列 */
      p.push('<text x="' + r2(ax2x + ax2w + 10) + '" y="' + r2(y + fs * 0.36) + '" font-size="'
        + fs + '" font-family="' + fam + '" fill="#1A1A1A" text-anchor="start">'
        + fmtP(o.p) + '</text>');
    });

    /* 右轴 */
    p.push('<line x1="' + r2(ax2x) + '" y1="' + r2(ax2y) + '" x2="' + r2(ax2x) + '" y2="'
      + r2(ax2y + plotH) + '" stroke="' + st.axisColor + '" stroke-width="' + st.axisWidth + '"/>');
    p.push('<line x1="' + r2(ax2x) + '" y1="' + r2(ax2y + plotH) + '" x2="' + r2(ax2x + ax2w)
      + '" y2="' + r2(ax2y + plotH) + '" stroke="' + st.axisColor + '" stroke-width="'
      + st.axisWidth + '"/>');
    niceTicks(x2Lo, x2Hi, 7, true).forEach((v) => {
      const x = r2(map2(v));
      p.push('<line x1="' + x + '" y1="' + r2(ax2y + plotH) + '" x2="' + x + '" y2="'
        + r2(ax2y + plotH + 3) + '" stroke="' + st.axisColor + '" stroke-width="' + st.axisWidth + '"/>');
      p.push('<text x="' + x + '" y="' + r2(ax2y + plotH + 12) + '" font-size="' + fs
        + '" font-family="' + fam + '" fill="#1A1A1A" text-anchor="middle">' + v + '</text>');
    });
    p.push('<text x="' + r2(ax2x + ax2w / 2) + '" y="' + r2(ax2y + plotH + 40)
      + '" font-size="' + st.xTitleSize + '" font-family="' + fam
      + '" fill="#1A1A1A" text-anchor="middle" font-weight="bold">' + esc(st.xTitle2) + '</text>');

    if (st.showTitle2) {
      p.push('<text x="' + r2(ax2x + ax2w / 2) + '" y="' + r2(ax2y - 9) + '" font-size="'
        + st.title2Size + '" font-family="' + fam + '" fill="#1A1A1A" text-anchor="middle"'
        + ' font-weight="bold">' + esc(st.title2) + '</text>');
    }
    p.push('<text x="' + r2(ax2x + ax2w + 56) + '" y="' + r2(ax2y + plotH / 2)
      + '" font-size="' + st.xTitleSize + '" font-family="' + fam + '" fill="#1A1A1A"'
      + ' text-anchor="middle" font-weight="bold" transform="rotate(90 '
      + r2(ax2x + ax2w + 56) + ' ' + r2(ax2y + plotH / 2) + ')">P-value</text>');

    /* 图例：左面板下方 */
    if (st.showLegend) {
      const ly = ax1y + plotH + 16 + Number(st.legendY) * 24;
      const sw = 11, sh = 8;
      [[data.g1, st.colG1], [data.g2, st.colG2]].forEach((kv, k) => {
        const x = ax1x + k * 26;
        p.push('<rect x="' + r2(x) + '" y="' + r2(ly) + '" width="' + sw + '" height="' + sh
          + '" fill="' + kv[1] + '"/>');
        p.push('<text x="' + r2(x + sw / 2) + '" y="' + r2(ly + sh + st.legendSize + 1)
          + '" font-size="' + st.legendSize + '" font-family="' + fam + '" fill="#1A1A1A"'
          + ' text-anchor="middle">' + esc(kv[0]) + '</text>');
      });
    }

    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + fam + '">' + p.join('') + '</svg>';
  }

  function toCsv(data) {
    const lines = ['物质,' + data.g1 + '均值,' + data.g2 + '均值,均值差(' + data.g1 + '-' + data.g2
      + '),CI下限,CI上限,P值,显著,展示'];
    data.all.forEach((o) => {
      const shown = data.rows.indexOf(o) >= 0;
      lines.push([o.id, o.m1.toPrecision(6), o.m2.toPrecision(6), o.diff.toPrecision(6),
        o.lo.toPrecision(6), o.hi.toPrecision(6), o.p.toPrecision(6),
        o.sig ? '是' : '否', shown ? '是' : '否'].join(','));
    });
    return lines.join('\n');
  }

  root.GDIFF = { TESTS, DEFAULT_STYLE, compute, render, toCsv, fmtP };
})(window);
