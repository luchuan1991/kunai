/* 基因差异表达散点图内核（ranked DEG scatter）
 *
 * 输入：三列 基因 / log2FoldChange / pvalue。
 * 出图：按 log2FC 从大到小排序后铺在 X 轴上（X 只是名次，不标具体值），
 *       Y 是 log2FC；点半径 ∝ |log2FC|，颜色按 p 值（p 小=红、p 大=蓝）；
 *       阈值 ±log2FC 各画一条水平虚线，中线画垂直虚线；TopN 基因标名字。
 *
 * 口径
 * ----
 * 1. X 轴是**名次**不是数值：排序后 1..n，所以不要读成"某个基因在某个 log2FC 处"。
 * 2. 半径按 |log2FC| 线性映射，负值也按绝对值放大（两端都大）。
 * 3. 颜色 t = (p - p最小)/(p最大 - p最小)，0→红、1→蓝；p 值跨好几个数量级时
 *    绝大多数点会落在红端，这是数据本身如此，不是配色坏了。
 * 4. TopN 取 |log2FC| 最大的 N 个基因标注基因名，N 由参数给定。
 * 5. render() 返回纯 SVG 字符串，交给 VExport 出 PNG / PDF / TIFF。
 */
(function (root) {
  'use strict';

  const DEFAULT_STYLE = {
    width: 900, height: 600,
    title: '', font: 'Arial', titleSize: 14, titleColor: '#1c2230', titleBold: false,
    xlab: '', ylab: 'value', ylabSize: 11,
    axisColor: '#4d4d4d', axisTicks: 4, grid: true, gridColor: '#eef0f4',
    labelSize: 9, legendSize: 9.5, geneLabelSize: 7,
    legend: true,
    minR: 2, maxR: 7.5, pointOpacity: 0.9,
    negColor: '#E04B34',   /* p 最小 → 红 */
    posColor: '#3F63AE',   /* p 最大 → 蓝 */
    dashColor: '#333333',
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
  function r2(v) { return Math.round(v * 100) / 100; }
  function isNum(v) { return v != null && String(v).trim() !== '' && isFinite(parseFloat(v)); }
  function niceStep(span, target) {
    if (!(span > 0)) return 1;
    const raw = span / Math.max(1, target);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const f = raw / mag;
    return mag * (f <= 1 ? 1 : f <= 2.5 ? 2 : f <= 5 ? 5 : 10);
  }
  function ticksOf(lo, hi, target) {
    if (!(hi > lo)) hi = lo + 1;
    const step = niceStep(hi - lo, target || 4);
    const out = [];
    for (let v = Math.ceil(lo / step - 1e-9) * step; v <= hi + 1e-9; v += step) out.push(+v.toFixed(10));
    if (!out.length) out.push(lo, hi);
    return { ticks: out, step: step };
  }
  function fmt(v, step) {
    if (Math.abs(v - Math.round(v)) < 1e-9) return String(Math.round(v));
    let dec = Math.max(0, -Math.floor(Math.log10(step) + 1e-9));
    while (dec < 6 && Math.abs(+(step * Math.pow(10, dec)).toFixed(6) - Math.round(step * Math.pow(10, dec))) > 1e-9) dec++;
    const s = (Math.abs(v) < step * 1e-9 ? 0 : v).toFixed(dec);
    return s === '-0' ? '0' : s;
  }
  function hex2rgb(h) {
    if (Array.isArray(h)) return h;
    const s = String(h || '').replace('#', '');
    if (s.length === 3) {
      return [parseInt(s[0] + s[0], 16), parseInt(s[1] + s[1], 16), parseInt(s[2] + s[2], 16)];
    }
    if (s.length >= 6) {
      return [parseInt(s.slice(0, 2), 16), parseInt(s.slice(2, 4), 16), parseInt(s.slice(4, 6), 16)];
    }
    return [128, 128, 128];
  }
  function mixColor(cA, cB, t) {
    const c1 = hex2rgb(cA), c2 = hex2rgb(cB);
    const f = Math.max(0, Math.min(1, t));
    const r = Math.round(c1[0] + (c2[0] - c1[0]) * f);
    const g = Math.round(c1[1] + (c2[1] - c1[1]) * f);
    const b = Math.round(c1[2] + (c2[2] - c1[2]) * f);
    return '#' + [r, g, b].map((v) => ('0' + v.toString(16)).slice(-2)).join('');
  }

  /* ---------------- 解析 ---------------- */
  function parseRows(rows) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (t.length < 3) throw new Error('至少要有表头 + 2 行数据');
    const head = t[0].map((c) => String(c == null ? '' : c).trim());
    const findCol = (re) => head.findIndex((h) => re.test(h));

    let ig = findCol(/^(gene|row|name|基因|基因名)$/i);
    let il = findCol(/^log2\s*fold|log2fc|logfc/i);
    let ip = findCol(/^(pvalue|p[\s_-]?value|p|p值)$/i);
    if (ig < 0) ig = 0;
    if (il < 0) il = 1;
    if (ip < 0) ip = 2;

    const items = [];
    let skipped = 0;
    for (let i = 1; i < t.length; i++) {
      const r = t[i];
      const nm = r[ig] == null ? '' : String(r[ig]).trim();
      const lfc = parseFloat(r[il]);
      const pv = parseFloat(r[ip]);
      if (!nm || !isFinite(lfc)) { skipped++; continue; }
      items.push({ name: nm, lfc: lfc, p: isFinite(pv) ? pv : NaN });
    }
    if (!items.length) throw new Error('没有可用的基因行');

    /* 按 log2FC 降序 */
    items.sort((a, b) => b.lfc - a.lfc);

    const ps = items.map((d) => d.p).filter((v) => isFinite(v));
    const pMin = ps.length ? Math.min.apply(null, ps) : NaN;
    const pMax = ps.length ? Math.max.apply(null, ps) : NaN;
    const maxAbs = Math.max.apply(null, items.map((d) => Math.abs(d.lfc)));

    return {
      items: items, skipped: skipped,
      lfcMin: items[items.length - 1].lfc,
      lfcMax: items[0].lfc,
      maxAbs: maxAbs, pMin: pMin, pMax: pMax,
      yname: head[il] || 'value',
    };
  }

  /* ---------------- 出图 ---------------- */
  function render(data, stIn, opts) {
    const st = Object.assign({}, DEFAULT_STYLE, stIn || {});
    const o = opts || {};
    const threshold = isFinite(+o.threshold) ? +o.threshold : 1;
    const topN = Math.max(0, parseInt(o.topN, 10) || 0);

    const W = Math.max(520, +st.width || 900), H = Math.max(360, +st.height || 600);
    const font = st.font || 'Arial';
    const showLegend = st.legend !== false;

    const ml = 64, mr = showLegend ? 176 : 34, mt = st.title ? 52 : 34, mb = 56;
    const L = ml, R = W - mr, Tp = mt, Bt = H - mb;

    /* Y 范围：以 0 对称，取 maxAbs 上浮到整步 */
    const yAbs = Math.max(threshold * 1.15, data.maxAbs * 1.12);
    const y0 = -yAbs, y1 = yAbs;
    const Y = (v) => Bt - (v - y0) / ((y1 - y0) || 1) * (Bt - Tp);

    const N = data.items.length;
    const X = (i) => L + (N <= 1 ? 0.5 : i / (N - 1)) * (R - L);

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(font)) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#fff"/>');

    /* 网格 + Y 刻度 */
    const yt = ticksOf(y0, y1, +st.axisTicks || 4);
    if (st.grid) {
      yt.ticks.forEach((v) => {
        out.push('<line x1="' + L + '" y1="' + r2(Y(v)) + '" x2="' + R + '" y2="' + r2(Y(v))
          + '" stroke="' + esc(st.gridColor || '#eef0f4') + '" stroke-width="0.9"/>');
      });
    }
    const axCol = st.axisColor || '#4d4d4d';
    out.push('<rect x="' + L + '" y="' + Tp + '" width="' + (R - L) + '" height="' + (Bt - Tp)
      + '" fill="none" stroke="' + esc(axCol) + '" stroke-width="1.1"/>');
    const tSize = +st.labelSize || 9;
    yt.ticks.forEach((v) => {
      out.push(T(L - 8, Y(v) + tSize * 0.35, fmt(v, yt.step),
        { size: tSize, font: font, fill: '#333', anchor: 'end' }));
    });

    /* 阈值虚线（±threshold） */
    const dCol = st.dashColor || '#333';
    [threshold, -threshold].forEach((v) => {
      out.push('<line x1="' + L + '" y1="' + r2(Y(v)) + '" x2="' + R + '" y2="' + r2(Y(v))
        + '" stroke="' + esc(dCol) + '" stroke-width="1" stroke-dasharray="4 3"/>');
    });
    /* 中线竖直虚线 */
    out.push('<line x1="' + r2((L + R) / 2) + '" y1="' + Tp + '" x2="' + r2((L + R) / 2) + '" y2="' + Bt
      + '" stroke="' + esc(dCol) + '" stroke-width="1" stroke-dasharray="4 3"/>');

    /* 点：半径 ∝ |log2FC|，颜色 ∝ p */
    const minR = +st.minR || 2, maxR = +st.maxR || 7.5;
    const op = Math.max(0.2, Math.min(1, st.pointOpacity == null ? 0.9 : +st.pointOpacity));
    const radiusOf = (v) => {
      const f = data.maxAbs > 0 ? Math.abs(v) / data.maxAbs : 0;
      return minR + f * (maxR - minR);
    };
    const colorOf = (p) => {
      if (!isFinite(p) || !isFinite(data.pMin)) return '#999999';
      const t = data.pMax > data.pMin ? (p - data.pMin) / (data.pMax - data.pMin) : 0;
      return mixColor(st.negColor, st.posColor, t);
    };

    data.items.forEach((d, i) => {
      out.push('<circle cx="' + r2(X(i)) + '" cy="' + r2(Y(d.lfc)) + '" r="' + r2(radiusOf(d.lfc))
        + '" fill="' + esc(colorOf(d.p)) + '" fill-opacity="' + op + '" stroke="none"/>');
    });

    /* TopN 基因标注（|log2FC| 最大的 N 个） */
    if (topN > 0) {
      const byAbs = data.items.map((d, i) => ({ d: d, i: i }))
        .sort((a, b) => Math.abs(b.d.lfc) - Math.abs(a.d.lfc)).slice(0, topN);
      const gS = +st.geneLabelSize || 7;
      byAbs.forEach(({ d, i }) => {
        const cx = X(i), cy = Y(d.lfc);
        const right = i > (N - 1) / 2;       /* 后半段（负 log2FC）标签放左 */
        out.push(T(cx + (right ? -8 : 8), cy + gS * 0.34, d.name, {
          size: gS, font: font, fill: '#B03A2E', anchor: right ? 'end' : 'start',
        }));
      });
    }

    /* 轴标题 */
    if (st.ylab) out.push(T(16, (Tp + Bt) / 2, st.ylab,
      { size: +st.ylabSize || 11, font: font, fill: '#222', anchor: 'middle', rotate: -90 }));
    if (st.xlab) out.push(T((L + R) / 2, Bt + tSize * 3.2, st.xlab,
      { size: tSize, font: font, fill: '#222', anchor: 'middle' }));

    /* 右侧两个图例：点大小 + p 值色标 */
    if (showLegend) {
      const lx = R + 26;
      const lgS = +st.legendSize || 9.5;
      /* 点大小图例 */
      out.push(T(lx, Tp + 8, 'Log2FoldChange', { size: lgS + 0.5, font: font, fill: '#222' }));
      const sizeShows = [0, data.maxAbs / 2, data.maxAbs];
      let sy = Tp + 34;
      sizeShows.forEach((v) => {
        const rr = radiusOf(v);
        sy += Math.max(rr, 4);
        out.push('<circle cx="' + r2(lx + 14) + '" cy="' + r2(sy) + '" r="' + r2(rr)
          + '" fill="#333"/>');
        out.push(T(lx + 34, sy + 3, String(Math.round(v * 10) / 10),
          { size: lgS - 0.5, font: font, fill: '#333' }));
        sy += Math.max(rr, 4) + 10;
      });
      /* p 值色标（竖条，上=1 蓝、下=0 红） */
      const cbX = lx + 6, cbTop = sy + 18, cbH = Math.max(70, Math.min(110, H * 0.18));
      const cbW = 11;
      const steps = 24;
      for (let k = 0; k < steps; k++) {
        const t = 1 - k / (steps - 1);        /* 从上到下：t 1→0（蓝→红） */
        out.push('<rect x="' + cbX + '" y="' + r2(cbTop + (cbH / steps) * k) + '" width="' + cbW
          + '" height="' + r2(cbH / steps + 0.6) + '" fill="' + esc(mixColor(st.negColor, st.posColor, t)) + '"/>');
      }
      out.push('<rect x="' + cbX + '" y="' + r2(cbTop) + '" width="' + cbW + '" height="' + r2(cbH)
        + '" fill="none" stroke="#999" stroke-width="0.6"/>');
      out.push(T(cbX + cbW + 8, cbTop + 5, '1', { size: lgS - 0.5, font: font, fill: '#333' }));
      out.push(T(cbX + cbW + 8, cbTop + cbH, '0', { size: lgS - 0.5, font: font, fill: '#333' }));
    }

    if (st.title) {
      out.push(T(W / 2, 26, st.title, {
        size: +st.titleSize || 14, font: font, fill: st.titleColor || '#1c2230',
        anchor: 'middle', weight: st.titleBold ? '700' : '',
      }));
    }
    out.push('</svg>');
    return out.join('');
  }

  function toCsv(data) {
    const out = [['rank', 'gene', 'log2FoldChange', 'pvalue', 'abs_log2FC', 'pass_threshold'].join(',')];
    data.items.forEach((d, i) => {
      out.push([i + 1, d.name, d.lfc, isFinite(d.p) ? d.p : '',
        Math.abs(d.lfc).toFixed(4), Math.abs(d.lfc) >= 1 ? 'yes' : 'no'].join(','));
    });
    return '\ufeff' + out.join('\n');
  }

  root.DEG = {
    DEFAULT_STYLE: DEFAULT_STYLE,
    parseRows: parseRows, render: render, toCsv: toCsv,
  };
})(typeof window !== 'undefined' ? window : this);
