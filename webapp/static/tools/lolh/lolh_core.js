/* 棒棒糖图·排序内核（Sorted horizontal lollipop）
 *
 * 输入：2 列 —— 条目名、数值
 *   一行一根横向棒棒糖：从 0 拉到数值，端点一个圆点。
 *   类别默认按数值升序（小的在上、大的在下），一眼看出排名与差距。
 *
 * 版式（对齐平台原卡片）
 * ----------------------
 *   白底；只有竖向浅灰网格（每档一条），没有横向分隔线、没有刻度短横；
 *   左侧一条深灰竖脊、下方一条深灰横轴；类别名右对齐贴在竖脊左边、加粗；
 *   棒子是浅紫细线，端点是红点（外圈一圈浅绿描边）。
 *
 * 返回纯 SVG 字符串。
 */
(function (root) {
  'use strict';

  const DEFAULT_STYLE = {
    width: 720, height: 470,
    /* 字 */
    font: 'Arial', baseSize: 12, labelBold: true, textColor: '#333333',
    title: '', titleOn: false, titleSize: 15, titleColor: '#1c2230', titleBold: true,
    /* 棒棒糖 */
    stemW: 1.6, stemColor: '#9577ee',
    dotR: 7.8, dotFill: '#ff0040', dotStroke: '#6bf96b', dotStrokeW: 1,
    /* 网格 */
    gridOn: true, gridX: true, gridColor: '#e9e9e9', gridW: 1,
    tickBold: false,                          /* 刻度数字加粗（原卡片不加粗） */
    /* 轴 */
    axisOn: true, axisColor: '#4f4f4f', axisW: 1.2, tickOn: false,
    xTitle: '', yTitle: '', axisTitleSize: 13, axisTitleBold: false,
    xMax: null, xStep: null,                  /* 留空 = 按数据自动取整齐档 */
    /* 标签 */
    valueLabelOn: false, valueLabelSize: 9.5,
    order: 'asc',                             /* asc 小在上 | desc 大在上 | file 原表序 */
    bg: '#ffffff',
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
  /* 刻度文字：按量级留位数，去尾零 */
  function fmt(v) {
    const a = Math.abs(v);
    let s;
    if (a >= 1000) s = v.toFixed(0);
    else if (a >= 100) s = v.toFixed(0);
    else if (a >= 10) s = v.toFixed(1);
    else if (a >= 1) s = v.toFixed(2);
    else if (a > 0) s = v.toFixed(3);
    else s = '0';
    if (s.indexOf('.') >= 0) s = s.replace(/0+$/, '').replace(/\.$/, '');
    return s === '-0' ? '0' : s;
  }
  /* 数值展示：比刻度多留一位，避免 16.98 写成 17 */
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
  /* 粗体字号 fs 下一段文字的近似宽度（px），用于自动留白；宁宽勿窄 */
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

  /* 刻度落在 2 / 2.5 / 5 / 10 这类整齐数上：4~8 段里取最省的那个 */
  function niceStep(maxAbs) {
    const c = [1, 2, 2.5, 5, 10];
    for (let k = -3; k <= 9; k++) {
      for (let i = 0; i < c.length; i++) {
        const step = c[i] * Math.pow(10, k);
        if (step <= 0) continue;
        const n = Math.ceil(maxAbs / step - 1e-9);
        if (n >= 3 && n <= 7) return step;
      }
    }
    return Math.max(1, Math.round(maxAbs / 5));
  }

  /* ---------------- 解析 ---------------- */
  function parseRows(rows) {
    if (!rows || !rows.length) throw new Error('没有数据');
    const body = rows.slice().filter((r) => r && r.length && r.some((c) => c != null && String(c).trim() !== ''));
    if (!body.length) throw new Error('没有数据');

    /* 表头判定：B 列前若干行几乎都是数字而首行不是 → 首行是列名 */
    const h = body[0] || [];
    const nNum = body.slice(1, 21).filter((r) => num(r[1]) != null).length;
    const hasHead = body.length > 1 && num(h[1]) == null && nNum >= 3;
    const head = hasHead ? h : null;
    if (hasHead) body.shift();

    const items = [];
    let skipped = 0;
    body.forEach((r, i) => {
      const v = num(r[1]);
      const nm = r[0] != null ? String(r[0]).trim() : '';
      if (v == null || nm === '') { skipped++; return; }
      items.push({ name: nm, v: v, i0: i });
    });
    if (items.length < 1) throw new Error('第二列没读到数值（表头应是 名称 / 数值 两列）');

    const vals = items.map((it) => it.v);
    return {
      items: items, n: items.length, head: head, skipped: skipped,
      vMin: Math.min.apply(null, vals), vMax: Math.max.apply(null, vals),
    };
  }

  /* 排序：升序 = 小的在上（原卡片就是这个走向）；降序 = 大的在上 */
  function order(d, style) {
    const mode = (style && style.order) || 'asc';
    const arr = d.items.slice();
    if (mode === 'desc') arr.sort((a, b) => b.v - a.v || a.i0 - b.i0);
    else if (mode === 'asc') arr.sort((a, b) => a.v - b.v || a.i0 - b.i0);
    return arr;
  }

  /* X 轴范围：0 起（有负值就往左延），上限按整齐步长向上取整 */
  function xRange(d, style) {
    const s = style || {};
    const fMax = num(s.xMax), fStep = num(s.xStep);
    const hi = Math.max(0, d.vMax);
    const step = fStep != null && fStep > 0
      ? fStep
      : niceStep((d.vMin < 0 ? Math.max(Math.abs(d.vMin), Math.abs(d.vMax)) : hi * 1.05) || 1);
    let x1 = fMax != null && fMax > 0 ? fMax : Math.ceil(hi * 1.05 / step - 1e-9) * step;
    const x0 = d.vMin < 0 ? -Math.ceil(Math.abs(d.vMin) * 1.05 / step - 1e-9) * step : 0;
    if (x1 <= x0) x1 = x0 + step;
    return { x0: x0, x1: x1, step: step };
  }

  /* ---------------- 出图 ---------------- */
  function render(d, style) {
    const s = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(320, +s.width || 720);
    const H = Math.max(220, +s.height || 470);
    const fs = +s.baseSize || 12;
    const items = order(d, s);
    const n = items.length;
    const showTitle = !!s.titleOn && !!String(s.title || '').trim();

    const r = xRange(d, s);
    const dx = r.x1 - r.x0;

    /* 左留白按最长条目名估宽 */
    let lw = 0;
    items.forEach((it) => { lw = Math.max(lw, textW(it.name, fs, !!s.labelBold)); });
    const ml = Math.min(W * 0.45, Math.round(lw) + 14);
    const mr = s.valueLabelOn ? 48 : 24;
    const mt = showTitle ? 12 + (+s.titleSize || 15) : 16;
    const mb = 10 + fs + (String(s.xTitle || '').trim() ? (+s.axisTitleSize || 13) + 16 : 8);
    const ph = H - mt - mb;
    const pw = W - ml - mr;
    if (ph < 40) throw new Error('画布太矮：调大高度或调小字号');
    if (pw < 60) throw new Error('画布太窄：左边条目名太长，调大宽度或调小标签字号');

    const X = (v) => ml + (v - r.x0) / dx * pw;
    const rh = ph / n;
    const yOf = (i) => mt + rh * (i + 0.5);
    const zeroX = X(0);
    const grid = esc(s.gridColor);

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(s.font)) + '">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="' + esc(s.bg || '#fff') + '"/>');

    if (showTitle) {
      out.push(T(ml + pw / 2, 14 + (+s.titleSize || 15) * 0.5, s.title, {
        size: +s.titleSize || 15, fill: s.titleColor, anchor: 'middle',
        weight: s.titleBold ? '700' : '', font: s.font,
      }));
    }

    /* 1) 竖网格：每档一条，从顶到底 */
    if (s.gridOn && s.gridX) {
      for (let v = r.x0; v <= r.x1 + 1e-9; v += r.step) {
        const px = X(v);
        out.push('<line x1="' + px.toFixed(1) + '" y1="' + mt.toFixed(1) + '" x2="' + px.toFixed(1)
          + '" y2="' + (mt + ph).toFixed(1) + '" stroke="' + grid + '" stroke-width="' + (+s.gridW || 1) + '"/>');
      }
    }

    /* 2) 棒棒 + 端点 */
    const stemW = Math.max(0.3, +s.stemW || 1.6);
    const dotR = Math.max(1, +s.dotR || 6.5);
    items.forEach((it, i) => {
      const y = yOf(i);
      const cx = X(it.v);
      if (Math.abs(cx - zeroX) > 0.4) {
        out.push('<line x1="' + zeroX.toFixed(1) + '" y1="' + y.toFixed(1) + '" x2="' + cx.toFixed(1)
          + '" y2="' + y.toFixed(1) + '" stroke="' + esc(s.stemColor) + '" stroke-width="' + stemW
          + '" stroke-linecap="butt"/>');
      }
      out.push('<circle cx="' + cx.toFixed(1) + '" cy="' + y.toFixed(1) + '" r="' + dotR.toFixed(2)
        + '" fill="' + esc(s.dotFill) + '"'
        + (+s.dotStrokeW > 0 ? ' stroke="' + esc(s.dotStroke) + '" stroke-width="' + (+s.dotStrokeW) + '"' : '')
        + '><title>' + esc(it.name) + '：' + esc(fmtVal(it.v)) + '</title></circle>');
    });

    /* 3) 类别名：右对齐贴在竖脊左侧 */
    items.forEach((it, i) => {
      out.push(T(ml - 8, yOf(i) + fs * 0.34, it.name, {
        size: fs, fill: s.textColor, anchor: 'end', font: s.font,
        weight: s.labelBold ? '700' : '',
      }));
    });

    /* 4) 轴脊：左竖 + 下横（只两条，跟原卡片一致） */
    if (s.axisOn) {
      const aC = esc(s.axisColor), aW = Math.max(0.3, +s.axisW || 1.2);
      out.push('<line x1="' + ml.toFixed(1) + '" y1="' + mt.toFixed(1) + '" x2="' + ml.toFixed(1)
        + '" y2="' + (mt + ph).toFixed(1) + '" stroke="' + aC + '" stroke-width="' + aW + '"/>');
      out.push('<line x1="' + ml.toFixed(1) + '" y1="' + (mt + ph).toFixed(1) + '" x2="' + (ml + pw).toFixed(1)
        + '" y2="' + (mt + ph).toFixed(1) + '" stroke="' + aC + '" stroke-width="' + aW + '"/>');
    }

    /* 5) 刻度数字（可选短刻线，原卡片没有） */
    for (let v = r.x0; v <= r.x1 + 1e-9; v += r.step) {
      const px = X(v);
      if (s.tickOn) {
        out.push('<line x1="' + px.toFixed(1) + '" y1="' + (mt + ph).toFixed(1) + '" x2="' + px.toFixed(1)
          + '" y2="' + (mt + ph + 5).toFixed(1) + '" stroke="' + esc(s.axisColor) + '" stroke-width="1"/>');
      }
      out.push(T(px, mt + ph + 6 + fs, fmt(v), {
        size: fs, fill: s.textColor, anchor: 'middle', font: s.font,
        weight: s.tickBold ? '700' : '',
      }));
    }

    /* 6) 数值标签（可选） */
    if (s.valueLabelOn) {
      const vfs = +s.valueLabelSize || 9.5;
      items.forEach((it, i) => {
        const right = it.v >= 0;
        out.push(T(X(it.v) + (right ? dotR + 4 : -(dotR + 4)), yOf(i) + vfs * 0.34, fmtVal(it.v), {
          size: vfs, fill: s.textColor, anchor: right ? 'start' : 'end', font: s.font,
        }));
      });
    }

    /* 7) 轴标题 */
    if (String(s.xTitle || '').trim()) {
      out.push(T(ml + pw / 2, H - 8, s.xTitle, {
        size: +s.axisTitleSize || 13, fill: s.textColor, anchor: 'middle', font: s.font,
        weight: s.axisTitleBold ? '700' : '',
      }));
    }

    out.push('</svg>');
    return out.join('');
  }

  function toCsv(d, style) {
    const rows = [['Name', 'Value']];
    order(d, style).forEach((it) => rows.push([it.name, it.v]));
    return rows.map((r) => r.map((c) => {
      const t = String(c == null ? '' : c);
      return /[",\n]/.test(t) ? '"' + t.replace(/"/g, '""') + '"' : t;
    }).join(',')).join('\n');
  }

  root.LOLH = {
    DEFAULT_STYLE: DEFAULT_STYLE,
    parseRows: parseRows,
    order: order,
    xRange: xRange,
    render: render,
    toCsv: toCsv,
    fmt: fmt,
    fmtVal: fmtVal,
    textW: textW,
    niceStep: niceStep,
  };
})(typeof window !== 'undefined' ? window : globalThis);
