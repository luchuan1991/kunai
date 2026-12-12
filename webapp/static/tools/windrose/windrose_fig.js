/* 风玫瑰图：极坐标堆叠柱，每个分组一个圆
 *
 * 一圈按风向分扇区（默认 30° 共 12 个方位），每扇形由内向外按风速档堆叠计数；
 * 同心环标径向刻度，0° 在北、顺时针，N/E/S/W 用字母代替角度数字。
 * 只输出 SVG 字符串，不做 DOM 操作。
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

  /* 极坐标 → 屏幕坐标：0° 在正上方，顺时针为正 */
  function pt(cx, cy, r, deg) {
    const a = (deg - 90) * Math.PI / 180;
    return [cx + r * Math.cos(a), cy + r * Math.sin(a)];
  }

  /* 环形扇区：内半径 r0、外半径 r1，角度 a0→a1（顺时针） */
  function sectorPath(cx, cy, r0, r1, a0, a1) {
    const p1 = pt(cx, cy, r1, a0);
    const p2 = pt(cx, cy, r1, a1);
    const large = (a1 - a0) > 180 ? 1 : 0;
    if (r0 < 0.5) {
      return 'M' + cx.toFixed(2) + ',' + cy.toFixed(2)
        + ' L' + p1[0].toFixed(2) + ',' + p1[1].toFixed(2)
        + ' A' + r1.toFixed(2) + ',' + r1.toFixed(2) + ' 0 ' + large + ' 1 '
        + p2[0].toFixed(2) + ',' + p2[1].toFixed(2) + ' Z';
    }
    const p3 = pt(cx, cy, r0, a1);
    const p4 = pt(cx, cy, r0, a0);
    return 'M' + p1[0].toFixed(2) + ',' + p1[1].toFixed(2)
      + ' A' + r1.toFixed(2) + ',' + r1.toFixed(2) + ' 0 ' + large + ' 1 '
      + p2[0].toFixed(2) + ',' + p2[1].toFixed(2)
      + ' L' + p3[0].toFixed(2) + ',' + p3[1].toFixed(2)
      + ' A' + r0.toFixed(2) + ',' + r0.toFixed(2) + ' 0 ' + large + ' 0 '
      + p4[0].toFixed(2) + ',' + p4[1].toFixed(2) + ' Z';
  }

  function fig(res, st) {
    const S = st || {};
    const fam = FONT[S.font] || FONT.Arial;

    const R = Math.max(90, (S.diameter || 330) / 2);
    const gap = S.gap == null ? 30 : S.gap;
    const n = res.groups.length;
    const showLegend = S.showLegend !== false;
    const hasTitle = !!String(S.title || '').trim();
    const legendW = showLegend ? 108 : 0;

    const padL = 44;
    const padR = 30;
    const padT = 20 + (hasTitle ? 26 : 0) + (S.showGroupTitle !== false ? 22 : 0);
    const padB = 44;

    const W = Math.max(360, S.width || (padL + n * 2 * R + (n - 1) * gap + legendW + padR));
    const H = Math.max(260, S.height || (padT + 2 * R + padB));

    /* 圆形整体水平居中（给了固定宽度时不会挤在左边） */
    const contentW = n * 2 * R + (n - 1) * gap;
    const startX = (W - contentW - legendW) / 2 + (legendW ? 0 : 0);
    const cy = padT + R;

    const C = {
      bg: S.bg || '#ffffff',
      grid: S.gridColor || '#dedede',
      frame: S.frameColor || '#b8b8b8',
      ink: '#333333',
      ink2: '#666666',
    };
    const colors = (S.colors && S.colors.length) ? S.colors : ['#efe6a6', '#d8e39a', '#a9d07a', '#6cb35a', '#3f8f47', '#2a6b38'];

    const gSize = S.groupSize || 13;
    const aSize = S.angleSize || 10;
    const rSize = S.ringSize || 9;
    const lSize = S.legendSize || 10;

    const ticks = res.scale.ticks.filter((t) => t > 0);
    const hi = res.scale.hi || 1;
    const rOf = (v) => R * (v / hi);

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="风玫瑰图">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="' + C.bg + '"/>');

    if (hasTitle) {
      out.push('<text x="' + (W / 2) + '" y="26" text-anchor="middle" font-family="' + fam
        + '" font-size="' + (S.titleSize || 15) + '" font-weight="600" fill="' + C.ink + '">'
        + esc(S.title) + '</text>');
    }

    /* ---------- 每个分组一个圆 ---------- */
    res.groups.forEach((g, gi) => {
      const cx = startX + R + gi * (2 * R + gap);

      /* 外圈与同心环 */
      out.push('<circle cx="' + cx + '" cy="' + cy + '" r="' + R + '" fill="none" stroke="' + C.frame
        + '" stroke-width="1"/>');
      if (S.showRing !== false) {
        ticks.forEach((t) => {
          const r = rOf(t);
          if (r <= 0 || r >= R - 0.5) return;
          out.push('<circle cx="' + cx + '" cy="' + cy + '" r="' + r.toFixed(2) + '" fill="none" stroke="'
            + C.grid + '" stroke-width="1"/>');
        });
      }

      /* 方位辐条 */
      if (S.showSpoke !== false) {
        for (let s = 0; s < res.nSectors; s++) {
          const a = s * res.step;
          const p = pt(cx, cy, R, a);
          out.push('<line x1="' + cx + '" y1="' + cy + '" x2="' + p[0].toFixed(2) + '" y2="'
            + p[1].toFixed(2) + '" stroke="' + C.grid + '" stroke-width="1"/>');
        }
      }

      /* 堆叠扇区 */
      g.sectors.forEach((sec, si) => {
        const a0 = sec.start;
        const a1 = sec.start + res.step;
        let acc = 0;
        for (let bi = 0; bi < res.nBins; bi++) {
          const c = sec.bins[bi];
          if (!c) { continue; }
          const r0 = rOf(acc);
          const r1 = rOf(acc + c);
          acc += c;
          out.push('<path d="' + sectorPath(cx, cy, r0, r1, a0, a1) + '" fill="'
            + colors[bi % colors.length] + '" stroke="#ffffff" stroke-width="0.8"/>');
        }
      });

      /* 角度标签 */
      if (S.showAngleLabel !== false) {
        for (let s = 0; s < res.nSectors; s++) {
          const a = (s * res.step) % 360;
          const p = pt(cx, cy, R + 13, a);
          let txt = String(Math.round(a * 10) / 10);
          if (Math.abs(a) < 0.01) txt = 'N';
          else if (Math.abs(a - 90) < 0.01) txt = 'E';
          else if (Math.abs(a - 180) < 0.01) txt = 'S';
          else if (Math.abs(a - 270) < 0.01) txt = 'W';
          const bold = txt.length === 1 && /[NESW]/.test(txt);
          out.push('<text x="' + p[0].toFixed(1) + '" y="' + (p[1] + aSize * 0.35).toFixed(1)
            + '" text-anchor="middle" font-family="' + fam + '" font-size="' + aSize
            + '" font-weight="' + (bold ? 600 : 400) + '" fill="' + C.ink2 + '">' + esc(txt) + '</text>');
        }
      }

      /* 径向刻度数字：沿正北方向，带白描边压住网格 */
      if (S.showRingLabel !== false) {
        ticks.forEach((t) => {
          /* 最外圈的数字会和 N 抢位置，只标内部同心环 */
          if (t >= hi - 1e-9) return;
          const r = rOf(t);
          out.push('<text x="' + cx + '" y="' + (cy - r + rSize * 0.35).toFixed(1)
            + '" text-anchor="middle" font-family="' + fam + '" font-size="' + rSize
            + '" fill="' + C.ink2 + '" paint-order="stroke" stroke="#ffffff" stroke-width="2.6" '
            + 'stroke-linejoin="round">' + esc(String(Math.round(t * 10) / 10)) + '</text>');
        });
      }

      /* 分组名 */
      if (S.showGroupTitle !== false) {
        out.push('<text x="' + cx + '" y="' + (cy - R - 28) + '" text-anchor="middle" font-family="' + fam
          + '" font-size="' + gSize + '" font-weight="600" fill="' + C.ink + '">' + esc(g.name) + '</text>');
      }
    });

    /* ---------- 图例 ---------- */
    if (showLegend) {
      const lastCx = startX + R + (n - 1) * (2 * R + gap);
      const lx = lastCx + R + 30;
      const ly0 = cy - R + 8;
      /* 图例标题 */
      out.push('<text x="' + lx + '" y="' + (ly0 - 6) + '" font-family="' + fam + '" font-size="'
        + (lSize + 1) + '" font-weight="600" fill="' + C.ink + '">风速 (m/s)</text>');
      res.labels.forEach((lab, i) => {
        const ly = ly0 + 10 + i * (lSize + 12);
        out.push('<rect x="' + lx + '" y="' + ly + '" width="10" height="10" rx="1.5" fill="'
          + colors[i % colors.length] + '" stroke="#ffffff" stroke-width="0.6"/>');
        out.push('<text x="' + (lx + 16) + '" y="' + (ly + lSize * 0.85) + '" font-family="' + fam
          + '" font-size="' + lSize + '" fill="' + C.ink2 + '">' + esc(lab) + '</text>');
      });
    }

    out.push('</svg>');
    return out.join('');
  }

  root.WRFIG = { fig: fig };
})(window);
