/* SNP 密度热图：一行一条染色体，横向按位置分格，格子颜色表示该窗口内的 SNP 数
 *
 * 版式照原卡片：x 轴在上方标位置（Mb），左侧是染色体号，右下角竖直色标；
 * 行宽按各染色体的实际长度，不拉满整行，短染色体（X/Y）自然很短。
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

  const RAMPS = {
    ylorrd: ['#ffffcc', '#ffeda0', '#fed976', '#feb24c', '#fd8d3c', '#fc4e2a', '#e31a1c', '#b10026'],
    greens: ['#f7fcf5', '#e5f5e0', '#c7e9c0', '#a1d99b', '#74c476', '#41ab5d', '#238b45', '#005a32'],
    spectral: ['#ffffbf', '#d9ef8b', '#a6d96a', '#66bd63', '#fdae61', '#f46d43', '#d53e4f', '#9e0142'],
    viridis: ['#440154', '#414487', '#2a788e', '#22a884', '#7ad151', '#a8db34', '#d8e219', '#fde725'],
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }

  function fig(res, st) {
    const S = st || {};
    const fam = FONT[S.font] || FONT.Arial;
    const n = res.rows.length;

    const rowH = S.rowH || 12;
    const rowGap = S.rowGap == null ? 2 : S.rowGap;
    const padL = 48;
    const padT = 50;
    const padR = S.showLegend === false ? 26 : 92;
    const padB = 24;

    const W = Math.max(360, S.width || 900);
    const H = Math.max(200, S.height || (padT + n * (rowH + rowGap) + padB));
    const pw = W - padL - padR;

    const tSize = S.tickSize || 9;
    const aSize = S.axisSize || 11;
    const titleSize = S.titleSize || 14;
    const ink = S.ink || '#333333';
    const axisC = S.axisColor || '#b8b8b8';
    const emptyC = S.emptyColor || '#f7f7f7';
    const ramp = RAMPS[S.ramp] || RAMPS.ylorrd;

    const hasTitle = !!String(S.title || '').trim() && S.showTitle !== false;
    const maxLen = res.maxLen || 1;
    const xOf = (v) => padL + (v / maxLen) * pw;

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="SNP 密度图">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="' + (S.bg || '#ffffff') + '"/>');

    if (hasTitle) {
      out.push('<text x="' + (W / 2) + '" y="22" text-anchor="middle" font-family="' + fam
        + '" font-size="' + titleSize + '" font-weight="600" fill="' + ink + '">' + esc(S.title) + '</text>');
    }

    /* 顶部 x 轴 */
    const axisY = padT - 14;
    out.push('<line x1="' + padL + '" y1="' + axisY + '" x2="' + (padL + pw) + '" y2="' + axisY
      + '" stroke="' + axisC + '" stroke-width="1"/>');

    /* 位置刻度：以 Mb 为单位，间隔按长度选 */
    const mb = maxLen / 1e6;
    const steps = [10, 20, 25, 50, 100, 200];
    let stepMb = 50;
    for (const s2 of steps) { if (mb / s2 <= 8) { stepMb = s2; break; } }
    for (let v = 0; v <= mb + 1e-9; v += stepMb) {
      const x = xOf(v * 1e6);
      out.push('<line x1="' + x.toFixed(1) + '" y1="' + axisY + '" x2="' + x.toFixed(1) + '" y2="'
        + (axisY + 4) + '" stroke="' + axisC + '" stroke-width="1"/>');
      out.push('<text x="' + x.toFixed(1) + '" y="' + (axisY - 5) + '" text-anchor="middle" font-family="'
        + fam + '" font-size="' + tSize + '" fill="' + ink + '">' + (v === 0 ? '0' : v + 'M') + '</text>');
    }

    /* 每一行 */
    res.rows.forEach((r, i) => {
      const y = padT + i * (rowH + rowGap);
      const rowW = (r.len / maxLen) * pw;
      const cellW = (res.bin / maxLen) * pw;

      /* 行底：无 SNP 的地方留浅灰，让整行轮廓可见 */
      out.push('<rect x="' + padL + '" y="' + y + '" width="' + rowW.toFixed(1) + '" height="' + rowH
        + '" fill="' + emptyC + '"/>');

      r.cells.forEach((c, k) => {
        if (!c) return;
        const x0 = padL + k * cellW;
        const w = Math.min(cellW + 0.4, padL + rowW - x0);
        if (w <= 0) return;
        const lv = root.SNPD.levelOf(c, res.maxCount, ramp.length);
        out.push('<rect x="' + x0.toFixed(1) + '" y="' + y + '" width="' + w.toFixed(1) + '" height="'
          + rowH + '" fill="' + ramp[lv] + '"/>');
      });

      /* 染色体号 */
      out.push('<text x="' + (padL - 8) + '" y="' + (y + rowH / 2 + tSize * 0.35).toFixed(1)
        + '" text-anchor="end" font-family="' + fam + '" font-size="' + tSize + '" fill="' + ink + '">'
        + esc(r.chr) + '</text>');
    });

    /* 色标 */
    if (S.showLegend !== false) {
      const lx = padL + pw + 18;
      const barW = 13;
      const segH = 14;
      const top = padT + 2;
      ramp.forEach((c, i) => {
        const yy = top + (ramp.length - 1 - i) * segH;
        out.push('<rect x="' + lx + '" y="' + yy + '" width="' + barW + '" height="' + segH
          + '" fill="' + c + '" stroke="#ffffff" stroke-width="0.5"/>');
      });
      const barH = ramp.length * segH;
      out.push('<rect x="' + lx + '" y="' + top + '" width="' + barW + '" height="' + barH
        + '" fill="none" stroke="' + axisC + '" stroke-width="0.8"/>');

      const ticks = 4;
      for (let i = 0; i <= ticks; i++) {
        const frac = i / ticks;
        const val = Math.round(res.maxCount * frac);
        const yy = top + barH - frac * barH;
        out.push('<line x1="' + (lx + barW) + '" y1="' + yy.toFixed(1) + '" x2="' + (lx + barW + 4)
          + '" y2="' + yy.toFixed(1) + '" stroke="' + axisC + '" stroke-width="1"/>');
        out.push('<text x="' + (lx + barW + 6) + '" y="' + (yy + tSize * 0.35).toFixed(1)
          + '" font-family="' + fam + '" font-size="' + tSize + '" fill="' + ink + '">' + val + '</text>');
      }
      out.push('<text x="' + lx + '" y="' + (top + barH + 12) + '" font-family="' + fam + '" font-size="'
        + Math.max(7, tSize - 1) + '" fill="' + ink + '">SNP/' + (res.bin / 1e6) + 'Mb</text>');
    }

    out.push('</svg>');
    return out.join('');
  }

  root.SNPDFIG = { fig: fig, RAMPS: RAMPS };
})(window);
