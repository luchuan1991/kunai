/* 方形曼哈顿图：全基因组散点，x 沿染色体拼接，y 是 -log10(P)
 *
 * 版式照原卡片：
 *   x 轴按染色体顺序拼接（每条从 0 起，缝隙 0.35%），染色体标号落在各自中点；
 *   染色体交替配色，点用 path 合并（近 4 万个点用 circle 会让 SVG 涨到几 MB）；
 *   水平虚线是显著性阈值，超出当前 y 范围的阈值不画，只在状态栏说明。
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

  function fig(res, st, extra) {
    const S = st || {};
    const E = extra || {};
    const fam = FONT[S.font] || FONT.Arial;

    const W = Math.max(360, S.width || 900);
    const H = Math.max(240, S.height || 430);
    const hasTitle = !!String(S.title || '').trim() && S.showTitle !== false;

    const padL = 62;
    const padR = 28;
    const padT = hasTitle ? 44 : 22;
    const padB = 54;
    const pw = W - padL - padR;
    const ph = H - padT - padB;

    const colors = (S.colors && S.colors.length) ? S.colors : ['#4C72B0', '#55A868', '#DD8452', '#8172B3', '#C44E52', '#937860'];
    const ink = S.ink || '#333333';
    const gridC = S.gridColor || '#efefef';
    const axisC = S.axisColor || '#8c8c8c';
    const bg = S.bg || '#ffffff';

    const ys = root.MANH.niceScale(res.maxY, S.yTicks || 5);
    const yOf = (v) => padT + ph - (Math.min(v, ys.hi) / ys.hi) * ph;
    const xOf = (v) => padL + (v / res.xMax) * pw;

    const tSize = S.tickSize || 9;
    const aSize = S.axisSize || 11;
    const titleSize = S.titleSize || 14;
    const ptSize = S.pointSize == null ? 2.2 : S.pointSize;
    const alpha = S.opacity == null ? 0.85 : S.opacity;

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="曼哈顿图">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="' + bg + '"/>');

    if (hasTitle) {
      out.push('<text x="' + (W / 2) + '" y="26" text-anchor="middle" font-family="' + fam
        + '" font-size="' + titleSize + '" font-weight="600" fill="' + ink + '">' + esc(S.title) + '</text>');
    }

    /* 横向网格 */
    if (S.showGrid !== false) {
      ys.ticks.forEach((t) => {
        if (t <= 0) return;
        const y = yOf(t);
        out.push('<line x1="' + padL + '" y1="' + y.toFixed(1) + '" x2="' + (padL + pw)
          + '" y2="' + y.toFixed(1) + '" stroke="' + gridC + '" stroke-width="1"/>');
      });
    }

    /* 染色体交替底色（很淡，起分组提示） */
    if (S.showBands) {
      res.bands.forEach((b, i) => {
        if (i % 2) return;
        const x1 = xOf(b.start);
        const x2 = xOf(b.end);
        out.push('<rect x="' + x1.toFixed(1) + '" y="' + padT + '" width="' + Math.max(0, x2 - x1).toFixed(1)
          + '" height="' + ph + '" fill="' + (S.bandColor || '#fafafa') + '"/>');
      });
    }

    /* 散点：按颜色分组，合并成一条 path，用 h0 + round cap 画点 */
    const groups = new Map();
    res.bands.forEach((b, i) => {
      const c = colors[i % colors.length];
      if (!groups.has(c)) groups.set(c, []);
      const arr = groups.get(c);
      b.arr.forEach((pt) => {
        arr.push(xOf(pt.x).toFixed(1) + ' ' + yOf(pt.y).toFixed(1));
      });
    });
    groups.forEach((coords, c) => {
      let d = '';
      for (let i = 0; i < coords.length; i++) d += 'M' + coords[i] + 'h0';
      out.push('<path d="' + d + '" stroke="' + c + '" stroke-width="' + ptSize
        + '" stroke-linecap="round" fill="none" opacity="' + alpha + '"/>');
    });

    /* 阈值线 */
    (E.thresholds || []).forEach((t) => {
      if (!t.inRange) return;
      const y = yOf(t.y);
      out.push('<line x1="' + padL + '" y1="' + y.toFixed(1) + '" x2="' + (padL + pw) + '" y2="' + y.toFixed(1)
        + '" stroke="' + (t.color || '#C44E52') + '" stroke-width="1" stroke-dasharray="5 4"/>');
      out.push('<text x="' + (padL + pw - 2) + '" y="' + (y - 4).toFixed(1) + '" text-anchor="end" font-family="'
        + fam + '" font-size="' + Math.max(7, tSize - 1) + '" fill="' + (t.color || '#C44E52') + '">'
        + esc(t.label) + '</text>');
    });

    /* 顶部位点标注 */
    (E.hits || []).forEach((h) => {
      const x = xOf(h.x);
      const y = yOf(h.y);
      out.push('<text x="' + x.toFixed(1) + '" y="' + (y - 6).toFixed(1) + '" text-anchor="middle" font-family="'
        + fam + '" font-size="' + Math.max(6, tSize - 1.5) + '" fill="#666666" '
        + 'paint-order="stroke" stroke="#ffffff" stroke-width="2.4" stroke-linejoin="round">'
        + esc(h.snp) + '</text>');
    });

    /* x 轴：染色体标号 */
    out.push('<line x1="' + padL + '" y1="' + (padT + ph) + '" x2="' + (padL + pw) + '" y2="' + (padT + ph)
      + '" stroke="' + axisC + '" stroke-width="1"/>');
    res.bands.forEach((b) => {
      const x = xOf(b.mid);
      out.push('<text x="' + x.toFixed(1) + '" y="' + (padT + ph + 5 + tSize) + '" text-anchor="middle" '
        + 'font-family="' + fam + '" font-size="' + tSize + '" fill="' + ink + '">' + esc(b.chr) + '</text>');
    });

    /* y 轴 */
    out.push('<line x1="' + padL + '" y1="' + padT + '" x2="' + padL + '" y2="' + (padT + ph)
      + '" stroke="' + axisC + '" stroke-width="1"/>');
    ys.ticks.forEach((t) => {
      const y = yOf(t);
      out.push('<line x1="' + (padL - 4) + '" y1="' + y.toFixed(1) + '" x2="' + padL + '" y2="' + y.toFixed(1)
        + '" stroke="' + axisC + '" stroke-width="1"/>');
      out.push('<text x="' + (padL - 7) + '" y="' + (y + tSize * 0.35).toFixed(1) + '" text-anchor="end" '
        + 'font-family="' + fam + '" font-size="' + tSize + '" fill="' + ink + '">'
        + esc(fmtNum(t, ys.step)) + '</text>');
    });

    /* 轴标题 */
    const xlab = String(S.xlab || '').trim() || 'Chromosome';
    if (xlab) {
      out.push('<text x="' + (padL + pw / 2) + '" y="' + (H - 14) + '" text-anchor="middle" font-family="' + fam
        + '" font-size="' + aSize + '" fill="' + ink + '">' + esc(xlab) + '</text>');
    }
    const ylab = String(S.ylab || '').trim() || (res.log10 ? '-log10(P)' : 'P');
    if (ylab) {
      const yx = 16, yy = padT + ph / 2;
      out.push('<text x="' + yx + '" y="' + yy + '" text-anchor="middle" transform="rotate(-90 ' + yx + ' '
        + yy + ')" font-family="' + fam + '" font-size="' + aSize + '" fill="' + ink + '">' + esc(ylab) + '</text>');
    }

    out.push('</svg>');
    return out.join('');
  }

  function fmtNum(v, step) {
    let dec = 0;
    while (dec < 4 && Math.abs(step * Math.pow(10, dec) - Math.round(step * Math.pow(10, dec))) > 1e-9) dec++;
    const s = v.toFixed(dec);
    return s === '-0' ? '0' : s;
  }

  root.MANFIG = { fig: fig };
})(window);
