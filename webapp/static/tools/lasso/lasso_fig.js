/* LASSO 三张图：系数路径 / 交叉验证曲线 / 系数表
 *
 * 版式对齐 glmnet 的 plot.glmnet 与 plot.cv.glmnet：
 * 横轴统一是 log(λ)，从左（λ 小、模型复杂）到右（λ 大、系数全 0）；
 * 路径图顶部标非零系数个数，CV 图两条虚线分别落在 λ.min 与 λ.1se。
 */
(function (root) {
  'use strict';

  const C = {
    ink: '#1c2230', ink2: '#4b5563', mute: '#8b94a5',
    grid: '#eceff4', axis: '#c9d0dd', red: '#D93A3A', blue: '#3B6FD4',
  };
  const PAL = ['#2C8C7C', '#E08A3C', '#4C72B0', '#9B6BA8', '#C46A6A', '#7FA05B', '#D8B44A',
    '#4F9AA8', '#B58B5A', '#8C8C8C', '#C05A8E', '#5D7B3A', '#B0562A', '#3E8FA8'];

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

  function ticksIn(lo, hi, count) {
    const span = hi - lo;
    if (!(span > 0)) return [lo];
    const raw = span / Math.max(2, count);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const n = raw / mag;
    const step = (n <= 1 ? 1 : n <= 2 ? 2 : n <= 5 ? 5 : 10) * mag;
    const out = [];
    for (let v = Math.ceil(lo / step - 1e-9) * step; v <= hi + 1e-9; v += step) out.push(+v.toFixed(10));
    return out.length ? out : [lo, hi];
  }

  function tickDec(t) {
    const step = t.length > 1 ? t[1] - t[0] : 1;
    return Math.max(0, Math.min(3, -Math.floor(Math.log10(step) + 1e-9)));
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
    return { out, top: top + 4 };
  }

  function tx(x, y, s, o) {
    o = o || {};
    return '<text x="' + x.toFixed(1) + '" y="' + y.toFixed(1) + '" font-size="' + (o.size || 11)
      + '" fill="' + esc(o.fill || C.ink2) + '"' + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.rotate ? ' transform="rotate(' + o.rotate + ' ' + x.toFixed(1) + ' ' + y.toFixed(1) + ')"' : '')
      + '>' + esc(s) + '</text>';
  }

  function wrap(W, H, out, name) {
    out.push('<desc>' + esc(name || '') + '</desc></svg>');
    return out.join('');
  }

  /* ============================ 图一：系数路径 ============================ */
  function pathFig(path, data, cv, st) {
    const W = Math.max(460, Math.round(+st.width || 800));
    const H = Math.max(320, Math.round(+st.height || 520));
    const font = famOf(st.font);
    const sub = st.subtitle || ('每个特征一条线；顶部数字为该 λ 下非零系数的个数'
      + (st.pathScale === 'std' ? '，纵轴为标准化尺度' : '，纵轴为原始尺度'));
    const h = head(W, H, st, font, sub);
    const out = h.out;

    const nl = path.lambdas.length;
    const xs = path.lambdas.map((v) => Math.log(v));
    let xlo = Math.min.apply(null, xs), xhi = Math.max.apply(null, xs);
    const xpad = (xhi - xlo) * 0.02;
    xlo -= xpad; xhi += xpad;

    /* 系数按选定尺度换算：原始尺度除以 sd（可解释），标准化尺度直接用 β */
    const useStd = st.pathScale === 'std';
    const series = [];
    let ylo = 0, yhi = 0;
    for (let j = 0; j < path.p; j++) {
      const arr = [];
      let maxAbs = 0;
      for (let L = 0; L < nl; L++) {
        const v = useStd ? path.beta[L][j] : path.beta[L][j] / path.scale.sd[j];
        arr.push(v);
        if (v < ylo) ylo = v;
        if (v > yhi) yhi = v;
        maxAbs = Math.max(maxAbs, Math.abs(v));
      }
      if (maxAbs > 1e-9) series.push({ j, arr, maxAbs });
    }
    if (!series.length) {
      out.push(tx(W / 2, H / 2, '所有特征在所有 λ 下都被压成 0：这份数据里没有能进入模型的自变量', {
        size: 12, anchor: 'middle', fill: C.mute,
      }));
      return wrap(W, H, out, 'lasso_path');
    }
    const pad = (yhi - ylo) * 0.12 || 0.1;
    ylo -= pad; yhi += pad;

    const leftW = 62, rightW = st.showLegend === false ? 20 : 96;
    const top = h.top + 26;     // 顶部留出 df 轴
    const bottom = 52;
    const plotW = W - leftW - rightW;
    const plotH = H - top - bottom;
    const sx = (v) => leftW + ((v - xlo) / (xhi - xlo)) * plotW;
    const sy = (v) => top + plotH - ((v - ylo) / (yhi - ylo)) * plotH;

    // 网格
    const xt = ticksIn(xlo, xhi, 8), yt = ticksIn(ylo, yhi, 5);
    const xd = tickDec(xt), yd = tickDec(yt);
    xt.forEach((v) => {
      out.push('<line x1="' + sx(v).toFixed(1) + '" y1="' + top + '" x2="' + sx(v).toFixed(1) + '" y2="'
        + (top + plotH) + '" stroke="' + C.grid + '"/>');
      out.push(tx(sx(v), top + plotH + 16, v.toFixed(xd), { size: +st.axisSize || 10, anchor: 'middle', fill: C.mute }));
    });
    yt.forEach((v) => {
      out.push('<line x1="' + leftW + '" y1="' + sy(v).toFixed(1) + '" x2="' + (leftW + plotW) + '" y2="'
        + sy(v).toFixed(1) + '" stroke="' + (Math.abs(v) < 1e-12 ? '#b9c1cd' : C.grid) + '"'
        + (Math.abs(v) < 1e-12 ? ' stroke-dasharray="4 3"' : '') + '/>');
      out.push(tx(leftW - 8, sy(v) + 3.5, v.toFixed(yd), { size: +st.axisSize || 10, anchor: 'end', fill: C.mute }));
    });

    // 系数线（按最大绝对值排序绘制，粗的最后画，避免被细线盖住）
    series.sort((a, b) => a.maxAbs - b.maxAbs);
    const lw = Math.max(0.8, Math.min(2.6, +st.lineWidth || 1.5));
    series.forEach((s) => {
      let d = '';
      for (let L = nl - 1; L >= 0; L--) {
        d += (d ? 'L' : 'M') + sx(xs[L]).toFixed(1) + ',' + sy(s.arr[L]).toFixed(1);
      }
      out.push('<path d="' + d + '" fill="none" stroke="' + PAL[s.j % PAL.length] + '" stroke-width="'
        + lw + '" stroke-linejoin="round"/>');
    });

    // 顶部 df 轴
    const dfY = top - 14;
    out.push('<line x1="' + leftW + '" y1="' + dfY + '" x2="' + (leftW + plotW) + '" y2="' + dfY
      + '" stroke="' + C.axis + '"/>');
    const stepL = Math.max(1, Math.floor(nl / 9));
    const marksDf = [];
    for (let L = nl - 1; L >= 0; L -= stepL) marksDf.push(L);
    if (marksDf[marksDf.length - 1] !== 0) marksDf.push(0);   // λ_max 处的 df 必须标出来
    marksDf.forEach((L) => {
      const x = sx(xs[L]);
      out.push('<line x1="' + x.toFixed(1) + '" y1="' + dfY + '" x2="' + x.toFixed(1) + '" y2="' + (dfY + 4)
        + '" stroke="' + C.axis + '"/>');
      out.push(tx(x, dfY - 4, String(path.df[L]), { size: 9, anchor: 'middle', fill: C.mute }));
    });
    out.push(tx(leftW - 8, dfY + 3, 'df', { size: 9, anchor: 'end', fill: C.mute }));

    // 轴与标题
    out.push('<line x1="' + leftW + '" y1="' + (top + plotH) + '" x2="' + (leftW + plotW) + '" y2="'
      + (top + plotH) + '" stroke="' + C.axis + '"/>');
    out.push('<line x1="' + leftW + '" y1="' + top + '" x2="' + leftW + '" y2="' + (top + plotH)
      + '" stroke="' + C.axis + '"/>');
    out.push(tx(leftW + plotW / 2, H - 24, st.xLabel || 'Log Lambda', {
      size: (+st.axisSize || 10) + 0.5, anchor: 'middle', fill: C.ink2,
    }));
    out.push('<text transform="translate(14,' + (top + plotH / 2).toFixed(1) + ') rotate(-90)" font-size="'
      + ((+st.axisSize || 10) + 0.5) + '" text-anchor="middle" fill="' + C.ink2 + '">Coefficients</text>');
    out.push(tx(leftW, H - 7, 'λ.min=' + fmt(path.lambdas[cv.iMin], 4) + '（df=' + path.df[cv.iMin] + '）'
      + '　λ.1se=' + fmt(path.lambdas[cv.i1se], 4) + '（df=' + path.df[cv.i1se] + '）', {
      size: 9, fill: C.mute,
    }));

    // 图例：只列进入过模型的特征
    if (st.showLegend !== false) {
      const gx = W - rightW + 10;
      let gy = top + 2;
      const shown = series.slice().sort((a, b) => b.maxAbs - a.maxAbs);
      shown.forEach((s) => {
        if (gy > top + plotH - 12) return;
        out.push('<line x1="' + gx + '" y1="' + (gy + 4) + '" x2="' + (gx + 12) + '" y2="' + (gy + 4)
          + '" stroke="' + PAL[s.j % PAL.length] + '" stroke-width="' + lw + '"/>');
        out.push(tx(gx + 16, gy + 7.5, data.names[s.j], { size: 9, fill: C.ink2 }));
        gy += 13;
      });
    }
    return wrap(W, H, out, 'lasso_path');
  }

  /* ============================ 图二：交叉验证曲线 ============================ */
  function cvFig(path, data, cv, st) {
    const W = Math.max(440, Math.round(+st.width || 760));
    const H = Math.max(320, Math.round(+st.height || 500));
    const font = famOf(st.font);
    const h = head(W, H, st, font, st.subtitle || ('10 折交叉验证的 ' + data.n + ' 例平均偏差，误差线为 ±1 SE；'
      + '两条虚线分别是 λ.min 与 λ.1se'));
    const out = h.out;
    const nl = path.lambdas.length;
    const xs = path.lambdas.map((v) => Math.log(v));
    const xpad = (Math.max.apply(null, xs) - Math.min.apply(null, xs)) * 0.02;
    const xlo = Math.min.apply(null, xs) - xpad, xhi = Math.max.apply(null, xs) + xpad;

    let ylo = Infinity, yhi = -Infinity;
    for (let L = 0; L < nl; L++) {
      ylo = Math.min(ylo, cv.cvm[L] - cv.cvsd[L]);
      yhi = Math.max(yhi, cv.cvm[L] + cv.cvsd[L]);
    }
    const pad = (yhi - ylo) * 0.08 || 0.01;
    ylo -= pad; yhi += pad;

    const leftW = 68, rightW = 16, top = h.top + 22, bottom = 52;
    const plotW = W - leftW - rightW;
    const plotH = H - top - bottom;
    const sx = (v) => leftW + ((v - xlo) / (xhi - xlo)) * plotW;
    const sy = (v) => top + plotH - ((v - ylo) / (yhi - ylo)) * plotH;

    const xt = ticksIn(xlo, xhi, 8), yt = ticksIn(ylo, yhi, 5);
    const xd = tickDec(xt), yd = tickDec(yt);
    xt.forEach((v) => {
      out.push('<line x1="' + sx(v).toFixed(1) + '" y1="' + top + '" x2="' + sx(v).toFixed(1) + '" y2="'
        + (top + plotH) + '" stroke="' + C.grid + '"/>');
      out.push(tx(sx(v), top + plotH + 16, v.toFixed(xd), { size: +st.axisSize || 10, anchor: 'middle', fill: C.mute }));
    });
    yt.forEach((v) => {
      out.push('<line x1="' + leftW + '" y1="' + sy(v).toFixed(1) + '" x2="' + (leftW + plotW) + '" y2="'
        + sy(v).toFixed(1) + '" stroke="' + C.grid + '"/>');
      out.push(tx(leftW - 8, sy(v) + 3.5, v.toFixed(yd), { size: +st.axisSize || 10, anchor: 'end', fill: C.mute }));
    });

    /* 误差线 + 均值点；点画在线上，密的时候连成一条趋势线更好读 */
    const r = Math.max(1.4, Math.min(3.2, +st.pointSize || 2.2));
    /* 误差线按像素间距降采样：100 个 λ 全画会糊成一片灰底，反而看不出 SE 大小 */
    const minPx = 9;
    let lastX = -1e9;
    for (let L = 0; L < nl; L++) {
      const x = sx(xs[L]);
      const must = L === cv.iMin || L === cv.i1se;
      if (!must && x - lastX < minPx) continue;
      lastX = x;
      out.push('<line x1="' + x.toFixed(1) + '" y1="' + sy(cv.cvm[L] - cv.cvsd[L]).toFixed(1) + '" x2="'
        + x.toFixed(1) + '" y2="' + sy(cv.cvm[L] + cv.cvsd[L]).toFixed(1)
        + '" stroke="#9aa4b2" stroke-width="0.8" opacity="0.8"/>');
    }
    let dline = '';
    for (let L = nl - 1; L >= 0; L--) {
      dline += (dline ? 'L' : 'M') + sx(xs[L]).toFixed(1) + ',' + sy(cv.cvm[L]).toFixed(1);
    }
    out.push('<path d="' + dline + '" fill="none" stroke="' + C.red + '" stroke-width="1.3" opacity="0.55"/>');
    for (let L = 0; L < nl; L++) {
      const isMin = L === cv.iMin, is1se = L === cv.i1se;
      out.push('<circle cx="' + sx(xs[L]).toFixed(1) + '" cy="' + sy(cv.cvm[L]).toFixed(1) + '" r="'
        + (isMin || is1se ? r + 1.2 : r) + '" fill="' + (isMin || is1se ? C.red : '#E28B8B') + '">'
        + '<title>' + esc('λ=' + fmt(path.lambdas[L], 5) + '  deviance=' + cv.cvm[L].toFixed(4)
          + ' ± ' + cv.cvsd[L].toFixed(4) + '  df=' + path.df[L]) + '</title></circle>');
    }

    // 两条虚线
    const marks = [
      { L: cv.iMin, color: '#2E7D32', label: 'λ.min' },
      { L: cv.i1se, color: '#1565C0', label: 'λ.1se' },
    ];
    const xMin = sx(xs[cv.iMin]), x1se = sx(xs[cv.i1se]);
    const crowded = Math.abs(x1se - xMin) < 82;
    marks.forEach((mk, idx) => {
      if (idx === 1 && cv.i1se === cv.iMin) return;
      const x = sx(xs[mk.L]);
      const ty = (crowded && idx === 1) ? top - 20 : top - 6;
      out.push('<line x1="' + x.toFixed(1) + '" y1="' + (crowded && idx === 1 ? top - 14 : top) + '" x2="'
        + x.toFixed(1) + '" y2="' + (top + plotH) + '" stroke="' + mk.color
        + '" stroke-width="1.1" stroke-dasharray="5 3" opacity="0.85"/>');
      out.push(tx(x, ty, mk.label + '=' + fmt(path.lambdas[mk.L], 4), {
        size: 9, anchor: crowded ? (idx === 1 ? 'start' : 'end') : 'middle', fill: mk.color, weight: '600',
      }));
      out.push(tx(x, ty + 11, 'df=' + path.df[mk.L], { size: 8.5, anchor: 'middle', fill: mk.color }));
    });

    out.push('<line x1="' + leftW + '" y1="' + (top + plotH) + '" x2="' + (leftW + plotW) + '" y2="'
      + (top + plotH) + '" stroke="' + C.axis + '"/>');
    out.push('<line x1="' + leftW + '" y1="' + top + '" x2="' + leftW + '" y2="' + (top + plotH)
      + '" stroke="' + C.axis + '"/>');
    out.push(tx(leftW + plotW / 2, H - 24, st.xLabel || 'Log Lambda', {
      size: (+st.axisSize || 10) + 0.5, anchor: 'middle', fill: C.ink2,
    }));
    out.push('<text transform="translate(15,' + (top + plotH / 2).toFixed(1) + ') rotate(-90)" font-size="'
      + ((+st.axisSize || 10) + 0.5) + '" text-anchor="middle" fill="' + C.ink2 + '">Binomial Deviance</text>');
    out.push(tx(leftW, H - 7, data.n + ' 例，' + cv.K + ' 折；最小偏差 ' + fmt(cv.cvm[cv.iMin], 4)
      + '（λ.min），1se 处 ' + fmt(cv.cvm[cv.i1se], 4), { size: 9, fill: C.mute }));
    return wrap(W, H, out, 'lasso_cv');
  }

  /* ============================ 图三：系数表 ============================ */
  function tableFig(path, data, cv, st) {
    const coefMin = [];
    for (let j = 0; j < path.p; j++) coefMin.push(path.beta[cv.iMin][j] / path.scale.sd[j]);
    const coef1se = [];
    for (let j = 0; j < path.p; j++) coef1se.push(path.beta[cv.i1se][j] / path.scale.sd[j]);
    let a0min = path.a0[cv.iMin], a01se = path.a0[cv.i1se];
    for (let j = 0; j < path.p; j++) {
      a0min -= coefMin[j] * path.scale.mu[j];
      a01se -= coef1se[j] * path.scale.mu[j];
    }

    const items = [];
    for (let j = 0; j < path.p; j++) {
      if (Math.abs(coefMin[j]) < 1e-10 && Math.abs(coef1se[j]) < 1e-10) continue;
      items.push({ name: data.names[j], a: coefMin[j], b: coef1se[j] });
    }
    items.sort((p, q) => Math.max(Math.abs(q.a), Math.abs(q.b)) - Math.max(Math.abs(p.a), Math.abs(p.b)));

    const W = Math.max(420, Math.round(+st.width || 720));
    const rowH = Math.max(18, Math.min(30, +st.rowH || 22));
    const nRow = items.length + 2;   // 表头 + 截距 + 特征
    const H = Math.max(200, Math.round(+st.height || (72 + nRow * rowH + 40)));
    const font = famOf(st.font);
    const h = head(W, H, st, font, st.subtitle || ('λ.min 保留 ' + path.df[cv.iMin] + ' 个特征，λ.1se 保留 '
      + path.df[cv.i1se] + ' 个；系数为原始尺度'));
    const out = h.out;

    const leftW = 34;
    const colW = [Math.max(120, W * 0.34), Math.max(110, W * 0.28), Math.max(110, W * 0.28)];
    const x0 = leftW;
    const y0 = h.top + 6;
    const fs = +st.labelSize || 11;

    // 表头
    const totalW = colW[0] + colW[1] + colW[2];
    out.push('<rect x="' + x0 + '" y="' + y0 + '" width="' + totalW + '" height="' + (rowH + 4)
      + '" fill="#f2f5fa"/>');
    out.push(tx(x0 + 8, y0 + rowH - 1, '特征', { size: fs - 0.5, fill: C.ink, weight: '600' }));
    out.push(tx(x0 + colW[0] + colW[1] - 8, y0 + rowH - 1, 'λ.min 系数', {
      size: fs - 0.5, fill: C.ink, weight: '600', anchor: 'end',
    }));
    out.push(tx(x0 + totalW - 8, y0 + rowH - 1, 'λ.1se 系数', {
      size: fs - 0.5, fill: C.ink, weight: '600', anchor: 'end',
    }));

    const all = [{ name: '(Intercept)', a: a0min, b: a01se, isInt: true }].concat(items);
    let y = y0 + rowH + 4;
    all.forEach((r, i) => {
      if (i % 2 === 1) {
        out.push('<rect x="' + x0 + '" y="' + y + '" width="' + totalW + '" height="' + rowH
          + '" fill="#fafbfd"/>');
      }
      const zeroA = !r.isInt && Math.abs(r.a) < 1e-10;
      const zeroB = !r.isInt && Math.abs(r.b) < 1e-10;
      out.push(tx(x0 + 8, y + rowH - 6, r.name, { size: fs, fill: C.ink }));
      out.push(tx(x0 + colW[0] + colW[1] - 8, y + rowH - 6, zeroA ? '0' : fmt(r.a, 4), {
        size: fs, anchor: 'end', fill: zeroA ? '#c3cad6' : (r.a > 0 ? '#B4432E' : '#1F5FA8'),
      }));
      out.push(tx(x0 + colW[0] + colW[1] + colW[2] - 8, y + rowH - 6, zeroB ? '0' : fmt(r.b, 4), {
        size: fs, anchor: 'end', fill: zeroB ? '#c3cad6' : (r.b > 0 ? '#B4432E' : '#1F5FA8'),
      }));
      y += rowH;
    });

    out.push('<line x1="' + x0 + '" y1="' + (y0 + rowH + 4) + '" x2="' + (x0 + totalW)
      + '" y2="' + (y0 + rowH + 4) + '" stroke="#c9d0dd"/>');
    out.push('<line x1="' + x0 + '" y1="' + (y0 + rowH + 4) + '" x2="' + x0 + '" y2="' + y
      + '" stroke="#e2e6ee"/>');
    out.push(tx(x0, y + 18, '红=正系数（该指标升高，属于 ' + data.posLabel + ' 的机会上升）；蓝=负系数；'
      + '0 表示被 L1 惩罚压成 0，未进入模型', { size: 9, fill: C.mute }));
    return wrap(W, H, out, 'lasso_table');
  }

  root.LASSOF = { pathFig, cvFig, tableFig, fmt, PAL };
})(typeof globalThis !== 'undefined' ? globalThis : this);
