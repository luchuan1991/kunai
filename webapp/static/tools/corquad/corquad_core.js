/* 关联九象限图（跨组学相关）：计算内核
 *
 * 输入是两张「物质 × 样本」表达矩阵，最后一列是该物质的 logFC。
 * 对组学 1 的每个物质与组学 2 的每个物质，在共同样本上算相关；
 * 只保留 |r| ≥ 相关性阈值且 p < Pvalue 的配对，把这些配对的
 * (logFC組學1, logFC組學2) 画进九象限。
 *
 * 所以图上的点不是「一个物质」，而是「一对物质」：同一个物质的 logFC
 * 会在图上形成一条竖线（或横线），这是笛卡尔积的必然结果，不是画错。
 *
 * 类别（按象限）：
 *   Q1/Q9 两轴都超阈值且方向相反 → Opposite changes
 *   Q3/Q7 两轴都超阈值且同向     → Homodirectional changes
 *   Q4/Q6 只有横轴（组学 1）超    → Substance 1 changes
 *   Q2/Q8 只有纵轴（组学 2）超    → Substance 2 changes
 *   Q5    都不超                 → None
 *
 * 注意：原卡片的图例把 Substance 1 / 2 标反了（蓝色落在 Q2/Q8 却写 Substance 1），
 * 本实现按语义纠正；颜色仍沿用原图（蓝在竖直带、绿在水平带），画面与原来一致。
 */
