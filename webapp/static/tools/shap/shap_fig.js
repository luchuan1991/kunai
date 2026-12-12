/* SHAP 五种视图：蜂巢图 / 条形图 / 依赖图 / 瀑布力图 / 力图
 *
 * 一张图回答一个问题
 * -----------------
 * 蜂巢图  —— 变量层面：每个变量的影响有多大、方向是否一致、有没有双峰；
 * 条形图  —— 排序：mean|SHAP| 前几名是谁，适合放进正文；
 * 依赖图  —— 形状：这个变量的取值怎么影响预测，是非线性还是阈值效应；
 * 瀑布图  —— 个体：这一个病人为什么被判成高风险，从基准到他的预测值怎么走；
 * 力图    —— 个体（紧凑版）：一屏内看清正负贡献，适合放在病例讨论的图注里。
 *
 * 所有图都输出纯 SVG 字符串，与平台其它卡片一样走 VExport 导出 PNG/PDF/TIFF。
 */
(function (root) {
  'use strict';

  const C = {
    pos: '#F0B429',        // 正贡献（黄）
    neg: '#8E2C5B',        // 负贡献（紫）
    posSoft: '#FBE3A6',
    negSoft: '#D3A9BE',
    ink: '#1c2230',
    ink2: '#4b5563',
    mute: '#8b94a5',
    grid: '#e6e9f0',
    axis: '#c9d0dd',
  };

  const PALETTE = ['#2C8C7C', '#E08A3C', '#4C72B0', '#9B6BA8', '#C46A6A', '#7FA05B', '#D8B44A', '#4F9AA8'];

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }

  function famOf(f) {
    const m = {
      Arial: 'Arial, Helvetica, sans-serif',
      Times: "'Times New Roman', Times, serif",
      Georgia: 'Georgia, serif',
      SimHei: "SimHei, 'Microsoft YaHei', sans-serif",
      'Microsoft YaHei': "'Microsoft YaHei', 'PingFang SC', sans-serif",
    };
    return m[f] || m.Arial;
  }

  function textW(s, size) {
    let w = 0;
    const str = String(s == null ? '' : s);
    for (let i = 0; i < str.length; i++) w += str.charCodeAt(i) > 0x2e80 ? size : size * 0.56;
    return w;
  }

  function fmt(v, d) {
    if (!isFinite(v)) return '—';
    const s = (+v).toFixed(d == null ? 3 : d);
    return s.replace(/(\.\d*?)0+$/, '$1').replace(/\.$/, '');
  }

  /* 数值 → 颜色：coolwarm 三停（蓝–近白–红）。SHAP 的常规配色，
   * 读者不需要看图例就知道"红=取值大"。 */
  function cool(t) {
    t = Math.max(0, Math.min(1, t));
    /* 中点不能太白：白底上中间的样本会直接消失（shap 官方也踩过这个坑） */
    const stops = [[59, 76, 192], [196, 196, 196], [180, 4, 38]];
    const seg = t < 0.5 ? 0 : 1;
    const u = t < 0.5 ? t / 0.5 : (t - 0.5) / 0.5;
    const a = stops[seg], b = stops[seg + 1];
    const c = a.map((v, i) => Math.round(v + (b[i] - v) * u));
    return 'rgb(' + c.join(',') + ')';
  }

  function niceStep(span, count) {
    if (!(span > 0)) return 1;
    const raw = span / Math.max(2, count);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const n = raw / mag;
    return (n <= 1 ? 1 : n <= 2 ? 2 : n <= 5 ? 5 : 10) * mag;
  }

  function tickDec(ticks) {
    const step = ticks.length > 1 ? ticks[1] - ticks[0] : 1;
    return Math.max(0, Math.min(3, -Math.floor(Math.log10(step) + 1e-9)));
  }

  function ticksIn(lo, hi, count) {
    const step = niceStep(hi - lo, count || 5);
    const out = [];
    for (let v = Math.ceil(lo / step - 1e-9) * step; v <= hi + 1e-9; v += step) out.push(+v.toFixed(10));
    if (!out.length) out.push(lo, hi);
    return out;
  }

  function head(W, H, st, font, sub) {
    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(font) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="' + esc(st.bg || '#ffffff') + '"/>');
    let top = 8;
    const ts = +st.titleSize || 15;
    if (st.title) {
      out.push('<text x="' + (W / 2) + '" y="' + (top + ts) + '" font-size="' + ts
        + '" text-anchor="middle" fill="' + esc(st.titleColor || C.ink) + '"'
        + (st.titleBold === false ? '' : ' font-weight="700"') + '>' + esc(st.title) + '</text>');
      top += ts + 8;
    }
    if (sub) {
      out.push('<text x="' + (W / 2) + '" y="' + (top + 10) + '" font-size="10.5" text-anchor="middle" fill="'
        + esc(st.subColor || C.mute) + '">' + esc(sub) + '</text>');
      top += 16;
    }
    return { out, top: top + 6 };
  }

  function wrap(W, H, out) {
    out.push('</svg>');
    return out.join('');
  }

  function tx(x, y, s, o) {
    o = o || {};
    return '<text x="' + x.toFixed(1) + '" y="' + y.toFixed(1) + '" font-size="' + (o.size || 11)
      + '" fill="' + esc(o.fill || C.ink2) + '"' + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + (o.weight ? ' font-weight="' + o.weight + '"' : '') + '>' + esc(s) + '</text>';
  }

  /* 特征显示值：分类列用原始标签，连续列按小数位截断 */
  function dispOf(R, j, i) {
    const d = R.display[j] ? R.display[j][i] : R.cols[j][i];
    if (R.cat[j]) return String(d);
    const v = +d;
    return Math.abs(v) >= 100 ? v.toFixed(0) : (Math.abs(v) >= 10 ? v.toFixed(1) : v.toFixed(2));
  }

  function valColor(R, j, i) {
    if (R.cat[j]) {
      const lv = R.levels[j] || [];
      const idx = Math.max(0, lv.indexOf(String(R.display[j][i])));
      return PALETTE[idx % PALETTE.length];
    }
    const col = R.cols[j];
    let lo = Infinity, hi = -Infinity;
    for (let k = 0; k < R.n; k++) { const v = col[k]; if (v < lo) lo = v; if (v > hi) hi = v; }
    const t = hi > lo ? (col[i] - lo) / (hi - lo) : 0.5;
    return cool(t);
  }

  /* ============================ 蜂巢图 ============================ */
  function beeswarm(R, st) {
    const W = Math.max(420, Math.round(+st.width || 820));
    const H = Math.max(280, Math.round(+st.height || 520));
    const font = famOf(st.font);
    const sub = st.subtitle || ('按 mean|SHAP| 排序，颜色 = 该特征的取值（红大蓝小）');
    const h = head(W, H, st, font, sub);
    const out = h.out;
    const p = R.p;
    const keep = R.order.slice(0, Math.max(3, Math.min(p, +st.topN || p)));
    const k = keep.length;

    let lo = 0, hi = 0;
    keep.forEach((j) => {
      for (let i = 0; i < R.n; i++) {
        const v = R.phi[i * p + j];
        if (v < lo) lo = v;
        if (v > hi) hi = v;
      }
    });
    const pad = (hi - lo) * 0.06 || 0.01;
    lo -= pad; hi += pad;

    const maxLab = keep.reduce((m, j) => Math.max(m, textW(R.names[j], +st.labelSize || 11)), 0);
    const leftW = Math.min(W * 0.3, maxLab + 16);
    const rightW = st.showLegend === false ? 16 : 86;
    const bottom = 46;
    const top = h.top + 8;
    const plotW = W - leftW - rightW;
    const plotH = H - top - bottom;
    if (plotW < 80 || plotH < 40) return wrap(W, H, out);
    const rowH = plotH / k;
    const sx = (v) => leftW + ((v - lo) / (hi - lo)) * plotW;
    const ps = Math.max(2, Math.min(6, +st.pointSize || 3.4));

    // 纵向网格与刻度
    const ticks = ticksIn(lo, hi, 5);
    const tdec = ticks.length > 1 ? Math.max(0, Math.min(3, -Math.floor(Math.log10(ticks[1] - ticks[0]) + 1e-9))) : 2;
    ticks.forEach((v) => {
      out.push('<line x1="' + sx(v).toFixed(1) + '" y1="' + top + '" x2="' + sx(v).toFixed(1) + '" y2="'
        + (top + plotH) + '" stroke="' + (Math.abs(v) < 1e-12 ? '#b9c1cd' : C.grid) + '"'
        + (Math.abs(v) < 1e-12 ? ' stroke-dasharray="4 3"' : '') + '/>');
      out.push(tx(sx(v), top + plotH + 16, v.toFixed(tdec), { size: +st.axisSize || 10, anchor: 'middle', fill: C.mute }));
    });

    // 每个特征：按 SHAP 值分箱后箱内均布，做出"密度"的观感
    keep.forEach((j, row) => {
      const cy = top + rowH * row + rowH / 2;
      const pts = [];
      for (let i = 0; i < R.n; i++) pts.push({ i, v: R.phi[i * p + j] });
      pts.sort((a, b) => a.v - b.v);
      const binW = (hi - lo) / 46 || 1;
      let b0 = 0;
      while (b0 < pts.length) {
        const bin = Math.floor((pts[b0].v - lo) / binW);
        let b1 = b0;
        while (b1 < pts.length && Math.floor((pts[b1].v - lo) / binW) === bin) b1++;
        const cnt = b1 - b0;
        const span = Math.min(rowH * 0.86, ps * 2.6 * Math.sqrt(cnt));
        for (let q = b0; q < b1; q++) {
          const t = cnt === 1 ? 0.5 : (q - b0) / (cnt - 1);
          const oy = (t - 0.5) * span;
          out.push('<circle cx="' + sx(pts[q].v).toFixed(1) + '" cy="' + (cy + oy).toFixed(1)
            + '" r="' + ps + '" fill="' + valColor(R, j, pts[q].i) + '" opacity="' + (+st.alpha || 0.82)
            + '"><title>' + esc(R.names[j] + '=' + dispOf(R, j, pts[q].i) + '  SHAP=' + fmt(pts[q].v, 3)) + '</title></circle>');
        }
        b0 = b1;
      }
      out.push(tx(leftW - 8, cy + 3.8, R.names[j], { size: +st.labelSize || 11, anchor: 'end', fill: C.ink }));
    });

    // 零线
    out.push('<line x1="' + leftW + '" y1="' + top + '" x2="' + leftW + '" y2="' + (top + plotH)
      + '" stroke="' + C.axis + '"/>');
    out.push(tx(leftW + plotW / 2, H - 8, st.xLabel || 'SHAP value（对预测值的贡献）', {
      size: (+st.axisSize || 10) + 0.5, anchor: 'middle', fill: C.ink2,
    }));

    // 色标
    if (st.showLegend !== false) {
      const gx = W - rightW + 14;
      const gy = top + 4;
      const gh = Math.min(110, plotH * 0.4);
      const gradId = 'shapcool';
      out.push('<defs><linearGradient id="' + gradId + '" x1="0" y1="1" x2="0" y2="0">'
        + '<stop offset="0" stop-color="' + cool(0) + '"/><stop offset="0.5" stop-color="' + cool(0.5) + '"/>'
        + '<stop offset="1" stop-color="' + cool(1) + '"/></linearGradient></defs>');
      out.push('<text x="' + gx + '" y="' + (gy - 4) + '" font-size="9" fill="' + C.mute + '">特征值</text>');
      out.push('<rect x="' + gx + '" y="' + gy + '" width="10" height="' + gh + '" fill="url(#' + gradId + ')"/>');
      out.push(tx(gx + 14, gy + 9, '高', { size: 9, fill: C.mute }));
      out.push(tx(gx + 14, gy + gh, '低', { size: 9, fill: C.mute }));
      out.push(tx(gx, gy + gh + 22, '点 = 一个样本', { size: 9, fill: C.mute }));
    }
    return wrap(W, H, out);
  }

  /* ============================ 条形图 ============================ */
  function bar(R, st) {
    const W = Math.max(400, Math.round(+st.width || 760));
    const H = Math.max(240, Math.round(+st.height || 470));
    const font = famOf(st.font);
    const h = head(W, H, st, font, st.subtitle || 'mean(|SHAP value|)：该特征平均把预测推动多少');
    const out = h.out;
    const p = R.p;
    const keep = R.order.slice(0, Math.max(3, Math.min(p, +st.topN || p)));
    const k = keep.length;
    const maxV = Math.max.apply(null, keep.map((j) => R.meanAbs[j])) || 1;

    const maxLab = keep.reduce((m, j) => Math.max(m, textW(R.names[j], +st.labelSize || 11)), 0);
    const leftW = Math.min(W * 0.32, maxLab + 14);
    const rightW = 62;
    const top = h.top + 6;
    const bottom = 40;
    const plotW = W - leftW - rightW;
    const plotH = H - top - bottom;
    const rowH = plotH / k;
    const barH = Math.max(6, Math.min(34, rowH * 0.62));
    const sx = (v) => leftW + (v / maxV) * plotW;

    const ticks = ticksIn(0, maxV, 4);
    const tdec = ticks.length > 1 ? Math.max(0, Math.min(3, -Math.floor(Math.log10(ticks[1] - ticks[0]) + 1e-9))) : 2;
    ticks.forEach((v) => {
      out.push('<line x1="' + sx(v).toFixed(1) + '" y1="' + top + '" x2="' + sx(v).toFixed(1) + '" y2="'
        + (top + plotH) + '" stroke="' + C.grid + '"/>');
      out.push(tx(sx(v), top + plotH + 15, v.toFixed(tdec), { size: +st.axisSize || 10, anchor: 'middle', fill: C.mute }));
    });

    const col = st.barColor || '#E0546E';
    keep.forEach((j, row) => {
      const cy = top + rowH * row + rowH / 2;
      const w = Math.max(1, sx(R.meanAbs[j]) - leftW);
      out.push('<rect x="' + leftW + '" y="' + (cy - barH / 2).toFixed(1) + '" width="' + w.toFixed(1)
        + '" height="' + barH.toFixed(1) + '" rx="1.5" fill="' + esc(col) + '" opacity="0.9"/>');
      out.push(tx(leftW + w + 6, cy + 3.6, fmt(R.meanAbs[j], 3), { size: (+st.axisSize || 10) - 0.5, fill: C.ink2 }));
      out.push(tx(leftW - 8, cy + 3.8, R.names[j], { size: +st.labelSize || 11, anchor: 'end', fill: C.ink }));
    });

    out.push('<line x1="' + leftW + '" y1="' + top + '" x2="' + leftW + '" y2="' + (top + plotH)
      + '" stroke="' + C.axis + '"/>');
    out.push(tx(leftW + plotW / 2, H - 8, st.xLabel || 'mean |SHAP value|', {
      size: (+st.axisSize || 10) + 0.5, anchor: 'middle', fill: C.ink2,
    }));
    return wrap(W, H, out);
  }

  /* ============================ 依赖图 ============================ */
  function dependence(R, st) {
    const W = Math.max(420, Math.round(+st.width || 780));
    const H = Math.max(300, Math.round(+st.height || 500));
    const font = famOf(st.font);
    const p = R.p;
    const j = Math.max(0, Math.min(p - 1, st.depFeature == null ? R.order[0] : +st.depFeature));

    /* 交互特征：与 j 的相关性最强的另一个特征（连续用 |r|，分类用方差解释比例粗算）。
     * shapviz 的默认就是这种行为——依赖图上的颜色本身就在提示交互项。 */
    let jc = -1, best = -1;
    for (let k = 0; k < p; k++) {
      if (k === j) continue;
      let m = Math.abs(pearson(R.cols[j], R.cols[k], R.n));
      if (!isFinite(m)) m = 0;
      if (m > best) { best = m; jc = k; }
    }
    if (st.depColorBy != null && st.depColorBy !== 'auto' && +st.depColorBy >= 0) jc = +st.depColorBy;
    const h = head(W, H, st, font, st.subtitle || (jc >= 0
      ? '横轴 ' + R.names[j] + '，颜色 = ' + R.names[jc] + '（与它相关性最强）'
      : '横轴 ' + R.names[j]));
    const out = h.out;

    const xs = [], ys = [];
    for (let i = 0; i < R.n; i++) {
      xs.push(R.cols[j][i]);
      ys.push(R.phi[i * p + j]);
    }
    let xlo = Math.min.apply(null, xs), xhi = Math.max.apply(null, xs);
    let ylo = Math.min.apply(null, ys), yhi = Math.max.apply(null, ys);
    if (!(xhi > xlo)) { xhi = xlo + 1; xlo -= 0.5; }
    const xp = (xhi - xlo) * 0.06, yp = (yhi - ylo) * 0.08 || 0.01;
    xlo -= xp; xhi += xp; ylo -= yp; yhi += yp;

    const leftW = 62, rightW = st.showLegend === false ? 18 : 80, top = h.top + 6, bottom = 52;
    const plotW = W - leftW - rightW;
    const plotH = H - top - bottom;
    const sx = (v) => leftW + ((v - xlo) / (xhi - xlo)) * plotW;
    const sy = (v) => top + plotH - ((v - ylo) / (yhi - ylo)) * plotH;

    /* 分类变量只有 1/2 两个水平，画 1.5 这种刻度没有意义，直接用实际水平 */
    const cats = R.cat[j] ? Array.from(new Set(Array.from({ length: R.n }, (_, i) => R.cols[j][i]))).sort((a, b) => a - b) : null;
    const xt = cats || ticksIn(xlo, xhi, 5);
    const yt = ticksIn(ylo, yhi, 5);
    const xd = tickDec(xt), yd = tickDec(yt);
    xt.forEach((v) => {
      out.push('<line x1="' + sx(v).toFixed(1) + '" y1="' + top + '" x2="' + sx(v).toFixed(1) + '" y2="'
        + (top + plotH) + '" stroke="' + C.grid + '"/>');
      const lab = cats ? (R.levels[j] && R.levels[j][cats.indexOf(v)] != null
        ? R.levels[j][cats.indexOf(v)] : String(v)) : v.toFixed(xd);
      out.push(tx(sx(v), top + plotH + 15, lab, { size: +st.axisSize || 10, anchor: 'middle', fill: C.mute }));
    });
    yt.forEach((v) => {
      out.push('<line x1="' + leftW + '" y1="' + sy(v).toFixed(1) + '" x2="' + (leftW + plotW) + '" y2="'
        + sy(v).toFixed(1) + '" stroke="' + C.grid + '"/>');
      out.push(tx(leftW - 8, sy(v) + 3.5, v.toFixed(yd), { size: +st.axisSize || 10, anchor: 'end', fill: C.mute }));
    });
    out.push('<line x1="' + leftW + '" y1="' + sy(0).toFixed(1) + '" x2="' + (leftW + plotW) + '" y2="'
      + sy(0).toFixed(1) + '" stroke="#b9c1cd" stroke-dasharray="4 3"/>');

    const ps = Math.max(2, Math.min(7, +st.pointSize || 4));
    for (let i = 0; i < R.n; i++) {
      let cx = sx(xs[i]);
      if (R.cat[j]) {
        // 分类特征：同值样本横向散开，否则全叠在一条竖线上
        const rnd = ((i * 2654435761) % 1000) / 1000 - 0.5;
        cx += rnd * 18;
      }
      const col = jc >= 0 ? valColor(R, jc, i) : '#4C72B0';
      out.push('<circle cx="' + cx.toFixed(1) + '" cy="' + sy(ys[i]).toFixed(1) + '" r="' + ps
        + '" fill="' + col + '" opacity="' + (+st.alpha || 0.8) + '"><title>'
        + esc(R.names[j] + '=' + dispOf(R, j, i) + (jc >= 0 ? '，' + R.names[jc] + '=' + dispOf(R, jc, i) : '')
          + '  SHAP=' + fmt(ys[i], 3)) + '</title></circle>');
    }

    out.push('<line x1="' + leftW + '" y1="' + top + '" x2="' + leftW + '" y2="' + (top + plotH)
      + '" stroke="' + C.axis + '"/>');
    out.push(tx(leftW + plotW / 2, H - 26, R.names[j], { size: (+st.axisSize || 10) + 1, anchor: 'middle', fill: C.ink }));
    out.push('<text transform="translate(14,' + (top + plotH / 2) + ') rotate(-90)" font-size="'
      + ((+st.axisSize || 10) + 0.5) + '" text-anchor="middle" fill="' + C.ink2 + '">SHAP value</text>');
    if (jc >= 0 && st.showLegend !== false) {
      out.push(tx(W - rightW + 12, top + 2, '颜色：' + R.names[jc], { size: 8.5, fill: C.mute }));
      out.push('<rect x="' + (W - rightW + 12) + '" y="' + (top + 16) + '" width="10" height="66" fill="url(#shapdep)"/>');
      out.push('<defs><linearGradient id="shapdep" x1="0" y1="1" x2="0" y2="0">'
        + '<stop offset="0" stop-color="' + cool(0) + '"/><stop offset="0.5" stop-color="' + cool(0.5) + '"/>'
        + '<stop offset="1" stop-color="' + cool(1) + '"/></linearGradient></defs>');
      out.push(tx(W - rightW + 26, top + 24, '高', { size: 9, fill: C.mute }));
      out.push(tx(W - rightW + 26, top + 80, '低', { size: 9, fill: C.mute }));
    }
    return wrap(W, H, out);
  }

  function pearson(a, b, n) {
    let sa = 0, sb = 0, saa = 0, sbb = 0, sab = 0;
    for (let i = 0; i < n; i++) {
      sa += a[i]; sb += b[i]; saa += a[i] * a[i]; sbb += b[i] * b[i]; sab += a[i] * b[i];
    }
    const cov = sab / n - (sa / n) * (sb / n);
    const va = saa / n - (sa / n) ** 2;
    const vb = sbb / n - (sb / n) ** 2;
    return va > 0 && vb > 0 ? cov / Math.sqrt(va * vb) : 0;
  }

  /* ============================ 瀑布力图 ============================ */
  function waterfall(R, st) {
    const W = Math.max(460, Math.round(+st.width || 800));
    const H = Math.max(320, Math.round(+st.height || 520));
    const font = famOf(st.font);
    const p = R.p;
    const i = Math.max(0, Math.min(R.n - 1, st.sampleIdx == null ? 0 : +st.sampleIdx));
    const items = [];
    for (let j = 0; j < p; j++) items.push({ j, v: R.phi[i * p + j] });
    items.sort((a, b) => Math.abs(b.v) - Math.abs(a.v));
    const keep = items.slice(0, Math.max(3, Math.min(p, +st.topN || 9)));
    const rest = items.slice(keep.length);
    if (rest.length) {
      keep.push({ j: -1, v: rest.reduce((s, x) => s + x.v, 0), rest: rest.length });
    }

    const f = R.pred[i];
    const h = head(W, H, st, font, st.subtitle || ('样本 #' + (i + 1) + '：从基准值 E[f(x)] 走到他的 f(x)'));
    const out = h.out;
    const k = keep.length;

    // 累计路径
    let acc = R.base;
    const segs = [];
    keep.forEach((it) => {
      const from = acc, to = acc + it.v;
      segs.push({ j: it.j, v: it.v, from: Math.min(from, to), to: Math.max(from, to), a: from, b: to, rest: it.rest });
      acc = to;
    });
    /* 范围必须覆盖所有段的端点：中间某一步可能越过终点（先抬高再拉平），
     * 只取 min(base,f,末值) 会让条画到画布外面去。 */
    let lo = Math.min(R.base, f), hi = Math.max(R.base, f);
    segs.forEach((sg) => { lo = Math.min(lo, sg.from); hi = Math.max(hi, sg.to); });
    const pad = (hi - lo) * 0.12 || 0.01;
    lo -= pad; hi += pad;

    const maxLab = keep.reduce((m, it) => {
      const nm = it.j < 0 ? (it.rest + ' other features') : (R.names[it.j] + ' = ' + dispOf(R, it.j, i));
      return Math.max(m, textW(nm, +st.labelSize || 10.5));
    }, 0);
    const leftW = Math.min(W * 0.34, maxLab + 16);
    const rightW = 60;
    const top = h.top + 10;
    const bottom = 56;
    const plotW = W - leftW - rightW;
    const plotH = H - top - bottom;
    const rowH = plotH / k;
    const barH = Math.max(8, Math.min(30, rowH * 0.56));
    const sx = (v) => leftW + ((v - lo) / (hi - lo)) * plotW;

    const ticks = ticksIn(lo, hi, 4);
    const td = tickDec(ticks);
    ticks.forEach((v) => {
      out.push('<line x1="' + sx(v).toFixed(1) + '" y1="' + top + '" x2="' + sx(v).toFixed(1) + '" y2="'
        + (top + plotH) + '" stroke="' + C.grid + '"/>');
      out.push(tx(sx(v), top + plotH + 16, v.toFixed(td), { size: +st.axisSize || 10, anchor: 'middle', fill: C.mute }));
    });

    keep.forEach((it, row) => {
      const cy = top + rowH * row + rowH / 2;
      const s = segs[row];
      const col = it.v >= 0 ? C.pos : C.neg;
      const x1 = sx(s.from), x2 = sx(s.to);
      out.push('<rect x="' + x1.toFixed(1) + '" y="' + (cy - barH / 2).toFixed(1) + '" width="'
        + Math.max(1, x2 - x1).toFixed(1) + '" height="' + barH.toFixed(1) + '" rx="1.5" fill="' + col
        + '" opacity="0.92"><title>' + esc((it.j < 0 ? '其余 ' + it.rest + ' 个特征合计' : R.names[it.j])
          + '：SHAP ' + fmt(it.v, 3)) + '</title></rect>');
      // 段内标数值（窄段标在右侧）
      const label = (it.v > 0 ? '+' : '') + fmt(it.v, 3);
      const wide = (x2 - x1) > textW(label, 9.5) + 8;
      out.push(tx(wide ? (x1 + x2) / 2 : x2 + 4, cy + 3.4, label, {
        size: 9.5, anchor: wide ? 'middle' : 'start', fill: wide ? '#ffffff' : C.ink2,
        weight: wide ? '600' : '',
      }));
      const nm = it.j < 0 ? ('其余 ' + it.rest + ' 个特征') : (R.names[it.j] + ' = ' + dispOf(R, it.j, i));
      out.push(tx(leftW - 8, cy + 3.6, nm, { size: +st.labelSize || 10.5, anchor: 'end', fill: C.ink }));
      /* 阶梯连线：上一段的终点就是这一段的起点，虚线把它们连起来，
       * 才看得出"从基准一路加过来"的过程，而不是六根互不相干的条。 */
      if (row > 0) {
        const px = sx(segs[row - 1].b);
        out.push('<line x1="' + px.toFixed(1) + '" y1="' + (cy - rowH + barH / 2) + '" x2="' + px.toFixed(1)
          + '" y2="' + (cy - barH / 2) + '" stroke="#b9c1cd" stroke-dasharray="2 2"/>');
      }
    });

    // 基准线与终点
    out.push('<line x1="' + sx(R.base).toFixed(1) + '" y1="' + (top - 4) + '" x2="' + sx(R.base).toFixed(1)
      + '" y2="' + (top + plotH) + '" stroke="#7b8794" stroke-dasharray="4 3"/>');
    out.push(tx(sx(R.base), top - 8, 'E[f(x)]=' + fmt(R.base, 3), { size: 9.5, anchor: 'middle', fill: '#7b8794' }));
    out.push(tx(sx(f), top + plotH + 32, 'f(x)=' + fmt(f, 3), { size: 10, anchor: 'middle', fill: C.ink, weight: '600' }));
    out.push('<line x1="' + leftW + '" y1="' + (top + plotH) + '" x2="' + (leftW + plotW) + '" y2="'
      + (top + plotH) + '" stroke="' + C.axis + '"/>');
    out.push(tx(leftW + plotW / 2, H - 8, st.xLabel || '模型输出（风险分数 / 概率）', {
      size: (+st.axisSize || 10) + 0.5, anchor: 'middle', fill: C.ink2,
    }));
    return wrap(W, H, out);
  }

  /* ============================ 力图 ============================ */
  /* 标准 force 布局：基准值 E[f(x)] 立在中间，正贡献向右堆、负贡献向左堆，
   * f(x) 落在"净值"的位置（通常压在正段内部）——这正是 shap 的 force plot 读法。
   * 段太长时尾部合并成 "k other features"，否则名字会糊在一起。 */
  function force(R, st) {
    const W = Math.max(460, Math.round(+st.width || 820));
    /* 力图是横条，内容只需 150–200px 高；跟着 520 的画布走会在下半留一大片空白，
     * 所以这里把高度压到 280 以内（用户仍可在图形设置里改，超过也按 280 算）。 */
    const H = Math.max(190, Math.min(280, Math.round(+st.height || 220)));
    const font = famOf(st.font);
    const p = R.p;
    const i = Math.max(0, Math.min(R.n - 1, st.sampleIdx == null ? 0 : +st.sampleIdx));
    const f = R.pred[i];
    const items = [];
    for (let j = 0; j < p; j++) items.push({ j, v: R.phi[i * p + j] });
    items.sort((a, b) => Math.abs(b.v) - Math.abs(a.v));
    const topN = Math.max(2, Math.min(p, +st.topN || 6));
    const keep = items.slice(0, topN);
    const rest = items.slice(topN);
    const restSum = rest.reduce((s, x) => s + x.v, 0);

    const h = head(W, H, st, font, st.subtitle || ('样本 #' + (i + 1) + '：黄=推高，紫=拉低，从 E[f(x)] 到 f(x)'));
    const out = h.out;

    const pos = keep.filter((x) => x.v > 0).sort((a, b) => b.v - a.v);
    const neg = keep.filter((x) => x.v < 0).sort((a, b) => a.v - b.v);
    const posSum = pos.reduce((s, x) => s + x.v, 0) + Math.max(0, restSum);
    const negSum = neg.reduce((s, x) => s + Math.abs(x.v), 0) + Math.max(0, -restSum);
    const total = posSum + negSum || 1;

    const marginL = 26, marginR = 26;
    const usable = W - marginL - marginR;
    const baseX = marginL + (negSum / total) * usable;
    const barH = Math.max(20, Math.min(46, +st.barH || 32));
    const cy = h.top + Math.max(46, (H - h.top - 46) * 0.5);
    const unit = usable / total;

    const segs = [];
    let xl = baseX;
    neg.forEach((it) => {
      const w = Math.abs(it.v) * unit;
      segs.push({ x1: xl - w, x2: xl, v: it.v, color: C.neg, label: R.names[it.j] + '=' + dispOf(R, it.j, i) });
      xl -= w;
    });
    if (restSum < 0) {
      const w = -restSum * unit;
      segs.push({ x1: xl - w, x2: xl, v: restSum, color: C.negSoft, label: rest.length + ' other features' });
      xl -= w;
    }
    let xr = baseX;
    pos.forEach((it) => {
      const w = it.v * unit;
      segs.push({ x1: xr, x2: xr + w, v: it.v, color: C.pos, label: R.names[it.j] + '=' + dispOf(R, it.j, i) });
      xr += w;
    });
    if (restSum > 0) {
      const w = restSum * unit;
      segs.push({ x1: xr, x2: xr + w, v: restSum, color: C.posSoft, label: rest.length + ' other features' });
      xr += w;
    }

    segs.sort((a, b) => a.x1 - b.x1).forEach((s) => {
      const w = s.x2 - s.x1;
      out.push('<rect x="' + s.x1.toFixed(1) + '" y="' + (cy - barH / 2 + 4) + '" width="'
        + Math.max(1, w).toFixed(1) + '" height="' + (barH - 8) + '" fill="' + s.color
        + '" opacity="0.93"><title>' + esc(s.label + '：' + fmt(s.v, 3)) + '</title></rect>');
      /* 阈值按"放得下"定：段宽 < 34px 时 9.5px 的 "+0.008" 会溢出到相邻段上 */
      if (w > 34) {
        out.push(tx((s.x1 + s.x2) / 2, cy + 1, (s.v > 0 ? '+' : '') + fmt(s.v, 3), {
          size: 9.5, anchor: 'middle', fill: '#ffffff', weight: '600',
        }));
      }
      /* 名字竖排 90°：水平只占一个字高，相邻段（哪怕只有 20px 宽）也不会压在一起。
       * 斜排 36° 在 6 个以上小段时必然重叠，试过。值在段内与悬停提示里都有。 */
      const cx = (s.x1 + s.x2) / 2;
      const nmOnly = s.label.split('=')[0];
      if (w > 14) {
        out.push('<text transform="translate(' + (cx + 3).toFixed(1) + ',' + (cy - barH / 2 - 4) + ') rotate(-90)" '
          + 'font-size="9.6" fill="' + (s.v > 0 ? '#8a5f06' : '#6b1e40') + '">' + esc(nmOnly) + '</text>');
      }
    });

    /* 基准线和 f(x) 都放到条下方：条上方是斜排的特征名，挤在同一个高度会互相压字 */
    out.push('<line x1="' + baseX.toFixed(1) + '" y1="' + (cy - barH / 2 + 2) + '" x2="' + baseX.toFixed(1)
      + '" y2="' + (cy + barH / 2 + 8) + '" stroke="#7b8794" stroke-dasharray="3 3"/>');
    const fxX = baseX + (f - R.base) * unit;
    out.push('<line x1="' + fxX.toFixed(1) + '" y1="' + (cy + barH / 2) + '" x2="' + fxX.toFixed(1) + '" y2="'
      + (cy + barH / 2 + 12) + '" stroke="' + C.ink + '" stroke-width="1.2"/>');
    out.push(tx(fxX, cy + barH / 2 + 24, 'f(x)=' + fmt(f, 3), {
      size: 10.5, anchor: fxX > W * 0.72 ? 'end' : 'middle', fill: C.ink, weight: '600',
    }));
    out.push(tx(marginL, cy + barH / 2 + 24, 'E[f(x)]=' + fmt(R.base, 3), { size: 9.5, fill: '#7b8794' }));
    out.push(tx(marginL, cy + barH / 2 + 40, '差值 ' + (f - R.base >= 0 ? '+' : '') + fmt(f - R.base, 3)
      + '　（' + segs.length + ' 段，黄=推高，紫=拉低）', { size: 9, fill: C.mute }));
    return wrap(W, H, out);
  }

  root.SHAPF = { beeswarm, bar, dependence, waterfall, force, dispOf, valColor, fmt, cool };
})(typeof globalThis !== 'undefined' ? globalThis : this);
