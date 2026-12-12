/* 多轨方形曼哈顿图：同一批位点在多个 trait 上的 -log10(P) 叠在一张图里
 *
 * 版式：x 轴按染色体拼接（块间 0.35% 缝），每个 trait 一条同色散点带；
 * 底部一条染色体色带用来对齐分区；右上图例给 trait 颜色。
 * 12 万个点用 circle 会到 3 MB 以上，这里每个 trait 合成一条 path。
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
    const H = Math.max(260, S.height || 460);
    const hasTitle = !!String(S.title || '').trim() && S.showTitle !== false;

    const padL = 64;
    const padR = 28;
    const padT = hasTitle ? 44 : 20;
    const tSize = S.tickSize || 9;
    const aSize = S.axisSize || 11;
    const titleSize = S.titleSize || 14;
    const bandH = S.showBand === false ? 0 : 9;
    const padB = 12 + tSize + bandH + 8 + (String(S.xlab || '').trim() || true ? 18 : 0);

    const pw = W - padL - padR;
    const ph = H - padT - padB;

    const tColors = (S.colors && S.colors.length) ? S.colors : ['#C44E52', '#E8B33A', '#55A868', '#4C72B0', '#8172B3', '#DD8452'];
    const bColors = (S.bandColors && S.bandColors.length) ? S.bandColors
      : ['#E8B33A', '#55A868', '#4C72B0', '#C44E52', '#8172B3', '#DD8452', '#64B5CD', '#D65FA0'];
    const ink = S.ink || '#333333';
    const gridC = S.gridColor || '#f0f0f0';
    const axisC = S.axisColor || '#8c8c8c';

    const ys = root.MMANH.niceScale(res.maxY, S.yTicks || 5);
    const yOf = (v) => padT + ph - (Math.min(Math.max(v, 0), ys.hi) / ys.hi) * ph;
    const xOf = (v) => padL + (v / res.xMax) * pw;

    const ptSize = S.pointSize == null ? 1.8 : S.pointSize;
    const alpha = S.opacity == null ? 0.55 : S.opacity;

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="多轨曼哈顿图">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="' + (S.bg || '#ffffff') + '"/>');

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

    /* 每个 trait 一条 path。按点数从多到少画：点密的压在下层，
     * 稀疏的 trait 才不会被整片盖掉（两个 trait 数值高度重合时尤其明显） */
    const order = res.traits.map((tr, ti) => {
      let cnt = 0;
      res.bands.forEach((b) => b.arr.forEach((pt) => { if (pt.ys[ti] != null) cnt++; }));
      return { ti: ti, name: tr, cnt: cnt };
    }).sort((a, b) => b.cnt - a.cnt);

    order.forEach((o) => {
      const segs = [];
      res.bands.forEach((b) => {
        b.arr.forEach((pt) => {
          const y = pt.ys[o.ti];
          if (y == null) return;
          segs.push(xOf(pt.x).toFixed(1) + ' ' + yOf(y).toFixed(1));
        });
      });
      if (!segs.length) return;
      out.push('<path d="M' + segs.join('h0M') + 'h0" stroke="' + tColors[o.ti % tColors.length]
        + '" stroke-width="' + ptSize + '" stroke-linecap="round" fill="none" opacity="' + alpha + '"/>');
    });

    /* 染色体色带 */
    if (bandH > 0) {
      const by = padT + ph + 3;
      res.bands.forEach((b, i) => {
        const x1 = xOf(b.start);
        const x2 = xOf(b.end);
        out.push('<rect x="' + x1.toFixed(1) + '" y="' + by + '" width="' + Math.max(1, x2 - x1).toFixed(1)
          + '" height="' + bandH + '" fill="' + bColors[i % bColors.length] + '"/>');
      });
    }

    /* 阈值线 */
    (E.thresholds || []).forEach((t) => {
      if (!t.inRange) return;
      const y = yOf(t.y);
      out.push('<line x1="' + padL + '" y1="' + y.toFixed(1) + '" x2="' + (padL + pw) + '" y2="' + y.toFixed(1)
        + '" stroke="' + (t.color || '#888888') + '" stroke-width="1" stroke-dasharray="5 4" opacity="0.85"/>');
      out.push('<text x="' + (padL + pw - 2) + '" y="' + (y - 4).toFixed(1) + '" text-anchor="end" font-family="'
        + fam + '" font-size="' + Math.max(7, tSize - 1) + '" fill="' + (t.color || '#888888') + '">'
        + esc(t.label) + '</text>');
    });

    /* x 轴与染色体标号 */
    const axisY = padT + ph;
    out.push('<line x1="' + padL + '" y1="' + axisY + '" x2="' + (padL + pw) + '" y2="' + axisY
      + '" stroke="' + axisC + '" stroke-width="1"/>');
    const labelY = axisY + 3 + bandH + 4 + tSize;
    res.bands.forEach((b) => {
      out.push('<text x="' + xOf(b.mid).toFixed(1) + '" y="' + labelY + '" text-anchor="middle" font-family="'
        + fam + '" font-size="' + tSize + '" fill="' + ink + '">' + esc(b.chr) + '</text>');
    });

    /* y 轴 */
    out.push('<line x1="' + padL + '" y1="' + padT + '" x2="' + padL + '" y2="' + axisY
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
    out.push('<text x="' + (padL + pw / 2) + '" y="' + (H - 12) + '" text-anchor="middle" font-family="' + fam
      + '" font-size="' + aSize + '" fill="' + ink + '">' + esc(xlab) + '</text>');
    const ylab = String(S.ylab || '').trim() || (res.log10 ? '-log10(P)' : 'P');
    const yy = padT + ph / 2;
    out.push('<text x="16" y="' + yy + '" text-anchor="middle" transform="rotate(-90 16 ' + yy + ')" font-family="'
      + fam + '" font-size="' + aSize + '" fill="' + ink + '">' + esc(ylab) + '</text>');

    /* 图例：右上角 */
    if (S.showLegend !== false) {
      const lw = Math.max(70, 24 + Math.max.apply(null, res.traits.map((t) => String(t).length)) * (tSize * 0.72));
      const lh = 14 + res.traits.length * (tSize + 6);
      const lx = padL + pw - lw - 6;
      const ly = padT + 8;
      out.push('<rect x="' + lx + '" y="' + ly + '" width="' + lw.toFixed(0) + '" height="' + lh
        + '" fill="#ffffff" stroke="#e2e2e2" rx="3" opacity="0.92"/>');
      res.traits.forEach((tr, i) => {
        const iy = ly + 8 + i * (tSize + 6);
        out.push('<rect x="' + (lx + 7) + '" y="' + iy + '" width="9" height="9" rx="1.5" fill="'
          + tColors[i % tColors.length] + '"/>');
        out.push('<text x="' + (lx + 21) + '" y="' + (iy + tSize * 0.85) + '" font-family="' + fam
          + '" font-size="' + tSize + '" fill="' + ink + '">' + esc(tr) + '</text>');
      });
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

  root.MMFIG = { fig: fig };
})(window);
