/* 环形曼哈顿图：外环标染色体，内圈由外向内依次是各 trait 的散点带
 *
 * 版式照原卡片：
 *   最外一条黑色环带按染色体分段（段间留白），环外标染色体号；
 *   每个 trait 一圈，点从圈内缘向外延伸，长度 ∝ -log10(P)；
 *   点在圈内按染色体着色，同一染色体在三个圈里同色，方便纵向对齐。
 * 12 万个点仍按 (trait × 颜色) 合并成 path。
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

  function fig(res, st) {
    const S = st || {};
    const fam = FONT[S.font] || FONT.Arial;

    const D = Math.max(240, S.diameter || 440);
    const pad = S.showLabel === false ? 16 : 40;
    const W = Math.max(280, S.width || (D + pad * 2));
    const H = Math.max(280, S.height || (D + pad * 2 + (S.title ? 26 : 0)));
    const cx = W / 2;
    const cy = H / 2 + (S.title && S.showTitle !== false ? 10 : 0);
    const R = D / 2;

    const bandW = S.bandW == null ? 12 : S.bandW;
    const gapDeg = S.gapDeg == null ? 1.6 : S.gapDeg;
    const ringGap = S.ringGap == null ? 9 : S.ringGap;
    const hole = S.hole == null ? 34 : S.hole;

    const colors = (S.colors && S.colors.length) ? S.colors
      : ['#E8B33A', '#55A868', '#4C72B0', '#C44E52', '#8172B3', '#DD8452', '#64B5CD', '#D65FA0'];
    const ink = S.ink || '#333333';
    const axisC = S.axisColor || '#d9d9d9';
    const bandC = S.bandColor || '#17181a';

    const tSize = S.tickSize || 9;
    const aSize = S.axisSize || 11;
    const titleSize = S.titleSize || 14;
    const ptSize = S.pointSize == null ? 1.2 : S.pointSize;
    const alpha = S.opacity == null ? 0.7 : S.opacity;

    const secs = root.CMANH.angles(res, gapDeg);
    const rings = root.CMANH.rings(R, res.traits.length, { bandW: bandW, gapOuter: 8, hole: hole, ringGap: ringGap });

    /* 各圈独立的纵轴上限；统一刻度时用全局 maxY */
    const maxByTrait = res.traits.map((tr, ti) => {
      let mx = 0;
      res.points.forEach((p) => { const y = p.ys[ti]; if (y != null && y > mx) mx = y; });
      return mx > 0 ? mx : 1;
    });
    const unified = !!S.unifiedScale;

    const P = (r, deg) => {
      const a = deg * Math.PI / 180;
      return [cx + r * Math.cos(a), cy + r * Math.sin(a)];
    };
    const nf = (v) => (Math.round(v * 10) / 10).toFixed(1);

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="环形曼哈顿图">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="' + (S.bg || '#ffffff') + '"/>');

    if (S.title && S.showTitle !== false) {
      out.push('<text x="' + cx + '" y="22" text-anchor="middle" font-family="' + fam
        + '" font-size="' + titleSize + '" font-weight="600" fill="' + ink + '">' + esc(S.title) + '</text>');
    }

    /* 每圈的基线圆（y=0 的位置） */
    if (S.showBaseline !== false) {
      rings.forEach((rg) => {
        out.push('<circle cx="' + cx + '" cy="' + cy + '" r="' + rg.r0.toFixed(1) + '" fill="none" stroke="'
          + axisC + '" stroke-width="0.8"/>');
      });
      const rOuterEdge = rings.length ? rings[rings.length - 1].r1 : (R - bandW - 8);
      out.push('<circle cx="' + cx + '" cy="' + cy + '" r="' + (rOuterEdge + 1).toFixed(1)
        + '" fill="none" stroke="' + axisC + '" stroke-width="0.8"/>');
    }

    /* 外环：按染色体分段 */
    secs.forEach((sc, i) => {
      const rMid = R - bandW / 2;
      const p0 = P(rMid, sc.a0);
      const p1 = P(rMid, sc.a1);
      const large = sc.deg > 180 ? 1 : 0;
      out.push('<path d="M' + nf2(p0[0]) + ' ' + nf2(p0[1]) + 'A' + rMid.toFixed(1) + ' ' + rMid.toFixed(1)
        + ' 0 ' + large + ' 1 ' + nf2(p1[0]) + ' ' + nf2(p1[1]) + '" fill="none" stroke="' + bandC
        + '" stroke-width="' + bandW + '" stroke-linecap="butt"/>');
    });

    /* 散点：按 trait × 颜色分组 */
    const groups = new Map();
    res.traits.forEach((tr, ti) => {
      const rg = rings[ti];
      const span = Math.max(1, rg.h - 4);
      const mx = unified ? res.maxY : maxByTrait[ti];
      res.bands.forEach((b, bi) => {
        const sc = secs[bi];
        const key = ti * 100 + (bi % colors.length);
        if (!groups.has(key)) groups.set(key, { d: [], color: colors[bi % colors.length] });
        const bucket = groups.get(key);
        b.arr.forEach((p) => {
          const y = p.ys[ti];
          if (y == null) return;
          const frac = Math.min(1, Math.max(0, y / mx));
          const r = rg.r0 + 2 + frac * span;
          const deg = sc.a0 + (p.pos / b.len) * sc.deg;
          const q = P(r, deg);
          bucket.d.push(nf(q[0]) + ' ' + nf(q[1]));
        });
      });
    });
    groups.forEach((g) => {
      if (!g.d.length) return;
      out.push('<path d="M' + g.d.join('h0M') + 'h0" stroke="' + g.color + '" stroke-width="' + ptSize
        + '" stroke-linecap="round" fill="none" opacity="' + alpha + '"/>');
    });

    /* 中心留空的圆 */
    out.push('<circle cx="' + cx + '" cy="' + cy + '" r="' + hole + '" fill="#ffffff" stroke="' + axisC
      + '" stroke-width="0.8"/>');

    /* 染色体标号：环外，沿切向排 */
    if (S.showLabel !== false) {
      secs.forEach((sc) => {
        const p = P(R + 12, sc.amid);
        let rot = sc.amid + 90;
        rot = ((rot % 360) + 360) % 360;
        let flip = rot > 90 && rot < 270;
        const rr = flip ? rot + 180 : rot;
        out.push('<text x="' + nf2(p[0]) + '" y="' + nf2(p[1]) + '" text-anchor="middle" '
          + 'dominant-baseline="middle" transform="rotate(' + rr.toFixed(1) + ' ' + nf2(p[0]) + ' ' + nf2(p[1]) + ')" '
          + 'font-family="' + fam + '" font-size="' + tSize + '" fill="' + ink + '">' + esc(sc.chr) + '</text>');
      });
    }

    /* 环标题：由内到外标 trait 名（沿 12 点方向竖排） */
    if (S.showTrackLabel !== false && S.showLabel !== false) {
      const lx = cx;
      rings.forEach((rg, i) => {
        out.push('<text x="' + lx + '" y="' + nf2(cy - (rg.r0 + rg.r1) / 2) + '" font-family="' + fam
          + '" font-size="' + Math.max(6, tSize - 1.5) + '" fill="' + (ink) + '" opacity="0.55" '
          + 'paint-order="stroke" stroke="#ffffff" stroke-width="2.4">' + esc(res.traits[i]) + '</text>');
      });
    }

    out.push('</svg>');
    return out.join('');
  }

  function nf2(v) { return (Math.round(v * 10) / 10).toFixed(1); }

  root.CMFIG = { fig: fig };
})(window);
