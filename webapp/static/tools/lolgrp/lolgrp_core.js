/* 分组棒棒糖图·排序内核（Grouped lollipop, Nature 版）
 *
 * 输入：3 列 —— 分组名、X 类别、数值
 *   X 按数值升序重排（原卡片就是这么排的：最小值在最左、最大值在最右），
 *   每个类别一根竖直细棒从 0 拉到该值，端点一个实心圆点，颜色随分组；
 *   负值朝下画，零值只留一个点。
 *
 * 版式（对齐平台原卡片）
 * ----------------------
 *   白底；面板四边全框（#333333，0.8px）；只有横向主网格（#E7E6E6，每档一条）；
 *   没有刻度线；Y 轴标题旋转 90° 贴在最左；图例是实心圆点 + 组名，横排在面板下方正中。
 *
 * 返回纯 SVG 字符串。
 */
(function (root) {
  'use strict';

  /* 默认配色：取自原卡片实测像素（type1 红 / type2 绿 / type3 蓝） */
  const PALETTE = ['#FF0000', '#008000', '#0000FF',
    '#E08214', '#7B3294', '#00A0A0', '#8C564B', '#666666'];

  const DEFAULT_STYLE = {
    width: 720, height: 425,
    /* 字 */
    font: 'Arial', baseSize: 15, labelColor: '#4D4D4D',
    title: '', titleOn: false, titleSize: 17, titleColor: '#1c2230', titleBold: true,
    /* 棒棒与点 */
    stemW: 1, dotR: 5, dotStrokeW: 0, dotStroke: '#ffffff',
    /* 网格与轴 */
    gridOn: true, gridColor: '#E4E3E3', gridW: 1,
    axisColor: '#2b2b2b', axisW: 1, borderOn: true,
    yTitle: 'Population', xTitle: '', axisTitleSize: 15, axisTitleColor: '#4D4D4D',
    /* 范围与顺序 */
    yMin: -10, yMax: 25, yStep: 5, xOrder: 'value', groupOrder: 'name',
    /* 图例 */
    legendOn: true, legendPos: 'bottom', legendSize: 14, legendColor: '#000000',
    /* 颜色 */
    colors: {}, bg: '#ffffff',
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function fam(f) {
    if (!f || f === 'Arial') return '"Arial", "Helvetica Neue", "Liberation Sans", "Microsoft YaHei", sans-serif';
    if (f === 'Times') return '"Times New Roman", "Nimbus Roman", "Songti SC", "SimSun", serif';
    return '"' + f + '", "Arial", sans-serif';
  }
  function T(x, y, s, o) {
    o = o || {};
    const ang = o.rotate
      ? ' transform="rotate(' + o.rotate + ' ' + (+x).toFixed(1) + ' ' + (+y).toFixed(1) + ')"' : '';
    return '<text x="' + (+x).toFixed(1) + '" y="' + (+y).toFixed(1) + '"'
      + ' font-family="' + esc(fam(o.font)) + '" font-size="' + (o.size || 10) + '"'
      + ' fill="' + (o.fill || '#333') + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + ang + '>' + esc(s) + '</text>';
  }
  function num(v) {
    if (v == null || v === '') return null;
    if (typeof v === 'number') return isFinite(v) ? v : null;
    const s = String(v).trim().replace(/,/g, '');
    if (!/^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$/.test(s)) return null;
    const n = parseFloat(s);
    return isFinite(n) ? n : null;
  }
  function trim(s) {
    if (s.indexOf('.') >= 0) s = s.replace(/0+$/, '').replace(/\.$/, '');
    return s === '-0' ? '0' : s;
  }
  /* 刻度：整档多半是整数，小数档最多两位 */
  function fmt(v) {
    const a = Math.abs(v);
    if (a >= 1e4) return String(Math.round(v));
    let s;
    if (Math.abs(v - Math.round(v)) < 1e-9) s = String(Math.round(v));
    else if (a >= 1) s = v.toFixed(2);
    else s = v.toFixed(3);
    return trim(s);
  }
  /* 数值展示（chip / tooltip / 数据表）多留一位，避免 16.98 被写成 17 */
  function fmtVal(v) {
    const a = Math.abs(v);
    let s;
    if (a >= 1000) s = v.toFixed(0);
    else if (a >= 10) s = v.toFixed(2);
    else if (a >= 1) s = v.toFixed(3);
    else if (a > 0) s = v.toFixed(4);
    else s = '0';
    return trim(s);
  }
  /* 整齐步长：跨度落在 4~7 段 */
  function niceStep(span) {
    if (!(span > 0)) return 1;
    const c = [1, 2, 2.5, 5, 10];
    for (let k = -3; k <= 9; k++) {
      for (let i = 0; i < c.length; i++) {
        const step = c[i] * Math.pow(10, k);
        const n = span / step;
        if (n >= 3.2 && n <= 7.2) return step;
      }
    }
    return span / 5;
  }
  function textW(str, fs, bold) {
    const wide = 'mwMW@%&#';
    const narrow = 'iljtfrI.,:;\'|!';
    let w = 0;
    for (const ch of String(str)) {
      let k;
      if (ch === ' ') k = 0.28;
      else if (wide.indexOf(ch) >= 0) k = 0.92;
      else if (narrow.indexOf(ch) >= 0) k = 0.30;
      else if (/[0-9]/.test(ch)) k = 0.556;
      else if (/[A-Z]/.test(ch)) k = 0.68;
      else if (/[\u4e00-\u9fa5]/.test(ch)) k = 1.0;
      else k = 0.52;
      w += k;
    }
    return w * fs * (bold ? 1.05 : 1);
  }

  /* ---------------- 数据 ---------------- */
  /* rows: [[Group, X, Value], ...]（首行可为列名） */
  function parseRows(rows) {
    if (!rows || !rows.length) throw new Error('表里没有数据');
    let start = 0;
    const h0 = rows[0] || [];
    const looksHead = h0.length >= 3 && h0.slice(0, 3).every((c) => num(c) == null || c === '');
    if (looksHead) start = 1;

    const items = [];
    let skipped = 0;
    for (let i = start; i < rows.length; i++) {
      const r = rows[i] || [];
      const g = r[0] == null ? '' : String(r[0]).trim();
      const x = r[1] == null ? '' : String(r[1]).trim();
      const v = num(r[2]);
      if (!g || !x || v == null) { skipped++; continue; }
      items.push({ g: g, x: x, v: v, i0: items.length });
    }
    if (!items.length) throw new Error('三列都要有内容：分组、X 类别、数值');

    /* 分组顺序：按名称（与原卡片图例 type1/2/3 一致），order() 里可切首次出现 */
    const first = [];
    items.forEach((it) => { if (first.indexOf(it.g) < 0) first.push(it.g); });
    const groups = first.slice().sort((a, b) => a.localeCompare(b, 'zh-Hans-CN', { numeric: true }));

    /* X 顺序：默认按数值升序（原卡片），order() 里可切回原表顺序 */
    items.sort((a, b) => a.v - b.v);

    const cats = items.map((it) => it.x);
    let vMin = Infinity, vMax = -Infinity;
    items.forEach((it) => { if (it.v < vMin) vMin = it.v; if (it.v > vMax) vMax = it.v; });

    return {
      items: items, n: items.length, groups: groups, cats: cats,
      vMin: vMin, vMax: vMax, skipped: skipped,
    };
  }

  /* 重排（页面切换排序方式时用，不重新解析） */
  function order(d, style) {
    const s = style || {};
    const items = d.items.slice();
    if (s.xOrder === 'table') items.sort((a, b) => a.i0 - b.i0);
    else items.sort((a, b) => a.v - b.v);
    const firstAt = {};
    d.items.forEach((it) => { if (firstAt[it.g] == null) firstAt[it.g] = it.i0; });
    const groups = (s.groupOrder === 'first')
      ? d.groups.slice().sort((a, b) => firstAt[a] - firstAt[b])
      : d.groups.slice().sort((a, b) => a.localeCompare(b, 'zh-Hans-CN', { numeric: true }));
    return { items: items, groups: groups, cats: items.map((it) => it.x) };
  }

  function colorOf(g, i, style) {
    const s = style || {};
    if (s.colors && s.colors[g]) return s.colors[g];
    return PALETTE[i % PALETTE.length];
  }

  /* 轴范围：默认手动 -10~25（与原卡片一致），留空则按数据自动取整齐档 */
  function yRange(d, style) {
    const s = style || {};
    const fMin = num(s.yMin), fMax = num(s.yMax), fStep = num(s.yStep);
    const lo = Math.min(0, d.vMin), hi = Math.max(0, d.vMax);
    const span0 = hi - lo;
    const step = (fStep != null && fStep > 0) ? fStep : niceStep(span0);
    let y0, y1;
    if (fMin != null) y0 = fMin;
    else y0 = Math.floor(lo / step + 1e-9) * step;
    if (fMax != null) y1 = fMax;
    else y1 = Math.ceil(hi / step - 1e-9) * step;
    if (!(y1 > y0)) { y0 = Math.min(-1, y0); y1 = y0 + step; }
    return { y0: y0, y1: y1, step: step };
  }

  /* ---------------- 出图 ---------------- */
  function render(d, style) {
    const s = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(320, +s.width || 820);
    const H = Math.max(240, +s.height || 500);
    const fs = +s.baseSize || 13;
    const ord = order(d, s);
    const items = ord.items, groups = ord.groups, cats = ord.cats;
    const yR = yRange(d, s);

    /* Y 刻度 */
    const ticks = [];
    const nTick = Math.round((yR.y1 - yR.y0) / yR.step);
    for (let i = 0; i <= nTick; i++) ticks.push(yR.y0 + i * yR.step);
    const tickTxt = ticks.map((v) => fmt(v));
    const maxLblW = Math.max.apply(null, tickTxt.map((t) => textW(t, fs)));

    /* 留白：左 = 轴标题 + 刻度字 + 间距；下 = 类别名 + 图例 */
    const aTs = +s.axisTitleSize || 15;
    /* 旋转后字形从基线往左长，左缘必须留出 ascent（0.78em），否则被画布切掉 */
    const titleBand = s.yTitle ? aTs * 0.78 + 8 : 0;
    const ml = Math.round((s.yTitle ? titleBand + 9 : 0) + maxLblW + 16);
    const mr = 24;
    const mt = (s.titleOn && s.title ? 12 + (+s.titleSize || 17) : 10);
    const lfs0 = Math.max(+s.legendSize || 14, 12);
    const legendH = s.legendOn ? lfs0 * 1.6 : 0;
    const mb = Math.round(18 + fs * 0.72 + 12 + legendH + (s.legendOn ? 8 : 0));
    const pw = W - ml - mr;
    const ph = H - mt - mb;
    if (!(pw > 40 && ph > 40)) throw new Error('画布太小，留不出绘图区，把宽高调大');

    const yOf = (v) => mt + (yR.y1 - v) / (yR.y1 - yR.y0) * ph;
    /* 离散轴：两端各留 0.5 个类别宽（原卡片就是这样的留白） */
    const nC = Math.max(1, cats.length);
    const unit = pw / nC;
    const xOf = (i) => ml + unit * (i + 0.5);

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(s.font)) + '">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="' + esc(s.bg) + '"/>');
    out.push('<defs><clipPath id="lolgrp-clip"><rect x="' + ml + '" y="' + mt + '" width="'
      + pw + '" height="' + ph + '"/></clipPath></defs>');

    /* 1) 横向网格（每档一条，含上下边界：边界那条会被边框盖住） */
    if (s.gridOn) {
      ticks.forEach((v) => {
        const y = yOf(v);
        out.push('<line x1="' + ml + '" y1="' + y.toFixed(1) + '" x2="' + (ml + pw).toFixed(1)
          + '" y2="' + y.toFixed(1) + '" stroke="' + esc(s.gridColor) + '" stroke-width="' + (+s.gridW || 1) + '"/>');
      });
    }

    /* 2) 棒棒 + 圆点（负值朝下，零值只留点） */
    const y0px = yOf(0);
    const giOf = {};
    groups.forEach((g, gi) => { giOf[g] = gi; });

    out.push('<g clip-path="url(#lolgrp-clip)">');
    items.forEach((it, i) => {
      const x = xOf(i);
      const y = yOf(it.v);
      const c = colorOf(it.g, giOf[it.g] || 0, s);
      if (Math.abs(it.v) > 1e-12) {
        out.push('<line x1="' + x.toFixed(1) + '" y1="' + y0px.toFixed(1) + '" x2="' + x.toFixed(1)
          + '" y2="' + y.toFixed(1) + '" stroke="' + esc(c) + '" stroke-width="' + (+s.stemW || 1) + '"/>');
      }
      const sw = +s.dotStrokeW || 0;
      out.push('<circle cx="' + x.toFixed(1) + '" cy="' + y.toFixed(1) + '" r="' + (+s.dotR || 5).toFixed(2)
        + '" fill="' + esc(c) + '"'
        + (sw > 0 ? ' stroke="' + esc(s.dotStroke) + '" stroke-width="' + sw + '"' : '')
        + '><title>' + esc(it.x) + '（' + esc(it.g) + '）：' + esc(fmtVal(it.v)) + '</title></circle>');
    });
    out.push('</g>');

    /* 3) 面板边框：四边全框 */
    if (s.borderOn) {
      out.push('<rect x="' + ml + '" y="' + mt + '" width="' + pw + '" height="' + ph
        + '" fill="none" stroke="' + esc(s.axisColor) + '" stroke-width="' + (+s.axisW || 0.8) + '"/>');
    }

    /* 4) Y 刻度数字 */
    ticks.forEach((v, i) => {
      out.push(T(ml - 8, yOf(v) + fs * 0.35, tickTxt[i], {
        size: fs, fill: s.labelColor, anchor: 'end', font: s.font,
      }));
    });

    /* 5) X 类别名 */
    cats.forEach((c, i) => {
      out.push(T(xOf(i), mt + ph + 18 + fs * 0.72, c, {
        size: fs, fill: s.labelColor, anchor: 'middle', font: s.font,
      }));
    });

    /* 6) 轴标题 */
    if (s.yTitle) {
      const ytx = titleBand / 2 + aTs * 0.28;
      out.push(T(ytx, mt + ph / 2, s.yTitle, {
        size: aTs, fill: s.axisTitleColor || s.labelColor, anchor: 'middle',
        font: s.font, rotate: -90,
      }));
    }
    if (s.xTitle) {
      out.push(T(ml + pw / 2, H - 4, s.xTitle, {
        size: aTs, fill: s.axisTitleColor || s.labelColor, anchor: 'middle', font: s.font,
      }));
    }

    /* 7) 图例：实心圆点 + 组名，横排在面板下方正中 */
    if (s.legendOn) {
      const lfs = +s.legendSize || 14;
      const mR = lfs * 0.46;
      const gapMk = 4, gapIt = 16;
      const wid = groups.map((g) => mR * 2 + gapMk + textW(g, lfs));
      const total = wid.reduce((a, b) => a + b, 0) + gapIt * Math.max(0, groups.length - 1);
      let cx = ml + pw / 2 - total / 2;
      const cy = mt + ph + 18 + fs * 0.72 + 12 + lfs * 0.75;
      groups.forEach((g, i) => {
        out.push('<circle cx="' + (cx + mR).toFixed(1) + '" cy="' + cy.toFixed(1) + '" r="' + mR.toFixed(2)
          + '" fill="' + esc(colorOf(g, i, s)) + '"/>');
        out.push(T(cx + mR * 2 + gapMk, cy + lfs * 0.34, g, {
          size: lfs, fill: s.legendColor, anchor: 'start', font: s.font,
        }));
        cx += wid[i] + gapIt;
      });
    }

    /* 8) 标题 */
    if (s.titleOn && s.title) {
      out.push(T(W / 2, 6 + (+s.titleSize || 17) * 0.85, s.title, {
        size: +s.titleSize || 17, fill: s.titleColor, anchor: 'middle', font: s.font,
        weight: s.titleBold ? '700' : '',
      }));
    }

    out.push('</svg>');
    return out.join('');
  }

  function toCsv(d, style) {
    const s = style || {};
    const ord = order(d, s);
    const giOf = {};
    ord.groups.forEach((g, i) => { giOf[g] = i; });
    const rows = [['rank', 'X', 'Group', 'Value', 'Color']];
    ord.items.forEach((it, i) => {
      rows.push([i + 1, it.x, it.g, it.v, colorOf(it.g, giOf[it.g] || 0, s)]);
    });
    return rows.map((r) => r.map((c) => {
      const t = String(c == null ? '' : c);
      return /[",\n]/.test(t) ? '"' + t.replace(/"/g, '""') + '"' : t;
    }).join(',')).join('\n');
  }

  root.LOLG = {
    DEFAULT_STYLE: DEFAULT_STYLE,
    PALETTE: PALETTE,
    parseRows: parseRows,
    order: order,
    colorOf: colorOf,
    yRange: yRange,
    render: render,
    toCsv: toCsv,
    fmt: fmt,
    fmtVal: fmtVal,
    niceStep: niceStep,
    textW: textW,
  };
})(typeof window !== 'undefined' ? window : globalThis);
