/* KEGG 富集出图：柱状图 / 气泡图 / 网络图 / 圈图（纯 SVG，无依赖）
 *
 * 输入是后端 /api/kegg/enrich 的结果（rows 已按 p 升序、含 padj 与 richFactor），
 * 这里只负责"截前 N 条 + 排版 + 上色"，不做统计。
 */
(function (root) {
  'use strict';

  const DEFAULT_STYLE = {
    width: 760,
    height: 760,
    maxItems: 20,        // 柱状/气泡/圈图展示条数（对齐平台默认 p 值前 20）
    networkTop: 5,       // 网络图展示通路数（对齐平台默认 p 值前 5）
    xMetric: 'rich',     // rich=RichFactor | logp=-log10(padj)
    barColor: '#4C72B0',
    colorBy: 'padj',     // padj=按显著性上色 | none=单色
    colorLow: '#2C5F9E', // 高显著（小 p）
    colorHigh: '#E9A46B',// 低显著（大 p）
    pointMin: 4,
    pointMax: 13,
    fontSize: 12,
    labelSize: 11,
    titleSize: 18,
    title: '',
    showValue: false,
    grid: true,
    truncate: 42,        // 通路名截断长度
    font: 'Arial',
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function family(f) { return '"' + (f || 'Arial') + '", "Microsoft YaHei", "PingFang SC", sans-serif'; }
  function T(x, y, text, o) {
    o = o || {};
    const tr = o.rotate ? ' transform="rotate(' + o.rotate + ' ' + (Math.round(x * 10) / 10) + ' ' + (Math.round(y * 10) / 10) + ')"' : '';
    return '<text x="' + (Math.round(x * 10) / 10) + '" y="' + (Math.round(y * 10) / 10) + '"'
      + ' font-family="' + esc(family(o.font)) + '" font-size="' + o.size + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + ' fill="' + esc(o.fill || '#333') + '"'
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + '>' + esc(text) + '</text>';
  }
  function cjk(ch) { return /[\u3400-\u9FFF]/.test(ch); }
  function textW(s, size) {
    let w = 0;
    for (const ch of String(s)) w += cjk(ch) ? size : size * 0.55;
    return w;
  }
  function cut(s, n) {
    s = String(s || '');
    let w = 0, out = '';
    for (const ch of s) {
      w += cjk(ch) ? 2 : 1;
      if (w > n * 2) return out + '…';
      out += ch;
    }
    return out;
  }
  /* 按可用像素宽度截断（比按字数截断可靠，中英文混排时不会一边溢出） */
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
    if (p < 1e-4) return p.toExponential(1).replace('e-', 'e-');
    return p.toFixed(4);
  }
  function niceTicks(min, max, n) {
    n = n || 5;
    if (!isFinite(min) || !isFinite(max) || min === max) { min = min || 0; max = (max || 1) * 1.2; }
    const raw = (max - min) / n;
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const k = raw / mag;
    const step = (k >= 7.5 ? 10 : k >= 3.5 ? 5 : k >= 1.5 ? 2 : 1) * mag;
    const lo = Math.floor(min / step) * step, hi = Math.ceil(max / step) * step;
    const ticks = [];
    for (let v = lo; v <= hi + step / 2; v += step) ticks.push(Math.abs(v) < step / 1e6 ? 0 : v);
    return { ticks, lo, hi, step };
  }
  function hex2rgb(h) {
    h = String(h).replace('#', '');
    if (h.length === 3) h = h.split('').map((c) => c + c).join('');
    return [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16)];
  }
  function mix(a, b, t) {
    const A = hex2rgb(a), B = hex2rgb(b);
    const r = A.map((v, i) => Math.round(v + (B[i] - v) * Math.max(0, Math.min(1, t))));
    return 'rgb(' + r.join(',') + ')';
  }
  /* 显著性上色：p 越小越接近 colorLow；用 -log10 分位映射，避免被单个极小 p 拉偏。
   * colorBy='fc' 时改按该通路的平均 log2FC 上色（红上调、蓝下调），需要传 row。 */
  function pColor(st, p, pMin, pMax, row) {
    if (st.colorBy === 'none') return st.barColor;
    if (st.colorBy === 'aspect') {
      const AC = st.aspectColors || { BP: '#C0392B', CC: '#2C5F9E', MF: '#2E8B57' };
      return AC[(row && row.aspect) || 'BP'] || AC.BP;
    }
    if (st.colorBy === 'fc') {
      const v = row && typeof row.meanFC === 'number' ? row.meanFC : 0;
      const cap = st.fcCap || 2;
      const t = Math.max(-1, Math.min(1, v / cap));
      return t >= 0 ? mix('#F4F4F4', st.colorUp || '#C0392B', t) : mix('#F4F4F4', st.colorDown || '#2C5F9E', -t);
    }
    const a = Math.log10(Math.max(p, 1e-300));
    const lo = Math.log10(Math.max(pMin, 1e-300)), hi = Math.log10(Math.max(pMax, pMin * 1.0001));
    const t = (a - lo) / ((hi - lo) || 1);       // 0=最显著
    return mix(st.colorLow, st.colorHigh, t);
  }

  function topRows(res, n) {
    const rows = (res && res.rows) || [];
    return rows.slice(0, Math.max(1, n));
  }
  function metric(st, r) {
    return st.xMetric === 'logp' ? -Math.log10(Math.max(r.padj || r.p, 1e-300)) : r.richFactor;
  }
  function metricLabel(st) {
    return st.xMetric === 'logp' ? '−log10(padj)' : 'RichFactor';
  }

  function svgWrap(st, inner) {
    const W = Math.round(st.width), H = Math.round(st.height);
    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(family(st.font)) + '">'
      + '<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"></rect>' + inner + '</svg>';
  }

  /* ============================ 柱状图 ============================ */
  function figBar(res, styleIn) {
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    const rows = topRows(res, st.maxItems);
    if (!rows.length) return emptyFig(st, '没有可展示的通路');
    const W = Math.round(st.width), H = Math.round(st.height);
    const labels = rows.map((r) => cut(r.name.replace(/\s*-\s*Homo sapiens.*$/i, ''), st.truncate));
    const padL = Math.min(W * 0.46, Math.max(120, Math.max.apply(null, labels.map((l) => textW(l, st.labelSize))) + 16));
    const pad = { l: padL, r: 56, t: st.title ? 52 : 26, b: 62 };
    const x0 = pad.l, x1 = W - pad.r, y0 = H - pad.b, y1 = pad.t;
    const vals = rows.map((r) => metric(st, r));
    const tx = niceTicks(0, Math.max.apply(null, vals) * 1.12, 5);
    const X = (v) => x0 + (v - tx.lo) / (tx.hi - tx.lo || 1) * (x1 - x0);
    const rowH = (y0 - y1) / rows.length;
    const pmin = Math.min.apply(null, rows.map((r) => r.padj || r.p));
    const pmax = Math.max.apply(null, rows.map((r) => r.padj || r.p));

    let s = '';
    if (st.grid) {
      tx.ticks.forEach((t) => {
        s += '<line x1="' + X(t) + '" y1="' + y1 + '" x2="' + X(t) + '" y2="' + y0 + '" stroke="#EEF1F7"></line>';
      });
    }
    rows.forEach((r, i) => {
      const y = y1 + rowH * i + rowH * 0.19;
      const h = rowH * 0.62;
      const x = X(vals[i]);
      const c = pColor(st, r.padj || r.p, pmin, pmax, r);
      s += '<rect x="' + x0 + '" y="' + y.toFixed(1) + '" width="' + Math.max(1, x - x0).toFixed(1)
        + '" height="' + h.toFixed(1) + '" fill="' + c + '" rx="1.5"><title>'
        + esc(r.name + ' | ' + r.hits + '/' + r.size + ' | p=' + fmtP(r.p) + ' | padj=' + fmtP(r.padj))
        + '</title></rect>'
        + T(x0 - 8, (y + h / 2 + st.labelSize * 0.36).toFixed(1), labels[i],
          { anchor: 'end', size: st.labelSize, fill: '#3A4252', font: st.font });
      if (st.showValue) {
        s += T(x + 5, y + h / 2 + st.labelSize * 0.36, fmtP(r.padj || r.p),
          { size: st.labelSize - 1, fill: '#6B7484', font: st.font });
      }
    });
    s += '<line x1="' + x0 + '" y1="' + y0 + '" x2="' + x1 + '" y2="' + y0 + '" stroke="#9AA3B2" stroke-width="1.3"></line>';
    tx.ticks.forEach((t) => {
      s += '<line x1="' + X(t) + '" y1="' + y0 + '" x2="' + X(t) + '" y2="' + (y0 + 4) + '" stroke="#9AA3B2"></line>'
        + T(X(t), y0 + st.fontSize + 8, String(+t.toFixed(4)), { anchor: 'middle', size: st.fontSize, fill: '#4A5262', font: st.font });
    });
    s += T((x0 + x1) / 2, H - 14, metricLabel(st), { anchor: 'middle', size: st.fontSize + 2, fill: '#26303F', font: st.font });
    if (st.title) s += T(W / 2, 30, st.title, { anchor: 'middle', size: st.titleSize, weight: 600, fill: '#1C2230', font: st.font });
    return svgWrap(st, s);
  }

  /* ============================ 气泡图 ============================ */
  function figBubble(res, styleIn) {
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    const rows = topRows(res, st.maxItems);
    if (!rows.length) return emptyFig(st, '没有可展示的通路');
    const W = Math.round(st.width), H = Math.round(st.height);
    const labels = rows.map((r) => cut(r.name.replace(/\s*-\s*Homo sapiens.*$/i, ''), st.truncate));
    const padL = Math.min(W * 0.46, Math.max(120, Math.max.apply(null, labels.map((l) => textW(l, st.labelSize))) + 16));
    const pad = { l: padL, r: 96, t: st.title ? 52 : 26, b: 62 };
    const x0 = pad.l, x1 = W - pad.r, y0 = H - pad.b, y1 = pad.t;
    const vals = rows.map((r) => metric(st, r));
    const tx = niceTicks(Math.min(0, Math.min.apply(null, vals)), Math.max.apply(null, vals) * 1.1, 5);
    const X = (v) => x0 + (v - tx.lo) / (tx.hi - tx.lo || 1) * (x1 - x0);
    const rowH = (y0 - y1) / rows.length;
    const Y = (i) => y1 + rowH * (i + 0.5);
    const hitMax = Math.max.apply(null, rows.map((r) => r.hits));
    const R = (h) => st.pointMin + (h / hitMax) * (st.pointMax - st.pointMin);
    const pmin = Math.min.apply(null, rows.map((r) => r.padj || r.p));
    const pmax = Math.max.apply(null, rows.map((r) => r.padj || r.p));

    let s = '';
    if (st.grid) {
      tx.ticks.forEach((t) => {
        s += '<line x1="' + X(t) + '" y1="' + y1 + '" x2="' + X(t) + '" y2="' + y0 + '" stroke="#EEF1F7"></line>';
      });
    }
    rows.forEach((r, i) => {
      const cx = X(vals[i]), cy = Y(i);
      s += '<circle cx="' + cx.toFixed(1) + '" cy="' + cy.toFixed(1) + '" r="' + R(r.hits).toFixed(1)
        + '" fill="' + pColor(st, r.padj || r.p, pmin, pmax, r) + '" fill-opacity="0.82"><title>'
        + esc(r.name + ' | ' + r.hits + '/' + r.size + ' | RichFactor=' + r.richFactor.toFixed(2)
          + ' | p=' + fmtP(r.p) + ' | padj=' + fmtP(r.padj)) + '</title></circle>'
        + T(x0 - 10, cy + st.labelSize * 0.36, labels[i], { anchor: 'end', size: st.labelSize, fill: '#3A4252', font: st.font });
    });
    s += '<line x1="' + x0 + '" y1="' + y0 + '" x2="' + x1 + '" y2="' + y0 + '" stroke="#9AA3B2" stroke-width="1.3"></line>';
    tx.ticks.forEach((t) => {
      s += '<line x1="' + X(t) + '" y1="' + y0 + '" x2="' + X(t) + '" y2="' + (y0 + 4) + '" stroke="#9AA3B2"></line>'
        + T(X(t), y0 + st.fontSize + 8, String(+t.toFixed(3)), { anchor: 'middle', size: st.fontSize, fill: '#4A5262', font: st.font });
    });
    s += T((x0 + x1) / 2, H - 14, metricLabel(st), { anchor: 'middle', size: st.fontSize + 2, fill: '#26303F', font: st.font });

    // 右侧双图例：点大小（命中数）+ 颜色（−log10 padj）
    const lx = x1 + 14;
    let ly = y1 + 6;
    s += T(lx, ly, '命中数', { size: st.fontSize, fill: '#26303F', font: st.font, weight: 600 });
    const ex = [Math.round(hitMax * 0.25) || 1, Math.round(hitMax * 0.6) || 2, hitMax];
    ex.forEach((h, i) => {
      const cy = ly + 16 + i * (st.pointMax + 6);
      s += '<circle cx="' + (lx + st.pointMax) + '" cy="' + cy + '" r="' + R(h) + '" fill="none" stroke="#6B7484" stroke-width="1.2"></circle>'
        + T(lx + st.pointMax * 2 + 8, cy + 4, String(h), { size: st.fontSize - 1, fill: '#4A5262', font: st.font });
    });
    ly += 16 + ex.length * (st.pointMax + 6) + 14;
    s += T(lx, ly, st.legendColorLabel || '−log10(padj)', { size: st.fontSize, fill: '#26303F', font: st.font, weight: 600 });
    const steps = 6, bh = 44;
    for (let i = 0; i < steps; i++) {
      const t = i / (steps - 1);
      s += '<rect x="' + lx + '" y="' + (ly + 6 + i * (bh / steps)) + '" width="12" height="' + (bh / steps) + '" fill="'
        + mix(st.colorHigh, st.colorLow, t) + '"></rect>';
    }
    s += T(lx + 18, ly + 6 + bh - 2, '高', { size: st.fontSize - 1, fill: '#4A5262', font: st.font })
      + T(lx + 18, ly + 14, '低', { size: st.fontSize - 1, fill: '#4A5262', font: st.font });

    if (st.title) s += T(W / 2, 30, st.title, { anchor: 'middle', size: st.titleSize, weight: 600, fill: '#1C2230', font: st.font });
    return svgWrap(st, s);
  }

  /* ============================ 网络图（通路-代谢物） ============================ */
  function figNetwork(res, styleIn) {
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    const rows = topRows(res, st.networkTop);
    if (!rows.length) return emptyFig(st, '没有可展示的通路');
    const W = Math.round(st.width), H = Math.round(st.height);
    const cx = W / 2, cy = H / 2 + (st.title ? 12 : 0);
    const Rp = Math.min(W, H) * 0.17;
    const Rc = Math.min(W, H) * 0.40;

    // 通路节点均分在一个内圈上
    const hubs = rows.map((r, i) => {
      const ang = -Math.PI / 2 + (i / rows.length) * Math.PI * 2;
      return { r, ang, x: cx + Math.cos(ang) * Rp, y: cy + Math.sin(ang) * Rp, color: palette(i) };
    });
    // 化合物：归属到它命中的第一个通路（在 topN 里），沿该通路的角度扇区向外排
    const seen = {};
    const nodes = [];
    hubs.forEach((h, hi) => {
      const comps = h.r.compounds || [];
      comps.forEach((cid, k) => {
        if (seen[cid]) { seen[cid].hubs.push(hi); return; }
        const spread = Math.min(0.55, (Math.PI * 2 / hubs.length) * 0.42);
        const t = comps.length > 1 ? k / (comps.length - 1) - 0.5 : 0;
        const ang = h.ang + t * spread * 2;
        const rad = Rc * (0.72 + 0.28 * ((k % 3) / 2));
        const node = { id: cid, x: cx + Math.cos(ang) * rad, y: cy + Math.sin(ang) * rad, hubs: [hi] };
        seen[cid] = node;
        nodes.push(node);
      });
    });

    let s = '';
    // 连线
    nodes.forEach((n) => {
      n.hubs.forEach((hi) => {
        const h = hubs[hi];
        s += '<line x1="' + h.x.toFixed(1) + '" y1="' + h.y.toFixed(1) + '" x2="' + n.x.toFixed(1) + '" y2="' + n.y.toFixed(1)
          + '" stroke="' + h.color + '" stroke-opacity="0.28" stroke-width="1"></line>';
      });
    });
    // 叶子节点（化合物 / 基因）
    nodes.forEach((n) => {
      s += '<circle cx="' + n.x.toFixed(1) + '" cy="' + n.y.toFixed(1) + '" r="3.2" fill="#8FA3BF" fill-opacity="0.9"><title>'
        + esc(n.id) + '</title></circle>';
      /* 叶子标签默认关（KEGG 化合物 ID 数量多、挤在一起）；DO 这类叶子是基因符号，打开更好读 */
      if (st.leafLabel && nodes.length <= 60) {
        const right = n.x >= cx;
        s += '<text x="' + (n.x + (right ? 6 : -6)).toFixed(1) + '" y="' + (n.y + 3).toFixed(1)
          + '" font-size="' + Math.max(7, st.labelSize - 3.5) + '" font-family="' + esc(family(st.font))
          + '" fill="#6b7484" text-anchor="' + (right ? 'start' : 'end') + '">' + esc(n.id) + '</text>';
      }
    });
    // 通路节点
    hubs.forEach((h, i) => {
      const r0 = 10 + Math.min(10, h.r.hits * 0.6);
      s += '<circle cx="' + h.x.toFixed(1) + '" cy="' + h.y.toFixed(1) + '" r="' + r0.toFixed(1) + '" fill="' + h.color
        + '" fill-opacity="0.9" stroke="#fff" stroke-width="1.5"><title>'
        + esc(h.r.name + ' | ' + h.r.hits + '/' + h.r.size + ' | padj=' + fmtP(h.r.padj)) + '</title></circle>';
      const dir = Math.cos(h.ang) >= 0 ? 1 : -1;
      const lx = h.x + dir * (r0 + 8);
      s += '<text x="' + lx.toFixed(1) + '" y="' + (h.y + 4).toFixed(1) + '" font-size="' + st.labelSize
        + '" font-family="' + esc(family(st.font)) + '" fill="#2B3444" font-weight="600" stroke="#fff" stroke-width="3"'
        + ' paint-order="stroke" text-anchor="' + (dir > 0 ? 'start' : 'end') + '">'
        + esc(cut(h.r.name.replace(/\s*-\s*Homo sapiens.*$/i, ''), 26)) + '</text>';
    });
    // 图例
    hubs.forEach((h, i) => {
      const y = H - 18 - (hubs.length - 1 - i) * (st.fontSize + 6);
      s += '<circle cx="14" cy="' + (y - 4) + '" r="4" fill="' + h.color + '"></circle>'
        + T(24, y, cut(h.r.name.replace(/\s*-\s*Homo sapiens.*$/i, ''), 40), { size: st.fontSize - 1, fill: '#4A5262', font: st.font });
    });
    if (hubs.length <= 1) {
      s += T(W - 16, H - 16, '仅 1 条通路命中，网络图信息量有限', { anchor: 'end', size: st.fontSize - 1, fill: '#8b94a5', font: st.font });
    }
    if (st.title) s += T(W / 2, 30, st.title, { anchor: 'middle', size: st.titleSize, weight: 600, fill: '#1C2230', font: st.font });
    return svgWrap(st, s);
  }

  const NET_COLORS = ['#4C72B0', '#C44E52', '#55A868', '#8172B3', '#DD8452', '#937860', '#DA8BC3', '#4DBBD5'];
  function palette(i) { return NET_COLORS[i % NET_COLORS.length]; }

  /* ============================ 圈图 ============================ */
  function figCircle(res, styleIn) {
    const st = Object.assign({}, DEFAULT_STYLE, styleIn || {});
    const rows = topRows(res, st.maxItems);
    if (!rows.length) return emptyFig(st, '没有可展示的通路');
    const W = Math.round(st.width), H = Math.round(st.height);
    const cx = W / 2, cy = H / 2 + (st.title ? 10 : 0);
    const R = Math.min(W, H) * 0.235;
    /* 标签最大可能伸到哪个半径：先算出来，截断宽度和肘线位置都据此对齐，
     * 否则名字会按「理想宽度」截断、实际却画到画布外（曾出现右侧被裁掉半行） */
    const r2max = R + 18 + Math.min(150, Math.min(W, H) * 0.16);
    const labelRoom = (side) => (side > 0 ? W - (cx + r2max + 16) : cx - r2max - 16);
    const total = rows.reduce((a, r) => a + Math.max(1, r.hits), 0);
    const logps = rows.map((r) => -Math.log10(Math.max(r.padj || r.p, 1e-300)));
    const lmax = Math.max.apply(null, logps);
    const pmin = Math.min.apply(null, rows.map((r) => r.padj || r.p));
    const pmax = Math.max.apply(null, rows.map((r) => r.padj || r.p));

    let s = '';
    const labels = [];
    let acc = -Math.PI / 2;
    const gap = 0.012;
    rows.forEach((r, i) => {
      const ang = (Math.max(1, r.hits) / total) * Math.PI * 2;
      const a0 = acc + gap, a1 = acc + ang - gap;
      acc += ang;
      const len = Math.max(0.004, logps[i] / lmax);
      const r1 = R, r2 = R + 18 + len * Math.min(150, Math.min(W, H) * 0.16);
      const c = pColor(st, r.padj || r.p, pmin, pmax, r);
      // 扇环：用两条弧 + 两条径向线拼
      s += sector(cx, cy, r1, r2, a0, a1, c, r);
      // 外圈容量条（命中数占比）
      s += arcStroke(cx, cy, R - 8, a0, a1, '#D8DEE9', 6);
      // 先记下标签锚点，等所有扇区画完再统一防重叠
      const mid = (a0 + a1) / 2;
      labels.push({
        mid, r2,
        name: fitText(r.name.replace(/\s*-\s*Homo sapiens.*$/i, ''), st.labelSize,
          Math.max(60, labelRoom(Math.cos(mid) >= 0 ? 1 : -1))),
        sub: r.hits + '/' + r.size + '  padj=' + fmtP(r.padj),
        y0: cy + Math.sin(mid) * (r2 + 14),
        side: Math.cos(mid) >= 0 ? 1 : -1,
      });
    });

    // 标签防重叠：左右两侧各自按 y 排序，然后自上而下顶开，最小间距 2.1 行
    const lineH = st.labelSize + (st.labelSize - 2) + 6;
    [1, -1].forEach((side) => {
      const arr = labels.filter((l) => l.side === side).sort((a, b) => a.y0 - b.y0);
      let prev = -Infinity;
      arr.forEach((l) => {
        l.y = Math.max(l.y0, prev + lineH);
        prev = l.y;
      });
      // 越界的整体上移，保证不跑出画布
      const over = prev - (H - 16);
      if (over > 0) arr.forEach((l) => { l.y -= over; });
      arr.forEach((l) => {
        const lx = cx + side * (r2max + 12);
        s += '<path d="M' + (cx + Math.cos(l.mid) * l.r2).toFixed(1) + ',' + (cy + Math.sin(l.mid) * l.r2).toFixed(1)
          + ' L' + (cx + side * (l.r2 + 14)).toFixed(1) + ',' + l.y.toFixed(1)
          + ' L' + lx.toFixed(1) + ',' + l.y.toFixed(1) + '" fill="none" stroke="#C9D0DD" stroke-width="0.8"></path>'
          + T(lx + side * 3, l.y + st.labelSize * 0.2, l.name,
            { size: st.labelSize, fill: '#2B3444', font: st.font, anchor: side > 0 ? 'start' : 'end' })
          + T(lx + side * 3, l.y + st.labelSize * 1.15, l.sub,
            { size: st.labelSize - 2, fill: '#7B8496', font: st.font, anchor: side > 0 ? 'start' : 'end' });
      });
    });
    s += T(cx, cy - 4, 'Top ' + rows.length, { anchor: 'middle', size: st.fontSize + 2, fill: '#26303F', font: st.font, weight: 600 })
      + T(cx, cy + 14, st.unitLabel || '通路', { anchor: 'middle', size: st.fontSize, fill: '#7B8496', font: st.font });
    if (st.title) s += T(W / 2, 30, st.title, { anchor: 'middle', size: st.titleSize, weight: 600, fill: '#1C2230', font: st.font });
    return svgWrap(st, s);
  }

  function pt(cx, cy, r, a) { return [cx + Math.cos(a) * r, cy + Math.sin(a) * r]; }
  function arcStroke(cx, cy, r, a0, a1, color, w) {
    if (a1 - a0 <= 0) return '';
    const [x0, y0] = pt(cx, cy, r, a0), [x1, y1] = pt(cx, cy, r, a1);
    const large = a1 - a0 > Math.PI ? 1 : 0;
    return '<path d="M' + x0.toFixed(1) + ',' + y0.toFixed(1) + ' A' + r + ',' + r + ' 0 ' + large + ' 1 '
      + x1.toFixed(1) + ',' + y1.toFixed(1) + '" fill="none" stroke="' + color + '" stroke-width="' + w
      + '" stroke-linecap="butt"></path>';
  }
  function sector(cx, cy, r1, r2, a0, a1, color, row) {
    if (a1 <= a0) return '';
    const [x0, y0] = pt(cx, cy, r1, a0), [x1, y1] = pt(cx, cy, r2, a0);
    const [x2, y2] = pt(cx, cy, r2, a1), [x3, y3] = pt(cx, cy, r1, a1);
    const large = a1 - a0 > Math.PI ? 1 : 0;
    return '<path d="M' + x0.toFixed(1) + ',' + y0.toFixed(1)
      + ' L' + x1.toFixed(1) + ',' + y1.toFixed(1)
      + ' A' + r2 + ',' + r2 + ' 0 ' + large + ' 1 ' + x2.toFixed(1) + ',' + y2.toFixed(1)
      + ' L' + x3.toFixed(1) + ',' + y3.toFixed(1)
      + ' A' + r1 + ',' + r1 + ' 0 ' + large + ' 0 ' + x0.toFixed(1) + ',' + y0.toFixed(1) + ' Z"'
      + ' fill="' + color + '" fill-opacity="0.88"><title>'
      + esc(row.name + ' | ' + row.hits + '/' + row.size + ' | RichFactor=' + row.richFactor.toFixed(2)
        + ' | p=' + fmtP(row.p) + ' | padj=' + fmtP(row.padj)) + '</title></path>';
  }

  function emptyFig(st, msg) {
    const W = Math.round(st.width), H = Math.round(st.height);
    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H + '" viewBox="0 0 ' + W + ' ' + H + '">'
      + '<rect width="' + W + '" height="' + H + '" fill="#fff"></rect>'
      + '<text x="' + W / 2 + '" y="' + H / 2 + '" text-anchor="middle" font-size="14" fill="#8b94a5">' + esc(msg) + '</text></svg>';
  }

  function tableCsv(res) {
    const head = ['pathway_id', 'pathway', 'hits', 'pathway_size', 'RichFactor', 'pvalue', 'padj', 'compounds'];
    const body = (res.rows || []).map((r) => [r.id_org || r.id, '"' + String(r.name).replace(/"/g, '""') + '"',
      r.hits, r.size, r.richFactor.toFixed(4), r.p.toExponential(3), r.padj.toExponential(3),
      '"' + r.compounds.join(' ') + '"'].join(','));
    return '\ufeff' + [head.join(',')].concat(body).join('\n');
  }

  root.KG = { figBar, figBubble, figNetwork, figCircle, DEFAULT_STYLE, tableCsv, cut };
})(typeof globalThis !== 'undefined' ? globalThis : this);
