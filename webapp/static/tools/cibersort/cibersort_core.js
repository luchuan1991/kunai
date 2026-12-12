/* CIBERSORT 出图：百分比堆积柱状图 + 分组箱线图。
 * 纯 SVG，无依赖。只负责画，反卷积在服务端做。
 */
(function (root) {
  'use strict';

  /* ggplot2 默认 hue 配色（5 类时正好是 鲑红/橄榄/绿/蓝/品红，与参考图一致） */
  const HUE = {
    1: ['#F8766D'],
    2: ['#F8766D', '#00BFC4'],
    3: ['#F8766D', '#00BA38', '#619CFF'],
    4: ['#F8766D', '#7CAE00', '#00BFC4', '#C77CFF'],
    5: ['#F8766D', '#A3A500', '#00BF7D', '#00B0F6', '#E76BF3'],
    6: ['#F8766D', '#B79F00', '#00BA38', '#00BFC4', '#619CFF', '#F564E3'],
    7: ['#F8766D', '#C49A00', '#53B400', '#00C094', '#00B6EB', '#A58AFF', '#FB61D7'],
    8: ['#F8766D', '#CD9600', '#7CAE00', '#00BE67', '#00BFC4', '#00A9FF', '#C77CFF', '#FF61CC'],
  };

  const DEFAULTS = {
    width: 760,
    height: 460,
    title: '',
    titleSize: 13,
    xLabel: '',     // 留空：堆积图用 Sample type，箱线图用 Cell type
    yLabel: 'Relative Abundance(%)',
    tickSize: 9.5,
    axisSize: 10,
    labelSize: 9.5,
    barGap: 0.18,        // 组内样本间距（占柱宽比例）
    groupGap: 0.9,       // 组间额外间距（占柱宽比例）
    legendSize: 9.5,
    boxWidth: 0.62,      // 箱体宽度（占半格比例）
    showPoints: true,
    showP: true,
    font: 'Arial',
    palette: null,       // 留空 = 按细胞类型数取 hue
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
  function T(x, y, text, o) {
    o = o || {};
    const tr = o.rotate ? ' transform="rotate(' + r1(o.rotate) + ' ' + r1(x) + ' ' + r1(y) + ')"' : '';
    return '<text x="' + r1(x) + '" y="' + r1(y) + '" font-family="' + esc(fam(o.font))
      + '" font-size="' + o.size + '"' + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + ' fill="' + esc(o.fill || '#333') + '"' + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + tr + '>' + esc(text) + '</text>';
  }
  function colorsOf(n, st) {
    if (st && st.palette && st.palette.length) {
      return Array.from({ length: n }, (_, i) => st.palette[i % st.palette.length]);
    }
    if (HUE[n]) return HUE[n];
    /* 超过 8 类时按色相均匀取样 */
    return Array.from({ length: n }, (_, i) => {
      const h = (i * 360 / n + 15) % 360;
      return 'hsl(' + h.toFixed(0) + ',68%,58%)';
    });
  }

  /* ---------------------- 样本 → 组块（保持原顺序） ---------------------- */
  function groupBlocks(samples, groups) {
    const blocks = [];
    samples.forEach((s, i) => {
      const g = groups[i] || '';
      const last = blocks[blocks.length - 1];
      if (last && last.name === g) last.idx.push(i);
      else blocks.push({ name: g, idx: [i] });
    });
    return blocks;
  }

  /* ------------------------------ 堆积柱状图 ------------------------------ */
  function renderStacked(res, styleIn) {
    const st = Object.assign({}, DEFAULTS, styleIn || {});
    const W = Math.round(st.width), H = Math.round(st.height);
    const types = res.cellTypes, samples = res.samples, groups = res.groups;
    const n = samples.length;
    if (!n) return empty(W, H);

    const cols = colorsOf(types.length, st);
    const legendW = Math.min(190, 18 + Math.max.apply(null, types.map((t) => textW(t, st.legendSize)).concat([40])));
    const m = { l: 58, r: 20 + legendW, t: (st.title ? 30 : 12) + 26, b: 46 };
    const pw = Math.max(60, W - m.l - m.r);
    const ph = Math.max(60, H - m.t - m.b);

    const blocks = groupBlocks(samples, groups);
    /* 柱宽：先按「n + 组内间隙 + 组间间隙」分配 */
    const unit = pw / (n + (blocks.length - 1) * st.groupGap + n * st.barGap);
    const barW = unit;
    const gap = unit * st.barGap;
    const gGap = unit * st.groupGap;

    const out = [];
    out.push('<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"></rect>');
    if (st.title) {
      out.push(T(W / 2, 20, st.title, { size: st.titleSize, weight: '600', anchor: 'middle', fill: '#1C2230', font: st.font }));
    }

    /* 计算每根柱的 x */
    let x = m.l;
    const xs = new Array(n);
    blocks.forEach((b, bi) => {
      b.idx.forEach((i, k) => {
        xs[i] = x;
        x += barW + gap;
      });
      if (bi < blocks.length - 1) x += gGap - gap;
    });

    /* 顶部组名灰条 */
    const bandY = m.t - 26;
    blocks.forEach((b) => {
      const x0 = xs[b.idx[0]], x1 = xs[b.idx[b.idx.length - 1]] + barW;
      out.push('<rect x="' + r1(x0) + '" y="' + r1(bandY) + '" width="' + r1(x1 - x0) + '" height="' + 18
        + '" fill="#BFBFBF"></rect>');
      out.push(T((x0 + x1) / 2, bandY + 13, b.name || '—',
        { size: st.tickSize, anchor: 'middle', fill: '#1C2230', font: st.font }));
    });

    /* 堆叠 */
    samples.forEach((s, i) => {
      let yTop = m.t + ph;
      types.forEach((t, ti) => {
        const v = res.fractions[ti][i];
        const h = v * ph;
        if (h <= 0.01) return;
        out.push('<rect x="' + r1(xs[i]) + '" y="' + r1(yTop - h) + '" width="' + r1(barW) + '" height="'
          + r1(h) + '" fill="' + cols[ti] + '" stroke="#FFFFFF" stroke-width="0.35"><title>'
          + esc(s + ' · ' + t + '：' + (v * 100).toFixed(1) + '%') + '</title></rect>');
        yTop -= h;
      });
    });

    /* 坐标轴 */
    out.push('<line x1="' + r1(m.l) + '" y1="' + r1(m.t + ph) + '" x2="' + r1(m.l + pw) + '" y2="' + r1(m.t + ph)
      + '" stroke="#D0D5DE" stroke-width="1"></line>');
    [0, 0.25, 0.5, 0.75, 1].forEach((v) => {
      const y = m.t + ph - v * ph;
      out.push('<line x1="' + r1(m.l - 4) + '" y1="' + r1(y) + '" x2="' + r1(m.l) + '" y2="' + r1(y)
        + '" stroke="#D0D5DE" stroke-width="1"></line>');
      out.push(T(m.l - 8, y + st.tickSize * 0.35, String(v),
        { size: st.tickSize, anchor: 'end', fill: '#5B6472', font: st.font }));
    });
    out.push(T(m.l + pw / 2, H - 12, st.xLabel || 'Sample type',
      { size: st.axisSize + 0.5, anchor: 'middle', fill: '#26303F', font: st.font, weight: '600' }));
    out.push(T(14, m.t + ph / 2, st.yLabel,
      { size: st.axisSize + 0.5, anchor: 'middle', fill: '#26303F', font: st.font, weight: '600', rotate: -90 }));

    /* 图例 */
    let ly = m.t + 6;
    const lx = m.l + pw + 14;
    types.forEach((t, i) => {
      const y = ly + i * (st.legendSize + 7);
      out.push('<rect x="' + r1(lx) + '" y="' + r1(y - 7) + '" width="9" height="9" rx="1.5" fill="' + cols[i] + '"></rect>');
      out.push(T(lx + 14, y, t, { size: st.legendSize, fill: '#3A4252', font: st.font }));
    });

    return wrap(W, H, st, out);
  }

  /* ------------------------------ 箱线图 ------------------------------ */
  function quantile(sorted, q) {
    if (!sorted.length) return 0;
    const pos = (sorted.length - 1) * q;
    const lo = Math.floor(pos), hi = Math.ceil(pos);
    if (lo === hi) return sorted[lo];
    return sorted[lo] + (sorted[hi] - sorted[lo]) * (pos - lo);
  }

  /* Mann-Whitney U（正态近似 + 结校正），两组比较用 */
  function mannWhitney(a, b) {
    const n1 = a.length, n2 = b.length;
    if (n1 < 2 || n2 < 2) return null;
    const all = a.map((v) => ({ v, g: 1 })).concat(b.map((v) => ({ v, g: 2 })));
    all.sort((p, q) => p.v - q.v);
    let i = 0, rankSum = 0;
    const ties = [];
    while (i < all.length) {
      let j = i;
      while (j + 1 < all.length && all[j + 1].v === all[i].v) j++;
      const r = (i + j) / 2 + 1;
      for (let k = i; k <= j; k++) if (all[k].g === 1) rankSum += r;
      if (j > i) ties.push(j - i + 1);
      i = j + 1;
    }
    const N = n1 + n2;
    const u = rankSum - n1 * (n1 + 1) / 2;
    const mu = n1 * n2 / 2;
    let sd2 = n1 * n2 * (N + 1) / 12;
    ties.forEach((t) => { sd2 -= n1 * n2 * (t * t * t - t) / (12 * N * (N - 1)); });
    const sd = Math.sqrt(Math.max(sd2, 1e-9));
    const z = (Math.abs(u - mu) - 0.5) / sd;
    /* 双侧正态近似 */
    const p = 2 * (1 - normCdf(Math.max(0, z)));
    return Math.max(1e-6, Math.min(1, p));
  }
  function normCdf(z) {
    const t = 1 / (1 + 0.2316419 * Math.abs(z));
    const d = 0.3989423 * Math.exp(-z * z / 2);
    const p = d * t * (0.3193815 + t * (-0.3565638 + t * (1.781478 + t * (-1.821256 + t * 1.330274))));
    return z > 0 ? 1 - p : p;
  }
  function starOf(p) {
    if (p == null) return '';
    return p < 0.001 ? '***' : p < 0.01 ? '**' : p < 0.05 ? '*' : 'ns';
  }

  function renderBox(res, styleIn) {
    const st = Object.assign({}, DEFAULTS, styleIn || {});
    const W = Math.round(st.width), H = Math.round(st.height);
    const types = res.cellTypes;
    /* 组的顺序按首次出现 */
    const gOrder = [];
    res.groups.forEach((g) => { if (gOrder.indexOf(g) < 0) gOrder.push(g); });
    const nG = Math.max(1, gOrder.length);
    if (!types.length) return empty(W, H);

    const gCols = colorsOf(nG, st);
    const legendW = Math.min(170, 18 + Math.max.apply(null, gOrder.map((g) => textW(g, st.legendSize)).concat([30])));
    const m = { l: 58, r: 18 + legendW, t: (st.title ? 30 : 12) + 18, b: 78 };
    const pw = Math.max(60, W - m.l - m.r);
    const ph = Math.max(60, H - m.t - m.b);

    /* 每组每类的取值 */
    const data = types.map((t, ti) => gOrder.map((g) => {
      const v = [];
      res.groups.forEach((gg, si) => { if (gg === g) v.push(res.fractions[ti][si]); });
      return v;
    }));
    let ymax = 0;
    data.forEach((row) => row.forEach((arr) => arr.forEach((v) => { if (v > ymax) ymax = v; })));
    ymax = Math.max(0.05, ymax * 1.18);

    const Y = (v) => m.t + ph - (v / ymax) * ph;
    const slot = pw / types.length;
    const half = slot / (nG + 0.6);

    const out = [];
    out.push('<rect width="' + W + '" height="' + H + '" fill="#FFFFFF"></rect>');
    if (st.title) {
      out.push(T(W / 2, 20, st.title, { size: st.titleSize, weight: '600', anchor: 'middle', fill: '#1C2230', font: st.font }));
    }

    const yt = niceTicks(0, ymax, 5);
    yt.forEach((v) => {
      out.push('<line x1="' + r1(m.l) + '" y1="' + r1(Y(v)) + '" x2="' + r1(m.l + pw) + '" y2="' + r1(Y(v))
        + '" stroke="#EDEFF4" stroke-width="0.8"></line>');
      out.push(T(m.l - 7, Y(v) + st.tickSize * 0.35, v.toFixed(2),
        { size: st.tickSize, anchor: 'end', fill: '#5B6472', font: st.font }));
    });

    types.forEach((t, ti) => {
      const cx = m.l + slot * (ti + 0.5);
      const bw = half * st.boxWidth;
      let topY = Infinity;
      gOrder.forEach((g, gi) => {
        const arr = data[ti][gi].slice().sort((a, b) => a - b);
        if (!arr.length) return;
        const x0 = cx - (nG * half) / 2 + half * (gi + 0.5);
        const q1 = quantile(arr, 0.25), q2 = quantile(arr, 0.5), q3 = quantile(arr, 0.75);
        const iqr = q3 - q1;
        const lo = Math.max(0, Math.min.apply(null, arr.filter((v) => v >= q1 - 1.5 * iqr).concat([q1])));
        const hi = Math.max.apply(null, arr.filter((v) => v <= q3 + 1.5 * iqr).concat([q3]));
        const col = gCols[gi];
        out.push('<line x1="' + r1(x0) + '" y1="' + r1(Y(lo)) + '" x2="' + r1(x0) + '" y2="' + r1(Y(hi))
          + '" stroke="' + col + '" stroke-width="1"><title>' + esc(t + ' · ' + g + '：n=' + arr.length) + '</title></line>');
        out.push('<line x1="' + r1(x0 - bw * 0.22) + '" y1="' + r1(Y(lo)) + '" x2="' + r1(x0 + bw * 0.22)
          + '" y2="' + r1(Y(lo)) + '" stroke="' + col + '" stroke-width="1"></line>');
        out.push('<line x1="' + r1(x0 - bw * 0.22) + '" y1="' + r1(Y(hi)) + '" x2="' + r1(x0 + bw * 0.22)
          + '" y2="' + r1(Y(hi)) + '" stroke="' + col + '" stroke-width="1"></line>');
        out.push('<rect x="' + r1(x0 - bw / 2) + '" y="' + r1(Y(q3)) + '" width="' + r1(bw) + '" height="'
          + r1(Math.max(1, Y(q1) - Y(q3))) + '" fill="' + col + '" fill-opacity="0.85" stroke="' + col
          + '" stroke-width="0.8"></rect>');
        out.push('<line x1="' + r1(x0 - bw / 2) + '" y1="' + r1(Y(q2)) + '" x2="' + r1(x0 + bw / 2)
          + '" y2="' + r1(Y(q2)) + '" stroke="#FFFFFF" stroke-width="1.4"></line>');
        if (st.showPoints) {
          arr.forEach((v, k) => {
            const jx = ((k * 37 % 11) / 11 - 0.5) * bw * 1.15;
            out.push('<circle cx="' + r1(x0 + jx) + '" cy="' + r1(Y(v)) + '" r="1.5" fill="#3A4252" fill-opacity="0.55"></circle>');
          });
        }
        if (Y(hi) < topY) topY = Y(hi);
      });
      /* 两组时标显著性 */
      if (st.showP && nG === 2) {
        const p = mannWhitney(data[ti][0], data[ti][1]);
        const s = starOf(p);
        if (s) {
          const yy = Math.max(m.t + 8, topY - 12);
          out.push(T(cx, yy, s, { size: st.labelSize + 0.5, anchor: 'middle', fill: '#26303F', font: st.font, weight: '600' }));
        }
      }
      out.push(T(cx, m.t + ph + 14, t, {
        size: st.tickSize, anchor: 'end', fill: '#3A4252', font: st.font, rotate: -38,
      }));
    });

    out.push('<line x1="' + r1(m.l) + '" y1="' + r1(m.t + ph) + '" x2="' + r1(m.l + pw) + '" y2="' + r1(m.t + ph)
      + '" stroke="#D0D5DE" stroke-width="1"></line>');
    out.push(T(m.l + pw / 2, H - 10, st.xLabel || 'Cell type',
      { size: st.axisSize + 0.5, anchor: 'middle', fill: '#26303F', font: st.font, weight: '600' }));
    out.push(T(14, m.t + ph / 2, st.yLabel,
      { size: st.axisSize + 0.5, anchor: 'middle', fill: '#26303F', font: st.font, weight: '600', rotate: -90 }));

    /* 图例 */
    let ly = m.t + 6;
    const lx = m.l + pw + 14;
    gOrder.forEach((g, i) => {
      const y = ly + i * (st.legendSize + 7);
      out.push('<rect x="' + r1(lx) + '" y="' + r1(y - 7) + '" width="9" height="9" rx="1.5" fill="' + gCols[i] + '"></rect>');
      out.push(T(lx + 14, y, g, { size: st.legendSize, fill: '#3A4252', font: st.font }));
    });

    return wrap(W, H, st, out);
  }

  function niceTicks(min, max, target) {
    if (!(max > min)) return [min];
    const raw = (max - min) / Math.max(1, target);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const norm = raw / mag;
    const step = (norm <= 1.5 ? 1 : norm <= 3 ? 2 : norm <= 7 ? 5 : 10) * mag;
    const out = [];
    for (let v = Math.ceil(min / step) * step; v <= max + 1e-9; v += step) {
      out.push(Math.abs(v) < 1e-9 ? 0 : Number(v.toFixed(6)));
    }
    return out;
  }

  function wrap(W, H, st, parts) {
    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + esc(fam(st.font)) + '">'
      + parts.join('') + '</svg>';
  }
  function empty(W, H) {
    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H + '">'
      + '<rect width="' + W + '" height="' + H + '" fill="#fff"/>'
      + '<text x="' + W / 2 + '" y="' + H / 2 + '" text-anchor="middle" font-size="13" fill="#8b94a5">没有结果</text></svg>';
  }

  /* 结果表：cellType × sample 的百分比矩阵 */
  function tableCsv(res) {
    const head = ['cellType'].concat(res.samples.map((s, i) => '"' + s + '(' + (res.groups[i] || '') + ')"'));
    const body = res.cellTypes.map((t, ti) => ['"' + t + '"'].concat(
      res.fractions[ti].map((v) => (v * 100).toFixed(3))));
    return '\ufeff' + [head.join(',')].concat(body.map((r) => r.join(','))).join('\n');
  }

  root.CS = { renderStacked, renderBox, tableCsv, DEFAULTS, mannWhitney, colorsOf };
})(typeof window !== 'undefined' ? window : globalThis);
