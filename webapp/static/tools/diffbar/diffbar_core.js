/* 差异柱状图：组 × 指标的柱状图 + 误差棒 + 组间差异括号
 *
 * 差异检验：第一组分别与其余组比较；t-test 用合并方差双样本 t 检验，
 * Wilcoxon 用 Mann-Whitney U 正态近似（ties 与连续性校正）。
 * p 值复用 corrheat_core.js 的 CH.ibeta / CH.normSF，须先加载。
 */
(function (root) {
  'use strict';

  const TESTS = [
    { id: 't_test', name: 't_test', note: '合并方差双样本 t 检验，要求近似正态、方差齐性。' },
    { id: 'wilcoxon', name: 'wilcox_test', note: 'Mann-Whitney U 秩和检验，非参数、对离群值稳健；p 用正态近似。' },
  ];
  const ERRORS = [{ id: 'sd', name: '标准差' }, { id: 'sem', name: '标准误差' }];

  const DEFAULT_STYLE = {
    font: 'Arial', fontSize: 9,
    colors: ['#405D6B', '#E46C4B', '#F5A745', '#A8D8D8', '#7B1FA2', '#4CAF50'],
    width: 820, height: 520,
    barWidth: 0.8, capSize: 3, lineWidth: 0.9,
    showBrackets: true, bracketSize: 8, bracketStep: 0.038,
    title: '', titleSize: 13, titleColor: '#1c2230',
    xTitle: '', yTitle: 'Relative protein density',
    labelSize: 9, axisColor: '#333333',
    showLegend: true, legendSize: 9,
  };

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

  function tTest(a, b) {
    const n1 = a.length, n2 = b.length;
    if (n1 < 2 || n2 < 2) return { stat: NaN, p: NaN };
    const s2 = ((n1 - 1) * sd(a) ** 2 + (n2 - 1) * sd(b) ** 2) / (n1 + n2 - 2);
    const se = Math.sqrt(s2 * (1 / n1 + 1 / n2));
    if (!(se > 0)) return { stat: NaN, p: NaN };
    const t = (mean(a) - mean(b)) / se;
    const df = n1 + n2 - 2;
    if (typeof CH === 'undefined' || typeof CH.ibeta !== 'function') return { stat: t, p: NaN };
    return { stat: t, p: CH.ibeta(df / 2, 0.5, df / (df + t * t)) };
  }
  function wilcox(a, b) {
    const n1 = a.length, n2 = b.length;
    const all = a.concat(b);
    const r = rankAvg(all);
    let R1 = 0;
    for (let i = 0; i < n1; i++) R1 += r[i];
    const U = R1 - n1 * (n1 + 1) / 2;
    const counts = {};
    all.forEach((v) => { counts[v] = (counts[v] || 0) + 1; });
    let tie = 0;
    Object.keys(counts).forEach((k) => { const t = counts[k]; tie += t ** 3 - t; });
    const N = n1 + n2;
    const varU = n1 * n2 / 12 * ((N + 1) - tie / (N * (N - 1)));
    if (!(varU > 0) || typeof CH === 'undefined' || typeof CH.normSF !== 'function') {
      return { stat: U, p: NaN };
    }
    const zRaw = (U - n1 * n2 / 2) / Math.sqrt(varU);
    const cc = Math.max(0, Math.abs(zRaw) - 0.5 / Math.sqrt(varU));
    return { stat: U, p: Math.min(1, 2 * CH.normSF(cc)) };
  }

  function compute(rows, test, errorType) {
    test = test === 'wilcoxon' ? 'wilcoxon' : 't_test';
    errorType = errorType === 'sem' ? 'sem' : 'sd';
    if (!rows || rows.length < 3) throw new Error('至少表头 + 2 行数据');
    const head = (rows[0] || []).map((x) => String(x == null ? '' : x).trim());
    const vars = head.slice(1).filter(Boolean);
    if (!vars.length) throw new Error('至少要有 1 个指标列');
    const groups = [], vals = [], dropped = [];
    for (let i = 1; i < rows.length; i++) {
      const r = rows[i] || [];
      const g = String(r[0] == null ? '' : r[0]).trim();
      if (!g) continue;
      let gi = groups.indexOf(g);
      if (gi < 0) { groups.push(g); gi = groups.length - 1; vals.push(vars.map(() => [])); }
      vars.forEach((_, j) => { const v = num(r[j + 1]); if (isFinite(v)) vals[gi][j].push(v); });
    }
    if (groups.length < 2) throw new Error('至少要有 2 个分组');
    const stats = groups.map((g, gi) => vars.map((_, vi) => {
      const a = vals[gi][vi];
      const m = a.length ? mean(a) : NaN;
      const s = a.length > 1 ? sd(a) : 0;
      return { n: a.length, mean: m, sd: s,
        err: errorType === 'sem' ? s / Math.sqrt(a.length || 1) : s };
    }));
    const tests = [];
    vars.forEach((v, vi) => {
      for (let gi = 1; gi < groups.length; gi++) {
        const r = test === 'wilcoxon' ? wilcox(vals[0][vi], vals[gi][vi]) : tTest(vals[0][vi], vals[gi][vi]);
        tests.push({ vi, gi, g1: groups[0], g2: groups[gi], stat: r.stat, p: r.p, star: stars(r.p) });
      }
    });
    return { groups, vars, values: vals, stats, tests, dropped,
      test, errorType, max: Math.max.apply(null,
        stats.map((row) => Math.max.apply(null, row.map((s) => isFinite(s.mean + s.err) ? s.mean + s.err : 0)))) };
  }

  function render(data, styleIn) {
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    if (!data || !data.vars.length) return '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="60"><text x="10" y="35">无数据</text></svg>';
    const W = Math.max(500, Number(st.width) || 820);
    const H = Math.max(360, Number(st.height) || 520);
    const titleH = st.title ? Number(st.titleSize) + 12 : 0;
    const ml = 72, mr = st.showLegend ? 130 : 30;
    const top = titleH + 26;
    const bottom = 62 + (st.xTitle ? 18 : 0);
    const plotW = Math.max(200, W - ml - mr);
    const plotH = Math.max(180, H - top - bottom);
    const yMax = data.max * 1.30;
    const mapY = (v) => top + plotH - v / yMax * plotH;
    const slot = plotW / data.vars.length;
    const bw = slot * Number(st.barWidth) / data.groups.length;
    const xOf = (vi, gi) => ml + slot * (vi + 0.5)
      + (gi - (data.groups.length - 1) / 2) * bw;

    const p = [];
    p.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(family(st.font)) + '">');
    p.push('<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');
    if (st.title) {
      p.push('<text x="' + r2(W / 2) + '" y="' + r2(titleH)
        + '" font-size="' + st.titleSize + '" font-weight="600" fill="' + esc(st.titleColor)
        + '" text-anchor="middle">' + esc(st.title) + '</text>');
    }
    /* y 刻度 */
    const step = Math.pow(10, Math.floor(Math.log10(yMax))) / 2;
    for (let v = 0; v <= yMax + 1e-9; v += step) {
      const y = r2(mapY(v));
      p.push('<text x="' + (ml - 8) + '" y="' + r2(y + st.fontSize * 0.35)
        + '" font-size="' + st.fontSize + '" fill="#333333" text-anchor="end">'
        + esc(String(Number(v.toFixed(4)))) + '</text>');
    }
    p.push('<line x1="' + ml + '" y1="' + r2(mapY(0)) + '" x2="' + (ml + plotW)
      + '" y2="' + r2(mapY(0)) + '" stroke="' + esc(st.axisColor) + '" stroke-width="0.9"/>');
    p.push('<line x1="' + ml + '" y1="' + top + '" x2="' + ml + '" y2="' + r2(mapY(0))
      + '" stroke="' + esc(st.axisColor) + '" stroke-width="0.9"/>');

    /* 柱与误差棒 */
    data.groups.forEach((g, gi) => {
      data.vars.forEach((v, vi) => {
        const s = data.stats[gi][vi];
        if (!isFinite(s.mean)) return;
        const x = r2(xOf(vi, gi) - bw / 2);
        const y = r2(mapY(s.mean));
        const col = st.colors[gi % st.colors.length];
        p.push('<rect x="' + x + '" y="' + y + '" width="' + r2(bw)
          + '" height="' + r2(mapY(0) - y) + '" fill="' + esc(col)
          + '" stroke="#555555" stroke-width="0.5"><title>'
          + esc(g + ' · ' + v + '：mean=' + s.mean.toFixed(4) + '，'
            + (data.errorType === 'sem' ? 'SEM' : 'SD') + '=' + s.sd.toFixed(4) + '，n=' + s.n)
          + '</title></rect>');
        const y1 = r2(mapY(s.mean + s.err)), y2 = r2(mapY(Math.max(0, s.mean - s.err)));
        const cx = r2(x + bw / 2), cap = Number(st.capSize);
        p.push('<line x1="' + cx + '" y1="' + y1 + '" x2="' + cx + '" y2="' + y2
          + '" stroke="#333333" stroke-width="' + st.lineWidth + '"/>');
        [y1, y2].forEach((yy) => {
          p.push('<line x1="' + r2(cx - cap) + '" y1="' + yy + '" x2="' + r2(cx + cap)
            + '" y2="' + yy + '" stroke="#333333" stroke-width="' + st.lineWidth + '"/>');
        });
      });
    });

    /* 差异括号：第一组 vs 其余各组 */
    if (st.showBrackets) {
      data.tests.forEach((t) => {
        const x1 = r2(xOf(t.vi, 0)), x2 = r2(xOf(t.vi, t.gi));
        const base = data.max * (1.02 + Number(st.bracketStep) * (t.gi - 1));
        const y = r2(mapY(base));
        p.push('<path d="M' + x1 + ' ' + r2(y + 5) + 'L' + x1 + ' ' + y
          + 'L' + x2 + ' ' + y + 'L' + x2 + ' ' + r2(y + 5)
          + '" fill="none" stroke="#444444" stroke-width="0.8"/>');
        p.push('<text x="' + r2((x1 + x2) / 2) + '" y="' + r2(y - 3)
          + '" font-size="' + st.bracketSize + '" fill="#333333" text-anchor="middle">'
          + esc(t.star) + '</text>');
      });
    }

    data.vars.forEach((v, vi) => {
      p.push('<text x="' + r2(ml + slot * (vi + 0.5)) + '" y="' + r2(mapY(0) + 16)
        + '" font-size="' + st.labelSize + '" fill="#222222" text-anchor="middle">' + esc(v) + '</text>');
    });
    if (st.yTitle) {
      p.push('<text x="16" y="' + r2(top + plotH / 2) + '" font-size="' + st.labelSize
        + '" fill="#222222" text-anchor="middle" transform="rotate(-90 16 '
        + r2(top + plotH / 2) + ')">' + esc(st.yTitle) + '</text>');
    }
    if (st.xTitle) {
      p.push('<text x="' + r2(ml + plotW / 2) + '" y="' + (H - 10)
        + '" font-size="' + st.labelSize + '" fill="#222222" text-anchor="middle">'
        + esc(st.xTitle) + '</text>');
    }
    if (st.showLegend) {
      const lx = ml + plotW + 16;
      const ly = top + 8;
      data.groups.forEach((g, gi) => {
        const y = ly + gi * 22;
        p.push('<rect x="' + lx + '" y="' + r2(y - 9) + '" width="12" height="12" fill="'
          + esc(st.colors[gi % st.colors.length]) + '" stroke="#555555" stroke-width="0.5"/>');
        p.push('<text x="' + (lx + 18) + '" y="' + r2(y + 1) + '" font-size="'
          + st.legendSize + '" fill="#333333">' + esc(g) + '</text>');
      });
    }
    p.push('</svg>');
    return p.join('');
  }

  function toCsv(data) {
    if (!data) return '';
    const lines = ['variable,group1,group2,method,statistic,p,significance'];
    data.tests.forEach((t) => lines.push([data.vars[t.vi], t.g1, t.g2, data.test,
      isFinite(t.stat) ? t.stat.toFixed(6) : '', isFinite(t.p) ? t.p.toExponential(6) : '',
      t.star].join(',')));
    return lines.join('\n');
  }

  root.DBAR = { TESTS, ERRORS, DEFAULT_STYLE, compute, render, toCsv };
})(window);
