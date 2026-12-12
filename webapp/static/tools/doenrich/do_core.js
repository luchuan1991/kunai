/* DO 富集出图：柱状图 / 气泡图 / 和弦图 / 网络图 / 圈图（纯 SVG，无依赖）
 *
 * 输入是后端 /api/do/enrich 的结果（rows 已按 p 升序，含 padj、richFactor、hits、size）。
 * 柱/气泡/网络/圈图直接复用 KEGG 的渲染器（行结构与它一致：compounds 里放叶子节点），
 * 只有和弦图是本文件新写的——KEGG 那边没有这个图形。
 */
(function (root) {
  'use strict';

  const DEFAULTS = Object.assign({}, (typeof KG !== 'undefined' ? KG.DEFAULT_STYLE : {}), {
    width: 760,
    height: 660,
    maxItems: 20,        // 柱/气泡/圈图条数（平台默认 p 值前 20）
    networkTop: 5,       // 网络图 / 和弦图的术语数（平台默认 p 值前 5）
    leafLabel: true,     // 网络图里给基因节点标符号
    leafLabel: true,     // 网络图里给基因节点标符号
    chordGenes: 26,      // 和弦图最多画多少个基因
    chordRing: 13,       // 外环厚度
    title: '',
    unitLabel: 'DO 术语',
  });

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
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '') + tr + '>'
      + esc(text) + '</text>';
  }
  function r1(v) { return Math.round(v * 10) / 10; }
  function textW(s, size) {
    let w = 0;
    for (const ch of String(s)) w += /[\u3400-\u9FFF]/.test(ch) ? size : size * 0.55;
    return w;
  }
  /* 标签防重叠：按 y 升序顶开，再整体压回画布内（术语多、基因密时必用） */
  function spread(items, gap, top, bottom) {
    items.sort((a, b) => a.y0 - b.y0);
    let prev = -Infinity;
    items.forEach((it) => { it.y = Math.max(it.y0, prev + gap); prev = it.y; });
    const over = prev - bottom;
    if (over > 0) items.forEach((it) => { it.y -= over; });
    const under = top - items[0].y;
    if (under > 0) items.forEach((it) => { it.y += under; });
    return items;
  }
  function pt(cx, cy, r, a) { return [cx + Math.cos(a) * r, cy + Math.sin(a) * r]; }
  function arcPath(cx, cy, r, a0, a1) {
    const [x0, y0] = pt(cx, cy, r, a0), [x1, y1] = pt(cx, cy, r, a1);
    const large = Math.abs(a1 - a0) > Math.PI ? 1 : 0;
    return 'M' + r1(x0) + ' ' + r1(y0) + ' A' + r1(r) + ' ' + r1(r) + ' 0 ' + large + ' 1 ' + r1(x1) + ' ' + r1(y1);
  }
  function empty(st, msg) {
    const W = Math.round(st.width), H = Math.round(st.height);
    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H + '" viewBox="0 0 ' + W + ' ' + H + '">'
      + '<rect width="' + W + '" height="' + H + '" fill="#fff"></rect>'
      + '<text x="' + W / 2 + '" y="' + H / 2 + '" text-anchor="middle" font-size="14" fill="#8b94a5">' + esc(msg) + '</text></svg>';
  }
  function wrap(st, inner) {
    const W = Math.round(st.width), H = Math.round(st.height);
    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(family(st.font)) + '">'
      + '<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"></rect>' + inner + '</svg>';
  }

  /* 行结构转成 KEGG 渲染器认识的样子（compounds 用基因符号，标签才看得懂） */
  function asKegg(res) {
    const rows = (res && res.rows) || [];
    return Object.assign({}, res, {
      rows: rows.map((r) => Object.assign({}, r, {
        compounds: r.symbols || r.compounds || r.genes || [],
      })),
    });
  }

  function figBar(res, style) { return KG.figBar(asKegg(res), style); }
  function figBubble(res, style) { return KG.figBubble(asKegg(res), style); }
  function figNetwork(res, style) {
    /* 叶子节点是基因符号，标出来才有用 */
    return KG.figNetwork(asKegg(res), Object.assign({ leafLabel: true }, style));
  }
  function figCircle(res, style) {
    return KG.figCircle(asKegg(res), Object.assign({ unitLabel: DEFAULTS.unitLabel }, style));
  }

  /* ============================ 和弦图 ============================
   * 左侧半圆 = 疾病术语（扇面宽度 ∝ 命中基因数），右侧半圆 = 基因（宽度 ∝ 关联术语数），
   * 中间用贝塞尔曲线把「术语—基因」连起来，线色取术语颜色。
   * 为什么不做双向绸带：DO 一个术语最多命中几十个基因，绸带会糊成一片；细线加透明度更清楚。
   */
  const PALETTE = ['#4C72B0', '#DD8452', '#55A868', '#C44E52', '#8172B3',
    '#937860', '#DA8BC3', '#8C8C8C', '#CCB974', '#64B5CD'];

  function figChord(res, styleIn) {
    const st = Object.assign({}, DEFAULTS, styleIn || {});
    const rows = ((res && res.rows) || []).slice(0, Math.max(1, st.networkTop));
    if (!rows.length) return empty(st, '没有可展示的疾病术语');

    /* 基因去重：按首次出现顺序，超过上限就按「关联术语数」取前 N */
    const gTerms = new Map();
    rows.forEach((r, ti) => {
      (r.symbols || r.compounds || []).forEach((g) => {
        if (!gTerms.has(g)) gTerms.set(g, []);
        const arr = gTerms.get(g);
        if (arr.indexOf(ti) < 0) arr.push(ti);
      });
    });
    let genes = Array.from(gTerms.keys());
    if (genes.length > st.chordGenes) {
      genes = genes.slice().sort((a, b) => gTerms.get(b).length - gTerms.get(a).length).slice(0, st.chordGenes);
    }
    genes.sort((a, b) => gTerms.get(b).length - gTerms.get(a).length);

    const W = Math.round(st.width), H = Math.round(st.height);
    const titleH = st.title ? 34 : 6;
    const cx = W / 2, cy = titleH + (H - titleH) / 2;
    let R = Math.min(W * 0.30, (H - titleH) * 0.40);
    const ring = st.chordRing;
    /* 左右各留出「最长标签」的位置，再定半径；否则长病名会顶出画布 */
    const fs1 = st.labelSize || 11;
    const fs2 = Math.max(8, fs1 - 1.5);
    const wTerm = Math.max.apply(null, rows.map((r) => textW(KG.cut(r.name, st.truncate || 40), fs1)));
    const wGene = Math.max.apply(null, genes.map((g) => textW(g, fs2)));
    R = Math.max(110, Math.min(R, cx - wTerm - 22, W - cx - wGene - 22));
    const gap = 0.016;

    const termSum = rows.reduce((a, r) => a + Math.max(1, r.hits), 0);
    const geneSum = genes.reduce((a, g) => a + gTerms.get(g).length, 0);
    const spanL = Math.PI - gap * rows.length;      // 左半圆
    const spanR = Math.PI - gap * genes.length;     // 右半圆

    /* 左：角度从 π/2（下）逆时针到 -π/2（上）→ 用 a 递增表示向下绕左往上的相反方向，
     * 统一改成 a 从 π/2 递增到 3π/2（下 → 左 → 上），屏幕上就是顺时针。 */
    let acc = Math.PI / 2;
    const sectors = rows.map((r, i) => {
      const w = spanL * (Math.max(1, r.hits) / termSum);
      const a0 = acc + gap / 2, a1 = a0 + w;
      acc += w + gap;
      return { r, i, a0, a1, mid: (a0 + a1) / 2, color: PALETTE[i % PALETTE.length] };
    });

    acc = -Math.PI / 2;
    const gsec = genes.map((g) => {
      const w = spanR * (gTerms.get(g).length / geneSum);
      const a0 = acc + gap / 2, a1 = a0 + w;
      acc += w + gap;
      return { g, a0, a1, mid: (a0 + a1) / 2, k: gTerms.get(g).length };
    });

    const p = [];
    if (st.title) {
      p.push(T(W / 2, 22, st.title, { size: st.titleSize || 16, anchor: 'middle', fill: '#222', weight: '600', font: st.font }));
    }

    /* 连线先画，压在环下面 */
    sectors.forEach((s) => {
      const [x1, y1] = pt(cx, cy, R - ring / 2, s.mid);
      (s.r.symbols || s.r.compounds || []).forEach((g) => {
        const gi = genes.indexOf(g);
        if (gi < 0) return;
        const [x2, y2] = pt(cx, cy, R - ring / 2, gsec[gi].mid);
        p.push('<path d="M' + r1(x1) + ' ' + r1(y1) + ' C' + r1(cx) + ' ' + r1(cy) + ' ' + r1(cx) + ' ' + r1(cy)
          + ' ' + r1(x2) + ' ' + r1(y2) + '" fill="none" stroke="' + s.color + '" stroke-opacity="0.38" stroke-width="1.1"/>');
      });
    });

    /* 外环：术语按色、基因统一浅灰 */
    sectors.forEach((s) => {
      p.push('<path d="' + arcPath(cx, cy, R, s.a0, s.a1) + '" fill="none" stroke="' + s.color
        + '" stroke-width="' + ring + '" stroke-linecap="butt"><title>'
        + esc(s.r.name + '：' + s.r.hits + '/' + s.r.size + ' 基因，p=' + s.r.p.toExponential(2)) + '</title></path>');
    });
    gsec.forEach((s) => {
      p.push('<path d="' + arcPath(cx, cy, R, s.a0, s.a1) + '" fill="none" stroke="#B9C2D2" stroke-width="'
        + Math.max(5, ring * 0.62) + '"><title>' + esc(s.g + '：属于 ' + s.k + ' 个术语') + '</title></path>');
    });

    /* 标签：术语在左、基因在右，都水平排（旋转会让左半圈的字倒着读） */
    const lx = R + ring / 2 + 6;
    const tLab = spread(sectors.map((s) => ({
      s, y0: cy + Math.sin(s.mid) * lx, x: cx - lx - 2,
    })), fs1 + 3, titleH + 10, H - 12);
    tLab.forEach((it) => {
      /* 引线：标签被顶开后必须指回扇区，否则读者分不清哪个名字对应哪块 */
      const [sx, sy] = pt(cx, cy, R + ring / 2, it.s.mid);
      p.push('<path d="M' + r1(sx) + ' ' + r1(sy) + ' L' + r1(it.x + 4) + ' ' + r1(it.y)
        + '" fill="none" stroke="' + it.s.color + '" stroke-opacity="0.55" stroke-width="0.9"/>');
      p.push(T(it.x, it.y + fs1 * 0.34, KG.cut(it.s.r.name, st.truncate || 40),
        { size: fs1, anchor: 'end', fill: it.s.color, font: st.font, weight: '600' }));
    });
    const gLab = spread(gsec.map((s) => ({
      s, y0: cy + Math.sin(s.mid) * lx, x: cx + lx + 2,
    })), fs2 + 3, titleH + 10, H - 12);
    gLab.forEach((it) => {
      const [sx, sy] = pt(cx, cy, R + ring * 0.31, it.s.mid);
      p.push('<path d="M' + r1(sx) + ' ' + r1(sy) + ' L' + r1(it.x - 4) + ' ' + r1(it.y)
        + '" fill="none" stroke="#C9D0DD" stroke-width="0.8"/>');
      p.push(T(it.x, it.y + fs2 * 0.34, it.s.g, { size: fs2, anchor: 'start', fill: '#5b6472', font: st.font }));
    });

    /* 中心注释 */
    const totalGenes = new Set();
    rows.forEach((r) => (r.symbols || r.compounds || []).forEach((g) => totalGenes.add(g)));
    p.push(T(cx, cy - 2, String(totalGenes.size), { size: 22, anchor: 'middle', fill: '#2f3a4d', weight: '700', font: st.font }));
    p.push(T(cx, cy + 14, '基因', { size: 10, anchor: 'middle', fill: '#8b94a5', font: st.font }));

    return wrap(st, p.join(''));
  }

  /* 结果表 CSV：列名沿用 clusterProfiler 的习惯（GeneRatio / BgRatio / RichFactor） */
  function tableCsv(res) {
    const head = ['DOID', 'disease', 'hits', 'term_size', 'GeneRatio', 'BgRatio', 'RichFactor',
      'pvalue', 'padj', 'genes'];
    const body = ((res && res.rows) || []).map((r) => [
      r.id,
      '"' + String(r.name).replace(/"/g, '""') + '"',
      r.hits, r.size, r.geneRatio, r.bgRatio,
      r.richFactor.toFixed(4), r.p.toExponential(3), r.padj.toExponential(3),
      '"' + (r.symbols || []).join(' ') + '"',
    ].join(','));
    return '\ufeff' + [head.join(',')].concat(body).join('\n');
  }

  root.DO = { figBar, figBubble, figChord, figNetwork, figCircle, tableCsv, DEFAULTS, asKegg };
})(typeof globalThis !== 'undefined' ? globalThis : this);
