/* β 多样性聚类热图：OTU × 样本丰度 → 两侧层次聚类 → 热图
 *
 * 图的读法（与平台一致）：
 *   列 = 样本，按所选 β 多样性距离聚类（这一层才是「β 多样性」）；
 *   行 = OTU，按同一距离（把 OTU 看成「跨样本的丰度向量」）聚类；
 *   格子颜色 = 相对丰度（每个样本内部先除以自己的总读数），色标 0 → 最大值。
 *
 * 解析、距离、聚类都复用 betatree_core（BT），两张卡的距离与聚类口径完全一致。
 */
(function (root) {
  'use strict';

  const RAMP = [
    { t: 0.00, c: '#2c7bb6' },
    { t: 0.25, c: '#1a9641' },
    { t: 0.50, c: '#ffffbf' },
    { t: 0.75, c: '#fdae61' },
    { t: 1.00, c: '#d7191c' },
  ];
  const GROUP_COLORS = ['#8c510a', '#01665e', '#c51b7d', '#4d9221', '#762a83',
    '#f46d43', '#4575b4', '#e6ab02', '#7f7f7f', '#b2182b'];

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function cjk(ch) { return /[\u3400-\u9FFF]/.test(ch); }
  function textW(s, size) {
    let w = 0;
    for (const ch of String(s)) w += cjk(ch) ? size : size * 0.55;
    return w;
  }
  function fam(f) {
    if (!f || f === 'Arial') return '"Arial", "Helvetica Neue", "Microsoft YaHei", sans-serif';
    if (f === 'Times') return '"Times New Roman", "Songti SC", "SimSun", serif';
    return '"' + f + '", "Arial", "Microsoft YaHei", sans-serif';
  }
  function hex2rgb(h) {
    h = String(h || '#000000').replace('#', '');
    if (h.length === 3) h = h.split('').map((c) => c + c).join('');
    return [parseInt(h.slice(0, 2), 16) || 0, parseInt(h.slice(2, 4), 16) || 0, parseInt(h.slice(4, 6), 16) || 0];
  }
  function mixHex(a, b, t) {
    const A = hex2rgb(a), B = hex2rgb(b);
    return '#' + A.map((v, i) => ('0' + Math.round(v + (B[i] - v) * t).toString(16)).slice(-2)).join('');
  }
  function ramp(t, stops) {
    const R = stops || RAMP;
    t = Math.max(0, Math.min(1, t));
    for (let i = 1; i < R.length; i++) {
      if (t <= R[i].t) {
        const a = R[i - 1], b = R[i];
        return mixHex(a.c, b.c, (t - a.t) / ((b.t - a.t) || 1));
      }
    }
    return R[R.length - 1].c;
  }

  /* ---------------- 计算 ---------------- */
  function compute(t, gS, gO, opts) {
    opts = opts || {};
    const metric = opts.metric || 'bray';
    const linkage = opts.linkage || 'average';
    const nS = t.samples.length, nO = t.otus.length;

    /* 相对丰度：每个样本内部归一 */
    const colSum = new Array(nS).fill(0);
    for (let j = 0; j < nS; j++) for (let i = 0; i < nO; i++) colSum[j] += t.mat[i][j] || 0;
    let vmax = 0;
    const rel = t.mat.map((row) => row.map((v, j) => {
      const r = colSum[j] > 0 ? (v || 0) / colSum[j] : 0;
      if (r > vmax) vmax = r;
      return r;
    }));

    /* 列（样本）距离：样本 × OTU */
    const Ms = new Float64Array(nS * nO);
    for (let i = 0; i < nO; i++) for (let j = 0; j < nS; j++) Ms[j * nO + i] = t.mat[i][j] || 0;
    const Ds = BT.dist(Ms, nS, nO, metric);
    const clS = BT.cluster(Ds, nS, linkage);

    /* 行（OTU）距离：OTU × 样本 */
    const Mo = new Float64Array(nO * nS);
    for (let i = 0; i < nO; i++) for (let j = 0; j < nS; j++) Mo[i * nS + j] = t.mat[i][j] || 0;
    const Do = nO > 1 ? BT.dist(Mo, nO, nS, metric) : new Float64Array(1);
    const clO = nO > 1 ? BT.cluster(Do, nO, linkage)
      : { merges: [], order: [0], root: 0, n: nO };

    return {
      rel: rel, vmax: Math.max(1e-9, vmax), nS: nS, nO: nO,
      otus: t.otus.slice(), samples: t.samples.slice(),
      clS: clS, clO: clO, Ds: Ds,
      sampleOrder: clS.order.slice(), otuOrder: clO.order.slice(),
      sampleGroups: t.samples.map((s) => (gS && gS.map[s]) || ''),
      otuGroups: t.otus.map((o) => (gO && gO.map[o]) || ''),
      metric: metric, linkage: linkage,
      distStat: BT.stats(Ds, nS),
      clamped: clS.merges.filter((m) => m.clamp).length + clO.merges.filter((m) => m.clamp).length,
    };
  }

  /* ---------------- 树的两条绘制方向 ---------------- */
  function nodePos(cl, center) {
    const pos = new Map();
    cl.order.forEach((leaf, i) => pos.set(leaf, center(i)));
    cl.merges.forEach((m) => pos.set(m.id, (pos.get(m.a) + pos.get(m.b)) / 2));
    return pos;
  }
  function maxH(cl) {
    if (!cl || !cl.merges.length) return 1;
    return cl.merges[cl.merges.length - 1].h || 1;
  }

  /* 列树：叶在上（baseY），根向下延伸 */
  function dendroV(cl, pos, depth, color, baseY) {
    let s = '';
    cl.merges.forEach((m) => {
      const y = depth(m.h);
      const xa = pos.get(m.a), xb = pos.get(m.b);
      const ya = m.a < cl.n ? baseY : depth(cl.merges[m.a - cl.n].h);
      const yb = m.b < cl.n ? baseY : depth(cl.merges[m.b - cl.n].h);
      s += '<path d="M' + xa.toFixed(1) + ' ' + ya.toFixed(1) + 'V' + y.toFixed(1)
        + 'H' + xb.toFixed(1) + 'V' + yb.toFixed(1)
        + '" fill="none" stroke="' + color + '" stroke-width="0.9"></path>';
    });
    return s;
  }
  /* 行树：叶在右（baseX），根向左延伸 */
  function dendroH(cl, pos, depth, color, baseX) {
    let s = '';
    cl.merges.forEach((m) => {
      const x = depth(m.h);
      const ya = pos.get(m.a), yb = pos.get(m.b);
      const xa = m.a < cl.n ? baseX : depth(cl.merges[m.a - cl.n].h);
      const xb = m.b < cl.n ? baseX : depth(cl.merges[m.b - cl.n].h);
      const d = 'M' + xa.toFixed(1) + ' ' + ya.toFixed(1) + 'H' + x.toFixed(1)
        + 'V' + yb.toFixed(1) + 'H' + xb.toFixed(1);
      s += '<path d="' + d + '" fill="none" stroke="' + color + '" stroke-width="0.9"></path>';
    });
    return s;
  }

  function groupColors(groups) {
    const list = [], map = {};
    groups.forEach((g) => {
      if (!g) return;
      if (list.indexOf(g) < 0) {
        list.push(g);
        map[g] = GROUP_COLORS[list.length % GROUP_COLORS.length];
      }
    });
    list.sort();
    return { list: list, map: map };
  }
  function fmtTick(v) {
    if (v === 0) return '0';
    if (v >= 0.1) return String(+v.toFixed(2));
    return String(+v.toFixed(3));
  }

  /* ---------------- 出图 ---------------- */
  function fig(res, st) {
    st = Object.assign({
      width: 760, height: 720, title: '', titleSize: 15, titleColor: '#1c2230',
      font: 'Arial', xFont: 'Arial', yFont: 'Arial', xSize: 9, ySize: 9,
      showRowLabels: true, showColLabels: true, showLegend: true, legendSize: 9,
      stops: null, dendroW: 76, dendroH: 72, stripW: 9,
    }, st || {});
    const W = Math.round(st.width), H = Math.round(st.height);
    const F = fam(st.font), FX = fam(st.xFont), FY = fam(st.yFont);
    const stops = st.stops || RAMP;
    const T = (x, y, s2, o) => '<text x="' + x.toFixed(1) + '" y="' + y.toFixed(1) + '" font-family="'
      + esc(o.font || F) + '" font-size="' + o.size + '" fill="' + esc(o.fill || '#3a4252') + '"'
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.rotate ? ' transform="rotate(' + o.rotate + ' ' + x.toFixed(1) + ' ' + y.toFixed(1) + ')"' : '')
      + '>' + esc(s2) + '</text>';

    const pad = 10;
    const titleH = st.title ? Math.round(st.titleSize * 2) : 0;
    const rowLabW = st.showRowLabels
      ? Math.min(104, Math.max(30, Math.max.apply(null,
        res.otuOrder.map((i) => textW(res.otus[i], st.ySize)).concat([26])) + 8))
      : 2;
    const colLabH = st.showColLabels ? 60 : 2;
    const cbH = st.showLegend ? 44 : 4;
    const hasSGroup = res.sampleGroups.some((g) => g);
    const hasOGroup = res.otuGroups.some((g) => g);

    const xHeat0 = pad + st.dendroW + (hasOGroup ? st.stripW : 0);
    const xHeat1 = W - pad - rowLabW - 6;
    const yHeat0 = pad + titleH + st.dendroH + (hasSGroup ? st.stripW : 0);
    const yHeat1 = H - pad - colLabH - cbH;
    const cw = (xHeat1 - xHeat0) / res.nS;
    const chh = (yHeat1 - yHeat0) / res.nO;

    let s = '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(F) + '">'
      + '<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"></rect>';

    /* 热图格 */
    for (let r = 0; r < res.nO; r++) {
      const oi = res.otuOrder[r];
      const y = yHeat0 + r * chh;
      for (let c = 0; c < res.nS; c++) {
        const si = res.sampleOrder[c];
        s += '<rect x="' + (xHeat0 + c * cw).toFixed(1) + '" y="' + y.toFixed(1) + '" width="'
          + (cw + 0.4).toFixed(1) + '" height="' + (chh + 0.4).toFixed(1) + '" fill="'
          + ramp(res.rel[oi][si] / res.vmax, stops) + '"></rect>';
      }
    }

    /* 两棵树 */
    const colPos = nodePos(res.clS, (c) => xHeat0 + (c + 0.5) * cw);
    const colDepth = (h) => yHeat0 - (hasSGroup ? st.stripW : 0) - (h / maxH(res.clS)) * st.dendroH;
    s += dendroV(res.clS, colPos, colDepth, '#4a5262', yHeat0 - (hasSGroup ? st.stripW : 0));
    const rowPos = nodePos(res.clO, (r) => yHeat0 + (r + 0.5) * chh);
    const rowDepth = (h) => xHeat0 - (hasOGroup ? st.stripW : 0) - 4
      - (h / maxH(res.clO)) * (st.dendroW - 6);
    s += dendroH(res.clO, rowPos, rowDepth, '#4a5262', xHeat0 - (hasOGroup ? st.stripW : 0) - 4);

    /* 分组色条 */
    const sc = groupColors(res.sampleGroups);
    const oc = groupColors(res.otuGroups);
    if (hasSGroup) {
      res.sampleOrder.forEach((si, c) => {
        const g = res.sampleGroups[si];
        if (!g) return;
        s += '<rect x="' + (xHeat0 + c * cw).toFixed(1) + '" y="' + (yHeat0 - st.stripW) + '" width="'
          + (cw + 0.3).toFixed(1) + '" height="' + st.stripW + '" fill="' + (sc.map[g] || '#bbbbbb') + '"></rect>';
      });
    }
    if (hasOGroup) {
      res.otuOrder.forEach((oi, r) => {
        const g = res.otuGroups[oi];
        if (!g) return;
        s += '<rect x="' + (xHeat0 - st.stripW) + '" y="' + (yHeat0 + r * chh).toFixed(1) + '" width="'
          + st.stripW + '" height="' + (chh + 0.3).toFixed(1) + '" fill="' + (oc.map[g] || '#bbbbbb') + '"></rect>';
      });
    }

    /* 标签：字号按格子尺寸封顶，行距/列距小于字号就自动缩小，避免糊成一片 */
    const effY = Math.max(4, Math.min(st.ySize, chh * 0.86));
    const effX = Math.max(4, Math.min(st.xSize, cw * 0.86));
    if (st.showRowLabels) {
      res.otuOrder.forEach((oi, r) => {
        s += T(xHeat1 + 5, yHeat0 + (r + 0.5) * chh + effY * 0.35, res.otus[oi],
          { size: effY, font: FY, fill: '#3a4252' });
      });
    }
    if (st.showColLabels) {
      res.sampleOrder.forEach((si, c) => {
        const x = xHeat0 + (c + 0.5) * cw;
        s += T(x, yHeat1 + 6, res.samples[si],
          { size: effX, font: FX, fill: '#3a4252', anchor: 'end', rotate: -90 });
      });
    }

    /* 色标 */
    if (st.showLegend) {
      const cbW = Math.min(420, (xHeat1 - xHeat0) * 0.78);
      const cbX = xHeat0, cbY = H - pad - cbH + 6;
      const steps = 72;
      for (let i = 0; i < steps; i++) {
        s += '<rect x="' + (cbX + i * cbW / steps).toFixed(1) + '" y="' + cbY + '" width="'
          + (cbW / steps + 0.7).toFixed(1) + '" height="13" fill="' + ramp(i / (steps - 1), stops) + '"></rect>';
      }
      s += '<rect x="' + cbX + '" y="' + cbY + '" width="' + cbW + '" height="13" fill="none" stroke="#c9cfdb"></rect>';
      for (let k = 0; k <= 4; k++) {
        const px = cbX + cbW * k / 4;
        s += '<line x1="' + px.toFixed(1) + '" y1="' + (cbY + 13) + '" x2="' + px.toFixed(1)
          + '" y2="' + (cbY + 17) + '" stroke="#7b8496"></line>'
          + T(px, cbY + 17 + st.legendSize + 4, fmtTick(res.vmax * k / 4),
            { size: st.legendSize, fill: '#4a5262', anchor: k === 0 ? 'start' : k === 4 ? 'end' : 'middle' });
      }
      s += T(cbX + cbW + 10, cbY + 10, '相对丰度', { size: st.legendSize, fill: '#4a5262' });

      /* 分组图例：放在色标右侧的空白区，别压在左侧树和样本名上 */
      const blocks = [];
      if (sc.list.length) blocks.push({ title: '样本分组', list: sc.list, map: sc.map });
      if (oc.list.length) blocks.push({ title: 'OTU 分组', list: oc.list, map: oc.map });
      if (blocks.length) {
        /* 底部对齐往上排，分两列；这样不管几组都不会掉出画布 */
        const rowH = st.legendSize + 3;
        let bx = cbX + cbW + 10 + textW('相对丰度', st.legendSize) + 18;
        const bottomY = H - pad - 2;
        blocks.forEach((b) => {
          const split = Math.ceil(b.list.length / 2);
          const rows = Math.min(split, b.list.length);
          const y0 = bottomY - rows * rowH;
          s += T(bx, y0 - 4, b.title, { size: st.legendSize - 0.5, fill: '#7b8496' });
          b.list.forEach((g, i) => {
            const col = Math.floor(i / split), row = i % split;
            const x = bx + col * 56;
            const y = y0 + row * rowH + st.legendSize;
            s += '<rect x="' + x + '" y="' + (y - st.legendSize + 1).toFixed(1)
              + '" width="8" height="8" rx="1.5" fill="' + (b.map[g] || '#bbbbbb') + '"></rect>'
              + T(x + 11, y, g, { size: st.legendSize - 0.5, fill: '#4a5262' });
          });
          bx += (Math.ceil(b.list.length / split)) * 56 + 14;
        });
      }
    }

    if (st.title) {
      s += T(W / 2, pad + st.titleSize + 2, st.title,
        { size: st.titleSize, fill: st.titleColor, anchor: 'middle', weight: 600 });
    }
    return s + '</svg>';
  }

  function csvOf(res) {
    const head = ['OTU'].concat(res.sampleOrder.map((i) => res.samples[i]));
    const rows = [head];
    res.otuOrder.forEach((oi) => {
      rows.push([res.otus[oi]].concat(res.sampleOrder.map((si) => res.rel[oi][si].toFixed(6))));
    });
    return '\ufeff' + rows.map((r) => r.join(',')).join('\n');
  }

  root.BH = { compute: compute, fig: fig, ramp: ramp, RAMP: RAMP, groupColors: groupColors, csvOf: csvOf };
})(typeof globalThis !== 'undefined' ? globalThis : this);
