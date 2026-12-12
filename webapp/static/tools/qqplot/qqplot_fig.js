/* GWAS Q-Q 图：图一叠加所有 trait，图二分面
 *
 * 版式照原卡片：横轴理论分位数、纵轴观测值，灰色虚线是对角线，
 * 粉色带是理论 95% 区间（对数尺度 delta 法），超出去的点就是信号。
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

  function niceScale(min, max, target) {
    if (!isFinite(min) || !isFinite(max) || max <= min) { min = 0; max = 1; }
    const raw = (max - min) / (target || 4);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const nz = raw / mag;
    let step;
    if (nz <= 1) step = 1;
    else if (nz <= 2) step = 2;
    else if (nz <= 2.5) step = 2.5;
    else if (nz <= 5) step = 5;
    else step = 10;
    step *= mag;
    const lo = 0;
    const hi = Math.ceil(max / step) * step;
    const ticks = [];
    for (let v = lo; v <= hi + step * 1e-9; v += step) ticks.push(Math.round(v / step) * step);
    return { lo: lo, hi: hi, step: step, ticks: ticks };
  }

  function fig(res, st) {
    const S = st || {};
    const fam = FONT[S.font] || FONT.Arial;

    const W = Math.max(360, S.width || 700);
    const H = Math.max(320, S.height || 636);
    const hasTitle = !!String(S.title || '').trim() && S.showTitle !== false;

    const ink = S.ink || '#333333';
    const axisC = S.axisColor || '#9a9a9a';
    const refC = S.refColor || '#8a8a8a';
    const bandC = S.bandColor || '#f2b8c6';
    const tSize = S.tickSize || 8.5;
    const aSize = S.axisSize || 10;
    const titleSize = S.titleSize || 12;
    const colors = (S.colors && S.colors.length) ? S.colors : ['#4C72B0', '#55A868', '#E8B33A', '#C44E52', '#8172B3', '#DD8452'];
    /* 样本少时点要画大一点，否则 51 个点根本看不见 */
    const nPts = res.traits.reduce((a, t) => a + t.n, 0) / Math.max(1, res.traits.length);
    const autoPt = nPts < 200 ? 3.2 : (nPts < 2000 ? 2.2 : 1.6);
    const ptSize = S.pointSize == null ? autoPt : S.pointSize;
    const alpha = S.opacity == null ? 0.85 : S.opacity;

    /* 总体范围：两图共用，保证对比一致 */
    /* 上限只看数据：样本小的时候置信带上界能到 3 以上，若把它算进范围，
     * 点云会被压到左下角。带子超出图框的部分直接截断（clamp）。 */
    const gMax = Math.max(res.maxEx, res.maxOb) * 1.12;
    const gs = niceScale(0, gMax, 5);

    /* 图一：顶部大方块 */
    const b1 = { x: 62, y: hasTitle ? 52 : 28, w: Math.min(420, W - 130), h: 300 };
    /* 图二：下面三格 */
    const gap = 16;
    const b2w = (W - 62 - 28 - gap * (res.traits.length - 1)) / Math.max(1, res.traits.length);
    const b2h = Math.min(190, Math.max(120, b2w * 0.86));
    const b2y = b1.y + b1.h + 62;

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="GWAS Q-Q 图">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="' + (S.bg || '#ffffff') + '"/>');

    if (hasTitle) {
      out.push('<text x="' + (W / 2) + '" y="24" text-anchor="middle" font-family="' + fam
        + '" font-size="' + titleSize + '" font-weight="600" fill="' + ink + '">' + esc(S.title) + '</text>');
    }

    /* 轴标题：带下标 10 */
    function axisLabels(bb, xlab, ylab) {
      const cx = bb.x + bb.w / 2;
      const cy = bb.y + bb.h / 2;
      out.push('<text x="' + cx + '" y="' + (bb.y + bb.h + 30) + '" text-anchor="middle" font-family="' + fam
        + '" font-size="' + aSize + '" fill="' + ink + '">Expected −log<tspan dy="2.5" font-size="'
        + (aSize * 0.75) + '">10</tspan><tspan dy="-2.5">(p)</tspan></text>');
      out.push('<text x="14" y="' + cy + '" text-anchor="middle" transform="rotate(-90 14 ' + cy + ')" '
        + 'font-family="' + fam + '" font-size="' + aSize + '" fill="' + ink + '">Observed −log<tspan dy="2.5" font-size="'
        + (aSize * 0.75) + '">10</tspan><tspan dy="-2.5">(p)</tspan></text>');
    }

    /* 画一个面板 */
    function panel(bb, list, title) {
      const xOf = (v) => bb.x + (v / gs.hi) * bb.w;
      const yOf = (v) => bb.y + bb.h - (v / gs.hi) * bb.h;

      /* 置信带（只画一次，用第一条的带子） */
      if (S.showBand !== false && list[0].band.length) {
        const bd = list[0].band;
        const pts = [];
        const clamp = (v) => Math.max(0, Math.min(gs.hi, v));
        for (let i = bd.length - 1; i >= 0; i--) pts.push([xOf(bd[i].ex), yOf(clamp(bd[i].hi))]);
        for (let i = 0; i < bd.length; i++) pts.push([xOf(bd[i].ex), yOf(clamp(bd[i].lo))]);
        const d = pts.map((q) => q[0].toFixed(1) + ',' + q[1].toFixed(1)).join(' ');
        out.push('<polygon points="' + d + '" fill="' + bandC + '" opacity="0.30" stroke="none"/>');
      }

      /* 对角线 */
      const lim = Math.min(gs.hi, res.maxEx * 1.02, res.maxOb * 1.02);
      out.push('<line x1="' + xOf(0).toFixed(1) + '" y1="' + yOf(0).toFixed(1) + '" x2="' + xOf(lim).toFixed(1)
        + '" y2="' + yOf(lim).toFixed(1) + '" stroke="' + refC + '" stroke-width="1" stroke-dasharray="4 3"/>');

      /* 散点 */
      list.forEach((tr, i) => {
        const segs = [];
        tr.points.forEach((p) => {
          if (p.ex > gs.hi || p.ob > gs.hi) return;
          segs.push(xOf(p.ex).toFixed(1) + ' ' + yOf(p.ob).toFixed(1));
        });
        if (!segs.length) return;
        const col = list.length > 1 ? colors[i % colors.length] : colors[0];
        out.push('<path d="M' + segs.join('h0M') + 'h0" stroke="' + col + '" stroke-width="' + ptSize
          + '" stroke-linecap="round" fill="none" opacity="' + alpha + '"/>');
      });

      /* 边框与刻度 */
      out.push('<rect x="' + bb.x + '" y="' + bb.y + '" width="' + bb.w + '" height="' + bb.h
        + '" fill="none" stroke="' + axisC + '" stroke-width="0.9"/>');

      gs.ticks.forEach((t) => {
        out.push('<text x="' + (bb.x - 5) + '" y="' + (yOf(t) + tSize * 0.35).toFixed(1) + '" text-anchor="end" '
          + 'font-family="' + fam + '" font-size="' + tSize + '" fill="' + ink + '">' + fmtTick(t, gs.step) + '</text>');
        out.push('<text x="' + xOf(t).toFixed(1) + '" y="' + (bb.y + bb.h + 11) + '" text-anchor="middle" '
          + 'font-family="' + fam + '" font-size="' + tSize + '" fill="' + ink + '">' + fmtTick(t, gs.step) + '</text>');
      });

      if (title) {
        out.push('<text x="' + (bb.x + bb.w / 2) + '" y="' + (bb.y - 7) + '" text-anchor="middle" font-family="' + fam
          + '" font-size="' + (titleSize - 2) + '" fill="' + ink + '">' + esc(title) + '</text>');
      }
    }

    /* 图一：所有 trait 叠加 */
    const sec1 = res.traits.map((t, i) => ({ name: t.name, band: t.band, points: t.points, index: i }));
    panel(b1, sec1, String(S.title1 || '').trim() || 'QQplot');
    axisLabels(b1, null, null);

    /* 图注：图一左侧竖排「图一 / 图二」 */
    if (S.showPanelLabel !== false) {
      out.push('<text x="10" y="' + (b1.y + 14) + '" font-family="' + fam + '" font-size="' + (tSize - 0.5)
        + '" fill="#b0b0b0">图一</text>');
      out.push('<text x="10" y="' + (b2y + 14) + '" font-family="' + fam + '" font-size="' + (tSize - 0.5)
        + '" fill="#b0b0b0">图二</text>');
    }

    /* 图二：分面 */
    res.traits.forEach((t, i) => {
      const bb = { x: 62 + i * (b2w + gap), y: b2y, w: b2w, h: b2h };
      panel(bb, [t], t.name);
      if (i === 0) axisLabels(bb, null, null);
    });

    out.push('</svg>');
    return out.join('');
  }

  function fmtTick(v, step) {
    let dec = 0;
    while (dec < 4 && Math.abs(step * Math.pow(10, dec) - Math.round(step * Math.pow(10, dec))) > 1e-9) dec++;
    const s = v.toFixed(dec);
    return s === '-0' ? '0' : s;
  }

  root.QQFIG = { fig: fig };
})(window);
