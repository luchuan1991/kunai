/* 分组气泡图内核（group bubble chart）
 *
 * 结构
 * ----
 * 横轴 = 大分类（Class），每个类别占一条等宽的"泳道"，泳道之间用细竖线隔开；
 * 纵轴 = log2FC；气泡颜色 = 亚类（Sub Class），同一 Class 下的亚类取同一色系的不同深浅；
 * 气泡大小 = P 值（平台口径：P 越大气泡越大）。
 *
 * 口径
 * ----
 * 1. 横轴是分类轴，不编码数值：同组内横向位置只是抖动避让，读横向位置没有意义。
 * 2. 气泡面积 ∝ P 值（线性映射到面积，不是半径），这是平台卡片的约定；
 *    想按显著性画（−log10P 越大越大）可在 style.sizeMode 里切换，两者结论方向相反。
 * 3. 抖动用固定种子，同一份数据每次画出来的位置一致，便于复现与返修。
 * 4. 同一泳道内纵向过近的气泡会被横向推开，避免相互遮盖。
 * 5. render() 返回纯 SVG 字符串，交给 VExport 出 PNG / PDF / TIFF。
 */
(function (root) {
  'use strict';

  const BASES = ['#C2185B', '#A6392B', '#1B2C7A', '#2E7D32', '#6A1B9A', '#E65100',
    '#00695C', '#4E342E', '#455A64', '#AD1457'];
  const PALETTE_NAMES = {
    family: '同色系（平台默认）', mono: '单一色系', rainbow: '定性多色',
  };
  const QUAL = ['#C2185B', '#2E7D32', '#1B2C7A', '#E65100', '#6A1B9A', '#00838F',
    '#8D6E63', '#AD1457', '#558B2F', '#283593'];

  const DEFAULT_STYLE = {
    width: 820, height: 560,
    palette: 'family',
    sizeMode: 'p',                 /* p | neglog | fixed */
    sizeMin: 22, sizeMax: 220,     /* 面积 pt^2 对应 SVG 半径换算见 render */
    jitter: 0.36,                  /* 泳道内横向抖动幅度（占泳道宽比例） */
    order: 'data',                 /* data | alpha | ymean */
    title: '', titleSize: 15, titleColor: '#1c2230', titleBold: true,
    font: 'Arial',
    xlab: 'Lipid Classification', ylab: 'log2(FC)',
    labelSize: 10, axisColor: '#7f7f7f',
    grid: false, zeroLine: true, divider: true,
    legend: true, legendSize: 10, sizeLegend: true,
    showVal: false, valSize: 8,
    opacity: 0.95,
  };

  /* ---------------- 小工具 ---------------- */
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function fam(f) {
    if (!f || f === 'Arial') return '"Arial", "Helvetica Neue", "Microsoft YaHei", sans-serif';
    if (f === 'Times') return '"Times New Roman", "Songti SC", "SimSun", serif';
    return '"' + f + '", "Arial", "Microsoft YaHei", sans-serif';
  }
  function T(x, y, s, o) {
    o = o || {};
    return '<text x="' + (+x).toFixed(1) + '" y="' + (+y).toFixed(1) + '"'
      + ' font-family="' + esc(fam(o.font)) + '" font-size="' + (o.size || 10) + '"'
      + ' fill="' + (o.fill || '#333') + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + '>' + esc(s) + '</text>';
  }
  function r2(v) { return Math.round(v * 100) / 100; }
  function isNum(v) {
    return v != null && String(v).trim() !== '' && isFinite(parseFloat(String(v)));
  }
  function num(v) { return parseFloat(String(v)); }
  function niceStep(span, target) {
    if (!(span > 0)) return 1;
    const raw = span / Math.max(1, target);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const f = raw / mag;
    return mag * (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10);
  }
  function ticksOf(lo, hi, target) {
    if (!(hi > lo)) hi = lo + 1;
    const step = niceStep(hi - lo, target || 5);
    const out = [];
    for (let v = Math.ceil(lo / step - 1e-9) * step; v <= hi + 1e-9; v += step) out.push(+v.toFixed(10));
    if (!out.length) out.push(lo, hi);
    return { ticks: out, step: step };
  }
  function fmt(v, step) {
    let dec = Math.max(0, -Math.floor(Math.log10(step) + 1e-9));
    while (dec < 6 && Math.abs(+(step * Math.pow(10, dec)).toFixed(6) - Math.round(step * Math.pow(10, dec))) > 1e-9) dec++;
    const s = (Math.abs(v) < step * 1e-9 ? 0 : v).toFixed(dec);
    return s === '-0' ? '0' : s;
  }
  /* 固定种子随机：同一份数据每次抖动位置一致 */
  function rng(seed) {
    let a = seed >>> 0;
    return function () {
      a += 0x6D2B79F5;
      let t = a;
      t = Math.imul(t ^ (t >>> 15), t | 1);
      t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  /* ---------------- 配色：Class 定色系，Sub Class 定深浅 ---------------- */
  function hex2rgb(h) {
    const s = h.replace('#', '');
    return [parseInt(s.slice(0, 2), 16), parseInt(s.slice(2, 4), 16), parseInt(s.slice(4, 6), 16)];
  }
  function rgb2hex(c) {
    return '#' + c.map((v) => Math.max(0, Math.min(255, Math.round(v))).toString(16).padStart(2, '0')).join('');
  }
  function shade(hex, k) {
    /* k<0 变深（混黑）、k>0 变浅（混白），|k| ≤ 1 */
    const c = hex2rgb(hex);
    const t = k < 0 ? 0 : 255;
    const p = Math.abs(k);
    return rgb2hex(c.map((v) => v + (t - v) * p));
  }
  function buildColors(classes, subsOf) {
    const map = {};
    classes.forEach((cls, ci) => {
      const base = BASES[ci % BASES.length];
      const subs = subsOf[cls];
      subs.forEach((sub, si) => {
        if (subs.length === 1) { map[cls + '|' + sub] = base; return; }
        /* 从浅到深排：浅色给第一个亚类，深色给最后一个 */
        const k = 0.30 - (si / (subs.length - 1)) * 0.58;
        map[cls + '|' + sub] = k >= 0 ? shade(base, k) : shade(base, -k * 0.75);
      });
    });
    return map;
  }

  /* ---------------- 解析 ---------------- */
  function parseRows(rows) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (t.length < 2) throw new Error('至少要有表头 + 1 行数据');
    const head = t[0].map((c) => String(c == null ? '' : c).trim());
    const find = (re) => head.findIndex((h) => re.test(h));

    let iName = find(/^(metabolit|liquid|lipid|物质|代谢|feature|id)/i);
    let iClass = find(/^(class|大类|类别)$/i);
    let iSub = find(/^(sub\s*class|subclass|亚类|小类)$/i);
    let iY = find(/log2\s*fc|log.?fc|fold/i);
    let iP = find(/^p\s*-?\s*(value|val)$|pvalue|^p$|p值/i);

    /* 退化：按位置取 名称 / 大类 / 亚类 / Y / P */
    if (iName < 0) iName = 0;
    if (iClass < 0) iClass = 1;
    if (iSub < 0) iSub = 2;
    if (iY < 0) iY = 3;
    if (iP < 0) iP = 4;

    const rowsOut = [];
    let skipped = 0;
    for (let i = 1; i < t.length; i++) {
      const r = t[i];
      if (!isNum(r[iY]) || !isNum(r[iP])) { skipped++; continue; }
      const cls = (r[iClass] == null ? '' : String(r[iClass]).trim()) || '未分类';
      const sub = (r[iSub] == null ? '' : String(r[iSub]).trim()) || cls;
      rowsOut.push({
        name: (r[iName] == null ? '' : String(r[iName]).trim()),
        cls: cls, sub: sub, y: num(r[iY]), p: num(r[iP]),
      });
    }
    if (!rowsOut.length) throw new Error('没有可用的数值行（需要 log2FC 与 P 值两列）');

    const classes = [];
    rowsOut.forEach((r) => { if (classes.indexOf(r.cls) < 0) classes.push(r.cls); });
    const subsOf = {};
    classes.forEach((c) => { subsOf[c] = []; });
    rowsOut.forEach((r) => { if (subsOf[r.cls].indexOf(r.sub) < 0) subsOf[r.cls].push(r.sub); });

    const ys = rowsOut.map((r) => r.y), ps = rowsOut.map((r) => r.p);
    return {
      rows: rowsOut, classes: classes, subsOf: subsOf,
      n: rowsOut.length, skipped: skipped,
      ymin: Math.min.apply(null, ys), ymax: Math.max.apply(null, ys),
      pmin: Math.min.apply(null, ps), pmax: Math.max.apply(null, ps),
      cols: { name: head[iName], cls: head[iClass], sub: head[iSub], y: head[iY], p: head[iP] },
    };
  }

  /* ---------------- 泳道内抖动 + 纵向避让 ---------------- */
  function layoutX(data, style) {
    const seed = 20261130;
    const rand = rng(seed);
    const jit = Math.max(0, Math.min(0.48, style.jitter == null ? 0.36 : +style.jitter));
    const xs = data.rows.map((r) => {
      const gi = data.classes.indexOf(r.cls);
      return gi + 0.5 + (rand() * 2 - 1) * jit;
    });
    /* 纵向过近的点横向推开（数据单位：1 = 一个泳道） */
    const span = (data.ymax - data.ymin) || 1;
    const yTol = span * 0.055;
    const minDx = 0.16;
    for (let it = 0; it < 240; it++) {
      let moved = false;
      for (let a = 0; a < xs.length; a++) {
        for (let b = a + 1; b < xs.length; b++) {
          if (data.rows[a].cls !== data.rows[b].cls) continue;
          if (Math.abs(data.rows[a].y - data.rows[b].y) >= yTol) continue;
          const d = xs[b] - xs[a];
          if (Math.abs(d) >= minDx) continue;
          const push = (minDx - Math.abs(d)) / 2 + 1e-3;
          const s = Math.abs(d) < 1e-9 ? (rand() > 0.5 ? 1 : -1) : (d >= 0 ? 1 : -1);
          xs[a] -= push * s; xs[b] += push * s;
          moved = true;
        }
      }
      for (let i = 0; i < xs.length; i++) {
        const gi = data.classes.indexOf(data.rows[i].cls);
        xs[i] = Math.max(gi + 0.07, Math.min(gi + 0.93, xs[i]));
      }
      if (!moved) break;
    }
    return xs;
  }

  /* ---------------- 面积 → 半径 ---------------- */
  function radiusOf(p, data, style) {
    const mode = style.sizeMode || 'p';
    const smin = +style.sizeMin || 22, smax = +style.sizeMax || 220;
    let f;
    if (mode === 'fixed') f = 0.55;
    else if (mode === 'neglog') {
      const lo = -Math.log10(Math.max(data.pmax, 1e-300));
      const hi = -Math.log10(Math.max(data.pmin, 1e-300));
      f = hi > lo ? ((-Math.log10(Math.max(p, 1e-300))) - lo) / (hi - lo) : 0.5;
    } else {
      const lo = data.pmin, hi = data.pmax;
      f = hi > lo ? (p - lo) / (hi - lo) : 0.5;
    }
    const area = smin + Math.max(0, Math.min(1, f)) * (smax - smin);
    /* SVG 半径：面积以 pt^2 记，1pt ≈ 1.33px，此处按直径折半换算 */
    return Math.sqrt(area / Math.PI) * 1.35;
  }

  /* 类别排列顺序：数据里首次出现的顺序 / 字母序 / 组内均值从高到低 */
  function orderClasses(data, mode) {
    const arr = data.classes.slice();
    if (mode === 'alpha') arr.sort((a, b) => String(a).localeCompare(String(b)));
    else if (mode === 'ymean') {
      const mean = {};
      arr.forEach((c) => { mean[c] = 0; });
      data.rows.forEach((r) => { mean[r.cls] += r.y; });
      arr.forEach((c) => { mean[c] /= Math.max(1, data.rows.filter((r) => r.cls === c).length); });
      arr.sort((a, b) => mean[b] - mean[a]);
    }
    return arr;
  }

  /* ---------------- 出图 ---------------- */
  function render(data, stIn) {
    const st = Object.assign({}, DEFAULT_STYLE, stIn || {});
    const W = Math.max(420, +st.width || 820), H = Math.max(340, +st.height || 560);
    const font = st.font || 'Arial';
    const showLegend = st.legend !== false;
    const CLS = orderClasses(data, st.order);
    const colorMap = st.palette === 'rainbow' ? null : buildColors(CLS, data.subsOf);
    const qual = {};
    let qi = 0;
    CLS.forEach((c) => data.subsOf[c].forEach((s) => { qual[c + '|' + s] = QUAL[qi++ % QUAL.length]; }));
    const colorOf = (cls, sub) => (colorMap ? (colorMap[cls + '|' + sub] || '#888') : (qual[cls + '|' + sub] || '#888'));

    const ml = 62, mb = 52;
    const titleSpace = st.title ? 34 : 16;
    const legendW = showLegend ? (st.sizeLegend !== false ? 132 : 96) : 20;
    const L = ml, R = W - legendW, Tp = titleSpace + 8, Bt = H - mb;

    const yPad = (data.ymax - data.ymin) * 0.14 || 0.05;
    const y0 = data.ymin - yPad, y1 = data.ymax + yPad;
    const X = (v) => L + (v / CLS.length) * (R - L);
    const Y = (v) => Bt - (v - y0) / ((y1 - y0) || 1) * (Bt - Tp);

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(font)) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#fff"/>');

    /* 网格 */
    const yt = ticksOf(y0, y1, 6);
    if (st.grid) {
      yt.ticks.forEach((v) => {
        out.push('<line x1="' + L + '" y1="' + r2(Y(v)) + '" x2="' + R + '" y2="' + r2(Y(v))
          + '" stroke="#eef0f4" stroke-width="0.9"/>');
      });
    }

    /* 泳道分隔线 */
    if (st.divider) {
      for (let k = 1; k < CLS.length; k++) {
        out.push('<line x1="' + r2(X(k)) + '" y1="' + (Tp - 8) + '" x2="' + r2(X(k)) + '" y2="' + (Bt + 8)
          + '" stroke="#c8ccd4" stroke-width="0.8"/>');
      }
    }
    /* 零线 */
    if (st.zeroLine && y0 < 0 && y1 > 0) {
      out.push('<line x1="' + L + '" y1="' + r2(Y(0)) + '" x2="' + R + '" y2="' + r2(Y(0))
        + '" stroke="#b0b0b0" stroke-width="0.8" stroke-dasharray="3 3"/>');
    }

    /* 轴 */
    const ax = st.axisColor || '#7f7f7f';
    out.push('<line x1="' + L + '" y1="' + Bt + '" x2="' + R + '" y2="' + Bt + '" stroke="' + esc(ax) + '" stroke-width="1"/>');
    out.push('<line x1="' + L + '" y1="' + Tp + '" x2="' + L + '" y2="' + Bt + '" stroke="' + esc(ax) + '" stroke-width="1"/>');

    const ls = +st.labelSize || 10;
    yt.ticks.forEach((v) => {
      out.push('<line x1="' + (L - 4) + '" y1="' + r2(Y(v)) + '" x2="' + L + '" y2="' + r2(Y(v))
        + '" stroke="' + esc(ax) + '" stroke-width="0.8"/>');
      out.push(T(L - 8, Y(v) + ls * 0.35, fmt(v, yt.step), { size: ls, font: font, fill: '#555', anchor: 'end' }));
    });
    /* 类别标签 */
    CLS.forEach((c, i) => {
      out.push(T(X(i + 0.5), Bt + ls * 1.9, c, {
        size: ls + 0.6, font: font, fill: '#333', anchor: 'middle',
      }));
    });

    if (st.xlab) out.push(T((L + R) / 2, H - 12, st.xlab, { size: 10.5, font: font, fill: '#333', anchor: 'middle' }));
    if (st.ylab) {
      out.push('<text x="16" y="' + r2((Tp + Bt) / 2) + '" font-family="' + esc(fam(font))
        + '" font-size="10.5" fill="#333" text-anchor="middle" transform="rotate(-90 16 '
        + r2((Tp + Bt) / 2) + ')">' + esc(st.ylab) + '</text>');
    }

    /* 气泡 */
    const xs = layoutX({ rows: data.rows, classes: CLS, ymin: data.ymin, ymax: data.ymax }, st);
    const op = Math.max(0.2, Math.min(1, st.opacity == null ? 0.95 : +st.opacity));
    data.rows.forEach((r, i) => {
      const rr = radiusOf(r.p, data, st);
      out.push('<circle cx="' + r2(X(xs[i])) + '" cy="' + r2(Y(r.y)) + '" r="' + r2(rr)
        + '" fill="' + esc(colorOf(r.cls, r.sub)) + '" fill-opacity="' + op
        + '" stroke="#fff" stroke-width="0.9">'
        + '<title>' + esc(r.name + ' · ' + r.cls + ' / ' + r.sub + ' · log2FC=' + r.y + ' · P=' + r.p) + '</title></circle>');
      if (st.showVal) {
        out.push(T(X(xs[i]), Y(r.y) + (st.valSize || 8) * 0.34, String(Math.round(r.y * 1000) / 1000), {
          size: +st.valSize || 8, font: font, fill: '#ffffff', anchor: 'middle', weight: '600',
        }));
      }
    });

    /* 图例：Class + Sub Class */
    if (showLegend) {
      const lgx = R + 16;
      let ly = Tp + 8;
      const fs = +st.legendSize || 10;
      CLS.forEach((c) => {
        out.push(T(lgx, ly, c, { size: fs, font: font, fill: '#2f3542', weight: '700' }));
        ly += fs * 1.7;
        data.subsOf[c].forEach((s) => {
          out.push('<circle cx="' + r2(lgx + 4) + '" cy="' + r2(ly - 3.2) + '" r="4" fill="'
            + esc(colorOf(c, s)) + '"/>');
          out.push(T(lgx + 13, ly, s, { size: fs, font: font, fill: '#4a5262' }));
          ly += fs * 1.62;
        });
        ly += 4;
      });

      /* 尺寸图例 */
      if (st.sizeLegend !== false) {
        const ticks = [data.pmin, (data.pmin + data.pmax) / 3, (data.pmin + data.pmax) * 2 / 3, data.pmax];
        let sy = Math.max(ly + 16, Bt - 96);
        out.push(T(lgx, sy, 'P-value', { size: fs, font: font, fill: '#2f3542', weight: '700' }));
        sy += fs * 1.9;
        ticks.forEach((p) => {
          const rr = radiusOf(p, data, st);
          out.push('<circle cx="' + r2(lgx + 5) + '" cy="' + r2(sy - 3.4) + '" r="' + r2(rr)
            + '" fill="#6e6e6e" fill-opacity="' + op + '" stroke="#fff" stroke-width="0.6"/>');
          out.push(T(lgx + 16, sy, (p < 1e-3 ? p.toExponential(1) : p.toFixed(3)), {
            size: fs - 0.6, font: font, fill: '#4a5262',
          }));
          sy += Math.max(rr * 2, 13) + 6;
        });
      }
    }

    if (st.title) {
      out.push(T(W / 2, 26, st.title, {
        size: +st.titleSize || 15, font: font, fill: st.titleColor || '#1c2230',
        anchor: 'middle', weight: st.titleBold ? '700' : '400',
      }));
    }
    out.push('</svg>');
    return out.join('');
  }

  function toCsv(data) {
    const out = [['Metabolites', 'Class', 'Sub Class', 'log2FC', 'Pvalue'].join(',')];
    data.rows.forEach((r) => out.push([r.name, r.cls, r.sub, r.y, r.p].join(',')));
    return '\ufeff' + out.join('\n');
  }

  root.GBC = {
    DEFAULT_STYLE: DEFAULT_STYLE, PALETTE_NAMES: PALETTE_NAMES,
    parseRows: parseRows, render: render, toCsv: toCsv,
  };
})(typeof window !== 'undefined' ? window : this);
