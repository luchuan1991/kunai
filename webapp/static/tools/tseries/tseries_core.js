/* 时间序列曲线图：宽表（首列时刻、首行样本）+ 分组表（样本 → 组）
 * 彩色曲线 = 各时刻均值；黑色填充带 = 均值 ± s.e.m；
 * P 值取最后一个时刻两组做差异检验（配对 Wilcoxon / 配对 t / MWU / Welch t）。
 * t 分布尾概率复用 corrheat_core.js 的 CH.ibeta，须先加载。
 */
(function (root) {
  'use strict';

  const DEFAULT_STYLE = {
    font: 'Arial', fontSize: 10, labelSize: 11,
    colors: ['#2D6FBE', '#EE8A2E'],
    width: 620, height: 560,
    lineWidth: 1.8, bandColor: '#000000', bandAlpha: 1, showBand: true,
    showP: true, pSize: 11.5,
    showGrid: false, showLegend: true, legendSize: 10, legendY: 0.62,
    title: '', titleSize: 13, titleColor: '#1A1A1A',
    xTitle: 'Time after ablation(min)', yTitle: 'Accumulation Score',
    axisColor: '#1A1A1A', yStep: 0, xStep: 0,
  };
  const TESTS = [
    { id: 't_test', name: 't_test', note: '比较两组均值，独立样本用 Welch 校正、配对样本用配对 t' },
    { id: 'wilcox_test', name: 'wilcox_test', note: '秩和检验：配对时为 Wilcoxon 符号秩，独立时为 Mann-Whitney U' },
  ];

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function family(f) { return (f || 'Arial') + ', "Microsoft YaHei", sans-serif'; }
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
  function hasCH() { return typeof CH !== 'undefined' && typeof CH.ibeta === 'function'; }
  /* t 分布双侧尾概率 */
  function tSF2(t, df) {
    if (!isFinite(t) || !isFinite(df) || df <= 0) return NaN;
    if (!hasCH()) return NaN;
    return CH.ibeta(df / 2, 0.5, df / (df + t * t));
  }
  function tCrit(df) {
    const z = 1.959963984540054;
    if (df > 120) return z;
    const q = 1 / df;
    return z + (z ** 3 + z) / 4 * q + (5 * z ** 5 + 16 * z ** 3 + 3 * z) / 96 * q * q;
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
  function tWelch(a, b) {
    const n1 = a.length, n2 = b.length;
    if (n1 < 2 || n2 < 2) return { stat: NaN, p: NaN };
    const v1 = sd(a) ** 2 / n1, v2 = sd(b) ** 2 / n2, se = Math.sqrt(v1 + v2);
    if (!(se > 0)) return { stat: NaN, p: NaN };
    const t = (mean(a) - mean(b)) / se;
    const df = (v1 + v2) ** 2 / (v1 ** 2 / (n1 - 1) + v2 ** 2 / (n2 - 1));
    return { stat: t, df, p: tSF2(t, df) };
  }
  function tPaired(a, b) {
    const n = Math.min(a.length, b.length), d = [];
    for (let i = 0; i < n; i++) d.push(a[i] - b[i]);
    if (d.length < 2) return { stat: NaN, p: NaN };
    const se = sd(d) / Math.sqrt(d.length);
    if (!(se > 0)) return { stat: NaN, p: NaN };
    const t = mean(d) / se;
    return { stat: t, df: d.length - 1, p: tSF2(t, d.length - 1) };
  }
  /* Wilcoxon 符号秩：无结时用精确分布（DP 卷积），有结时退正态近似 */
  function wilcoxPaired(a, b) {
    const n = Math.min(a.length, b.length), d = [];
    for (let i = 0; i < n; i++) { const v = a[i] - b[i]; if (v !== 0) d.push(v); }
    if (!d.length) return { stat: NaN, p: 1 };
    const abs = d.map(Math.abs), r = rankAvg(abs);
    const cnt = {};
    abs.forEach((v) => { cnt[v] = (cnt[v] || 0) + 1; });
    const tie = Object.keys(cnt).some((k) => cnt[k] > 1);
    let W = 0;
    d.forEach((v, i) => { if (v > 0) W += r[i]; });
    const sum = d.length * (d.length + 1) / 2;

    if (!tie && d.length <= 60) {
      /* ways[s] = 用秩 1..n 凑出和 s 的组合数 */
      let ways = [1];
      for (let k = 1; k <= d.length; k++) {
        const nx = new Array(ways.length + k).fill(0);
        for (let s = 0; s < ways.length; s++) {
          if (!ways[s]) continue;
          nx[s] += ways[s];
          nx[s + k] += ways[s];
        }
        ways = nx;
      }
      const tot = Math.pow(2, d.length);
      let lo = 0, hi = 0;
      for (let s = 0; s <= sum; s++) {
        if (s <= W) lo += ways[s];
        if (s >= W) hi += ways[s];
      }
      return { stat: Math.min(W, sum - W), p: Math.min(1, 2 * Math.min(lo, hi) / tot) };
    }
    let tc = 0;
    Object.keys(cnt).forEach((k) => { const t = cnt[k]; tc += t ** 3 - t; });
    const m = d.length * (d.length + 1) / 4;
    const varW = d.length * (d.length + 1) * (2 * d.length + 1) / 24 - tc / 48;
    if (!(varW > 0) || !hasCH()) return { stat: Math.min(W, sum - W), p: NaN };
    const z = Math.max(0, Math.abs(W - m) - 0.5) / Math.sqrt(varW);
    return { stat: Math.min(W, sum - W), p: Math.min(1, 2 * CH.normSF(z)) };
  }
  /* Mann-Whitney U：无结时用 DP 精确分布，有结时退正态近似 */
  function wilcoxIndep(a, b) {
    const n1 = a.length, n2 = b.length, N = n1 + n2;
    if (!n1 || !n2) return { stat: NaN, p: NaN };
    const all = a.concat(b), r = rankAvg(all);
    let S = 0;
    for (let i = 0; i < n1; i++) S += r[i];
    const U = S - n1 * (n1 + 1) / 2;
    const counts = {};
    all.forEach((v) => { counts[v] = (counts[v] || 0) + 1; });
    const tie = Object.keys(counts).some((k) => counts[k] > 1);

    if (!tie && N <= 60) {
      const R = rankAvg(all);
      const ints = R.map((v) => Math.round(v));
      const maxS = ints.reduce((s, v) => s + v, 0);
      let dp = [];
      for (let i = 0; i <= n1; i++) dp.push(new Array(maxS + 1).fill(0));
      dp[0][0] = 1;
      ints.forEach((v) => {
        for (let k = n1; k >= 1; k--) {
          for (let s = maxS; s >= v; s--) {
            if (dp[k - 1][s - v]) dp[k][s] += dp[k - 1][s - v];
          }
        }
      });
      let cum = 0;
      for (let s = 0; s <= Math.round(S); s++) cum += dp[n1][s] || 0;
      const totC = dp[n1].reduce((x, y) => x + y, 0);
      const pLo = cum / totC;
      const p = Math.min(1, 2 * Math.min(pLo, 1 - pLo + (dp[n1][Math.round(S)] || 0) / totC));
      return { stat: U, p };
    }
    let tc = 0;
    Object.keys(counts).forEach((k) => { const t = counts[k]; tc += t ** 3 - t; });
    const varU = n1 * n2 / 12 * ((N + 1) - tc / (N * (N - 1)));
    if (!(varU > 0) || !hasCH()) return { stat: U, p: NaN };
    const z = Math.max(0, Math.abs(U - n1 * n2 / 2) - 0.5) / Math.sqrt(varU);
    return { stat: U, p: Math.min(1, 2 * CH.normSF(z)) };
  }
  function doTest(a, b, method, paired) {
    if (method === 'wilcox_test') return paired ? wilcoxPaired(a, b) : wilcoxIndep(a, b);
    return paired ? tPaired(a, b) : tWelch(a, b);
  }

  function fmtP(p) {
    if (!isFinite(p)) return 'NA';
    if (p >= 1e-4) return p.toFixed(4);
    const s = p.toExponential(1);
    return s.replace('e', 'e');
  }

  /* 宽表：首行样本名、首列时刻；若首行首格是数字则视为无表头 */
  function parseWide(rows) {
    if (!rows || rows.length < 3) throw new Error('数据至少要有表头和两行时刻');
    const h = (rows[0] || []).map((x) => String(x == null ? '' : x).trim());
    const headless = isFinite(Number(h[0])) && h[0] !== '';
    const start = headless ? 0 : 1;
    const samples = headless ? [] : h.slice(1);
    const times = [], cols = [];
    for (let i = start; i < rows.length; i++) {
      const r = rows[i] || [];
      const t = num(r[0]);
      if (!isFinite(t)) continue;
      times.push(t);
      cols.push(r.slice(1).map(num));
    }
    if (times.length < 2) throw new Error('时刻点少于 2 个');
    const nS = cols[0].length;
    if (headless) { for (let j = 0; j < nS; j++) samples.push('S' + (j + 1)); }
    return { times, samples: samples.slice(0, nS), mat: cols };
  }
  /* 分组表：样本 → 组；只保留宽表里存在的样本，重复样本取首次 */
  function parseGroup(rows, samples) {
    const map = {}, order = [];
    (rows || []).forEach((r) => {
      const s = String((r || [])[0] == null ? '' : r[0]).trim();
      const g = String((r || [])[1] == null ? '' : r[1]).trim();
      if (!s || !g) return;
      if (samples.indexOf(s) < 0) return;          // 表头行、无关行自动跳过
      if (map[s]) return;
      map[s] = g;
      if (order.indexOf(g) < 0) order.push(g);
    });
    if (order.length < 2) throw new Error('分组表里找不到两组（组名要和宽表的样本名对得上）');
    if (order.length > 2) order.length = 2;
    const idx = order.map(() => []);
    samples.forEach((s, j) => {
      const g = map[s];
      const gi = order.indexOf(g);
      if (gi >= 0) idx[gi].push(j);
    });
    if (idx[0].length < 2 || idx[1].length < 2) throw new Error('每组至少要 2 个样本');
    return { order, idx };
  }

  function compute(rowsData, rowsGroup, opt) {
    opt = opt || {};
    const method = opt.test === 't_test' ? 't_test' : 'wilcox_test';
    const paired = !!opt.paired;
    const errKind = ['sem', 'sd', 'ci95'].indexOf(opt.err) >= 0 ? opt.err : 'sem';
    const w = parseWide(rowsData);
    const { order, idx } = parseGroup(rowsGroup, w.samples);
    const nt = w.times.length;

    const means = [], errs = [], ns = [];
    order.forEach((g, gi) => {
      const m = [], e = [];
      for (let i = 0; i < nt; i++) {
        const v = idx[gi].map((j) => w.mat[i][j]).filter((x) => isFinite(x));
        if (!v.length) { m.push(NaN); e.push(0); continue; }
        m.push(mean(v));
        const s = sd(v), n = v.length;
        e.push(errKind === 'sd' ? s : errKind === 'ci95'
          ? tCrit(n - 1) * s / Math.sqrt(n) : s / Math.sqrt(n));
      }
      means.push(m); errs.push(e); ns.push(idx[gi].length);
    });

    const ti = nt - 1;
    let a = idx[0].map((j) => w.mat[ti][j]);
    let b = idx[1].map((j) => w.mat[ti][j]);
    if (paired) { const n = Math.min(a.length, b.length); a = a.slice(0, n); b = b.slice(0, n); }
    const tr = doTest(a, b, method, paired);

    let lo = Infinity, hi = -Infinity;
    means.forEach((row, gi) => row.forEach((mv, j) => {
      if (!isFinite(mv)) return;
      lo = Math.min(lo, mv - errs[gi][j]);
      hi = Math.max(hi, mv + errs[gi][j]);
    }));
    const yStep = niceStep(lo, hi, 6);
    const xStep = niceStep(w.times[0], w.times[nt - 1], 6);
    return {
      times: w.times, groups: order, idx, means, errs, ns, mat: w.mat,
      method, paired, err: errKind, ti,
      p: tr.p, stat: tr.stat, testTime: w.times[ti],
      nPair: a.length,
      yLo: Math.floor(lo / yStep) * yStep, yHi: Math.ceil(hi / yStep) * yStep,
      lo, hi, yStep, xStep, nSamples: w.samples.length, nt,
    };
  }

  function niceStep(lo, hi, want) {
    const span = (hi - lo) || 1;
    const raw = span / (want || 6);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const cands = [1, 2, 2.5, 3, 5, 10].map((m) => m * mag);
    for (let i = 0; i < cands.length; i++) if (cands[i] >= raw) return cands[i];
    return cands[cands.length - 1];
  }

  function render(data, styleIn) {
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    if (!data || !data.times || !data.times.length) {
      return '<svg xmlns="http://www.w3.org/2000/svg" width="240" height="60">'
        + '<text x="10" y="34" font-size="12">无数据</text></svg>';
    }
    const W = Math.max(420, Number(st.width) || 620), H = Math.max(340, Number(st.height) || 560);
    const titleH = st.title ? Number(st.titleSize) + 14 : 0;
    const ml = Math.max(52, Number(st.labelSize) * 4.8);
    const mr = st.showLegend ? 74 : 26;
    const top = titleH + 16;
    const bottom = 26 + (st.xTitle ? 20 : 0);
    const plotW = Math.max(150, W - ml - mr), plotH = Math.max(150, H - top - bottom);

    const t0 = data.times[0], t1 = data.times[data.times.length - 1];
    const mapX = (t) => ml + (t - t0) / ((t1 - t0) || 1) * plotW;
    const mapY = (v) => top + plotH - (v - data.yLo) / ((data.yHi - data.yLo) || 1) * plotH;

    const p = [];
    p.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(family(st.font)) + '">');
    p.push('<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');
    if (st.title) {
      p.push('<text x="' + r2(W / 2) + '" y="' + r2(titleH) + '" font-size="' + st.titleSize
        + '" font-weight="600" fill="' + esc(st.titleColor) + '" text-anchor="middle">'
        + esc(st.title) + '</text>');
    }

    /* y 刻度 */
    const yStep = Number(st.yStep) > 0 ? Number(st.yStep) : data.yStep;
    for (let v = data.yLo; v <= data.yHi + 1e-9; v += yStep) {
      const y = r2(mapY(v));
      if (st.showGrid) {
        p.push('<line x1="' + ml + '" y1="' + y + '" x2="' + r2(ml + plotW) + '" y2="' + y
          + '" stroke="#EEEEEE" stroke-width="0.8"/>');
      }
      p.push('<line x1="' + r2(ml - 3.2) + '" y1="' + y + '" x2="' + ml + '" y2="' + y
        + '" stroke="' + esc(st.axisColor) + '" stroke-width="0.9"/>');
      p.push('<text x="' + r2(ml - 6.5) + '" y="' + r2(y + st.fontSize * 0.34)
        + '" font-size="' + st.fontSize + '" fill="#1A1A1A" text-anchor="end">'
        + esc(String(Math.round(v * 1e6) / 1e6)) + '</text>');
    }
    /* x 刻度 */
    const xStep = Number(st.xStep) > 0 ? Number(st.xStep) : data.xStep;
    const xStart = Math.ceil(t0 / xStep) * xStep;
    for (let v = xStart; v <= t1 + 1e-9; v += xStep) {
      const x = r2(mapX(v));
      p.push('<line x1="' + x + '" y1="' + r2(top + plotH) + '" x2="' + x + '" y2="'
        + r2(top + plotH + 3.2) + '" stroke="' + esc(st.axisColor) + '" stroke-width="0.9"/>');
      p.push('<text x="' + x + '" y="' + r2(top + plotH + st.fontSize + 9.5)
        + '" font-size="' + st.fontSize + '" fill="#1A1A1A" text-anchor="middle">'
        + esc(String(Math.round(v * 1e6) / 1e6)) + '</text>');
    }
    /* 轴线：只留左 + 下 */
    p.push('<line x1="' + ml + '" y1="' + r2(top + plotH) + '" x2="' + r2(ml + plotW)
      + '" y2="' + r2(top + plotH) + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');
    p.push('<line x1="' + ml + '" y1="' + top + '" x2="' + ml + '" y2="' + r2(top + plotH)
      + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');

    /* 误差带（黑色填充）：先带后线，彩色均值线压在上面 */
    if (st.showBand) {
      data.groups.forEach((g, gi) => {
        const up = [], dn = [];
        data.times.forEach((t, j) => {
          const mv = data.means[gi][j];
          if (!isFinite(mv)) return;
          up.push(r2(mapX(t)) + ' ' + r2(mapY(mv + data.errs[gi][j])));
          dn.unshift(r2(mapX(t)) + ' ' + r2(mapY(mv - data.errs[gi][j])));
        });
        if (!up.length) return;
        p.push('<path d="M' + up.join(' L') + ' L' + dn.join(' L') + ' Z" fill="'
          + esc(st.bandColor) + '" fill-opacity="' + (Number(st.bandAlpha) || 1)
          + '" stroke="none"/>');
      });
    }
    data.groups.forEach((g, gi) => {
      const color = st.colors[gi % st.colors.length];
      const pts = [];
      data.times.forEach((t, j) => {
        const mv = data.means[gi][j];
        if (isFinite(mv)) pts.push(r2(mapX(t)) + ' ' + r2(mapY(mv)));
      });
      if (!pts.length) return;
      p.push('<path d="M' + pts.join(' L') + '" fill="none" stroke="' + esc(color)
        + '" stroke-width="' + st.lineWidth + '" stroke-linejoin="round" stroke-linecap="round"/>');
    });

    /* P 值 */
    if (st.showP && isFinite(data.p)) {
      const cx = r2(ml + plotW * 0.575), cy = r2(mapY(data.yLo) - plotH * 0.085);
      p.push('<text x="' + cx + '" y="' + cy + '" font-size="' + st.pSize
        + '" fill="#1A1A1A" text-anchor="middle"><tspan font-style="italic">P</tspan>'
        + '<tspan> = ' + esc(fmtP(data.p)) + '</tspan></text>');
    }

    /* 轴标题 */
    if (st.xTitle) {
      p.push('<text x="' + r2(ml + plotW / 2) + '" y="' + (H - 8) + '" font-size="'
        + st.labelSize + '" fill="#1A1A1A" text-anchor="middle">' + esc(st.xTitle) + '</text>');
    }
    if (st.yTitle) {
      const ty = r2(top + plotH / 2), tx = r2(ml - st.labelSize * 2.7);
      p.push('<text x="' + tx + '" y="' + ty + '" font-size="' + st.labelSize
        + '" fill="#1A1A1A" text-anchor="middle" transform="rotate(-90 ' + tx + ' ' + ty
        + ')">' + esc(st.yTitle) + '</text>');
    }

    /* 图例：右侧竖排，线段色块 + 组名 */
    if (st.showLegend) {
      const lx = ml + plotW + 10, ly = top + plotH * Number(st.legendY);
      data.groups.forEach((g, gi) => {
        const y = ly + gi * (st.legendSize * 1.9), color = st.colors[gi % st.colors.length];
        p.push('<line x1="' + r2(lx) + '" y1="' + r2(y) + '" x2="' + r2(lx + 16) + '" y2="'
          + r2(y) + '" stroke="' + esc(color) + '" stroke-width="' + st.lineWidth + '"/>');
        p.push('<text x="' + r2(lx + 20) + '" y="' + r2(y + st.legendSize * 0.35)
          + '" font-size="' + st.legendSize + '" fill="#1A1A1A">' + esc(g) + '</text>');
      });
    }
    p.push('</svg>');
    return p.join('');
  }

  function toCsv(data) {
    if (!data) return '';
    const g1 = data.groups[0], g2 = data.groups[1];
    const head = ['# test=' + data.method + ' paired=' + data.paired + ' err=' + data.err
      + ' testTime=' + data.testTime + ' stat=' + (isFinite(data.stat) ? data.stat.toFixed(6) : 'NA')
      + ' P=' + (isFinite(data.p) ? data.p.toExponential(6) : 'NA')];
    head.push(['time', g1 + '_mean', g1 + '_' + data.err, g2 + '_mean', g2 + '_' + data.err].join(','));
    data.times.forEach((t, j) => {
      head.push([t,
        data.means[0][j].toFixed(4), data.errs[0][j].toFixed(4),
        data.means[1][j].toFixed(4), data.errs[1][j].toFixed(4)].join(','));
    });
    return head.join('\n');
  }

  root.TSERIES = { TESTS, DEFAULT_STYLE, compute, render, toCsv, fmtP, parseWide, parseGroup };
})(window);
