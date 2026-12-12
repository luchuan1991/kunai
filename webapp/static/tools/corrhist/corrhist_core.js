/* 相关性柱状图：物质两两相关 → R 值频数直方图（纯 SVG，无依赖）
 *
 * 输入矩阵：首行是样本 ID，首列是物质 ID，表中为表达量/峰面积。
 * 统计复用 corrheat_core.js 的 CH.compute：转置后每行是一个样本、每列是一个物质，
 * 由它算两两 Pearson / Spearman 相关与成对完整缺失处理（本图只用 r，不用 p）。
 * 因此本脚本必须排在 corrheat_core.js 之后加载。
 *
 * 视觉：x = R 分箱（默认 -1~1、组距 0.05），y = 落入该箱的 R 值个数，
 * 柱色按 R 从颜色1（负）经颜色2（中）到颜色3（正）线性过渡。
 */
(function (root) {
  'use strict';

  const METHODS = [
    { id: 'pearson', name: 'pearson',
      note: '线性相关，假定两变量近似正态、无强离群值。表达量/峰面积常用，但先确认近似正态。' },
    { id: 'spearman', name: 'spearman',
      note: '对秩次求相关，不要求正态、抗离群；有序或等级数据、非正态数据优先。' },
  ];

  const DEFAULT_STYLE = {
    font: 'Arial',
    title: '', titleSize: 13, titleColor: '#1c2230',
    xTitle: 'Correlation', yTitle: 'Counts',
    labelSize: 8, labelColor: '#333333',
    grid: true, gridColor: '#E3E3E3',
    binWidth: 0.05, barWidth: 0.95,
    c1: '#3B4CC0', c2: '#F46C72', c3: '#C00000',
    background: '#FFFFFF',
    plotW: 460, plotH: 340,
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function family(f) {
    return '"' + (f || 'Arial') + '", "Microsoft YaHei", "PingFang SC", sans-serif';
  }
  function r2(v) { return Math.round(v * 100) / 100; }
  function num(v) {
    const s = String(v == null ? '' : v).trim().replace(/,/g, '');
    if (s === '' || /^(na|nan|null|#n\/a|-)$/i.test(s)) return NaN;
    const x = Number(s);
    return isFinite(x) ? x : NaN;
  }
  function hex2rgb(h) {
    const m = /^#?([a-f\d]{2})([a-f\d]{2})([a-f\d]{2})$/i.exec(String(h).trim());
    return m ? [parseInt(m[1], 16), parseInt(m[2], 16), parseInt(m[3], 16)] : [0, 0, 0];
  }
  function lerpColor(a, b, t) {
    const x = hex2rgb(a), y = hex2rgb(b);
    return '#' + x.map((v, i) => Math.max(0, Math.min(255,
      Math.round(v + (y[i] - v) * t))).toString(16).padStart(2, '0')).join('');
  }
  /* -1 → c1，0 → c2，+1 → c3 */
  function colorOf(r, st) {
    const t = Math.max(0, Math.min(1, (r + 1) / 2));
    return t <= 0.5 ? lerpColor(st.c1, st.c2, t * 2) : lerpColor(st.c2, st.c3, (t - 0.5) * 2);
  }
  function niceStep(max, target) {
    const raw = max / Math.max(1, target);
    const mag = Math.pow(10, Math.floor(Math.log10(raw || 1)));
    for (const m of [1, 2, 2.5, 5, 10]) if (raw <= m * mag) return m * mag;
    return 10 * mag;
  }

  /* ------------------------------ 统计 ------------------------------ */
  /* rows[0] = ['name', sample1, sample2, ...]；rows[1..] = [metaboliteID, value...] */
  function compute(rows, method) {
    if (typeof CH === 'undefined' || typeof CH.compute !== 'function') {
      throw new Error('统计核心没有加载：本工具依赖 corrheat_core.js');
    }
    if (!rows || rows.length < 2) throw new Error('至少要有表头和 2 行物质');
    const head = (rows[0] || []).map((s) => String(s == null ? '' : s).trim());
    const samples = head.slice(1).filter(Boolean);
    if (samples.length < 5) throw new Error('样本数至少为 5 个，当前只有 ' + samples.length + ' 个');

    const ids = [], kept = [], zero = [];
    for (let i = 1; i < rows.length; i++) {
      const row = rows[i] || [];
      const id = String(row[0] == null ? '' : row[0]).trim() || ('row' + i);
      const vals = samples.map((_, j) => num(row[j + 1]));
      if (!vals.some((v) => isFinite(v) && v !== 0)) { zero.push(id); continue; }
      ids.push(id); kept.push(vals);
    }
    if (kept.length < 2) throw new Error('有效的物质不足 2 个（不能全是零）');
    if (method !== 'spearman' && method !== 'pearson') method = 'pearson';

    /* 转置：CH.compute 把每行当一个样本、每列当一个变量，且按表头长度截断列。
     * 表头必须用 50 个物质 ID（不是 6 个样本 ID），否则只取前 6 列、
     * 把「样本」当成变量，得到 21 对而不是 1225 对。 */
    const tr = [['sample'].concat(ids)];
    for (let j = 0; j < samples.length; j++) {
      tr.push(kept.map((row) => row[j]));
    }
    const cm = CH.compute(tr, method);
    const rs = [];
    for (let i = 0; i < cm.n; i++) {
      for (let j = i + 1; j < cm.n; j++) {
        if (isFinite(cm.R[i][j])) rs.push(cm.R[i][j]);
      }
    }
    if (!rs.length) throw new Error('算不出有效的相关系数：请检查是否有常数行');
    return {
      method, samples, ids, zero,
      nVar: kept.length, nPairs: rs.length, r: rs,
    };
  }

  function hist(data, binWidth) {
    const bw = Number(binWidth) > 0 ? Math.min(0.5, Math.max(0.01, Number(binWidth))) : 0.05;
    const bins = Math.max(2, Math.round(2 / bw));
    const edges = Array.from({ length: bins + 1 }, (_, i) => -1 + i * bw);
    const counts = new Array(bins).fill(0);
    (data.r || []).forEach((v) => {
      let k = Math.floor((v + 1) / bw);
      if (k >= bins) k = bins - 1;         // r = +1 归入最后一箱
      if (k < 0) k = 0;
      counts[k] += 1;
    });
    return { bins, bw, edges, counts, max: Math.max.apply(null, counts) };
  }

  /* ------------------------------ 出图 ------------------------------ */
  function render(data, styleIn) {
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    const h = hist(data, st.binWidth);
    const head = '<svg xmlns="http://www.w3.org/2000/svg"';
    const titleH = st.title ? Number(st.titleSize) + 12 : 0;
    const left = 58, right = 20;
    const top = titleH + 14;
    const bottom = 48 + (st.xTitle ? Number(st.labelSize) + 10 : 0);
    const plotW = Math.max(180, Number(st.plotW) || 460);
    const plotH = Math.max(160, Number(st.plotH) || 340);
    const W = Math.ceil(left + plotW + right);
    const H = Math.ceil(top + plotH + bottom);
    const yStep = niceStep(h.max || 1, 5);
    const yMax = Math.ceil((h.max || 1) / yStep) * yStep;
    const mapX = (v) => left + (v + 1) / 2 * plotW;
    const mapY = (v) => top + plotH - v / yMax * plotH;

    const p = [];
    p.push(head + ' width="' + W + '" height="' + H + '" viewBox="0 0 ' + W + ' ' + H + '">');
    p.push('<rect width="' + W + '" height="' + H + '" fill="' + esc(st.background) + '"/>');
    if (st.title) {
      p.push('<text x="' + r2(W / 2) + '" y="' + r2(top - titleH + Number(st.titleSize))
        + '" font-family="' + esc(family(st.font)) + '" font-size="' + st.titleSize
        + '" font-weight="600" fill="' + esc(st.titleColor) + '" text-anchor="middle">'
        + esc(st.title) + '</text>');
    }

    if (st.grid) {
      for (let v = 0; v <= yMax + 1e-9; v += yStep) {
        const y = r2(mapY(v));
        p.push('<line x1="' + left + '" y1="' + y + '" x2="' + (left + plotW) + '" y2="' + y
          + '" stroke="' + esc(st.gridColor) + '" stroke-width="0.8"/>');
      }
    }

    /* 柱：颜色按组中值在 c1→c2→c3 上插值，宽度按组距缩放 */
    const bwPx = h.bw / 2 * plotW * Math.max(0.05, Math.min(1, Number(st.barWidth) || 0.95));
    h.counts.forEach((cnt, i) => {
      const mid = h.edges[i] + h.bw / 2;
      const x = r2(mapX(h.edges[i]) + (h.bw / 2 * plotW - bwPx) / 2);
      const y = r2(mapY(cnt));
      const tip = 'R ∈ [' + h.edges[i].toFixed(2) + ', ' + h.edges[i + 1].toFixed(2)
        + ')，频数 = ' + cnt;
      p.push('<rect x="' + x + '" y="' + y + '" width="' + r2(bwPx)
        + '" height="' + r2(top + plotH - y) + '" fill="' + esc(colorOf(mid, st))
        + '"><title>' + esc(tip) + '</title></rect>');
    });

    /* 坐标轴 */
    p.push('<line x1="' + left + '" y1="' + (top + plotH) + '" x2="' + (left + plotW)
      + '" y2="' + (top + plotH) + '" stroke="#333333" stroke-width="0.9"/>');
    p.push('<line x1="' + left + '" y1="' + top + '" x2="' + left + '" y2="' + (top + plotH)
      + '" stroke="#333333" stroke-width="0.9"/>');
    for (let v = 0; v <= yMax + 1e-9; v += yStep) {
      const y = r2(mapY(v));
      p.push('<text x="' + (left - 8) + '" y="' + y + '" font-family="' + esc(family(st.font))
        + '" font-size="' + st.labelSize + '" fill="' + esc(st.labelColor)
        + '" text-anchor="end" dominant-baseline="middle">' + esc(String(Number(v.toFixed(4))))
        + '</text>');
    }
    for (let v = -1; v <= 1.0001; v += 0.2) {
      const x = r2(mapX(v));
      p.push('<line x1="' + x + '" y1="' + (top + plotH) + '" x2="' + x + '" y2="'
        + (top + plotH + 3) + '" stroke="#333333" stroke-width="0.9"/>');
      p.push('<text x="' + x + '" y="' + (top + plotH + 14) + '" font-family="'
        + esc(family(st.font)) + '" font-size="' + st.labelSize + '" fill="' + esc(st.labelColor)
        + '" text-anchor="middle">' + esc(v.toFixed(1)) + '</text>');
    }
    if (st.yTitle) {
      p.push('<text x="16" y="' + r2(top + plotH / 2) + '" font-family="' + esc(family(st.font))
        + '" font-size="' + st.labelSize + '" fill="' + esc(st.labelColor)
        + '" text-anchor="middle" transform="rotate(-90 16 ' + r2(top + plotH / 2) + ')">'
        + esc(st.yTitle) + '</text>');
    }
    if (st.xTitle) {
      p.push('<text x="' + r2(left + plotW / 2) + '" y="' + (H - 8) + '" font-family="'
        + esc(family(st.font)) + '" font-size="' + st.labelSize + '" fill="' + esc(st.labelColor)
        + '" text-anchor="middle">' + esc(st.xTitle) + '</text>');
    }
    p.push('</svg>');
    return p.join('');
  }

  function toCsv(data, binWidth) {
    if (!data) return '';
    const h = hist(data, binWidth);
    const lines = ['r_min,r_max,count'];
    h.counts.forEach((c, i) => {
      lines.push([h.edges[i].toFixed(4), h.edges[i + 1].toFixed(4), c].join(','));
    });
    return lines.join('\n');
  }

  root.CRH = { METHODS, DEFAULT_STYLE, compute, render, toCsv, hist };
})(window);
