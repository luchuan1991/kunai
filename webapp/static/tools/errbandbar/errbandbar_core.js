/* 误差柱状图 + 带状折线图：数据一柱状（左轴）、数据二带状折线（右轴）
 * 两表行列须完全一致；带状中线为均值、上下界为均值±误差（SEM/SD/CI）；
 * 曲率 -1~1 用 Catmull-Rom 平滑，0 为折线。无显著性检验。
 */
(function (root) {
  'use strict';

  const DEFAULT_STYLE = {
    font: 'Arial', fontSize: 9,
    colors: ['#E3A45A', '#A020C8', '#4A6FE0', '#2E7D32', '#C62828'],
    width: 760, height: 600,
    curvature: 0.5, bandAlpha: 0.28,
    barWidth: 0.78, barLineWidth: 0.5, capSize: 2.6, errorWidth: 0.9,
    bandLineWidth: 1.4,
    title: '', titleSize: 13, titleColor: '#1c2230',
    xTitle: 'X', leftYTitle: '误差柱-Y', rightYTitle: '误差带-Y',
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
  function tCrit(df) {
    const z = 1.959963984540054;
    if (df > 120) return z;
    return z + (z ** 3 + z) / 4 / df + (5 * z ** 5 + 16 * z ** 3 + 3 * z) / 96 / (df * df);
  }
  function errOf(a, error) {
    if (a.length < 2) return 0;
    const s = sd(a), n = a.length;
    return error === 'sd' ? s : error === 'ci' ? tCrit(n - 1) * s / Math.sqrt(n) : s / Math.sqrt(n);
  }

  /* 解析宽表：首列分类 ID，其余列时间点（列名可为数值） */
  function parse(rows) {
    if (!rows || rows.length < 3) throw new Error('至少表头 + 2 行数据');
    const head = (rows[0] || []).map((x) => String(x == null ? '' : x).trim());
    const labels = head.slice(1).filter(Boolean);
    const names = [], mat = [];
    for (let i = 1; i < rows.length; i++) {
      const r = rows[i] || [], g = String(r[0] == null ? '' : r[0]).trim();
      if (!g) continue;
      let gi = names.indexOf(g);
      if (gi < 0) { names.push(g); gi = names.length - 1; mat.push(labels.map(() => [])); }
      labels.forEach((_, j) => { const v = num(r[j + 1]); if (isFinite(v)) mat[gi][j].push(v); });
    }
    if (names.length < 2) throw new Error('至少要有 2 个分组');
    if (labels.length < 2) throw new Error('至少要有 2 个时间点');
    const numeric = labels.every((l) => isFinite(Number(l)));
    const xs = labels.map((l, i) => numeric ? Number(l) : i + 1);
    return { names, labels, xs, mat };
  }

  function compute(rows1, rows2, error, curvature) {
    if (!rows2 || rows2.length < 3) throw new Error('请先载入数据二（带状折线）');
    error = ['sem', 'sd', 'ci'].indexOf(error) >= 0 ? error : 'sem';
    curvature = isFinite(Number(curvature)) ? Math.max(-1, Math.min(1, Number(curvature))) : 0.5;
    const a = parse(rows1), b = parse(rows2);
    /* 行列一致性核对 */
    const rowSame = a.names.length === b.names.length && a.names.every((g, i) => g === b.names[i]);
    const colSame = a.labels.length === b.labels.length && a.labels.every((l, i) => l === b.labels[i]);
    function summary(t) {
      return {
        names: t.names, labels: t.labels, xs: t.xs,
        means: t.mat.map((row) => row.map((v) => v.length ? mean(v) : NaN)),
        errs: t.mat.map((row) => row.map((v) => errOf(v, error))),
      };
    }
    const bar = summary(a), band = summary(b);
    let gmax = 0;
    bar.means.forEach((row, i) => row.forEach((v, j) => { if (isFinite(v)) gmax = Math.max(gmax, v + bar.errs[i][j]); }));
    band.means.forEach((row, i) => row.forEach((v, j) => { if (isFinite(v)) gmax = Math.max(gmax, v + band.errs[i][j]); }));
    return { bar, band, error, curvature, rowSame, colSame, yTop: Math.ceil(gmax / 20) * 20 || 1,
      nObs: a.mat.reduce((s, row) => s + row.reduce((t, v) => t + v.length, 0), 0) };
  }

  /* Catmull-Rom 曲线（平滑后带状上下界与中线同法处理，避免错位） */
  function curvePath(pts, curv) {
    if (!pts.length) return '';
    if (curv <= 0 || pts.length < 3) return 'M' + pts.map((q) => r2(q[0]) + ' ' + r2(q[1])).join(' L');
    const tension = 0.5 + 0.5 * Math.min(1, curv);
    let d = 'M' + r2(pts[0][0]) + ' ' + r2(pts[0][1]);
    for (let i = 0; i < pts.length - 1; i++) {
      const p0 = pts[i - 1] || pts[i], p1 = pts[i], p2 = pts[i + 1], p3 = pts[i + 2] || p2;
      d += ' C' + r2(p1[0] + (p2[0] - p0[0]) / 6 * tension) + ' ' + r2(p1[1] + (p2[1] - p0[1]) / 6 * tension)
        + ' ' + r2(p2[0] - (p3[0] - p1[0]) / 6 * tension) + ' ' + r2(p2[1] - (p3[1] - p1[1]) / 6 * tension)
        + ' ' + r2(p2[0]) + ' ' + r2(p2[1]);
    }
    return d;
  }
  /* 对一条序列密集采样（折线线性、曲率>0 用 Catmull-Rom），中线/上下界同法处理 */
  function denseCurve(xs, ys, curv, n) {
    const out = [];
    const push = (x, y) => out.push([x, y]);
    if (curv <= 0 || xs.length < 3) {
      for (let i = 0; i < xs.length - 1; i++) {
        for (let s = 0; s < n; s++) {
          const t = s / n;
          push(xs[i] + (xs[i + 1] - xs[i]) * t, ys[i] + (ys[i + 1] - ys[i]) * t);
        }
      }
      push(xs[xs.length - 1], ys[ys.length - 1]);
      return out;
    }
    const tension = 0.5 + 0.5 * Math.min(1, curv);
    for (let i = 0; i < xs.length - 1; i++) {
      const p0 = ys[i - 1] == null ? ys[i] : ys[i - 1];
      const p1 = ys[i], p2 = ys[i + 1];
      const p3 = ys[i + 2] == null ? p2 : ys[i + 2];
      const c1y = p1 + (p2 - p0) / 6 * tension;
      const c2y = p2 - (p3 - p1) / 6 * tension;
      for (let s = 0; s < n; s++) {
        const t = s / n, u = 1 - t;
        const y = u * u * u * p1 + 3 * u * u * t * c1y + 3 * u * t * t * c2y + t * t * t * p2;
        push(xs[i] + (xs[i + 1] - xs[i]) * t, y);
      }
    }
    push(xs[xs.length - 1], ys[ys.length - 1]);
    return out;
  }

  function render(data, styleIn) {
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    if (!data || !data.bar) {
      return '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="60"><text x="10" y="35">无数据</text></svg>';
    }
    const W = Math.max(600, Number(st.width) || 900), H = Math.max(400, Number(st.height) || 600);
    const titleH = st.title ? Number(st.titleSize) + 10 : 0;
    const legendH = st.showLegend ? 28 : 10;
    const ml = 64, mr = 68, mt = titleH + 16, mb = 52 + (st.xTitle ? 16 : 0);
    const plotW = Math.max(200, W - ml - mr), plotH = Math.max(180, H - mt - mb - legendH);
    const xs = data.bar.xs, xLo = Math.min.apply(null, xs), xHi = Math.max.apply(null, xs);
    const xStep = (xs[1] - xs[0]) || 1;
    const xSpan = (xHi - xLo) || 1;
    const mapX = (x) => ml + (x - xLo + xStep * 0.6) / (xSpan + xStep * 1.2) * plotW;
    const mapY = (v) => mt + plotH - v / data.yTop * plotH;

    const p = [];
    p.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(family(st.font)) + '">');
    p.push('<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');
    if (st.title) {
      p.push('<text x="' + r2(W / 2) + '" y="' + r2(Number(st.titleSize) + 2) + '" font-size="'
        + st.titleSize + '" font-weight="600" fill="' + esc(st.titleColor) + '" text-anchor="middle">'
        + esc(st.title) + '</text>');
    }
    /* 网格与双轴刻度（两轴共用 0~yTop） */
    const stepY = data.yTop / 6;
    for (let v = 0; v <= data.yTop + 1e-9; v += stepY) {
      const y = r2(mapY(v));
      p.push('<line x1="' + ml + '" y1="' + y + '" x2="' + r2(ml + plotW) + '" y2="' + y
        + '" stroke="#F2F2F2" stroke-width="0.8"/>');
      p.push('<text x="' + (ml - 7) + '" y="' + r2(y + st.fontSize * 0.35) + '" font-size="'
        + st.fontSize + '" fill="#333" text-anchor="end">' + esc(String(Number(v.toFixed(2)))) + '</text>');
      p.push('<text x="' + r2(ml + plotW + 7) + '" y="' + r2(y + st.fontSize * 0.35) + '" font-size="'
        + st.fontSize + '" fill="#333">' + esc(String(Number(v.toFixed(2)))) + '</text>');
    }
    p.push('<line x1="' + ml + '" y1="' + r2(mapY(0)) + '" x2="' + r2(ml + plotW) + '" y2="'
      + r2(mapY(0)) + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');
    p.push('<line x1="' + ml + '" y1="' + mt + '" x2="' + ml + '" y2="' + r2(mapY(0))
      + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');
    p.push('<line x1="' + r2(ml + plotW) + '" y1="' + mt + '" x2="' + r2(ml + plotW)
      + '" y2="' + r2(mapY(0)) + '" stroke="' + esc(st.axisColor) + '" stroke-width="1"/>');
    /* X 刻度 */
    data.bar.labels.forEach((l, i) => {
      if (i % 2 && i !== data.bar.labels.length - 1) return;
      const cx = r2(mapX(xs[i]));
      p.push('<text x="' + cx + '" y="' + r2(mapY(0) + st.labelSize + 12) + '" font-size="'
        + st.labelSize + '" fill="#222" text-anchor="middle">' + esc(l) + '</text>');
    });

    /* 带状折线（右轴）先画，柱状盖在其上 */
    data.band.names.forEach((g, gi) => {
      const color = st.colors[gi % st.colors.length];
      const mid = data.band.means[gi], err = data.band.errs[gi];
      const hi = mid.map((v, j) => v + err[j]), lo = mid.map((v, j) => v - err[j]);
      const dHi = denseCurve(xs, hi, st.curvature, 8).map((q) => [mapX(q[0]), mapY(q[1])]);
      const dLo = denseCurve(xs, lo, st.curvature, 8).map((q) => [mapX(q[0]), mapY(q[1])]);
      let d = 'M' + dHi.map((q) => r2(q[0]) + ' ' + r2(q[1])).join(' L');
      d += ' L' + dLo.slice().reverse().map((q) => r2(q[0]) + ' ' + r2(q[1])).join(' L') + ' Z';
      p.push('<path d="' + d + '" fill="' + esc(color) + '" fill-opacity="' + Number(st.bandAlpha)
        + '" stroke="none"/>');
      const dMid = denseCurve(xs, mid, st.curvature, 8).map((q) => [mapX(q[0]), mapY(q[1])]);
      p.push('<path d="M' + dMid.map((q) => r2(q[0]) + ' ' + r2(q[1])).join(' L')
        + '" fill="none" stroke="' + esc(color) + '" stroke-width="' + st.bandLineWidth + '"/>');
    });

    /* 柱状（左轴）：柱宽与偏移用像素单位（mapX 已把数据坐标转成像素） */
    const pxPerUnit = plotW / (xSpan + xStep * 1.2);
    const bw = pxPerUnit * xStep * Number(st.barWidth) / data.bar.names.length;
    data.bar.names.forEach((g, gi) => {
      const color = st.colors[gi % st.colors.length];
      data.bar.labels.forEach((_, j) => {
        const v = data.bar.means[gi][j];
        if (!isFinite(v)) return;
        const cx = mapX(xs[j]) + (gi - (data.bar.names.length - 1) / 2) * bw;
        const yv = r2(mapY(v));
        p.push('<rect x="' + r2(cx - bw / 2) + '" y="' + yv + '" width="' + r2(bw) + '" height="'
          + r2(mapY(0) - yv) + '" fill="' + esc(color) + '" stroke="#555555" stroke-width="'
          + st.barLineWidth + '"/>');
        const topY = r2(mapY(v + data.bar.errs[gi][j]));
        const botY = r2(mapY(Math.max(0, v - data.bar.errs[gi][j])));
        p.push('<line x1="' + r2(cx) + '" y1="' + topY + '" x2="' + r2(cx) + '" y2="' + botY
          + '" stroke="#333333" stroke-width="' + st.errorWidth + '"/>');
        const cap = Number(st.capSize);
        p.push('<line x1="' + r2(cx - cap) + '" y1="' + topY + '" x2="' + r2(cx + cap)
          + '" y2="' + topY + '" stroke="#333333" stroke-width="' + st.errorWidth + '"/>');
        p.push('<line x1="' + r2(cx - cap) + '" y1="' + botY + '" x2="' + r2(cx + cap)
          + '" y2="' + botY + '" stroke="#333333" stroke-width="' + st.errorWidth + '"/>');
      });
    });

    /* 轴标题与图例 */
    if (st.xTitle) p.push('<text x="' + r2(ml + plotW / 2) + '" y="' + (H - 6)
      + '" font-size="' + st.labelSize + '" fill="#222" text-anchor="middle">' + esc(st.xTitle) + '</text>');
    if (st.leftYTitle) {
      const ty = mt + plotH / 2;
      p.push('<text x="' + (ml - 48) + '" y="' + r2(ty) + '" font-size="' + st.labelSize
        + '" fill="#222" text-anchor="middle" transform="rotate(-90,' + (ml - 48) + ',' + r2(ty) + ')">'
        + esc(st.leftYTitle) + '</text>');
    }
    if (st.rightYTitle) {
      const ty = mt + plotH / 2;
      p.push('<text x="' + r2(ml + plotW + 50) + '" y="' + r2(ty) + '" font-size="' + st.labelSize
        + '" fill="#222" text-anchor="middle" transform="rotate(90,' + r2(ml + plotW + 50) + ',' + r2(ty) + ')">'
        + esc(st.rightYTitle) + '</text>');
    }
    if (st.showLegend) {
      const lx = r2(ml + plotW - 40), ly = mt + 12;
      data.bar.names.forEach((g, gi) => {
        const y = ly + gi * 19;
        p.push('<rect x="' + lx + '" y="' + r2(y - 8) + '" width="11" height="11" fill="'
          + esc(st.colors[gi % st.colors.length]) + '" stroke="#555555" stroke-width="0.5"/>');
        p.push('<text x="' + r2(lx + 15) + '" y="' + r2(y + 1) + '" font-size="' + st.legendSize
          + '" fill="#222">' + esc(g) + '</text>');
      });
    }
    p.push('</svg>');
    return p.join('');
  }

  root.ERRBANDBAR = { DEFAULT_STYLE, compute, render };
})(window);