(function (root) {
  'use strict';

  const CLASSES = [
    { id: 'opposite', label: 'Opposite changes', cn: '反向' },
    { id: 'homo', label: 'Homodirectional changes', cn: '同向' },
    { id: 'sub1', label: 'Substance 1 changes', cn: '仅组学 1 差异' },
    { id: 'sub2', label: 'Substance 2 changes', cn: '仅组学 2 差异' },
    { id: 'none', label: 'None', cn: '均非差异' },
  ];
  /* 颜色按原图的「位置」定：竖直带（Q2/Q8）蓝、水平带（Q4/Q6）绿。
   * 原图把这两个的标签写反了，本卡保留画面、纠正标签（见文件头注释）。 */
  const COLORS = {
    opposite: '#F8766D', homo: '#E76BF3', sub1: '#2E8B57', sub2: '#3B3BF5', none: '#E8A33D',
  };

  const DEFAULT_STYLE = {
    width: 720, height: 560,
    font: 'Arial',
    title: '', titleSize: 15, titleColor: '#232a35',
    xTitle: 'log2FC_RNA', yTitle: 'log2FC_Protein',
    axisSize: 10, labelSize: 11.5,
    pointSize: 2.8, pointAlpha: 0.55,
    showLegend: true, legendTitle: '', legendSize: 9.5,
    border: '#333333',
    colors: Object.assign({}, COLORS),
    maxPoints: 20000,
    rowCap: 25,
  };

  function toNum(v) {
    if (v == null || v === '') return NaN;
    if (typeof v === 'number') return isFinite(v) ? v : NaN;
    const s = String(v).trim().replace(/,/g, '');
    if (!s || /^(na|nan|null|none|-|\/)$/i.test(s)) return NaN;
    const n = Number(s);
    return isFinite(n) ? n : NaN;
  }

  /* ------------------------------ 解析宽表 ------------------------------ */
  function parseWide(rows, label) {
    const tag = label || '数据';
    if (!rows || rows.length < 3) throw new Error(tag + '：至少需要一行表头和两个物质');
    const head = (rows[0] || []).map((v) => String(v == null ? '' : v).trim());
    /* 去掉尾部空列：Excel 里删了内容但格式还在 */
    let nCol = head.length;
    while (nCol > 0 && head[nCol - 1] === '' && !rows.slice(1, 20).some((r) => r && r[nCol - 1] != null && r[nCol - 1] !== '')) nCol--;
    if (nCol < 7) {
      throw new Error(tag + '：需要「物质名 + 至少 5 个样本 + logFC」共 7 列，当前只有 ' + nCol + ' 列');
    }
    const samples = head.slice(1, nCol - 1);
    if (samples.length < 5) throw new Error(tag + '：样本列只有 ' + samples.length + ' 个，至少要 5 个');

    const names = [];
    const M = [];
    const fc = [];
    let dropped = 0, zeroRows = 0;
    rows.slice(1).forEach((r) => {
      if (!r || r.slice(0, nCol).every((v) => v == null || v === '')) return;
      const nm = String(r[0] == null ? '' : r[0]).trim();
      const vals = [];
      let allZero = true;
      for (let c = 1; c < nCol - 1; c++) {
        const v = toNum(r[c]);
        if (!isFinite(v)) { dropped++; return; }
        if (v !== 0) allZero = false;
        vals.push(v);
      }
      const f = toNum(r[nCol - 1]);
      if (!nm || !isFinite(f)) { dropped++; return; }
      if (allZero) { zeroRows++; return; }
      names.push(nm);
      M.push(vals);
      fc.push(f);
    });
    if (!names.length) throw new Error(tag + '：没有可用的行（样本列必须是数值）');
    return { names, M, fc, samples, n: names.length, dropped, zeroRows, label: tag };
  }

  /* 样本列必须同名同序；只顺序不同时按 A 的顺序重排 B，数量不同直接报错 */
  function alignSamples(a, b) {
    if (a.samples.length !== b.samples.length) {
      throw new Error('两个文件的样本数不同（' + a.samples.length + ' vs ' + b.samples.length
        + '），本图要求样本列的数量一致');
    }
    const idx = a.samples.map((s) => b.samples.indexOf(s));
    const miss = a.samples.filter((s, i) => idx[i] < 0);
    if (miss.length) {
      throw new Error('两个文件的样本名对不上，缺少：' + miss.slice(0, 5).join('、')
        + (miss.length > 5 ? ' 等' : ''));
    }
    if (idx.every((v, i) => v === i)) return b;
    return {
      names: b.names,
      M: b.M.map((row) => idx.map((k) => row[k])),
      fc: b.fc, samples: a.samples, n: b.n, dropped: b.dropped, zeroRows: b.zeroRows, label: b.label,
    };
  }

  /* ------------------------------ 相关 ------------------------------ */
  function zscore(v) {
    const n = v.length;
    let m = 0;
    for (let i = 0; i < n; i++) m += v[i];
    m /= n;
    let s = 0;
    for (let i = 0; i < n; i++) s += (v[i] - m) * (v[i] - m);
    /* 用样本标准差（除以 n−1），这样 sum(z1*z2) = (n−1)·r，
     * 直接除以 n 会把 r 缩小 n 倍（|r| 永远过不了 0.8 的门槛）。 */
    s = Math.sqrt(s / Math.max(1, n - 1));
    const out = new Float64Array(n);
    if (!(s > 0)) return out;   // 常数行：全 0，相关系数自然是 0
    for (let i = 0; i < n; i++) out[i] = (v[i] - m) / s;
    return out;
  }

  function rankRow(v) {
    const n = v.length;
    const idx = Array.from({ length: n }, (_, i) => i);
    idx.sort((i, j) => v[i] - v[j]);
    const out = new Float64Array(n);
    let i = 0;
    while (i < n) {
      let j = i;
      while (j + 1 < n && v[idx[j + 1]] === v[idx[i]]) j++;
      const avg = (i + j) / 2 + 1;
      for (let k = i; k <= j; k++) out[idx[k]] = avg;
      i = j + 1;
    }
    return out;
  }

  function gammaln(x) {
    const c = [76.18009172947146, -86.50532032941677, 24.01409824083091,
      -1.231739572450155, 0.1208650973866179e-2, -0.5395239384953e-5];
    let xx = x, y = x;
    let tmp = xx + 5.5;
    tmp -= (xx + 0.5) * Math.log(tmp);
    let ser = 1.000000000190015;
    for (let j = 0; j < 6; j++) ser += c[j] / ++y;
    return -tmp + Math.log(2.5066282746310005 * ser / xx);
  }

  function betacf(a, b, x) {
    const MAXIT = 300, EPS = 3e-12, FPMIN = 1e-300;
    const qab = a + b, qap = a + 1, qam = a - 1;
    let c = 1, d = 1 - qab * x / qap;
    if (Math.abs(d) < FPMIN) d = FPMIN;
    d = 1 / d;
    let h = d;
    for (let m = 1; m <= MAXIT; m++) {
      const m2 = 2 * m;
      let aa = m * (b - m) * x / ((qam + m2) * (a + m2));
      d = 1 + aa * d; if (Math.abs(d) < FPMIN) d = FPMIN;
      c = 1 + aa / c; if (Math.abs(c) < FPMIN) c = FPMIN;
      d = 1 / d; h *= d * c;
      aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2));
      d = 1 + aa * d; if (Math.abs(d) < FPMIN) d = FPMIN;
      c = 1 + aa / c; if (Math.abs(c) < FPMIN) c = FPMIN;
      d = 1 / d;
      const del = d * c;
      h *= del;
      if (Math.abs(del - 1) < EPS) break;
    }
    return h;
  }

  function tTwoSided(t, df) {
    if (!isFinite(t) || df <= 0) return NaN;
    const at = Math.abs(t);
    if (!(at > 0)) return 1;
    const x = df / (df + at * at);
    const a = df / 2, b = 0.5;
    let v;
    if (x < (a + 1) / (a + b + 2)) {
      v = (Math.exp(gammaln(a + b) - gammaln(a) - gammaln(b) + a * Math.log(x) + b * Math.log(1 - x))
        * betacf(a, b, x)) / a;
    } else {
      v = 1 - (Math.exp(gammaln(a + b) - gammaln(a) - gammaln(b) + a * Math.log(x) + b * Math.log(1 - x))
        * betacf(b, a, 1 - x)) / b;
    }
    return Math.max(0, Math.min(1, v));
  }

  /* 扫全部组合；只有过 |r| 门槛的才算 p（p 用不完全 beta，比 r 贵得多） */
  function scan(a, b, opt) {
    const o = opt || {};
    const method = o.method === 'spearman' ? 'spearman' : 'pearson';
    const rCut = Math.abs(+o.rCut || 0.8);
    const pCut = Math.abs(+o.pCut || 0.05);
    const n = a.samples.length;
    const prep = (d) => d.M.map((row) => {
      const v = Float64Array.from(row);
      return method === 'spearman' ? zscore(rankRow(v)) : zscore(v);
    });
    const Z1 = prep(a), Z2 = prep(b);
    const df = n - 2;
    const out = [];
    for (let i = 0; i < a.n; i++) {
      const z1 = Z1[i];
      for (let j = 0; j < b.n; j++) {
        const z2 = Z2[j];
        let s = 0;
        for (let k = 0; k < n; k++) s += z1[k] * z2[k];
        const r = s / (n - 1);
        if (Math.abs(r) < rCut) continue;
        const rr = Math.max(-0.999999999, Math.min(0.999999999, r));
        const t = rr * Math.sqrt(df / (1 - rr * rr));
        const p = tTwoSided(t, df);
        if (!(p < pCut)) continue;
        out.push({ name1: a.names[i], name2: b.names[j], x: a.fc[i], y: b.fc[j], r, p });
      }
    }
    return out;
  }

  /* ------------------------------ 九象限 ------------------------------ */
  function classify(x, y, t1, t2) {
    const col = x < -t1 ? 0 : (x > t1 ? 2 : 1);
    const row = y > t2 ? 0 : (y < -t2 ? 2 : 1);
    const q = row * 3 + col + 1;
    let key;
    if (q === 5) key = 'none';
    else if (q === 2 || q === 8) key = 'sub2';
    else if (q === 4 || q === 6) key = 'sub1';
    else if (q === 1 || q === 9) key = 'opposite';
    else key = 'homo';
    return { q, key };
  }

  function analyze(pairs, opt) {
    const o = opt || {};
    const t1 = Math.abs(o.t1 == null || o.t1 === '' ? 1 : +o.t1) || 0;
    const t2 = Math.abs(o.t2 == null || o.t2 === '' ? 1 : +o.t2) || 0;
    const byQ = new Array(9).fill(0);
    const counts = { opposite: 0, homo: 0, sub1: 0, sub2: 0, none: 0 };
    let xlo = -t1, xhi = t1, ylo = -t2, yhi = t2;
    const points = pairs.map((p) => {
      const c = classify(p.x, p.y, t1, t2);
      byQ[c.q - 1]++;
      counts[c.key]++;
      xlo = Math.min(xlo, p.x); xhi = Math.max(xhi, p.x);
      ylo = Math.min(ylo, p.y); yhi = Math.max(yhi, p.y);
      return { name1: p.name1, name2: p.name2, x: p.x, y: p.y, r: p.r, p: p.p, q: c.q, key: c.key };
    });
    return {
      points, byQ, counts, t1, t2, xlo, xhi, ylo, yhi, n: points.length,
      n1: o.n1, n2: o.n2, nSamples: o.nSamples, method: o.method, rCut: o.rCut, pCut: o.pCut,
      dropped1: o.dropped1, dropped2: o.dropped2, zero1: o.zero1, zero2: o.zero2,
      totalPairs: o.totalPairs,
    };
  }

  /* ------------------------------ 绘制辅助 ------------------------------ */
  function esc(s) {
    return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }

  function textW(s, size) {
    let w = 0;
    for (const ch of String(s)) {
      if (/[\u4e00-\u9fa5]/.test(ch)) w += size;
      else if (/[iIl1.,:;'|!]/.test(ch)) w += size * 0.3;
      else if (/[mwMW]/.test(ch)) w += size * 0.85;
      else if (/[A-Z]/.test(ch)) w += size * 0.66;
      else w += size * 0.55;
    }
    return w;
  }

  function ticksIn(lo, hi, count) {
    const span = hi - lo;
    if (!(span > 0)) return [lo];
    const raw = span / Math.max(2, count);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const n = raw / mag;
    const step = (n <= 1.5 ? 1 : n <= 3 ? 2 : n <= 7 ? 5 : 10) * mag;
    const start = Math.ceil(lo / step - 1e-9) * step;
    const out = [];
    for (let v = start; v <= hi + step * 1e-6; v += step) out.push(+v.toFixed(10));
    return out.length ? out : [lo];
  }

  function tickDec(ticks) {
    const step = ticks.length > 1 ? Math.abs(ticks[1] - ticks[0]) : 1;
    return Math.max(0, Math.min(3, -Math.floor(Math.log10(step) + 1e-9)));
  }

  /* ------------------------------ 散点图 ------------------------------ */
  function render(res, st0) {
    const st = Object.assign({}, DEFAULT_STYLE, st0 || {});
    const colors = Object.assign({}, COLORS, st.colors || {});
    const W = Math.max(420, Math.round(+st.width || 720));
    const H = Math.max(340, Math.round(+st.height || 560));
    const font = st.font === 'Times' ? 'Times New Roman, SimSun' : (st.font || 'Arial');
    const axisSize = +st.axisSize || 10;
    const labelSize = +st.labelSize || 11.5;
    const out = [];

    const legendW = st.showLegend === false ? 16 : Math.min(160, W * 0.24);
    const mL = 64, mR = legendW, mT = (st.title ? +st.titleSize + 22 : 16), mB = 52;
    const x0 = mL, y0 = mT;
    const pw = Math.max(80, W - mL - mR);
    const ph = Math.max(80, H - mT - mB);

    const px = (res.xhi - res.xlo) * 0.04 || 0.5, py = (res.yhi - res.ylo) * 0.04 || 0.5;
    const xlim = [res.xlo - px, res.xhi + px], ylim = [res.ylo - py, res.yhi + py];
    const sx = (v) => x0 + ((v - xlim[0]) / (xlim[1] - xlim[0])) * pw;
    const sy = (v) => y0 + ph - ((v - ylim[0]) / (ylim[1] - ylim[0])) * ph;

    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#ffffff"/>');
    if (st.title) {
      out.push('<text x="' + (W / 2) + '" y="' + (+st.titleSize + 6) + '" font-size="' + (+st.titleSize || 15)
        + '" text-anchor="middle" font-family="' + font + '" font-weight="600" fill="'
        + esc(st.titleColor || '#232a35') + '">' + esc(st.title) + '</text>');
    }
    out.push('<rect x="' + x0 + '" y="' + y0 + '" width="' + pw + '" height="' + ph
      + '" fill="#ffffff" stroke="' + esc(st.border || '#333333') + '" stroke-width="1"/>');

    /* 四条阈值虚线 */
    [[-res.t1, 'v'], [res.t1, 'v'], [-res.t2, 'h'], [res.t2, 'h']].forEach(([v, dir]) => {
      if (dir === 'v') {
        if (v <= xlim[0] || v >= xlim[1]) return;
        out.push('<line x1="' + sx(v).toFixed(1) + '" y1="' + y0 + '" x2="' + sx(v).toFixed(1) + '" y2="'
          + (y0 + ph) + '" stroke="#7a7a7a" stroke-width="0.9" stroke-dasharray="3.5 3"/>');
      } else {
        if (v <= ylim[0] || v >= ylim[1]) return;
        out.push('<line x1="' + x0 + '" y1="' + sy(v).toFixed(1) + '" x2="' + (x0 + pw) + '" y2="'
          + sy(v).toFixed(1) + '" stroke="#7a7a7a" stroke-width="0.9" stroke-dasharray="3.5 3"/>');
      }
    });

    /* 点：按类别分组；超过上限时按步长抽样（只影响显示，CSV 仍是全量） */
    const rP = Math.max(1.0, +st.pointSize || 2.8);
    const alpha = Math.max(0.05, Math.min(1, st.pointAlpha == null ? 0.55 : +st.pointAlpha));
    const cap = Math.max(1000, +st.maxPoints || 20000);
    const stepK = res.n > cap ? res.n / cap : 1;
    let shown = 0;
    ['opposite', 'homo', 'sub1', 'sub2', 'none'].forEach((key) => {
      const pts = res.points.filter((p) => p.key === key);
      if (!pts.length) return;
      out.push('<g fill="' + esc(colors[key]) + '" fill-opacity="' + alpha + '">');
      for (let i = 0; i < pts.length; i += stepK) {
        const p = pts[Math.floor(i)];
        out.push('<circle cx="' + sx(p.x).toFixed(1) + '" cy="' + sy(p.y).toFixed(1) + '" r="' + rP
          + '"><title>' + esc(p.name1 + ' × ' + p.name2 + '：r=' + p.r.toFixed(3)
          + '，p=' + p.p.toExponential(1)) + '</title></circle>');
        shown++;
      }
      out.push('</g>');
    });

    const xt = ticksIn(xlim[0], xlim[1], 6), yt = ticksIn(ylim[0], ylim[1], 6);
    const xd = tickDec(xt), yd = tickDec(yt);
    xt.forEach((v) => {
      const q = sx(v);
      out.push('<line x1="' + q.toFixed(1) + '" y1="' + (y0 + ph) + '" x2="' + q.toFixed(1) + '" y2="'
        + (y0 + ph + 4) + '" stroke="' + esc(st.border || '#333333') + '"/>');
      out.push('<text x="' + q.toFixed(1) + '" y="' + (y0 + ph + 16) + '" font-size="' + axisSize
        + '" text-anchor="middle" font-family="' + font + '" fill="#333333">' + v.toFixed(xd) + '</text>');
    });
    yt.forEach((v) => {
      const q = sy(v);
      out.push('<line x1="' + (x0 - 4) + '" y1="' + q.toFixed(1) + '" x2="' + x0 + '" y2="' + q.toFixed(1)
        + '" stroke="' + esc(st.border || '#333333') + '"/>');
      out.push('<text x="' + (x0 - 7) + '" y="' + (q + axisSize * 0.35).toFixed(1) + '" font-size="' + axisSize
        + '" text-anchor="end" font-family="' + font + '" fill="#333333">' + v.toFixed(yd) + '</text>');
    });

    if (st.xTitle) {
      out.push('<text x="' + (x0 + pw / 2) + '" y="' + (y0 + ph + 38) + '" font-size="' + (labelSize + 0.5)
        + '" text-anchor="middle" font-family="' + font + '" font-weight="600" fill="#232a35">'
        + esc(st.xTitle) + '</text>');
    }
    if (st.yTitle) {
      out.push('<text transform="translate(' + (axisSize + 14) + ',' + (y0 + ph / 2).toFixed(1)
        + ') rotate(-90)" font-size="' + (labelSize + 0.5) + '" text-anchor="middle" font-family="' + font
        + '" font-weight="600" fill="#232a35">' + esc(st.yTitle) + '</text>');
    }

    /* 图例：五项 + 计数 */
    if (st.showLegend !== false) {
      const ls = +st.legendSize || 9.5;
      const lx = x0 + pw + 14;
      let ly = y0 + (st.legendTitle ? ls + 14 : 12);
      if (st.legendTitle) {
        out.push('<text x="' + lx + '" y="' + (y0 + ls + 2) + '" font-size="' + (ls + 0.5)
          + '" font-family="' + font + '" fill="#333333">' + esc(st.legendTitle) + '</text>');
      }
      CLASSES.forEach((c) => {
        out.push('<circle cx="' + (lx + 4) + '" cy="' + (ly - 3).toFixed(1) + '" r="' + Math.max(2.6, rP + 0.6)
          + '" fill="' + esc(colors[c.id]) + '" fill-opacity="0.9"/>');
        out.push('<text x="' + (lx + 12) + '" y="' + ly.toFixed(1) + '" font-size="' + ls
          + '" font-family="' + font + '" fill="#333333">' + esc(c.label) + '</text>');
        ly += ls + 8;
      });
    }
    void shown;

    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + font + '">' + out.join('') + '</svg>';
  }

  /* ------------------------------ 配对表 ------------------------------ */
  function tableFig(res, st0) {
    const st = Object.assign({}, DEFAULT_STYLE, st0 || {});
    const W = Math.max(520, Math.round(+st.width || 720));
    const fs = 9;
    const rowH = 15.5;
    const cap = Math.max(5, Math.min(200, +st.rowCap || 25));
    const nShow = Math.min(res.n, cap);
    const top = 44;
    const H = Math.round(top + (nShow + 1) * rowH + 42);
    const font = st.font === 'Times' ? 'Times New Roman, SimSun' : (st.font || 'Arial');
    const out = [];

    out.push('<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#ffffff"/>');
    out.push('<text x="' + (W / 2) + '" y="20" font-size="' + (+st.titleSize || 15)
      + '" text-anchor="middle" font-family="' + font + '" font-weight="600" fill="#232a35">'
      + esc(st.title || '相关配对明细') + '</text>');

    const x0 = 14;
    const totalW = W - 28;
    const cols = [x0, x0 + totalW * 0.26, x0 + totalW * 0.46, x0 + totalW * 0.53,
      x0 + totalW * 0.62, x0 + totalW * 0.72, x0 + totalW * 0.82];
    const heads = ['物质 1', '物质 2', 'r', 'p', 'log2FC_1', 'log2FC_2', '象限'];
    out.push('<rect x="' + x0 + '" y="' + top + '" width="' + totalW + '" height="' + rowH + '" fill="#f2f5fa"/>');
    heads.forEach((h, i) => {
      const anchor = i < 2 ? 'start' : 'end';
      out.push('<text x="' + (i < 2 ? cols[i] + 3 : cols[i]) + '" y="' + (top + rowH - 4) + '" font-size="' + fs
        + '" font-family="' + font + '" font-weight="600" fill="#3a4252" text-anchor="' + anchor + '">'
        + esc(h) + '</text>');
    });

    res.points.slice(0, nShow).forEach((p, r) => {
      const y = top + (r + 1) * rowH;
      if (r % 2 === 1) {
        out.push('<rect x="' + x0 + '" y="' + y + '" width="' + totalW + '" height="' + rowH + '" fill="#fafbfd"/>');
      }
      out.push('<text x="' + (cols[0] + 3) + '" y="' + (y + rowH - 4) + '" font-size="' + fs
        + '" font-family="' + font + '" fill="#2b3242">' + esc(p.name1) + '</text>');
      out.push('<text x="' + (cols[1] + 3) + '" y="' + (y + rowH - 4) + '" font-size="' + fs
        + '" font-family="' + font + '" fill="#2b3242">' + esc(p.name2) + '</text>');
      out.push('<text x="' + cols[2] + '" y="' + (y + rowH - 4) + '" font-size="' + fs
        + '" font-family="' + font + '" fill="#4b5567" text-anchor="end">' + p.r.toFixed(3) + '</text>');
      out.push('<text x="' + cols[3] + '" y="' + (y + rowH - 4) + '" font-size="' + (fs - 0.5)
        + '" font-family="' + font + '" fill="#6b7484" text-anchor="end">' + p.p.toExponential(1) + '</text>');
      out.push('<text x="' + cols[4] + '" y="' + (y + rowH - 4) + '" font-size="' + fs
        + '" font-family="' + font + '" fill="#4b5567" text-anchor="end">' + p.x.toFixed(2) + '</text>');
      out.push('<text x="' + cols[5] + '" y="' + (y + rowH - 4) + '" font-size="' + fs
        + '" font-family="' + font + '" fill="#4b5567" text-anchor="end">' + p.y.toFixed(2) + '</text>');
      out.push('<circle cx="' + (cols[6] - 22) + '" cy="' + (y + rowH - 7) + '" r="3" fill="'
        + esc((st.colors || COLORS)[p.key]) + '"/>');
      out.push('<text x="' + cols[6] + '" y="' + (y + rowH - 4) + '" font-size="' + fs
        + '" font-family="' + font + '" fill="#2b3242" text-anchor="end">Q' + p.q + '</text>');
    });

    const endY = top + (nShow + 1) * rowH;
    out.push('<line x1="' + x0 + '" y1="' + endY + '" x2="' + (x0 + totalW) + '" y2="' + endY + '" stroke="#c9d0dd"/>');
    out.push('<text x="' + x0 + '" y="' + (endY + 16) + '" font-size="9" font-family="' + font
      + '" fill="#8b94a5">共 ' + res.n + ' 对（' + res.method + '，|r| ≥ ' + res.rCut + '，p &lt; ' + res.pCut
      + '），表中显示前 ' + nShow + ' 对；完整清单用「导出配对表」。</text>');
    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '" font-family="' + font + '">' + out.join('') + '</svg>';
  }

  function toCsv(res) {
    const lines = ['substance1,substance2,r,p,log2FC_1,log2FC_2,quadrant'];
    res.points.forEach((p) => {
      lines.push(['"' + String(p.name1).replace(/"/g, '""') + '"',
        '"' + String(p.name2).replace(/"/g, '""') + '"',
        p.r.toFixed(6), p.p.toExponential(4), p.x.toFixed(6), p.y.toFixed(6), p.q].join(','));
    });
    return lines.join('\n') + '\n';
  }

  root.CQ = {
    CLASSES, COLORS, DEFAULT_STYLE,
    parseWide, alignSamples, scan, classify, analyze, render, tableFig, toCsv,
    zscore, rankRow, tTwoSided, textW, ticksIn,
  };
}(typeof window !== 'undefined' ? window : globalThis));
