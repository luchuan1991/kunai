/* 累积分布函数（CDF）对比图：三列长表（名称 / 数值 / 组别），
 * 按组画经验累积分布曲线（排序值 vs i/n 折线），对前两组做 t 或
 * Mann-Whitney U 检验，P 值标注在绘图区右下角。
 * p 值复用 corrheat_core.js 的 CH.ibeta / CH.normSF，须先加载。
 */
(function (root) {
  'use strict';

  const DEFAULT_STYLE = {
    font: 'Arial', fontSize: 9, labelSize: 10,
    colors: ['#000000', '#ED1C24', '#1F6FEB', '#F5A623', '#7B4FA8', '#2CA25F'],
    width: 690, height: 560,
    lineWidth: 1.15,
    xTitle: 'Expressed genes average', yTitle: 'Cumulative distribution',
    showP: true, pSize: 8.5, pX: 0.925, pY: 0.115,
    showLegend: true, legendSize: 9, legendY: 0.45,
    title: '', titleSize: 13, titleColor: '#1A1A1A',
    axisColor: '#000000', axisWidth: 0.8,
  };
  const TESTS = [
    { id: 't_test', name: 'T检验', note: '比较两组均值，要求数据近似正态；方差不齐时用 Welch 校正' },
    { id: 'wilcox_test', name: 'Mann-Whitney U检验', note: '秩和检验，比较两组分布位置，不要求正态；配对时改用 Wilcoxon 符号秩' },
  ];
  const PAIR = [
    { v: 'false', t: '否' },
    { v: 'true', t: '是' },
  ];
  const YESNO = [
    { v: 'false', t: '否' },
    { v: 'true', t: '是' },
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
  function sd(a) {
    if (a.length < 2) return 0;
    const m = mean(a);
    return Math.sqrt(a.reduce((s, x) => s + (x - m) ** 2, 0) / (a.length - 1));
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
  /* Welch t（方差不齐校正，与 R t.test 默认一致） */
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
  /* Mann-Whitney U（含 ties 校正与连续性校正，与 scipy 默认口径一致） */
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

  /* 三列：名称 / 数值 / 组别 */
  function parseRows(rows) {
    if (!rows || rows.length < 2) throw new Error('至少要有 2 行数据');
    let start = 1;
    const h = (rows[0] || []).map((x) => String(x == null ? '' : x).trim());
    const numericH = h.slice(1).every((x) => x === '' || isFinite(Number(x)));
    if (numericH && h[0] !== '' && rows.length > 2) start = 0;   // 无表头
    const map = {}, names = [];
    for (let i = start; i < rows.length; i++) {
      const r = rows[i] || [];
      const g = String(r[2] == null ? '' : r[2]).trim();
      const v = num(r[1]);
      if (!g || !isFinite(v)) continue;
      if (names.indexOf(g) < 0) { names.push(g); map[g] = []; }
      map[g].push(v);
    }
    if (names.length < 2) throw new Error('组别不足 2 组，至少需要两组才能对比');
    return { names, map };
  }

  function ecdf(v) {
    const s = v.slice().sort((a, b) => a - b);
    const n = s.length, y = new Array(n);
    for (let i = 0; i < n; i++) y[i] = (i + 1) / n;
    return { x: s, y };
  }

  function niceStep(span, want) {
    const raw = span / Math.max(1, want);
    const p = Math.pow(10, Math.floor(Math.log(raw) / Math.LN10));
    const cand = [1, 2, 2.5, 5, 10].map((k) => k * p);
    let best = cand[0];
    cand.forEach((c) => { if (Math.abs(c - raw) < Math.abs(best - raw)) best = c; });
    return best;
  }

  function compute(rows, opt) {
    opt = opt || {};
    const parsed = parseRows(rows);
    const doLog = !!opt.log2;
    const dropped = {};
    const curves = [];
    let lo = Infinity, hi = -Infinity, nObs = 0;
    parsed.names.forEach((g) => {
      let v = parsed.map[g].slice();
      if (doLog) {
        const keep = v.filter((x) => x > 0);
        if (keep.length !== v.length) dropped[g] = v.length - keep.length;
        v = keep.map((x) => Math.log2(x));
      }
      if (!v.length) return;
      v.forEach((x) => { if (x < lo) lo = x; if (x > hi) hi = x; });
      nObs += v.length;
      const e = ecdf(v);
      curves.push({ name: g, vals: v, x: e.x, y: e.y, n: v.length });
    });
    if (curves.length < 2) throw new Error('有效数据不足，至少要两组都有数值');

    const method = opt.test === 'wilcox_test' ? 'wilcox_test' : 't_test';
    const paired = !!opt.paired;
    const t = test(curves[0].vals, curves[1].vals, method, paired);
    const methodName = method === 'wilcox_test'
      ? (paired ? 'Wilcoxon 符号秩' : 'Mann-Whitney U') : (paired ? '配对 t' : 'Welch t');

    /* 坐标范围取整到整数刻度 */
    let xLo = Math.floor(lo), xHi = Math.ceil(hi);
    if (xHi - xLo < 1) { xLo -= 0.5; xHi += 0.5; }
    const step = niceStep(xHi - xLo, 4);
    xLo = Math.floor(xLo / step) * step;
    xHi = Math.ceil(xHi / step) * step;
    const ticks = [];
    for (let v = xLo; v <= xHi + step * 1e-6; v += step) ticks.push(Math.round(v * 1e6) / 1e6);

    return {
      curves, method, methodName, paired, stat: t.stat, p: t.p,
      nObs, xLo, xHi, ticks, dropped,
      pairLabel: curves[1].name + ' vs ' + curves[0].name,
    };
  }

  function fmtP(p) {
    if (!isFinite(p)) return 'p = NA';
    if (p < 1e-4) return 'p = ' + p.toExponential(2).replace('e', 'e');
    return 'p = ' + p.toFixed(6);
  }

  function render(data, styleIn) {
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    const W = Number(st.width), H = Number(st.height);
    const fam = family(st.font);
    const ml = 62, mt = 26, mb = 54;
    const legendReserve = st.showLegend ? 96 : 16;
    const mr = legendReserve;
    const plotW = Math.max(80, W - ml - mr);
    const plotH = Math.max(80, H - mt - mb);
    const mapX = (v) => ml + (v - data.xLo) / (data.xHi - data.xLo || 1) * plotW;
    const mapY = (v) => mt + plotH - v * plotH;
    const p = [];

    p.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');

    /* 标题 */
    if (st.title) {
      p.push('<text x="' + r2(W / 2) + '" y="' + r2(16) + '" font-size="' + st.titleSize
        + '" font-family="' + fam + '" fill="' + st.titleColor + '" text-anchor="middle"'
        + ' font-weight="bold">' + esc(st.title) + '</text>');
    }

    /* 坐标框（四边封闭） */
    p.push('<rect x="' + r2(ml) + '" y="' + r2(mt) + '" width="' + r2(plotW) + '" height="' + r2(plotH)
      + '" fill="none" stroke="' + st.axisColor + '" stroke-width="' + st.axisWidth + '"/>');

    /* x 刻度 */
    data.ticks.forEach((v) => {
      const x = r2(mapX(v));
      p.push('<line x1="' + x + '" y1="' + r2(mt + plotH) + '" x2="' + x + '" y2="' + r2(mt + plotH + 4)
        + '" stroke="' + st.axisColor + '" stroke-width="' + st.axisWidth + '"/>');
      p.push('<text x="' + x + '" y="' + r2(mt + plotH + 15) + '" font-size="' + st.fontSize
        + '" font-family="' + fam + '" fill="#1A1A1A" text-anchor="middle">'
        + esc(String(v)) + '</text>');
    });
    /* y 刻度 0~1，步长 0.2 */
    [0, 0.2, 0.4, 0.6, 0.8, 1].forEach((v) => {
      const y = r2(mapY(v));
      p.push('<line x1="' + r2(ml - 4) + '" y1="' + y + '" x2="' + r2(ml) + '" y2="' + y
        + '" stroke="' + st.axisColor + '" stroke-width="' + st.axisWidth + '"/>');
      p.push('<text x="' + r2(ml - 8) + '" y="' + r2(y + 3) + '" font-size="' + st.fontSize
        + '" font-family="' + fam + '" fill="#1A1A1A" text-anchor="end">'
        + (v === 0 ? '0' : v === 1 ? '1' : v.toFixed(1)) + '</text>');
    });

    /* 轴标题 */
    p.push('<text x="' + r2(ml + plotW / 2) + '" y="' + r2(mt + plotH + 40) + '" font-size="' + st.labelSize
      + '" font-family="' + fam + '" fill="#1A1A1A" text-anchor="middle" font-weight="bold">'
      + esc(st.xTitle) + '</text>');
    p.push('<text x="14" y="' + r2(mt + plotH / 2) + '" font-size="' + st.labelSize
      + '" font-family="' + fam + '" fill="#1A1A1A" text-anchor="middle" font-weight="bold"'
      + ' transform="rotate(-90 14 ' + r2(mt + plotH / 2) + ')">' + esc(st.yTitle) + '</text>');

    /* 曲线（裁剪在坐标框内） */
    p.push('<clipPath id="cdfClip"><rect x="' + r2(ml) + '" y="' + r2(mt) + '" width="' + r2(plotW)
      + '" height="' + r2(plotH) + '"/></clipPath>');
    p.push('<g clip-path="url(#cdfClip)">');
    data.curves.forEach((c, i) => {
      const col = st.colors[i % st.colors.length];
      let d = '';
      for (let k = 0; k < c.x.length; k++) {
        d += (k ? 'L' : 'M') + r2(mapX(c.x[k])) + ' ' + r2(mapY(c.y[k]));
      }
      p.push('<path d="' + d + '" fill="none" stroke="' + col + '" stroke-width="' + st.lineWidth
        + '" stroke-linejoin="round" stroke-linecap="round"/>');
    });
    p.push('</g>');

    /* p 值 */
    if (st.showP) {
      p.push('<text x="' + r2(ml + plotW * Number(st.pX)) + '" y="' + r2(mapY(Number(st.pY)))
        + '" font-size="' + st.pSize + '" font-family="' + fam + '" fill="#1A1A1A"'
        + ' text-anchor="end">' + esc(fmtP(data.p)) + '</text>');
    }

    /* 图例（坐标框右侧，无边框） */
    if (st.showLegend) {
      const lx = r2(ml + plotW + 18);
      const gap = Math.max(16, st.legendSize * 2.2);
      const y0 = r2(mapY(Number(st.legendY)) - (data.curves.length - 1) * gap / 2);
      data.curves.forEach((c, i) => {
        const col = st.colors[i % st.colors.length];
        const y = r2(y0 + i * gap);
        p.push('<line x1="' + lx + '" y1="' + y + '" x2="' + r2(lx + 17) + '" y2="' + y
          + '" stroke="' + col + '" stroke-width="' + Math.max(1.4, Number(st.lineWidth) * 1.6) + '"/>');
        p.push('<text x="' + r2(lx + 23) + '" y="' + r2(y + 3.4) + '" font-size="' + st.legendSize
          + '" font-family="' + fam + '" fill="#1A1A1A">' + esc(c.name) + '</text>');
      });
    }

    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + fam + '">' + p.join('') + '</svg>';
  }

  function toCsv(data) {
    const head = ['分组', 'n', '均值', '标准差', '中位数', '最小值', '最大值'];
    const lines = [head.join(',')];
    data.curves.forEach((c) => {
      const v = c.vals;
      const s = v.slice().sort((a, b) => a - b);
      const med = s.length % 2 ? s[(s.length - 1) / 2] : (s[s.length / 2 - 1] + s[s.length / 2]) / 2;
      lines.push([c.name, c.n, mean(v).toFixed(4), sd(v).toFixed(4), med.toFixed(4),
        s[0].toFixed(4), s[s.length - 1].toFixed(4)].join(','));
    });
    lines.push('');
    lines.push(['比较组', '检验方法', '统计量', 'P值'].join(','));
    lines.push([data.pairLabel, data.methodName, Number(data.stat).toFixed(4),
      Number(data.p).toPrecision(6)].join(','));
    return lines.join('\n');
  }

  root.CDFCOMP = { TESTS, PAIR, YESNO, DEFAULT_STYLE, compute, render, toCsv, fmtP };
})(window);
