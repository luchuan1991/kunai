/* 力圈（负正双向单条堆叠 / one-bar diverging stack）
 *
 * 数据：第 1 列类别（A/B/C…），其余每列一条横条（value1、value2…）。
 * 每条横条把该列所有类别堆在一条线上：负值从 0 基线上向左接、正值向右接，
 * 按原行序依次排开；条左端写该列的负合计、右端写正合计（MinMax）。
 *
 * 与普通堆叠柱的区别：横着画、绕 0 基线双向展开，一条线看完一列的「正负构成」，
 * 适合「上调/下调同时存在，只看合计会被抵消」的场景（通路 NES、基因 log2FC 等）。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    original: { name: '平台原色（蓝 / 红）', neg: '#1E7BF0', pos: '#F5264E' },
    nature: { name: 'Nature 冷红', neg: '#3C6E9F', pos: '#B5546A' },
    teal: { name: '青 / 橙', neg: '#2F9E9E', pos: '#E8A33D' },
    grayRed: { name: '灰 / 砖红', neg: '#6B7280', pos: '#C0392B' },
  };

  const DEFAULT_STYLE = {
    width: 860, height: 380,
    /* 条 */
    barH: 26,
    rowGap: 30,
    negColor: '',          /* 留空＝跟随配色方案 */
    posColor: '',
    shade: 0.12,           /* 相邻段的明度差，用来区分同色段 */
    whiteEdge: 1,
    /* 段标签 */
    showSegLabel: true,
    segLabelSize: 9,
    segLabelAngle: 45,
    labelMinW: 0,          /* 段宽小于该值就不写标签（0＝全写，跟平台一致） */
    /* 端点合计 */
    showMinMax: true,
    minMaxSize: 10,
    minMaxText: 'MinMax',
    /* 行名 */
    showRowLabel: true,
    rowLabelSize: 10,
    /* 坐标轴 */
    showAxis: true,
    axisSize: 9,
    showGrid: true,
    gridColor: '#E9EDF3',
    axisColor: '#2B2F45',
    xTitle: '',
    /* 排序 */
    sortBy: 'row',         /* row＝按原行序；value＝按值从小到大 */
    /* 标题 / 图例 */
    titleText: '',
    titleSize: 14,
    titleColor: '#1F2430',
    showLegend: true,
    legendSize: 9,
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  const n2 = (v) => Math.round(v * 100) / 100;
  const isNum = (v) => v !== '' && v != null && isFinite(+v);

  function hexRgb(hex) {
    const h = String(hex).replace('#', '');
    const s = h.length === 3 ? h[0] + h[0] + h[1] + h[1] + h[2] + h[2] : h;
    return [parseInt(s.slice(0, 2), 16), parseInt(s.slice(2, 4), 16), parseInt(s.slice(4, 6), 16)];
  }
  function toHex(rgb) {
    return '#' + rgb.map((c) => ('0' + Math.max(0, Math.min(255, Math.round(c))).toString(16)).slice(-2)).join('');
  }
  /* k>0 往白里调，k<0 往黑里调 */
  function shade(hex, k) {
    const rgb = hexRgb(hex);
    const t = k >= 0 ? 255 : 0;
    const a = Math.min(1, Math.abs(k));
    return toHex(rgb.map((c) => c + (t - c) * a));
  }
  function lum(hex) {
    const lin = (c) => { const x = c / 255; return x <= 0.03928 ? x / 12.92 : Math.pow((x + 0.055) / 1.055, 2.4); };
    const p = hexRgb(hex);
    return 0.2126 * lin(p[0]) + 0.7152 * lin(p[1]) + 0.0722 * lin(p[2]);
  }
  const isDark = (hex) => lum(hex) < 0.45;

  /* ---------------- 解析 ---------------- */
  function parse(rows) {
    if (!rows || rows.length < 2) throw new Error('至少要有表头 + 一行数据');
    const head = (rows[0] || []).map((v) => String(v == null ? '' : v).trim());
    if (head.length < 2) throw new Error('至少要两列：第 1 列类别，第 2 列起是数值');

    const cols = [];
    for (let c = 1; c < head.length; c++) {
      if (!head[c]) continue;
      let hit = 0, miss = 0;
      for (let r = 1; r < rows.length; r++) {
        const v = (rows[r] || [])[c];
        if (v === '' || v == null) continue;
        if (isNum(v)) hit++; else miss++;
      }
      if (hit > 0 && hit >= miss) cols.push({ name: head[c], col: c, idx: cols.length });
    }
    if (!cols.length) throw new Error('没认出数值列：第 2 列起至少要有一列是数字');

    const names = [];
    const raw = [];
    let skipped = 0;
    for (let r = 1; r < rows.length; r++) {
      const row = rows[r] || [];
      const nm = String(row[0] == null ? '' : row[0]).trim();
      if (!nm) { skipped++; continue; }
      const vals = cols.map((c) => (isNum(row[c.col]) ? +row[c.col] : null));
      if (vals.every((v) => v == null)) { skipped++; continue; }
      names.push(nm);
      raw.push(vals);
    }
    if (!names.length) throw new Error('没读到有效行：第 1 列要填类别名，后面填数值');

    const series = cols.map((c, si) => {
      const items = names.map((nm, ri) => ({ name: nm, v: raw[ri][si] == null ? 0 : raw[ri][si] }))
        .filter((it) => it.v !== 0);
      const neg = items.filter((it) => it.v < 0);
      const pos = items.filter((it) => it.v > 0);
      return {
        name: c.name,
        items,
        nNeg: neg.length,
        nPos: pos.length,
        negSum: neg.reduce((a, it) => a + it.v, 0),
        posSum: pos.reduce((a, it) => a + it.v, 0),
      };
    }).filter((s) => s.items.length > 0);

    if (!series.length) throw new Error('所有格子都是 0 或空，没有可画的内容');

    const xMin = Math.min.apply(null, [0].concat(series.map((s) => s.negSum)));
    const xMax = Math.max.apply(null, [0].concat(series.map((s) => s.posSum)));

    return {
      names, series, cols: cols.map((c) => c.name),
      nSeries: series.length, nNames: names.length,
      xMin, xMax, skipped,
    };
  }

  /* 单步取整：1 / 2 / 2.5 / 5 × 10ⁿ */
  function niceStep(x) {
    if (!(x > 0)) return 1;
    const mag = Math.pow(10, Math.floor(Math.log(x) / Math.LN10));
    const n = x / mag;
    const list = [1, 2, 2.5, 5, 10];
    for (let i = 0; i < list.length; i++) if (n <= list[i] + 1e-9) return list[i] * mag;
    return 10 * mag;
  }

  /* 段：按原行序从 0 基线向外接；sortBy=value 时先按值排序 */
  function stackOf(s, sortBy) {
    const items = s.items.slice();
    if (sortBy === 'value') items.sort((a, b) => a.v - b.v);
    let neg = 0, pos = 0;
    const segs = [];
    items.forEach((it) => {
      let a, b;
      if (it.v < 0) { a = neg + it.v; b = neg; neg += it.v; }
      else { a = pos; b = pos + it.v; pos += it.v; }
      segs.push({ name: it.name, v: it.v, a, b });
    });
    return segs;
  }

  /* ---------------- 出图 ---------------- */
  function render(d, style) {
    const st = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(420, +st.width || DEFAULT_STYLE.width);
    const pal = PALETTES[st.palette] || PALETTES.original;
    const negBase = st.negColor || pal.neg;
    const posBase = st.posColor || pal.pos;

    const out = [];
    if (!d || !d.nSeries) {
      const H0 = Math.max(200, +st.height || DEFAULT_STYLE.height);
      out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H0
        + '" viewBox="0 0 ' + W + ' ' + H0 + '" font-family="Arial, Helvetica, \'Microsoft YaHei\', sans-serif">');
      out.push('<rect x="0" y="0" width="' + W + '" height="' + H0 + '" fill="#FFFFFF"/>');
      out.push('<text x="' + W / 2 + '" y="' + H0 / 2 + '" font-size="14" fill="#999" text-anchor="middle">'
        + '没有可画的数据</text></svg>');
      return out.join('');
    }

    /* ---- 版心先算清楚，再决定画布多高 ---- */
    let top = 12;
    const titleY = st.titleText ? top + (+st.titleSize) : 0;
    if (st.titleText) top += (+st.titleSize) * 1.9;
    top += (st.showMinMax ? (+st.minMaxSize) * 1.7 : 0) + 4;

    const rowLabW = st.showRowLabel
      ? Math.min(150, Math.max.apply(null, d.series.map((s) => String(s.name).length)) * (+st.rowLabelSize) * 0.62 + 10)
      : 0;
    const axisH = st.showAxis ? (+st.axisSize) * (st.xTitle ? 4.0 : 2.4) : 0;
    const legendH = st.showLegend ? (+st.legendSize) * 2.2 : 0;
    const L = 12 + rowLabW;
    const R = 16;
    const pw = Math.max(60, W - L - R);

    /* 斜排标签的竖向占位按最长的那个「类别(值)」估：45° 下高度＝字宽×sin(角度)。
       行多、名字长时装不下就把画布加高，别把行挤成一团。 */
    let maxLabLen = 0;
    if (st.showSegLabel) {
      d.series.forEach((s) => s.items.forEach((it) => {
        const Ln = String(it.name).length + String(it.v).length + 2;
        if (Ln > maxLabLen) maxLabLen = Ln;
      }));
    }
    const labRad = Math.abs(+st.segLabelAngle || 0) * Math.PI / 180;
    const labelH = st.showSegLabel
      ? Math.min((+st.segLabelSize) * 8.5,
        maxLabLen * (+st.segLabelSize) * 0.6 * Math.sin(labRad) + (+st.segLabelSize) * 0.9)
      : 0;

    const strideWanted = (+st.barH) + labelH + (+st.rowGap);
    const Hmin = Math.ceil(top + d.nSeries * strideWanted + axisH + legendH + 14);
    /* height 传 0 ＝ 按内容自动定高（行少时不留大空白） */
    const H = Math.max(200, (+st.height) > 0 ? (+st.height) : 0, Hmin);

    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="Arial, Helvetica, \'Microsoft YaHei\', sans-serif">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');
    if (st.titleText) {
      out.push('<text x="' + n2(W / 2) + '" y="' + n2(titleY) + '" font-size="' + st.titleSize
        + '" fill="' + st.titleColor + '" text-anchor="middle" font-weight="600">' + esc(st.titleText) + '</text>');
    }

    const bot = H - 10 - axisH - legendH;
    const avail = Math.max(40, bot - top);
    const stride = Math.min(strideWanted, avail / Math.max(1, d.nSeries));
    const barH = Math.max(8, Math.min(+st.barH, stride * 0.6));
    const totalRowsH = d.nSeries * stride;
    const startY = top + Math.max(0, (avail - totalRowsH) / 2);
    /* 横轴紧跟最后一条，不甩到画布最底下 */
    const axisY = Math.min(bot, startY + totalRowsH + 10);

    /* ---- X 映射 ----
       两端还要放 MinMax 文字，得先按文字的像素宽把值域往外撑一点，否则右端会被裁掉 */
    let dmin = Math.min(0, d.xMin) * 1.04;
    let dmax = Math.max(0, d.xMax) * 1.04;
    const mmW = st.showMinMax
      ? (String(st.minMaxText || '').length + 6) * (+st.minMaxSize) * 0.58 : 0;
    if (mmW > 0) {
      const pad = (dmax - dmin) * Math.min(0.3, mmW / pw);
      if (dmin < 0) dmin -= pad;
      if (dmax > 0) dmax += pad;
    }
    const span = Math.max(1e-6, dmax - dmin);
    const X = (v) => L + ((v - dmin) / span) * pw;

    /* ---- 网格与刻度 ---- */
    if (st.showAxis) {
      const step = niceStep(span / 6);
      const t0 = Math.ceil(dmin / step) * step;
      for (let v = t0; v <= dmax + 1e-9; v += step) {
        const xx = X(v);
        if (Math.abs(v) > 1e-9 && st.showGrid) {
          out.push('<line x1="' + n2(xx) + '" y1="' + n2(top) + '" x2="' + n2(xx) + '" y2="' + n2(axisY)
            + '" stroke="' + st.gridColor + '" stroke-width="1"/>');
        }
        out.push('<text x="' + n2(xx) + '" y="' + n2(axisY + (+st.axisSize) + 4) + '" font-size="' + st.axisSize
          + '" fill="' + st.axisColor + '" text-anchor="middle">'
          + (Math.abs(v - Math.round(v)) < 1e-9 ? Math.round(v) : n2(v)) + '</text>');
      }
      if (st.xTitle) {
        out.push('<text x="' + n2(L + pw / 2) + '" y="' + n2(bot + (+st.axisSize) * 2 + 10) + '" font-size="'
          + st.axisSize + '" fill="' + st.axisColor + '" text-anchor="middle">' + esc(st.xTitle) + '</text>');
      }
    }

    /* ---- 0 基线 ---- */
    const zx = X(0);
    out.push('<line x1="' + n2(zx) + '" y1="' + n2(Math.max(top - 2, startY - 8)) + '" x2="' + n2(zx) + '" y2="' + n2(axisY)
      + '" stroke="' + st.axisColor + '" stroke-width="1.2"/>');

    /* ---- 条 ---- */
    d.series.forEach((s, si) => {
      const rowTop = startY + si * stride + (stride - barH - labelH) / 2;
      const rowBot = rowTop + barH;
      const segs = stackOf(s, st.sortBy);
      let ni = 0, pi = 0;
      segs.forEach((sg) => {
        const xa = X(Math.min(sg.a, sg.b));
        const xb = X(Math.max(sg.a, sg.b));
        const ww = Math.max(0.4, xb - xa);
        let col;
        if (sg.v < 0) { col = shade(negBase, (ni % 2 ? -1 : 1) * (+st.shade) * (1 + Math.floor(ni / 2) * 0.35)); ni++; }
        else { col = shade(posBase, (pi % 2 ? -1 : 1) * (+st.shade) * (1 + Math.floor(pi / 2) * 0.35)); pi++; }
        out.push('<rect x="' + n2(xa) + '" y="' + n2(rowTop) + '" width="' + n2(ww) + '" height="' + n2(barH)
          + '" fill="' + col + '" stroke="#FFFFFF" stroke-width="' + (+st.whiteEdge) + '">'
          + '<title>' + esc(s.name) + ' · ' + esc(sg.name) + '：' + sg.v + '</title></rect>');

        if (st.showSegLabel && ww >= (+st.labelMinW || 0)) {
          const ang = +st.segLabelAngle;
          const lx = xa + 1.5;
          const ly = rowBot + 3;
          out.push('<text x="' + n2(lx) + '" y="' + n2(ly) + '" font-size="' + st.segLabelSize
            + '" fill="' + (sg.v < 0 ? negBase : posBase) + '" text-anchor="end"'
            + (ang ? ' transform="rotate(-' + ang + ' ' + n2(lx) + ' ' + n2(ly) + ')"' : '')
            + '>' + esc(sg.name) + '(' + sg.v + ')</text>');
        }
      });

      /* 行名 */
      if (st.showRowLabel) {
        out.push('<text x="' + n2(L - 8) + '" y="' + n2(rowTop + barH / 2 + (+st.rowLabelSize) * 0.36)
          + '" font-size="' + st.rowLabelSize + '" fill="' + st.axisColor + '" text-anchor="end">'
          + esc(s.name) + '</text>');
      }

      /* 两端 MinMax */
      if (st.showMinMax) {
        const pre = st.minMaxText ? esc(st.minMaxText) + ': ' : '';
        if (s.negSum < 0) {
          out.push('<text x="' + n2(X(s.negSum) - 2) + '" y="' + n2(rowTop - 5) + '" font-size="' + st.minMaxSize
            + '" fill="#2B2F45" text-anchor="end" font-weight="600">' + pre + n2(s.negSum) + '</text>');
        }
        if (s.posSum > 0) {
          out.push('<text x="' + n2(X(s.posSum) + 2) + '" y="' + n2(rowTop - 5) + '" font-size="' + st.minMaxSize
            + '" fill="#2B2F45" text-anchor="start" font-weight="600">' + pre + n2(s.posSum) + '</text>');
        }
      }
    });

    /* ---- 图例（按正负两色，不按类别） ---- */
    if (st.showLegend) {
      const ls = +st.legendSize;
      const y0 = H - 8 - ls;
      const items = [{ t: '负值', c: negBase }, { t: '正值', c: posBase }];
      const unit = (it) => String(it.t).length * ls * 1.05 + ls + 16;
      const totalW = items.reduce((a, it) => a + unit(it), 0);
      let lx = Math.max(8, L + (pw - totalW) / 2);
      items.forEach((it) => {
        out.push('<rect x="' + n2(lx) + '" y="' + n2(y0 - ls * 0.82) + '" width="' + ls + '" height="' + ls
          + '" rx="1.5" fill="' + it.c + '"/>');
        out.push('<text x="' + n2(lx + ls + 5) + '" y="' + n2(y0) + '" font-size="' + ls + '" fill="#2B2F45">'
          + esc(it.t) + '</text>');
        lx += unit(it);
      });
    }

    out.push('</svg>');
    d.geo = { L, R, top, bot, axisY, pw, barH, stride, startY, dmin, dmax, zx };
    return out.join('');
  }

  /* ---------------- CSV ---------------- */
  function toCsv(d) {
    const lines = [['category'].concat(d.series.map((s) => s.name)).join(',')];
    d.names.forEach((nm, ri) => {
      const cells = d.series.map((s) => {
        const hit = s.items.filter((it) => it.name === nm)[0];
        return hit ? hit.v : 0;
      });
      lines.push([nm].concat(cells).join(','));
    });
    lines.push('');
    lines.push(['series', 'neg_sum', 'pos_sum'].join(','));
    d.series.forEach((s) => lines.push([s.name, n2(s.negSum), n2(s.posSum)].join(',')));
    return lines.join('\n');
  }

  root.LQC = { parse, render, toCsv, DEFAULT_STYLE, PALETTES, stackOf, isDark, shade };
})(typeof window !== 'undefined' ? window : globalThis);
