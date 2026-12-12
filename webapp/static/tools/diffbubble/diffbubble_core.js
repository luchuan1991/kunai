/* 差异气泡图：数据一（物质 / 亚群 / 样本表达量）+ 数据二（样本 → 分组），
 * 每个物质算 log2FC 与检验 P 值：x = log2FC、y = 亚群、气泡大小 = -log10(P)、
 * 颜色按亚群区分。p 值复用 corrheat_core.js 的 CH.ibeta / CH.normSF，须先加载。
 */
(function (root) {
  'use strict';

  const DEFAULT_STYLE = {
    font: 'Arial', fontSize: 8.5, labelSize: 10,
    width: 700, height: 480,
    palette: 'bl2br',
    colorAlpha: 0.72, edgeWidth: 0.4,
    bubbleBase: 5, bubbleGain: 26, bubbleScale: 1,
    jitter: 0.3,
    showZero: true, zeroColor: '#9A9A9A',
    showLegend: true, legendSize: 9, legendY: 0.58,
    title: '', titleSize: 13, titleColor: '#1A1A1A',
    xTitle: 'log2(Fold Change)', yTitle: '',
    axisColor: '#4D4D4D', axisWidth: 0.7,
  };
  const TESTS = [
    { id: 't_test', name: 't_test', note: 'Welch t 检验，方差不齐校正，与 R t.test 默认一致' },
    { id: 'wilcox_test', name: 'wilcox_test', note: 'Mann-Whitney U 秩和检验，不要求正态' },
  ];
  const PALETTES = [
    { id: 'bl2br', name: '蓝-棕渐变', stops: ['#6E9BC0', '#4A7488', '#688B87', '#82997A', '#A0A272', '#C0AE80', '#C79C74', '#B3785A', '#A8634C'] },
    { id: 'bl2rd', name: '蓝-红双色', stops: ['#3E6FB0', '#6C9BC8', '#A8C4DC', '#E8DCC8', '#E0A98F', '#CB7059', '#A83A2A'] },
    { id: 'mono', name: '单色蓝', stops: ['#2F5D8A', '#3F6F9C', '#5E8DB6', '#8FB2CE', '#C3D6E4'] },
    { id: 'set3', name: '彩色分类', stops: ['#4E79A7', '#59A14F', '#F28E2B', '#E15759', '#B07AA1', '#76B7B2', '#EDC948', '#FF9DA7', '#9C755F'] },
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
  function tWelch(a, b) {
    const n1 = a.length, n2 = b.length;
    if (n1 < 2 || n2 < 2) return NaN;
    const v1 = sd(a) ** 2 / n1, v2 = sd(b) ** 2 / n2;
    const se = Math.sqrt(v1 + v2);
    if (!(se > 0)) return NaN;
    const t = (mean(a) - mean(b)) / se;
    const df = (v1 + v2) ** 2 / (v1 ** 2 / (n1 - 1) + v2 ** 2 / (n2 - 1));
    if (typeof CH === 'undefined' || typeof CH.ibeta !== 'function') return NaN;
    return CH.ibeta(df / 2, 0.5, df / (df + t * t));
  }
  function mwuP(a, b) {
    const n1 = a.length, n2 = b.length;
    if (!n1 || !n2) return NaN;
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
    if (!(varU > 0) || typeof CH === 'undefined' || typeof CH.normSF !== 'function') return NaN;
    const z = (U - n1 * n2 / 2) / Math.sqrt(varU);
    const cc = Math.max(0, Math.abs(z) - 0.5 / Math.sqrt(varU));
    return Math.min(1, 2 * CH.normSF(cc));
  }

  /* 渐变取样：把 stops 线性插值成 n 个颜色 */
  function ramp(stops, n) {
    function hex2rgb(h) {
      const s = h.replace('#', '');
      return [parseInt(s.slice(0, 2), 16), parseInt(s.slice(2, 4), 16), parseInt(s.slice(4, 6), 16)];
    }
    const rgb = stops.map(hex2rgb);
    const out = [];
    for (let i = 0; i < n; i++) {
      const t = n === 1 ? 0 : i / (n - 1) * (rgb.length - 1);
      const k = Math.min(rgb.length - 2, Math.floor(t));
      const f = t - k;
      const c = [0, 1, 2].map((j) => Math.round(rgb[k][j] + (rgb[k + 1][j] - rgb[k][j]) * f));
      out.push('#' + c.map((v) => (v < 16 ? '0' : '') + v.toString(16)).join('').toUpperCase());
    }
    return out;
  }
  function darken(hex, k) {
    const s = hex.replace('#', '');
    const c = [0, 2, 4].map((i) => Math.round(parseInt(s.slice(i, i + 2), 16) * (k || 0.78)));
    return '#' + c.map((v) => (v < 16 ? '0' : '') + v.toString(16)).join('').toUpperCase();
  }

  /* 数据一：物质 / 亚群 / 样本列 */
  function parseExpr(rows) {
    if (!rows || rows.length < 2) throw new Error('数据一至少要有 2 行');
    const head = (rows[0] || []).map((x) => String(x == null ? '' : x).trim());
    if (head.length < 4) throw new Error('数据一至少要 4 列（物质、亚群、两个样本）');
    const samples = head.slice(2).filter((x) => x !== '');
    const body = rows.slice(1).filter((r) => r && String(r[0] || '').trim() !== '');
    if (body.length < 1) throw new Error('数据一没有数据行');
    return { samples, head, rows: body };
  }
  /* 数据二：样本 → 分组；允许无表头 */
  function parseGroup(rows, sampleSet) {
    if (!rows || !rows.length) throw new Error('数据二为空');
    let start = 0;
    const h0 = String((rows[0] || [])[0] == null ? '' : rows[0][0]).trim();
    const h1 = String((rows[0] || [])[1] == null ? '' : rows[0][1]).trim();
    if (!sampleSet[h0] && !sampleSet[h1]) start = 1;         // 首行是表头
    const map = {}, order = [];
    for (let i = start; i < rows.length; i++) {
      const s = String((rows[i] || [])[0] == null ? '' : rows[i][0]).trim();
      const g = String((rows[i] || [])[1] == null ? '' : rows[i][1]).trim();
      if (!s || !g) continue;
      if (order.indexOf(g) < 0) order.push(g);
      map[s] = g;
    }
    if (order.length < 2) throw new Error('分组数量不足 2 组，需要实验组与对照组');
    return { map, order };
  }

  function compute(exprRows, grpRows, opt) {
    opt = opt || {};
    const ex = parseExpr(exprRows);
    const sampleSet = {};
    ex.samples.forEach((s) => { sampleSet[s] = 1; });
    const gp = parseGroup(grpRows, sampleSet);
    const gExp = gp.order[0], gCtl = gp.order[1];
    const sExp = ex.samples.filter((s) => gp.map[s] === gExp);
    const sCtl = ex.samples.filter((s) => gp.map[s] === gCtl);
    if (sExp.length < 2 || sCtl.length < 2) throw new Error('每组至少要有 2 个样本（需重复实验）');
    const iExp = sExp.map((s) => ex.samples.indexOf(s) + 2);
    const iCtl = sCtl.map((s) => ex.samples.indexOf(s) + 2);
    const method = opt.test === 'wilcox_test' ? 'wilcox_test' : 't_test';

    const classes = [], byClass = {}, pts = [];
    let nSig = 0, sumNlp = 0;
    ex.rows.forEach((r) => {
      const cls = String(r[1] == null ? '' : r[1]).trim() || 'NA';
      const a = iExp.map((i) => num(r[i])).filter((v) => isFinite(v));
      const b = iCtl.map((i) => num(r[i])).filter((v) => isFinite(v));
      if (a.length < 2 || b.length < 2) return;
      const ma = mean(a), mb = mean(b);
      const lfc = Math.log2(Math.max(ma, 1e-12) / Math.max(mb, 1e-12));
      const p = method === 'wilcox_test' ? mwuP(a, b) : tWelch(a, b);
      if (!isFinite(p)) return;
      const nlp = -Math.log10(Math.max(p, 1e-300));
      if (classes.indexOf(cls) < 0) { classes.push(cls); byClass[cls] = 0; }
      byClass[cls] += 1;
      if (p < 0.05) nSig += 1;
      sumNlp += nlp;
      pts.push({ name: String(r[0] == null ? '' : r[0]).trim(), cls, lfc, p, nlp, ma, mb });
    });
    if (!pts.length) throw new Error('没有可用的物质行（检查数值列是否为空）');
    if (classes.length < 2) throw new Error('亚群（第二列）只有一个取值，画不出气泡图');

    const xs = pts.map((d) => d.lfc);
    const nlpMax = Math.max.apply(null, pts.map((d) => d.nlp));
    return {
      pts, classes, byClass, nSig, nlpMax,
      n: pts.length, gExp, gCtl, sExp, sCtl, method,
      meanNlp: sumNlp / pts.length,
      xLo: Math.floor(Math.min.apply(null, xs)) - 0.3,
      xHi: Math.ceil(Math.max.apply(null, xs)) + 0.3,
      legendVals: legendTicks(nlpMax),
    };
  }

  function legendTicks(max) {
    const hi = Math.max(2, Math.ceil(max));
    const step = hi <= 5 ? 2 : Math.max(1, Math.round(hi / 3));
    const out = [];
    for (let v = 0; v <= hi && out.length < 5; v += step) out.push(v);
    if (out.length < 2) out.push(hi);
    return out;
  }

  function niceTicks(lo, hi, want) {
    const span = hi - lo;
    const raw = span / Math.max(1, want);
    const p = Math.pow(10, Math.floor(Math.log(raw) / Math.LN10));
    const cand = [1, 2, 2.5, 5, 10].map((k) => k * p);
    let step = cand[0];
    cand.forEach((c) => { if (Math.abs(c - raw) < Math.abs(step - raw)) step = c; });
    const out = [];
    for (let v = Math.ceil(lo / step) * step; v <= hi + step * 1e-6; v += step) {
      out.push(Math.abs(v) < step * 1e-6 ? 0 : Math.round(v * 1e6) / 1e6);
    }
    return out;
  }

  /* 稳定抖动：同一物质每次渲染位置一致 */
  function hashJit(i, amp) {
    const t = Math.sin(i * 12.9898 + 78.233) * 43758.5453;
    return ((t - Math.floor(t)) - 0.5) * 2 * amp;
  }

  function render(data, styleIn) {
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    const W = Number(st.width), H = Number(st.height);
    const fam = family(st.font);
    const ml = Math.max(52, Number(st.fontSize) * 4.6), mt = 14, mb = 44;
    const mr = st.showLegend ? 104 : 16;
    const plotW = Math.max(80, W - ml - mr);
    const plotH = Math.max(80, H - mt - mb);
    const nY = data.classes.length;
    const rowH = plotH / nY;
    const mapX = (v) => ml + (v - data.xLo) / (data.xHi - data.xLo || 1) * plotW;
    const rowC = (i) => mt + rowH * (i + 0.5);
    const p = [];

    const pal = (PALETTES.find((x) => x.id === st.palette) || PALETTES[0]);
    const colors = ramp(pal.stops, nY);

    p.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');
    if (st.title) {
      p.push('<text x="' + r2(ml + plotW / 2) + '" y="14" font-size="' + st.titleSize
        + '" font-family="' + fam + '" fill="' + st.titleColor + '" text-anchor="middle"'
        + ' font-weight="bold">' + esc(st.title) + '</text>');
    }

    /* 坐标框 */
    p.push('<rect x="' + r2(ml) + '" y="' + r2(mt) + '" width="' + r2(plotW) + '" height="' + r2(plotH)
      + '" fill="none" stroke="' + st.axisColor + '" stroke-width="' + st.axisWidth + '"/>');

    /* 零线 */
    if (st.showZero) {
      p.push('<line x1="' + r2(mapX(0)) + '" y1="' + r2(mt) + '" x2="' + r2(mapX(0)) + '" y2="' + r2(mt + plotH)
        + '" stroke="' + st.zeroColor + '" stroke-width="0.7" stroke-dasharray="3 2.2"/>');
    }

    /* 气泡（先画大后画小，避免小气泡被压住） */
    p.push('<clipPath id="dbClip"><rect x="' + r2(ml) + '" y="' + r2(mt) + '" width="' + r2(plotW)
      + '" height="' + r2(plotH) + '"/></clipPath>');
    const order = data.pts.map((d, i) => i).sort((a, b) => data.pts[b].nlp - data.pts[a].nlp);
    const scale = Number(st.bubbleScale);
    p.push('<g clip-path="url(#dbClip)">');
    order.forEach((i) => {
      const d = data.pts[i];
      const ci = data.classes.indexOf(d.cls);
      const r = Math.sqrt((Number(st.bubbleBase) + Number(st.bubbleGain) * d.nlp) / Math.PI) * scale;
      const cx = mapX(d.lfc);
      const cy = rowC(ci) + hashJit(i, Number(st.jitter)) * rowH;
      const col = colors[ci];
      p.push('<circle cx="' + r2(cx) + '" cy="' + r2(cy) + '" r="' + r2(Math.max(0.7, r))
        + '" fill="' + col + '" fill-opacity="' + st.colorAlpha
        + '" stroke="' + darken(col) + '" stroke-width="' + st.edgeWidth + '"/>');
    });
    p.push('</g>');

    /* x 轴 */
    const xt = niceTicks(data.xLo, data.xHi, 6);
    xt.forEach((v) => {
      const x = r2(mapX(v));
      p.push('<line x1="' + x + '" y1="' + r2(mt + plotH) + '" x2="' + x + '" y2="' + r2(mt + plotH + 4)
        + '" stroke="' + st.axisColor + '" stroke-width="' + st.axisWidth + '"/>');
      p.push('<text x="' + x + '" y="' + r2(mt + plotH + 15) + '" font-size="' + st.fontSize
        + '" font-family="' + fam + '" fill="#1A1A1A" text-anchor="middle">' + v + '</text>');
    });
    p.push('<text x="' + r2(ml + plotW / 2) + '" y="' + r2(mt + plotH + 34) + '" font-size="' + st.labelSize
      + '" font-family="' + fam + '" fill="#1A1A1A" text-anchor="middle" font-weight="bold">'
      + esc(st.xTitle) + '</text>');

    /* y 轴：亚群顺序自上而下 = 数据出现顺序 */
    data.classes.forEach((cls, i) => {
      const y = r2(rowC(i));
      p.push('<line x1="' + r2(ml - 4) + '" y1="' + y + '" x2="' + r2(ml) + '" y2="' + y
        + '" stroke="' + st.axisColor + '" stroke-width="' + st.axisWidth + '"/>');
      p.push('<text x="' + r2(ml - 7) + '" y="' + r2(y + 2.4) + '" font-size="' + st.fontSize
        + '" font-family="' + fam + '" fill="#1A1A1A" text-anchor="end">' + esc(cls) + '</text>');
    });

    /* 图例：-log10(P) 的几档气泡 */
    if (st.showLegend) {
      const lx = ml + plotW + 16;
      const ly = mt + plotH * Number(st.legendY);
      const gap = Math.max(16, st.legendSize * 2.4);
      p.push('<text x="' + r2(lx) + '" y="' + r2(ly - gap) + '" font-size="' + st.legendSize
        + '" font-family="' + fam + '" fill="#1A1A1A">-Log10(P-value)</text>');
      data.legendVals.forEach((v, k) => {
        const cy = ly + k * gap;
        const r = Math.sqrt((Number(st.bubbleBase) + Number(st.bubbleGain) * v) / Math.PI) * scale * 1.35;
        p.push('<circle cx="' + r2(lx + 6) + '" cy="' + r2(cy) + '" r="' + r2(Math.max(1.2, r))
          + '" fill="none" stroke="#8C8C8C" stroke-width="0.7"/>');
        p.push('<text x="' + r2(lx + 20) + '" y="' + r2(cy + 2.6) + '" font-size="' + st.legendSize
          + '" font-family="' + fam + '" fill="#1A1A1A">' + v + '</text>');
      });
    }

    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + fam + '">' + p.join('') + '</svg>';
  }

  function toCsv(data) {
    const lines = ['物质,亚群,实验组均值,对照组均值,log2FC,P值,-log10P,显著'];
    data.pts.forEach((d) => {
      lines.push([d.name, d.cls, d.ma.toPrecision(6), d.mb.toPrecision(6),
        d.lfc.toFixed(4), d.p.toPrecision(6), d.nlp.toFixed(4),
        d.p < 0.05 ? '是' : '否'].join(','));
    });
    return lines.join('\n');
  }

  root.DBUB = { TESTS, PALETTES, DEFAULT_STYLE, compute, render, toCsv };
})(window);
