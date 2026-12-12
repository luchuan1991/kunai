/* DCA 曲线：净获益随阈值变化
 *
 * 画法上有两件事会影响可读性，这里都处理了：
 * 1) All 线在 pt→1 时发散（-∞），直接按数据范围画会把整个 y 轴压扁；
 *    所以它只在 y 轴范围内绘制，超出就断开，并在末端留一个向下的箭头提示"继续下降"。
 * 2) 模型曲线是逐阈值算出来的折线，不能做平滑——平滑会把阈值之间的跳变抹掉，
 *    看起来像"每一点都在改善"，而实际上净获益在阈值上是分段常数。
 */
(function (root) {
  'use strict';

  const C = {
    ink: '#1c2230', ink2: '#4b5563', mute: '#8b94a5',
    grid: '#eceff4', axis: '#c9d0dd', zero: '#b9c1cd',
    all: '#5E35B1', none: '#C62828',
  };
  const MODEL_PAL = ['#1f1f1f', '#8B2E2E', '#2E7D32', '#1F5FA8', '#7B4FA0', '#C46A00',
    '#0F7B8A', '#A0522D', '#4A6FA5', '#8C8C8C'];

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

  function dcaFig(data, res, st) {
    const W = Math.max(440, Math.round(+st.width || 760));
    const H = Math.max(340, Math.round(+st.height || 520));
    const font = famOf(st.font);
    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(font) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="' + esc(st.bg || '#ffffff') + '"/>');

    const ts = +st.titleSize || 15;
    let top = 10;
    if (st.title !== '') {
      out.push(tx(W / 2, top + ts, st.title || 'Decision Curve Analysis', {
        size: ts, anchor: 'middle', fill: st.titleColor || C.ink,
        weight: st.titleBold === false ? '' : '700',
      }));
      top += ts + 10;
    }
    if (st.subtitle) {
      out.push(tx(W / 2, top + 10, st.subtitle, { size: 10.5, anchor: 'middle', fill: C.mute }));
      top += 16;
    }

    /* y 范围：模型曲线决定上下界，All 线不参与（它会发散）。 */
    let yMin = 0, yMax = 0;
    res.series.forEach((s) => s.nb.forEach((v) => {
      if (v < yMin) yMin = v;
      if (v > yMax) yMax = v;
    }));
    const pad = (yMax - yMin) * 0.12 || 0.02;
    yMin -= pad * 0.6;
    yMax += pad;
    if (st.yMin != null && isFinite(+st.yMin)) yMin = +st.yMin;
    if (st.yMax != null && isFinite(+st.yMax)) yMax = +st.yMax;

    const showLegend = st.showLegend !== false;
    const legendItems = res.series.map((s, i) => ({
      label: s.name, color: MODEL_PAL[i % MODEL_PAL.length], dash: '',
    }));
    if (st.showAll !== false) legendItems.push({ label: 'All', color: st.allColor || C.all, dash: '5 3' });
    if (st.showNone !== false) legendItems.push({ label: 'None', color: st.noneColor || C.none, dash: '5 3' });

    const ls = +st.legendSize || 8.5;
    const legendW = showLegend
      ? Math.min(W * 0.3, Math.max.apply(null, legendItems.map((l) => textW(l.label, ls))) + 34)
      : 12;
    const leftW = 62;
    const rightW = legendW + 8;
    const bottom = 54;
    const plotTop = top + 6;
    const plotW = W - leftW - rightW;
    const plotH = H - plotTop - bottom;
    const fs = +st.axisSize || 10;
    const sx = (v) => leftW + v * plotW;
    const sy = (v) => plotTop + plotH - ((v - yMin) / (yMax - yMin)) * plotH;

    // 网格与刻度
    const xt = ticksIn(0, 1, 6).filter((v) => v >= 0 && v <= 1);
    const yt = ticksIn(yMin, yMax, 5);
    const ydec = yt.length > 1 ? Math.max(0, Math.min(3, -Math.floor(Math.log10(yt[1] - yt[0]) + 1e-9))) : 2;
    yt.forEach((v) => {
      out.push('<line x1="' + leftW + '" y1="' + sy(v).toFixed(1) + '" x2="' + (leftW + plotW) + '" y2="'
        + sy(v).toFixed(1) + '" stroke="' + (Math.abs(v) < 1e-12 ? C.zero : C.grid) + '"'
        + (Math.abs(v) < 1e-12 ? '' : '') + '/>');
      out.push(tx(leftW - 8, sy(v) + 3.5, v.toFixed(ydec), { size: fs, anchor: 'end', fill: C.mute }));
    });
    xt.forEach((v) => {
      out.push(tx(sx(v), plotTop + plotH + 15, v.toFixed(1), { size: fs, anchor: 'middle', fill: C.mute }));
    });

    const clipId = 'dcaclip';
    out.push('<defs><clipPath id="' + clipId + '"><rect x="' + leftW + '" y="' + plotTop + '" width="'
      + Math.max(1, plotW) + '" height="' + Math.max(1, plotH) + '"/></clipPath></defs>');

    const lw = Math.max(0.6, Math.min(3, +st.lineWidth || 1.2));
    // 模型曲线（不平滑，逐点连线）
    res.series.forEach((s, i) => {
      let d = '';
      for (let k = 0; k < res.pts.length; k++) {
        d += (d ? 'L' : 'M') + sx(res.pts[k]).toFixed(1) + ',' + sy(s.nb[k]).toFixed(1);
      }
      out.push('<path d="' + d + '" fill="none" stroke="' + MODEL_PAL[i % MODEL_PAL.length]
        + '" stroke-width="' + lw + '" clip-path="url(#' + clipId + ')"><title>'
        + esc(s.name) + '</title></path>');
    });

    // All 线：超出下界就断开
    if (st.showAll !== false) {
      let d = '', drawing = false;
      for (let k = 0; k < res.pts.length; k++) {
        const v = res.all[k];
        if (v < yMin - 1e-9 || v > yMax + 1e-9) { drawing = false; continue; }
        d += (drawing ? 'L' : 'M') + sx(res.pts[k]).toFixed(1) + ',' + sy(v).toFixed(1);
        drawing = true;
      }
      if (d) {
        out.push('<path d="' + d + '" fill="none" stroke="' + (st.allColor || C.all)
          + '" stroke-width="' + (lw + 0.2) + '" stroke-dasharray="5 3" clip-path="url(#' + clipId + ')"/>');
      }
    }
    // None：y=0 的虚线
    if (st.showNone !== false) {
      out.push('<line x1="' + leftW + '" y1="' + sy(0).toFixed(1) + '" x2="' + (leftW + plotW)
        + '" y2="' + sy(0).toFixed(1) + '" stroke="' + (st.noneColor || C.none)
        + '" stroke-width="' + (lw + 0.2) + '" stroke-dasharray="5 3"/>');
    }

    // 轴
    out.push('<line x1="' + leftW + '" y1="' + (plotTop + plotH) + '" x2="' + (leftW + plotW) + '" y2="'
      + (plotTop + plotH) + '" stroke="' + C.axis + '"/>');
    out.push('<line x1="' + leftW + '" y1="' + plotTop + '" x2="' + leftW + '" y2="' + (plotTop + plotH)
      + '" stroke="' + C.axis + '"/>');
    out.push(tx(leftW + plotW / 2, H - 14, st.xLabel || 'Risk Threshold', {
      size: fs + 1, anchor: 'middle', fill: C.ink2,
    }));
    out.push('<text transform="translate(16,' + (plotTop + plotH / 2).toFixed(1) + ') rotate(-90)" font-size="'
      + (fs + 1) + '" text-anchor="middle" fill="' + C.ink2 + '">' + esc(st.yLabel || 'Net Benefit') + '</text>');

    // 图例（绘图区右侧外部，垂直居中）
    if (showLegend) {
      const gx = W - rightW + 12;
      const totalH = legendItems.length * (ls + 7);
      let gy = plotTop + Math.max(6, (plotH - totalH) / 2);
      legendItems.forEach((it) => {
        out.push('<line x1="' + gx + '" y1="' + (gy + 3).toFixed(1) + '" x2="' + (gx + 18) + '" y2="'
          + (gy + 3).toFixed(1) + '" stroke="' + esc(it.color) + '" stroke-width="' + (lw + 0.2) + '"'
          + (it.dash ? ' stroke-dasharray="' + it.dash + '"' : '') + '/>');
        out.push(tx(gx + 22, gy + 6.5, it.label, { size: ls, fill: C.ink2 }));
        gy += ls + 7;
      });
    }

    if (st.showNote !== false) {
      out.push(tx(leftW, H - 3, data.n + ' 例（阳性 ' + data.nPos + ' / 阴性 ' + data.nNeg + '，患病率 '
        + (data.prev * 100).toFixed(1) + '%）；曲线高于 All 与 None 的区间才是净获益', {
        size: 8.5, fill: C.mute,
      }));
    }
    out.push('</svg>');
    return out.join('');
  }

  function tx(x, y, s, o) {
    o = o || {};
    return '<text x="' + x.toFixed(1) + '" y="' + y.toFixed(1) + '" font-size="' + (o.size || 11)
      + '" fill="' + esc(o.fill || C.ink2) + '"' + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + (o.weight ? ' font-weight="' + o.weight + '"' : '') + '>' + esc(s) + '</text>';
  }

  root.DCAF = { dcaFig, fmt, MODEL_PAL };
})(typeof globalThis !== 'undefined' ? globalThis : this);
