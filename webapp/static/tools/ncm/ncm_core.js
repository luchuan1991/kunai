/* Sloan 中性群落模型（NCM）内核
 *
 * 口径（页面「说明」原样复述）
 * --------------------------
 * 每个 OTU 两个统计量：
 *   p_i   = 该 OTU 在全部样本中的平均相对丰度（Σcount / Σ总count）
 *   f_i   = 检出频率（出现该 OTU 的样本数 / 样本数）
 * 中性模型预测（Sloan 2006；Burns 2016 的写法）：
 *   f̂(p) = 1 − I_{1/N}( N·m·p , N·m·(1−p) )
 *   即局部群落里该 OTU 的相对丰度超过 1/N（可被检出）的概率，
 *   局部丰度服从 Beta(Nmp, Nm(1−p))。
 * N = 每样本总 reads 的均值（局部群落规模），m = 迁移率，Nm 一起报告。
 * m 用一维搜索（log10 m 上的黄金分割）最小化 Σ(f_i − f̂_i)²。
 * R² = 1 − SSE/SST（SST 用 f 的均值），只统计 p>0 的 OTU。
 * 95% 置信带：对 OTU 做 B 次 bootstrap（默认 1000），每次重拟合 m，
 * 取 m 的 2.5% / 97.5% 分位，再代回 f̂。
 *   —— f̂ 对 m 单调，所以「m 的分位」等价于「f̂ 的分位」，不必逐点重算 1000 条曲线。
 * 分类：f_i 高于上界 → 绿色（高于中性预测）；低于下界 → 棕色；其余黑色。
 */
