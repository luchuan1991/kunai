/* 矩阵星标柱状图
 * 宽表（首列分组、其余每列一个物质）→ 多面板误差柱状图 + 两两比较星号。
 * 依赖 corrheat_core.js 的 CH.ibeta / CH.normSF（t 分布与正态上尾）。
 * 脚本顺序：corrheat_core → matrixstar_core。
 */
(function (root) {
  'use strict';

  const COMPARES = [
    { id: 'pairwise', name: '两两比较', note: '所有分组两两配对，共 k(k−1)/2 次检验；括号由内向外按跨度分层。' },
    { id: 'control', name: '对照组比较', note: '以第一个出现的分组为对照组，其余各组分别与之比较（k−1 次检验）。' },
  ];
  const TESTS = [
    { id: 't_test', name: 't_test', note: '合并方差双样本 t 检验（df = n1+n2−2），要求近似正态、方差齐性。' },
    { id: 'wilcox_test', name: 'wilcox_test', note: 'Mann-Whitney U 秩和检验，非参数；p 用正态近似 + ties 校正。' },
  ];
  const ERRS = [
    { id: 'sd', name: '标准差', note: 'SD，反映观测离散程度，图注写 mean ± SD。' },
    { id: 'se', name: '标准误', note: 'SEM = SD/√n，反映均值抽样误差。' },
    { id: 'ci', name: '置信度', note: '95% CI 半宽 = t(0.975, n−1)·SD/√n。' },
  ];

  const DEFAULT_STYLE = {
    font: 'Arial', fontSize: 8, labelSize: 8,
    colors: ['#D3D3D3', '#9DB2CE', '#6E9C93', '#E8A87C', '#B7A6C9'],
    width: 760, height: 620, cols: 3,
    barWidth: 0.72, showBand: true, showErr: true,
    showBrackets: true, starSize: 7.5, levelStep: 1.5,
    title: '', titleSize: 13, titleColor: '#1c2230',
    axisColor: '#333333', grid: false,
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
    if (!s || s === '-' || s.toLowerCase() === 'na' || s === 'NA') return NaN;
    const x = Number(s);
    return isFinite(x) ? x : NaN;
  }

  function mean(a) { return a.reduce((s, v) => s + v, 0) / a.length; }
  function sd(a) {
    if (a.length < 2) return 0;
    const m = mean(a);
    return Math.sqrt(a.reduce((s, v) => s + (v - m) * (v - m), 0) / (a.length - 1));
  }
  function tSF(t, df) {
    if (!(df > 0)) return 1;
    if (typeof CH !== 'undefined' && typeof CH.ibeta === 'function') {
      return CH.ibeta(df / 2, 0.5, df / (df + t * t));
    }
    return 1;
  }
  /* 逆 t 分位数（0.975）用 Cornish-Fisher 展开，n≥3 误差 <0.5% */
  function tInv975(df) {
    const z = 1.959963985;
    const g1 = (z * z * z + z) / 4;
    const g2 = (5 * Math.pow(z, 5) + 16 * z * z * z + 3 * z) / 96;
    const g3 = (3 * Math.pow(z, 7) + 19 * Math.pow(z, 5) + 17 * z * z * z - 15 * z) / 384;
    return z + g1 / df + g2 / (df * df) + g3 / Math.pow(df, 3);
  }
  function errOf(a, kind) {
    const s = sd(a), n = a.length;
    if (kind === 'se') return s / Math.sqrt(n);
    if (kind === 'ci') return tInv975(n - 1) * s / Math.sqrt(n);
    return s;
  }
  function mannWhitneyP(a, b) {
    const all = a.concat(b);
    const idx = all.map((v, i) => i).sort((i, j) => all[i] - all[j]);
    const r = new Array(all.length);
    let i = 0;
    while (i < idx.length) {
      let j = i;
      while (j + 1 < idx.length && all[idx[j + 1]] === all[idx[i]]) j++;
      for (let k = i; k <= j; k++) r[idx[k]] = (i + j) / 2 + 1;
      i = j + 1;
    }
    let R1 = 0;
    for (let k = 0; k < a.length; k++) R1 += r[k];
    const U = R1 - a.length * (a.length + 1) / 2;
    const n1 = a.length, n2 = b.length, N = n1 + n2;
    const counts = {};
    all.forEach((v) => { counts[v] = (counts[v] || 0) + 1; });
    let tie = 0;
    Object.keys(counts).forEach((k) => { const t = counts[k]; tie += t * t * t - t; });
    const varU = n1 * n2 / 12 * ((N + 1) - tie / (N * (N - 1)));
    if (!(varU > 0) || typeof CH === 'undefined') return 1;
    const z = Math.abs(U - n1 * n2 / 2) - 0.5;
    return Math.min(1, 2 * CH.normSF(Math.max(0, z) / Math.sqrt(varU)));
  }
  function starOf(p) {
    if (!(p >= 0)) return 'ns';
    if (p < 0.001) return '***';
    if (p < 0.01) return '**';
    if (p < 0.05) return '*';
    return 'ns';
  }
  function pOf(a, b, test) {
    if (a.length < 2 || b.length < 2) return NaN;
    if (test === 'wilcox_test') return mannWhitneyP(a, b);
    const m1 = mean(a), m2 = mean(b);
    const v1 = sd(a) ** 2, v2 = sd(b) ** 2;
    const n1 = a.length, n2 = b.length;
    const sp2 = ((n1 - 1) * v1 + (n2 - 1) * v2) / (n1 + n2 - 2);
    const se = Math.sqrt(sp2 * (1 / n1 + 1 / n2));
    if (!(se > 0)) return m1 === m2 ? 1 : 0;
    return tSF(Math.abs(m1 - m2) / se, n1 + n2 - 2);
  }

  function compute(rows, opt) {
    const o = opt || {};
    const compare = o.compare || 'pairwise';
    const test = o.test || 't_test';
    const err = o.err || 'sd';
    if (!rows || rows.length < 3) throw new Error('至少表头和两行数据');
    const head = rows[0] || [];
    const vars = head.slice(1).map((h, i) => (h == null || h === '' ? 'V' + (i + 1) : String(h)));
    if (!vars.length) throw new Error('除首列外至少需要一列物质');
    const order = [];
    const bucket = {};
    rows.slice(1).forEach((r) => {
      if (!r || !r.length) return;
      const g = r[0] == null ? '' : String(r[0]).trim();
      if (!g) return;
      if (!bucket[g]) { bucket[g] = vars.map(() => []); order.push(g); }
      for (let v = 0; v < vars.length; v++) {
        const x = num(r[v + 1]);
        if (isFinite(x)) bucket[g][v].push(x);
      }
    });
    const groups = order.filter((g) => bucket[g].some((a) => a.length));
    if (groups.length < 2) throw new Error('至少需要两个分组，且每组至少一个数值');
    const values = groups.map((g) => bucket[g].map((a) => a.slice()));
    groups.forEach((g, gi) => {
      if (values[gi].some((a) => a.length < 2)) {
        throw new Error('分组 ' + g + ' 在某个物质上只有 1 个观测，无法做检验');
      }
    });

    /* 每个物质：均值、误差、两两比较 */
    const stats = vars.map((v, vi) => {
      const means = values.map((rv) => mean(rv[vi]));
      const errs = values.map((rv) => errOf(rv[vi], err));
      const pairs = [];
      if (compare === 'control') {
        for (let j = 1; j < groups.length; j++) pairs.push([0, j]);
      } else {
        for (let i = 0; i < groups.length; i++) {
          for (let j = i + 1; j < groups.length; j++) pairs.push([i, j]);
        }
        pairs.sort((a, b) => (a[1] - a[0]) - (b[1] - b[0]) || a[0] - b[0]);
      }
      const levels = pairLevels(pairs, compare);
      const tests = pairs.map((ij, k) => {
        const p = pOf(values[ij[0]][vi], values[ij[1]][vi], test);
        return { var: v, i: ij[0], j: ij[1], gi: groups[ij[0]], gj: groups[ij[1]],
          p, star: starOf(p), level: levels[k] };
      });
      return { name: v, means, errs, tests, levels: levels.length ? Math.max.apply(null, levels) : -1 };
    });

    return { groups, vars, values, stats, err, test, compare };
  }

  /* 跨度优先分层：跨度小的在下，同跨度自左而右各占一层 */
  function pairLevels(pairs, compare) {
    if (compare === 'control') return pairs.map((_, k) => k);
    const levels = pairs.map(() => 0);
    let base = 0, k = 0;
    while (k < pairs.length) {
      const span = pairs[k][1] - pairs[k][0];
      let e = k;
      while (e < pairs.length && pairs[e][1] - pairs[e][0] === span) { levels[e] = base + (e - k); e++; }
      base += e - k;
      k = e;
    }
    return levels;
  }

  function niceTicks(max, want) {
    if (!(max > 0)) return [0, 1];
    const raw = max / (want || 5);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const norm = raw / mag;
    const step = (norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 2.5 ? 2.5 : norm <= 5 ? 5 : 10) * mag;
    const out = [];
    for (let v = 0; v <= max + step * 0.001; v += step) out.push(r2(v));
    return out;
  }

  function render(data, styleIn) {
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    if (!data || !data.vars.length) {
      return '<svg xmlns="http://www.w3.org/2000/svg" width="240" height="60"><text x="10" y="34" font-size="12">无数据</text></svg>';
    }
    const W = Math.max(520, Number(st.width) || 860);
    const H = Math.max(360, Number(st.height) || 620);
    const cols = Math.max(1, Math.min(6, Number(st.cols) || 3));
    const k = data.stats.length;
    const rowsN = Math.ceil(k / cols);
    const titleH = st.title ? Number(st.titleSize) + 12 : 0;
    const gapX = 26, gapY = 42;
    const ml = 40, mr = 14, mt = titleH + 16, mb = 34;
    const panelW = (W - ml - mr - gapX * (cols - 1)) / cols;
    const panelH = (H - mt - mb - gapY * (rowsN - 1)) / rowsN;
    const nG = data.groups.length;
    const bw = panelW / (nG + 0.6) * Number(st.barWidth);
    const p = [];
    p.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(family(st.font)) + '">');
    p.push('<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');
    if (st.title) {
      p.push('<text x="' + r2(W / 2) + '" y="' + r2(titleH) + '" font-size="' + st.titleSize
        + '" font-weight="600" fill="' + esc(st.titleColor) + '" text-anchor="middle">' + esc(st.title) + '</text>');
    }

    data.stats.forEach((s, si) => {
      const c = si % cols, rI = Math.floor(si / cols);
      const ox = ml + c * (panelW + gapX);
      const oy = mt + rI * (panelH + gapY);
      const labelH = 12;
      const plotTop = oy + labelH + 6;
      const plotBot = oy + panelH - 26;
      const plotH = Math.max(40, plotBot - plotTop);

      const top = Math.max.apply(null, s.means.map((m, i) => m + (st.showErr ? s.errs[i] : 0)));
      const lv = st.showBrackets ? s.levels + 1 : 1;
      /* 括号区按像素占位：星号字号决定层高，避免不同量级数据把括号压扁 */
      const starPx = Number(st.starSize);
      let brSpace = st.showBrackets ? lv * starPx * Number(st.levelStep) : 0;
      brSpace = Math.min(brSpace, Math.max(0, plotH * 0.46));
      const dataTop = plotTop + 4 + brSpace;
      const dataH = Math.max(24, plotBot - dataTop);
      const yOf = (v) => plotBot - Math.max(0, v) / (top || 1) * dataH;
      const slot = panelW / nG;
      const cx = (i) => ox + slot * (i + 0.5);
      const base = r2(yOf(0));

      /* 面板标题 */
      p.push('<text x="' + r2(ox + panelW / 2) + '" y="' + r2(oy + 10) + '" font-size="'
        + (st.labelSize + 1) + '" font-weight="700" fill="' + esc(st.titleColor)
        + '" text-anchor="middle">' + esc(s.name) + '</text>');

      /* 网格与 y 刻度 */
      const ticks = niceTicks(top, 4);
      if (st.grid) {
        ticks.forEach((t) => {
          const y = r2(yOf(t));
          p.push('<line x1="' + r2(ox) + '" y1="' + y + '" x2="' + r2(ox + panelW)
            + '" y2="' + y + '" stroke="#F1F2F5" stroke-width="0.8"/>');
        });
      }
      ticks.forEach((t) => {
        if (t > top * 0.999) return;
        p.push('<text x="' + r2(ox - 6) + '" y="' + r2(yOf(t) + st.fontSize * 0.35)
          + '" font-size="' + st.fontSize + '" fill="#333333" text-anchor="end">' + t + '</text>');
      });

      /* 柱 + 误差棒 + 底部色带 */
      for (let i = 0; i < nG; i++) {
        const col = st.colors[i % st.colors.length];
        const x = cx(i), y = yOf(s.means[i]);
        p.push('<rect x="' + r2(x - bw / 2) + '" y="' + r2(y) + '" width="' + r2(bw)
          + '" height="' + r2(Math.max(0, base - y)) + '" fill="' + esc(col)
          + '" stroke="' + esc(st.axisColor) + '" stroke-width="0.7"/>');
        if (st.showErr && s.errs[i] > 0) {
          const yTop = yOf(s.means[i] + s.errs[i]);
          p.push('<line x1="' + r2(x) + '" y1="' + r2(y) + '" x2="' + r2(x) + '" y2="' + r2(yTop)
            + '" stroke="' + esc(st.axisColor) + '" stroke-width="0.8"/>');
          p.push('<line x1="' + r2(x - 3.2) + '" y1="' + r2(yTop) + '" x2="' + r2(x + 3.2)
            + '" y2="' + r2(yTop) + '" stroke="' + esc(st.axisColor) + '" stroke-width="0.8"/>');
        }
        if (st.showBand) {
          p.push('<rect x="' + r2(x - bw / 2) + '" y="' + base + '" width="' + r2(bw)
            + '" height="4" fill="' + esc(col) + '" stroke="' + esc(st.axisColor) + '" stroke-width="0.5"/>');
        }
      }
      /* 坐标轴 */
      p.push('<line x1="' + r2(ox) + '" y1="' + base + '" x2="' + r2(ox + panelW) + '" y2="' + base
        + '" stroke="' + esc(st.axisColor) + '" stroke-width="0.9"/>');
      p.push('<line x1="' + r2(ox) + '" y1="' + r2(plotTop) + '" x2="' + r2(ox) + '" y2="' + base
        + '" stroke="' + esc(st.axisColor) + '" stroke-width="0.9"/>');

      /* 括号 + 星号 */
      if (st.showBrackets && lv > 0) {
        const layerPx = brSpace / lv;
        const h = Math.min(5, layerPx * 0.45);
        s.tests.forEach((t) => {
          const yy = dataTop - 3 - t.level * layerPx;
          const x1 = r2(cx(t.i)), x2 = r2(cx(t.j));
          p.push('<path d="M' + x1 + ' ' + r2(yy + h) + 'V' + r2(yy) + 'H' + x2 + 'V' + r2(yy + h)
            + '" fill="none" stroke="#4A4A4A" stroke-width="0.7"/>');
          p.push('<text x="' + r2((cx(t.i) + cx(t.j)) / 2) + '" y="' + r2(yy - 1.5)
            + '" font-size="' + starPx + '" fill="#1A1A1A" text-anchor="middle">'
            + esc(t.star) + '</text>');
        });
      }

      /* x 轴分组标签（45° 旋转，右对齐） */
      for (let i = 0; i < nG; i++) {
        const x = cx(i), y = base + 8;
        p.push('<text x="' + r2(x) + '" y="' + r2(y) + '" font-size="' + st.labelSize
          + '" fill="#333333" text-anchor="end" transform="rotate(-45 ' + r2(x) + ' ' + r2(y) + ')">'
          + esc(data.groups[i]) + '</text>');
      }
    });
    p.push('</svg>');
    return p.join('');
  }

  function toCsv(data) {
    const lines = ['物质,组1,组2,比较,P值,显著性'];
    data.stats.forEach((s) => {
      s.tests.forEach((t) => {
        lines.push([s.name, t.gi, t.gj, t.gi + ' vs ' + t.gj,
          t.p.toPrecision(6), t.star].join(','));
      });
    });
    return lines.join('\n');
  }

  root.MSTAR = { COMPARES, TESTS, ERRS, DEFAULT_STYLE, compute, render, toCsv, starOf };
})(typeof window !== 'undefined' ? window : globalThis);
