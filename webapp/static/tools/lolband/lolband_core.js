/* 分组棒棒糖图·色带内核（Grouped horizontal lollipop with group band）
 *
 * 输入：3 列 —— 分组名、条目名、数值
 *   一行一根横向棒棒糖：从 0 拉到数值，端点一个圆点。
 *   同一分组的行在图的左侧共用一个竖向色带（从坐标轴 0 往左那段），
 *   因此"哪几行是一组"不用图例也能一眼看出。
 *
 * 版式（对齐平台原卡片）
 * ----------------------
 *   白底；每个条目一条浅色横向网格线，每个刻度一条浅色纵向网格线；
 *   没有黑色坐标轴脊线、没有刻度短横；条目名右对齐贴在色带左边、加粗；
 *   棒棒用组色（细线），端点圆点同色实心；底部刻度数字加粗，轴标题居中。
 *
 * 返回纯 SVG 字符串。
 */
(function (root) {
  'use strict';

  /* 默认调色板：前五色取自原卡片实测像素
   * （WB 灰 / SubA 黄绿 / SubC 天蓝 / SubD 墨绿 / PSG 藕粉），之后按明度循环 */
  const PALETTE = [
    '#a0a0a0', '#8fbe4e', '#6da6c3', '#609b63', '#cd747a',
    '#c9a227', '#7e6bad', '#4f9d9d', '#b5651d', '#8c8c3a',
    '#a35d8f', '#5b7fa6',
  ];

  const DEFAULT_STYLE = {
    width: 900, height: 660,
    /* 字 */
    font: 'Arial', baseSize: 12, labelBold: true, textColor: '#1a1a1a',
    title: '', titleOn: true, titleSize: 15, titleColor: '#1c2230', titleBold: true,
    /* 棒棒糖 */
    stemW: 2.5, dotR: 6, dotStrokeW: 0, dotStroke: '#ffffff',
    /* 色带 */
    bandOn: true, bandW: 26,
    /* 网格 */
    gridOn: true, gridX: true, gridY: true, gridColor: '#e5e8ed', gridW: 1,
    /* 轴 */
    xTitle: 'X轴', axisTitleSize: 15, axisTitleBold: true, tickOn: false,
    xMax: null, xStep: null,
    /* 标签 */
    valueLabelOn: false, valueLabelSize: 9.5,   /* 数值标签：开关，默认不显示 */
    order: 'file',                              /* file | value-desc | value-asc */
    /* 颜色 */
    colors: {}, bandColors: {}, axisColor: '#333333', bg: '#ffffff',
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
  /* 刻度文字：最多三位有效小数，去掉尾零 */
  function fmt(v) {
    const a = Math.abs(v);
    let s;
    if (a >= 100) s = v.toFixed(0);
    else if (a >= 10) s = v.toFixed(1);
    else if (a >= 1) s = v.toFixed(2);
    else if (a > 0) s = v.toFixed(3);
    else s = '0';
    if (s.indexOf('.') >= 0) s = s.replace(/0+$/, '').replace(/\.$/, '');
    return s === '-0' ? '0' : s;
  }

  /* 数值展示用：比刻度多留一位小数，避免 16.98 被写成 17 */
  function fmtVal(v) {
    const a = Math.abs(v);
    let s;
    if (a >= 1000) s = v.toFixed(0);
    else if (a >= 10) s = v.toFixed(2);
    else if (a >= 1) s = v.toFixed(3);
    else if (a > 0) s = v.toFixed(4);
    else s = '0';
    if (s.indexOf('.') >= 0) s = s.replace(/0+$/, '').replace(/\.$/, '');
    return s === '-0' ? '0' : s;
  }

  /* 粗体字号 fs 下一段文字的近似宽度（px），用于自动留白；
   * 不依赖 canvas，纯字符宽度估计，宁宽勿窄 */
  function textW(str, fs, bold) {
    const wide = 'mwMW@%&#';
    const narrow = 'iljtfrI.,:;\'|!';
    let w = 0;
    for (const ch of String(str)) {
      let k;
      if (ch === ' ') k = 0.28;
      else if (wide.indexOf(ch) >= 0) k = 0.92;
      else if (narrow.indexOf(ch) >= 0) k = 0.30;
      else if (/[0-9]/.test(ch)) k = 0.58;
      else if (/[A-Z]/.test(ch)) k = 0.68;
      else if (/[\u4e00-\u9fa5]/.test(ch)) k = 1.0;
      else k = 0.53;
      w += k;
    }
    return w * fs * (bold ? 1.04 : 1);
  }

  /* 让刻度落在 2 / 2.5 / 3 / 5 这类整齐数上：取最少等分（4~7 段）能盖住数据的步长 */
  function niceStep(maxAbs) {
    const c = [1, 2, 2.5, 3, 5, 10];
    let base = 1;
    for (let k = -3; k <= 9; k++) {
      for (let i = 0; i < c.length; i++) {
        const step = c[i] * Math.pow(10, k);
        if (step <= 0) continue;
        const n = Math.ceil(maxAbs / step - 1e-9);
        if (n >= 3 && n <= 7) return step;
      }
      base *= 10;
    }
    return Math.max(1, Math.round(maxAbs / 5));
  }

  /* ---------------- 解析 ---------------- */
  function parseRows(rows) {
    if (!rows || !rows.length) throw new Error('没有数据');
    const body = rows.slice().filter((r) => r && r.length);
    if (!body.length) throw new Error('没有数据');

    /* 表头判定：第三列前若干行几乎都不是数字 → 首行是列名 */
    const h = body[0] || [];
    const nNum = body.slice(1, 21).filter((r) => num(r[2]) != null).length;
    const hasHead = body.length > 1 && num(h[2]) == null && nNum >= 3;
    const head = hasHead ? h : null;
    if (hasHead) body.shift();

    const items = [];
    let skipped = 0;
    body.forEach((r, i) => {
      const v = num(r[2]);
      if (v == null) { skipped++; return; }
      const g = r[0] == null || String(r[0]).trim() === '' ? '未分组' : String(r[0]).trim();
      items.push({
        g: g,
        name: r[1] != null && String(r[1]).trim() !== '' ? String(r[1]).trim() : '#' + (i + 1),
        v: v,
      });
    });
    if (!items.length) throw new Error('没有可用的数值列（第三列）');

    /* 分组按首次出现排序，与原卡片色带顺序一致 */
    const groups = [];
    const byName = {};
    items.forEach((it) => {
      if (!byName[it.g]) {
        const o = { name: it.g, n: 0, i: groups.length };
        byName[it.g] = o;
        groups.push(o);
      }
      byName[it.g].n++;
    });

    const vals = items.map((it) => it.v);
    return {
      items: items, groups: groups, n: items.length, head: head, skipped: skipped,
      vMin: Math.min.apply(null, vals), vMax: Math.max.apply(null, vals),
    };
  }

  /* 排序：原表顺序 / 数值降序 / 数值升序（升序=大的在下面，和降序镜像） */
  function orderItems(d, mode) {
    const arr = d.items.slice();
    if (mode === 'value-desc') arr.sort((a, b) => b.v - a.v);
    else if (mode === 'value-asc') arr.sort((a, b) => a.v - b.v);
    return arr;
  }

  function colorOf(g, i, style) {
    const over = (style && style.colors) || {};
    if (over[g] && /^#[0-9a-fA-F]{6}$/.test(over[g])) return over[g];
    return PALETTE[i % PALETTE.length];
  }
  function bandColorOf(g, i, style) {
    const over = (style && style.bandColors) || {};
    if (over[g] && /^#[0-9a-fA-F]{6}$/.test(over[g])) return over[g];
    return colorOf(g, i, style);
  }

  /* ---------------- 出图 ---------------- */
  function render(d, style) {
    const s = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(320, +s.width || 900);
    const fs = +s.baseSize || 11;
    const items = orderItems(d, s.order);
    const n = items.length;
    const showTitle = !!s.titleOn && !!String(s.title || '').trim();

    /* 轴范围：0 起，自动取整齐步长；也可手动给最大值与步长 */
    const fMax = num(s.xMax), fStep = num(s.xStep);
    const pad = Math.max(0, d.vMax) * 1.05;
    const step = fStep != null && fStep > 0
      ? fStep
      : niceStep(d.vMin < 0 ? Math.max(Math.abs(d.vMin), Math.abs(d.vMax)) * 1.05 : pad);
    let x1 = fMax != null && fMax > 0 ? fMax : Math.ceil(pad / step - 1e-9) * step;
    const x0 = d.vMin < 0 ? -Math.ceil(Math.abs(d.vMin) * 1.05 / step - 1e-9) * step : 0;
    if (x1 <= x0) x1 = x0 + step;
    const dx = x1 - x0;

    /* 左留白按最长条目名估宽，色带紧贴 0 轴左侧 */
    const bold = !!s.labelBold;
    let lw = 0;
    items.forEach((it) => { lw = Math.max(lw, textW(it.name, fs, bold)); });
    const bandW = s.bandOn ? Math.max(0, +s.bandW || 0) : 0;
    let ml = Math.min(W * 0.62, Math.round(lw) + 14 + bandW);
    const mr = s.valueLabelOn ? 46 : 20;

    const mt = showTitle ? 12 + (+s.titleSize || 15) : 14;
    const mb = 10 + fs + (s.xTitle ? (+s.axisTitleSize || 14) + 14 : 6);
    const H = Math.max(220, +s.height || 660);
    const ph = H - mt - mb;
    if (ph < 40) throw new Error('画布太矮，调大高度或调小字号');
    const pw = W - ml - mr - bandW;
    if (pw < 50) throw new Error('画布太窄：左边的条目名太长，调大宽或调小标签字号');

    const X = (v) => ml + bandW + (v - x0) / dx * pw;
    const rh = ph / n;
    const yOf = (i) => mt + rh * (i + 0.5);
    const zeroX = X(0);
    const grid = esc(s.gridColor);

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(s.font)) + '">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="' + esc(s.bg || '#fff') + '"/>');

    if (showTitle) {
      out.push(T(ml + bandW + pw / 2, 14 + (+s.titleSize || 15) * 0.5, s.title, {
        size: +s.titleSize || 15, fill: s.titleColor, anchor: 'middle',
        weight: s.titleBold ? '700' : '', font: s.font,
      }));
    }

    /* 1) 横网格：每个条目一条分隔线（画在条目中线上，棒棒糖压在上面） */
    if (s.gridOn && s.gridY) {
      for (let i = 0; i < n; i++) {
        const y = mt + rh * i;
        out.push('<line x1="' + ml.toFixed(1) + '" y1="' + y.toFixed(1) + '" x2="' + (ml + bandW + pw).toFixed(1)
          + '" y2="' + y.toFixed(1) + '" stroke="' + grid + '" stroke-width="' + (+s.gridW || 1) + '"/>');
      }
      out.push('<line x1="' + ml.toFixed(1) + '" y1="' + (mt + ph).toFixed(1) + '" x2="'
        + (ml + bandW + pw).toFixed(1) + '" y2="' + (mt + ph).toFixed(1)
        + '" stroke="' + grid + '" stroke-width="' + (+s.gridW || 1) + '"/>');
    }
    /* 2) 纵网格：每个刻度一条，从 0 起按步长走到轴尾 */
    if (s.gridOn && s.gridX) {
      for (let v = x0; v <= x1 + 1e-9; v += step) {
        const px = X(v);
        out.push('<line x1="' + px.toFixed(1) + '" y1="' + mt.toFixed(1) + '" x2="' + px.toFixed(1)
          + '" y2="' + (mt + ph).toFixed(1) + '" stroke="' + grid + '" stroke-width="' + (+s.gridW || 1) + '"/>');
      }
    }

    /* 3) 分组色带：逐行铺满，同一分组自然连成一块（不依赖行是否相邻） */
    if (s.bandOn && bandW > 0) {
      items.forEach((it, i) => {
        const gi = d.groups.findIndex((g) => g.name === it.g);
        const c = bandColorOf(it.g, gi < 0 ? 0 : gi, s);
        const y = mt + rh * i;
        out.push('<rect x="' + ml.toFixed(1) + '" y="' + y.toFixed(1) + '" width="' + bandW.toFixed(1)
          + '" height="' + rh.toFixed(1) + '" fill="' + esc(c) + '"><title>' + esc(it.g) + '</title></rect>');
      });
    }

    /* 4) 棒棒 + 圆点 */
    const stemW = Math.max(0.4, +s.stemW || 2.5);
    const dotR = Math.max(1.2, +s.dotR || 6);
    items.forEach((it, i) => {
      const gi = d.groups.findIndex((g) => g.name === it.g);
      const c = esc(colorOf(it.g, gi < 0 ? 0 : gi, s));
      const y = yOf(i);
      const cx = X(it.v);
      out.push('<line x1="' + zeroX.toFixed(1) + '" y1="' + y.toFixed(1) + '" x2="' + cx.toFixed(1)
        + '" y2="' + y.toFixed(1) + '" stroke="' + c + '" stroke-width="' + stemW
        + '" stroke-linecap="butt"/>');
      out.push('<circle cx="' + cx.toFixed(1) + '" cy="' + y.toFixed(1) + '" r="' + dotR.toFixed(2)
        + '" fill="' + c + '"'
        + (+s.dotStrokeW > 0 ? ' stroke="' + esc(s.dotStroke) + '" stroke-width="' + (+s.dotStrokeW) + '"' : '')
        + '><title>' + esc(it.name) + '：' + esc(fmtVal(it.v)) + '</title></circle>');
    });

    /* 5) 条目名：右对齐贴在色带左侧 */
    items.forEach((it, i) => {
      out.push(T(ml - 8, yOf(i) + fs * 0.35, it.name, {
        size: fs, fill: s.textColor, anchor: 'end', font: s.font, weight: bold ? '700' : '',
      }));
    });

    /* 6) 数值标签（可选）：写在圆点右侧 */
    if (s.valueLabelOn) {
      const vfs = +s.valueLabelSize || 9.5;
      items.forEach((it, i) => {
        out.push(T(X(it.v) + dotR + 3, yOf(i) + vfs * 0.35, fmtVal(it.v), {
          size: vfs, fill: s.textColor, anchor: 'start', font: s.font,
        }));
      });
    }

    /* 7) 刻度：数字 + 可选短刻线；没有轴脊线（原卡片就这样） */
    const tw = bold ? '700' : '';
    for (let v = x0; v <= x1 + 1e-9; v += step) {
      const px = X(v);
      if (s.tickOn) {
        out.push('<line x1="' + px.toFixed(1) + '" y1="' + (mt + ph).toFixed(1) + '" x2="' + px.toFixed(1)
          + '" y2="' + (mt + ph + 5).toFixed(1) + '" stroke="' + esc(s.axisColor) + '" stroke-width="1"/>');
      }
      out.push(T(px, mt + ph + 6 + fs, fmt(v), {
        size: fs, fill: s.textColor, anchor: 'middle', font: s.font, weight: tw,
      }));
    }

    /* 8) 轴标题：在绘图区（0 到轴尾）居中 */
    if (s.xTitle) {
      out.push(T(zeroX + pw / 2, H - 8, s.xTitle, {
        size: +s.axisTitleSize || 14, fill: s.textColor, anchor: 'middle', font: s.font,
        weight: s.axisTitleBold ? '700' : '',
      }));
    }

    out.push('</svg>');
    return out.join('');
  }

  function toCsv(d, style) {
    const s = style || {};
    const rows = [['Group', 'Name', 'Value', 'Color']];
    orderItems(d, s.order).forEach((it) => {
      const gi = d.groups.findIndex((g) => g.name === it.g);
      rows.push([it.g, it.name, it.v, colorOf(it.g, gi < 0 ? 0 : gi, s)]);
    });
    return rows.map((r) => r.map((c) => {
      const t = String(c == null ? '' : c);
      return /[",\n]/.test(t) ? '"' + t.replace(/"/g, '""') + '"' : t;
    }).join(',')).join('\n');
  }

  root.LOLB = {
    DEFAULT_STYLE: DEFAULT_STYLE,
    PALETTE: PALETTE,
    parseRows: parseRows,
    orderItems: orderItems,
    colorOf: colorOf,
    bandColorOf: bandColorOf,
    render: render,
    toCsv: toCsv,
    fmt: fmt,
    fmtVal: fmtVal,
    textW: textW,
    niceStep: niceStep,
  };
})(typeof window !== 'undefined' ? window : globalThis);
