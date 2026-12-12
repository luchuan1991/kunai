/* 差异柱状图（指数比例 / 对数 Y 轴）
 * 统计复用 diffbar_core.js 的 DBAR.compute（首列组别、其余列为指标；第一组 vs 其余组，
 * t-test / Wilcoxon），本文件只负责 log10 纵轴的可视化。
 * 脚本顺序：corrheat_core → diffbar_core → diffbarlog_core。
 */
(function (root) {
  'use strict';

  const DEFAULT_STYLE = {
    font: 'Arial', fontSize: 9,
    colors: ['#E39B4B', '#8E24C7', '#4A6FE0', '#F0B8C6', '#66A182', '#C0504D'],
    width: 820, height: 520,
    barWidth: 0.78, showPoints: true, pointSize: 2.6,
    showBrackets: true, bracketSize: 7.5, bracketStep: 0.16,
    title: '', titleSize: 13, titleColor: '#1c2230',
    xTitle: '', yTitle: 'Relative protein density',
    labelSize: 9, axisColor: '#333333',
    showLegend: true, legendSize: 9,
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function family(f) { return '"' + (f || 'Arial') + '", "Microsoft YaHei", sans-serif'; }
  function r2(v) { return Math.round(v * 100) / 100; }
  function sup10(n) {
    const map = { '-': '⁻', '0': '⁰', '1': '¹', '2': '²', '3': '³', '4': '⁴',
      '5': '⁵', '6': '⁶', '7': '⁷', '8': '⁸', '9': '⁹' };
    return String(n).split('').map((c) => map[c] || c).join('');
  }

  function render(data, styleIn) {
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    if (!data || !data.vars.length) {
      return '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="60"><text x="10" y="35">无数据</text></svg>';
    }
    const W = Math.max(500, Number(st.width) || 820);
    const H = Math.max(360, Number(st.height) || 520);
    const titleH = st.title ? Number(st.titleSize) + 12 : 0;
    const ml = 82, mr = st.showLegend ? 118 : 28;
    const top = titleH + 24;
    const bottom = 58 + (st.xTitle ? 18 : 0);
    const plotW = Math.max(200, W - ml - mr);
    const plotH = Math.max(180, H - top - bottom);

    /* 对数轴范围：下界取数据最小值下方，上界留括号空间 */
    let dmin = Infinity, dmax = -Infinity;
    data.values.forEach((row) => row.forEach((a) => a.forEach((v) => {
      if (v > 0) { dmin = Math.min(dmin, v); dmax = Math.max(dmax, v); }
    })));
    if (!isFinite(dmin)) { dmin = 1; dmax = 10; }
    const eMin = Math.floor(Math.log10(dmin)) - 0.4;
    const eMax = Math.ceil(Math.log10(dmax)) + 0.9 + data.groups.length * Number(st.bracketStep);
    const yMin = Math.pow(10, eMin), yMax = Math.pow(10, eMax);
    const lg = Math.log10(yMax) - Math.log10(yMin);
    const mapY = (v) => top + plotH - (Math.log10(Math.max(v, yMin)) - Math.log10(yMin)) / lg * plotH;

    const slot = plotW / data.vars.length;
    const bw = slot * Number(st.barWidth) / data.groups.length;
    const xOf = (vi, gi) => ml + slot * (vi + 0.5) + (gi - (data.groups.length - 1) / 2) * bw;
    const yBase = r2(mapY(yMin));

    const p = [];
    p.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(family(st.font)) + '">');
    p.push('<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');
    if (st.title) {
      p.push('<text x="' + r2(W / 2) + '" y="' + r2(titleH) + '" font-size="' + st.titleSize
        + '" font-weight="600" fill="' + esc(st.titleColor) + '" text-anchor="middle">' + esc(st.title) + '</text>');
    }

    /* 对数刻度（10 的幂） */
    for (let e = Math.ceil(eMin); e <= Math.floor(eMax); e++) {
      const v = Math.pow(10, e), y = r2(mapY(v));
      p.push('<line x1="' + ml + '" y1="' + y + '" x2="' + r2(ml + plotW)
        + '" y2="' + y + '" stroke="#F0F0F0" stroke-width="0.8"/>');
      p.push('<text x="' + (ml - 8) + '" y="' + r2(y + st.fontSize * 0.35)
        + '" font-size="' + st.fontSize + '" fill="#333333" text-anchor="end">'
        + '10' + sup10(e) + '</text>');
    }
    p.push('<line x1="' + ml + '" y1="' + yBase + '" x2="' + r2(ml + plotW)
      + '" y2="' + yBase + '" stroke="' + esc(st.axisColor) + '" stroke-width="0.9"/>');
    p.push('<line x1="' + ml + '" y1="' + top + '" x2="' + ml + '" y2="' + yBase
      + '" stroke="' + esc(st.axisColor) + '" stroke-width="0.9"/>');

    /* 柱 + 误差棒 + 散点 */
    data.groups.forEach((g, gi) => {
      const fill = st.colors[gi % st.colors.length];
      data.vars.forEach((_, vi) => {
        const s = data.stats[gi][vi];
        if (!isFinite(s.mean) || s.mean <= 0) return;
        const cx = xOf(vi, gi);
        const yMean = r2(mapY(s.mean));
        const hi = s.mean + s.err, lo = Math.max(s.mean - s.err, yMin);
        p.push('<rect x="' + r2(cx - bw / 2) + '" y="' + yMean + '" width="' + r2(bw)
          + '" height="' + r2(yBase - yMean) + '" fill="' + esc(fill)
          + '" stroke="#555555" stroke-width="0.6"/>');
        /* 误差棒 */
        p.push('<line x1="' + r2(cx) + '" y1="' + r2(mapY(hi)) + '" x2="' + r2(cx)
          + '" y2="' + r2(mapY(lo)) + '" stroke="#333333" stroke-width="0.9"/>');
        p.push('<line x1="' + r2(cx - 4) + '" y1="' + r2(mapY(hi)) + '" x2="' + r2(cx + 4)
          + '" y2="' + r2(mapY(hi)) + '" stroke="#333333" stroke-width="0.9"/>');
        p.push('<line x1="' + r2(cx - 4) + '" y1="' + r2(mapY(lo)) + '" x2="' + r2(cx + 4)
          + '" y2="' + r2(mapY(lo)) + '" stroke="#333333" stroke-width="0.9"/>');
        /* 原始散点（空心） */
        if (st.showPoints) {
          data.values[gi][vi].forEach((v, k) => {
            const jx = (k - (data.values[gi][vi].length - 1) / 2) * bw * 0.055;
            p.push('<circle cx="' + r2(cx + jx) + '" cy="' + r2(mapY(v)) + '" r="' + Number(st.pointSize)
              + '" fill="#FFFFFF" stroke="' + esc(fill) + '" stroke-width="0.9"/>');
          });
        }
      });
    });

    /* X 轴标签 */
    data.vars.forEach((v, vi) => {
      p.push('<text x="' + r2(ml + slot * (vi + 0.5)) + '" y="' + r2(yBase + st.labelSize + 12)
        + '" font-size="' + st.labelSize + '" fill="#222222" text-anchor="middle">' + esc(v) + '</text>');
    });
    if (st.xTitle) {
      p.push('<text x="' + r2(ml + plotW / 2) + '" y="' + (H - 8) + '" font-size="' + st.labelSize
        + '" fill="#222222" text-anchor="middle">' + esc(st.xTitle) + '</text>');
    }
    if (st.yTitle) {
      const ty = top + plotH / 2;
      p.push('<text x="' + (ml - 58) + '" y="' + r2(ty) + '" font-size="' + st.labelSize
        + '" fill="#222222" text-anchor="middle" transform="rotate(-90,' + (ml - 58) + ',' + r2(ty) + ')">'
        + esc(st.yTitle) + '</text>');
    }

    /* 括号：第一组 vs 其余组 */
    if (st.showBrackets) {
      data.vars.forEach((_, vi) => {
        data.tests.filter((t) => t.vi === vi).forEach((t, k) => {
          const x1 = xOf(vi, 0), x2 = xOf(vi, t.gi);
          const v = Math.pow(10, eMax - 0.55 - k * Number(st.bracketStep));
          const y = r2(mapY(v));
          p.push('<path d="M' + r2(x1) + ' ' + r2(y + 3) + ' L' + r2(x1) + ' ' + y
            + ' L' + r2(x2) + ' ' + y + ' L' + r2(x2) + ' ' + r2(y + 3)
            + '" fill="none" stroke="#555555" stroke-width="0.8"/>');
          p.push('<text x="' + r2((x1 + x2) / 2) + '" y="' + r2(y - 1) + '" font-size="'
            + st.bracketSize + '" fill="#222222" text-anchor="middle">' + esc(t.star) + '</text>');
        });
      });
    }

    /* 图例 */
    if (st.showLegend) {
      const lx = ml + plotW + 14, ly = top + 8;
      data.groups.forEach((g, gi) => {
        const y = ly + gi * 20;
        p.push('<rect x="' + lx + '" y="' + r2(y - 9) + '" width="12" height="12" fill="'
          + esc(st.colors[gi % st.colors.length]) + '" stroke="#555555" stroke-width="0.5"/>');
        p.push('<text x="' + (lx + 17) + '" y="' + r2(y + 1) + '" font-size="'
          + st.legendSize + '" fill="#333333">' + esc(g) + '</text>');
      });
    }
    p.push('</svg>');
    return p.join('');
  }

  function toCsv(data) {
    if (!data) return '';
    const lines = ['variable,group1,group2,method,statistic,p,significance'];
    data.tests.forEach((t) => lines.push([data.vars[t.vi], t.g1, t.g2, data.test,
      isFinite(t.stat) ? t.stat.toFixed(6) : '', isFinite(t.p) ? t.p.toExponential(6) : '',
      t.star].join(',')));
    return lines.join('\n');
  }

  root.DIFFBARLOG = { DEFAULT_STYLE, render, toCsv };
})(window);
