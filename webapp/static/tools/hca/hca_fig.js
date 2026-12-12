/* 分层聚类树状图：横向（叶子在右、根在左）或纵向（叶子在下）
 *
 * 叶间距按样本数均分，内部节点的 y 取两个子节点的中点；
 * 横轴是合并高度，0 在叶子一侧。可选按切树得到的簇着色。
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

  const PAL = ['#C43B3B', '#2F6FE4', '#2E8B57', '#C77C1A', '#7A4FA3', '#0E8C8C',
    '#D6559A', '#5A6B7C', '#8C6D31', '#3C8DBC'];

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }

  function niceTicks(lo, hi, want) {
    const span = Math.max(1e-12, hi - lo);
    const raw = span / Math.max(1, want);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const nz = raw / mag;
    const step = (nz <= 1 ? 1 : nz <= 2 ? 2 : nz <= 2.5 ? 2.5 : nz <= 5 ? 5 : 10) * mag;
    const y0 = Math.floor(lo / step + 1e-9) * step;
    const y1 = Math.ceil(hi / step - 1e-9) * step;
    const ticks = [];
    for (let v = y0; v <= y1 + step * 1e-9; v += step) ticks.push(Math.round(v / step) * step);
    let dec = 0;
    while (dec < 4 && Math.abs(step * Math.pow(10, dec) - Math.round(step * Math.pow(10, dec))) > 1e-9) dec++;
    return { ticks: ticks, dec: dec, step: step };
  }

  function fmt(v, dec) {
    const s = v.toFixed(dec);
    return /^-0(\.0+)?$/.test(s) ? s.slice(1) : s;
  }

  function fig(data, hc, lay, cl, st) {
    const S = st || {};
    const fam = FONT[S.font] || FONT.Arial;
    const W = Math.max(320, S.width || 760);
    const H = Math.max(240, S.height || 680);
    const hasTitle = !!String(S.title || '').trim() && S.showTitle !== false;
    const vert = S.orient === 'down';
    const showLab = S.showLabels !== false;
    const lSize = S.labelSize || 7;
    const ink = S.ink || '#333333';
    const bg = S.bg || '#ffffff';
    const base = S.lineColor || '#333333';
    const lw = S.lineWidth == null ? 1 : S.lineWidth;

    const colorOn = !!S.colorOn && cl && cl.k > 1;
    const pal = (S.colors && S.colors.length) ? S.colors : PAL;
    const cutH = cl ? cl.cutH : 0;

    const n = lay.n;
    let maxLen = 3;
    data.samples.forEach((s) => { if (String(s).length > maxLen) maxLen = String(s).length; });
    const horzLab = S.labelRotate === 'horz';
    /* 横排标签要按最长名字留出宽度；竖排只要一个字号那么宽 */
    const labW = horzLab ? Math.min(200, maxLen * lSize * 0.58 + 10) : lSize * 1.5 + 10;

    let padL, padR, padT, padB;
    if (!vert) {
      padL = 24;
      padR = showLab ? labW : 10;
      padT = hasTitle ? 42 : 14;
      padB = (S.showHeightAxis ? 34 : 10);
    } else {
      padL = (S.showHeightAxis ? 56 : 24);
      padR = 16;
      padT = hasTitle ? 42 : 14;
      padB = showLab ? (horzLab ? lSize * 1.5 + 10 : Math.min(150, maxLen * lSize * 0.72 + 14)) : 12;
    }

    const pw = W - padL - padR;
    const ph = H - padT - padB;
    const maxH = lay.maxH;

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="分层聚类树状图">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="' + bg + '"/>');
    if (hasTitle) {
      out.push('<text x="' + (W / 2) + '" y="26" text-anchor="middle" font-family="' + fam
        + '" font-size="' + (S.titleSize || 14) + '" font-weight="600" fill="' + ink + '">'
        + esc(S.title) + '</text>');
    }

    /* 叶子与内部节点的位置：横排时 y 是叶序，纵排时 x 是叶序 */
    const step = (vert ? pw : ph) / n;
    const posOf = (i) => (vert ? padL + (i + 0.5) * step : padT + (i + 0.5) * step);
    const depthOf = (h) => {
      const f = maxH > 0 ? h / maxH : 0;
      return vert ? padT + ph - f * ph : padL + (1 - f) * pw;
    };

    function colorFor(id) {
      if (!colorOn) return base;
      if (hc.height[id] >= cutH) return base;
      return pal[cl.cluster[id] % pal.length];
    }

    /* 逐合并节点画：竖杆（或横杆）取父节点颜色，臂取子节点颜色 */
    const segsV = [];
    const segsH = [];
    for (let id = n; id < 2 * n - 1; id++) {
      const mg = hc.merges[id - n];
      const kids = lay.kids[id];
      if (!kids) continue;
      const hx = depthOf(hc.height[id]);
      const ya = posOf(lay.pos[kids.a]);
      const yb = posOf(lay.pos[kids.b]);
      const xa = depthOf(hc.height[kids.a]);
      const xb = depthOf(hc.height[kids.b]);
      const cSelf = colorFor(id);

      if (!vert) {
        segsV.push('<line x1="' + hx.toFixed(1) + '" y1="' + ya.toFixed(1) + '" x2="' + hx.toFixed(1)
          + '" y2="' + yb.toFixed(1) + '" stroke="' + cSelf + '" stroke-width="' + lw + '"/>');
        segsH.push('<line x1="' + xa.toFixed(1) + '" y1="' + ya.toFixed(1) + '" x2="' + hx.toFixed(1)
          + '" y2="' + ya.toFixed(1) + '" stroke="' + colorFor(kids.a) + '" stroke-width="' + lw + '"/>');
        segsH.push('<line x1="' + xb.toFixed(1) + '" y1="' + yb.toFixed(1) + '" x2="' + hx.toFixed(1)
          + '" y2="' + yb.toFixed(1) + '" stroke="' + colorFor(kids.b) + '" stroke-width="' + lw + '"/>');
      } else {
        segsV.push('<line x1="' + ya.toFixed(1) + '" y1="' + hx.toFixed(1) + '" x2="' + yb.toFixed(1)
          + '" y2="' + hx.toFixed(1) + '" stroke="' + cSelf + '" stroke-width="' + lw + '"/>');
        segsH.push('<line x1="' + ya.toFixed(1) + '" y1="' + xa.toFixed(1) + '" x2="' + ya.toFixed(1)
          + '" y2="' + hx.toFixed(1) + '" stroke="' + colorFor(kids.a) + '" stroke-width="' + lw + '"/>');
        segsH.push('<line x1="' + yb.toFixed(1) + '" y1="' + xb.toFixed(1) + '" x2="' + yb.toFixed(1)
          + '" y2="' + hx.toFixed(1) + '" stroke="' + colorFor(kids.b) + '" stroke-width="' + lw + '"/>');
      }
    }
    /* 先竖后横，交点处不会出现缺角 */
    out.push(segsV.join(''));
    out.push(segsH.join(''));

    /* 叶标签 */
    if (showLab) {
      lay.order.forEach((leaf) => {
        const p = posOf(lay.pos[leaf]);
        if (!vert) {
          if (S.labelRotate === 'horz') {
            out.push('<text x="' + (padL + pw + 6) + '" y="' + (p + lSize * 0.35).toFixed(1)
              + '" font-family="' + fam + '" font-size="' + lSize + '" fill="' + ink + '">'
              + esc(data.samples[leaf]) + '</text>');
          } else {
            out.push('<text x="' + (padL + pw + 7) + '" y="' + p.toFixed(1)
              + '" transform="rotate(-90 ' + (padL + pw + 7) + ' ' + p.toFixed(1) + ')" '
              + 'text-anchor="middle" font-family="' + fam + '" font-size="' + lSize
              + '" fill="' + ink + '">' + esc(data.samples[leaf]) + '</text>');
          }
        } else {
          /* 纵向树一律垂直于轴：56 个样本横排标签必然重叠，
           * 与其画成一团不如统一竖排（R 的 plot(hclust) 也是这么做的） */
          if (false) {
            out.push('<text x="' + p.toFixed(1) + '" y="' + (padT + ph + lSize + 6)
              + '" text-anchor="middle" font-family="' + fam + '" font-size="' + lSize
              + '" fill="' + ink + '">' + esc(data.samples[leaf]) + '</text>');
          } else {
            /* 叶多的时候只有「垂直于轴」排得下：-60° 斜排在 56 个样本时会糊成一片 */
            const ty = padT + ph + 6;
            out.push('<text x="' + p.toFixed(1) + '" y="' + ty + '" transform="rotate(-90 ' + p.toFixed(1)
              + ' ' + ty + ')" text-anchor="end" font-family="' + fam + '" font-size="' + lSize
              + '" fill="' + ink + '">' + esc(data.samples[leaf]) + '</text>');
          }
        }
      });
    }

    /* 高度刻度 */
    if (S.showHeightAxis) {
      const nt = niceTicks(0, maxH, 5);
      if (!vert) {
        const ay = padT + ph;
        out.push('<line x1="' + padL + '" y1="' + ay + '" x2="' + (padL + pw) + '" y2="' + ay
          + '" stroke="' + (S.axisColor || '#888888') + '" stroke-width="0.8"/>');
        nt.ticks.forEach((v) => {
          if (v > maxH + 1e-9) return;
          const x = depthOf(v);
          out.push('<line x1="' + x.toFixed(1) + '" y1="' + ay + '" x2="' + x.toFixed(1) + '" y2="'
            + (ay + 4) + '" stroke="' + (S.axisColor || '#888') + '" stroke-width="0.8"/>');
          out.push('<text x="' + x.toFixed(1) + '" y="' + (ay + 5 + lSize) + '" text-anchor="middle" font-family="'
            + fam + '" font-size="' + lSize + '" fill="' + ink + '">' + fmt(v, nt.dec) + '</text>');
        });
      } else {
        const ax = padL;
        out.push('<line x1="' + ax + '" y1="' + padT + '" x2="' + ax + '" y2="' + (padT + ph)
          + '" stroke="' + (S.axisColor || '#888') + '" stroke-width="0.8"/>');
        nt.ticks.forEach((v) => {
          if (v > maxH + 1e-9) return;
          const y = depthOf(v);
          out.push('<line x1="' + (ax - 4) + '" y1="' + y.toFixed(1) + '" x2="' + ax + '" y2="' + y.toFixed(1)
            + '" stroke="' + (S.axisColor || '#888') + '" stroke-width="0.8"/>');
          out.push('<text x="' + (ax - 6) + '" y="' + (y + lSize * 0.35).toFixed(1) + '" text-anchor="end" font-family="'
            + fam + '" font-size="' + lSize + '" fill="' + ink + '">' + fmt(v, nt.dec) + '</text>');
        });
      }
    }

    out.push('</svg>');
    return out.join('');
  }

  root.HCAFIG = { fig: fig, PAL: PAL };
})(window);