(function (root) {
  'use strict';

  const COLORS = {
    neutral: '#000000', above: '#29a6a6', below: '#b75555', line: '#0000ff', band: '#0000ff',
  };

  /* ---------------- 小工具 ---------------- */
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
      else w += size * 0.32;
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
    const ang = o.rotate ? ' transform="rotate(' + o.rotate + ' ' + (+x).toFixed(1) + ' ' + (+y).toFixed(1) + ')"' : '';
    return '<text x="' + (+x).toFixed(1) + '" y="' + (+y).toFixed(1) + '"'
      + ' font-family="' + esc(fam(o.font)) + '" font-size="' + (o.size || 10) + '"'
      + ' fill="' + (o.fill || '#26303f') + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + ang + '>' + esc(s) + '</text>';
  }
  function mulberry32(a) {
    return function () {
      a |= 0; a = (a + 0x6D2B79F5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  /* ---------------- 特殊函数 ---------------- */
  const LANCZOS = [
    0.99999999999980993, 676.5203681218851, -1259.1392167224028, 771.32342877765313,
    -176.61502916214059, 12.507343278686905, -0.13857109526572012,
    9.9843695780195716e-6, 1.5056327351493116e-7,
  ];
  function lgamma(x) {
    if (x < 0.5) return Math.log(Math.PI / Math.sin(Math.PI * x)) - lgamma(1 - x);
    x -= 1;
    let a = LANCZOS[0];
    const t = x + 7.5;
    for (let i = 1; i < 9; i++) a += LANCZOS[i] / (x + i);
    return 0.5 * Math.log(2 * Math.PI) + (x + 0.5) * Math.log(t) - t + Math.log(a);
  }
  /* 正则化不完全 Beta：I_x(a,b)，连分式（Lentz） */
  function betacf(a, b, x) {
    const TINY = 1e-300;
    const qab = a + b, qap = a + 1, qam = a - 1;
    let c = 1, d = 1 - qab * x / qap;
    if (Math.abs(d) < TINY) d = TINY;
    d = 1 / d;
    let h = d;
    for (let m = 1; m <= 200; m++) {
      const m2 = 2 * m;
      let aa = m * (b - m) * x / ((qam + m2) * (a + m2));
      d = 1 + aa * d; if (Math.abs(d) < TINY) d = TINY;
      c = 1 + aa / c; if (Math.abs(c) < TINY) c = TINY;
      d = 1 / d; h *= d * c;
      aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2));
      d = 1 + aa * d; if (Math.abs(d) < TINY) d = TINY;
      c = 1 + aa / c; if (Math.abs(c) < TINY) c = TINY;
      d = 1 / d;
      const del = d * c;
      h *= del;
      if (Math.abs(del - 1) < 1e-12) break;
    }
    return h;
  }
  function ibeta(a, b, x) {
    if (!(x > 0)) return 0;
    if (x >= 1) return 1;
    if (a <= 0 || b <= 0) return 0;
    const lbt = lgamma(a + b) - lgamma(a) - lgamma(b) + a * Math.log(x) + b * Math.log1p(-x);
    if (x < (a + 1) / (a + b + 2)) return Math.exp(lbt) * betacf(a, b, x) / a;
    return 1 - Math.exp(lbt) * betacf(b, a, 1 - x) / b;
  }
  /* 中性模型预测的检出频率 */
  function pred(p, N, m) {
    const a = N * m * p;
    const b = N * m * (1 - p);
    if (!(a > 0) || !(b > 0)) return 0;
    return 1 - ibeta(a, b, 1 / N);
  }

  /* 不完全 Beta 的反函数：qbeta(q, a, b)，二分（对 x 单调） */
  function qbeta(q, a, b) {
    if (!(a > 0) || !(b > 0)) return NaN;
    if (q <= 0) return 0;
    if (q >= 1) return 1;
    let lo = 0, hi = 1;
    for (let i = 0; i < 60; i++) {
      const mid = (lo + hi) / 2;
      if (ibeta(a, b, mid) < q) lo = mid; else hi = mid;
    }
    return (lo + hi) / 2;
  }
  /* Clopper–Pearson 二项区间（把 f̂ 当概率，n = 样本数；x = n·f̂ 连续化）
   * 与 R 的 binom.test 在 f̂ 为整数比时逐位一致：16/16 → 下界 0.794，0/16 → 上界 0.206 */
  function cpBand(f, n) {
    if (!(f > 0)) return { lo: 0, hi: f >= 1 ? 1 : 1 - Math.pow(0.025, 1 / n) };
    if (f >= 1) return { lo: Math.pow(0.025, 1 / n), hi: 1 };
    const x = n * f;
    const lo = qbeta(0.025, x, n - x + 1);
    const hi = qbeta(0.975, x + 1, n - x);
    return { lo: isFinite(lo) ? lo : 0, hi: isFinite(hi) ? hi : 1 };
  }

  /* ---------------- 解析 ---------------- */
  function parseAbundance(rows) {
    const t = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (!t.length) throw new Error('丰度表是空的');
    const head = t[0].map((c) => String(c == null ? '' : c).trim());
    const samples = head.slice(1).filter((s) => s !== '');
    if (samples.length < 2) throw new Error('丰度表至少要有 2 个样本列（首行是样本名）');
    const dup = samples.filter((s, i) => samples.indexOf(s) !== i);
    if (dup.length) throw new Error('样本名重复：' + dup.slice(0, 5).join('、'));

    const cols = [];
    const dropped = [];
    for (let j = 0; j < samples.length; j++) {
      let num = 0, tot = 0;
      for (let r = 1; r < t.length; r++) {
        const v = String(t[r][j + 1] == null ? '' : t[r][j + 1]).trim();
        if (v === '') continue;
        tot++;
        if (isFinite(parseFloat(v))) num++;
      }
      if (tot && num / tot >= 0.8) cols.push(j);
      else dropped.push(samples[j]);
    }
    if (!cols.length) throw new Error('表里没有数值列——请确认首行是样本名、首列是 OTU 名');

    const ids = [], mat = [];
    for (let r = 1; r < t.length; r++) {
      const row = t[r];
      const name = String(row[0] == null ? '' : row[0]).trim();
      if (!name) continue;
      const line = [];
      for (const j of cols) {
        const raw = String(row[j + 1] == null ? '' : row[j + 1]).trim();
        const v = parseFloat(raw);
        if (!isFinite(v)) { line.push(0); continue; }
        if (v < 0) throw new Error('「' + name + '」在第 ' + (r + 1) + ' 行是负数（' + raw + '）');
        line.push(v);
      }
      ids.push(name); mat.push(line);
    }
    if (!ids.length) throw new Error('丰度表只有表头，没有 OTU 行');
    const dupO = ids.filter((s, i) => ids.indexOf(s) !== i);
    if (dupO.length) throw new Error('OTU 名重复：' + dupO.slice(0, 5).join('、'));
    return { ids: ids, samples: cols.map((j) => samples[j]), mat: mat, dropped: dropped };
  }

  /* ---------------- 拟合 ---------------- */
  /* 目标：Σ w (f − f̂(p; m))²，黄金分割搜索 log10 m */
  function fitM(ps, fs, ws, N, iters) {
    const n = ps.length;
    const sse = (logm) => {
      const m = Math.pow(10, logm);
      let s = 0;
      for (let i = 0; i < n; i++) {
        if (!ws[i]) continue;
        const d = fs[i] - pred(ps[i], N, m);
        s += ws[i] * d * d;
      }
      return s;
    };
    const LO = -7, HI = 0.0;
    const gr = (Math.sqrt(5) - 1) / 2;
    let a = LO, b = HI;
    let c = b - gr * (b - a), d = a + gr * (b - a);
    let fc = sse(c), fd = sse(d);
    for (let i = 0; i < (iters || 60); i++) {
      if (fc < fd) { b = d; d = c; fd = fc; c = b - gr * (b - a); fc = sse(c); }
      else { a = c; c = d; fc = fd; d = a + gr * (b - a); fd = sse(d); }
    }
    return Math.pow(10, (a + b) / 2);
  }

  function compute(table, opt) {
    opt = opt || {};
    const B = Math.max(0, Math.min(2000, opt.B == null ? 1000 : opt.B));
    const nS = table.samples.length;
    const nF = table.ids.length;

    /* 每样本总 reads；总 reads 为 0 的样本直接剔除 */
    const depth = [], keepS = [];
    for (let s = 0; s < nS; s++) {
      let tot = 0;
      for (let f = 0; f < nF; f++) tot += table.mat[f][s];
      if (tot > 0) { depth.push(tot); keepS.push(s); }
    }
    if (keepS.length < 2) throw new Error('至少要有 2 个总 reads > 0 的样本');
    const n = keepS.length;
    let totalAll = 0;
    for (const v of depth) totalAll += v;
    const N = totalAll / n;

    /* 每个 OTU：平均相对丰度、检出频率 */
    const ids = [], ps = [], fs = [];
    let zero = 0;
    for (let f = 0; f < nF; f++) {
      let sum = 0, occ = 0;
      for (const s of keepS) {
        const v = table.mat[f][s];
        sum += v;
        if (v > 0) occ++;
      }
      if (!(sum > 0)) { zero++; continue; }
      ids.push(table.ids[f]);
      ps.push(sum / totalAll);
      fs.push(occ / n);
    }
    if (ids.length < 3) throw new Error('有效 OTU 只有 ' + ids.length + ' 个（全为 0 的 ' + zero + ' 个被剔除），无法拟合');

    const m = fitM(ps, fs, new Array(ps.length).fill(1), N, 80);
    let sse = 0, sf = 0;
    const fitv = new Array(ps.length);
    for (let i = 0; i < ps.length; i++) {
      fitv[i] = pred(ps[i], N, m);
      const d = fs[i] - fitv[i];
      sse += d * d;
      sf += fs[i];
    }
    const fbar = sf / ps.length;
    let sst = 0;
    for (let i = 0; i < ps.length; i++) sst += (fs[i] - fbar) * (fs[i] - fbar);
    const r2 = sst > 0 ? 1 - sse / sst : 0;

    /* bootstrap：分箱后重采样 OTU，重拟合 m，取 m 的 2.5/97.5 分位 */
    let mLo = m, mHi = m, Bdone = 0, bootNote = '';
    if (B > 0) {
      const order = ps.map((_, i) => i).sort((a, b) => ps[a] - ps[b]);
      const K = Math.max(4, Math.min(120, Math.round(Math.sqrt(ps.length) * 2), ps.length));
      const bins = [];
      const per = ps.length / K;
      for (let k = 0; k < K; k++) {
        const i0 = Math.floor(k * per), i1 = Math.max(i0 + 1, Math.floor((k + 1) * per));
        bins.push(order.slice(i0, i1));
      }
      const binP = bins.map((idx) => Math.sqrt(idx.reduce((a, i) => a + ps[i], 0) / idx.length
        * Math.exp(idx.reduce((a, i) => a + Math.log(ps[i]), 0) / idx.length)));
      const binOf = new Int32Array(ps.length);
      bins.forEach((idx, k) => idx.forEach((i) => { binOf[i] = k; }));
      const rnd = mulberry32(20261124);
      const ms = [];
      const cnt = new Float64Array(K), fsum = new Float64Array(K);
      for (let b = 0; b < B; b++) {
        cnt.fill(0); fsum.fill(0);
        for (let t = 0; t < ps.length; t++) {
          const i = Math.floor(rnd() * ps.length);
          cnt[binOf[i]]++; fsum[binOf[i]] += fs[i];
        }
        const bp = [], bf = [], bw = [];
        for (let k = 0; k < K; k++) {
          if (cnt[k] < 1) continue;
          bp.push(binP[k]); bf.push(fsum[k] / cnt[k]); bw.push(cnt[k]);
        }
        if (bp.length < 2) continue;
        ms.push(fitM(bp, bf, bw, N, 30));
        Bdone++;
      }
      if (ms.length >= 20) {
        ms.sort((a, b) => a - b);
        mLo = ms[Math.floor(0.025 * ms.length)];
        mHi = ms[Math.min(ms.length - 1, Math.ceil(0.975 * ms.length) - 1)];
      } else {
        bootNote = 'OTU 太少（' + ps.length + ' 个），bootstrap 跳过';
        Bdone = ms.length;
      }
    }

    const points = [];
    let nAbove = 0, nBelow = 0, nNeutral = 0;
    for (let i = 0; i < ps.length; i++) {
      const bd = cpBand(fitv[i], n);
      let cls = 'neutral';
      if (fs[i] > bd.hi + 1e-9) { cls = 'above'; nAbove++; }
      else if (fs[i] < bd.lo - 1e-9) { cls = 'below'; nBelow++; }
      else nNeutral++;
      points.push({
        id: ids[i], p: ps[i], logp: Math.log10(ps[i]), f: fs[i], fit: fitv[i],
        lo: bd.lo, hi: bd.hi, cls: cls,
      });
    }

    points.sort((a, b) => a.logp - b.logp);
    return {
      points: points, n: n, nOTU: ps.length, nAll: nF, zero: zero,
      droppedSamples: table.samples.filter((__, i) => keepS.indexOf(i) < 0),
      N: N, m: m, Nm: N * m, r2: r2, sse: sse, B: Bdone,
      mLo: mLo, mHi: mHi, NmLo: N * mLo, NmHi: N * mHi,
      nAbove: nAbove, nBelow: nBelow, nNeutral: nNeutral, bootNote: bootNote,
      droppedCols: table.dropped || [],
    };
  }

  /* ---------------- 出图 ---------------- */
  function niceStep(span, target) {
    if (!(span > 0)) return 1;
    const raw = span / Math.max(1, target);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const f = raw / mag;
    return mag * (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10);
  }
  function tickLabel(v, step) {
    if (!isFinite(v)) return '';
    let dec = Math.max(0, -Math.floor(Math.log10(step) + 1e-9));
    while (dec < 6 && Math.abs(+(step * Math.pow(10, dec)).toFixed(6) - Math.round(step * Math.pow(10, dec))) > 1e-9) dec++;
    return (Math.abs(v) < step * 1e-9 ? 0 : v).toFixed(dec);
  }
  function axisScale(min, max, target) {
    let lo = min, hi = max;
    if (!(hi > lo)) { lo -= 0.5; hi += 0.5; }
    const pad = (hi - lo) * 0.05;
    lo -= pad; hi += pad;
    const step = niceStep(hi - lo, target);
    const ticks = [];
    for (let v = Math.ceil(lo / step - 1e-9) * step; v <= hi + 1e-9; v += step) ticks.push(+v.toFixed(10));
    /* 轴端点不强行取整到刻度：数据到哪儿画到哪儿，刻度只取范围内的整数倍 */
    return { lo: lo, hi: hi, step: step, ticks: ticks };
  }

  function curvePath(xs, lo, hi, pts, fn) {
    let d = '';
    for (let i = 0; i < pts.length; i++) {
      const x = xs(pts[i]);
      const y = fn(pts[i]);
      d += (i ? 'L' : 'M') + x.toFixed(2) + ' ' + y.toFixed(2);
    }
    return d;
  }

  function fig(res, st) {
    st = st || {};
    const W = Math.max(360, +st.width || 640);
    const H = Math.max(320, +st.height || 520);
    const font = st.font || 'Arial';
    const titleSize = +st.titleSize || 13;
    const axisSize = +st.axisSize || 9;
    const axisTitleSize = +st.axisTitleSize || 9;
    const ptR = +st.pointR || 2.2;
    const lineW = +st.lineW || 1.6;
    const title = st.title == null ? '' : st.title;
    const showBand = st.showBand !== false;
    const showStats = st.showStats !== false;
    const statSize = +st.statSize || 8.5;
    const c = Object.assign({}, COLORS, st.colors || {});

    const ml = 72, mr = 26, mt = (title ? 46 : 24), mb = 58;
    const L = ml, R = W - mr, Tp = mt, B = H - mb;
    if (R - L < 80 || B - Tp < 80) throw new Error('画布太小：宽高至少 360 × 320');

    const xs = axisScale(res.points[0].logp, res.points[res.points.length - 1].logp, 6);
    const ys = { lo: 0, hi: 1, step: 0.2, ticks: [0, 0.2, 0.4, 0.6, 0.8, 1] };
    const X = (v) => L + (v - xs.lo) / (xs.hi - xs.lo) * (R - L);
    const Y = (v) => B - (v - ys.lo) / (ys.hi - ys.lo) * (B - Tp);

    const out = [];
    out.push('<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H + '" viewBox="0 0 ' + W + ' ' + H
      + '" font-family="' + esc(fam(font)) + '">');
    out.push('<rect width="' + W + '" height="' + H + '" fill="#ffffff"/>');

    const frame = st.frameColor || '#333b47';
    if (st.grid) {
      xs.ticks.forEach((v) => out.push('<line x1="' + X(v).toFixed(1) + '" y1="' + Tp + '" x2="' + X(v).toFixed(1)
        + '" y2="' + B + '" stroke="#eceff5" stroke-width="1"/>'));
      ys.ticks.forEach((v) => out.push('<line x1="' + L + '" y1="' + Y(v).toFixed(1) + '" x2="' + R + '" y2="'
        + Y(v).toFixed(1) + '" stroke="#eceff5" stroke-width="1"/>'));
    }

    /* 坐标轴 */
    xs.ticks.forEach((v) => {
      out.push('<line x1="' + X(v).toFixed(1) + '" y1="' + B + '" x2="' + X(v).toFixed(1) + '" y2="' + (B + 4)
        + '" stroke="' + esc(frame) + '" stroke-width="0.9"/>');
      out.push(T(X(v), B + 16, tickLabel(v, xs.step), { size: axisSize, anchor: 'middle', font: font }));
    });
    ys.ticks.forEach((v) => {
      out.push('<line x1="' + (L - 4) + '" y1="' + Y(v).toFixed(1) + '" x2="' + L + '" y2="' + Y(v).toFixed(1)
        + '" stroke="' + esc(frame) + '" stroke-width="0.9"/>');
      out.push(T(L - 7, Y(v) + 3, tickLabel(v, ys.step).replace(/\.0+$/, ''), { size: axisSize, anchor: 'end', font: font }));
    });
    out.push('<rect x="' + L + '" y="' + Tp + '" width="' + (R - L) + '" height="' + (B - Tp)
      + '" fill="none" stroke="' + esc(frame) + '" stroke-width="1"/>');

    const xlab = st.xlab != null && st.xlab !== '' ? st.xlab : 'Mean Relative Abundance (log10)';
    const ylab = st.ylab != null && st.ylab !== '' ? st.ylab : 'Frequency of Occurrence';
    out.push(T((L + R) / 2, B + 42, xlab, { size: axisTitleSize, anchor: 'middle', font: font, fill: '#1c2230' }));
    out.push(T(20, (Tp + B) / 2, ylab, {
      size: axisTitleSize, anchor: 'middle', font: font, fill: '#1c2230', rotate: -90,
    }));
    if (title) {
      out.push(T((L + R) / 2, mt - 18, title, {
        size: titleSize, anchor: 'middle', font: font, fill: st.titleColor || '#1c2230',
        weight: st.titleBold ? '700' : '',
      }));
    }

    /* 平滑曲线：在 log10 p 上按像素采样 */
    const nCurve = Math.max(120, Math.round((R - L) / 1.2));
    const curve = [];
    for (let i = 0; i <= nCurve; i++) curve.push(xs.lo + (xs.hi - xs.lo) * i / nCurve);

    /* 95% 置信带：中性预测的二项精确区间（Clopper–Pearson，n = 样本数），上下各一条虚线 */
    if (showBand) {
      const dash = ' stroke-dasharray="5 4"';
      const bw = (lineW * 0.85).toFixed(2);
      const bandY = (which) => (v) => {
        const bd = cpBand(pred(Math.pow(10, v), res.N, res.m), res.n);
        return Y(which === 'lo' ? bd.lo : bd.hi);
      };
      out.push('<path d="' + curvePath(X, 0, 0, curve, bandY('lo'))
        + '" fill="none" stroke="' + esc(c.band) + '" stroke-width="' + bw + '"' + dash + '/>');
      out.push('<path d="' + curvePath(X, 0, 0, curve, bandY('hi'))
        + '" fill="none" stroke="' + esc(c.band) + '" stroke-width="' + bw + '"' + dash + '/>');
    }
    /* 拟合曲线 */
    out.push('<path d="' + curvePath(X, 0, 0, curve, (v) => Y(pred(Math.pow(10, v), res.N, res.m)))
      + '" fill="none" stroke="' + esc(c.line) + '" stroke-width="' + lineW.toFixed(2) + '" stroke-linejoin="round"/>');

    /* 散点：先画中性，再画偏离的，避免被压在下面 */
    const order = ['neutral', 'above', 'below'];
    order.forEach((cls) => {
      res.points.forEach((pt) => {
        if (pt.cls !== cls) return;
        const cx = X(pt.logp), cy = Y(pt.f);
        out.push('<g><title>' + esc(pt.id + ' · 平均相对丰度 ' + pt.p.toExponential(2)
          + ' · 检出频率 ' + pt.f.toFixed(3) + ' · 预测 ' + pt.fit.toFixed(3)) + '</title>'
          + '<circle cx="' + cx.toFixed(2) + '" cy="' + cy.toFixed(2) + '" r="' + ptR.toFixed(2)
          + '" fill="' + esc(c[cls]) + '"/></g>');
      });
    });

    /* 左上角标注：Rsqr / Nm */
    if (showStats) {
      const ty = Tp + 28;
      out.push(T(L + 12, ty, 'Rsqr= ' + res.r2.toFixed(3),
        { size: statSize, font: font, fill: '#1c2230', weight: '600' }));
      out.push(T(L + 12, ty + statSize + 6, 'Nm= ' + Math.round(res.Nm),
        { size: statSize, font: font, fill: '#1c2230', weight: '600' }));
    }

    /* 图例（默认关，与原图一致） */
    if (st.legend) {
      const ls = +st.legendSize || 8;
      const rows = [
        { t: '中性预测以内', k: 'neutral' }, { t: '高于预测', k: 'above' }, { t: '低于预测', k: 'below' },
      ];
      const boxW = Math.max.apply(null, rows.map((r) => textW(r.t, ls))) + 26;
      const rowH = Math.max(12, ls + 4.5);
      const boxH = rows.length * rowH + 8;
      const bx = R - 8 - boxW, by = B - 8 - boxH;
      out.push('<rect x="' + bx.toFixed(1) + '" y="' + by.toFixed(1) + '" width="' + boxW.toFixed(1)
        + '" height="' + boxH.toFixed(1) + '" fill="#ffffff" fill-opacity="0.94" stroke="' + esc(frame)
        + '" stroke-width="0.9"/>');
      rows.forEach((r, i) => {
        const cy = by + 4 + rowH * (i + 0.5);
        out.push('<circle cx="' + (bx + 9).toFixed(1) + '" cy="' + cy.toFixed(1) + '" r="' + Math.max(2, ptR)
          + '" fill="' + esc(c[r.k]) + '"/>');
        out.push(T(bx + 17, cy + ls * 0.36, r.t, { size: ls, fill: '#26303f', font: font }));
      });
    }

    out.push('</svg>');
    return out.join('');
  }

  function csvCell(v) {
    const s = v == null ? '' : String(v);
    return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
  }
  function csvOf(res) {
    const rows = [['OTU', '平均相对丰度', 'log10丰度', '检出频率', '中性预测', '95%CI下限', '95%CI上限', '归属']];
    res.points.forEach((p) => {
      rows.push([p.id, p.p.toExponential(6), p.logp.toFixed(4), p.f.toFixed(4), p.fit.toFixed(4),
        p.lo.toFixed(4), p.hi.toFixed(4),
        p.cls === 'above' ? '高于预测' : p.cls === 'below' ? '低于预测' : '中性以内']);
    });
    rows.push([]);
    rows.push(['N（每样本平均总reads）', res.N.toFixed(2)]);
    rows.push(['m（迁移率）', res.m.toFixed(6)]);
    rows.push(['Nm', res.Nm.toFixed(2)]);
    rows.push(['m 95%CI', res.mLo.toFixed(6) + ' ~ ' + res.mHi.toFixed(6)]);
    rows.push(['R2', res.r2.toFixed(4)]);
    rows.push(['bootstrap 次数', res.B]);
    rows.push(['OTU 数（参与拟合）', res.nOTU]);
    rows.push(['高于预测 / 中性以内 / 低于预测', res.nAbove + ' / ' + res.nNeutral + ' / ' + res.nBelow]);
    return '\ufeff' + rows.map((r) => r.map(csvCell).join(',')).join('\n');
  }

  root.NCM = {
    COLORS: COLORS, parseAbundance: parseAbundance, compute: compute, fig: fig,
    csvOf: csvOf, pred: pred, ibeta: ibeta,
  };
})(typeof window !== 'undefined' ? window : this);
