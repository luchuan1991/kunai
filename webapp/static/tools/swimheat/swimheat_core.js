/* 热图泳道图出图：左侧临床注释热图 + 右侧随访线与事件点（纯 SVG，无依赖）
 *
 * 三张表：
 *   表1 患者 + 若干临床列（Gender / Stage / TrBest / Metastasis …）→ 左侧色块热图
 *   表2 患者 + 跟踪总时长 + 最后状态                         → 水平虚线 + 末端标记
 *   表3 患者 + 事件时间 + 事件标签（可重复）                   → 时间点上的形状
 *
 * 与"治疗泳道图"的差别：那张用堆叠条表示治疗区间（要知道每段多长），
 * 这张用一条线 + 散点表示"随访到哪天、期间发生了什么"，信息密度更高、适合患者多的队列。
 */
(function (root) {
  'use strict';

  const DEFAULT_STYLE = {
    width: 1180,
    height: 860,
    cellW: 15,            // 热图格子宽
    cellGap: 2,
    cellH: 0.82,          // 格子高占行高比例
    markerSize: 4.2,
    endShape: 'arrow',    // arrow | circle | square | triangle
    lineStyle: 'dotted',  // dotted | dashed | solid
    lineWidth: 1,
    fontSize: 10,
    axisSize: 11,
    titleSize: 18,
    legendSize: 9.5,
    title: '',
    xLabel: 'Duration (Year)',
    showLegend: true,
    grid: true,
    background: '#FFFFFF',
    font: 'Arial',
    palette: ['#8FB8DE', '#F2A9A0', '#A8D8B9', '#F3D77E', '#C3AEDC', '#F2B77E',
              '#9ED2E8', '#A9E0D0', '#E8A9C6', '#B7C9A8', '#D9C1A0', '#B0B7C3'],
    statusColors: ['#2CA6A4', '#C0392B', '#8A93A6'],
    statusShapes: ['circle', 'square', 'triangle'],
    eventColors: ['#C0392B', '#2C5F9E', '#2CA6A4', '#7A6CE0', '#D68910', '#6B8E23'],
    eventShapes: ['circle', 'square', 'triangle', 'diamond', 'cross', 'star'],
    labelColor: '#333333',
    margins: { left: 62, right: 210, top: 26, bottom: 56 },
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
      + ' font-family="' + esc(family(o.font)) + '" font-size="' + (o.size || 10) + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + ' fill="' + esc(o.fill || '#333') + '"'
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + (o.rotate ? ' transform="rotate(' + r1(o.rotate) + ' ' + r1(x) + ' ' + r1(y) + ')"' : '')
      + '>' + esc(text) + '</text>';
  }

  function shape(kind, cx, cy, r, fill, stroke, strokeW) {
    const s = stroke ? ' stroke="' + esc(stroke) + '" stroke-width="' + (strokeW || 0.8) + '"' : '';
    if (kind === 'square') {
      return '<rect x="' + r1(cx - r * 0.86) + '" y="' + r1(cy - r * 0.86) + '" width="' + r1(r * 1.72)
        + '" height="' + r1(r * 1.72) + '" fill="' + fill + '"' + s + '/>';
    }
    if (kind === 'triangle') {
      return '<polygon points="' + r1(cx) + ',' + r1(cy - r * 1.15) + ' ' + r1(cx + r * 1.1) + ','
        + r1(cy + r * 0.85) + ' ' + r1(cx - r * 1.1) + ',' + r1(cy + r * 0.85) + '" fill="' + fill + '"' + s + '/>';
    }
    if (kind === 'diamond') {
      return '<polygon points="' + r1(cx) + ',' + r1(cy - r * 1.2) + ' ' + r1(cx + r * 1.05) + ',' + r1(cy)
        + ' ' + r1(cx) + ',' + r1(cy + r * 1.2) + ' ' + r1(cx - r * 1.05) + ',' + r1(cy) + '" fill="' + fill + '"' + s + '/>';
    }
    if (kind === 'cross') {
      const w = r * 0.4;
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
        const rr = i % 2 ? r * 0.44 : r * 1.1;
        const a = -Math.PI / 2 + i * Math.PI / 5;
        pts.push(r1(cx + rr * Math.cos(a)) + ',' + r1(cy + rr * Math.sin(a)));
      }
      return '<polygon points="' + pts.join(' ') + '" fill="' + fill + '"' + s + '/>';
    }
    if (kind === 'arrow') {
      return '<path d="M' + r1(cx - r * 1.6) + ' ' + r1(cy) + 'L' + r1(cx) + ' ' + r1(cy)
        + 'M' + r1(cx - r * 0.7) + ' ' + r1(cy - r * 0.7) + 'L' + r1(cx) + ' ' + r1(cy)
        + 'L' + r1(cx - r * 0.7) + ' ' + r1(cy + r * 0.7) + '" fill="none" stroke="' + fill
        + '" stroke-width="' + Math.max(1.1, r * 0.4) + '" stroke-linecap="round"/>';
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
  function fmtNum(v, step) { return step >= 1 ? String(Math.round(v)) : v.toFixed(step >= 0.1 ? 1 : 2); }

  /* ------------------------------ 数据整理 ------------------------------ */
  /* 表头判断：第二列不是数字就当表头。表1 例外——它必须有表头（列名就是图例），
   * 所以表1 一律把首行当列名，表2/表3 才做判断。 */
  function looksLikeHeader(row) {
    const c1 = String(row && row[1] != null ? row[1] : '').trim();
    return c1 !== '' && !/^-?\d/.test(c1);
  }

  function build(rows1, rows2, rows3) {
    // 表1：首行是列名，其余每行一个患者
    const colNames = [];
    const head = rows1[0] || [];
    for (let c = 1; c < head.length; c++) {
      const nm = String(head[c] == null ? '' : head[c]).trim();
      if (nm) colNames.push({ idx: c, name: nm });
    }
    const patients = [];
    const byName = new Map();
    rows1.slice(1).forEach((r) => {
      const p = String(r[0] == null ? '' : r[0]).trim();
      if (!p) return;
      const rec = { patient: p, ann: {}, total: 0, status: null, events: [] };
      colNames.forEach((c) => {
        const v = String(r[c.idx] == null ? '' : r[c.idx]).trim();
        if (v) rec.ann[c.name] = v;
      });
      byName.set(p, rec);
      patients.push(rec);
    });

    // 表2：总时长 + 末次状态
    (rows2 || []).slice(looksLikeHeader((rows2 || [])[0]) ? 1 : 0).forEach((r) => {
      const p = String(r[0] == null ? '' : r[0]).trim();
      const rec = byName.get(p);
      if (!rec) return;
      const t = Number(String(r[1] == null ? '' : r[1]).replace(/,/g, ''));
      if (isFinite(t)) rec.total = t;
      const st = String(r[2] == null ? '' : r[2]).trim();
      if (st) rec.status = st;
    });

    // 表3：事件（同一患者可多次）
    (rows3 || []).slice(looksLikeHeader((rows3 || [])[0]) ? 1 : 0).forEach((r) => {
      const p = String(r[0] == null ? '' : r[0]).trim();
      const rec = byName.get(p);
      if (!rec) return;
      const t = Number(String(r[1] == null ? '' : r[1]).replace(/,/g, ''));
      const lab = String(r[2] == null ? '' : r[2]).trim();
      if (isFinite(t) && lab) rec.events.push({ time: t, label: lab });
    });

    // 每列的类别（按首次出现排序），供图例使用
    const colValues = {};
    const colOrder = colNames.map((c) => c.name);
    colOrder.forEach((nm) => { colValues[nm] = []; });
    patients.forEach((p) => {
      colOrder.forEach((nm) => {
        const v = p.ann[nm];
        if (v && colValues[nm].indexOf(v) < 0) colValues[nm].push(v);
      });
    });

    const statuses = [];
    const events = [];
    patients.forEach((p) => {
      if (p.status && statuses.indexOf(p.status) < 0) statuses.push(p.status);
      p.events.forEach((e) => { if (events.indexOf(e.label) < 0) events.push(e.label); });
    });
    statuses.sort((a, b) => a.localeCompare(b, 'en'));
    events.sort((a, b) => a.localeCompare(b, 'en'));

    return {
      patients, colNames: colOrder, colValues, statuses, events,
      maxTotal: Math.max.apply(null, patients.map((p) => p.total).concat([1])),
      maxEvent: Math.max.apply(null, [0].concat(patients.map((p) =>
        Math.max.apply(null, [0].concat(p.events.map((e) => e.time)))))),
      nPatients: patients.length,
      nEvents: patients.reduce((a, p) => a + p.events.length, 0),
    };
  }

  function sortedPatients(data, sortBy) {
    const arr = data.patients.slice();
    if (sortBy === 'input') return arr;
    if (sortBy === 'label') return arr.sort((a, b) => String(a.patient).localeCompare(String(b.patient), 'zh'));
    return arr.sort((a, b) => b.total - a.total);
  }

  /* ------------------------------ 渲染 ------------------------------ */
  function render(data, style) {
    style = Object.assign({}, DEFAULT_STYLE, style || {});
    const pts = sortedPatients(data, style.sortBy || 'total');
    const W = Math.max(520, Number(style.width) || 1180);
    const H = Math.max(320, Number(style.height) || 860);
    const m = Object.assign({}, DEFAULT_STYLE.margins, style.margins || {});
    const head = '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '">';
    if (!pts.length) return head + '<rect width="' + W + '" height="' + H + '" fill="' + esc(style.background) + '"/></svg>';

    const titleH = style.title ? 34 : 0;
    const legendW = style.showLegend ? m.right : 18;
    const heatW = data.colNames.length * (style.cellW + style.cellGap);
    const heatX = m.left;
    const laneX = heatX + heatW + 10;
    const plotY = m.top + titleH;
    const plotW = W - laneX - legendW;
    const plotH = H - plotY - m.bottom;
    const rowH = plotH / pts.length;
    const cellH = Math.max(2, rowH * style.cellH);

    const tk = niceTicks(0, Math.max(data.maxTotal, data.maxEvent) * 1.04, 6);
    const X = (v) => laneX + (v / tk.hi) * plotW;

    const p = [];
    p.push(head);
    p.push('<rect width="' + W + '" height="' + H + '" fill="' + esc(style.background) + '"/>');
    if (style.title) p.push(T(W / 2, 24, style.title, { size: style.titleSize, weight: 600, anchor: 'middle', font: style.font }));

    /* 网格与 x 轴 */
    tk.ticks.forEach((t) => {
      const x = X(t);
      if (style.grid && t > 0) {
        p.push('<line x1="' + r1(x) + '" y1="' + r1(plotY) + '" x2="' + r1(x) + '" y2="' + r1(plotY + plotH)
          + '" stroke="#F0F0F0" stroke-width="0.8"/>');
      }
      p.push(T(x, plotY + plotH + 18, fmtNum(t, tk.step), { size: style.axisSize, anchor: 'middle', fill: '#555', font: style.font }));
    });
    p.push(T(laneX + plotW / 2, plotY + plotH + 40, style.xLabel, { size: style.axisSize + 1, anchor: 'middle', fill: '#333', font: style.font }));

    /* 热图列名（竖排，紧贴格子顶部） */
    data.colNames.forEach((nm, c) => {
      const x = heatX + c * (style.cellW + style.cellGap) + style.cellW / 2;
      const baseY = plotY - 6;
      let anchor = 'start';
      if (nm.length * style.fontSize * 0.55 > plotY - 4) anchor = 'start';
      p.push(T(x, baseY, nm, { size: style.fontSize, anchor: anchor, fill: '#333', font: style.font, rotate: -90 }));
    });

    /* 逐患者：热图 + 随访线 + 末端 + 事件 */
    pts.forEach((pt, i) => {
      const yTop = plotY + rowH * i;
      const cy = yTop + rowH / 2;
      p.push(T(heatX - 6, cy + style.fontSize * 0.36, pt.patient, {
        size: style.fontSize, anchor: 'end', fill: style.labelColor, font: style.font,
      }));

      /* 热图格子 */
      data.colNames.forEach((nm, c) => {
        const v = pt.ann[nm];
        if (!v) return;
        const vi = data.colValues[nm].indexOf(v);
        const color = style.palette[(c * 3 + vi) % style.palette.length];
        p.push('<rect x="' + r1(heatX + c * (style.cellW + style.cellGap)) + '" y="' + r1(cy - cellH / 2)
          + '" width="' + style.cellW + '" height="' + r1(cellH) + '" fill="' + esc(color) + '"><title>'
          + esc(pt.patient + ' · ' + nm + '：' + v) + '</title></rect>');
      });

      /* 随访线 */
      const x0 = X(0), x1 = X(pt.total || 0);
      const dash = style.lineStyle === 'dotted' ? ' stroke-dasharray="1.6 2.4"'
        : style.lineStyle === 'dashed' ? ' stroke-dasharray="5 3"' : '';
      p.push('<line x1="' + r1(x0) + '" y1="' + r1(cy) + '" x2="' + r1(x1) + '" y2="' + r1(cy)
        + '" stroke="#9AA3B2" stroke-width="' + style.lineWidth + '"' + dash + '/>');

      /* 末端：箭头或按状态映射的形状 */
      if (pt.status) {
        const si = data.statuses.indexOf(pt.status);
        const color = style.statusColors[si % style.statusColors.length];
        const kind = style.endShape === 'arrow' ? 'arrow' : (style.endShape || style.statusShapes[si % style.statusShapes.length]);
        p.push(shape(kind, x1 + (kind === 'arrow' ? style.markerSize * 1.1 : style.markerSize + 1), cy,
          style.markerSize, color, kind === 'arrow' ? null : '#FFFFFF'));
      }

      /* 事件点 */
      pt.events.forEach((ev) => {
        const ei = data.events.indexOf(ev.label);
        const kind = style.eventShapes[ei % style.eventShapes.length];
        const color = style.eventColors[ei % style.eventColors.length];
        p.push(shape(kind, X(ev.time), cy, style.markerSize, color, '#FFFFFF', 0.9));
      });
    });

    /* 坐标轴 */
    p.push('<line x1="' + r1(laneX) + '" y1="' + r1(plotY + plotH) + '" x2="' + r1(laneX + plotW)
      + '" y2="' + r1(plotY + plotH) + '" stroke="#333" stroke-width="1"/>');
    p.push('<line x1="' + r1(laneX) + '" y1="' + r1(plotY) + '" x2="' + r1(laneX) + '" y2="' + r1(plotY + plotH)
      + '" stroke="#333" stroke-width="1"/>');

    /* 图例：先各注释列，再状态，再事件 */
    if (style.showLegend) {
      let lx = W - legendW + 12;
      let ly = plotY + 4;
      const gap = 14;
      const swatch = (color, text, shapeKind) => {
        const row = (shapeKind
          ? shape(shapeKind, lx + 4.5, ly - 3.5, 4, color, '#999', 0.7)
          : '<rect x="' + r1(lx) + '" y="' + r1(ly - 8) + '" width="9" height="9" fill="' + esc(color) + '"/>')
          + T(lx + 14, ly, text, { size: style.legendSize, fill: '#333', font: style.font });
        ly += gap;
        return row;
      };
      data.colNames.forEach((nm, c) => {
        p.push(T(lx, ly, nm, { size: style.legendSize + 0.5, weight: 600, font: style.font }));
        ly += gap;
        data.colValues[nm].forEach((v, vi) => {
          p.push(swatch(style.palette[(c * 3 + vi) % style.palette.length], v, null));
        });
        ly += 3;
      });
      if (data.statuses.length) {
        p.push(T(lx, ly, '末次状态', { size: style.legendSize + 0.5, weight: 600, font: style.font }));
        ly += gap;
        data.statuses.forEach((s, i) => {
          const kind = style.endShape === 'arrow' ? 'arrow' : style.statusShapes[i % style.statusShapes.length];
          p.push(swatch(style.statusColors[i % style.statusColors.length], s, kind));
        });
        ly += 3;
      }
      if (data.events.length) {
        p.push(T(lx, ly, '事件', { size: style.legendSize + 0.5, weight: 600, font: style.font }));
        ly += gap;
        data.events.forEach((e, i) => {
          p.push(swatch(style.eventColors[i % style.eventColors.length], e, style.eventShapes[i % style.eventShapes.length]));
        });
      }
    }

    p.push('</svg>');
    return p.join('');
  }

  function toCsv(data) {
    const head = ['patient', 'total', 'status'].concat(data.colNames);
    const lines = [head.join(',')];
    data.patients.forEach((p) => {
      lines.push([p.patient, p.total, p.status || ''].concat(data.colNames.map((c) => p.ann[c] || '')).join(','));
    });
    return lines.join('\n');
  }

  root.SH = { DEFAULT_STYLE: DEFAULT_STYLE, build: build, render: render, toCsv: toCsv };
})(typeof window !== 'undefined' ? window : globalThis);
