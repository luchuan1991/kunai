/* 质心 PCoA + PERMANOVA
 *
 * 输入：ASV/OTU × 样本丰度表 + 样本分组表
 * 输出：样本在 PCoA1/PCoA2 上的散点、每组的质心与「质心→样本」连线、
 *       置信椭圆、PERMANOVA 的 R² 与置换 p
 *
 * 口径：
 *   距离   bray / manhattan / euclidean / canberra / clark（复用 BT.dist，与 β 多样性那几张卡同源）
 *   PCoA   对 −0.5·D² 做双中心化，再对 B 做特征分解（经典 MDS）；轴解释率 = λ / 正特征值之和
 *   椭圆   半轴 = r·√λ，r = √(p(n−1)/(n−p)·F_{level}(p, n−p))（Hotelling T² 的 p 维数据椭圆）
 *          —— 注意这不是「均值的置信区间」，后者还要再除以 √n，会小得多
 *   PERMANOVA  Anderson 2001（adonis）：SS_total = Σd²/N，SS_within = Σ_g Σ_{i<j∈g} d²/n_g，
 *          R² = SS_among/SS_total，F = (SS_among/(a−1))/(SS_within/(N−a))，p 由标签置换得到
 */
(function (root) {
  'use strict';

  const METRICS = [
    { id: 'manhattan', label: 'manhattan', note: '绝对差之和（L1），吃原始丰度，受测序深度影响' },
    { id: 'euclidean', label: 'euclidean', note: '直线距离（L2），同样吃原始丰度' },
    { id: 'canberra', label: 'canberra', note: '逐项相对差之和，稀疏数据里对小差异敏感' },
    { id: 'clark', label: 'clark', note: '逐项相对差的平方和开方，弱化高丰度物种' },
    { id: 'bray', label: 'bray', note: 'Bray-Curtis，0–1，最常用；对总量不敏感' },
  ];
  const PALETTE = ['#f5a623', '#7b3fa0', '#2e86c1', '#27ae60', '#e74c3c', '#16a085', '#8e44ad', '#d35400'];

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function cjk(ch) { return /[\u3400-\u9FFF]/.test(ch); }
  /* 粗略的 Arial 字宽：大写 0.68em、小写 0.52、数字 0.56、空格与标点 0.3。
   * 原来一律按 0.57 算，拼 "PERMANOVA " 这种全大写串会少算两成，
   * 紧跟着排的 R² 就压在 A 上了（实测踩过）。 */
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
    const ang = o.rotate ? ' transform="rotate(' + o.rotate + ' ' + (+x).toFixed(1) + ' ' + (+y).toFixed(1) + ')"' : '';
    return '<text x="' + (+x).toFixed(1) + '" y="' + (+y).toFixed(1) + '"'
      + ' font-family="' + esc(fam(o.font)) + '" font-size="' + (o.size || 10) + '"'
      + ' fill="' + (o.fill || '#26303f') + '"'
      + (o.weight ? ' font-weight="' + o.weight + '"' : '')
      + (o.style ? ' font-style="' + o.style + '"' : '')
      + (o.anchor ? ' text-anchor="' + o.anchor + '"' : '')
      + ang + '>' + esc(s) + '</text>';
  }

  /* ---------------- 分布函数（F 分位数要用） ---------------- */
  const LG = [76.18009172947146, -86.50532032941677, 24.01409824083091,
    -1.231739572450155, 0.1208650973866179e-2, -0.5395239384953e-5];
  function lgamma(z) {
    let y = z, tmp = z + 5.5;
    tmp -= (z + 0.5) * Math.log(tmp);
    let ser = 1.000000000190015;
    for (let j = 0; j < 6; j++) ser += LG[j] / ++y;
    return -tmp + Math.log(2.5066282746310005 * ser / z);
  }
  function betacf(a, b, x) {
    const MAXIT = 200, EPS = 3e-12, FPMIN = 1e-300;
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
  function betai(a, b, x) {
    if (x <= 0) return 0;
    if (x >= 1) return 1;
    const bt = Math.exp(lgamma(a + b) - lgamma(a) - lgamma(b) + a * Math.log(x) + b * Math.log(1 - x));
    return x < (a + 1) / (a + b + 2) ? bt * betacf(a, b, x) / a : 1 - bt * betacf(b, a, 1 - x) / b;
  }
  /* F 的上尾：P(F > f) = I_{d2/(d2+d1 f)}(d2/2, d1/2) */
  function fSf(f, d1, d2) {
    if (!(f > 0)) return 1;
    return betai(d2 / 2, d1 / 2, d2 / (d2 + d1 * f));
  }
  /* F 分位数：在 [0, 1e6] 上二分（CDF 单调） */
  function fQuant(p, d1, d2) {
    let lo = 0, hi = 1e6;
    for (let i = 0; i < 200; i++) {
      const mid = (lo + hi) / 2;
      if (1 - fSf(mid, d1, d2) < p) lo = mid; else hi = mid;
    }
    return (lo + hi) / 2;
  }

  /* ---------------- Jacobi 特征分解（对称阵） ---------------- */
  function jacobi(Ain) {
    const n = Ain.length;
    const A = Ain.map((r) => r.slice());
    const V = A.map((r, i) => r.map((__, j) => (i === j ? 1 : 0)));
    for (let sweep = 0; sweep < 80; sweep++) {
      let off = 0;
      for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) off += A[i][j] * A[i][j];
      if (off < 1e-22) break;
      for (let p = 0; p < n - 1; p++) {
        for (let q = p + 1; q < n; q++) {
          if (Math.abs(A[p][q]) < 1e-18) continue;
          const theta = (A[q][q] - A[p][p]) / (2 * A[p][q]);
          const t = (theta >= 0 ? 1 : -1) / (Math.abs(theta) + Math.sqrt(theta * theta + 1));
          const c = 1 / Math.sqrt(t * t + 1), s = t * c;
          for (let k = 0; k < n; k++) {
            const kp = A[k][p], kq = A[k][q];
            A[k][p] = c * kp - s * kq; A[k][q] = s * kp + c * kq;
          }
          for (let k = 0; k < n; k++) {
            const pk = A[p][k], qk = A[q][k];
            A[p][k] = c * pk - s * qk; A[q][k] = s * pk + c * qk;
          }
          for (let k = 0; k < n; k++) {
            const vkp = V[k][p], vkq = V[k][q];
            V[k][p] = c * vkp - s * vkq; V[k][q] = s * vkp + c * vkq;
          }
        }
      }
    }
    return { values: A.map((r, i) => r[i]), vectors: V };
  }

  /* 2×2 对称阵的解析特征分解：返回 {l1, l2, ax, ay}（ax,ay 是 l1 对应的单位向量） */
  function eigen2(sxx, sxy, syy) {
    const tr = sxx + syy;
    const det = sxx * syy - sxy * sxy;
    const disc = Math.max(0, tr * tr / 4 - det);
    const l1 = tr / 2 + Math.sqrt(disc);
    const l2 = tr / 2 - Math.sqrt(disc);
    const ang = 0.5 * Math.atan2(2 * sxy, sxx - syy);
    return { l1: Math.max(0, l1), l2: Math.max(0, l2), ax: Math.cos(ang), ay: Math.sin(ang) };
  }

  /* ---------------- 解析 ---------------- */
  function parseGroups(rows) {
    rows = (rows || []).filter((r) => r && String(r[0] == null ? '' : r[0]).trim() !== '');
    const map = {};
    const list = [];
    const head = rows.length ? String(rows[0][0] || '').trim().toLowerCase() : '';
    const skipHead = /^(id|sample|样本|name|sampleid)$/.test(head);
    rows.slice(skipHead ? 1 : 0).forEach((r) => {
      const s = String(r[0] == null ? '' : r[0]).trim();
      const g = String(r[1] == null ? '' : r[1]).trim();
      if (!s) return;
      map[s] = g || '未分组';
      if (list.indexOf(map[s]) < 0) list.push(map[s]);
    });
    return { map: map, list: list };
  }

  /* ---------------- PCoA ---------------- */
  function pcoa(D, n) {
    const A = [], B = [];
    for (let i = 0; i < n; i++) { A.push(new Array(n).fill(0)); B.push(new Array(n).fill(0)); }
    for (let i = 0; i < n; i++) {
      for (let j = 0; j < n; j++) A[i][j] = -0.5 * D[i * n + j] * D[i * n + j];
    }
    const rm = new Array(n).fill(0), cm = new Array(n).fill(0);
    let gm = 0;
    for (let i = 0; i < n; i++) {
      for (let j = 0; j < n; j++) { rm[i] += A[i][j]; cm[j] += A[i][j]; gm += A[i][j]; }
    }
    for (let i = 0; i < n; i++) { rm[i] /= n; cm[i] /= n; }
    gm /= n * n;
    for (let i = 0; i < n; i++) {
      for (let j = 0; j < n; j++) B[i][j] = A[i][j] - rm[i] - cm[j] + gm;
    }
    const eig = jacobi(B);
    const idx = eig.values.map((v, i) => [v, i]).sort((a, b) => b[0] - a[0]);
    const posSum = idx.reduce((s, x) => s + (x[0] > 0 ? x[0] : 0), 0) || 1;
    const k = Math.min(2, n);
    const coords = [];
    const axes = [];
    for (let a = 0; a < k; a++) {
      const lam = Math.max(0, idx[a][0]);
      const vec = idx[a][1];
      const vals = [];
      for (let i = 0; i < n; i++) vals.push(eig.vectors[i][vec] * Math.sqrt(lam));
      /* 轴的方向本来就任意：统一让绝对值最大的那个样本取正，输出才稳定 */
      let big = 0;
      for (let i = 1; i < n; i++) if (Math.abs(vals[i]) > Math.abs(vals[big])) big = i;
      const sign = vals[big] < 0 ? -1 : 1;
      axes.push({ lambda: lam, explained: lam / posSum, values: vals.map((v) => v * sign) });
    }
    for (let i = 0; i < n; i++) coords.push([axes[0] ? axes[0].values[i] : 0, axes[1] ? axes[1].values[i] : 0]);
    return {
      coords: coords,
      explained: [axes[0] ? axes[0].explained : 0, axes[1] ? axes[1].explained : 0],
      lambda: axes.map((a) => a.lambda),
      negEigen: idx.filter((x) => x[0] < -1e-9).length,
    };
  }

  /* ---------------- PERMANOVA（Anderson 2001 / adonis） ---------------- */
  function permanova(D, labels, opts) {
    opts = opts || {};
    const N = labels.length;
    const levels = [];
    labels.forEach((g) => { if (levels.indexOf(g) < 0) levels.push(g); });
    if (levels.length < 2) return null;
    const perms = Math.max(99, Math.min(99999, opts.perms || 999));
    const sizes = {};
    labels.forEach((g) => { sizes[g] = (sizes[g] || 0) + 1; });

    function stat(lab) {
      let ssTot = 0, ssWithin = 0;
      const cnt = {};
      lab.forEach((g) => { cnt[g] = (cnt[g] || 0) + 1; });
      for (let i = 0; i < N; i++) {
        for (let j = i + 1; j < N; j++) {
          const d2 = D[i * N + j] * D[i * N + j];
          ssTot += d2 / N;
          if (lab[i] === lab[j]) ssWithin += d2 / cnt[lab[i]];
        }
      }
      const a = levels.length;
      const ssAmong = ssTot - ssWithin;
      const df1 = a - 1, df2 = N - a;
      const F = df2 > 0 && ssWithin > 0 ? (ssAmong / df1) / (ssWithin / df2) : NaN;
      return { F: F, ssAmong: ssAmong, ssWithin: ssWithin, ssTot: ssTot, r2: ssTot > 0 ? ssAmong / ssTot : 0 };
    }

    const obs = stat(labels);
    let seed = opts.seed || 20261124;
    const rnd = () => { seed = (1103515245 * seed + 12345) % 2147483648; return seed / 2147483648; };
    let ge = 0;
    for (let p = 0; p < perms; p++) {
      const lab = labels.slice();
      for (let i = N - 1; i > 0; i--) {
        const j = Math.floor(rnd() * (i + 1));
        const t = lab[i]; lab[i] = lab[j]; lab[j] = t;
      }
      const s2 = stat(lab);
      if (!(s2.F < obs.F)) ge++;
    }
    return {
      test: 'PERMANOVA (adonis)', F: obs.F, r2: obs.r2, p: (ge + 1) / (perms + 1),
      perms: perms, df1: levels.length - 1, df2: N - levels.length,
      ssAmong: obs.ssAmong, ssWithin: obs.ssWithin, ssTot: obs.ssTot,
      minP: 1 / (perms + 1), groups: levels, sizes: sizes,
    };
  }

  /* ---------------- 计算主流程 ---------------- */
  function compute(table, grp, opts) {
    opts = opts || {};
    const n = table.samples.length;
    if (n < 3) throw new Error('样本数不足 3 个，做不了 PCoA（现在 ' + n + ' 个）');
    /* 整列全零的样本要单独拦：Bray-Curtis 分母为 0，距离会是 NaN 而不是报错 */
    const sm = BT.sampleMatrix(table);
    const zero = [];
    for (let i = 0; i < n; i++) {
      let s = 0;
      for (let k = 0; k < sm.p; k++) s += Math.abs(sm.M[i * sm.p + k]);
      if (!(s > 0)) zero.push(table.samples[i]);
    }
    if (zero.length) {
      throw new Error('这些样本的全部 ASV 丰度都是 0：' + zero.join('、')
        + '。距离矩阵在分母上会除以 0，请删掉该列或补数据后再跑。');
    }

    const metric = METRICS.some((m) => m.id === opts.metric) ? opts.metric : 'bray';
    const D = BT.dist(sm.M, sm.n, sm.p, metric);
    for (let i = 0; i < n * n; i++) if (!isFinite(D[i])) throw new Error('距离矩阵里有非数值（' + metric + '）');

    const pc = pcoa(D, n);
    const labels = table.samples.map((s) => grp.map[s] || '未分组');
    const groups = [];
    labels.forEach((g) => { if (groups.indexOf(g) < 0) groups.push(g); });
    const grouped = groups.filter((g) => g !== '未分组');

    const level = Math.max(0.5, Math.min(0.999, Number(opts.level) || 0.95));
    const ellipses = [];
    const centroids = [];
    grouped.forEach((g) => {
      const idx = [];
      labels.forEach((l, i) => { if (l === g) idx.push(i); });
      const cx = idx.reduce((s, i) => s + pc.coords[i][0], 0) / idx.length;
      const cy = idx.reduce((s, i) => s + pc.coords[i][1], 0) / idx.length;
      centroids.push({ group: g, x: cx, y: cy, n: idx.length });
      let sxx = 0, syy = 0, sxy = 0;
      idx.forEach((i) => {
        const dx = pc.coords[i][0] - cx, dy = pc.coords[i][1] - cy;
        sxx += dx * dx; syy += dy * dy; sxy += dx * dy;
      });
      const m = idx.length;
      if (m >= 4) {
        sxx /= (m - 1); syy /= (m - 1); sxy /= (m - 1);
        const e = eigen2(sxx, sxy, syy);
        /* 三种半径，差别只在「除数」：
         *   data（默认）Hotelling T² 数据椭圆 r = √(p(n−1)/(n−p)·F)      ≈ 3 sd（n=13）
         *   mean        均值的置信区域 r = 上式再除 √n                     ——小得多
         *   sd          1 个标准差 r = 1                                 ——只作视觉参考 */
        const kind = opts.ellipse || 'data';
        let r = 1;
        if (kind !== 'sd') {
          const fq = fQuant(level, 2, m - 2);
          r = kind === 'mean'
            ? Math.sqrt(2 * (m - 1) / (m * (m - 2)) * fq)
            : Math.sqrt(2 * (m - 1) / (m - 2) * fq);
        }
        ellipses.push({
          group: g, x: cx, y: cy, n: m, level: level, r: r, kind: kind,
          a: r * Math.sqrt(e.l1), b: r * Math.sqrt(e.l2),
          ax: e.ax, ay: e.ay,
        });
      }
    });

    const kept = [];
    labels.forEach((l, i) => { if (l !== '未分组') kept.push(i); });
    const pm = kept.length >= 4
      ? permanova(D, kept.map((i) => labels[i]), { perms: opts.perms || 999 })
      : null;

    return {
      metric: metric, n: n, D: D, samples: table.samples, labels: labels,
      coords: pc.coords, explained: pc.explained, lambda: pc.lambda, negEigen: pc.negEigen,
      groups: groups, grouped: grouped, centroids: centroids, ellipses: ellipses,
      permanova: pm, level: level, nOtus: table.otus.length,
      ellipseType: opts.ellipse || 'data',
      ungrouped: labels.filter((l) => l === '未分组').length,
    };
  }

  /* ---------------- 出图 ---------------- */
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

  function fig(res, st) {
    st = st || {};
    const F = st.font || 'Arial';
    const W = st.width || 720, H = st.height || 600;
    const titleH = st.title ? (st.titleSize || 14) + 14 : 10;
    const legendW = st.showLegend === false ? 0
      : Math.max(40, Math.max.apply(null, res.groups.map((g) => textW(g, st.legendSize || 10)).concat([20]))) + 30;
    const padL = 64, padR = 18 + legendW, padB = 54, padT = titleH + 10;
    const x0 = padL, x1 = W - padR, y0 = padT, y1 = H - padB;

    let xs = res.coords.map((c) => c[0]);
    let ys = res.coords.map((c) => c[1]);
    /* 椭圆要参与定范围，否则会被裁掉——平台那张图里椭圆比点云大得多 */
    res.ellipses.forEach((e) => {
      const rx = Math.sqrt(e.a * e.a * e.ax * e.ax + e.b * e.b * e.ay * e.ay);
      const ry = Math.sqrt(e.a * e.a * e.ay * e.ay + e.b * e.b * e.ax * e.ax);
      xs.push(e.x - rx, e.x + rx);
      ys.push(e.y - ry, e.y + ry);
    });
    let xmin = Math.min.apply(null, xs), xmax = Math.max.apply(null, xs);
    let ymin = Math.min.apply(null, ys), ymax = Math.max.apply(null, ys);
    const padx = (xmax - xmin) * 0.06 || 0.01;
    const pady = (ymax - ymin) * 0.06 || 0.01;
    xmin -= padx; xmax += padx; ymin -= pady; ymax += pady;

    const X = (v) => x0 + (v - xmin) / (xmax - xmin) * (x1 - x0);
    const Y = (v) => y1 - (v - ymin) / (ymax - ymin) * (y1 - y0);
    const colors = res.groups.map((g, i) => (st.colors && st.colors[g]) || PALETTE[i % PALETTE.length]);
    const colorOf = (g) => colors[res.groups.indexOf(g)] || '#888888';

    let s = '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '"><rect width="' + W + '" height="' + H + '" fill="#ffffff"></rect>';

    if (st.title) {
      s += T(x0, 6 + (st.titleSize || 14), st.title,
        { size: st.titleSize || 14, fill: st.titleColor || '#1c2230', weight: 600, font: F });
    }

    /* 网格 + 刻度 */
    const xt = niceTicks(xmin, xmax, 5), yt = niceTicks(ymin, ymax, 5);
    xt.forEach((v) => {
      if (v < xmin - 1e-12 || v > xmax + 1e-12) return;
      if (st.grid !== false) {
        s += '<line x1="' + X(v).toFixed(1) + '" y1="' + y0 + '" x2="' + X(v).toFixed(1) + '" y2="' + y1
          + '" stroke="#e9edf3" stroke-width="1"></line>';
      }
      s += T(X(v), y1 + (st.axisSize || 9) + 5, fmtTick(v), { size: st.axisSize || 9, fill: '#4a5262', anchor: 'middle', font: F });
    });
    yt.forEach((v) => {
      if (v < ymin - 1e-12 || v > ymax + 1e-12) return;
      if (st.grid !== false) {
        s += '<line x1="' + x0 + '" y1="' + Y(v).toFixed(1) + '" x2="' + x1 + '" y2="' + Y(v).toFixed(1)
          + '" stroke="#e9edf3" stroke-width="1"></line>';
      }
      s += T(x0 - 6, Y(v) + (st.axisSize || 9) * 0.35, fmtTick(v), { size: st.axisSize || 9, fill: '#4a5262', anchor: 'end', font: F });
    });
    /* 边框：平台原图是完整方框 */
    s += '<rect x="' + x0 + '" y="' + y0 + '" width="' + (x1 - x0) + '" height="' + (y1 - y0)
      + '" fill="none" stroke="#333a45" stroke-width="1"></rect>';

    /* 轴标题（带解释率） */
    const xl = 'PCoA1: ' + (res.explained[0] * 100).toFixed(2) + '%';
    const yl = 'PCoA2: ' + (res.explained[1] * 100).toFixed(2) + '%';
    s += T((x0 + x1) / 2, y1 + 40, st.xTitle || xl,
      { size: (st.axisSize || 9) + 1.5, fill: '#26303f', anchor: 'middle', font: F })
      + T(16, (y0 + y1) / 2, st.yTitle || yl,
        { size: (st.axisSize || 9) + 1.5, fill: '#26303f', anchor: 'middle', rotate: -90, font: F });

    /* 椭圆 */
    if (st.showEllipse !== false) {
      res.ellipses.forEach((e) => {
        const pts = [];
        for (let i = 0; i <= 90; i++) {
          const t = Math.PI * 2 * i / 90;
          const u = e.a * Math.cos(t), v = e.b * Math.sin(t);
          pts.push([e.x + u * e.ax - v * e.ay, e.y + u * e.ay + v * e.ax]);
        }
        s += '<path d="M' + pts.map((p) => X(p[0]).toFixed(1) + ' ' + Y(p[1]).toFixed(1)).join('L')
          + 'Z" fill="none" stroke="' + colorOf(e.group) + '" stroke-width="' + (st.ellipseW || 1.1)
          + '" opacity="' + (st.ellipseOpacity == null ? 0.85 : st.ellipseOpacity) + '"></path>';
      });
    }

    /* 质心连线 */
    if (st.showLines !== false) {
      res.centroids.forEach((c) => {
        const col = colorOf(c.group);
        res.samples.forEach((smp, i) => {
          if (res.labels[i] !== c.group) return;
          s += '<line x1="' + X(c.x).toFixed(1) + '" y1="' + Y(c.y).toFixed(1) + '" x2="'
            + X(res.coords[i][0]).toFixed(1) + '" y2="' + Y(res.coords[i][1]).toFixed(1)
            + '" stroke="' + col + '" stroke-width="' + (st.lineW || 0.7) + '" opacity="0.9"></line>';
        });
      });
    }

    /* 样本点 */
    res.samples.forEach((smp, i) => {
      const g = res.labels[i];
      const col = g === '未分组' ? '#9aa3b2' : colorOf(g);
      s += '<circle cx="' + X(res.coords[i][0]).toFixed(1) + '" cy="' + Y(res.coords[i][1]).toFixed(1)
        + '" r="' + (st.pointR || 2.8) + '" fill="' + col + '"></circle>';
      if (st.showSampleName) {
        s += T(X(res.coords[i][0]) + 5, Y(res.coords[i][1]) - 4, smp,
          { size: st.labelSize || 7, fill: '#4a5262', font: F });
      }
    });

    /* 质心：空心大圆 + 实心内点，压在样本点上面 */
    res.centroids.forEach((c) => {
      const col = colorOf(c.group);
      s += '<circle cx="' + X(c.x).toFixed(1) + '" cy="' + Y(c.y).toFixed(1) + '" r="' + (st.centR || 4.6)
        + '" fill="' + col + '" stroke="#ffffff" stroke-width="0.9"></circle>';
    });

    /* PERMANOVA 标注（左上角） */
    if (st.showPerm !== false && res.permanova) {
      const pm = res.permanova;
      const size = st.permSize || 9.5;
      const tx = x0 + 8, ty = y0 + 14;
      const wPre = textW('PERMANOVA ', size);
      const wR = textW('R', size);
      const w2 = textW('2', size * 0.72);
      const tail = ' = ' + pm.r2.toFixed(2);
      const line2 = 'P = ' + fmtP(pm.p);
      const bw = Math.max(wPre + wR + w2 + textW(tail, size), textW(line2, size)) + 8;
      const bh = size * 2 + 10;
      /* 白底片：点或连线落在这一角时，文字会被压得看不清 */
      if (st.permPlate !== false) {
        s += '<rect x="' + (tx - 4) + '" y="' + (ty - size - 2) + '" width="' + bw.toFixed(1)
          + '" height="' + bh.toFixed(1) + '" fill="#ffffff" opacity="0.82" rx="2"></rect>';
      }
      s += T(tx, ty, 'PERMANOVA ', { size: size, fill: '#1c2230', font: F })
        + '<text x="' + (tx + wPre).toFixed(1) + '" y="' + ty + '" font-family="'
        + esc(fam(F)) + '" font-size="' + size + '" fill="#1c2230" font-style="italic">R</text>'
        + '<text x="' + (tx + wPre + wR + 0.5).toFixed(1) + '" y="' + (ty - size * 0.32).toFixed(1)
        + '" font-family="' + esc(fam(F)) + '" font-size="' + (size * 0.72) + '" fill="#1c2230" font-style="italic">2</text>'
        + T(tx + wPre + wR + w2 + 3.5, ty, tail, { size: size, fill: '#1c2230', font: F })
        + T(tx, ty + size + 4, line2, { size: size, fill: '#1c2230', font: F, weight: 700 });
    }

    /* 图例 */
    if (st.showLegend !== false) {
      const ls = st.legendSize || 10;
      let ly = y0 + ls;
      const lx = x1 + 12;
      if (st.legendTitle) {
        s += T(lx, ly, st.legendTitle, { size: ls, fill: '#26303f', weight: 600, font: F });
        ly += ls + 4;
      }
      res.groups.forEach((g, i) => {
        s += '<circle cx="' + (lx + 4).toFixed(1) + '" cy="' + (ly - ls * 0.32).toFixed(1) + '" r="' + (ls * 0.36).toFixed(1)
          + '" fill="' + (g === '未分组' ? '#9aa3b2' : colors[i]) + '"></circle>'
          + T(lx + 12, ly, g, { size: ls, fill: '#3a4252', font: F });
        ly += ls + 6;
      });
    }

    s += '</svg>';
    return s;
  }

  function fmtTick(v) {
    const a = Math.abs(v);
    if (a >= 100) return String(Math.round(v));
    if (a >= 1) return String(+v.toFixed(1));
    if (a >= 0.01) return String(+v.toFixed(2));
    return String(+v.toPrecision(2));
  }
  function fmtP(p) {
    if (p == null || !isFinite(p)) return 'NA';
    if (p < 0.001) return '<0.001';
    return p.toFixed(3);
  }

  /* ---------------- 导出表 ---------------- */
  function csvOf(res) {
    const rows = [['样本', '分组', 'PCoA1', 'PCoA2']];
    res.samples.forEach((s, i) => {
      rows.push([s, res.labels[i], res.coords[i][0].toFixed(6), res.coords[i][1].toFixed(6)]);
    });
    rows.push([]);
    rows.push(['轴', '特征值', '解释率(%)']);
    rows.push(['PCoA1', String(res.lambda ? res.lambda[0].toPrecision(6) : ''), (res.explained[0] * 100).toFixed(2)]);
    rows.push(['PCoA2', String(res.lambda ? res.lambda[1].toPrecision(6) : ''), (res.explained[1] * 100).toFixed(2)]);
    rows.push([]);
    rows.push(['分组', 'n', '质心PCoA1', '质心PCoA2', '椭圆长半轴', '椭圆短半轴']);
    res.centroids.forEach((c) => {
      const e = res.ellipses.find((x) => x.group === c.group);
      rows.push([c.group, String(c.n), c.x.toFixed(6), c.y.toFixed(6),
        e ? e.a.toFixed(6) : '', e ? e.b.toFixed(6) : '']);
    });
    rows.push([]);
    const pm = res.permanova;
    rows.push(['PERMANOVA', 'R2', 'F', 'p', 'df1', 'df2', '置换次数', 'SS_among', 'SS_within', 'SS_total']);
    rows.push(pm ? ['adonis', pm.r2.toFixed(4), (isFinite(pm.F) ? pm.F.toFixed(4) : 'NA'), pm.p.toFixed(4),
      String(pm.df1), String(pm.df2), String(pm.perms), pm.ssAmong.toPrecision(6),
      pm.ssWithin.toPrecision(6), pm.ssTot.toPrecision(6)] : ['未计算（有效分组不足）']);
    return '\ufeff' + rows.map((r) => r.map(csvCell).join(',')).join('\n');
  }
  function csvCell(v) {
    const s = v == null ? '' : String(v);
    return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
  }

  root.PCC = {
    METRICS: METRICS, PALETTE: PALETTE,
    parseGroups: parseGroups, pcoa: pcoa, permanova: permanova,
    compute: compute, fig: fig, csvOf: csvOf, fQuant: fQuant, eigen2: eigen2, fmtP: fmtP,
  };
})(typeof window !== 'undefined' ? window : this);
