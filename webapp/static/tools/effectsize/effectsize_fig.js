/* 效应值森林图：单轴、一行一个处理组，点 = 效应值，横线 = 置信区间
 *
 * 版式照原卡片：
 *   顶部图标题 → 绘图区（浅灰网格 + x=0 的竖向虚线）→ 底部刻度与轴标题；
 *   左侧组名，右侧可选「效应值 [CI]」与图例；
 *   每个处理组一个颜色，无效线贯穿整个绘图区。
 * 只画 SVG，不做任何 DOM 操作（导出由 VExport 统一处理）。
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
    const M = root.ESIZE.METHODS[res.method];
    const S = st || {};
    const fam = FONT[S.font] || FONT.Arial;
    const items = res.items;

    /* ---------- 版式尺寸 ---------- */
    const W = Math.max(360, S.width || 860);
    const rowH = S.rowH || 46;
    const showVal = !!S.showValues;
    const showLeg = !!S.showLegend;
    const hasTitle = !!String(S.title || '').trim();

    const tSize = S.tickSize || 11;
    const lSize = S.labelSize || 12;
    const aSize = S.axisSize || 12;
    const titleSize = S.titleSize || 14;

    /* 左边距按最长的组名估算，避免「高剂量组」这类名字顶到框上 */
    const maxLen = items.reduce((m, it) => Math.max(m, String(it.name).length), 4);
    const nameW = maxLen <= 6 ? maxLen * lSize * 0.95 : maxLen * lSize * 0.62;
    const ml = Math.min(190, Math.max(72, nameW + 20));

    let mr = 42;
    /* 右侧「效应值 [下限, 上限]」按小数位估宽，24 字符上下都放得下 */
    if (showVal) mr += (M.dec > 2 ? 188 : 170);
    if (showLeg) mr += 78;
    const mt = hasTitle ? 56 : 30;
    const mb = 74;
    const H = Math.max(240, S.height || (mt + items.length * rowH + mb));

    const pw = Math.max(60, W - ml - mr);
    const ph = Math.max(60, H - mt - mb);

    /* ---------- x 轴范围 ---------- */
    let dmin = 0, dmax = 0;
    items.forEach((it) => {
      if (isFinite(it.lo)) dmin = Math.min(dmin, it.lo);
      if (isFinite(it.hi)) dmax = Math.max(dmax, it.hi);
    });
    const pad = (dmax - dmin) * 0.08 || 1;
    const sc = root.ESIZE.niceScale(dmin - pad, dmax + pad, 6);
    const X = (v) => ml + (v - sc.lo) / (sc.hi - sc.lo) * pw;

    const rowY = (i) => mt + ph / items.length * (i + 0.5);
    const midY = (y, size) => y + size * 0.35;

    const C = {
      bg: S.bg || '#ffffff',
      ink: '#2f2d36',
      ink2: '#5d596b',
      mute: '#a9a3b6',
      frame: S.frameColor || '#c9c5d4',
      grid: S.gridColor || '#eeeeee',
      ref: S.refColor || '#9a94a8',
    };
    const colorOf = (i) => (S.single
      ? (S.singleColor || (S.colors && S.colors[0]) || '#7c69b4')
      : ((S.colors && S.colors[i % S.colors.length]) || '#5b8fd6'));

    const pt = S.pointSize || 5;
    const lw = S.lineWidth || 1.6;
    const cap = S.capWidth == null ? 6 : S.capWidth;

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="效应值森林图">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="' + C.bg + '"/>');

    /* 图标题 */
    if (hasTitle) {
      out.push('<text x="' + (ml + pw / 2) + '" y="' + (mt * 0.62) + '" text-anchor="middle" '
        + 'font-family="' + fam + '" font-size="' + titleSize + '" font-weight="600" fill="' + C.ink + '">'
        + esc(S.title) + '</text>');
    }

    /* 网格 */
    if (S.showGrid !== false) {
      sc.ticks.forEach((t) => {
        const x = X(t).toFixed(1);
        out.push('<line x1="' + x + '" y1="' + mt + '" x2="' + x + '" y2="' + (mt + ph)
          + '" stroke="' + C.grid + '" stroke-width="1"/>');
      });
    }

    /* 外框 */
    out.push('<rect x="' + ml + '" y="' + mt + '" width="' + pw + '" height="' + ph
      + '" fill="none" stroke="' + C.frame + '" stroke-width="1"/>');

    /* 无效线 x = 0 */
    if (S.showNull !== false && sc.lo <= 0 && sc.hi >= 0) {
      const x0 = X(0).toFixed(1);
      out.push('<line x1="' + x0 + '" y1="' + mt + '" x2="' + x0 + '" y2="' + (mt + ph)
        + '" stroke="' + C.ref + '" stroke-width="1" stroke-dasharray="4 4"/>');
    }

    /* 逐行 */
    items.forEach((it, i) => {
      const y = rowY(i);
      const col = colorOf(i);
      const ok = isFinite(it.d) && isFinite(it.lo) && isFinite(it.hi);

      out.push('<text x="' + (ml - 12) + '" y="' + midY(y, lSize) + '" text-anchor="end" '
        + 'font-family="' + fam + '" font-size="' + lSize + '" fill="#3f3a4d">' + esc(it.name) + '</text>');

      if (!ok) {
        out.push('<text x="' + (ml + 8) + '" y="' + midY(y, tSize) + '" font-family="' + fam
          + '" font-size="' + tSize + '" fill="' + C.mute + '">数据不足，无法计算</text>');
        return;
      }

      const x1 = X(it.lo).toFixed(1);
      const x2 = X(it.hi).toFixed(1);
      const xp = X(it.d).toFixed(1);

      out.push('<line x1="' + x1 + '" y1="' + y + '" x2="' + x2 + '" y2="' + y
        + '" stroke="' + col + '" stroke-width="' + lw + '" stroke-linecap="round"/>');
      if (cap > 0) {
        out.push('<line x1="' + x1 + '" y1="' + (y - cap) + '" x2="' + x1 + '" y2="' + (y + cap)
          + '" stroke="' + col + '" stroke-width="' + lw + '"/>');
        out.push('<line x1="' + x2 + '" y1="' + (y - cap) + '" x2="' + x2 + '" y2="' + (y + cap)
          + '" stroke="' + col + '" stroke-width="' + lw + '"/>');
      }
      out.push('<circle cx="' + xp + '" cy="' + y + '" r="' + pt + '" fill="' + col + '"/>');

      if (showVal) {
        const txt = root.ESIZE.fmt(it.d, M.dec)
          + ' [' + root.ESIZE.fmt(it.lo, M.dec) + ', ' + root.ESIZE.fmt(it.hi, M.dec) + ']';
        out.push('<text x="' + (ml + pw + 12) + '" y="' + midY(y, tSize) + '" '
          + 'font-family="' + fam + '" font-size="' + tSize + '" fill="#4a4030">' + esc(txt) + '</text>');
      }
    });

    /* x 轴刻度 */
    sc.ticks.forEach((t) => {
      const x = X(t).toFixed(1);
      out.push('<line x1="' + x + '" y1="' + (mt + ph) + '" x2="' + x + '" y2="' + (mt + ph + 5)
        + '" stroke="#8f8a9e" stroke-width="1"/>');
      out.push('<text x="' + x + '" y="' + (mt + ph + 6 + tSize) + '" text-anchor="middle" '
        + 'font-family="' + fam + '" font-size="' + tSize + '" fill="' + C.ink2 + '">'
        + esc(root.ESIZE.fmtTick(t, sc.step)) + '</text>');
    });

    /* x 轴标题 */
    const xlab = String(S.xlab || '').trim() || M.xlab;
    out.push('<text x="' + (ml + pw / 2) + '" y="' + (H - 26) + '" text-anchor="middle" '
      + 'font-family="' + fam + '" font-size="' + aSize + '" fill="#3f3a4d">' + esc(xlab) + '</text>');

    /* y 轴标题（可空） */
    if (String(S.ylab || '').trim()) {
      const yx = 18, yy = mt + ph / 2;
      out.push('<text x="' + yx + '" y="' + yy + '" text-anchor="middle" transform="rotate(-90 '
        + yx + ' ' + yy + ')" font-family="' + fam + '" font-size="' + aSize + '" fill="#3f3a4d">'
        + esc(S.ylab) + '</text>');
    }

    /* 图例 */
    if (showLeg) {
      const lx = ml + pw + (showVal ? 176 : 16);
      items.forEach((it, i) => {
        const ly = mt + 8 + i * 20;
        out.push('<rect x="' + lx + '" y="' + ly + '" width="9" height="9" rx="1.5" fill="' + colorOf(i) + '"/>');
        out.push('<text x="' + (lx + 14) + '" y="' + midY(ly + 4.5, tSize) + '" font-family="' + fam
          + '" font-size="' + tSize + '" fill="' + C.ink2 + '">' + esc(it.name) + '</text>');
      });
    }

    /* 脚注 */
    if (S.showNote !== false) {
      const confTxt = Math.round(res.conf * 100) + '% CI';
      const note = '对照组：' + res.ctrlName + '（n=' + res.ctrl.n + '） · ' + M.name + ' · ' + confTxt
        + ' · 正态近似';
      out.push('<text x="' + ml + '" y="' + (H - 8) + '" font-family="' + fam + '" font-size="'
        + Math.max(8, tSize - 2) + '" fill="' + C.mute + '">' + esc(note) + '</text>');
    }

    out.push('</svg>');
    return out.join('');
  }

  root.ESFIG = { fig: fig };
})(window);
