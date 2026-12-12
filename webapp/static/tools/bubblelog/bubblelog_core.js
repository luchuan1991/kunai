/* 渐变气泡图（对数轴）内核
 *
 * 输入：五列 样本ID / x / y / size / color。
 * 出图：X 轴取 log10（要求 x > 0），点位置=(x,y)，气泡半径 ∝ sqrt(size)，
 *       颜色按 color 值在红→蓝之间线性插值；右侧色标 + 底部气泡大小图例。
 *
 * 口径
 * ----
 * 1. **X 轴是对数轴，x ≤ 0 的点无法定位，直接跳过并在状态栏报数**。
 *    x 越小在左侧越挤，这是对数轴固有性质，不是数据丢了。
 * 2. 气泡半径按 sqrt(size) 映射：面积正比于 size，视觉上才不失真。
 *    若 size 有负值或 0，按 0 处理（圆心一个最小点）。
 * 3. 颜色 t = (color - min)/(max - min)，0→红、1→蓝；color 缺失的点用灰。
 * 4. 点用空心圆（描边）呈现，与平台卡片一致；描边色即该点的渐变色。
 * 5. render() 返回纯 SVG 字符串，交给 VExport 出 PNG / PDF / TIFF。
 */
(function (root) {
  'use strict';

  const DEFAULT_STYLE = {
    width: 900, height: 560,
    title: '', font: 'Arial', titleSize: 14, titleColor: '#1c2230', titleBold: false,
    xlab: 'x轴', ylab: 'y轴', xlabSize: 11, ylabSize: 11,
    axisColor: '#4d4d4d', yTicks: 6, grid: true, gridColor: '#eef0f4',
    labelSize: 9, legendSize: 9,
    legend: true,
    minR: 3, maxR: 22, pointOpacity: 1, strokeW: 1.1,
    lowColor: '#B03A2E',   /* color 最小 → 红 */
    highColor: '#2E86AB',  /* color 最大 → 蓝 */
  };

  /* ---------------- 小工具 ---------------- */
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function fam(f) {
    if (!f || f === 'Arial') return '"Arial", "Helvetica Neue", "Microsoft YaHei", sans-serif';
    if (f === 'Times') return '"Times New Roman", "Songti SC", "SimSun", serif';
    return '"' + f + '", "Arial", "Microsoft YaHei", sans-serif';
  }
  function T(x, y, s, o) {
    o = o || {};
    return '<text x="' + (+x).toFixed(1) + '" y="' + (+y).toFixed(1) + '"'
      + ' font-family="' + esc(fam(o.font)) + '" font-size="' + (o.size || 11) + '"'
      + ' fill="' + (o.fill || '#333') + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + (o.rotate ? ' transform="rotate(' + o.rotate + ' ' + (+x).toFixed(1) + ' ' + (+y).toFixed(1) + ')"' : '')
      + '>' + esc(s) + '</text>';
  }
  function r2(v) { return Math.round(v * 100) / 100; }
  function isNum(v) { return v != null && String(v).trim() !== '' && isFinite(parseFloat(v)); }
  function niceStep(span, target) {
    if (!(span > 0)) return 1;
    const raw = span / Math.max(1, target);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const f = raw / mag;
    return mag * (f <= 1 ? 1 : f <= 2.5 ? 2 : f <= 5 ? 5 : 10);
  }
  function ticksOf(lo, hi, target) {
    if (!(hi > lo)) hi = lo + 1;
    const step = niceStep(hi - lo, target || 6);
    const out = [];
    for (let v = Math.ceil(lo / step - 1e-9) * step; v <= hi + 1e-9; v += step) out.push(+v.toFixed(10));
    if (!out.length) out.push(lo, hi);
    return { ticks: out, step: step };
  }
  function fmt(v, step) {
    if (Math.abs(v - Math.round(v)) < 1e-9) return String(Math.round(v));
    let dec = Math.max(0, -Math.floor(Math.log10(step) + 1e-9));
    while (dec < 6 && Math.abs(+(step * Math.pow(10, dec)).toFixed(6) - Math.round(step * Math.pow(10, dec))) > 1e-9) dec++;
    const s = (Math.abs(v) < step * 1e-9 ? 0 : v).toFixed(dec);
    return s === '-0' ? '0' : s;
  }
  /* 对数轴刻度：只取 10 的整数次幂 */
  function logTicks(minV, maxV) {
    const lo = Math.floor(Math.log10(minV));
    const hi = Math.ceil(Math.log10(maxV));
    const out = [];
    for (let e = lo; e <= hi; e++) out.push(e);
    return out;
  }
  function powLabel(e) {
    if (e === 0) return '1';
    if (e >= 1 && e <= 8) {
      /* 1,10,100 ... 用千分位，超过 8 位才用科学计数 */
      const v = Math.pow(10, e);
      return String(v).replace(/\B(?=(\d{3})+(?!\d))/g, ',');
    }
    return '1e' + e;
  }
  function hex2rgb(h) {
    if (Array.isArray(h)) return h;
    const s = String(h || '').replace('#', '');
    if (s.length === 3) return [parseInt(s[0] + s[0], 16), parseInt(s[1] + s[1], 16), parseInt(s[2] + s[2], 16)];
    if (s.length >= 6) return [parseInt(s.slice(0, 2), 16), parseInt(s.slice(2, 4), 16), parseInt(s.slice(4, 6), 16)];
    return [128, 128, 128];
  }
  function mixColor(cA, cB, t) {
    const c1 = hex2rgb(cA), c2 = hex2rgb(cB);
    const f = Math.max(0, Math.min(1, t));
    const r = Math.round(c1[0] + (c2[0] - c1[0]) * f);
    const g = Math.round(c1[1] + (c2[1] - c1[1]) * f);
    const b = Math.round(c1[2] + (c2[2] - c1[2]) * f);
    return '#' + [r, g, b].map((v) => ('0' + v.toString(16)).slice(-2)).join('');
  }

  /* ---------------- 解析 ---------------- */
  function parseRows(rows) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (t.length < 3) throw new Error('至少要有表头 + 2 行数据');
    const head = t[0].map((c) => String(c == null ? '' : c).trim());
    const findCol = (re) => head.findIndex((h) => re.test(h));

    let iname = findCol(/^(name|sample|id|样本|名称)$/i);
    let ix = findCol(/\(x值\)|^x$/i);
    let iy = findCol(/\(y值\)|^y$/i);
    let isz = findCol(/\(size\)|size|大小/i);
    let ic = findCol(/\(color\)|color|颜色/i);
    if (iname < 0) iname = 0;
    if (ix < 0) ix = 1;
    if (iy < 0) iy = 2;
    if (isz < 0) isz = 3;
    if (ic < 0) ic = 4;

    const items = [];
    let skipped = 0, nonPositive = 0;
    for (let i = 1; i < t.length; i++) {
      const r = t[i];
      const xv = parseFloat(r[ix]);
      const yv = parseFloat(r[iy]);
      if (!isFinite(yv)) { skipped++; continue; }
      if (!isFinite(xv) || xv <= 0) { nonPositive++; continue; }   /* 对数轴放不下 */
      items.push({
        name: r[iname] == null ? '' : String(r[iname]).trim(),
        x: xv, y: yv,
        size: isNum(r[isz]) ? Math.max(0, parseFloat(r[isz])) : NaN,
        color: isNum(r[ic]) ? parseFloat(r[ic]) : NaN,
      });
    }
    if (!items.length) throw new Error('没有可用的行（对数轴要求 x > 0）');

    const sizes = items.map((d) => d.size).filter((v) => isFinite(v));
    const colors = items.map((d) => d.color).filter((v) => isFinite(v));
    return {
      items: items, skipped: skipped, nonPositive: nonPositive,
      xMin: Math.min.apply(null, items.map((d) => d.x)),
      xMax: Math.max.apply(null, items.map((d) => d.x)),
      yMin: Math.min.apply(null, items.map((d) => d.y)),
      yMax: Math.max.apply(null, items.map((d) => d.y)),
      sizeMin: sizes.length ? Math.min.apply(null, sizes) : NaN,
      sizeMax: sizes.length ? Math.max.apply(null, sizes) : NaN,
      colorMin: colors.length ? Math.min.apply(null, colors) : NaN,
      colorMax: colors.length ? Math.max.apply(null, colors) : NaN,
      xname: head[ix] || 'x轴',
      yname: head[iy] || 'y轴',
      sizename: head[isz] || 'size',
      colorname: head[ic] || 'color',
    };
  }

  /* ---------------- 出图 ---------------- */
  function render(data, stIn) {
    const st = Object.assign({}, DEFAULT_STYLE, stIn || {});
    const W = Math.max(520, +st.width || 900), H = Math.max(360, +st.height || 560);
    const font = st.font || 'Arial';
    const showLegend = st.legend !== false;

    const ml = 62, mr = showLegend ? 130 : 40, mt = st.title ? 52 : 34, mb = 78;
    const L = ml, R = W - mr, Tp = mt, Bt = H - mb;

    /* X：log10 */
    const lx0 = Math.log10(data.xMin), lx1 = Math.log10(data.xMax);
    const padx = (lx1 - lx0 || 1) * 0.04;
    const X = (v) => L + (Math.log10(v) - (lx0 - padx)) / ((lx1 + padx) - (lx0 - padx)) * (R - L);

    /* Y：线性 */
    const yr = (data.yMax - data.yMin) || 1;
    const y0 = data.yMin - yr * 0.06, y1 = data.yMax + yr * 0.06;
    const Y = (v) => Bt - (v - y0) / ((y1 - y0) || 1) * (Bt - Tp);

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(font)) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#fff"/>');

    /* 网格 + Y 刻度 */
    const yt = ticksOf(y0, y1, +st.yTicks || 6);
    if (st.grid) {
      yt.ticks.forEach((v) => {
        out.push('<line x1="' + L + '" y1="' + r2(Y(v)) + '" x2="' + R + '" y2="' + r2(Y(v))
          + '" stroke="' + esc(st.gridColor || '#eef0f4') + '" stroke-width="0.9"/>');
      });
    }
    const axCol = st.axisColor || '#4d4d4d';
    out.push('<rect x="' + L + '" y="' + Tp + '" width="' + (R - L) + '" height="' + (Bt - Tp)
      + '" fill="none" stroke="' + esc(axCol) + '" stroke-width="1.1"/>');

    const tSize = +st.labelSize || 9;
    yt.ticks.forEach((v) => {
      out.push(T(L - 8, Y(v) + tSize * 0.35, fmt(v, yt.step),
        { size: tSize, font: font, fill: '#333', anchor: 'end' }));
    });

    /* X 对数刻度 */
    const lts = logTicks(data.xMin, data.xMax);
    if (st.grid) {
      lts.forEach((e) => {
        const xv = Math.pow(10, e);
        if (xv < data.xMin * 0.5 || xv > data.xMax * 2) return;
        out.push('<line x1="' + r2(X(xv)) + '" y1="' + Tp + '" x2="' + r2(X(xv)) + '" y2="' + Bt
          + '" stroke="' + esc(st.gridColor || '#eef0f4') + '" stroke-width="0.9"/>');
      });
    }
    lts.forEach((e) => {
      const xv = Math.pow(10, e);
      if (xv < data.xMin * 0.5 || xv > data.xMax * 2) return;
      out.push('<line x1="' + r2(X(xv)) + '" y1="' + Bt + '" x2="' + r2(X(xv)) + '" y2="' + (Bt + 4)
        + '" stroke="' + esc(axCol) + '" stroke-width="0.9"/>');
      out.push(T(X(xv), Bt + tSize * 1.65, powLabel(e),
        { size: tSize - 0.5, font: font, fill: '#333', anchor: 'middle' }));
    });

    /* 半径与颜色映射 */
    const minR = +st.minR || 3, maxR = +st.maxR || 22;
    const sLo = Math.sqrt(Math.max(data.sizeMin, 0)), sHi = Math.sqrt(Math.max(data.sizeMax, 0));
    const radiusOf = (v) => {
      if (!isFinite(v)) return (minR + maxR) / 2;
      const s = Math.sqrt(Math.max(v, 0));
      const f = sHi > sLo ? (s - sLo) / (sHi - sLo) : 0.5;
      return minR + f * (maxR - minR);
    };
    const colorOf = (v) => {
      if (!isFinite(v) || !isFinite(data.colorMin)) return '#999999';
      const t = data.colorMax > data.colorMin ? (v - data.colorMin) / (data.colorMax - data.colorMin) : 0.5;
      return mixColor(st.lowColor, st.highColor, t);
    };

    /* 点：空心圆 */
    const sw = +st.strokeW || 1.1;
    data.items.forEach((d) => {
      out.push('<circle cx="' + r2(X(d.x)) + '" cy="' + r2(Y(d.y)) + '" r="' + r2(radiusOf(d.size))
        + '" fill="none" stroke="' + esc(colorOf(d.color)) + '" stroke-width="' + sw
        + '" stroke-opacity="' + Math.max(0.2, Math.min(1, +st.pointOpacity || 1)) + '"/>');
    });

    /* 轴标题 */
    if (st.xlab) out.push(T((L + R) / 2, Bt + tSize * 3.6, st.xlab,
      { size: +st.xlabSize || 11, font: font, fill: '#222', anchor: 'middle' }));
    if (st.ylab) out.push(T(16, (Tp + Bt) / 2, st.ylab,
      { size: +st.ylabSize || 11, font: font, fill: '#222', anchor: 'middle', rotate: -90 }));

    /* 右侧色标 + 底部气泡大小图例 */
    if (showLegend) {
      const lgS = +st.legendSize || 9;
      /* 色标 */
      const cbX = R + 26, cbTop = Tp + 16, cbH = Math.max(80, (Bt - Tp) * 0.62), cbW = 12;
      const steps = 28;
      for (let k = 0; k < steps; k++) {
        const t = 1 - k / (steps - 1);
        out.push('<rect x="' + cbX + '" y="' + r2(cbTop + (cbH / steps) * k) + '" width="' + cbW
          + '" height="' + r2(cbH / steps + 0.7) + '" fill="'
          + esc(mixColor(st.lowColor, st.highColor, t)) + '"/>');
      }
      out.push('<rect x="' + cbX + '" y="' + r2(cbTop) + '" width="' + cbW + '" height="' + r2(cbH)
        + '" fill="none" stroke="#999" stroke-width="0.6"/>');
      out.push(T(cbX + cbW + 7, cbTop + 5, fmt(data.colorMax, 1),
        { size: lgS - 1, font: font, fill: '#333' }));
      out.push(T(cbX + cbW + 7, cbTop + cbH, fmt(data.colorMin, 1),
        { size: lgS - 1, font: font, fill: '#333' }));

      /* 气泡大小图例（底部） */
      const sy = H - 26;
      let sx = L + 30;
      out.push(T(sx - 14, sy + 4, data.sizename, { size: lgS - 0.5, font: font, fill: '#666', anchor: 'end' }));
      const shows = isFinite(data.sizeMin)
        ? [data.sizeMin, (data.sizeMin + data.sizeMax) / 2, data.sizeMax] : [];
      shows.forEach((v) => {
        const rr = radiusOf(v);
        sx += rr + 8;
        out.push('<circle cx="' + r2(sx) + '" cy="' + r2(sy) + '" r="' + r2(rr)
          + '" fill="none" stroke="#777" stroke-width="1"/>');
        out.push(T(sx, sy + rr + 11, fmt(v, 0.1),
          { size: lgS - 1.5, font: font, fill: '#555', anchor: 'middle' }));
        sx += rr + 22;
      });
    }

    if (st.title) {
      out.push(T(W / 2, 26, st.title, {
        size: +st.titleSize || 14, font: font, fill: st.titleColor || '#1c2230',
        anchor: 'middle', weight: st.titleBold ? '700' : '',
      }));
    }
    out.push('</svg>');
    return out.join('');
  }

  function toCsv(data) {
    const out = [['name', 'x', 'y', 'size', 'color'].join(',')];
    data.items.forEach((d) => {
      out.push([d.name, d.x, d.y, isFinite(d.size) ? d.size : '', isFinite(d.color) ? d.color : ''].join(','));
    });
    return '\ufeff' + out.join('\n');
  }

  root.BLG = {
    DEFAULT_STYLE: DEFAULT_STYLE,
    parseRows: parseRows, render: render, toCsv: toCsv,
  };
})(typeof window !== 'undefined' ? window : this);
