/* 分组棒棒糖图·阶梯内核（Stacked grouped vertical lollipop）
 *
 * 输入：3 列 —— 分组名、X、数值
 *   同一个 X 下，各分组的值按"分组顺序"从 0 一级一级往上接：
 *     0 → AA 的线（AA 色）→ BB 的线段（BB 色）→ CC → DD，
 *   每级顶端一个同色实心圆点，值即该级的累计高度。
 *   所以一列就是一把"阶梯"，读法：点的高度 = 该组在该 X 的数值。
 *
 * 版式（对齐平台原卡片）
 * ----------------------
 *   白底；X 为离散轴（等宽分带，刻度线画在分带边界、名字打在分带中心）；
 *   横向每 10 一条浅网格、纵向每条分带边界一条浅网格；
 *   左/下两条深灰轴脊 + 朝外短刻线；图例为彩色圆点，竖排在图外右侧、上下居中。
 *
 * 返回纯 SVG 字符串。
 */
(function (root) {
  'use strict';

  /* 默认调色板：前四色取自原卡片实测像素（AA 蓝 / BB 玫红 / CC 紫 / DD 黑），之后循环 */
  const PALETTE = [
    '#5793f3', '#d24a62', '#665bb9', '#000000',
    '#e08214', '#4daf4a', '#9c6b3f', '#808080',
  ];

  const DEFAULT_STYLE = {
    width: 800, height: 580,
    /* 字 */
    font: 'Arial', baseSize: 15, labelBold: true, textColor: '#1a1a1a',
    title: '', titleOn: false, titleSize: 18, titleColor: '#1c2230', titleBold: true,
    /* 棒棒 */
    stemW: 4, dotR: 9.5, dotStrokeW: 0, dotStroke: '#ffffff',
    /* 网格与轴 */
    gridOn: true, gridColor: '#e3e6ed', gridW: 1,
    axisColor: '#6f7075', axisW: 1.6, tickOn: true, tickLen: 5,
    xTitle: 'X轴', yTitle: 'Y轴', axisTitleSize: 18, axisTitleBold: true,
    /* 范围 */
    yMax: null, yStep: null, xOrder: 'auto',
    /* 图例 */
    legendOn: true, legendPos: 'out', legendSize: 15, legendTitle: '',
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
  /* 整齐步长：让 0~max 落在 4~7 段 */
  function niceStep(max) {
    if (!(max > 0)) return 1;
    const c = [1, 2, 2.5, 3, 5, 10];
    for (let k = -3; k <= 9; k++) {
      for (let i = 0; i < c.length; i++) {
        const step = c[i] * Math.pow(10, k);
        const n = Math.ceil(max / step - 1e-9);
        if (n >= 3 && n <= 7) return step;
      }
    }
    return max / 5;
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
      else if (/[0-9]/.test(ch)) k = 0.58;
      else if (/[A-Z]/.test(ch)) k = 0.68;
      else if (/[\u4e00-\u9fa5]/.test(ch)) k = 1.0;
      else k = 0.53;
      w += k;
    }
    return w * fs * (bold ? 1.04 : 1);
  }

  /* ---------------- 解析 ---------------- */
  function parseRows(rows) {
    if (!rows || !rows.length) throw new Error('没有数据');
    const body = rows.slice().filter((r) => r && r.length);
    if (!body.length) throw new Error('没有数据');

    /* 表头判定：第三列不是数字、且后续多数行有数字 → 首行是列名 */
    const h = body[0] || [];
    const nNum = body.slice(1, 21).filter((r) => num(r[2]) != null).length;
    const hasHead = body.length > 1 && num(h[2]) == null && nNum >= 3;
    const head = hasHead ? h : null;
    if (hasHead) body.shift();

    const items = [];
    let skipped = 0;
    body.forEach((r) => {
      const v = num(r[2]);
      if (v == null) { skipped++; return; }
      const xs = r[1] == null || String(r[1]).trim() === '' ? null : String(r[1]).trim();
      if (xs == null) { skipped++; return; }
      const g = r[0] == null || String(r[0]).trim() === '' ? '未分组' : String(r[0]).trim();
      items.push({ g: g, x: xs, v: v });
    });
    if (!items.length) throw new Error('没有可用的「X + 数值」行');

    /* 分组顺序 = 首次出现顺序（决定阶梯自下而上的次序） */
    const groups = [];
    const gIdx = {};
    items.forEach((it) => {
      if (gIdx[it.g] == null) { gIdx[it.g] = groups.length; groups.push(it.g); }
    });

    /* X 类别顺序：全是数字就按数值升序，否则按首次出现 */
    const allNum = items.every((it) => num(it.x) != null);
    const cats = [];
    const cIdx = {};
    items.forEach((it) => { if (cIdx[it.x] == null) { cIdx[it.x] = 1; cats.push(it.x); } });
    cats.sort((a, b) => (allNum ? num(a) - num(b) : 0));

    /* 每个 X 下按分组顺序收集，缺组就跳过（线段直接跨过去） */
    const cols = cats.map((c) => {
      const arr = items.filter((it) => it.x === c)
        .map((it) => ({ g: it.g, v: it.v, gi: gIdx[it.g] }))
        .sort((a, b) => a.gi - b.gi);
      return { cat: c, pts: arr };
    });

    const vals = items.map((it) => it.v);
    return {
      items: items, cols: cols, cats: cats, groups: groups, n: items.length,
      head: head, skipped: skipped, allNum: allNum,
      vMin: Math.min.apply(null, vals), vMax: Math.max.apply(null, vals),
    };
  }

  /* 轴范围（页面状态行也用它，保证和图上刻度一致） */
  function yRange(d, style) {
    const s = style || {};
    const fMax = num(s.yMax), fStep = num(s.yStep);
    const step = fStep != null && fStep > 0 ? fStep : niceStep(Math.max(0, d.vMax));
    let y1 = fMax != null && fMax > 0 ? fMax : Math.ceil(Math.max(0, d.vMax) / step - 1e-9) * step;
    if (y1 <= 0) y1 = step;
    const y0 = d.vMin < 0 ? -Math.ceil(Math.abs(d.vMin) / step - 1e-9) * step : 0;
    return { y0: y0, y1: y1, step: step };
  }

  function colorOf(g, i, style) {
    const over = (style && style.colors) || {};
    if (over[g] && /^#[0-9a-fA-F]{6}$/.test(over[g])) return over[g];
    return PALETTE[i % PALETTE.length];
  }

  /* ---------------- 出图 ---------------- */
  function render(d, style) {
    const s = Object.assign({}, DEFAULT_STYLE, style || {});
    const W = Math.max(340, +s.width || 800);
    const H = Math.max(260, +s.height || 580);
    const fs = +s.baseSize || 15;
    const bold = !!s.labelBold;
    const showTitle = !!s.titleOn && !!String(s.title || '').trim();
    const nCat = d.cols.length;
    if (!nCat) throw new Error('没有 X 类别');

    /* Y 范围：0 起（数据有负值就从负的开始），顶到整齐刻度 */
    const yR = yRange(d, s);
    const step = yR.step, y1 = yR.y1, y0 = yR.y0;

    /* 图例占位：图外右侧 */
    const legFS = +s.legendSize || fs;
    let legW = 0;
    if (s.legendOn && s.legendPos === 'out') {
      let lw = 0;
      d.groups.forEach((g) => { lw = Math.max(lw, textW(g, legFS, false)); });
      legW = Math.round(lw) + 34 + (s.legendTitle ? 14 : 0);
    }
    const mt = (showTitle ? 10 + (+s.titleSize || 18) : 8) + Math.max(0, (+s.dotR || 9.5) * 0.75);
    const yLblW = (() => {
      let w = 0;
      const st = (y1 - y0) / step + 0.5;
      for (let v = y0; v <= y1 + 1e-9; v += step) w = Math.max(w, textW(fmt(v), fs, bold));
      return Math.max(w, st > 0 ? 0 : 0);
    })();
    const ml = Math.round(yLblW) + 12 + (s.tickOn ? (+s.tickLen || 5) : 0) + 28; /* 28 给旋转的 Y 轴标题 */
    const mr = legW + 18;
    const mb = (s.tickOn ? (+s.tickLen || 0) : 0) + 8 + fs + (s.xTitle ? (+s.axisTitleSize || 18) + 16 : 4);

    const pw = W - ml - mr, ph = H - mt - mb;
    if (pw < 60 || ph < 60) throw new Error('画布太小：调大宽/高，或调小字号');

    const band = pw / nCat;
    const cx = (i) => ml + band * (i + 0.5);
    const Y = (v) => mt + ph - (v - y0) / (y1 - y0) * ph;
    const grid = esc(s.gridColor);
    const ac = esc(s.axisColor);

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(s.font)) + '">');
    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="' + esc(s.bg || '#fff') + '"/>');

    if (showTitle) {
      out.push(T(ml + pw / 2, 12 + (+s.titleSize || 18) * 0.5, s.title, {
        size: +s.titleSize || 18, fill: s.titleColor, anchor: 'middle',
        weight: s.titleBold ? '700' : '', font: s.font,
      }));
    }

    /* 1) 网格：横向每 step 一条；纵向每条分带边界一条（含两端） */
    if (s.gridOn) {
      for (let v = y0; v <= y1 + 1e-9; v += step) {
        const py = Y(v);
        out.push('<line x1="' + ml.toFixed(1) + '" y1="' + py.toFixed(1) + '" x2="' + (ml + pw).toFixed(1)
          + '" y2="' + py.toFixed(1) + '" stroke="' + grid + '" stroke-width="' + (+s.gridW || 1) + '"/>');
      }
      for (let i = 0; i <= nCat; i++) {
        const px = ml + band * i;
        out.push('<line x1="' + px.toFixed(1) + '" y1="' + mt.toFixed(1) + '" x2="' + px.toFixed(1)
          + '" y2="' + (mt + ph).toFixed(1) + '" stroke="' + grid + '" stroke-width="' + (+s.gridW || 1) + '"/>');
      }
    }

    /* 2) 阶梯：同 X 下按分组顺序，从 0 往上逐级接线段，点画在每级顶端 */
    const stemW = Math.max(0.5, +s.stemW || 4);
    const dotR = Math.max(1.5, +s.dotR || 9.5);
    d.cols.forEach((c, ci) => {
      const x = cx(ci);
      let prev = 0;
      c.pts.forEach((p) => {
        const col = esc(colorOf(p.g, p.gi, s));
        out.push('<line x1="' + x.toFixed(1) + '" y1="' + Y(prev).toFixed(1) + '" x2="' + x.toFixed(1)
          + '" y2="' + Y(p.v).toFixed(1) + '" stroke="' + col + '" stroke-width="' + stemW
          + '" stroke-linecap="butt"/>');
        out.push('<circle cx="' + x.toFixed(1) + '" cy="' + Y(p.v).toFixed(1) + '" r="' + dotR.toFixed(2)
          + '" fill="' + col + '"'
          + (+s.dotStrokeW > 0 ? ' stroke="' + esc(s.dotStroke) + '" stroke-width="' + (+s.dotStrokeW) + '"' : '')
          + '><title>' + esc(c.cat) + ' · ' + esc(p.g) + '：' + esc(fmtVal(p.v)) + '</title></circle>');
        prev = p.v;
      });
    });

    /* 3) 轴脊：左 + 下，深灰 */
    out.push('<line x1="' + ml.toFixed(1) + '" y1="' + (mt - 3).toFixed(1) + '" x2="' + ml.toFixed(1)
      + '" y2="' + (mt + ph).toFixed(1) + '" stroke="' + ac + '" stroke-width="' + (+s.axisW || 1.6) + '"/>');
    out.push('<line x1="' + ml.toFixed(1) + '" y1="' + (mt + ph).toFixed(1) + '" x2="' + (ml + pw).toFixed(1)
      + '" y2="' + (mt + ph).toFixed(1) + '" stroke="' + ac + '" stroke-width="' + (+s.axisW || 1.6) + '"/>');

    /* 4) 刻线：Y 朝左，X 朝下（X 的刻线在分带边界） */
    const tl = Math.max(0, +s.tickLen || 0);
    const tw = bold ? '700' : '';
    for (let v = y0; v <= y1 + 1e-9; v += step) {
      const py = Y(v);
      if (s.tickOn && tl > 0) {
        out.push('<line x1="' + (ml - tl).toFixed(1) + '" y1="' + py.toFixed(1) + '" x2="' + ml.toFixed(1)
          + '" y2="' + py.toFixed(1) + '" stroke="' + ac + '" stroke-width="' + (+s.axisW || 1.6) + '"/>');
      }
      out.push(T(ml - tl - 5, py + fs * 0.35, fmt(v), {
        size: fs, fill: s.textColor, anchor: 'end', font: s.font, weight: tw,
      }));
    }
    if (s.tickOn && tl > 0) {
      for (let i = 0; i <= nCat; i++) {
        const px = ml + band * i;
        out.push('<line x1="' + px.toFixed(1) + '" y1="' + (mt + ph).toFixed(1) + '" x2="' + px.toFixed(1)
          + '" y2="' + (mt + ph + tl).toFixed(1) + '" stroke="' + ac + '" stroke-width="' + (+s.axisW || 1.6) + '"/>');
      }
    }
    /* X 类别名：打在分带中心 */
    d.cols.forEach((c, i) => {
      out.push(T(cx(i), mt + ph + tl + 6 + fs, c.cat, {
        size: fs, fill: s.textColor, anchor: 'middle', font: s.font, weight: tw,
      }));
    });

    /* 5) 轴标题 */
    if (s.xTitle) {
      out.push(T(ml + pw / 2, H - 6, s.xTitle, {
        size: +s.axisTitleSize || 18, fill: s.textColor, anchor: 'middle', font: s.font,
        weight: s.axisTitleBold ? '700' : '',
      }));
    }
    /* 旋转后的字形从基线往上长，左缘要留出 ascent，否则会被画布切掉 */
    const ytx = Math.max(8, (+s.axisTitleSize || 18) * 0.82 + 9);
    if (s.yTitle) {
      out.push(T(ytx, mt + ph / 2, s.yTitle, {
        size: +s.axisTitleSize || 18, fill: s.textColor, anchor: 'middle', font: s.font,
        weight: s.axisTitleBold ? '700' : '', rotate: -90,
      }));
    }

    /* 6) 图例：彩色圆点 + 组名，图外右侧，上下居中 */
    if (s.legendOn) {
      const rowH = legFS * 1.5;
      const mR = legFS * 0.5;
      const hgt = d.groups.length * rowH;
      const inside = s.legendPos === 'in';
      const bx = inside ? ml + pw - 92 : ml + pw + 16;
      const by = mt + ph / 2 - hgt / 2;
      if (s.legendTitle) {
        out.push(T(bx, by - rowH * 0.5, s.legendTitle, {
          size: legFS, fill: s.textColor, anchor: 'start', font: s.font, weight: '600',
        }));
      }
      d.groups.forEach((g, i) => {
        const cy = by + i * rowH;
        out.push('<circle cx="' + (bx + mR).toFixed(1) + '" cy="' + cy.toFixed(1) + '" r="' + mR.toFixed(2)
          + '" fill="' + esc(colorOf(g, i, s)) + '"/>');
        out.push(T(bx + mR * 2 + 8, cy + legFS * 0.35, g, {
          size: legFS, fill: s.textColor, anchor: 'start', font: s.font,
        }));
      });
    }

    out.push('</svg>');
    return out.join('');
  }

  function toCsv(d, style) {
    const s = style || {};
    const rows = [['Group', 'X', 'Value', 'Color']];
    d.cols.forEach((c) => {
      c.pts.forEach((p) => rows.push([p.g, c.cat, p.v, colorOf(p.g, p.gi, s)]));
    });
    return rows.map((r) => r.map((c) => {
      const t = String(c == null ? '' : c);
      return /[",\n]/.test(t) ? '"' + t.replace(/"/g, '""') + '"' : t;
    }).join(',')).join('\n');
  }

  root.LOLS = {
    DEFAULT_STYLE: DEFAULT_STYLE,
    PALETTE: PALETTE,
    parseRows: parseRows,
    colorOf: colorOf,
    render: render,
    toCsv: toCsv,
    fmt: fmt,
    fmtVal: fmtVal,
    niceStep: niceStep,
    yRange: yRange,
    textW: textW,
  };
})(typeof window !== 'undefined' ? window : globalThis);
