/* KSEA 激酶富集出图：横向条形 + z-score 色标（纯 SVG，无依赖）
 *
 * 输入是后端 /api/ksea/scores 的结果（scores 已按 z 降序、含 m / mS / enrichment / p / fdr），
 * 这里只做三件事：取前 N 条、排版、上色。统计全部在后端，本文件不碰公式。
 *
 * 为什么不用 ECharts：导出要求矢量（PDF/SVG 可进 AI 编辑器改字），而 canvas 导出是位图。
 */
(function (root) {
  'use strict';

  const DEFAULT_STYLE = {
    width: 760,
    height: 640,
    topN: 20,             // 显示 top 数量（正负各一半，与平台口径一致）
    balance: true,        // true=正负各取一半 | false=按 |z| 取
    xMetric: 'z',         // z=激酶 z-score | enrich=Enrichment | ms=底物集均值
    colorBy: 'z',         // z=按 z 值发散着色 | p=按显著性 | sign=仅正负两色
    posColor: '#D6473A',  // 正富集（红）
    negColor: '#7A6CE0',  // 负富集（紫）
    midColor: '#FFFFFF',
    barHeight: 0.72,
    labelSize: 11,
    axisSize: 11,
    font: 'Arial',
    grid: true,
    zeroLine: true,
    showStar: true,       // 显著（p < 阈值）标 *
    starSize: 15,
    showValue: false,     // 条形末端标数值
    title: '',
    titleSize: 17,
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
      + (o.italic ? ' font-style="italic"' : '')
      + '>' + esc(text) + '</text>';
  }

  function hex2rgb(h) {
    h = String(h || '#000').replace('#', '');
    if (h.length === 3) h = h[0] + h[0] + h[1] + h[1] + h[2] + h[2];
    const n = parseInt(h, 16);
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  }
  function toHex(c) {
    return '#' + c.map((v) => {
      const s = Math.max(0, Math.min(255, Math.round(v))).toString(16);
      return s.length === 1 ? '0' + s : s;
    }).join('');
  }
  /* 三色发散插值：neg → mid(0) → pos */
  function diverge(t, neg, mid, pos) {
    const a = hex2rgb(neg), b = hex2rgb(mid), c = hex2rgb(pos);
    const k = Math.max(-1, Math.min(1, t));
    if (k < 0) {
      const w = -k;
      return toHex([0, 1, 2].map((i) => b[i] * (1 - w) + a[i] * w));
    }
    const w = k;
    return toHex([0, 1, 2].map((i) => b[i] * (1 - w) + c[i] * w));
  }

  function niceTicks(min, max, n) {
    n = n || 5;
    if (!isFinite(min) || !isFinite(max) || min === max) { min = Math.min(min || 0, 0); max = Math.max(max || 1, 1); }
    const raw = (max - min) / n;
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const k = raw / mag;
    const step = (k >= 7.5 ? 10 : k >= 3.5 ? 5 : k >= 1.5 ? 2 : 1) * mag;
    const lo = Math.floor(min / step) * step, hi = Math.ceil(max / step) * step;
    const ticks = [];
    for (let v = lo; v <= hi + step / 2; v += step) ticks.push(Math.abs(v) < step / 1e6 ? 0 : v);
    return { ticks, lo, hi, step };
  }
  function fmtNum(v, step) {
    const d = step >= 1 ? 0 : step >= 0.1 ? 1 : 2;
    return v.toFixed(d);
  }
  function fmtP(p) {
    if (p == null) return '';
    if (p < 1e-4) return p.toExponential(1);
    return p.toFixed(4);
  }

  /* 挑要画的条：先按"最小底物数"筛，再正负各一半（对齐平台"显示 top 数量"的口径） */
  function pick(scores, style) {
    const minM = Number(style.minSubstrates) || 1;
    const kept = scores.filter((s) => s.m >= minM);
    const n = Math.max(2, Math.min(80, Number(style.topN) || 20));
    if (!style.balance) {
      return kept.slice().sort((a, b) => Math.abs(b.z) - Math.abs(a.z)).slice(0, n)
        .sort((a, b) => b.z - a.z);
    }
    const half = Math.floor(n / 2);
    const pos = kept.filter((s) => s.z > 0).slice(0, half);
    const neg = kept.filter((s) => s.z < 0).slice(-half).reverse();
    const out = pos.concat(neg);
    if (out.length < n) {
      const used = new Set(out.map((s) => s.kinase));
      kept.slice().sort((a, b) => Math.abs(b.z) - Math.abs(a.z)).forEach((s) => {
        if (out.length < n && !used.has(s.kinase)) { out.push(s); used.add(s.kinase); }
      });
    }
    return out.sort((a, b) => b.z - a.z);
  }

  function valueOf(s, metric) {
    if (metric === 'enrich') return s.enrichment;
    if (metric === 'ms') return s.mS;
    return s.z;
  }
  const AXIS_LABEL = { z: 'Kinase z-score', enrich: 'Enrichment score', ms: 'Mean log2FC of substrate set' };

  function render(res, style) {
    style = Object.assign({}, DEFAULT_STYLE, style || {});
    if (style.minSubstrates == null) style.minSubstrates = (res.meta && res.meta.minSubstrates) || 1;
    const rows = pick(res.scores || [], style);
    const W = Math.max(460, Number(style.width) || 900);
    const H = Math.max(320, Number(style.height) || 640);
    if (!rows.length) return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H + '"></svg>';

    const vals = rows.map((s) => valueOf(s, style.xMetric));
    let vmin = Math.min(0, Math.min.apply(null, vals));
    let vmax = Math.max(0, Math.max.apply(null, vals));
    if (vmin === vmax) { vmin -= 1; vmax += 1; }
    const pad = (vmax - vmin) * 0.08;
    vmin -= pad; vmax += pad;
    const tk = niceTicks(vmin, vmax, 5);

    const titleH = style.title ? 34 : 10;
    const M = { top: titleH + 6, right: 92, bottom: 52, left: 74 };
    const plotW = W - M.left - M.right;
    const plotH = H - M.top - M.bottom;
    const band = plotH / rows.length;
    const bh = band * Math.max(0.3, Math.min(1, Number(style.barHeight) || 0.72));

    const X = (v) => M.left + (v - tk.lo) / (tk.hi - tk.lo) * plotW;

    /* z 的最大绝对值，用于颜色归一化 */
    const zMax = Math.max.apply(null, rows.map((s) => Math.abs(s.z))) || 1;

    const parts = [];
    parts.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '">');
    parts.push('<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"/>');

    if (style.title) {
      parts.push(T(W / 2, 24, style.title, { size: style.titleSize, weight: 600, anchor: 'middle', font: style.font }));
    }

    /* 网格 + x 轴刻度 */
    tk.ticks.forEach((t) => {
      const x = X(t);
      if (style.grid && t !== 0) {
        parts.push('<line x1="' + r1(x) + '" y1="' + M.top + '" x2="' + r1(x) + '" y2="' + (M.top + plotH)
          + '" stroke="#EAEAEA" stroke-width="1"/>');
      }
      parts.push(T(x, M.top + plotH + 18, fmtNum(t, tk.step), { size: style.axisSize, anchor: 'middle', fill: '#555', font: style.font }));
    });
    /* x 轴标题 */
    parts.push(T(M.left + plotW / 2, M.top + plotH + 42, AXIS_LABEL[style.xMetric] || 'Kinase z-score',
      { size: style.axisSize + 1, anchor: 'middle', fill: '#333', font: style.font }));
    /* y 轴标题 */
    parts.push('<text x="' + 18 + '" y="' + r1(M.top + plotH / 2) + '" font-family="' + esc(family(style.font))
      + '" font-size="' + (style.axisSize + 1) + '" fill="#333" text-anchor="middle"'
      + ' transform="rotate(-90 18 ' + r1(M.top + plotH / 2) + ')">Kinase gene</text>');

    /* 条形 */
    rows.forEach((s, i) => {
      const y = M.top + band * i + (band - bh) / 2;
      const v = valueOf(s, style.xMetric);
      const x0 = X(0), x1 = X(v);
      const left = Math.min(x0, x1), w = Math.abs(x1 - x0);
      let color;
      if (style.colorBy === 'p') color = s.p < res.meta.pCutoff ? (v >= 0 ? style.posColor : style.negColor) : '#BFBFBF';
      else if (style.colorBy === 'sign') color = v >= 0 ? style.posColor : style.negColor;
      else color = diverge(s.z / zMax, style.negColor, style.midColor, style.posColor);
      parts.push('<rect x="' + r1(left) + '" y="' + r1(y) + '" width="' + r1(Math.max(w, 0.6))
        + '" height="' + r1(bh) + '" fill="' + color + '"/>');
      if (style.showValue) {
        parts.push(T(v >= 0 ? x1 + 5 : x1 - 5, y + bh / 2 + 4, v.toFixed(2),
          { size: style.axisSize - 1, anchor: v >= 0 ? 'start' : 'end', fill: '#666', font: style.font }));
      }
      if (style.showStar && s.p < res.meta.pCutoff) {
        parts.push(T(v >= 0 ? Math.max(x1, x0) + 3 : Math.min(x1, x0) - 3, y + bh / 2 + 5, '*',
          { size: style.starSize, anchor: v >= 0 ? 'start' : 'end', fill: '#333', weight: 700, font: style.font }));
      }
      /* 激酶名 */
      parts.push(T(M.left - 8, y + bh / 2 + style.labelSize * 0.36, s.kinase,
        { size: style.labelSize, anchor: 'end', fill: '#333', font: style.font, italic: false }));
    });

    /* 零线与轴线 */
    if (style.zeroLine) {
      parts.push('<line x1="' + r1(X(0)) + '" y1="' + M.top + '" x2="' + r1(X(0)) + '" y2="' + (M.top + plotH)
        + '" stroke="#333" stroke-width="1"/>');
    }
    parts.push('<line x1="' + M.left + '" y1="' + (M.top + plotH) + '" x2="' + (M.left + plotW) + '" y2="' + (M.top + plotH)
      + '" stroke="#333" stroke-width="1"/>');
    parts.push('<line x1="' + M.left + '" y1="' + M.top + '" x2="' + M.left + '" y2="' + (M.top + plotH)
      + '" stroke="#333" stroke-width="1"/>');

    /* 右侧 z-score 色标（分段矩形拼，导出 PDF 时不依赖 gradient 定义） */
    if (style.colorBy === 'z') {
      const cbH = Math.min(plotH * 0.5, 170), cbW = 12;
      const cbX = W - M.right + 30, cbY = M.top + (plotH - cbH) / 2;
      const seg = 40;
      for (let i = 0; i < seg; i++) {
        const t = 1 - (i + 0.5) / seg * 2;         // 1 → -1
        parts.push('<rect x="' + cbX + '" y="' + r1(cbY + cbH * i / seg) + '" width="' + cbW
          + '" height="' + r1(cbH / seg + 0.6) + '" fill="' + diverge(t, style.negColor, style.midColor, style.posColor) + '"/>');
      }
      parts.push('<rect x="' + cbX + '" y="' + r1(cbY) + '" width="' + cbW + '" height="' + r1(cbH)
        + '" fill="none" stroke="#DDD" stroke-width="0.8"/>');
      const step = zMax / 2;
      [-zMax, -step, 0, step, zMax].forEach((v) => {
        const y = cbY + cbH * (1 - (v / zMax + 1) / 2);
        parts.push(T(cbX + cbW + 4, y + 3.5, v.toFixed(1), { size: style.axisSize - 2, fill: '#555', font: style.font }));
      });
      parts.push('<text x="' + r1(cbX + cbW / 2) + '" y="' + r1(cbY - 8) + '" font-family="' + esc(family(style.font))
        + '" font-size="' + (style.axisSize - 1) + '" fill="#333" text-anchor="middle">Z-score</text>');
    }

    parts.push('</svg>');
    return parts.join('');
  }

  /* 结果表：CSV（激酶打分 + 激酶-底物连接两张都出） */
  function scoresCsv(res) {
    const head = 'Kinase.Gene,mS,m,Enrichment,z.score,p.value,FDR,significant\n';
    return head + (res.scores || []).map((s) => [
      s.kinase, s.mS, s.m, s.enrichment, s.z, s.p, s.fdr, s.significant ? 'yes' : 'no',
    ].join(',')).join('\n');
  }
  function linksCsv(res) {
    const head = 'Kinase.Gene,Substrate.Gene,Substrate.Mod,Source,log2FC,p.value,Peptide\n';
    return head + (res.links || []).map((l) => [
      l.kinase, l.substrate, l.site, l.source, l.log2FC, l.p == null ? '' : l.p, '"' + (l.peptide || '') + '"',
    ].join(',')).join('\n');
  }

  root.KS = { DEFAULT_STYLE: DEFAULT_STYLE, render: render, pick: pick, scoresCsv: scoresCsv, linksCsv: linksCsv, fmtP: fmtP };
})(typeof window !== 'undefined' ? window : globalThis);
