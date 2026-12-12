/* 时间序列 ACF / PACF：上下两张棒状图，共享 x 轴（Lag）
 *
 * 版式照原卡片：
 *   上块 ACF、下块 PACF，各自一条零线；
 *   蓝色虚线 ±1.96/√n 是白噪声置信带，棒子超出即显著；
 *   x 轴刻度两块都画，轴标题只在下块出现。
 * 只输出 SVG，不做 DOM 操作。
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

  /* 对称 / 单侧 nice 刻度 */
  function niceTicks(lo, hi, want) {
    const n = want || 5;
    if (hi - lo < 1e-9) { hi = lo + 1; }
    const raw = (hi - lo) / n;
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const nz = raw / mag;
    let step;
    if (nz <= 1) step = 1;
    else if (nz <= 2) step = 2;
    else if (nz <= 5) step = 5;
    else step = 10;
    step *= mag;
    const s = Math.floor(lo / step) * step;
    const e = Math.ceil(hi / step) * step;
    const ticks = [];
    const cnt = Math.round((e - s) / step);
    for (let i = 0; i <= cnt; i++) ticks.push(Math.round((s + i * step) / step) * step);
    return { lo: s, hi: e, step: step, ticks: ticks };
  }

  function fmtTick(v, step) {
    /* 小数位按步长本身推：0.25 要 2 位，0.2 要 1 位 */
    let dec = 0;
    while (dec < 4 && Math.abs(step * Math.pow(10, dec) - Math.round(step * Math.pow(10, dec))) > 1e-9) dec++;
    const s = v.toFixed(dec);
    return s === '-0' ? '0' : s;
  }

  function fig(res, st) {
    const S = st || {};
    const fam = FONT[S.font] || FONT.Arial;

    const W = Math.max(360, S.width || 780);
    const H = Math.max(300, S.height || 640);
    const hasTitle = !!String(S.title || '').trim() && S.showTitle !== false;

    const padL = 74;
    const padR = 28;
    const padT = hasTitle ? 42 : 16;
    const gapV = 52;
    const padB = 52;

    const blockH = (H - padT - padB - gapV) / 2;

    const ink = S.ink || '#333333';
    const ciC = S.ciColor || '#3b7fd4';
    const zeroC = S.zeroColor || '#8c8c8c';
    const bg = S.bg || '#ffffff';

    const tSize = S.tickSize || 9;
    const aSize = S.axisSize || 11;
    const titleSize = S.titleSize || 13;
    const lw = S.stemWidth || 1;
    const capW = S.showCap === false ? 0 : (S.capWidth == null ? 3.6 : S.capWidth);

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="时间序列 ACF 与 PACF">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="' + bg + '"/>');

    if (hasTitle) {
      out.push('<text x="' + (W / 2) + '" y="26" text-anchor="middle" font-family="' + fam
        + '" font-size="' + titleSize + '" font-weight="600" fill="' + ink + '">' + esc(S.title) + '</text>');
    }

    const pw = W - padL - padR;
    const maxLag = res.maxLag;
    const xOf = (k) => padL + (k / Math.max(1, maxLag)) * pw;

    const xScale = niceTicks(0, maxLag, 4);

    function block(values, top, ylab, showXlab, isAcf) {
      const start = isAcf ? 0 : 1;   /* PACF 的 lag0 恒为 1，不画也不参与定界 */
      const bottom = top + blockH;

      /* y 轴范围：ACF 上限定在 1（lag0 恒为 1），PACF 取对称 */
      let lo, hi;
      if (isAcf) {
        const mn = Math.min.apply(null, values.slice(start));
        lo = Math.min(-0.05, mn * 1.15);
        hi = 1;
      } else {
        let mx = 0;
        for (let k = start; k < values.length; k++) { if (Math.abs(values[k]) > mx) mx = Math.abs(values[k]); }
        mx = Math.max(0.1, mx * 1.15);
        lo = -mx;
        hi = mx;
      }
      const ys = niceTicks(lo, hi, isAcf ? 6 : 5);
      const yOf = (v) => bottom - (v - ys.lo) / (ys.hi - ys.lo) * blockH;

      /* 横向网格 */
      if (S.showGrid) {
        ys.ticks.forEach((t) => {
          const y = yOf(t);
          out.push('<line x1="' + padL + '" y1="' + y.toFixed(1) + '" x2="' + (padL + pw)
            + '" y2="' + y.toFixed(1) + '" stroke="#eeeeee" stroke-width="1"/>');
        });
      }

      /* 零线 */
      const y0 = yOf(0);
      out.push('<line x1="' + padL + '" y1="' + y0.toFixed(1) + '" x2="' + (padL + pw)
        + '" y2="' + y0.toFixed(1) + '" stroke="' + zeroC + '" stroke-width="0.9"/>');

      /* 置信带 */
      if (S.showCi !== false) {
        [res.ci, -res.ci].forEach((v) => {
          const y = yOf(v);
          out.push('<line x1="' + padL + '" y1="' + y.toFixed(1) + '" x2="' + (padL + pw)
            + '" y2="' + y.toFixed(1) + '" stroke="' + ciC + '" stroke-width="1" stroke-dasharray="4 3"/>');
        });
      }

      /* 棒子 */
      for (let k = start; k < values.length; k++) {
        const v = values[k];
        const x = xOf(k);
        const y = yOf(v);
        out.push('<line x1="' + x.toFixed(2) + '" y1="' + y0.toFixed(2) + '" x2="' + x.toFixed(2)
          + '" y2="' + y.toFixed(2) + '" stroke="' + ink + '" stroke-width="' + lw + '"/>');
        if (capW > 0) {
          out.push('<line x1="' + (x - capW).toFixed(2) + '" y1="' + y.toFixed(2) + '" x2="'
            + (x + capW).toFixed(2) + '" y2="' + y.toFixed(2) + '" stroke="' + ink
            + '" stroke-width="' + lw + '"/>');
        }
      }

      /* y 轴 */
      out.push('<line x1="' + padL + '" y1="' + top + '" x2="' + padL + '" y2="' + bottom
        + '" stroke="' + zeroC + '" stroke-width="0.9"/>');
      ys.ticks.forEach((t) => {
        const y = yOf(t);
        out.push('<line x1="' + (padL - 4) + '" y1="' + y.toFixed(1) + '" x2="' + padL
          + '" y2="' + y.toFixed(1) + '" stroke="' + zeroC + '" stroke-width="0.9"/>');
        out.push('<text x="' + (padL - 7) + '" y="' + (y + tSize * 0.35).toFixed(1)
          + '" text-anchor="end" font-family="' + fam + '" font-size="' + tSize + '" fill="' + ink + '">'
          + esc(fmtTick(t, ys.step)) + '</text>');
      });

      /* y 轴标题 */
      const yx = 16;
      const yy = top + blockH / 2;
      out.push('<text x="' + yx + '" y="' + yy + '" text-anchor="middle" transform="rotate(-90 '
        + yx + ' ' + yy + ')" font-family="' + fam + '" font-size="' + aSize + '" fill="' + ink + '">'
        + esc(ylab) + '</text>');

      /* x 轴（两块都画刻度） */
      xScale.ticks.forEach((k) => {
        if (k > maxLag) return;
        const x = xOf(k);
        out.push('<line x1="' + x.toFixed(1) + '" y1="' + bottom + '" x2="' + x.toFixed(1)
          + '" y2="' + (bottom + 4) + '" stroke="' + zeroC + '" stroke-width="0.9"/>');
        out.push('<text x="' + x.toFixed(1) + '" y="' + (bottom + 5 + tSize) + '" text-anchor="middle" '
          + 'font-family="' + fam + '" font-size="' + tSize + '" fill="' + ink + '">' + k + '</text>');
      });
      out.push('<line x1="' + padL + '" y1="' + bottom + '" x2="' + (padL + pw) + '" y2="' + bottom
        + '" stroke="' + zeroC + '" stroke-width="0.9"/>');

      if (showXlab) {
        out.push('<text x="' + (padL + pw / 2) + '" y="' + (H - 12) + '" text-anchor="middle" '
          + 'font-family="' + fam + '" font-size="' + aSize + '" fill="' + ink + '">'
          + esc(String(S.xlab || 'Lag')) + '</text>');
      }
    }

    block(res.acf, padT, String(S.ylab1 || 'ACF'), false, true);
    block(res.pacf, padT + blockH + gapV, String(S.ylab2 || 'PACF'), true, false);

    out.push('</svg>');
    return out.join('');
  }

  root.TSFIG = { fig: fig };
})(window);
