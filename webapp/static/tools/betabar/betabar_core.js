/* β 多样性聚类条形图：样本按 β 多样性聚类排序 → 每个样本一条堆叠条（OTU 组成）→ 右侧配色表
 *
 * 三段版式（与平台一致）：
 *   Similarity（左，样本树） | Taxonomic composition（中，堆叠条） | Bacterial taxa（右，OTU 配色表）
 *
 * 距离与聚类复用 betatree_core（BT），和 β 多样性进化树 / 聚类热图同一口径。
 */
(function (root) {
  'use strict';

  const PALETTES = [
    { id: 'wheel', label: '彩虹（黄金角）' },
    { id: 'vivid', label: '高对比' },
    { id: 'soft', label: '柔和' },
    { id: 'tableau', label: 'Tableau 循环' },
  ];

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

  function hsl2hex(h, s, l) {
    h = ((h % 360) + 360) % 360;
    const c = (1 - Math.abs(2 * l - 1)) * s;
    const x = c * (1 - Math.abs((h / 60) % 2 - 1));
    const m = l - c / 2;
    let r = 0, g = 0, b = 0;
    if (h < 60) { r = c; g = x; } else if (h < 120) { r = x; g = c; }
    else if (h < 180) { g = c; b = x; } else if (h < 240) { g = x; b = c; }
    else if (h < 300) { r = x; b = c; } else { r = c; b = x; }
    const to = (v) => ('0' + Math.round((v + m) * 255).toString(16)).slice(-2);
    return '#' + to(r) + to(g) + to(b);
  }

  const TABLEAU = ['#4e79a7', '#f28e2b', '#e15759', '#76b7b2', '#59a14f', '#edc948',
    '#b07aa1', '#ff9da7', '#9c755f', '#bab0ac'];

  /* n 个 OTU 的配色。黄金角保证相邻索引的色相差得远；
   * 再按 i%3 / i%4 动饱和度和明度，避免 60 个色只剩「一圈彩虹」。 */
  function palette(n, kind, shift) {
    const out = [];
    const off = shift || 0;
    for (let i = 0; i < n; i++) {
      if (kind === 'tableau') {
        out.push(TABLEAU[i % TABLEAU.length]);
        continue;
      }
      const h = (i * 137.508 + off) % 360;
      if (kind === 'vivid') {
        out.push(hsl2hex(h, 0.82, i % 2 ? 0.40 : 0.55));
      } else if (kind === 'soft') {
        out.push(hsl2hex(h, 0.45, i % 3 === 0 ? 0.72 : 0.58));
      } else {
        out.push(hsl2hex(h, 0.66 + (i % 3 === 0 ? 0.12 : 0), 0.38 + (i % 4) * 0.06));
      }
    }
    return out;
  }

  /* ---------------- 计算 ---------------- */
  function compute(t, opts) {
    opts = opts || {};
    const metric = opts.metric || 'bray';
    const linkage = opts.linkage || 'average';
    const clusterOn = opts.cluster !== false;
    const nS = t.samples.length, nO = t.otus.length;

    /* 每个样本的相对丰度（列归一），堆叠条直接用它 */
    const colSum = new Array(nS).fill(0);
    for (let j = 0; j < nS; j++) for (let i = 0; i < nO; i++) colSum[j] += t.mat[i][j] || 0;
    const rel = t.mat.map((row) => row.map((v, j) => (colSum[j] > 0 ? (v || 0) / colSum[j] : 0)));

    let order = t.samples.map((__, i) => i);
    let cl = null, distStat = null;
    if (clusterOn && nS > 2) {
      const M = new Float64Array(nS * nO);
      for (let i = 0; i < nO; i++) for (let j = 0; j < nS; j++) M[j * nO + i] = t.mat[i][j] || 0;
      const D = BT.dist(M, nS, nO, metric);
      cl = BT.cluster(D, nS, linkage);
      order = cl.order.slice();
      distStat = BT.stats(D, nS);
    }

    return {
      nS: nS, nO: nO, rel: rel, order: order, cl: cl, distStat: distStat,
      otus: t.otus.slice(), samples: t.samples.slice(),
      metric: metric, linkage: linkage, clustered: !!cl,
      clamped: cl ? cl.merges.filter((m) => m.clamp).length : 0,
    };
  }

  /* ---------------- 出图 ---------------- */
  function fig(res, st) {
    st = Object.assign({
      width: 940, height: 640, title: '', titleSize: 14, titleColor: '#1c2230',
      font: 'Arial', labelFont: 'Arial', labelSize: 8, headerSize: 11,
      barRatio: 0.82, palette: 'wheel', shift: 0, colors: null,
      showDendro: true, showLabels: true, labelAngle: 90, showLegend: true, legendSize: 6.5, legendCols: 0,
      treeW: 84, gap: 8,
    }, st || {});
    const W = Math.round(st.width), H = Math.round(st.height);
    const F = fam(st.font), FL = fam(st.labelFont);
    const T = (x, y, s2, o) => '<text x="' + x.toFixed(1) + '" y="' + y.toFixed(1) + '" font-family="'
      + esc(o.font || F) + '" font-size="' + o.size + '" fill="' + esc(o.fill || '#3a4252') + '"'
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.rotate ? ' transform="rotate(' + o.rotate + ' ' + x.toFixed(1) + ' ' + y.toFixed(1) + ')"' : '')
      + '>' + esc(s2) + '</text>';

    const pad = 10;
    const colors = st.colors && st.colors.length === res.nO
      ? st.colors : palette(res.nO, st.palette, st.shift);

    /* 图例列数：OTU 多时默认两列，否则一列塞不下字 */
    const cols = st.legendCols > 0 ? st.legendCols : (res.nO > 45 ? 2 : 1);
    const legTextW = Math.max.apply(null, res.otus.map((o) => textW(o, st.legendSize)).concat([24]));
    const legColW = 9 + legTextW + 8;
    const legW = st.showLegend ? cols * legColW + 6 : 0;
    const perCol = Math.ceil(res.nO / cols);

    const titleH = st.title ? Math.round(st.titleSize * 2) : 0;
    const headerH = 24;
    const xTree0 = pad;
    const treeW = st.showDendro && res.clustered ? st.treeW : 0;
    const horiz = Number(st.labelAngle) === 0;
    const labelW = !st.showLabels ? 0
      : horiz
        ? Math.min(120, Math.round(Math.max.apply(null,
          res.samples.map((x) => textW(x, st.labelSize)).concat([18])) + 6))
        : Math.round(st.labelSize * 1.25) + 4;
    const xBars0 = pad + treeW + labelW;
    const xBars1 = W - pad - legW - (st.showLegend ? 8 : 0);
    const yBars0 = pad + titleH + headerH;
    const yBars1 = H - pad;

    const rowH = (yBars1 - yBars0) / Math.max(1, res.nS);
    const barH = Math.max(1.2, Math.min(rowH - 0.6, rowH * st.barRatio));
    const barW = xBars1 - xBars0;

    let s = '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(F) + '">'
      + '<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"></rect>';

    if (st.title) {
      s += T(W / 2, pad + st.titleSize, st.title,
        { size: st.titleSize, fill: st.titleColor, anchor: 'middle', weight: 600 });
    }

    /* 三段表头 */
    const hY = pad + titleH + headerH - 8;
    if (treeW) {
      s += T(xTree0 + treeW / 2, hY, 'Similarity',
        { size: st.headerSize, anchor: 'middle', weight: 600, fill: '#1c2230' });
    }
    s += T((xBars0 + xBars1) / 2, hY, 'Taxonomic composition',
      { size: st.headerSize, anchor: 'middle', weight: 600, fill: '#1c2230' });
    if (st.showLegend) {
      s += T(xBars1 + 8, hY, 'Bacterial taxa',
        { size: st.headerSize, weight: 600, fill: '#1c2230' });
    }

    /* 堆叠条 */
    const yOf = new Map();
    res.order.forEach((si, k) => yOf.set(si, yBars0 + k * rowH));
    res.order.forEach((si) => {
      const y = yOf.get(si);
      let acc = 0;
      const top = y + (rowH - barH) / 2;
      for (let oi = 0; oi < res.nO; oi++) {
        const p = res.rel[oi][si];
        if (p <= 0) continue;
        const w = p * barW;
        s += '<rect x="' + (xBars0 + acc).toFixed(2) + '" y="' + top.toFixed(2) + '" width="'
          + Math.max(0.35, w).toFixed(2) + '" height="' + barH.toFixed(2) + '" fill="' + colors[oi]
          + '"><title>' + esc(res.samples[si] + ' · ' + res.otus[oi] + '：'
            + (p * 100).toFixed(2) + '%') + '</title></rect>';
        acc += w;
      }
    });

    /* 样本树（根左、叶右） */
    if (treeW && res.clustered) {
      const pos = new Map();
      res.cl.order.forEach((leaf, i) => pos.set(leaf, yBars0 + (i + 0.5) * rowH));
      res.cl.merges.forEach((m) => pos.set(m.id, (pos.get(m.a) + pos.get(m.b)) / 2));
      const hMax = res.cl.merges.length ? (res.cl.merges[res.cl.merges.length - 1].h || 1) : 1;
      const depth = (h) => xTree0 + treeW - 4 - (h / hMax) * (treeW - 8);
      res.cl.merges.forEach((m) => {
        const x = depth(m.h);
        const xa = m.a < res.cl.n ? xTree0 + treeW - 4 : depth(res.cl.merges[m.a - res.cl.n].h);
        const xb = m.b < res.cl.n ? xTree0 + treeW - 4 : depth(res.cl.merges[m.b - res.cl.n].h);
        s += '<path d="M' + xa.toFixed(1) + ' ' + pos.get(m.a).toFixed(1) + 'H' + x.toFixed(1)
          + 'V' + pos.get(m.b).toFixed(1) + 'H' + xb.toFixed(1)
          + '" fill="none" stroke="#4a5262" stroke-width="0.85"></path>';
      });
    }

    /* 样本名（竖排） */
    if (st.showLabels && horiz) {
      /* 横排：每个标签只占一行高，字号按行高封顶即可，不会左右互相压 */
      const effH = Math.max(3.6, Math.min(st.labelSize, rowH * 0.85));
      res.order.forEach((si) => {
        s += T(xBars0 - 4, yOf.get(si) + rowH / 2 + effH * 0.35, res.samples[si],
          { size: effH, font: FL, fill: '#3a4252', anchor: 'end' });
      });
    } else if (st.showLabels) {
      /* 竖排标签占的是「竖直方向」的长度：字长超过行距就会上下叠字。
       * 所以字号取 min(用户字号, 行高/最长名字的字宽, 行高)，再用基线把每行居中。 */
      /* Arial 里大写与数字约 0.64em、下划线与小写约 0.5em，按这个估才不会低估长度 */
      const units = (str) => {
        let w = 0;
        for (const ch of str) {
          if (cjk(ch)) w += 1;
          else if (/[A-Z0-9]/.test(ch)) w += 0.64;
          else w += 0.5;
        }
        return w;
      };
      const maxU = Math.max.apply(null, res.samples.map((x) => units(x)).concat([1]));
      /* 留 12% 间隙：正好填满行高时，相邻两行的字会挨在一起连成一片 */
      const eff = Math.max(3.2, Math.min(st.labelSize, rowH * 0.92, (rowH * 0.88) / maxU));
      res.order.forEach((si) => {
        const name = res.samples[si];
        const len = units(name) * eff;
        const y = yOf.get(si) + rowH / 2 + len / 2;      // rotate(-90)+anchor start → 从 y 往上画
        s += T(xBars0 - 3, y, name,
          { size: eff, font: FL, fill: '#3a4252', anchor: 'start', rotate: -90 });
      });
    }

    /* OTU 配色表 */
    if (st.showLegend) {
      const lx = xBars1 + 8;
      const step = st.legendSize + 2.2;
      res.otus.forEach((name, i) => {
        const col = Math.floor(i / perCol);
        const row = i % perCol;
        const x = lx + col * legColW;
        const y = yBars0 + row * step + st.legendSize;
        s += '<rect x="' + x.toFixed(1) + '" y="' + (y - st.legendSize + 0.5).toFixed(1)
          + '" width="6.5" height="6.5" fill="' + colors[i] + '"></rect>'
          + T(x + 8.5, y, name, { size: st.legendSize, fill: '#3a4252' });
      });
    }

    return s + '</svg>';
  }

  function csvOf(res) {
    const rows = [['OTU'].concat(res.order.map((i) => res.samples[i]))];
    res.otus.forEach((o, oi) => {
      rows.push([o].concat(res.order.map((si) => res.rel[oi][si].toFixed(6))));
    });
    return '\ufeff' + rows.map((r) => r.join(',')).join('\n');
  }

  root.BB = { compute: compute, fig: fig, csvOf: csvOf, palette: palette, PALETTES: PALETTES };
})(typeof globalThis !== 'undefined' ? globalThis : this);
