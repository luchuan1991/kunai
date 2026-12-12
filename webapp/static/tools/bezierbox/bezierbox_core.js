/* 贝塞尔曲线箱线图
 * 宽表（首列两组、其余每列一个 class）→ 并排箱线图 + 个体贝塞尔连线。
 * 依赖 corrheat_core.js 的 CH.ibeta（t 分布）与 CH.normSF（秩和正态近似）。
 */
(function (root) {
  'use strict';

  const TESTS = [
    { id: 't_test', name: 't_test', note: '双样本 t 检验（df = n1+n2−2，合并方差）；配对时改为配对 t 检验。' },
    { id: 'wilcox_test', name: 'wilcox_test', note: 'Mann-Whitney U 秩和检验；配对时改为 Wilcoxon 符号秩检验。' },
  ];

  const DEFAULT_STYLE = {
    font: 'Arial', fontSize: 9, labelSize: 9,
    colors: ['#4A90C4', '#EFCE4A'],
    width: 760, height: 420,
    boxWidth: 0.52, lineAlpha: 0.85, lineColor: '#7A7A7A', lineWidth: 0.9,
    showPoints: true, pointSize: 2.6,
    showP: true, pSize: 9.5,
    title: '', titleSize: 13, titleColor: '#1c2230',
    axisColor: '#8A8A8A', grid: true,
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
    if (lo === hi) return sorted[lo];
    return sorted[lo] + (sorted[hi] - sorted[lo]) * (pos - lo);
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
    if (typeof CH !== 'undefined' && typeof CH.ibeta === 'function') {
      return CH.ibeta(df / 2, 0.5, df / (df + t * t));
    }
    return 1;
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
  /* Wilcoxon 符号秩检验：正态近似 + 连续性校正 */
  function wilcoxonP(a, b) {
    const d = [];
    for (let i = 0; i < Math.min(a.length, b.length); i++) {
      const x = a[i] - b[i];
      if (x !== 0) d.push(x);
    }
    if (!d.length) return 1;
    const abs = d.map((v) => Math.abs(v));
    const idx = abs.map((v, i) => i).sort((i, j) => abs[i] - abs[j]);
    const rk = new Array(d.length);
    let i = 0;
    while (i < idx.length) {
      let j = i;
      while (j + 1 < idx.length && abs[idx[j + 1]] === abs[idx[i]]) j++;
      for (let k = i; k <= j; k++) rk[idx[k]] = (i + j) / 2 + 1;
      i = j + 1;
    }
    let Wp = 0;
    d.forEach((v, k) => { if (v > 0) Wp += rk[k]; });
    const n = d.length;
    const mu = n * (n + 1) / 4;
    const counts = {};
    abs.forEach((v) => { counts[v] = (counts[v] || 0) + 1; });
    let tie = 0;
    Object.keys(counts).forEach((k) => { const t = counts[k]; tie += t * t * t - t; });
    const sig = Math.sqrt(n * (n + 1) * (2 * n + 1) / 24 - tie / 48);
    if (!(sig > 0) || typeof CH === 'undefined') return 1;
    const z = (Math.abs(Wp - mu) - 0.5) / sig;
    return Math.min(1, 2 * CH.normSF(Math.max(0, z)));
  }
  function pOf(a, b, test, paired) {
    if (a.length < 2 || b.length < 2) return NaN;
    if (test === 'wilcox_test') return paired ? wilcoxonP(a, b) : mannWhitneyP(a, b);
    if (paired) {
      const d = [];
      for (let i = 0; i < Math.min(a.length, b.length); i++) d.push(a[i] - b[i]);
      const md = mean(d), sdd = sd(d);
      if (!(sdd > 0)) return md === 0 ? 1 : 0;
      return tSF(Math.abs(md) / (sdd / Math.sqrt(d.length)), d.length - 1);
    }
    const m1 = mean(a), m2 = mean(b);
    const n1 = a.length, n2 = b.length;
    const sp2 = ((n1 - 1) * sd(a) ** 2 + (n2 - 1) * sd(b) ** 2) / (n1 + n2 - 2);
    const se = Math.sqrt(sp2 * (1 / n1 + 1 / n2));
    if (!(se > 0)) return m1 === m2 ? 1 : 0;
    return tSF(Math.abs(m1 - m2) / se, n1 + n2 - 2);
  }
  function fmtP(p) {
    if (!(p >= 0)) return 'NA';
    if (p < 0.001) return p.toExponential(2);
    return p.toFixed(3);
  }

  function compute(rows, opt) {
    const o = opt || {};
    const test = o.test || 't_test';
    const paired = !!o.paired;
    if (!rows || rows.length < 3) throw new Error('至少表头和两行数据');
    const head = rows[0] || [];
    const classes = head.slice(1).map((h, i) => { const t = String(h == null ? '' : h).trim(); return t || 'C' + (i + 1); });
    const order = [];
    const bucket = {};
    rows.slice(1).forEach((r) => {
      if (!r || !r.length) return;
      const g = r[0] == null ? '' : String(r[0]).trim();
      if (!g) return;
      if (!bucket[g]) { bucket[g] = classes.map(() => []); order.push(g); }
      for (let c = 0; c < classes.length; c++) {
        const x = num(r[c + 1]);
        if (isFinite(x)) bucket[g][c].push(x);
      }
    });
    if (order.length < 2) throw new Error('首列至少需要两个分组（如 Female / Male）');
    const groups = order.slice(0, 2);
    const dropped = order.slice(2);

    const stats = classes.map((c, ci) => {
      const a = bucket[groups[0]][ci], b = bucket[groups[1]][ci];
      const m = Math.min(a.length, b.length);
      if (a.length < 2 || b.length < 2) throw new Error('class ' + c + ' 的某一组少于 2 个数值');
      return {
        name: c, a, b, paired: m,
        p: pOf(a.slice(0, m), b.slice(0, m), test, paired),
        boxA: boxStat(a), boxB: boxStat(b),
      };
    });
    const all = [];
    stats.forEach((s) => { all.push(...s.a, ...s.b); });
    return { groups, classes, stats, test, paired, dropped, min: Math.min.apply(null, all), max: Math.max.apply(null, all) };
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
    if (!data || !data.stats.length) {
      return '<svg xmlns="http://www.w3.org/2000/svg" width="240" height="60"><text x="10" y="34" font-size="12">无数据</text></svg>';
    }
    const W = Math.max(420, Number(st.width) || 760);
    const H = Math.max(280, Number(st.height) || 420);
    const n = data.stats.length;
    const titleH = st.title ? Number(st.titleSize) + 12 : 0;
    const ml = 46, mr = 14, mt = titleH + 30, mb = 34;
    const gap = 14;
    const panelW = (W - ml - mr - gap * (n - 1)) / n;
    const plotH = Math.max(120, H - mt - mb);
    const pad = (data.max - data.min) * 0.18 || 1;
    const lo = data.min - pad * 1.2, hi = data.max + pad * 1.6;
    const yOf = (v) => mt + plotH - (v - lo) / (hi - lo) * plotH;
    const p = [];
    p.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(family(st.font)) + '">');
    p.push('<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');
    if (st.title) {
      p.push('<text x="' + r2(W / 2) + '" y="' + r2(titleH) + '" font-size="' + st.titleSize
        + '" font-weight="600" fill="' + esc(st.titleColor) + '" text-anchor="middle">' + esc(st.title) + '</text>');
    }
    const ticks = niceTicks(lo, hi, 5);

    data.stats.forEach((s, si) => {
      const ox = ml + si * (panelW + gap);
      const cx0 = ox + panelW * 0.28, cx1 = ox + panelW * 0.72;
      const bw = (cx1 - cx0) * Number(st.boxWidth);
      p.push('<rect x="' + r2(ox) + '" y="' + r2(mt) + '" width="' + r2(panelW) + '" height="' + r2(plotH)
        + '" fill="none" stroke="' + esc(st.axisColor) + '" stroke-width="0.8"/>');

      /* 横向网格（仅首个面板画刻度文字） */
      if (st.grid) {
        ticks.forEach((t) => {
          const y = r2(yOf(t));
          p.push('<line x1="' + r2(ox) + '" y1="' + y + '" x2="' + r2(ox + panelW) + '" y2="' + y
            + '" stroke="#E9E9E9" stroke-width="0.7"/>');
        });
      }
      if (si === 0) {
        ticks.forEach((t) => {
          p.push('<text x="' + r2(ox - 7) + '" y="' + r2(yOf(t) + st.fontSize * 0.35)
            + '" font-size="' + st.fontSize + '" fill="#333333" text-anchor="end">' + t + '</text>');
        });
      }

      /* 标题两行 */
      const lab = data.test === 't_test' ? 'T-test' : 'Wilcox-test';
      p.push('<text x="' + r2(ox + panelW / 2) + '" y="' + r2(mt - 14) + '" font-size="'
        + st.pSize + '" font-weight="700" fill="' + esc(st.titleColor) + '" text-anchor="middle">class:'
        + esc(s.name) + '</text>');
      if (st.showP) {
        p.push('<text x="' + r2(ox + panelW / 2) + '" y="' + r2(mt - 3) + '" font-size="'
          + st.pSize + '" font-weight="700" fill="' + esc(st.titleColor) + '" text-anchor="middle">'
          + lab + ', p = ' + fmtP(s.p) + '</text>');
      }

      /* 贝塞尔连线（先画，压在箱体下） */
      const m = Math.min(s.a.length, s.b.length);
      for (let k = 0; k < m; k++) {
        const y0 = yOf(s.a[k]), y1 = yOf(s.b[k]);
        const dx = (cx1 - cx0) * 0.55;
        p.push('<path d="M' + r2(cx0) + ' ' + r2(y0) + 'C' + r2(cx0 + dx) + ' ' + r2(y0) + ' '
          + r2(cx1 - dx) + ' ' + r2(y1) + ' ' + r2(cx1) + ' ' + r2(y1) + '" fill="none" stroke="'
          + esc(st.lineColor) + '" stroke-width="' + st.lineWidth + '" stroke-opacity="' + st.lineAlpha + '"/>');
      }

      /* 箱体 */
      const drawBox = (cx, bs, col) => {
        const yq1 = yOf(bs.q1), yq3 = yOf(bs.q3), ymed = yOf(bs.q2);
        const ylo = yOf(bs.lo), yhi = yOf(bs.hi);
        p.push('<line x1="' + r2(cx) + '" y1="' + r2(yhi) + '" x2="' + r2(cx) + '" y2="' + r2(yq3)
          + '" stroke="' + esc(st.axisColor) + '" stroke-width="0.9"/>');
        p.push('<line x1="' + r2(cx) + '" y1="' + r2(yq1) + '" x2="' + r2(cx) + '" y2="' + r2(ylo)
          + '" stroke="' + esc(st.axisColor) + '" stroke-width="0.9"/>');
        p.push('<line x1="' + r2(cx - bw * 0.28) + '" y1="' + r2(yhi) + '" x2="' + r2(cx + bw * 0.28)
          + '" y2="' + r2(yhi) + '" stroke="' + esc(st.axisColor) + '" stroke-width="0.9"/>');
        p.push('<line x1="' + r2(cx - bw * 0.28) + '" y1="' + r2(ylo) + '" x2="' + r2(cx + bw * 0.28)
          + '" y2="' + r2(ylo) + '" stroke="' + esc(st.axisColor) + '" stroke-width="0.9"/>');
        p.push('<rect x="' + r2(cx - bw / 2) + '" y="' + r2(yq3) + '" width="' + r2(bw)
          + '" height="' + r2(Math.max(0.6, yq1 - yq3)) + '" fill="' + esc(col)
          + '" fill-opacity="0.85" stroke="' + esc(st.axisColor) + '" stroke-width="0.9"/>');
        p.push('<line x1="' + r2(cx - bw / 2) + '" y1="' + r2(ymed) + '" x2="' + r2(cx + bw / 2)
          + '" y2="' + r2(ymed) + '" stroke="#1A1A1A" stroke-width="1"/>');
      };
      drawBox(cx0, s.boxA, st.colors[0 % st.colors.length]);
      drawBox(cx1, s.boxB, st.colors[1 % st.colors.length]);

      /* 散点 */
      if (st.showPoints) {
        s.a.forEach((v) => p.push('<circle cx="' + r2(cx0) + '" cy="' + r2(yOf(v)) + '" r="'
          + st.pointSize + '" fill="#FFFFFF" stroke="' + esc(st.axisColor) + '" stroke-width="0.9"/>'));
        s.b.forEach((v) => p.push('<circle cx="' + r2(cx1) + '" cy="' + r2(yOf(v)) + '" r="'
          + st.pointSize + '" fill="#FFFFFF" stroke="' + esc(st.axisColor) + '" stroke-width="0.9"/>'));
      }

      /* x 轴标签 */
      p.push('<text x="' + r2(cx0) + '" y="' + r2(mt + plotH + 14) + '" font-size="' + st.labelSize
        + '" fill="#333333" text-anchor="middle">' + esc(data.groups[0]) + '</text>');
      p.push('<text x="' + r2(cx1) + '" y="' + r2(mt + plotH + 14) + '" font-size="' + st.labelSize
        + '" fill="#333333" text-anchor="middle">' + esc(data.groups[1]) + '</text>');
    });
    p.push('</svg>');
    return p.join('');
  }

  function toCsv(data) {
    const lines = ['class,组1,组2,n,检验,配对,P值'];
    data.stats.forEach((s) => {
      lines.push([s.name, data.groups[0], data.groups[1], s.paired,
        data.test, data.paired ? '是' : '否', s.p.toPrecision(6)].join(','));
    });
    return lines.join('\n');
  }

  root.BEZBOX = { TESTS, DEFAULT_STYLE, compute, render, toCsv };
})(typeof window !== 'undefined' ? window : globalThis);
