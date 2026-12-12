/* DCA 曲线：净获益对阈值作图
 *
 * 版式照原卡片：x = Risk Threshold，y = Net Benefit，各模型一条虚线，All 一条实线，None 一条水平线。
 * All 线在高阈值会掉到 -7 这种量级，超出 y 轴范围的段落直接断开，否则整张图被压成一条直线。
 */
(function (root) {
  'use strict';

  const FONT = {
    Arial: 'Arial, Helvetica, sans-serif',
    Times: "'Times New Roman', Times, serif",
    Georgia: 'Georgia, serif',
    SimHei: "SimHei, 'Microsoft YaHei', sans-serif",
    'Microsoft YaHei': "'Microsoft YaHei', 'PingFang SC', sans-serif",
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }

  function fmt(v, step) {
    let dec = 0;
    while (dec < 4 && Math.abs(step * Math.pow(10, dec) - Math.round(step * Math.pow(10, dec))) > 1e-9) dec++;
    const s = v.toFixed(dec);
    return s === '-0' ? '0' : s;
  }

  function niceScale(min, max, target) {
    if (!isFinite(min) || !isFinite(max) || max <= min) { min = 0; max = 1; }
    const raw = (max - min) / (target || 5);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const nz = raw / mag;
    let step;
    if (nz <= 1) step = 1;
    else if (nz <= 2) step = 2;
    else if (nz <= 2.5) step = 2.5;
    else if (nz <= 5) step = 5;
    else step = 10;
    step *= mag;
    const lo = Math.floor(min / step) * step;
    const hi = Math.ceil(max / step) * step;
    const ticks = [];
    for (let v = lo; v <= hi + step * 1e-9; v += step) ticks.push(Math.round(v / step) * step);
    return { lo: lo, hi: hi, step: step, ticks: ticks };
  }

  function fig(res, st) {
    const S = st || {};
    const fam = FONT[S.font] || FONT.Arial;

    const W = Math.max(360, S.width || 760);
    const H = Math.max(260, S.height || 470);
    const hasTitle = !!String(S.title || '').trim() && S.showTitle !== false;

    const padL = 66;
    const padR = 28;
    const padT = hasTitle ? 46 : 24;
    const padB = 58;
    const pw = W - padL - padR;
    const ph = H - padT - padB;

    const ink = S.ink || '#333333';
    const axisC = S.axisColor || '#9a9a9a';
    const gridC = S.gridColor || '#f0f0f0';
    const tSize = S.tickSize || 9;
    const aSize = S.axisSize || 11;
    const titleSize = S.titleSize || 14;
    const lw = S.lineWidth || 1.4;

    /* y 范围：模型曲线的范围 + 一条零线，All 线超出的部分断开 */
    let minY = 0, maxY = res.maxNB;
    res.curves.forEach((c) => c.points.forEach((p) => { if (p.y < minY) minY = p.y; }));
    /* y 轴下限至少给到 −0.1：太浅的话 All 线在 0.25 就撞到底边断开，看着像画错了 */
    const yLo = Math.min(minY, -0.1) + 0.002;
    const ys = niceScale(yLo, maxY + Math.abs(maxY) * 0.06, 5);

    const xMin = res.thresholds[0];
    const xMax = res.thresholds[res.thresholds.length - 1];
    const xOf = (v) => padL + ((v - xMin) / (xMax - xMin)) * pw;
    const yOf = (v) => padT + ph - ((v - ys.lo) / (ys.hi - ys.lo)) * ph;

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="DCA 决策曲线">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="' + (S.bg || '#ffffff') + '"/>');

    if (hasTitle) {
      out.push('<text x="' + (W / 2) + '" y="26" text-anchor="middle" font-family="' + fam
        + '" font-size="' + titleSize + '" font-weight="600" fill="' + ink + '">' + esc(S.title) + '</text>');
    }

    /* 横向网格 */
    if (S.showGrid !== false) {
      ys.ticks.forEach((t) => {
        const y = yOf(t);
        out.push('<line x1="' + padL + '" y1="' + y.toFixed(1) + '" x2="' + (padL + pw) + '" y2="'
          + y.toFixed(1) + '" stroke="' + gridC + '" stroke-width="1"/>');
      });
    }

    /* 曲线：超出 y 范围的段落断开 */
    function pathOf(points) {
      let d = '';
      let pen = false;
      points.forEach((p) => {
        if (p.y < ys.lo || p.y > ys.hi) { pen = false; return; }
        const X = xOf(p.x).toFixed(1);
        const Y = yOf(p.y).toFixed(1);
        d += (pen ? 'L' : 'M') + X + ' ' + Y;
        pen = true;
      });
      return d;
    }

    const colors = (S.colors && S.colors.length) ? S.colors : ['#4C72B0', '#DD8452', '#55A868', '#C44E52', '#8172B3', '#937860'];

    /* 先画 All 与 None，再画模型，模型压在上层 */
    if (S.showRef !== false) {
      const dAll = pathOf(res.all);
      if (dAll) {
        out.push('<path d="' + dAll + '" fill="none" stroke="' + (S.allColor || '#2f6f9f') + '" stroke-width="'
          + lw + '"/>');
      }
      const dNone = pathOf(res.none);
      if (dNone) {
        out.push('<path d="' + dNone + '" fill="none" stroke="' + (S.noneColor || '#8f7ec2') + '" stroke-width="'
          + lw + '" stroke-dasharray="6 4"/>');
      }
    }

    res.curves.forEach((c, i) => {
      const d = pathOf(c.points);
      if (!d) return;
      out.push('<path d="' + d + '" fill="none" stroke="' + colors[i % colors.length] + '" stroke-width="' + lw
        + '" stroke-dasharray="5 4" stroke-linejoin="round"/>');
    });

    /* 零线 */
    out.push('<line x1="' + padL + '" y1="' + yOf(0).toFixed(1) + '" x2="' + (padL + pw) + '" y2="'
      + yOf(0).toFixed(1) + '" stroke="' + axisC + '" stroke-width="1"/>');

    /* 坐标轴 */
    out.push('<line x1="' + padL + '" y1="' + padT + '" x2="' + padL + '" y2="' + (padT + ph)
      + '" stroke="' + axisC + '" stroke-width="1"/>');
    out.push('<line x1="' + padL + '" y1="' + (padT + ph) + '" x2="' + (padL + pw) + '" y2="' + (padT + ph)
      + '" stroke="' + axisC + '" stroke-width="1"/>');

    /* 刻度 */
    ys.ticks.forEach((t) => {
      const y = yOf(t);
      out.push('<line x1="' + (padL - 4) + '" y1="' + y.toFixed(1) + '" x2="' + padL + '" y2="' + y.toFixed(1)
        + '" stroke="' + axisC + '" stroke-width="1"/>');
      out.push('<text x="' + (padL - 7) + '" y="' + (y + tSize * 0.35).toFixed(1) + '" text-anchor="end" '
        + 'font-family="' + fam + '" font-size="' + tSize + '" fill="' + ink + '">'
        + esc(fmt(t, ys.step)) + '</text>');
    });

    const xs = niceScale(xMin, xMax, 5);
    xs.ticks.forEach((t) => {
      if (t < xMin - 1e-9 || t > xMax + 1e-9) return;
      const x = xOf(t);
      out.push('<line x1="' + x.toFixed(1) + '" y1="' + (padT + ph) + '" x2="' + x.toFixed(1) + '" y2="'
        + (padT + ph + 4) + '" stroke="' + axisC + '" stroke-width="1"/>');
      out.push('<text x="' + x.toFixed(1) + '" y="' + (padT + ph + 5 + tSize) + '" text-anchor="middle" '
        + 'font-family="' + fam + '" font-size="' + tSize + '" fill="' + ink + '">'
        + esc(fmt(t, xs.step)) + '</text>');
    });

    /* 轴标题 */
    const xlab = String(S.xlab || '').trim() || 'Risk Threshold';
    out.push('<text x="' + (padL + pw / 2) + '" y="' + (H - 14) + '" text-anchor="middle" font-family="' + fam
      + '" font-size="' + aSize + '" fill="' + ink + '">' + esc(xlab) + '</text>');
    const ylab = String(S.ylab || '').trim() || 'Net Benefit';
    const yy = padT + ph / 2;
    out.push('<text x="18" y="' + yy + '" text-anchor="middle" transform="rotate(-90 18 ' + yy
      + ')" font-family="' + fam + '" font-size="' + aSize + '" fill="' + ink + '">' + esc(ylab) + '</text>');

    /* 图例：右上角 */
    if (S.showLegend !== false) {
      const items = res.curves.map((c, i) => ({ name: c.name, color: colors[i % colors.length], dash: true }));
      if (S.showRef !== false) {
        items.push({ name: 'All', color: S.allColor || '#2f6f9f', dash: false });
        items.push({ name: 'None', color: S.noneColor || '#8f7ec2', dash: true });
      }
      const lh = items.length * (tSize + 8) + 8;
      const lw2 = 76;
      const lx = padL + pw - lw2 - 8;
      const ly = padT + 10;
      out.push('<rect x="' + lx + '" y="' + ly + '" width="' + lw2 + '" height="' + lh
        + '" fill="#ffffff" stroke="#e6e6e6" rx="2" opacity="0.92"/>');
      items.forEach((it, i) => {
        const iy = ly + 8 + i * (tSize + 8);
        out.push('<line x1="' + (lx + 7) + '" y1="' + (iy + 4) + '" x2="' + (lx + 25) + '" y2="' + (iy + 4)
          + '" stroke="' + it.color + '" stroke-width="' + lw + '"' + (it.dash ? ' stroke-dasharray="5 4"' : '') + '/>');
        out.push('<text x="' + (lx + 30) + '" y="' + (iy + 4 + tSize * 0.35) + '" font-family="' + fam
          + '" font-size="' + tSize + '" fill="' + ink + '">' + esc(it.name) + '</text>');
      });
    }

    out.push('</svg>');
    return out.join('');
  }

  root.DCALFIG = { fig: fig, niceScale: niceScale };
})(window);
