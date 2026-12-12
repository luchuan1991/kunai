/* β 多样性注释树图
 *
 * 一张环形树 + 四圈注释：
 *   内圈   环形层次聚类树（叶在圆周上，根在中心）
 *   外圈1  样本名（沿半径方向写）
 *   外圈2  热图环（连续值，逐列一圈）
 *   外圈3  标签环（分类值，逐列一圈）
 *   外圈4  堆叠柱环（分类单元计数，长度 ∝ 该样本总量）
 *
 * 口径：
 *   距离 / 聚类复用 BT.dist + BT.cluster（与 β 多样性那几张卡同源）
 *   环上的样本顺序 = 树的叶序；所有环共用这一顺序，才能和树对上
 *   热图颜色以 0 为分界（数据是 z 分数）；柱环按各样本总量归一
 */
(function (root) {
  'use strict';

  const HEAT_RAMP = ['#2f8f8a', '#a8d5cd', '#f6f1e2', '#f0b27a', '#df7a2f'];
  const CAT = ['#e41a1c', '#377eb8', '#4daf4a', '#984ea3', '#ff7f00', '#00bcd4',
    '#a65628', '#f7c948', '#8c510a', '#6a3d9a', '#41b6c4', '#d95f02'];
  const BAR_PAL = ['#1f78b4', '#33a02c', '#e31a1c', '#ff7f00', '#6a3d9a',
    '#b15928', '#a6cee3', '#fb9a99'];

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function cjk(ch) { return /[\u3400-\u9FFF]/.test(ch); }
  function textW(s, size) {
    let w = 0;
    for (const ch of String(s)) {
      if (cjk(ch)) w += size;
      else if (/[A-Z]/.test(ch)) w += size * 0.68;
      else if (/[a-z]/.test(ch)) w += size * 0.52;
      else if (/[0-9]/.test(ch)) w += size * 0.56;
      else w += size * 0.3;
    }
    return w;
  }
  function fam(f) {
    if (!f || f === 'Arial') return '"Arial", "Helvetica Neue", "Microsoft YaHei", sans-serif';
    if (f === 'Times') return '"Times New Roman", "Songti SC", "SimSun", serif';
    return '"' + f + '", "Arial", "Microsoft YaHei", sans-serif';
  }
  function T(x, y, s, o) {
    o = o || {};
    const ang = o.rotate ? ' transform="rotate(' + o.rotate.toFixed(1) + ' ' + (+x).toFixed(1) + ' ' + (+y).toFixed(1) + ')"' : '';
    return '<text x="' + (+x).toFixed(1) + '" y="' + (+y).toFixed(1) + '"'
      + ' font-family="' + esc(fam(o.font)) + '" font-size="' + (o.size || 10) + '"'
      + ' fill="' + (o.fill || '#26303f') + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + ang + '>' + esc(s) + '</text>';
  }

  /* ---------------- 颜色 ---------------- */
  /* 既要吃 #rrggbb，也要吃 rgb(r,g,b)——插值出来的中间色是 rgb() 字符串，
   * 只认 hex 的话二次插值会得到 NaN，整圈热图渲染成黑色（实测踩过）。 */
  function hex2rgb(h) {
    const s2 = String(h).trim();
    if (s2[0] === '#') {
      const v = s2.slice(1);
      const k = v.length === 3 ? v.split('').map((c) => c + c).join('') : v;
      return [parseInt(k.slice(0, 2), 16), parseInt(k.slice(2, 4), 16), parseInt(k.slice(4, 6), 16)];
    }
    const m = s2.match(/(\d+(?:\.\d+)?)/g);
    if (m && m.length >= 3) return [Number(m[0]), Number(m[1]), Number(m[2])];
    return [0, 0, 0];
  }
  function mix(a, b, t) {
    const A = hex2rgb(a), B = hex2rgb(b);
    const k = Math.max(0, Math.min(1, t));
    return 'rgb(' + A.map((v, i) => Math.round(v + (B[i] - v) * k)).join(',') + ')';
  }
  /* 连续值 → 颜色：t 在 0..1；ramp 是任意长度的色标数组 */
  function heatColor(t, ramp) {
    const R = ramp || HEAT_RAMP;
    const x = Math.max(0, Math.min(1, t)) * (R.length - 1);
    const i = Math.min(R.length - 2, Math.floor(x));
    return mix(R[i], R[i + 1], x - i);
  }
  function rampGradient(id, horizontal, ramp) {
    const R = ramp || HEAT_RAMP;
    const stops = R.map((c, i) => '<stop offset="' + (i / (R.length - 1) * 100).toFixed(0)
      + '%" stop-color="' + c + '"></stop>').join('');
    return '<linearGradient id="' + id + '" x1="0" y1="0" x2="' + (horizontal ? 1 : 0) + '" y2="'
      + (horizontal ? 0 : 1) + '">' + stops + '</linearGradient>';
  }
  /* 三色 → 五档：中间再插两个过渡色，环形小格子上过渡更自然 */
  function rampOf(st) {
    if (!st || (!st.heatLow && !st.heatMid && !st.heatHigh)) return HEAT_RAMP;
    const lo = st.heatLow || HEAT_RAMP[0];
    const md = st.heatMid || HEAT_RAMP[2];
    const hi = st.heatHigh || HEAT_RAMP[4];
    return [lo, mix(lo, md, 0.5), md, mix(md, hi, 0.5), hi];
  }

  /* ---------------- 解析 ---------------- */
  function parseValueTable(rows, name) {
    rows = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (rows.length < 2) throw new Error((name || '表') + '至少要有表头 + 1 行数据');
    const head = rows[0].map((c) => String(c == null ? '' : c).trim());
    const cols = head.slice(1).filter((c) => c !== '');
    const samples = [], mat = [];
    rows.slice(1).forEach((r) => {
      const s = String(r[0] == null ? '' : r[0]).trim();
      if (!s) return;
      samples.push(s);
      mat.push(cols.map((c, j) => {
        const v = r[j + 1];
        return (v == null || v === '' || !isFinite(Number(v))) ? null : Number(v);
      }));
    });
    return { cols: cols, samples: samples, mat: mat };
  }

  function parseLabelTable(rows, name) {
    rows = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (rows.length < 2) throw new Error((name || '标签表') + '至少要有表头 + 1 行数据');
    const head = rows[0].map((c) => String(c == null ? '' : c).trim());
    const cols = head.slice(1).filter((c) => c !== '');
    const samples = [], mat = [];
    rows.slice(1).forEach((r) => {
      const s = String(r[0] == null ? '' : r[0]).trim();
      if (!s) return;
      samples.push(s);
      mat.push(cols.map((c, j) => {
        const v = r[j + 1];
        return (v == null || v === '') ? '' : String(v).trim();
      }));
    });
    return { cols: cols, samples: samples, mat: mat };
  }

  /* ---------------- 计算 ---------------- */
  function compute(input, opts) {
    opts = opts || {};
    const table = input.table;
    const n = table.samples.length;
    if (n < 3) throw new Error('样本数不足 3 个，做不了聚类（现在 ' + n + ' 个）');
    const sm = BT.sampleMatrix(table);
    const metric = opts.metric || 'bray';
    const linkage = opts.linkage || 'average';
    const D = BT.dist(sm.M, sm.n, sm.p, metric);
    for (let i = 0; i < n * n; i++) {
      if (!isFinite(D[i])) throw new Error('距离矩阵里有非数值（' + metric + '），检查是否有整列全零的样本');
    }
    const cl = BT.cluster(D, n, linkage);

    /* 环上的顺序 = 叶序 */
    const order = cl.order.slice();
    const pos = new Array(n);
    order.forEach((leaf, k) => { pos[leaf] = k; });
    const step = Math.PI * 2 / n;
    const angleOf = new Array(n);
    for (let k = 0; k < n; k++) angleOf[k] = -Math.PI / 2 + (k + 0.5) * step;

    /* 把 merge 的子节点 id 映射到「叶序区间」，再算每个节点的角度范围 */
    const N = 2 * n - 1;
    const rng = new Array(N);
    for (let i = 0; i < n; i++) rng[i] = [angleOf[i], angleOf[i]];
    const hOf = new Float64Array(N);
    cl.merges.forEach((m) => {
      const A = rng[m.a], B = rng[m.b];
      rng[m.id] = [Math.min(A[0], B[0]), Math.max(A[1], B[1])];
      hOf[m.id] = m.h;
    });
    const hMax = Math.max.apply(null, Array.from(hOf).concat([1e-9]));

    /* 各表按样本名对齐到叶序 */
    const idxOf = (s) => table.samples.indexOf(s);
    const align = (tbl) => {
      /* 返回 tbl 的列 × 叶序 的值矩阵（按叶序重排） */
      const map = {};
      tbl.samples.forEach((s, i) => { map[s] = i; });
      return tbl.mat ? table.samples.map((s) => (map[s] == null ? null : tbl.mat[map[s]])) : [];
    };
    const heatRows = input.heat ? align(input.heat) : null;
    const labelRows = input.labels ? align(input.labels) : null;
    const barRows = input.bars ? align(input.bars) : null;

    /* 热图色标：所有列共用一个范围，0 在中点（数据是 z 分数） */
    let vmin = Infinity, vmax = -Infinity;
    if (heatRows) {
      heatRows.forEach((row) => {
        if (!row) return;
        row.forEach((v) => { if (v != null) { vmin = Math.min(vmin, v); vmax = Math.max(vmax, v); } });
      });
    }
    if (!isFinite(vmin)) { vmin = -1; vmax = 1; }
    const mid = (vmin < 0 && vmax > 0) ? 0 : (vmin + vmax) / 2;

    /* 柱环：按样本总量堆叠 */
    let barMax = 0;
    if (barRows) {
      barRows.forEach((row) => {
        if (!row) return;
        barMax = Math.max(barMax, row.reduce((s, v) => s + (v > 0 ? v : 0), 0));
      });
    }

    /* 标签环的类目顺序（按出现顺序） */
    const legends = [];
    if (labelRows && input.labels) {
      input.labels.cols.forEach((col, j) => {
        const seen = [];
        labelRows.forEach((row) => {
          if (!row) return;
          const v = row[j];
          if (v && seen.indexOf(v) < 0) seen.push(v);
        });
        const map = {};
        const shift = opts.catShift || 0;
        seen.forEach((v, i) => { map[v] = CAT[(i + shift) % CAT.length]; });
        legends.push({ title: col, keys: seen, colors: seen.map((v) => map[v]), kind: 'cat' });
      });
    }
    if (barRows && input.bars) {
      legends.push({
        title: 'Taxa', keys: input.bars.cols,
        colors: input.bars.cols.map((_, i) => BAR_PAL[i % BAR_PAL.length]), kind: 'bar',
      });
    }

    return {
      n: n, metric: metric, linkage: linkage, hMax: hMax,
      samples: order.map((i) => table.samples[i]),
      /* 叶序索引 k → 原样本下标 */
      leafOf: order.slice(),
      angleOf: order.map((leaf) => angleOf[leaf]),
      step: step,
      merges: cl.merges, rng: rng, hOf: Array.from(hOf),
      heat: heatRows ? { cols: input.heat.cols, rows: heatRows, vmin: vmin, vmax: vmax, mid: mid } : null,
      labels: labelRows ? { cols: input.labels.cols, rows: labelRows, map: legends } : null,
      bars: barRows ? { cols: input.bars.cols, rows: barRows, max: barMax } : null,
      legends: legends,
      nOtus: table.otus.length,
      clamped: cl.merges.filter((m) => m.clamp).length,
      zeroBranches: cl.merges.filter((m) => m.h < 1e-9).length,
    };
  }

  /* ---------------- 出图 ---------------- */
  const D2R = Math.PI / 180;
  const pt = (cx, cy, r, a) => [cx + Math.cos(a) * r, cy + Math.sin(a) * r];

  function sector(cx, cy, r0, r1, a0, a1) {
    if (a1 - a0 < 1e-6 || r1 - r0 < 0.2) return '';
    const large = (a1 - a0) > Math.PI ? 1 : 0;
    const p1 = pt(cx, cy, r1, a0), p2 = pt(cx, cy, r1, a1);
    const p3 = pt(cx, cy, r0, a1), p4 = pt(cx, cy, r0, a0);
    return 'M' + p1[0].toFixed(1) + ' ' + p1[1].toFixed(1)
      + 'A' + r1.toFixed(1) + ' ' + r1.toFixed(1) + ' 0 ' + large + ' 1 ' + p2[0].toFixed(1) + ' ' + p2[1].toFixed(1)
      + 'L' + p3[0].toFixed(1) + ' ' + p3[1].toFixed(1)
      + 'A' + r0.toFixed(1) + ' ' + r0.toFixed(1) + ' 0 ' + large + ' 0 ' + p4[0].toFixed(1) + ' ' + p4[1].toFixed(1)
      + 'Z';
  }

  function fig(res, st) {
    st = st || {};
    const F = st.font || 'Arial';
    const W = st.width || 780, H = st.height || 720;
    const legendW = st.showLegend === false ? 0 : (st.legendW || 170);
    const titleH = st.title ? (st.titleSize || 14) + 12 : 8;

    const availW = W - legendW - 24;
    const availH = H - titleH - 16;
    const Rout = Math.min(availW, availH) / 2 - 6;
    const cx = 12 + availW / 2;
    const cy = titleH + availH / 2 + 4;

    const rTreeOut = Rout * 0.37;
    const rTreeIn = Rout * 0.05;
    /* 样本名沿半径往外写，必须给它单独一条带：不然字会压到热图环上（实测踩过） */
    const nameBand = st.showNames === false ? 0 : (st.nameBand == null ? 20 : st.nameBand);
    const nameR = rTreeOut + 3;
    const heatH = st.heatH || Math.max(4, Rout * 0.028);
    const heatFrom = rTreeOut + nameBand + 3;
    const nHeat = res.heat ? res.heat.cols.length : 0;
    const labelH = st.labelH || Math.max(4, Rout * 0.028);
    const labelFrom = heatFrom + nHeat * heatH + (nHeat ? 3 : 0);
    const nLabel = res.labels ? res.labels.cols.length : 0;
    const barFrom = labelFrom + nLabel * labelH + 3;
    const barMax = Math.max(8, Rout - barFrom - 4);

    const ramp = rampOf(st);
    let s = '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '"><defs>' + rampGradient('atHeat', true, ramp) + '</defs>'
      + '<rect width="' + W + '" height="' + H + '" fill="#ffffff"></rect>';

    if (st.title) {
      s += T(12, 6 + (st.titleSize || 14), st.title,
        { size: st.titleSize || 14, fill: st.titleColor || '#1c2230', weight: st.titleBold === false ? 400 : 600, font: F });
    }

    /* ---- 树 ---- */
    /* 浅层分支常常全挤在叶端（h 很小），平方根能把它们拉开；
     * 代价是分支长度不再与距离成正比，所以默认仍是线性，只作为可选。 */
    const tf = st.treeScale === 'sqrt' ? (h) => Math.sqrt(h / res.hMax) : (h) => h / res.hMax;
    const rOf = (h) => rTreeOut - tf(h) * (rTreeOut - rTreeIn);
    const lineCol = st.treeColor || '#1a1a1a';
    const lw = st.treeW || 0.9;
    res.merges.forEach((m) => {
      const rg = res.rng[m.id];
      const r = rOf(m.h);
      const p1 = pt(cx, cy, r, rg[0]), p2 = pt(cx, cy, r, rg[1]);
      const large = (rg[1] - rg[0]) > Math.PI ? 1 : 0;
      s += '<path d="M' + p1[0].toFixed(1) + ' ' + p1[1].toFixed(1) + 'A' + r.toFixed(1) + ' ' + r.toFixed(1)
        + ' 0 ' + large + ' 1 ' + p2[0].toFixed(1) + ' ' + p2[1].toFixed(1)
        + '" fill="none" stroke="' + lineCol + '" stroke-width="' + lw + '"></path>';
      [m.a, m.b].forEach((c) => {
        const ca = (res.rng[c][0] + res.rng[c][1]) / 2;
        const cr = c < res.n ? rTreeOut : rOf(res.hOf[c]);
        const q1 = pt(cx, cy, cr, ca), q2 = pt(cx, cy, r, ca);
        s += '<line x1="' + q1[0].toFixed(1) + '" y1="' + q1[1].toFixed(1) + '" x2="' + q2[0].toFixed(1)
          + '" y2="' + q2[1].toFixed(1) + '" stroke="' + lineCol + '" stroke-width="' + lw + '"></line>';
      });
    });

    /* 叶端小点：树与样本名之间有个落脚点，读者才知道每个样本对应哪根枝 */
    if (st.tipDot !== false) {
      const rr = st.tipR || 1.3;
      res.samples.forEach((smp, k) => {
        const [x, y] = pt(cx, cy, rTreeOut, res.angleOf[k]);
        s += '<circle cx="' + x.toFixed(1) + '" cy="' + y.toFixed(1) + '" r="' + rr + '" fill="' + lineCol + '"></circle>';
      });
    }

    /* ---- 样本名（沿半径写） ---- */
    if (st.showNames !== false) {
      const fs = st.nameSize || 5.4;
      res.samples.forEach((smp, k) => {
        const a = res.angleOf[k];
        const [x, y] = pt(cx, cy, nameR, a);
        const deg = a / D2R;
        const flip = Math.cos(a) < 0;
        s += T(x, y, smp, {
          size: fs, fill: st.nameColor || '#4a5262', font: F,
          rotate: flip ? deg + 180 : deg, anchor: flip ? 'end' : 'start',
        });
      });
    }

    /* ---- 热图环 ---- */
    const gap = Math.min(res.step * 0.10, 0.02);
    if (res.heat) {
      const h = res.heat;
      const span = h.vmax - h.mid > 0 && h.mid - h.vmin > 0
        ? Math.max(h.vmax - h.mid, h.mid - h.vmin) : Math.max(1e-9, h.vmax - h.vmin);
      h.cols.forEach((col, j) => {
        const r0 = heatFrom + j * heatH, r1 = r0 + heatH * (st.cellGap === false ? 1 : 0.94);
        res.samples.forEach((smp, k) => {
          const v = h.rows[res.leafOf[k]] ? h.rows[res.leafOf[k]][j] : null;
          const a = res.angleOf[k];
          if (v == null) {
            s += '<path d="' + sector(cx, cy, r0, r1, a - gap, a + gap) + '" fill="#eeeeee" stroke="#ffffff" stroke-width="0.35"></path>';
            return;
          }
          const t = 0.5 + (v - h.mid) / (2 * span);
          s += '<path d="' + sector(cx, cy, r0, r1, a - gap, a + gap) + '" fill="' + heatColor(t, ramp)
            + '" stroke="#ffffff" stroke-width="0.35"></path>';
        });
      });
    }

    /* ---- 标签环 ---- */
    if (res.labels) {
      res.labels.cols.forEach((col, j) => {
        const r0 = labelFrom + j * labelH, r1 = r0 + labelH * 0.94;
        const lg = res.legends.find((l) => l.title === col);
        const map = {};
        if (lg) lg.keys.forEach((k2, i) => { map[k2] = lg.colors[i]; });
        res.samples.forEach((smp, k) => {
          const row = res.labels.rows[res.leafOf[k]];
          const a = res.angleOf[k];
          const val = row ? row[j] : '';
          s += '<path d="' + sector(cx, cy, r0, r1, a - gap, a + gap) + '" fill="'
            + (val && map[val] ? map[val] : '#ffffff') + '" stroke="#ffffff" stroke-width="0.35"></path>';
        });
      });
      /* 环名默认不画在环上：图例块标题就是这几个名字，再写一遍只会挡住色块。
       * 需要平台原图那种「环名贴着 12 点」的效果，把「环名标注」打开。 */
      if (st.ringLabels) {
        const fs = st.ringLabelSize || 6.4;
        res.labels.cols.forEach((col, j) => {
          const r = labelFrom + (j + 0.5) * labelH;
          const w = textW(col, fs);
          s += '<rect x="' + (cx - w - 5).toFixed(1) + '" y="' + (cy - r - fs * 0.8).toFixed(1)
            + '" width="' + (w + 4).toFixed(1) + '" height="' + (fs + 2).toFixed(1)
            + '" fill="#ffffff" opacity="0.85"></rect>'
            + T(cx - 3, cy - r + fs * 0.35, col, { size: fs, fill: '#3a4252', anchor: 'end', font: F });
        });
      }
    }

    /* ---- 柱环 ---- */
    if (res.bars && res.bars.max > 0) {
      const b = res.bars;
      const k2 = barMax / b.max;
      res.samples.forEach((smp, k) => {
        const row = b.rows[res.leafOf[k]];
        if (!row) return;
        const a = res.angleOf[k];
        let acc = 0;
        b.cols.forEach((col, j) => {
          const v = row[j];
          if (!(v > 0)) return;
          const h = v * k2;
          const r0 = barFrom + acc, r1 = barFrom + acc + h;
          acc += h;
          s += '<path d="' + sector(cx, cy, r0, r1, a - gap, a + gap) + '" fill="'
            + BAR_PAL[j % BAR_PAL.length] + '"></path>';
        });
        /* 段与段之间留一条白缝，不然两种颜色贴在一起分不开 */
        acc = 0;
        b.cols.forEach((col, j) => {
          const v = row[j];
          if (!(v > 0)) return;
          const h = v * k2;
          if (acc > 0) {
            const y1 = barFrom + acc;
            const p1 = pt(cx, cy, y1, a - gap), p2 = pt(cx, cy, y1, a + gap);
            s += '<line x1="' + p1[0].toFixed(1) + '" y1="' + p1[1].toFixed(1) + '" x2="' + p2[0].toFixed(1)
              + '" y2="' + p2[1].toFixed(1) + '" stroke="#ffffff" stroke-width="0.5"></line>';
          }
          acc += h;
        });
      });
      /* 外圈引导线 + 顶端刻度轴 */
      s += '<circle cx="' + cx + '" cy="' + cy + '" r="' + (Rout).toFixed(1)
        + '" fill="none" stroke="#c9ced6" stroke-width="0.8"></circle>';
      if (st.showAxis !== false) {
        const ax = cx, aDeg = -90 * D2R;
        s += '<line x1="' + ax + '" y1="' + (cy - barFrom).toFixed(1) + '" x2="' + ax + '" y2="'
          + (cy - barFrom - barMax).toFixed(1) + '" stroke="#4a5262" stroke-width="0.8"></line>';
        const ticks = niceTicks(0, b.max, 6);
        const fs = st.axisSize || 6.2;
        const maxLab = Math.max.apply(null, ticks.map((v) => textW(fmtAxis(v), fs)).concat([10]));
        s += '<rect x="' + (ax - maxLab - 7).toFixed(1) + '" y="' + (cy - barFrom - barMax - 2).toFixed(1)
          + '" width="' + (maxLab + 9).toFixed(1) + '" height="' + (barMax + 4).toFixed(1)
          + '" fill="#ffffff" opacity="0.78"></rect>';
        ticks.forEach((v) => {
          if (v > b.max * 1.001) return;
          const y = cy - barFrom - v * k2;
          s += '<line x1="' + (ax - 2.5) + '" y1="' + y.toFixed(1) + '" x2="' + ax + '" y2="' + y.toFixed(1)
            + '" stroke="#4a5262" stroke-width="0.8"></line>'
            + T(ax - 4, y + fs * 0.35, fmtAxis(v), { size: fs, fill: '#4a5262', anchor: 'end', font: F });
        });
      }
    }

    /* ---- 图例 ---- */
    if (st.showLegend !== false && res.legends.length) {
      const fs = st.legendSize || 7.2;
      const x0 = W - legendW + 6;
      let y = titleH + 14;
      res.legends.forEach((lg) => {
        s += T(x0, y, lg.title, { size: fs + 0.6, fill: '#26303f', weight: 600, font: F });
        y += fs + 5;
        lg.keys.forEach((k2, i) => {
          s += '<rect x="' + x0 + '" y="' + (y - fs + 1).toFixed(1) + '" width="' + fs + '" height="' + fs
            + '" fill="' + lg.colors[i] + '"></rect>'
            + T(x0 + fs + 3, y, k2, { size: fs, fill: '#3a4252', font: F });
          y += fs + 3;
        });
        y += 8;
      });
      /* 热图色标 */
      if (res.heat) {
        const bw = Math.min(90, legendW - 40);
        s += T(x0, y, 'Heatmap', { size: fs + 0.6, fill: '#26303f', weight: 600, font: F });
        y += fs + 5;
        s += '<rect x="' + x0 + '" y="' + y.toFixed(1) + '" width="' + bw + '" height="8" fill="url(#atHeat)" stroke="#d8dee9" stroke-width="0.5"></rect>'
          + T(x0, y + 18, res.heat.vmin.toFixed(2), { size: fs - 0.6, fill: '#6b7484', font: F })
          + T(x0 + bw, y + 18, res.heat.vmax.toFixed(2), { size: fs - 0.6, fill: '#6b7484', anchor: 'end', font: F });
      }
    }

    s += '</svg>';
    return s;
  }

  function niceTicks(lo, hi, n) {
    n = n || 5;
    if (!(hi > lo)) return [lo];
    const raw = (hi - lo) / n;
    const mag = Math.pow(10, Math.floor(Math.log10(raw || 1)));
    const k = raw / mag;
    const step = (k >= 7.5 ? 10 : k >= 3.5 ? 5 : k >= 1.5 ? 2 : 1) * mag;
    const out = [];
    for (let v = Math.ceil(lo / step) * step; v <= hi + step / 2; v += step) {
      out.push(Math.abs(v) < step / 1e6 ? 0 : v);
    }
    return out;
  }
  function fmtAxis(v) {
    const a = Math.abs(v);
    if (a >= 1e6) return +(v / 1e6).toFixed(2) + 'M';
    if (a >= 1e3) return +(v / 1e3).toFixed(1) + 'k';
    return String(Math.round(v));
  }

  function csvOf(res) {
    const rows = [['sample', 'leaf_order']];
    if (res.heat) res.heat.cols.forEach((c) => rows[0].push(c));
    if (res.labels) res.labels.cols.forEach((c) => rows[0].push(c));
    if (res.bars) {
      res.bars.cols.forEach((c) => rows[0].push(c));
      rows[0].push('total');
    }
    res.samples.forEach((smp, k) => {
      const i = res.leafOf[k];
      const r = [smp, String(k + 1)];
      if (res.heat) res.heat.cols.forEach((__, j) => r.push(res.heat.rows[i] ? (res.heat.rows[i][j] == null ? '' : res.heat.rows[i][j]) : ''));
      if (res.labels) res.labels.cols.forEach((__, j) => r.push(res.labels.rows[i] ? res.labels.rows[i][j] : ''));
      if (res.bars) {
        let tot = 0;
        res.bars.cols.forEach((__, j) => {
          const v = res.bars.rows[i] ? res.bars.rows[i][j] : null;
          r.push(v == null ? '' : v);
          if (v > 0) tot += v;
        });
        r.push(tot);
      }
      rows.push(r);
    });
    return '\ufeff' + rows.map((r) => r.map((v) => {
      const s2 = v == null ? '' : String(v);
      return /[",\n]/.test(s2) ? '"' + s2.replace(/"/g, '""') + '"' : s2;
    }).join(',')).join('\n');
  }

  root.AT = {
    parseValueTable: parseValueTable, parseLabelTable: parseLabelTable,
    compute: compute, fig: fig, csvOf: csvOf, heatColor: heatColor,
    CAT: CAT, BAR_PAL: BAR_PAL,
  };
})(typeof window !== 'undefined' ? window : this);
