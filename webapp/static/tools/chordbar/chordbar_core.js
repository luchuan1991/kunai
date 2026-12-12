/* 富集和弦柱图：左半圆基因、右半圆通路（和弦）+ 右上角 −log10(P) 横向柱图
 * 纯 SVG，无依赖。三个视觉元素共用一套通路配色。
 */
(function (root) {
  'use strict';

  const DEFAULTS = {
    width: 980,
    height: 720,
    topN: 5,
    labelSize: 9.5,
    titleSize: 14,
    title: '',
    ring: 12,
    linkOpacity: 0.62,
    barH: 13,
    legendSize: 9.5,
    xLabel: '-log10Pvalue',
    font: 'Arial',
    truncate: 34,
    palette: ['#E5007D', '#F5821F', '#1F5FE0', '#5FB32B', '#1A1A1A',
      '#8E44AD', '#16A085', '#C0392B', '#2C82C9', '#B7950B'],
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
  function pt(cx, cy, r, a) { return [cx + Math.cos(a) * r, cy + Math.sin(a) * r]; }
  function arcPath(cx, cy, r, a0, a1) {
    const [x0, y0] = pt(cx, cy, r, a0), [x1, y1] = pt(cx, cy, r, a1);
    const large = Math.abs(a1 - a0) > Math.PI ? 1 : 0;
    return 'M' + r1(x0) + ' ' + r1(y0) + ' A' + r1(r) + ' ' + r1(r) + ' 0 ' + large + ' 1 ' + r1(x1) + ' ' + r1(y1);
  }
  function T(x, y, text, o) {
    o = o || {};
    const tr = o.rotate ? ' transform="rotate(' + o.rotate + ' ' + r1(x) + ' ' + r1(y) + ')"' : '';
    return '<text x="' + r1(x) + '" y="' + r1(y) + '" font-family="' + esc(fam(o.font))
      + '" font-size="' + o.size + '"' + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + ' fill="' + esc(o.fill || '#333') + '"' + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + tr + '>' + esc(text) + '</text>';
  }

  function parse(rows) {
    const out = [];
    (rows || []).forEach((r) => {
      if (!r || !r.length) return;
      const name = String(r[0] == null ? '' : r[0]).trim();
      if (!name || /^(description|pathway|term|通路)$/i.test(name)) return;
      const genes = String(r[1] == null ? '' : r[1]).split('/').map((s) => s.trim()).filter(Boolean);
      const p = Number(String(r[2] == null ? '' : r[2]).replace(/,/g, ''));
      if (!genes.length || !isFinite(p) || p <= 0) return;
      out.push({ name, genes, p, logp: -Math.log10(p) });
    });
    if (!out.length) throw new Error('没有读到有效行：需要 3 列（通路、基因（用 / 分隔）、P）');
    return out;
  }

  function render(data, styleIn) {
    const st = Object.assign({}, DEFAULTS, styleIn || {});
    const W = Math.round(st.width), H = Math.round(st.height);
    const rows = data.slice(0, Math.max(1, st.topN));
    if (!rows.length) return empty(W, H, '没有数据');

    /* 基因去重：按首次出现排序，保证同一基因只有一个扇区，可连多条通路 */
    const geneIdx = new Map();
    rows.forEach((r, ti) => r.genes.forEach((g) => {
      if (!geneIdx.has(g)) geneIdx.set(g, []);
      const arr = geneIdx.get(g);
      if (arr.indexOf(ti) < 0) arr.push(ti);
    }));
    const genes = Array.from(geneIdx.keys());

    const titleH = st.title ? 32 : 8;
    const cx = W * 0.34, cy = titleH + (H - titleH) * 0.55;
    const R = Math.min(W * 0.265, (H - titleH) * 0.40);
    const ring = st.ring;

    /* 左半圆 = 基因，右半圆 = 通路 */
    const gap = 0.014;
    const geneWeight = (g) => Math.max(1, geneIdx.get(g).length);
    const sumG = genes.reduce((a, g) => a + geneWeight(g), 0);
    const sumT = rows.reduce((a, r) => a + r.genes.length, 0);
    const spanL = Math.PI - gap * genes.length;
    const spanR = Math.PI - gap * rows.length;

    let acc = Math.PI / 2;
    const gsec = genes.map((g) => {
      const w = spanL * (geneWeight(g) / sumG);
      const a0 = acc + gap / 2;
      acc += w + gap;
      return { g, a0, a1: a0 + w, mid: a0 + w / 2, k: geneIdx.get(g).length };
    });
    acc = -Math.PI / 2;
    const tsec = rows.map((r, i) => {
      const w = spanR * (r.genes.length / sumT);
      const a0 = acc + gap / 2;
      acc += w + gap;
      return { r, i, a0, a1: a0 + w, mid: a0 + w / 2, color: st.palette[i % st.palette.length] };
    });

    const p = [];
    p.push('<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"></rect>');
    if (st.title) {
      p.push(T(W / 2, 22, st.title, { size: st.titleSize, weight: '600', anchor: 'middle', fill: '#1C2230', font: st.font }));
    }

    /* 和弦线：基因 → 通路 */
    const gIndex = new Map(genes.map((g, i) => [g, i]));
    tsec.forEach((s) => {
      const [x2, y2] = pt(cx, cy, R - ring / 2, s.mid);
      s.r.genes.forEach((g) => {
        const gi = gIndex.get(g);
        if (gi == null) return;
        const [x1, y1] = pt(cx, cy, R - ring / 2, gsec[gi].mid);
        p.push('<path d="M' + r1(x1) + ' ' + r1(y1) + ' C' + r1(cx) + ' ' + r1(cy) + ' ' + r1(cx) + ' ' + r1(cy)
          + ' ' + r1(x2) + ' ' + r1(y2) + '" fill="none" stroke="' + s.color
          + '" stroke-opacity="' + st.linkOpacity + '" stroke-width="1.1"><title>'
          + esc(s.r.name + ' ← ' + g) + '</title></path>');
      });
    });

    /* 外环：基因浅红、通路按配色 */
    gsec.forEach((s) => {
      p.push('<path d="' + arcPath(cx, cy, R, s.a0, s.a1) + '" fill="none" stroke="#E23B3B" stroke-width="'
        + Math.max(6, ring * 0.75) + '"><title>' + esc(s.g + '：属于 ' + s.k + ' 条通路') + '</title></path>');
    });
    tsec.forEach((s) => {
      p.push('<path d="' + arcPath(cx, cy, R, s.a0, s.a1) + '" fill="none" stroke="' + s.color
        + '" stroke-width="' + ring + '"><title>'
        + esc(s.r.name + '：' + s.r.genes.length + ' 个基因，p=' + s.r.p.toExponential(2)) + '</title></path>');
    });

    /* 基因标签：左半侧水平排，防重叠 */
    const fs = st.labelSize;
    const lx = R + ring + 6;
    const items = gsec.map((s) => ({ s, y0: cy + Math.sin(s.mid) * lx }));
    items.sort((a, b) => a.y0 - b.y0);
    let prev = -Infinity;
    items.forEach((it) => { it.y = Math.max(it.y0, prev + fs + 3.4); prev = it.y; });
    const over = prev - (H - 10);
    if (over > 0) items.forEach((it) => { it.y -= over; });
    items.forEach((it) => {
      const [sx, sy] = pt(cx, cy, R + ring * 0.38, it.s.mid);
      p.push('<path d="M' + r1(sx) + ' ' + r1(sy) + ' L' + r1(cx - lx + 4) + ' ' + r1(it.y)
        + '" fill="none" stroke="#E8B4B4" stroke-width="0.7"></path>');
      p.push(T(cx - lx, it.y + fs * 0.34, it.s.g, {
        size: fs, anchor: 'end', fill: '#3A4252', font: st.font, weight: '600',
      }));
    });

    /* 右上：−log10(P) 横条 + 通路名 */
    const px0 = W * 0.56, px1 = W - 14;
    const barW = (px1 - px0) * 0.42;
    const y0 = titleH + 52;
    const maxLogp = Math.max.apply(null, rows.map((r) => r.logp));
    const step = rows.length > 1 ? Math.min(st.barH + 9, (H * 0.36) / rows.length) : st.barH + 9;

    p.push(T(px0, y0 - 26, st.xLabel, { size: st.legendSize, fill: '#3A4252', font: st.font, weight: '600' }));
    /* 轴与刻度 */
    const nTick = 5;
    for (let i = 0; i <= nTick; i++) {
      const v = maxLogp * i / nTick;
      const x = px0 + (i / nTick) * barW;
      p.push('<line x1="' + r1(x) + '" y1="' + (y0 - 8) + '" x2="' + r1(x) + '" y2="' + (y0 - 3)
        + '" stroke="#9AA3B2" stroke-width="0.8"></line>');
      p.push(T(x, y0 - 12, v.toFixed(1), { size: Math.max(5.5, st.legendSize - 2.5), anchor: 'middle', fill: '#7B8496', font: st.font }));
    }
    rows.forEach((r, i) => {
      const yy = y0 + i * step;
      const len = Math.max(1, (r.logp / maxLogp) * barW);
      p.push('<rect x="' + r1(px0) + '" y="' + r1(yy) + '" width="' + r1(len) + '" height="' + st.barH
        + '" fill="' + st.palette[i % st.palette.length] + '"><title>'
        + esc(r.name + '：-log10(P)=' + r.logp.toFixed(2)) + '</title></rect>');
      p.push(T(px0 + barW + 8, yy + st.barH * 0.78, cut(r.name, st.truncate), {
        size: st.legendSize, fill: '#3A4252', font: st.font,
      }));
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
    const head = ['pathway', 'pvalue', 'minus_log10_p', 'n_genes', 'genes'];
    const body = data.map((r) => ['"' + String(r.name).replace(/"/g, '""') + '"', r.p,
      r.logp.toFixed(3), r.genes.length, '"' + r.genes.join('/') + '"'].join(','));
    return '\ufeff' + [head.join(',')].concat(body).join('\n');
  }

  root.CB = { parse, render, tableCsv, DEFAULTS };
})(typeof window !== 'undefined' ? window : globalThis);
