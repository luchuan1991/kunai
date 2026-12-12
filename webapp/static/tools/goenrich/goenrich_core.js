/* 富集分析（GO）出图：气泡图 / 条带图（纯 SVG，无依赖）
 *
 * 输入是 /api/goenrich/enrich 的结果（rows 已按 p 升序，含 p / padj / qvalue /
 * geneRatio / hits / size / aspect）。这里只做「截前 N 条 + 排序 + 排版 + 上色」，不做统计。
 *
 * 三个参数控件对应关系（与平台面板一致）：
 *   X 轴定义  xMetric   geneRatio | count
 *   大小定义  sizeBy    count | geneRatio      （仅气泡图用）
 *   颜色定义  colorBy   p | padj | qvalue
 * 图形设置里另外给了三处文字与一个排序方式：
 *   xAxisTitle / colorLegendName / sizeLegendName / sortBy
 * 颜色按 −log10(指标) 走三段渐变（低 → 中 → 高），与面板里的「低/中/高」一致。
 */
(function (root) {
  'use strict';

  const DEFAULTS = {
    width: 820,
    height: 560,
    topN: 10,
    xMetric: 'geneRatio',      // geneRatio | count
    sizeBy: 'count',           // count | geneRatio
    colorBy: 'padj',           // p | padj | qvalue
    sortBy: 'default',         // default（按 p）| color | value | size
    xAxisTitle: 'GeneRatio',
    colorLegendName: 'p.adjust',
    sizeLegendName: 'Count',
    colorLow: '#2f6fd0',
    colorMid: '#8b2fc9',
    colorHigh: '#c62828',
    font: 'Arial',
    title: '',
    titleColor: '#1c2230',
    titleSize: 17,
    axisSize: 12,
    labelSize: 12,
    legendSize: 11,
    pointMin: 4,
    pointMax: 13,
    barRatio: 0.62,
    grid: true,
    showLegend: true,
    showValue: false,
    truncate: 270,             // GO 术语名最长像素宽（GO 名字普遍比通路名长）
  };

  const METRIC_NAME = { p: 'pvalue', padj: 'p.adjust', qvalue: 'qvalue' };
  const X_NAME = { geneRatio: 'GeneRatio', count: 'Count' };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function family(f) {
    if (!f || f === 'Arial') return '"Arial", "Helvetica Neue", "Microsoft YaHei", "PingFang SC", sans-serif';
    if (f === 'Times') return '"Times New Roman", "Songti SC", "SimSun", serif';
    return '"' + f + '", "Arial", "Microsoft YaHei", sans-serif';
  }
  function T(x, y, text, o) {
    o = o || {};
    return '<text x="' + (Math.round(x * 10) / 10) + '" y="' + (Math.round(y * 10) / 10) + '"'
      + ' font-family="' + esc(o.family || family(o.font)) + '" font-size="' + o.size + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + ' fill="' + esc(o.fill || '#333') + '"'
      + (o.opacity ? ' fill-opacity="' + o.opacity + '"' : '')
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + '>' + esc(text) + '</text>';
  }
  function cjk(ch) { return /[\u3400-\u9FFF]/.test(ch); }
  function textW(s, size) {
    let w = 0;
    for (const ch of String(s)) w += cjk(ch) ? size : size * 0.55;
    return w;
  }
  function fitText(s, size, maxW) {
    s = String(s || '');
    if (textW(s, size) <= maxW) return s;
    let out = '';
    for (const ch of s) {
      if (textW(out + ch + '…', size) > maxW) break;
      out += ch;
    }
    return out + '…';
  }
  function fmtP(p) {
    if (p == null || !isFinite(p)) return '-';
    if (p === 0) return '<1e-300';
    if (p < 1e-3) return p.toExponential(1).replace('e-', 'e−');
    return String(+p.toFixed(4));
  }
  function niceTicks(min, max, n) {
    n = n || 4;
    if (!isFinite(min) || !isFinite(max) || min === max) { min = min || 0; max = (max || 1) * 1.2; }
    const raw = (max - min) / n;
    const mag = Math.pow(10, Math.floor(Math.log10(raw || 1)));
    const k = raw / mag;
    const step = (k >= 7.5 ? 10 : k >= 3.5 ? 5 : k >= 1.5 ? 2 : 1) * mag;
    const lo = Math.floor(min / step) * step, hi = Math.ceil(max / step) * step;
    const ticks = [];
    for (let v = lo; v <= hi + step / 2; v += step) ticks.push(Math.abs(v) < step / 1e6 ? 0 : v);
    return { ticks: ticks, lo: lo, hi: hi, step: step };
  }
  function hex2rgb(h) {
    h = String(h || '#888888').replace('#', '');
    if (h.length === 3) h = h.split('').map((c) => c + c).join('');
    return [parseInt(h.slice(0, 2), 16) || 0, parseInt(h.slice(2, 4), 16) || 0, parseInt(h.slice(4, 6), 16) || 0];
  }
  function mix(a, b, t) {
    const A = hex2rgb(a), B = hex2rgb(b);
    const r = A.map((v, i) => Math.round(v + (B[i] - v) * Math.max(0, Math.min(1, t))));
    return 'rgb(' + r.join(',') + ')';
  }
  /* 三段渐变：0 = 低（不显著）→ 0.5 = 中 → 1 = 高（显著） */
  function ramp(st, t) {
    t = Math.max(0, Math.min(1, t));
    return t < 0.5 ? mix(st.colorLow, st.colorMid, t * 2) : mix(st.colorMid, st.colorHigh, (t - 0.5) * 2);
  }

  /* GeneRatio 在结果里是 "96/471" 这种字符串，画图要数值 */
  function ratioOf(r) {
    if (typeof r.geneRatioNum === 'number') return r.geneRatioNum;
    const m = /^(\d+)\s*\/\s*(\d+)$/.exec(String(r.geneRatio || ''));
    return m && +m[2] ? +m[1] / +m[2] : 0;
  }
  function colorOf(r, st) {
    if (st.colorBy === 'p') return r.p;
    if (st.colorBy === 'qvalue') return r.qvalue == null ? r.padj : r.qvalue;
    return r.padj == null ? r.p : r.padj;
  }
  function logp(r, st) { return -Math.log10(Math.max(colorOf(r, st) || 1e-300, 1e-300)); }
  function xOf(r, st) { return st.xMetric === 'count' ? r.hits : ratioOf(r); }
  function sizeOf(r, st) { return st.sizeBy === 'geneRatio' ? ratioOf(r) : r.hits; }
  function metricName(st) { return METRIC_NAME[st.colorBy] || 'p.adjust'; }
  function xTitle(st) { return String(st.xAxisTitle || X_NAME[st.xMetric] || 'GeneRatio'); }
  function colorTitle(st) { return String(st.colorLegendName || metricName(st)); }
  function sizeTitle(st) { return String(st.sizeLegendName || X_NAME[st.sizeBy === 'geneRatio' ? 'geneRatio' : 'count']); }

  function shortName(r) {
    return String(r.name || '').replace(/\s*-\s*Homo sapiens.*$/i, '').trim();
  }

  /* 取前 N 条并按「排序方式」重排。默认 = 后端给的顺序（按 p 升序），
   * 其余三种分别按颜色指标、X 值、大小降序——配合下面的 rowH 计算不会画到框外。 */
  function rowsOf(res, st) {
    const rows = ((res && res.rows) || []).slice(0, Math.max(1, Math.round(st.topN) || 10));
    const by = st.sortBy || 'default';
    if (by === 'color') return rows.slice().sort((a, b) => logp(b, st) - logp(a, st));
    if (by === 'value') return rows.slice().sort((a, b) => xOf(b, st) - xOf(a, st));
    if (by === 'size') return rows.slice().sort((a, b) => sizeOf(b, st) - sizeOf(a, st));
    return rows;
  }

  function svgWrap(st, inner, W, H) {
    W = Math.round(W || st.width); H = Math.round(H || st.height);
    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(family(st.font)) + '">'
      + '<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"></rect>' + inner + '</svg>';
  }
  function emptyFig(st, msg) {
    const W = Math.round(st.width), H = Math.round(st.height);
    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H + '" viewBox="0 0 ' + W + ' ' + H + '">'
      + '<rect width="' + W + '" height="' + H + '" fill="#fff"></rect>'
      + '<text x="' + W / 2 + '" y="' + (H / 2) + '" text-anchor="middle" font-family="' + esc(family(st.font))
      + '" font-size="14" fill="#8b94a5">' + esc(msg) + '</text></svg>';
  }

  function padLeft(rows, st, W) {
    const w = Math.max.apply(null,
      rows.map((r) => textW(fitText(shortName(r), st.labelSize, st.truncate), st.labelSize)).concat([60]));
    return Math.min(W * 0.54, Math.max(96, w + 16));
  }

  function frame(rows, st, W, H, padR) {
    const labels = rows.map((r) => fitText(shortName(r), st.labelSize, st.truncate));
    const pad = { l: padLeft(rows, st, W), r: padR, t: st.title ? 52 : 24, b: 58 };
    const x0 = pad.l, x1 = W - pad.r, y0 = H - pad.b, y1 = pad.t;
    const vals = rows.map((r) => xOf(r, st));
    if (!rows.length || !isFinite(vals[0])) vals.push(0.01);
    const isInt = st.xMetric === 'count';
    /* GeneRatio 常在 0.02–0.3 量级，不能像 Count 那样保底到 1，否则轴被拉到 1.2 */
    const top = Math.max.apply(null, vals.concat([isInt ? 1 : 0.01]));
    const tx = niceTicks(0, top * (isInt ? 1.08 : 1.15), 4);
    const X = (v) => x0 + (v - tx.lo) / ((tx.hi - tx.lo) || 1) * (x1 - x0);
    const rowH = (y0 - y1) / Math.max(1, rows.length);
    const Y = (i) => y1 + rowH * (i + 0.5);
    return { labels: labels, pad: pad, x0: x0, x1: x1, y0: y0, y1: y1, vals: vals, tx: tx, X: X, Y: Y, rowH: rowH, isInt: isInt };
  }

  function axis(f, st) {
    let out = '';
    if (st.grid) {
      f.tx.ticks.forEach((t) => {
        out += '<line x1="' + f.X(t).toFixed(1) + '" y1="' + f.y1 + '" x2="' + f.X(t).toFixed(1)
          + '" y2="' + f.y0 + '" stroke="#eef1f7" stroke-width="1"></line>';
      });
    }
    out += '<line x1="' + f.x0 + '" y1="' + f.y0 + '" x2="' + f.x1 + '" y2="' + f.y0
      + '" stroke="#9aa3b2" stroke-width="1.2"></line>';
    f.tx.ticks.forEach((t) => {
      const lab = f.isInt ? String(Math.round(t)) : String(+t.toFixed(3));
      out += '<line x1="' + f.X(t).toFixed(1) + '" y1="' + f.y0 + '" x2="' + f.X(t).toFixed(1)
        + '" y2="' + (f.y0 + 4) + '" stroke="#9aa3b2"></line>'
        + T(f.X(t), f.y0 + st.axisSize + 8, lab, { anchor: 'middle', size: st.axisSize, fill: '#4a5262', font: st.font });
    });
    out += T((f.x0 + f.x1) / 2, f.y0 + st.axisSize + 36, xTitle(st),
      { anchor: 'middle', size: st.axisSize + 2, fill: '#26303f', font: st.font });
    return out;
  }

  /* 右侧两个图例：大小（气泡）+ 颜色（三渐变条） */
  function legends(st, W, H, y1, x1, sizeRange, cMin, cMax) {
    const lx = x1 + 16;
    let s = '';
    let ly = y1 + 4;
    if (sizeRange) {
      s += T(lx, ly, sizeTitle(st), { size: st.legendSize, fill: '#26303f', weight: 600, font: st.font });
      let cy = ly + 14 + sizeRange[0].r;
      sizeRange.forEach((h) => {
        s += '<circle cx="' + (lx + st.pointMax) + '" cy="' + cy.toFixed(1) + '" r="' + h.r.toFixed(1)
          + '" fill="none" stroke="#8b94a5" stroke-width="1.1"></circle>'
          + T(lx + st.pointMax * 2 + 8, cy + 4, h.label, { size: st.legendSize - 1, fill: '#4a5262', font: st.font });
        cy += h.r * 2 + 7;
      });
      ly = cy + 6;
    }
    s += T(lx, ly, colorTitle(st), { size: st.legendSize, fill: '#26303f', weight: 600, font: st.font });
    const bh = Math.min(112, Math.max(66, H * 0.16));
    const steps = 24, sw = 13;
    for (let i = 0; i < steps; i++) {
      const t = 1 - i / (steps - 1);         // 上 = 高（显著）
      s += '<rect x="' + lx + '" y="' + (ly + 8 + i * (bh / steps)).toFixed(1) + '" width="' + sw
        + '" height="' + (bh / steps + 0.6).toFixed(1) + '" fill="' + ramp(st, t) + '"></rect>';
    }
    s += '<rect x="' + lx + '" y="' + (ly + 8) + '" width="' + sw + '" height="' + bh
      + '" fill="none" stroke="#d8dee9"></rect>'
      + T(lx + sw + 6, ly + 8 + 4, cMax, { size: st.legendSize - 1.5, fill: '#4a5262', font: st.font })
      + T(lx + sw + 6, ly + 8 + bh, cMin, { size: st.legendSize - 1.5, fill: '#4a5262', font: st.font })
      + T(lx, ly + 8 + bh + 17, '越红越显著', { size: st.legendSize - 2.5, fill: '#8b94a5', font: st.font });
    return s;
  }

  function tipText(r) {
    return shortName(r) + ' | ' + (r.aspect ? r.aspect + ' ' : '') + 'Count=' + r.hits + '/' + r.size
      + ' | GeneRatio=' + r.geneRatio + ' | p=' + fmtP(r.p) + ' | p.adjust=' + fmtP(r.padj)
      + ' | q=' + fmtP(r.qvalue);
  }

  /* ============================ 气泡图 ============================ */
  function panelBubble(res, st, W, H) {
    const rows = rowsOf(res, st);
    if (!rows.length) return T(W / 2, H / 2, '没有可展示的 GO 术语', { anchor: 'middle', size: 14, fill: '#8b94a5', font: st.font });
    const padR = st.showLegend ? 136 : 42;
    const f = frame(rows, st, W, H, padR);
    const svals = rows.map((r) => sizeOf(r, st));
    const smin = Math.min.apply(null, svals), smax = Math.max.apply(null, svals);
    const R = (v) => (smax === smin ? (st.pointMin + st.pointMax) / 2
      : st.pointMin + (v - smin) / (smax - smin) * (st.pointMax - st.pointMin));
    const cvals = rows.map((r) => logp(r, st));
    const cmin = Math.min.apply(null, cvals), cmax = Math.max.apply(null, cvals);

    let s = axis(f, st);
    /* 气泡半径可能超过半行高，纵向按行高再压一次，避免相邻行叠在一起 */
    const rMax = Math.min(st.pointMax, Math.max(3, f.rowH * 0.45));
    const Rc = (v) => Math.min(rMax, R(v));
    rows.forEach((r, i) => {
      const cx = f.X(f.vals[i]), cy = f.Y(i);
      const t = (cvals[i] - cmin) / ((cmax - cmin) || 1);
      s += '<circle cx="' + cx.toFixed(1) + '" cy="' + cy.toFixed(1) + '" r="' + Rc(svals[i]).toFixed(1)
        + '" fill="' + ramp(st, t) + '" fill-opacity="0.85" stroke="#ffffff" stroke-width="0.8"><title>'
        + esc(tipText(r)) + '</title></circle>';
      s += T(f.x0 - 8, cy + st.labelSize * 0.36, f.labels[i],
        { anchor: 'end', size: st.labelSize, fill: '#3a4252', font: st.font });
      if (st.showValue) {
        s += T(cx + Rc(svals[i]) + 4, cy + st.labelSize * 0.36 - 4,
          f.isInt ? String(r.hits) : ratioOf(r).toFixed(3),
          { size: st.axisSize - 2, fill: '#6b7484', font: st.font });
      }
    });
    if (st.showLegend) {
      const rng = [smin, (smin + smax) / 2, smax].map((v) => ({
        r: Rc(v), label: st.sizeBy === 'geneRatio' ? v.toFixed(3) : String(Math.round(v)),
      }));
      s += legends(st, W, H, f.y1, f.x1, rng, cmin.toFixed(1), cmax.toFixed(1));
    }
    if (st.title) s += T(W / 2, 30, st.title, { anchor: 'middle', size: st.titleSize, weight: 600, fill: st.titleColor, font: st.font });
    return s;
  }

  /* ============================ 条带图 ============================ */
  function panelBar(res, st, W, H) {
    const rows = rowsOf(res, st);
    if (!rows.length) return T(W / 2, H / 2, '没有可展示的 GO 术语', { anchor: 'middle', size: 14, fill: '#8b94a5', font: st.font });
    const padR = st.showLegend ? 136 : 46;
    const f = frame(rows, st, W, H, padR);
    const cvals = rows.map((r) => logp(r, st));
    const cmin = Math.min.apply(null, cvals), cmax = Math.max.apply(null, cvals);

    let s = axis(f, st);
    rows.forEach((r, i) => {
      const h = Math.max(2, Math.min(40, f.rowH * st.barRatio));
      const y = f.Y(i) - h / 2;
      const t = (cvals[i] - cmin) / ((cmax - cmin) || 1);
      const w = Math.max(1.2, f.X(f.vals[i]) - f.x0);
      s += '<rect x="' + f.x0 + '" y="' + y.toFixed(1) + '" width="' + w.toFixed(1) + '" height="' + h.toFixed(1)
        + '" fill="' + ramp(st, t) + '" rx="1.5"><title>' + esc(tipText(r)) + '</title></rect>'
        + T(f.x0 - 8, f.Y(i) + st.labelSize * 0.36, f.labels[i],
          { anchor: 'end', size: st.labelSize, fill: '#3a4252', font: st.font });
      if (st.showValue) {
        s += T(f.x0 + w + 5, f.Y(i) + st.labelSize * 0.36,
          f.isInt ? String(r.hits) : ratioOf(r).toFixed(3),
          { size: st.axisSize - 2, fill: '#6b7484', font: st.font });
      }
    });
    if (st.showLegend) s += legends(st, W, H, f.y1, f.x1, null, cmin.toFixed(1), cmax.toFixed(1));
    if (st.title) s += T(W / 2, 30, st.title, { anchor: 'middle', size: st.titleSize, weight: 600, fill: st.titleColor, font: st.font });
    return s;
  }

  function fig(kind, res, style) {
    const st = Object.assign({}, DEFAULTS, style || {});
    if (!((res || {}).rows || []).length) return emptyFig(st, '没有可展示的 GO 术语');
    const W = Math.round(st.width), H = Math.round(st.height);
    return svgWrap(st, kind === 'bar' ? panelBar(res, st, W, H) : panelBubble(res, st, W, H));
  }

  /* 图上看的那 N 条里三个本体各占几条——ont=ALL 时用来说明谁在霸榜 */
  function aspectOfTop(res, topN) {
    const rows = ((res && res.rows) || []).slice(0, Math.max(1, Math.round(topN) || 10));
    const c = { BP: 0, CC: 0, MF: 0 };
    rows.forEach((r) => { if (c[r.aspect] != null) c[r.aspect] += 1; });
    return c;
  }

  function tableCsv(res) {
    const head = ['term', 'aspect', 'Count', 'GeneRatio', 'BgRatio', 'RichFactor', 'pvalue', 'p.adjust', 'qvalue', 'genes'];
    const body = ((res && res.rows) || []).map((r) => [
      '"' + String(r.name).replace(/"/g, '""') + '"',
      r.aspect || '',
      r.hits, r.geneRatio, r.bgRatio, (r.richFactor || 0).toFixed(4),
      (r.p || 0).toExponential(3), (r.padj || 0).toExponential(3), (r.qvalue || 0).toExponential(3),
      '"' + (r.symbols || []).join(' ') + '"',
    ].join(','));
    return '\ufeff' + [head.join(',')].concat(body).join('\n');
  }

  root.GOE = {
    DEFAULTS: DEFAULTS, fig: fig, tableCsv: tableCsv, aspectOfTop: aspectOfTop,
    METRIC_NAME: METRIC_NAME, X_NAME: X_NAME, rowsOf: rowsOf, ratioOf: ratioOf,
  };
})(typeof globalThis !== 'undefined' ? globalThis : this);
