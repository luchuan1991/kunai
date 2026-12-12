/* 平行坐标图内核
 *
 * 输入：首列组别（字符或数值），其余列为数值维度（≥2）。
 * 出图：每个维度一根垂直轴，各自按 min-max 归一到同一高度；每条样本一行折线
 *       穿过所有轴，按组别着色。轴顶标维度名，每根轴带自己的原始刻度。
 *
 * 口径
 * ----
 * 1. 各维度独立归一：y_norm = (v - min) / (max - min)，再映射到轴高。
 *    不同量纲的指标放在同一高度上比较，读的是"相对位置"而非绝对数值。
 * 2. 折线按数据行顺序逐条画，透明叠出密度；某一维缺值的行整条跳过。
 * 3. 颜色按组别取自配色表，图例列出各组；无组别列时全用第一色。
 * 4. fig() 返回纯 SVG 字符串，交给 VExport 出 PNG / PDF / TIFF。
 */
(function (root) {
  'use strict';

  const PALETTES = {
    set1: ['#e41a1c', '#377eb8', '#4daf4a', '#984ea3', '#ff7f00', '#a65628', '#f781bf', '#999999'],
    set2: ['#66c2a5', '#fc8d62', '#8da0cb', '#e78ac3', '#a6d854', '#ffd92f', '#e5c494', '#b3b3b3'],
    dark: ['#1f77b4', '#d62728', '#2ca02c', '#9467bd', '#ff7f0e', '#8c564b', '#e377c2', '#7f7f7f'],
    pastel: ['#fb8072', '#80b1d3', '#b3de69', '#fccde5', '#bc80bd', '#ccebc5', '#ffed6f', '#8dd3c7'],
    classics: ['#e31a1c', '#1f78b4', '#33a02c', '#ff7f00', '#6a3d9a', '#b15928', '#a6cee3', '#b2df8a'],
  };
  const PALETTE_NAMES = {
    set1: 'Set1（明亮八色）', set2: 'Set2（柔和八色）', dark: 'Dark（深色）',
    pastel: 'Pastel（粉彩）', classics: 'Classics（经典）',
  };
  const DEFAULT_STYLE = {
    width: 900, height: 560,
    title: '', font: 'Arial', titleSize: 14, titleColor: '#1c2230', titleBold: false,
    xlab: '', ylab: '',            /* 平行坐标通常不需要全局轴标题 */
    axisColor: '#4d4d4d', labelColor: '#333333', labelSize: 11, axisTitleSize: 12,
    legend: true, legendSize: 11,
    palette: 'set1', opacity: 0.35, lw: 1.2,
    grid: false, axisTicks: 5,
    colors: null,                  /* 可为每组单独指定颜色，覆盖 palette */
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
      + ' font-family="' + esc(fam(o.font)) + '" font-size="' + (o.size || 11) + '"'
      + ' fill="' + (o.fill || '#333') + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + (o.rotate ? ' transform="rotate(' + o.rotate + ' ' + (+x).toFixed(1) + ' ' + (+y).toFixed(1) + ')"' : '')
      + '>' + esc(s) + '</text>';
  }
  function niceStep(span, target) {
    if (!(span > 0)) return 1;
    const raw = span / Math.max(1, target);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const f = raw / mag;
    return mag * (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10);
  }
  function ticksOf(lo, hi, target) {
    if (!(hi > lo)) { hi = lo + 1; }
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
  function isNum(v) { return v != null && String(v).trim() !== '' && isFinite(parseFloat(v)); }

  /* ---------------- 解析 ---------------- */
  function parseRows(rows) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (t.length < 3) throw new Error('至少要有表头 + 2 行数据');
    const head = t[0].map((c) => String(c == null ? '' : c).trim());
    const body = t.slice(1);
    /* 判定首行是否表头：数值列的表头通常不是纯数字 */
    const numericHead = head.filter((h) => h !== '' && isFinite(parseFloat(h))).length;
    let names = head.slice(), start = 1;
    let dimNames, dimCols;
    if (numericHead <= 1) {
      /* 首行是表头：第一列分组，其余数值维度 */
      dimNames = head.slice(1);
      dimCols = head.map((__, i) => i).slice(1);
    } else {
      /* 首行是数据：自动生成列名 */
      const n = head.length;
      dimNames = Array.from({ length: n - 1 }, (__, i) => 'V' + (i + 1));
      dimCols = Array.from({ length: n - 1 }, (__, i) => i + 1);
      start = 0;
    }
    if (dimCols.length < 2) throw new Error('数值维度至少需要 2 列（首列为分组）');

    const samples = [];
    const groups = [];
    for (let i = start; i < t.length; i++) {
      const r = t[i];
      const vals = dimCols.map((c) => (isNum(r[c]) ? parseFloat(r[c]) : NaN));
      if (vals.some((v) => !isFinite(v))) continue;
      const g = String(r[0] == null || String(r[0]).trim() === '' ? '未分组' : r[0]).trim();
      if (groups.indexOf(g) < 0) groups.push(g);
      samples.push({ g: g, v: vals });
    }
    if (samples.length < 2) throw new Error('有效的数值样本只有 ' + samples.length + ' 行');

    const mins = dimCols.map((__, k) => Math.min.apply(null, samples.map((s) => s.v[k])));
    const maxs = dimCols.map((__, k) => Math.max.apply(null, samples.map((s) => s.v[k])));
    return {
      names: dimNames, dims: dimCols.length, samples: samples, n: samples.length,
      groups: groups, mins: mins, maxs: maxs,
    };
  }

  /* ---------------- 出图 ---------------- */
  function render(data, stIn) {
    const st = Object.assign({}, DEFAULT_STYLE, stIn || {});
    const W = Math.max(400, +st.width || 900), H = Math.max(320, +st.height || 560);
    const font = st.font || 'Arial';
    const D = data.dims, n = data.samples.length;
    const showLegend = st.legend !== false;
    const op = Math.max(0.03, Math.min(1, st.opacity == null ? 0.35 : +st.opacity));
    const lw = +st.lw || 1.2;

    const ml = 54, mr = showLegend ? 132 : 34, mt = (st.title ? 52 : 40), mb = 46;
    const L = ml, R = W - mr, Tp = mt, Bt = H - mb;
    const stepX = D > 1 ? (R - L) / (D - 1) : 0;
    const xs = Array.from({ length: D }, (__, k) => L + k * stepX);
    const yOf = (k, v) => {
      const lo = data.mins[k], hi = data.maxs[k];
      const f = (v - lo) / ((hi - lo) || 1);
      return Bt - f * (Bt - Tp);
    };

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H + '" viewBox="0 0 ' + W + ' ' + H
      + '" font-family="' + esc(fam(font)) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#fff"/>');

    /* 背景水平网格（可选，仅作视觉参考） */
    if (st.grid) {
      for (let t = 0; t <= 4; t++) {
        const yy = Tp + (Bt - Tp) * t / 4;
        out.push('<line x1="' + L + '" y1="' + yy.toFixed(1) + '" x2="' + R + '" y2="' + yy.toFixed(1)
          + '" stroke="' + esc(st.gridColor || '#eef0f4') + '" stroke-width="0.8"/>');
      }
    }

    /* 颜色表：自定义 colors 覆盖 palette */
    const pal = PALETTES[st.palette] || PALETTES.set1;
    const colorOf = (g) => {
      const gi = data.groups.indexOf(g);
      if (st.colors && st.colors[gi]) return st.colors[gi];
      return pal[gi % pal.length];
    };

    /* 折线：逐条样本画，透明叠加 */
    data.samples.forEach((s) => {
      const col = colorOf(s.g);
      const pts = s.v.map((v, k) => xs[k].toFixed(1) + ' ' + yOf(k, v).toFixed(1)).join(' L');
      out.push('<path d="M' + pts + '" fill="none" stroke="' + esc(col) + '" stroke-width="' + lw
        + '" stroke-opacity="' + op + '" stroke-linejoin="round" stroke-linecap="round"/>');
    });

    /* 轴、刻度、维度名 */
    const axCol = st.axisColor || '#4d4d4d';
    const tSize = +st.labelSize || 11;
    data.names.forEach((nm, k) => {
      const X = xs[k];
      out.push('<line x1="' + X.toFixed(1) + '" y1="' + Tp + '" x2="' + X.toFixed(1) + '" y2="' + Bt
        + '" stroke="' + esc(axCol) + '" stroke-width="1.2"/>');
      const tk = ticksOf(data.mins[k], data.maxs[k], +st.axisTicks || 5);
      tk.ticks.forEach((v) => {
        const Y = yOf(k, v);
        out.push('<line x1="' + (X - 4) + '" y1="' + Y.toFixed(1) + '" x2="' + (X + 4) + '" y2="' + Y.toFixed(1)
          + '" stroke="' + esc(axCol) + '" stroke-width="0.9"/>');
        /* 只在首尾两根轴标刻度数字，中间轴省略避免拥挤（截图口径） */
        if (k === 0 || k === D - 1) {
          out.push(T(X + (k === 0 ? -8 : 8), Y + tSize * 0.35, fmt(v, tk.step),
            { size: tSize, font: font, fill: st.labelColor, anchor: k === 0 ? 'end' : 'start' }));
        }
      });
      /* 维度名：倾斜 35° 放在轴顶，避免长列名（如 bill_length_mm）溢出左边距 */
      out.push(T(X + 2, Tp - 12, nm, {
        size: +st.axisTitleSize || 12, font: font, fill: '#222', anchor: 'start', rotate: -35,
      }));
    });

    /* 图例 */
    if (showLegend) {
      const lx = R + 28, ly0 = Tp + 10, gap = Math.max(26, tSize + 14);
      data.groups.forEach((g, i) => {
        const cy = ly0 + i * gap;
        out.push('<line x1="' + lx + '" y1="' + cy + '" x2="' + (lx + 24) + '" y2="' + cy
          + '" stroke="' + esc(colorOf(g)) + '" stroke-width="' + Math.max(2, lw + 0.8) + '" stroke-opacity="1"/>');
        out.push(T(lx + 32, cy + tSize * 0.35, g, { size: +st.legendSize || tSize, font: font, fill: st.labelColor }));
      });
    }

    if (st.title) {
      out.push(T(W / 2, 24, st.title, {
        size: +st.titleSize || 14, font: font, fill: st.titleColor || '#1c2230',
        anchor: 'middle', weight: st.titleBold ? '700' : '',
      }));
    }
    out.push('</svg>');
    return out.join('');
  }

  function toCsv(data) {
    const out = [];
    out.push(['_group'].concat(data.names).join(','));
    data.samples.forEach((s) => out.push([s.g].concat(s.v).join(',')));
    return '\ufeff' + out.join('\n');
  }

  root.PAR = {
    DEFAULT_STYLE: DEFAULT_STYLE, PALETTES: PALETTES, PALETTE_NAMES: PALETTE_NAMES,
    parseRows: parseRows, render: render, toCsv: toCsv,
  };
})(typeof window !== 'undefined' ? window : this);
