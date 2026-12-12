/* 桑基气泡图：左边「基因/代谢物 → 通路」桑基，右边同一 y 上叠气泡（x=Rich factor、大小=count、颜色=P）
 *
 * 为什么把两半画在同一张 SVG 里：气泡必须和桑基的通路条对齐才有意义（同一条通路一眼对两行）。
 * 纯字符串拼 SVG，无依赖。
 */
(function (root) {
  'use strict';

  const DEFAULTS = {
    width: 760,
    height: 820,
    labelSize: 9.5,
    titleSize: 14,
    title: '',
    xLabel: 'Rich factor',
    nodeGap: 1.4,        // 基因节点之间的间隙（px）
    nodeW: 9,            // 两侧节点条宽度
    linkOpacity: 0.55,
    pointMin: 3,
    pointMax: 15,
    grid: true,
    font: 'Arial',
    truncate: 34,
    pLabel: 'Pvalue',
    countLabel: 'Count',
    palette: ['#6D9EEB', '#F6B26B', '#93C47D', '#E06666', '#8E7CC3', '#76A5AF',
      '#C27BA0', '#B4A7D6', '#7FB3B3', '#D5A6BD', '#9FC5E8', '#FFD966'],
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function fam(f) { return '"' + (f || 'Arial') + '", "Microsoft YaHei", "PingFang SC", sans-serif'; }
  function r1(v) { return Math.round(v * 10) / 10; }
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
  function T(x, y, text, o) {
    o = o || {};
    const tr = o.rotate ? ' transform="rotate(' + o.rotate + ' ' + r1(x) + ' ' + r1(y) + ')"' : '';
    return '<text x="' + r1(x) + '" y="' + r1(y) + '" font-family="' + esc(fam(o.font))
      + '" font-size="' + o.size + '"' + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + ' fill="' + esc(o.fill || '#333') + '"' + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + tr + '>' + esc(text) + '</text>';
  }
  function hex2rgb(h) {
    h = String(h).replace('#', '');
    if (h.length === 3) h = h.split('').map((c) => c + c).join('');
    return [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16)];
  }
  function mix(a, b, t) {
    const A = hex2rgb(a), B = hex2rgb(b);
    const k = Math.max(0, Math.min(1, t));
    return 'rgb(' + A.map((v, i) => Math.round(v + (B[i] - v) * k)).join(',') + ')';
  }

  /* ============================ 解析 ============================ */
  function parse(rows) {
    const out = [];
    (rows || []).forEach((r) => {
      if (!r || !r.length) return;
      const path = String(r[0] == null ? '' : r[0]).trim();
      if (!path || /^(pathnames?|pathway|通路)$/i.test(path)) return;
      const ratio = Number(String(r[1] == null ? '' : r[1]).replace(/,/g, ''));
      const p = Number(String(r[2] == null ? '' : r[2]).replace(/,/g, ''));
      const items = String(r[3] == null ? '' : r[3]).split('/').map((s) => s.trim()).filter(Boolean);
      let cnt = Number(String(r[4] == null ? '' : r[4]).replace(/,/g, ''));
      if (!isFinite(cnt) || cnt <= 0) cnt = items.length;
      if (!isFinite(ratio)) return;
      out.push({
        path, ratio, p: isFinite(p) ? p : 1, items, count: cnt,
      });
    });
    if (!out.length) throw new Error('没有读到有效行：需要 5 列（通路、GeneRatio、P、基因列表、数量）');
    return out;
  }

  /* ============================ 出图 ============================ */
  function render(data, styleIn) {
    const st = Object.assign({}, DEFAULTS, styleIn || {});
    const W = Math.round(st.width), H = Math.round(st.height);
    const rows = data.slice();
    if (!rows.length) return empty(W, H, '没有数据');

    const titleH = st.title ? 36 : 10;
    const effOf = (r) => Math.max(r.count, r.items.length);
    const total = rows.reduce((a, r) => a + effOf(r), 0);
    const nGap = rows.length - 1;

    /* 列布局：基因标签 | 基因节点 | 连线 | 通路节点 | 通路名 | 气泡区 */
    const maxItemW = Math.min(230, Math.max.apply(null, rows.flatMap((r) => r.items.map((g) => textW(g, st.labelSize)))) + 16);
    const maxPathW = Math.min(210, Math.max.apply(null, rows.map((r) => textW(cut(r.path, st.truncate), st.labelSize))) + 12);
    const xLab = 14 + maxItemW;              // 基因节点左边缘（标签在其左侧）
    const xGene = xLab;                      // 基因节点
    const xPath = xGene + st.nodeW + Math.max(120, W * 0.16);   // 通路节点
    const xPathLabel = xPath + st.nodeW + 6;
    const xBubble0 = xPathLabel + maxPathW + 26;                // 气泡区左边界
    const xBubble1 = W - 118;                                   // 气泡区右边界（右侧留图例）

    const top = titleH + 16;
    const bottom = H - 62;
    const availH = bottom - top - nGap * 10;
    const unit = Math.max(1.2, availH / Math.max(total, 1));

    const p = [];
    p.push('<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"></rect>');
    if (st.title) {
      p.push(T(W / 2, 24, st.title, { size: st.titleSize, weight: '600', anchor: 'middle', fill: '#1C2230', font: st.font }));
    }

    /* 气泡区背景与轴线 */
    p.push('<line x1="' + r1(xBubble0 - 12) + '" y1="' + top + '" x2="' + r1(xBubble0 - 12) + '" y2="' + bottom
      + '" stroke="#E3E8F0" stroke-width="1"></line>');


    /* 气泡 x 轴 */
    const ratios = rows.map((r) => r.ratio);
    const rMin = Math.min.apply(null, ratios), rMax = Math.max.apply(null, ratios);
    const lo = rMin - (rMax - rMin) * 0.12, hi = rMax + (rMax - rMin) * 0.12;
    const BX = (v) => xBubble0 + (v - lo) / Math.max(hi - lo, 1e-9) * (xBubble1 - xBubble0);
    if (st.grid) {
      const n = 5;
      for (let i = 0; i <= n; i++) {
        const v = lo + (hi - lo) * i / n;
        p.push('<line x1="' + r1(BX(v)) + '" y1="' + top + '" x2="' + r1(BX(v)) + '" y2="' + bottom
          + '" stroke="#F1F4F9" stroke-width="1"></line>');
        p.push(T(BX(v), bottom + 16, v.toFixed(2), { size: st.labelSize - 1, anchor: 'middle', fill: '#7B8496', font: st.font }));
      }
    }
    p.push('<line x1="' + r1(xBubble0) + '" y1="' + (bottom + 2) + '" x2="' + r1(xBubble1) + '" y2="' + (bottom + 2)
      + '" stroke="#9AA3B2" stroke-width="1"></line>');
    p.push(T((xBubble0 + xBubble1) / 2, bottom + 34, st.xLabel, {
      size: st.labelSize + 1, anchor: 'middle', fill: '#26303F', font: st.font,
    }));

    /* 气泡半径与颜色 */
    const cntMin = Math.min.apply(null, rows.map((r) => r.count));
    const cntMax = Math.max.apply(null, rows.map((r) => r.count));
    const R = (c) => st.pointMin + (cntMax === cntMin ? 0.5 : (c - cntMin) / (cntMax - cntMin)) * (st.pointMax - st.pointMin);
    const ps = rows.map((r) => r.p);
    const pMin = Math.min.apply(null, ps), pMax = Math.max.apply(null, ps);
    const pColor = (v) => mix('#762A83', '#A6D96A', pMax === pMin ? 0.5 : (v - pMin) / (pMax - pMin));

    /* 逐行画：先连线，再节点，最后气泡 */
    let y = top;
    const laid = rows.map((r, i) => {
      const bandH = effOf(r) * unit;
      const nodeY = y;
      y += bandH + 10;
      return { r, bandH, nodeY, color: st.palette[i % st.palette.length] };
    });

    /* 连线：每个基因一格，厚度 = 一格 */
    laid.forEach((L) => {
      const subH = L.bandH / Math.max(L.r.items.length, 1);
      let sy = L.nodeY;
      const step = L.r.items.length;
      L.r.items.forEach((g, k) => {
        const h = Math.max(0.8, Math.min(subH * 0.86, step > 1 ? unit * 0.86 : L.bandH * 0.6));
        const gy = step > 1 ? sy + (subH - h) / 2 : L.nodeY + (L.bandH - h) / 2;
        const ty = L.nodeY + k * subH + (subH - h) / 2;
        const x1 = xGene + st.nodeW, x2 = xPath;
        const cx1 = x1 + (x2 - x1) * 0.42, cx2 = x1 + (x2 - x1) * 0.58;
        p.push('<path d="M' + r1(x1) + ' ' + r1(gy) + ' C' + r1(cx1) + ' ' + r1(gy) + ' ' + r1(cx2) + ' ' + r1(ty)
          + ' ' + r1(x2) + ' ' + r1(ty) + ' L' + r1(x2) + ' ' + r1(ty + h) + ' C' + r1(cx2) + ' ' + r1(ty + h)
          + ' ' + r1(cx1) + ' ' + r1(gy + h) + ' ' + r1(x1) + ' ' + r1(gy + h) + ' Z" fill="' + L.color
          + '" fill-opacity="' + st.linkOpacity + '"><title>' + esc(L.r.path + ' ← ' + g) + '</title></path>');
        sy += subH;
      });

      /* 左：基因节点与标签 */
      let gy2 = L.nodeY;
      L.r.items.forEach((g) => {
        const h = Math.max(0.8, Math.min(subH * 0.86, step > 1 ? unit * 0.86 : L.bandH * 0.6));
        const yy = step > 1 ? gy2 + (subH - h) / 2 : L.nodeY + (L.bandH - h) / 2;
        p.push('<rect x="' + r1(xGene) + '" y="' + r1(yy) + '" width="' + st.nodeW + '" height="' + r1(h)
          + '" rx="1.2" fill="' + L.color + '"></rect>');
        p.push(T(xGene - 4, r1(yy + h / 2 + st.labelSize * 0.34), cut(g, 40),
          { size: st.labelSize, anchor: 'end', fill: '#3A4252', font: st.font }));
        gy2 += subH;
      });

      /* 右：通路节点、通路名、气泡 */
      p.push('<rect x="' + r1(xPath) + '" y="' + r1(L.nodeY) + '" width="' + st.nodeW + '" height="' + r1(L.bandH)
        + '" rx="1.5" fill="' + L.color + '"></rect>');
      const labelTxt = cut(L.r.path, st.truncate);
      const nameYield = textW(labelTxt, st.labelSize) + 6;
      const midY = L.nodeY + L.bandH / 2 + st.labelSize * 0.34;
      p.push(T(xPathLabel, midY, labelTxt, { size: st.labelSize, fill: '#3A4252', font: st.font }));
      L.labelW = nameYield;
      L.midY = L.nodeY + L.bandH / 2;
    });

    /* 气泡放在通路名右侧的独立面板里，y 与通路条中心对齐 */
    laid.forEach((L) => {
      const cx = BX(L.r.ratio), cy = L.midY;
      p.push('<circle cx="' + r1(cx) + '" cy="' + r1(cy) + '" r="' + r1(R(L.r.count)) + '" fill="' + pColor(L.r.p)
        + '" fill-opacity="0.72" stroke="#FFFFFF" stroke-width="0.8"><title>'
        + esc(L.r.path + '｜Rich factor ' + L.r.ratio + '｜P ' + L.r.p + '｜Count ' + L.r.count) + '</title></circle>');
    });

    /* 图例：P 色带 + Count 尺寸 */
    const lx = xBubble1 + 18;
    let ly = top + 8;
    p.push(T(lx, ly, 'P', { size: st.labelSize - 1, fill: '#4A5262', font: st.font }));
    const gradH = 70;
    for (let i = 0; i < gradH; i += 2) {
      const t = 1 - i / gradH;                 // 上=大 p（绿），下=小 p（紫）
      const v = pMin + (pMax - pMin) * t;
      p.push('<rect x="' + lx + '" y="' + (ly + 6 + i) + '" width="9" height="2" fill="'
        + pColor(v) + '"></rect>');
    }
    p.push(T(lx + 12, ly + 6, pMax.toFixed(2), { size: st.labelSize - 2, fill: '#7B8496', font: st.font }));
    p.push(T(lx + 12, ly + 6 + gradH, pMin.toFixed(2), { size: st.labelSize - 2, fill: '#7B8496', font: st.font }));

    ly += gradH + 34;
    p.push(T(lx, ly, st.countLabel, { size: st.labelSize - 1, fill: '#4A5262', font: st.font }));
    [cntMax, Math.round((cntMax + cntMin) / 2), cntMin].forEach((c, i) => {
      p.push('<circle cx="' + (lx + 6) + '" cy="' + (ly + 14 + i * 20) + '" r="' + r1(R(c))
        + '" fill="#B9C2D2" fill-opacity="0.65" stroke="#8B94A5" stroke-width="0.7"></circle>');
      p.push(T(lx + 20, ly + 17 + i * 20, String(c), { size: st.labelSize - 2, fill: '#7B8496', font: st.font }));
    });

    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H + '" viewBox="0 0 ' + W + ' ' + H
      + '" font-family="' + esc(fam(st.font)) + '">' + p.join('') + '</svg>';
  }

  function empty(W, H, msg) {
    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H + '">'
      + '<rect width="' + W + '" height="' + H + '" fill="#fff"/>'
      + '<text x="' + W / 2 + '" y="' + H / 2 + '" text-anchor="middle" font-size="13" fill="#8b94a5">' + esc(msg) + '</text></svg>';
  }

  function tableCsv(data) {
    const head = ['pathway', 'rich_factor', 'pvalue', 'count', 'items'];
    const body = data.map((r) => [
      '"' + String(r.path).replace(/"/g, '""') + '"', r.ratio, r.p, r.count,
      '"' + r.items.join('/') + '"',
    ].join(','));
    return '\ufeff' + [head.join(',')].concat(body).join('\n');
  }

  root.SB = { parse, render, tableCsv, DEFAULTS };
})(typeof window !== 'undefined' ? window : globalThis);
