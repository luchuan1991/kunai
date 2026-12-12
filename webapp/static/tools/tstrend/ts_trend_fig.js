/* 时间序列趋势图：历史折线 + 预测折线 + 两层置信带
 *
 * 版式照原卡片：x 轴是年份（小数年，月度间隔 1/12），y 轴是观测值；
 * 置信带从最后一个历史点张开，外浅内深两层，中间夹一条预测线。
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

  function fmtNum(v) {
    const a = Math.abs(v);
    if (a >= 10000) return (v / 1000).toFixed(0) + 'k';
    if (a >= 1000) return v.toFixed(0).replace(/\B(?=(\d{3})+(?!\d))/g, ',');
    if (a >= 10) return v.toFixed(0);
    return String(Math.round(v * 100) / 100);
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
    const d = res.data;

    const W = Math.max(360, S.width || 760);
    const H = Math.max(260, S.height || 480);
    const hasTitle = !!String(S.title || '').trim() && S.showTitle !== false;

    const padL = 68;
    const padR = 30;
    const padT = hasTitle ? 46 : 24;
    const padB = 56;
    const pw = W - padL - padR;
    const ph = H - padT - padB;

    const ink = S.ink || '#333333';
    const axisC = S.axisColor || '#9a9a9a';
    const gridC = S.gridColor || '#f2f2f2';
    const histC = S.histColor || '#5f5f5f';
    const predC = S.predColor || '#5f5f5f';
    const c95 = S.band95Color || '#f4a259';
    const c80 = S.band80Color || '#f7d154';
    const tSize = S.tickSize || 9;
    const aSize = S.axisSize || 11;
    const titleSize = S.titleSize || 14;
    const lw = S.lineWidth || 1.5;

    /* 范围：历史 + 两层区间都要包住 */
    let yMin = Infinity, yMax = -Infinity;
    d.y.forEach((v) => { if (v < yMin) yMin = v; if (v > yMax) yMax = v; });
    res.b2.lo.forEach((v) => { if (v < yMin) yMin = v; });
    res.b2.hi.forEach((v) => { if (v > yMax) yMax = v; });
    res.b1.lo.forEach((v) => { if (v < yMin) yMin = v; });
    res.b1.hi.forEach((v) => { if (v > yMax) yMax = v; });

    const ys = niceScale(yMin - (yMax - yMin) * 0.04, yMax + (yMax - yMin) * 0.06, 6);

    const x0 = d.t[0];
    /* 右侧留一个多月的余量，否则置信带的最后一列会贴着边框 */
    const x1 = res.futT[res.futT.length - 1] + 0.12;
    const xOf = (v) => padL + ((v - x0) / (x1 - x0)) * pw;
    const yOf = (v) => padT + ph - ((v - ys.lo) / (ys.hi - ys.lo)) * ph;

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="时间序列趋势图">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="' + (S.bg || '#ffffff') + '"/>');

    if (hasTitle) {
      out.push('<text x="' + (W / 2) + '" y="26" text-anchor="middle" font-family="' + fam
        + '" font-size="' + titleSize + '" font-weight="600" fill="' + ink + '">' + esc(S.title) + '</text>');
    }

    /* 网格 */
    if (S.showGrid !== false) {
      ys.ticks.forEach((t) => {
        out.push('<line x1="' + padL + '" y1="' + yOf(t).toFixed(1) + '" x2="' + (padL + pw) + '" y2="'
          + yOf(t).toFixed(1) + '" stroke="' + gridC + '" stroke-width="1"/>');
      });
    }

    /* 置信带：从最后一个历史点张开 */
    const lastT = d.t[d.t.length - 1];
    const lastV = d.y[d.y.length - 1];

    function poly(lo, hi, fill, alpha) {
      const pts = [];
      pts.push([lastT, lastV]);
      hi.forEach((v, k) => pts.push([res.futT[k], v]));
      for (let k = res.futT.length - 1; k >= 0; k--) pts.push([res.futT[k], lo[k]]);
      const p = pts.map((q) => xOf(q[0]).toFixed(1) + ',' + yOf(q[1]).toFixed(1)).join(' ');
      return '<polygon points="' + p + '" fill="' + fill + '" opacity="' + alpha + '" stroke="none"/>';
    }

    out.push(poly(res.b2.lo, res.b2.hi, c95, 0.36));
    out.push(poly(res.b1.lo, res.b1.hi, c80, 0.62));

    /* 预测线 */
    let dpred = 'M' + xOf(lastT).toFixed(1) + ' ' + yOf(lastV).toFixed(1);
    res.pred.forEach((v, k) => { dpred += 'L' + xOf(res.futT[k]).toFixed(1) + ' ' + yOf(v).toFixed(1); });
    out.push('<path d="' + dpred + '" fill="none" stroke="' + predC + '" stroke-width="' + (lw + 0.3) + '"/>');

    /* 历史线：缺数据的月份断开 */
    let dhist = '';
    let pen = false;
    d.series.forEach((p, i) => {
      if (p.missing) { pen = false; return; }
      const X = xOf(d.t[i]).toFixed(1);
      const Y = yOf(d.y[i]).toFixed(1);
      dhist += (pen ? 'L' : 'M') + X + ' ' + Y;
      pen = true;
    });
    out.push('<path d="' + dhist + '" fill="none" stroke="' + histC + '" stroke-width="' + lw
      + '" stroke-linejoin="round"/>');

    /* 坐标轴 */
    out.push('<line x1="' + padL + '" y1="' + padT + '" x2="' + padL + '" y2="' + (padT + ph)
      + '" stroke="' + axisC + '" stroke-width="1"/>');
    out.push('<line x1="' + padL + '" y1="' + (padT + ph) + '" x2="' + (padL + pw) + '" y2="' + (padT + ph)
      + '" stroke="' + axisC + '" stroke-width="1"/>');

    /* y 刻度 */
    ys.ticks.forEach((t) => {
      out.push('<line x1="' + (padL - 4) + '" y1="' + yOf(t).toFixed(1) + '" x2="' + padL + '" y2="'
        + yOf(t).toFixed(1) + '" stroke="' + axisC + '" stroke-width="1"/>');
      out.push('<text x="' + (padL - 7) + '" y="' + (yOf(t) + tSize * 0.35).toFixed(1) + '" text-anchor="end" '
        + 'font-family="' + fam + '" font-size="' + tSize + '" fill="' + ink + '">' + fmtNum(t) + '</text>');
    });

    /* x 刻度：整年，间隔按跨度定 */
    const yearStart = Math.ceil(x0);
    const yearEnd = Math.floor(x1);
    const span = yearEnd - yearStart;
    const yStep = span > 20 ? 5 : (span > 10 ? 2 : 2);
    for (let yv = yearStart; yv <= yearEnd; yv += yStep) {
      const x = xOf(yv);
      out.push('<line x1="' + x.toFixed(1) + '" y1="' + (padT + ph) + '" x2="' + x.toFixed(1) + '" y2="'
        + (padT + ph + 4) + '" stroke="' + axisC + '" stroke-width="1"/>');
      out.push('<text x="' + x.toFixed(1) + '" y="' + (padT + ph + 5 + tSize) + '" text-anchor="middle" '
        + 'font-family="' + fam + '" font-size="' + tSize + '" fill="' + ink + '">' + yv + '</text>');
    }

    /* 预测起点竖线 */
    if (S.showSplit !== false) {
      const xs = xOf(lastT);
      out.push('<line x1="' + xs.toFixed(1) + '" y1="' + padT + '" x2="' + xs.toFixed(1) + '" y2="' + (padT + ph)
        + '" stroke="' + axisC + '" stroke-width="0.9" stroke-dasharray="4 4" opacity="0.7"/>');
    }

    /* 轴标题 */
    const xlab = String(S.xlab || '').trim() || 'year';
    out.push('<text x="' + (padL + pw / 2) + '" y="' + (H - 14) + '" text-anchor="middle" font-family="' + fam
      + '" font-size="' + aSize + '" fill="' + ink + '">' + esc(xlab) + '</text>');
    const ylab = String(S.ylab || '').trim() || 'value';
    const yy = padT + ph / 2;
    out.push('<text x="18" y="' + yy + '" text-anchor="middle" transform="rotate(-90 18 ' + yy
      + ')" font-family="' + fam + '" font-size="' + aSize + '" fill="' + ink + '">' + esc(ylab) + '</text>');

    out.push('</svg>');
    return out.join('');
  }

  root.TSDFIG = { fig: fig };
})(window);
