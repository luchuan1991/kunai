/* Mfuzz 软聚类图：每个簇一个面板，画该簇基因的标准化表达曲线，颜色深浅表示隶属度
 *
 * 版式：c 个面板按近正方形排布，共享 y 范围与同一根隶属度色标；
 * 只有最下面一行标时间、最左一列标刻度，避免重复占地方。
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

  function hex2rgb(h) {
    const s = String(h).replace('#', '');
    return [parseInt(s.slice(0, 2), 16), parseInt(s.slice(2, 4), 16), parseInt(s.slice(4, 6), 16)];
  }

  function mix(a, b, t) {
    return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
  }

  function rampAt(cols, t) {
    const c0 = hex2rgb(cols[0]), c1 = hex2rgb(cols[1]), c2 = hex2rgb(cols[2]);
    const x = Math.max(0, Math.min(1, t));
    const rgb = x < 0.5 ? mix(c0, c1, x / 0.5) : mix(c1, c2, (x - 0.5) / 0.5);
    return 'rgb(' + Math.round(rgb[0]) + ',' + Math.round(rgb[1]) + ',' + Math.round(rgb[2]) + ')';
  }

  function niceTicks(lo, hi, want) {
    const span = Math.max(1e-9, hi - lo);
    const raw = span / Math.max(1, want);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const nz = raw / mag;
    const step = (nz <= 1 ? 1 : nz <= 2 ? 2 : nz <= 2.5 ? 2.5 : nz <= 5 ? 5 : 10) * mag;
    const a = Math.floor(lo / step + 1e-9) * step;
    const b = Math.ceil(hi / step - 1e-9) * step;
    const out = [];
    for (let v = a; v <= b + step * 1e-9; v += step) out.push(Math.round(v / step) * step);
    let dec = 0;
    while (dec < 3 && Math.abs(step * Math.pow(10, dec) - Math.round(step * Math.pow(10, dec))) > 1e-9) dec++;
    return { ticks: out, dec: dec, lo: a, hi: b };
  }

  function fig(data, res, st) {
    const S = st || {};
    const fam = FONT[S.font] || FONT.Arial;
    const W = Math.max(360, S.width || 760);
    const H = Math.max(280, S.height || 620);
    const c = res.c;
    const p = res.p;
    const hasTitle = !!String(S.title || '').trim() && S.showTitle !== false;

    const ncol = S.gridCols ? Math.max(1, Math.min(c, S.gridCols)) : Math.ceil(Math.sqrt(c));
    const nrow = Math.ceil(c / ncol);

    const padL = S.showY ? 40 : 12;
    const padR = S.showLegend === false ? 16 : 74;
    const padT = (hasTitle ? 24 : 8) + (S.showTitles === false ? 0 : 16);
    const padB = 34;
    const gapX = 24, gapY = 8;

    const pw = (W - padL - padR - gapX * (ncol - 1)) / ncol;
    const ph = (H - padT - padB - gapY * (nrow - 1)) / nrow;

    /* y 范围全簇共用：面板之间才能横向比。
     * 用分位数而不是极值，避免一两根离群曲线把其它面板压扁。 */
    const sorted = Array.prototype.slice.call(data.X).sort((a, b) => a - b);
    const q = (f) => sorted[Math.max(0, Math.min(sorted.length - 1, Math.floor(f * (sorted.length - 1))))];
    const yt = niceTicks(Math.max(-3.5, q(0.01)), Math.min(3.5, q(0.99)), 4);

    const cols = (S.colors && S.colors.length >= 3) ? S.colors : ['#EDE9C8', '#3E8E9C', '#8B1A6B'];
    /* 色标按实际隶属度范围拉伸。固定 0~1 时，c=9、m=2 下大多数基因的隶属度都 >0.5，
     * 曲线会挤在同一个深色上、看不出差异；图例也照实标出这个范围。 */
    let uMin = Infinity, uMax = -Infinity;
    for (let i = 0; i < data.n; i++) {
      const v = res.bestU[i];
      if (v < uMin) uMin = v;
      if (v > uMax) uMax = v;
    }
    if (!isFinite(uMin)) { uMin = 0; uMax = 1; }
    if (uMax - uMin < 1e-6) { uMin = Math.max(0, uMin - 0.01); uMax = uMin + 0.02; }
    const maxU = uMax, minU = uMin;

    const tSize = S.tickSize || 8;
    const aSize = S.axisSize || 10;
    const lw = S.lineWidth == null ? 0.9 : S.lineWidth;
    const alpha = S.opacity == null ? 0.85 : S.opacity;

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="Mfuzz 聚类">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="' + (S.bg || '#ffffff') + '"/>');
    if (hasTitle) {
      out.push('<text x="' + (W / 2) + '" y="17" text-anchor="middle" font-family="' + fam
        + '" font-size="' + (S.titleSize || 13) + '" font-weight="600" fill="' + (S.ink || '#333') + '">'
        + esc(S.title) + '</text>');
    }

    for (let j = 0; j < c; j++) {
      const ci = j % ncol, ri = Math.floor(j / ncol);
      const x0 = padL + ci * (pw + gapX);
      const y0 = padT + ri * (ph + gapY);
      const isBottom = ri === nrow - 1 || j + ncol >= c;
      const isLeft = ci === 0;

      /* 面板边框 */
      out.push('<rect x="' + x0.toFixed(1) + '" y="' + y0.toFixed(1) + '" width="' + pw.toFixed(1)
        + '" height="' + ph.toFixed(1) + '" fill="' + (S.panelBg || 'none') + '" stroke="'
        + (S.axisColor || '#cccccc') + '" stroke-width="0.8"/>');

      if (S.showTitles !== false) {
        out.push('<text x="' + (x0 + pw / 2).toFixed(1) + '" y="' + (y0 - 4).toFixed(1) + '" text-anchor="middle" '
          + 'font-family="' + fam + '" font-size="' + (S.panelTitleSize || 9) + '" fill="' + (S.ink || '#333')
          + '">Cluster' + (j + 1) + '</text>');
      }

      /* y 轴刻度（只画左列） */
      if (S.showY !== false) {
        yt.ticks.forEach((v) => {
          if (v < yt.lo - 1e-9 || v > yt.hi + 1e-9) return;
          const y = y0 + ph - ((v - yt.lo) / (yt.hi - yt.lo)) * ph;
          if (isLeft) {
            out.push('<line x1="' + (x0 - 3) + '" y1="' + y.toFixed(1) + '" x2="' + x0 + '" y2="' + y.toFixed(1)
              + '" stroke="#bbb" stroke-width="0.8"/>');
            out.push('<text x="' + (x0 - 5) + '" y="' + (y + tSize * 0.35).toFixed(1) + '" text-anchor="end" '
              + 'font-family="' + fam + '" font-size="' + tSize + '" fill="' + (S.ink || '#333') + '">'
              + v.toFixed(yt.dec) + '</text>');
          }
        });
      }

      /* 基线 y=0 */
      if (yt.lo <= 0 && yt.hi >= 0) {
        const yz = y0 + ph - ((0 - yt.lo) / (yt.hi - yt.lo)) * ph;
        out.push('<line x1="' + x0.toFixed(1) + '" y1="' + yz.toFixed(1) + '" x2="' + (x0 + pw).toFixed(1)
          + '" y2="' + yz.toFixed(1) + '" stroke="#eeeeee" stroke-width="0.8"/>');
      }

      /* 曲线：只画归属到本簇的基因，颜色深浅 = 隶属度 */
      const xOf = (k) => x0 + (p > 1 ? (k / (p - 1)) * pw : pw / 2);
      const yOf = (v) => y0 + ph - ((Math.max(yt.lo, Math.min(yt.hi, v)) - yt.lo) / (yt.hi - yt.lo)) * ph;

      for (let i = 0; i < data.n; i++) {
        if (res.best[i] !== j) continue;
        if (S.minU && res.bestU[i] < S.minU) continue;
        let d = '';
        for (let k = 0; k < p; k++) {
          d += (k ? 'L' : 'M') + xOf(k).toFixed(1) + ' ' + yOf(data.X[i * p + k]).toFixed(1);
        }
        const u = (res.U[j * data.n + i] - minU) / (maxU - minU || 1);
        out.push('<path d="' + d + '" fill="none" stroke="' + rampAt(cols, u) + '" stroke-width="' + lw
          + '" stroke-opacity="' + alpha + '"/>');
      }

      /* x 轴刻度：只画最下面一行 */
      if (isBottom) {
        for (let k = 0; k < p; k++) {
          /* 首尾两个标签向内对齐：面板挨着时 12h 与下一格的 0h 会叠成一个字串 */
          const anch = k === 0 ? 'start' : (k === p - 1 ? 'end' : 'middle');
          out.push('<text x="' + xOf(k).toFixed(1) + '" y="' + (y0 + ph + tSize + 4).toFixed(1)
            + '" text-anchor="' + anch + '" font-family="' + fam + '" font-size="' + tSize + '" fill="'
            + (S.ink || '#333') + '">' + esc(data.times[k]) + '</text>');
        }
      }
    }

    /* 隶属度色标 */
    if (S.showLegend !== false) {
      const lx = W - padR + 16;
      const barW = 13;
      const barH = Math.min(120, H - padT - padB - 40);
      const top = padT + 6;
      const seg = 40;
      for (let s = 0; s < seg; s++) {
        const t = s / (seg - 1);
        out.push('<rect x="' + lx + '" y="' + (top + barH - (s + 1) * barH / seg).toFixed(1) + '" width="' + barW
          + '" height="' + (barH / seg + 0.8).toFixed(1) + '" fill="' + rampAt(cols, t) + '"/>');
      }
      out.push('<rect x="' + lx + '" y="' + top + '" width="' + barW + '" height="' + barH
        + '" fill="none" stroke="#999" stroke-width="0.6"/>');
      [0, 0.5, 1].forEach((f) => {
        const yy = top + barH - f * barH;
        const val = minU + (maxU - minU) * f;
        out.push('<line x1="' + (lx + barW) + '" y1="' + yy.toFixed(1) + '" x2="' + (lx + barW + 3)
          + '" y2="' + yy.toFixed(1) + '" stroke="#999" stroke-width="0.8"/>');
        out.push('<text x="' + (lx + barW + 5) + '" y="' + (yy + tSize * 0.35).toFixed(1) + '" font-family="'
          + fam + '" font-size="' + tSize + '" fill="' + (S.ink || '#333') + '">' + val.toFixed(2) + '</text>');
      });
      out.push('<text x="' + lx + '" y="' + (top + barH + tSize + 6) + '" font-family="' + fam + '" font-size="'
        + (tSize - 1) + '" fill="' + (S.ink || '#333') + '">' + esc(S.legendLabel || 'membership') + '</text>');
    }

    out.push('</svg>');
    return out.join('');
  }

  root.MFZFIG = { fig: fig, rampAt: rampAt };
})(window);
