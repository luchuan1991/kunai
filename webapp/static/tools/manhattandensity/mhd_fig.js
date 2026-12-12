/* 「曼哈顿 + SNP 密度」组合图：上半散点、下半密度带，共用一条基因组坐标
 *
 * 版式：
 *   - 上：按染色体拼接的散点，纵轴 -log10(P)，染色体交替配色；
 *   - 中：染色体标号（落在两图之间，归属上半张图）；
 *   - 下：与上方严格对齐的密度带，格子颜色越深表示该窗口 SNP 越多；
 *   - 右：密度带的竖直色标。
 * 点用 path 合并（近 4 万个点用 circle 会让 SVG 涨到几 MB）。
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
    blues: ['#f7fbff', '#deebf7', '#c6dbef', '#9ecae1', '#6baed6', '#4292c6', '#2171b5', '#08306b'],
    greens: ['#f7fcf5', '#e5f5e0', '#c7e9c0', '#a1d99b', '#74c476', '#41ab5d', '#238b45', '#005a32'],
    viridis: ['#440154', '#414487', '#2a788e', '#22a884', '#7ad151', '#a8db34', '#d8e219', '#fde725'],
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }

  function fmtNum(v, step) {
    let dec = 0;
    while (dec < 4 && Math.abs(step * Math.pow(10, dec) - Math.round(step * Math.pow(10, dec))) > 1e-9) dec++;
    const s = v.toFixed(dec);
    return s === '-0' ? '0' : s;
  }

  function fig(res, dens, st, extra) {
    const S = st || {};
    const E = extra || {};
    const fam = FONT[S.font] || FONT.Arial;

    const W = Math.max(420, S.width || 900);
    const H = Math.max(320, S.height || 600);
    const hasTitle = !!String(S.title || '').trim() && S.showTitle !== false;

    const showDens = S.showDensity !== false && dens && dens.rows.length;
    const showLeg = showDens && S.showLegend !== false;

    const padL = 64;
    const padR = showLeg ? 84 : 30;
    const padT = hasTitle ? 46 : 24;
    const padB = 58;
    const gap = S.gap == null ? 26 : S.gap;
    const denseH = showDens ? Math.max(10, S.densityH || 34) : 0;

    const avail = H - padT - padB;
    const mhH = Math.max(90, avail - (denseH ? denseH + gap : 0));
    const pw = W - padL - padR;

    const colors = (S.colors && S.colors.length) ? S.colors : ['#4C72B0', '#55A868', '#DD8452', '#8172B3', '#C44E52', '#937860'];
    const ink = S.ink || '#333333';
    const gridC = S.gridColor || '#efefef';
    const axisC = S.axisColor || '#8c8c8c';
    const bg = S.bg || '#ffffff';
    const emptyC = S.emptyColor || '#f4f4f6';
    const ramp = RAMPS[S.ramp] || RAMPS.ylorrd;

    const tSize = S.tickSize || 9;
    const aSize = S.axisSize || 11;
    const titleSize = S.titleSize || 14;
    const ptSize = S.pointSize == null ? 1.8 : S.pointSize;
    const alpha = S.opacity == null ? 0.8 : S.opacity;

    const ys = root.MANH.niceScale(res.maxY, S.yTicks || 5);
    const yOf = (v) => padT + mhH - (Math.min(v, ys.hi) / ys.hi) * mhH;
    const xOf = (v) => padL + (v / res.xMax) * pw;

    const mhBot = padT + mhH;
    const denTop = mhBot + gap;

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="曼哈顿图与 SNP 密度组合图">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="' + bg + '"/>');

    if (hasTitle) {
      out.push('<text x="' + (W / 2) + '" y="26" text-anchor="middle" font-family="' + fam
        + '" font-size="' + titleSize + '" font-weight="600" fill="' + ink + '">' + esc(S.title) + '</text>');
    }

    /* ---------- 横向网格 ---------- */
    if (S.showGrid !== false) {
      ys.ticks.forEach((t) => {
        if (t <= 0) return;
        const y = yOf(t);
        out.push('<line x1="' + padL + '" y1="' + y.toFixed(1) + '" x2="' + (padL + pw)
          + '" y2="' + y.toFixed(1) + '" stroke="' + gridC + '" stroke-width="1"/>');
      });
    }

    /* ---------- 染色体交替底色 ---------- */
    if (S.showBands) {
      res.bands.forEach((b, i) => {
        if (i % 2) return;
        const x1 = xOf(b.start), x2 = xOf(b.end);
        out.push('<rect x="' + x1.toFixed(1) + '" y="' + padT + '" width="' + Math.max(0, x2 - x1).toFixed(1)
          + '" height="' + mhH + '" fill="' + (S.bandColor || '#fafafa') + '"/>');
      });
    }

    /* ---------- 散点：按颜色合并成 path ---------- */
    const groups = new Map();
    res.bands.forEach((b, i) => {
      const c = colors[i % colors.length];
      if (!groups.has(c)) groups.set(c, []);
      const arr = groups.get(c);
      const pts = b.arr;
      for (let k = 0; k < pts.length; k++) {
        arr.push(xOf(pts[k].x).toFixed(1) + ' ' + yOf(pts[k].y).toFixed(1));
      }
    });
    groups.forEach((coords, c) => {
      let d = '';
      for (let i = 0; i < coords.length; i++) d += 'M' + coords[i] + 'h0';
      out.push('<path d="' + d + '" stroke="' + c + '" stroke-width="' + ptSize
        + '" stroke-linecap="round" fill="none" opacity="' + alpha + '"/>');
    });

    /* ---------- 显著性阈值 ---------- */
    (E.thresholds || []).forEach((t) => {
      if (!t.inRange) return;
      const y = yOf(t.y);
      out.push('<line x1="' + padL + '" y1="' + y.toFixed(1) + '" x2="' + (padL + pw) + '" y2="' + y.toFixed(1)
        + '" stroke="' + (t.color || '#C44E52') + '" stroke-width="1" stroke-dasharray="5 4"/>');
      out.push('<text x="' + (padL + pw - 2) + '" y="' + (y - 4).toFixed(1) + '" text-anchor="end" font-family="'
        + fam + '" font-size="' + Math.max(7, tSize - 1) + '" fill="' + (t.color || '#C44E52') + '">'
        + esc(t.label) + '</text>');
    });

    /* ---------- 峰顶标注 ---------- */
    (E.hits || []).forEach((h) => {
      const x = xOf(h.x);
      const y = yOf(h.y);
      out.push('<text x="' + x.toFixed(1) + '" y="' + (y - 6).toFixed(1) + '" text-anchor="middle" font-family="'
        + fam + '" font-size="' + Math.max(6, tSize - 1.5) + '" fill="#666666" '
        + 'paint-order="stroke" stroke="#ffffff" stroke-width="2.4" stroke-linejoin="round">'
        + esc(h.snp) + '</text>');
    });

    /* ---------- 染色体标号（两图之间） ---------- */
    /* 散点底部的基线：没有它，点和编号之间会出现一条突兀的空隙 */
    out.push('<line x1="' + padL + '" y1="' + mhBot + '" x2="' + (padL + pw) + '" y2="' + mhBot
      + '" stroke="' + axisC + '" stroke-width="1"/>');
    res.bands.forEach((b) => {
      out.push('<text x="' + xOf(b.mid).toFixed(1) + '" y="' + (mhBot + 5 + tSize).toFixed(1)
        + '" text-anchor="middle" font-family="' + fam + '" font-size="' + tSize + '" fill="' + ink + '">'
        + esc(b.chr) + '</text>');
    });

    /* ---------- 纵轴 ---------- */
    out.push('<line x1="' + padL + '" y1="' + padT + '" x2="' + padL + '" y2="' + mhBot
      + '" stroke="' + axisC + '" stroke-width="1"/>');
    ys.ticks.forEach((t) => {
      const y = yOf(t);
      out.push('<line x1="' + (padL - 4) + '" y1="' + y.toFixed(1) + '" x2="' + padL + '" y2="' + y.toFixed(1)
        + '" stroke="' + axisC + '" stroke-width="1"/>');
      out.push('<text x="' + (padL - 7) + '" y="' + (y + tSize * 0.35).toFixed(1) + '" text-anchor="end" '
        + 'font-family="' + fam + '" font-size="' + tSize + '" fill="' + ink + '">'
        + esc(fmtNum(t, ys.step)) + '</text>');
    });

    /* ---------- 密度带 ---------- */
    if (showDens) {
      const lab = dens.bin >= 1e6 ? (dens.bin / 1e6) + ' Mb' : Math.round(dens.bin / 1e3) + ' kb';
      dens.rows.forEach((r) => {
        /* 底色只用「真实数据范围」。band 的宽度为了容下编号被放大过（短染色体按总长 1.5% 画），
         * 若按 band 宽度铺底色，X、Y 会露出一大块空白，被误读成「这条染色体没有位点」。 */
        const xA = xOf(r.start);
        const xB = xOf(r.start + r.maxPos);
        const wBand = Math.max(0.6, xB - xA);
        out.push('<rect x="' + xA.toFixed(1) + '" y="' + denTop + '" width="' + wBand.toFixed(1)
          + '" height="' + denseH + '" fill="' + emptyC + '"/>');

        for (let k = 0; k < r.nb; k++) {
          const c = r.cells[k];
          if (!c) continue;
          const x0 = xOf(r.start + k * dens.bin);
          const x1 = xOf(r.start + Math.min((k + 1) * dens.bin, r.maxPos));
          /* 多给 0.4px：格子按小数取整后相邻两格会留下发丝缝，露出底色看着像缺数据 */
          const w = Math.max(0.7, x1 - x0 + 0.4);
          const lv = root.MHD.levelOf(c, dens.maxCount, ramp.length);
          out.push('<rect x="' + x0.toFixed(1) + '" y="' + denTop + '" width="' + w.toFixed(1)
            + '" height="' + denseH + '" fill="' + ramp[lv] + '"/>');
        }

        /* 每条染色体的条带描个细边，染色体之间才有分界 */
        out.push('<rect x="' + xA.toFixed(1) + '" y="' + (denTop + 0.5) + '" width="' + wBand.toFixed(1)
          + '" height="' + (denseH - 1) + '" fill="none" stroke="' + (S.stripBorder || '#e0e0e4')
          + '" stroke-width="0.6"/>');
      });

      /* 色标 */
      if (showLeg) {
        const lx = padL + pw + 16;
        const barW = 12;
        const segH = denseH / ramp.length;
        for (let i = 0; i < ramp.length; i++) {
          const yy = denTop + denseH - (i + 1) * segH;
          out.push('<rect x="' + lx + '" y="' + yy.toFixed(1) + '" width="' + barW + '" height="'
            + (segH + 0.4).toFixed(1) + '" fill="' + ramp[i] + '"/>');
        }
        out.push('<rect x="' + lx + '" y="' + denTop + '" width="' + barW + '" height="' + denseH
          + '" fill="none" stroke="' + axisC + '" stroke-width="0.6"/>');

        const labSize = Math.max(7, tSize - 1);
        out.push('<text x="' + (lx + barW + 4) + '" y="' + (denTop + labSize * 0.9).toFixed(1)
          + '" font-family="' + fam + '" font-size="' + labSize + '" fill="' + ink + '">'
          + dens.maxCount + '</text>');
        out.push('<text x="' + (lx + barW + 4) + '" y="' + (denTop + denseH).toFixed(1)
          + '" font-family="' + fam + '" font-size="' + labSize + '" fill="' + ink + '">0</text>');
        out.push('<text x="' + lx + '" y="' + (denTop + denseH + labSize + 6).toFixed(1)
          + '" font-family="' + fam + '" font-size="' + labSize + '" fill="' + (S.ink || '#666666') + '">'
          + 'SNP/' + esc(lab) + '</text>');
      }
    }

    /* ---------- 轴标题 ---------- */
    const xlab = String(S.xlab || '').trim() || 'Chromosome';
    if (xlab) {
      out.push('<text x="' + (padL + pw / 2) + '" y="' + (H - 14) + '" text-anchor="middle" font-family="' + fam
        + '" font-size="' + aSize + '" fill="' + ink + '">' + esc(xlab) + '</text>');
    }
    const ylab = String(S.ylab || '').trim() || (res.log10 ? '-log10(P)' : 'P');
    if (ylab) {
      const yx = 18, yy = padT + mhH / 2;
      out.push('<text x="' + yx + '" y="' + yy.toFixed(1) + '" text-anchor="middle" transform="rotate(-90 '
        + yx + ' ' + yy.toFixed(1) + ')" font-family="' + fam + '" font-size="' + aSize + '" fill="'
        + ink + '">' + esc(ylab) + '</text>');
    }

    out.push('</svg>');
    return out.join('');
  }

  root.MHDFIG = { fig: fig, RAMPS: RAMPS };
})(window);
