/* 泳道图（治疗时间线）出图：横向堆叠条 + 结局形状 + 状态标记（纯 SVG，无依赖）
 *
 * 输入三张表（都来自页面，第一张必需）：
 *   表1 patient, duration, treatment   → 每段治疗一条彩色条，按患者累加成泳道
 *   表2 patient, outcome               → 在条形末端画形状，表示结局/当前状态
 *   表3 patient, time, status          → 在时间点画形状，表示某个事件（如是否接受治疗）
 *
 * 本文件只做「按患者聚合 → 排序 → 排版」，不做统计推断。
 */
(function (root) {
  'use strict';

  const DEFAULT_STYLE = {
    width: 1180,
    height: 900,
    barHeight: 0.68,      // 条高占行高的比例
    markerSize: 4.5,      // 表2/表3 形状半径
    fontSize: 11,
    axisSize: 11,
    titleSize: 18,
    title: '',
    sortBy: 'total',      // total=总时长降序 | input=输入顺序 | label=患者名
    showLegend: true,
    legendSize: 10,
    grid: true,
    xLabel: 'Duration (Year)',
    yLabel: '',
    font: 'Arial',
    background: '#FFFFFF',
    palette: ['#A8C4E5', '#2F4858', '#A8E6CF', '#F3B7B7', '#C7B8EA', '#F6D6A8', '#9FD3C7', '#B0B7C3'],
    outcomeShapes: ['circle', 'square', 'triangle'],
    statusShapes: ['circle', 'diamond', 'cross'],
    outcomeColors: ['#F2C33C', '#D6403A', '#4C9A2A'],
    statusColors: ['#D6403A', '#2C5F9E', '#7A6CE0'],
    labelColor: '#333333',
    showValues: false,
    margins: { left: 64, right: 196, top: 24, bottom: 54 },
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function family(f) { return '"' + (f || 'Arial') + '", "Microsoft YaHei", "PingFang SC", sans-serif'; }
  function r1(v) { return Math.round(v * 10) / 10; }
  function T(x, y, text, o) {
    o = o || {};
    return '<text x="' + r1(x) + '" y="' + r1(y) + '"'
      + ' font-family="' + esc(family(o.font)) + '" font-size="' + (o.size || 11) + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + ' fill="' + esc(o.fill || '#333') + '"'
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + '>' + esc(text) + '</text>';
  }

  /* 形状：circle / square / triangle / diamond / cross / star */
  function shape(kind, cx, cy, r, fill, stroke) {
    const s = stroke ? ' stroke="' + esc(stroke) + '" stroke-width="0.8"' : '';
    if (kind === 'square') {
      return '<rect x="' + r1(cx - r * 0.86) + '" y="' + r1(cy - r * 0.86) + '" width="' + r1(r * 1.72)
        + '" height="' + r1(r * 1.72) + '" fill="' + fill + '"' + s + '/>';
    }
    if (kind === 'triangle') {
      return '<polygon points="' + r1(cx) + ',' + r1(cy - r * 1.1) + ' ' + r1(cx + r * 1.05) + ','
        + r1(cy + r * 0.8) + ' ' + r1(cx - r * 1.05) + ',' + r1(cy + r * 0.8) + '" fill="' + fill + '"' + s + '/>';
    }
    if (kind === 'diamond') {
      return '<polygon points="' + r1(cx) + ',' + r1(cy - r * 1.15) + ' ' + r1(cx + r * 1.0) + ',' + r1(cy)
        + ' ' + r1(cx) + ',' + r1(cy + r * 1.15) + ' ' + r1(cx - r * 1.0) + ',' + r1(cy) + '" fill="' + fill + '"' + s + '/>';
    }
    if (kind === 'cross') {
      const w = r * 0.42;
      return '<path d="M' + r1(cx - w) + ' ' + r1(cy - r) + 'L' + r1(cx + w) + ' ' + r1(cy - r)
        + 'L' + r1(cx + w) + ' ' + r1(cy - w) + 'L' + r1(cx + r) + ' ' + r1(cy - w)
        + 'L' + r1(cx + r) + ' ' + r1(cy + w) + 'L' + r1(cx + w) + ' ' + r1(cy + w)
        + 'L' + r1(cx + w) + ' ' + r1(cy + r) + 'L' + r1(cx - w) + ' ' + r1(cy + r)
        + 'L' + r1(cx - w) + ' ' + r1(cy + w) + 'L' + r1(cx - r) + ' ' + r1(cy + w)
        + 'L' + r1(cx - r) + ' ' + r1(cy - w) + 'L' + r1(cx - w) + ' ' + r1(cy - w) + 'Z" fill="' + fill + '"/>';
    }
    if (kind === 'star') {
      const pts = [];
      for (let i = 0; i < 10; i++) {
        const rr = i % 2 ? r * 0.45 : r;
        const a = -Math.PI / 2 + i * Math.PI / 5;
        pts.push(r1(cx + rr * Math.cos(a)) + ',' + r1(cy + rr * Math.sin(a)));
      }
      return '<polygon points="' + pts.join(' ') + '" fill="' + fill + '"' + s + '/>';
    }
    return '<circle cx="' + r1(cx) + '" cy="' + r1(cy) + '" r="' + r1(r) + '" fill="' + fill + '"' + s + '/>';
  }

  function niceTicks(min, max, n) {
    n = n || 5;
    if (!isFinite(min) || !isFinite(max) || min === max) { min = 0; max = (max || 1) * 1.2; }
    const raw = (max - min) / n;
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const k = raw / mag;
    const step = (k >= 7.5 ? 10 : k >= 3.5 ? 5 : k >= 1.5 ? 2 : 1) * mag;
    const lo = 0, hi = Math.ceil(max / step) * step;
    const ticks = [];
    for (let v = lo; v <= hi + step / 2; v += step) ticks.push(Math.abs(v) < 1e-9 ? 0 : v);
    return { ticks, lo, hi, step };
  }
  function fmtNum(v, step) {
    if (step >= 1) return String(Math.round(v));
    return v.toFixed(step >= 0.1 ? 1 : 2);
  }

  /* 三张表 → 按患者聚合。
   * rows1/rows2/rows3 都是 [ [col0, col1, col2], ... ]（已去掉表头）。 */
  function build(rows1, rows2, rows3) {
    const order = [];
    const byPatient = new Map();
    rows1.forEach((r) => {
      const p = String(r[0] == null ? '' : r[0]).trim();
      const d = Number(String(r[1] == null ? '' : r[1]).replace(/,/g, ''));
      if (!p || !isFinite(d)) return;
      if (!byPatient.has(p)) {
        byPatient.set(p, { patient: p, segments: [], total: 0, outcome: null, marks: [] });
        order.push(p);
      }
      const rec = byPatient.get(p);
      rec.segments.push({ duration: d, treatment: String(r[2] == null ? '' : r[2]).trim() || 'Treatment' });
      rec.total += d;
    });

    (rows2 || []).forEach((r) => {
      const p = String(r[0] == null ? '' : r[0]).trim();
      const rec = byPatient.get(p);
      if (rec) rec.outcome = String(r[1] == null ? '' : r[1]).trim() || null;
    });
    (rows3 || []).forEach((r) => {
      const p = String(r[0] == null ? '' : r[0]).trim();
      const t = Number(String(r[1] == null ? '' : r[1]).replace(/,/g, ''));
      const rec = byPatient.get(p);
      if (rec && isFinite(t)) rec.marks.push({ time: t, status: String(r[2] == null ? '' : r[2]).trim() || 'event' });
    });

    const patients = order.map((p) => byPatient.get(p));
    const treatments = [];
    const outcomes = [];
    const statuses = [];
    patients.forEach((pt) => {
      pt.segments.forEach((s) => { if (!treatments.includes(s.treatment)) treatments.push(s.treatment); });
      if (pt.outcome && !outcomes.includes(pt.outcome)) outcomes.push(pt.outcome);
      pt.marks.forEach((m) => { if (!statuses.includes(m.status)) statuses.push(m.status); });
    });

    /* 治疗按名称排序（TreatmentA/B/C），配色才不会随数据里的出现次序漂移 */
    treatments.sort((a, b) => a.localeCompare(b, 'en'));

    return {
      patients, treatments, outcomes, statuses,
      maxTotal: Math.max.apply(null, patients.map((p) => p.total).concat([1])),
      maxMark: Math.max.apply(null, [0].concat(patients.map((p) => Math.max.apply(null, [0].concat(p.marks.map((m) => m.time)))))),
      nPatients: patients.length,
      nSegments: patients.reduce((a, p) => a + p.segments.length, 0),
    };
  }

  function sortedPatients(data, sortBy) {
    const arr = data.patients.slice();
    if (sortBy === 'input') return arr;
    if (sortBy === 'label') return arr.sort((a, b) => String(a.patient).localeCompare(String(b.patient), 'zh'));
    return arr.sort((a, b) => b.total - a.total);   // 总时长降序：长的在上，短的在下
  }

  function render(data, style) {
    style = Object.assign({}, DEFAULT_STYLE, style || {});
    const pts = sortedPatients(data, style.sortBy);
    const W = Math.max(480, Number(style.width) || 1180);
    const H = Math.max(300, Number(style.height) || 900);
    const m = Object.assign({}, DEFAULT_STYLE.margins, style.margins || {});
    const legendW = style.showLegend ? m.right : 20;
    const head = '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '">';
    if (!pts.length) return head + '<rect width="' + W + '" height="' + H + '" fill="' + esc(style.background) + '"/></svg>';

    const titleH = style.title ? 34 : 0;
    const plotX = m.left;
    const plotY = m.top + titleH;
    const plotW = W - m.left - legendW;
    const plotH = H - plotY - m.bottom;
    const rowH = plotH / pts.length;
    const barH = rowH * style.barHeight;

    const tk = niceTicks(0, Math.max(data.maxTotal, data.maxMark) * 1.04, 6);
    const X = (v) => plotX + (v / tk.hi) * plotW;

    const p = [];
    p.push(head);
    p.push('<rect width="' + W + '" height="' + H + '" fill="' + esc(style.background) + '"/>');
    if (style.title) p.push(T(W / 2, 24, style.title, { size: style.titleSize, weight: 600, anchor: 'middle', font: style.font }));

    /* 网格 + x 刻度 */
    tk.ticks.forEach((t) => {
      const x = X(t);
      if (style.grid && t > 0) {
        p.push('<line x1="' + r1(x) + '" y1="' + r1(plotY) + '" x2="' + r1(x) + '" y2="' + r1(plotY + plotH)
          + '" stroke="#EAEAEA" stroke-width="0.8"/>');
      }
      p.push(T(x, plotY + plotH + 18, fmtNum(t, tk.step), { size: style.axisSize, anchor: 'middle', fill: '#555', font: style.font }));
    });
    p.push(T(plotX + plotW / 2, plotY + plotH + 40, style.xLabel, { size: style.axisSize + 1, anchor: 'middle', fill: '#333', font: style.font }));
    if (style.yLabel) {
      p.push('<text x="16" y="' + r1(plotY + plotH / 2) + '" font-family="' + esc(family(style.font))
        + '" font-size="' + (style.axisSize + 1) + '" fill="#333" text-anchor="middle" transform="rotate(-90 16 '
        + r1(plotY + plotH / 2) + ')">' + esc(style.yLabel) + '</text>');
    }

    /* 泳道 */
    pts.forEach((pt, i) => {
      const yTop = plotY + rowH * i;
      const cy = yTop + rowH / 2;
      const yBar = cy - barH / 2;
      p.push(T(plotX - 8, cy + style.fontSize * 0.36, pt.patient, {
        size: style.fontSize, anchor: 'end', fill: style.labelColor, font: style.font,
      }));

      let acc = 0;
      pt.segments.forEach((s) => {
        const x0 = X(acc);
        const x1 = X(acc + s.duration);
        const idx = data.treatments.indexOf(s.treatment);
        const color = style.palette[idx % style.palette.length];
        p.push('<rect x="' + r1(x0) + '" y="' + r1(yBar) + '" width="' + r1(Math.max(x1 - x0, 0.4))
          + '" height="' + r1(barH) + '" fill="' + esc(color) + '"><title>' + esc(pt.patient + ' · '
          + s.treatment + ' · ' + s.duration.toFixed(3) + ' 年') + '</title></rect>');
        acc += s.duration;
      });

      /* 结局：条形末端外侧 */
      if (pt.outcome) {
        const idx = data.outcomes.indexOf(pt.outcome);
        const kind = style.outcomeShapes[idx % style.outcomeShapes.length];
        const color = style.outcomeColors[idx % style.outcomeColors.length];
        p.push(shape(kind, X(pt.total) + style.markerSize + 3, cy, style.markerSize, color, '#FFFFFF'));
      }

      /* 状态点：落在对应时间点的条内 */
      pt.marks.forEach((mk) => {
        const idx = data.statuses.indexOf(mk.status);
        const kind = style.statusShapes[idx % style.statusShapes.length];
        const color = style.statusColors[idx % style.statusColors.length];
        p.push(shape(kind, X(mk.time), cy, style.markerSize * 0.9, color, '#FFFFFF'));
      });
    });

    /* 轴线 */
    p.push('<line x1="' + plotX + '" y1="' + r1(plotY + plotH) + '" x2="' + r1(plotX + plotW) + '" y2="'
      + r1(plotY + plotH) + '" stroke="#333" stroke-width="1"/>');
    p.push('<line x1="' + plotX + '" y1="' + r1(plotY) + '" x2="' + plotX + '" y2="' + r1(plotY + plotH)
      + '" stroke="#333" stroke-width="1"/>');

    /* 图例：三组竖排（治疗 / 结局 / 状态） */
    if (style.showLegend) {
      let lx = W - legendW + 14;
      let ly = plotY + 4;
      const gap = 20;
      const item = (kind, color, text, shapeKind) => {
        const row = (shapeKind
          ? shape(shapeKind, lx + 5, ly - 3.5, 4.2, color, '#888')
          : '<rect x="' + r1(lx + 0.8) + '" y="' + r1(ly - 7.5) + '" width="8.4" height="8.4" fill="' + esc(color) + '"/>')
          + T(lx + 16, ly, text, { size: style.legendSize, fill: '#333', font: style.font });
        ly += gap;
        return row;
      };
      if (data.treatments.length) {
        p.push(T(lx, ly, 'BarGroup', { size: style.legendSize + 1, weight: 600, font: style.font }));
        ly += gap - 2;
        data.treatments.forEach((t, i) => p.push(item(null, style.palette[i % style.palette.length], t, null)));
        ly += 6;
      }
      if (data.outcomes.length) {
        p.push(T(lx, ly, '结局（条末）', { size: style.legendSize + 1, weight: 600, font: style.font }));
        ly += gap - 2;
        data.outcomes.forEach((o, i) => p.push(item(null, style.outcomeColors[i % style.outcomeColors.length], o,
          style.outcomeShapes[i % style.outcomeShapes.length])));
        ly += 6;
      }
      if (data.statuses.length) {
        p.push(T(lx, ly, '状态（时间点）', { size: style.legendSize + 1, weight: 600, font: style.font }));
        ly += gap - 2;
        data.statuses.forEach((s, i) => p.push(item(null, style.statusColors[i % style.statusColors.length], s,
          style.statusShapes[i % style.statusShapes.length])));
      }
    }

    p.push('</svg>');
    return p.join('');
  }

  /* 整理后的长表，供导出核对 */
  function toCsv(data) {
    const head = 'patient,segment,treatment,duration,cumStart,outcome';
    const lines = [head];
    data.patients.forEach((pt) => {
      let acc = 0;
      pt.segments.forEach((s, i) => {
        lines.push([pt.patient, i + 1, s.treatment, s.duration.toFixed(3), acc.toFixed(3), pt.outcome || ''].join(','));
        acc += s.duration;
      });
    });
    return lines.join('\n');
  }

  root.SW = { DEFAULT_STYLE: DEFAULT_STYLE, build: build, render: render, toCsv: toCsv, shape: shape };
})(typeof window !== 'undefined' ? window : globalThis);
