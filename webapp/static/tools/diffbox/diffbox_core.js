/* 多组比较差异箱线图：每个大分组（Gene）内按组别画箱线图 + 抖动散点，
 * 组内所有组别两两比较（C(k,2) 条括号）并标显著性。
 *
 * 首列为组别（High/Med/Low/Ex-Low），其余每列为一个大分组（Gene1/2/3）。
 * 星号：**** p<0.001；*** p<0.005；** p<0.01；* p<0.05；否则 ns。
 * p 值复用 corrheat_core.js 的 CH.ibeta / CH.normSF，须先加载。
 */
(function (root) {
  'use strict';

  const TESTS = [
    { id: 't_test', name: 't_test', note: '合并方差双样本 t 检验，要求近似正态、方差齐性。' },
    { id: 'wilcoxon', name: 'wilcox_test', note: 'Mann-Whitney U 秩和检验，非参数、对离群值稳健；p 用正态近似。' },
  ];

  const DEFAULT_STYLE = {
    font: 'Arial', fontSize: 9,
    colors: ['#D99B4A', '#B44DBB', '#5C82D6', '#EFAFB8', '#66A182', '#C0504D'],
    bandColors: ['#DCEBF7', '#FBE3F2', '#EAF3DC', '#FFF4DC', '#EDE7F6'],
    showBands: true,
    width: 840, height: 560,
    boxWidth: 0.68, pointSize: 2.2, pointAlpha: 0.5, showPoints: true,
    showBrackets: true, bracketSize: 7.5, bracketStep: 0.034,
    title: '', titleSize: 13, titleColor: '#1c2230',
    xTitle: 'x', yTitle: '', labelSize: 9, axisColor: '#888888',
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
  function quantile(a, q) {
    if (!a.length) return NaN;
    const s = a.slice().sort((x, y) => x - y);
    const pos = (s.length - 1) * q;
    const lo = Math.floor(pos), hi = Math.ceil(pos);
    return lo === hi ? s[lo] : s[lo] + (s[hi] - s[lo]) * (pos - lo);
  }
  function stars(p) {
    if (!isFinite(p)) return 'ns';
    if (p < 0.001) return '****';
    if (p < 0.005) return '***';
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
  /* 确定性抖动，保证每次渲染点位一致 */
  function jitter(seed) {
    const x = Math.sin(seed * 12.9898) * 43758.5453;
    return (x - Math.floor(x)) * 2 - 1;
  }

  function compute(rows, test) {
    test = test === 'wilcoxon' ? 'wilcoxon' : 't_test';
    if (!rows || rows.length < 3) throw new Error('至少表头 + 2 行数据');
    const head = (rows[0] || []).map((x) => String(x == null ? '' : x).trim());
    const vars = head.slice(1).filter(Boolean);       // 大分组 Gene1/2/3
    if (!vars.length) throw new Error('至少要有 1 个大分组列');
    const groups = [], values = [];                    // groups 为表格首列的组别
    for (let i = 1; i < rows.length; i++) {
      const r = rows[i] || [];
      const g = String(r[0] == null ? '' : r[0]).trim();
      if (!g) continue;
      let gi = groups.indexOf(g);
      if (gi < 0) { groups.push(g); gi = groups.length - 1; values.push(vars.map(() => [])); }
      vars.forEach((_, vi) => { const v = num(r[vi + 1]); if (isFinite(v)) values[gi][vi].push(v); });
    }
    if (groups.length < 2) throw new Error('至少要有 2 个分组才能做两两比较');

    /* 四分位数与 1.5×IQR 须线（与 matplotlib boxplot 口径一致） */
    const boxes = groups.map((g, gi) => vars.map((_, vi) => {
      const a = values[gi][vi];
      if (!a.length) return { n: 0, q1: NaN, med: NaN, q3: NaN, lo: NaN, hi: NaN };
      const q1 = quantile(a, 0.25), med = quantile(a, 0.5), q3 = quantile(a, 0.75);
      const iqr = q3 - q1;
      const inl = a.filter((v) => v >= q1 - 1.5 * iqr && v <= q3 + 1.5 * iqr);
      return { n: a.length, q1, med, q3, lo: Math.min.apply(null, inl), hi: Math.max.apply(null, inl) };
    }));

    /* 组内所有组别两两比较 */
    const tests = [];
    vars.forEach((v, vi) => {
      for (let i = 0; i < groups.length; i++) {
        for (let j = i + 1; j < groups.length; j++) {
          const a = values[i][vi], b = values[j][vi];
          const r = test === 'wilcoxon' ? wilcox(a, b) : tTest(a, b);
          tests.push({ vi, i, j, g1: groups[i], g2: groups[j], stat: r.stat, p: r.p, star: stars(r.p) });
        }
      }
    });
    let gmax = -Infinity, gmin = Infinity;
    boxes.forEach((row) => row.forEach((b) => {
      if (isFinite(b.hi)) gmax = Math.max(gmax, b.hi);
      if (isFinite(b.lo)) gmin = Math.min(gmin, b.lo);
    }));
    const nObs = values.reduce((s, row) => s + row.reduce((t, a) => t + a.length, 0), 0);
    return { groups, vars, values, boxes, tests, test, nObs,
      max: isFinite(gmax) ? gmax : 1, min: isFinite(gmin) ? gmin : 0 };
  }

  function render(data, styleIn) {
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    if (!data || !data.vars.length) {
      return '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="60"><text x="10" y="35">无数据</text></svg>';
    }
    const W = Math.max(500, Number(st.width) || 840);
    const H = Math.max(360, Number(st.height) || 560);
    const titleH = st.title ? Number(st.titleSize) + 12 : 0;
    const ml = 70, mr = st.showLegend ? Math.max(110, data.groups.reduce((m, g) => Math.max(m, g.length), 0) * 8 + 34) : 26;
    const top = titleH + 22;
    const bottom = 56 + (st.xTitle ? 20 : 0);
    const plotW = Math.max(200, W - ml - mr);
    const plotH = Math.max(180, H - top - bottom);
    const span = (data.max - data.min) || 1;
    const yMin = Math.min(0, data.min - span * 0.04);
    const nPair = data.groups.length * (data.groups.length - 1) / 2;
    const yMax = data.max + (st.showBrackets ? span * (0.10 + nPair * Number(st.bracketStep)) : span * 0.12);
    const mapY = (v) => top + plotH - (v - yMin) / (yMax - yMin) * plotH;
    const slot = plotW / data.vars.length;
    const bw = slot * Number(st.boxWidth) / data.groups.length;
    const boxW = bw * 0.82;
    const xOf = (vi, gi) => ml + slot * (vi + 0.5) + (gi - (data.groups.length - 1) / 2) * bw;

    const p = [];
    p.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(family(st.font)) + '">');
    p.push('<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');
    if (st.title) {
      p.push('<text x="' + r2(W / 2) + '" y="' + r2(titleH) + '" font-size="' + st.titleSize
        + '" font-weight="600" fill="' + esc(st.titleColor) + '" text-anchor="middle">' + esc(st.title) + '</text>');
    }
    /* 分面背景带 */
    if (st.showBands) {
      data.vars.forEach((_, vi) => {
        p.push('<rect x="' + r2(ml + slot * vi) + '" y="' + top + '" width="' + r2(slot)
          + '" height="' + r2(plotH) + '" fill="' + esc(st.bandColors[vi % st.bandColors.length])
          + '" opacity="0.75"/>');
      });
    }
    /* Y 轴刻度与网格 */
    const step = Math.pow(10, Math.floor(Math.log10(yMax - yMin))) / 2;
    for (let v = Math.ceil(yMin / step) * step; v <= yMax + 1e-9; v += step) {
      const y = r2(mapY(v));
      if (st.showBands) {
        p.push('<line x1="' + ml + '" y1="' + y + '" x2="' + r2(ml + plotW)
          + '" y2="' + y + '" stroke="#FFFFFF" stroke-width="0.9"/>');
      }
      p.push('<text x="' + (ml - 8) + '" y="' + r2(y + st.fontSize * 0.35)
        + '" font-size="' + st.fontSize + '" fill="#333333" text-anchor="end">'
        + esc(String(Number(v.toFixed(4)))) + '</text>');
    }
    p.push('<line x1="' + ml + '" y1="' + r2(mapY(yMin)) + '" x2="' + r2(ml + plotW)
      + '" y2="' + r2(mapY(yMin)) + '" stroke="' + esc(st.axisColor) + '" stroke-width="0.9"/>');
    p.push('<line x1="' + ml + '" y1="' + top + '" x2="' + ml + '" y2="' + r2(mapY(yMin))
      + '" stroke="' + esc(st.axisColor) + '" stroke-width="0.9"/>');

    /* X 轴标签 */
    data.vars.forEach((v, vi) => {
      p.push('<text x="' + r2(ml + slot * (vi + 0.5)) + '" y="' + r2(top + plotH + st.labelSize + 12)
        + '" font-size="' + st.labelSize + '" fill="#222222" text-anchor="middle">' + esc(v) + '</text>');
    });
    if (st.xTitle) {
      p.push('<text x="' + r2(ml + plotW / 2) + '" y="' + (H - 8) + '" font-size="' + st.labelSize
        + '" fill="#222222" text-anchor="middle">' + esc(st.xTitle) + '</text>');
    }
    if (st.yTitle) {
      p.push('<text x="' + (ml - 48) + '" y="' + r2(top + plotH / 2) + '" font-size="' + st.labelSize
        + '" fill="#222222" text-anchor="middle" transform="rotate(-90,' + (ml - 48) + ','
        + r2(top + plotH / 2) + ')">' + esc(st.yTitle) + '</text>');
    }

    /* 箱线图 + 抖动散点 */
    data.groups.forEach((g, gi) => {
      const fill = st.colors[gi % st.colors.length];
      data.vars.forEach((_, vi) => {
        const b = data.boxes[gi][vi];
        if (!b.n || !isFinite(b.q1)) return;
        const cx = xOf(vi, gi);
        const yQ1 = r2(mapY(b.q1)), yQ3 = r2(mapY(b.q3)), yMed = r2(mapY(b.med));
        const yLo = r2(mapY(b.lo)), yHi = r2(mapY(b.hi));
        /* 须线与端点 */
        p.push('<line x1="' + r2(cx) + '" y1="' + yHi + '" x2="' + r2(cx) + '" y2="' + yLo
          + '" stroke="#333333" stroke-width="1"/>');
        const cap = boxW * 0.36;
        p.push('<line x1="' + r2(cx - cap) + '" y1="' + yHi + '" x2="' + r2(cx + cap) + '" y2="' + yHi
          + '" stroke="#333333" stroke-width="1"/>');
        p.push('<line x1="' + r2(cx - cap) + '" y1="' + yLo + '" x2="' + r2(cx + cap) + '" y2="' + yLo
          + '" stroke="#333333" stroke-width="1"/>');
        /* 散点（画在箱体下层） */
        if (st.showPoints) {
          const a = data.values[gi][vi];
          a.forEach((v, k) => {
            const px = cx + jitter((vi + 1) * 977 + (gi + 1) * 131 + k * 17) * boxW * 0.42;
            p.push('<circle cx="' + r2(px) + '" cy="' + r2(mapY(v)) + '" r="' + Number(st.pointSize)
              + '" fill="#333333" opacity="' + Number(st.pointAlpha) + '"/>');
          });
        }
        /* 箱体与中位线 */
        p.push('<rect x="' + r2(cx - boxW / 2) + '" y="' + Math.min(yQ1, yQ3) + '" width="' + r2(boxW)
          + '" height="' + r2(Math.abs(yQ3 - yQ1)) + '" fill="' + esc(fill)
          + '" stroke="#333333" stroke-width="1"/>');
        p.push('<line x1="' + r2(cx - boxW / 2) + '" y1="' + yMed + '" x2="' + r2(cx + boxW / 2)
          + '" y2="' + yMed + '" stroke="#333333" stroke-width="1.3"/>');
      });
    });

    /* 两两比较括号 */
    if (st.showBrackets) {
      data.vars.forEach((_, vi) => {
        data.tests.filter((t) => t.vi === vi).forEach((t, k) => {
          const x1 = xOf(vi, t.i), x2 = xOf(vi, t.j);
          const h = data.max + span * (0.05 + k * Number(st.bracketStep));
          const y = r2(mapY(h));
          const tick = 4;
          p.push('<path d="M' + r2(x1) + ' ' + r2(y + tick) + ' L' + r2(x1) + ' ' + y
            + ' L' + r2(x2) + ' ' + y + ' L' + r2(x2) + ' ' + r2(y + tick)
            + '" fill="none" stroke="#555555" stroke-width="0.8"/>');
          p.push('<text x="' + r2((x1 + x2) / 2) + '" y="' + r2(y - 2) + '" font-size="'
            + Number(st.bracketSize) + '" fill="#222222" text-anchor="middle">' + esc(t.star) + '</text>');
        });
      });
    }

    /* 图例 */
    if (st.showLegend) {
      const lx = ml + plotW + 14, ly = top + 10;
      data.groups.forEach((g, gi) => {
        const y = ly + gi * 20;
        p.push('<rect x="' + lx + '" y="' + r2(y - 9) + '" width="12" height="12" fill="'
          + esc(st.colors[gi % st.colors.length]) + '" stroke="#555555" stroke-width="0.5"/>');
        p.push('<text x="' + (lx + 17) + '" y="' + r2(y + 1) + '" font-size="'
          + st.legendSize + '" fill="#333333">' + esc(g) + '</text>');
      });
    }
    p.push('</svg>');
    return p.join('');
  }

  function toCsv(data) {
    if (!data) return '';
    const lines = ['gene,group1,group2,method,statistic,p,significance'];
    data.tests.forEach((t) => lines.push([data.vars[t.vi], t.g1, t.g2, data.test,
      isFinite(t.stat) ? t.stat.toFixed(6) : '', isFinite(t.p) ? t.p.toExponential(6) : '',
      t.star].join(',')));
    return lines.join('\n');
  }

  root.DIFFBOX = { TESTS, DEFAULT_STYLE, compute, render, toCsv };
})(window);
