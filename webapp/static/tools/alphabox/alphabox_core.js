/* α 多样性展示图：分组 × 8 个指标的箱线 + 散点 + 回归趋势 + 组间检验
 *
 * 口径（与平台卡片说明一致）：
 *   1. 每个指标先做 z-score（跨全部样本标准化，scale() 的口径：sd 用 n−1）。
 *      z-score 是线性变换，不改变任何检验的 p 值，作用只是让 8 个量纲不同的指标
 *      能共用一条 y 轴。
 *   2. 箱体 = 四分位（quantile type 7，与 R 默认一致），须线到 1.5 IQR 内的极值，
 *      超出 1.5 IQR 的点照画，但不再拉长须线。
 *   3. 组间检验两族：
 *        param   两组 → Welch t；多组 → 单因素方差分析
 *        nonparam 两组 → Wilcoxon 秩和（正态近似 + 并列校正）；多组 → k 组 KS
 *      k 组 KS 没有闭式解（R 的 ks.test 只吃两组），这里用置换检验（B=2000）算 p。
 *      组间两两比较在同一指标内做 BH 校正。
 *   4. 趋势线是 y = a + bx 的最小二乘拟合，x = 组序号 1..k。**组必须是可排序的**
 *      （时间、剂量、分期），把无序的分组当连续变量拟合只会得到一条没有意义的斜线。
 */
(function (root) {
  'use strict';

  /* 面板顺序照平台原图：Sobs / Shannon / Simpson / ACE / Chao / Coverage / Heip / Pielou_e */
  const METRICS = [
    { key: 'sobs', label: 'Sobs', cn: 'Observed OTU 数', int: true,
      aliases: ['sobs', 'observedspecies', 'observed', 'sosobs', 's'],
      note: '样本里检出（count > 0）的 OTU 个数，纯丰富度，不含均匀度。测序深度不够时会低估。' },
    { key: 'shannon', label: 'Shannon', cn: 'Shannon 指数',
      aliases: ['shannon', 'shannonindex', 'shannonh', 'h'],
      note: 'H = −Σ p ln p，同时反映丰富度与均匀度；对稀有物种比 Simpson 敏感。' },
    { key: 'simpson', label: 'Simpson', cn: 'Gini-Simpson 指数',
      aliases: ['simpson', 'ginisimpson', 'simpsonindex', 'd'],
      note: '1 − Σ p²，可理解为「随机取两个个体不同种」的概率；越大越多样。' },
    { key: 'ace', label: 'ACE', cn: 'ACE 丰富度',
      aliases: ['sace', 'ace', 'abundancecoverageestimator'],
      note: '基于低丰度物种（count ≤ 10）估计的丰富度，是外推值；不是实测 OTU 数。' },
    { key: 'chao', label: 'Chao', cn: 'Chao1 丰富度',
      aliases: ['schao1', 'chao1', 'chao', 'schao'],
      note: '用单例/双例物种估计未观测到的物种数，也是外推值；与 ACE 通常同向。' },
    { key: 'coverage', label: 'Coverage', cn: "Good's coverage",
      aliases: ['goodscoverage', 'coverage', 'goodscov', 'good'],
      note: '1 − n1/N，测序是否饱和。取值贴近 1，z-score 后是一条窄带，组间差异往往看不出。' },
    { key: 'heip', label: 'Heip', cn: 'Heip 均匀度', derived: true,
      aliases: ['heip', 'help', 'heipevenness'],
      note: '(e^H − 1)/(S − 1)，均匀度；S = 1 时无定义，按缺失处理。表里没有这一列时由 Shannon 与 Sobs 现算。' },
    { key: 'pielou', label: 'Pielou_e', cn: 'Pielou 均匀度',
      aliases: ['pielou', 'pieloue', 'pielouevenness', 'evenness', 'j'],
      note: 'H / ln S，只反映均匀度；与 Shannon 高度相关，两者同时显著不算两个独立证据。' },
  ];
  const SHAPES = [
    { id: 'circle', label: '圆' }, { id: 'square', label: '方' },
    { id: 'triangle', label: '三角' }, { id: 'diamond', label: '菱形' },
    { id: 'cross', label: '叉' }, { id: 'plus', label: '十字' },
    { id: 'star', label: '星' }, { id: 'hex', label: '六边' },
  ];
  const PALETTE = ['#e41a1c', '#ff7f00', '#ffd92f', '#4daf4a', '#377eb8', '#a65628', '#984ea3', '#17becf'];

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  }
  function cjk(ch) { return /[\u3400-\u9FFF]/.test(ch); }
  function textW(s, size) {
    let w = 0;
    for (const ch of String(s)) w += cjk(ch) ? size : size * 0.57;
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
      + (o.stroke ? ' stroke="' + o.stroke + '" stroke-width="' + o.sw + '" paint-order="stroke"' : '')
      + ang + '>' + esc(s) + '</text>';
  }

  /* ---------------- 基础统计 ---------------- */
  const mean = (a) => (a.length ? a.reduce((x, y) => x + y, 0) / a.length : 0);
  function variance(a) {
    const n = a.length;
    if (n < 2) return 0;
    const m = mean(a);
    let s = 0;
    for (let i = 0; i < n; i++) s += (a[i] - m) * (a[i] - m);
    return s / (n - 1);
  }
  const sd = (a) => Math.sqrt(variance(a));

  /* quantile type 7（R 的默认）：h = (n−1)p，线性插值 */
  function quantile(sorted, p) {
    const n = sorted.length;
    if (!n) return NaN;
    if (n === 1) return sorted[0];
    const h = (n - 1) * p;
    const lo = Math.floor(h), hi = Math.ceil(h);
    return sorted[lo] + (sorted[hi] - sorted[lo]) * (h - lo);
  }

  /* 箱线：四分位 + 1.5 IQR 须线；超出的点单独记，不缩短须线也不画成「异常」以外的含义 */
  function boxStats(vals) {
    const s = vals.slice().sort((a, b) => a - b);
    const q1 = quantile(s, 0.25), med = quantile(s, 0.5), q3 = quantile(s, 0.75);
    const iqr = q3 - q1;
    const lo = q1 - 1.5 * iqr, hi = q3 + 1.5 * iqr;
    const inside = s.filter((v) => v >= lo && v <= hi);
    return {
      n: s.length, q1: q1, med: med, q3: q3, iqr: iqr,
      whiskLo: inside.length ? inside[0] : q1,
      whiskHi: inside.length ? inside[inside.length - 1] : q3,
      min: s[0], max: s[s.length - 1],
      mean: mean(s), sd: sd(s),
    };
  }

  /* 分布函数：lgamma / 不完全 beta / 不完全 gamma / 正态尾 */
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
  function normSf(z) {           // 1 − Φ(z)
    const t = 1 / (1 + 0.2316419 * Math.abs(z));
    const d = 0.3989423 * Math.exp(-z * z / 2);
    const p = d * t * (0.3193815 + t * (-0.3565638 + t * (1.781478 + t * (-1.821256 + t * 1.330274))));
    return z > 0 ? p : 1 - p;
  }
  /* 上尾 χ²：用级数/连分式算 Q(a,x) */
  function gammaincQ(a, x) {
    if (x <= 0) return 1;
    if (x < a + 1) {                       // 级数算 P，再取 1−P
      let ap = a, sum = 1 / a, del = sum;
      for (let n = 1; n < 1000; n++) {
        ap += 1; del *= x / ap; sum += del;
        if (Math.abs(del) < Math.abs(sum) * 1e-14) break;
      }
      return 1 - sum * Math.exp(-x + a * Math.log(x) - lgamma(a));
    }
    let b = x + 1 - a, c = 1e300, d = 1 / b, h = d;
    for (let i = 1; i < 1000; i++) {
      const an = -i * (i - a);
      b += 2;
      d = an * d + b; if (Math.abs(d) < 1e-300) d = 1e-300;
      c = b + an / c; if (Math.abs(c) < 1e-300) c = 1e-300;
      d = 1 / d;
      const del = d * c;
      h *= del;
      if (Math.abs(del - 1) < 1e-14) break;
    }
    return h * Math.exp(-x + a * Math.log(x) - lgamma(a));
  }
  const chi2sf = (x, df) => gammaincQ(df / 2, x / 2);

  /* 秩：并列取平均秩 */
  function ranks(arr) {
    const idx = arr.map((v, i) => [v, i]).sort((a, b) => a[0] - b[0]);
    const rk = new Array(arr.length);
    let i = 0;
    while (i < idx.length) {
      let j = i;
      while (j + 1 < idx.length && idx[j + 1][0] === idx[i][0]) j++;
      const avg = (i + j) / 2 + 1;
      for (let k = i; k <= j; k++) rk[idx[k][1]] = avg;
      i = j + 1;
    }
    return rk;
  }

  /* Welch t 检验（两组，不假设等方差；R 的 t.test 默认口径） */
  function welch(a, b) {
    const n1 = a.length, n2 = b.length;
    const m1 = mean(a), m2 = mean(b);
    const v1 = variance(a) / n1, v2 = variance(b) / n2;
    const se = Math.sqrt(v1 + v2);
    if (!(se > 0)) return { stat: 0, df: n1 + n2 - 2, p: 1 };
    const t = (m1 - m2) / se;
    const df = (v1 + v2) * (v1 + v2) / ((v1 * v1) / Math.max(1, n1 - 1) + (v2 * v2) / Math.max(1, n2 - 1));
    const t2 = t * t;
    const p = Math.max(0, Math.min(1, betai(df / 2, 0.5, df / (df + t2))));
    return { stat: t, df: df, p: p };
  }

  /* 单因素方差分析 */
  function anova1(groups) {
    const k = groups.length;
    const all = [].concat.apply([], groups);
    const N = all.length;
    if (k < 2 || N <= k) return { stat: 0, df: [0, 0], p: 1 };
    const gm = mean(all);
    let ssb = 0, ssw = 0;
    groups.forEach((g) => {
      const m = mean(g);
      ssb += g.length * (m - gm) * (m - gm);
      g.forEach((v) => { ssw += (v - m) * (v - m); });
    });
    const d1 = k - 1, d2 = N - k;
    if (!(ssw > 0)) return { stat: Infinity, df: [d1, d2], p: 0 };
    const F = (ssb / d1) / (ssw / d2);
    /* P(F > f) = I_{d2/(d2+d1 f)}(d2/2, d1/2) */
    const p = betai(d2 / 2, d1 / 2, d2 / (d2 + d1 * F));
    return { stat: F, df: [d1, d2], p: p };
  }

  /* Wilcoxon 秩和（Mann-Whitney）：正态近似 + 并列校正 + 连续性校正，R 默认在无并列小样本用精确法，
   * 这里样本量普遍 ≥10 且有并列，正态近似与 R 的 normal.approx 一致 */
  function wilcox(a, b) {
    const n1 = a.length, n2 = b.length;
    const all = a.concat(b);
    const rk = ranks(all);
    let W = 0;
    for (let i = 0; i < n1; i++) W += rk[i];
    const U = W - n1 * (n1 + 1) / 2;
    const N = n1 + n2;
    const cnt = new Map();
    all.forEach((v) => cnt.set(v, (cnt.get(v) || 0) + 1));
    let tie = 0;
    cnt.forEach((c) => { if (c > 1) tie += c * c * c - c; });
    const sigma = Math.sqrt((n1 * n2 / 12) * ((N + 1) - tie / (N * (N - 1))));
    if (!(sigma > 0)) return { stat: U, p: 1 };
    /* 连续性校正作用在 U 上：z = (|U − μ| − 0.5)/σ。
     * 早先写成 (|z| − 0.5)/|z|·z，等于在 z 上减了 0.5 个标准差，p 会被抬高一个量级。 */
    const dev = Math.abs(U - n1 * n2 / 2) - 0.5;
    const z = (dev > 0 ? dev : 0) / sigma;
    return { stat: U, p: Math.max(0, Math.min(1, 2 * normSf(z))) };
  }

  /* Kruskal-Wallis + 并列校正 */
  function kruskal(groups) {
    const all = [].concat.apply([], groups);
    const N = all.length;
    const rk = ranks(all);
    let off = 0, sum = 0;
    groups.forEach((g) => {
      let s = 0;
      for (let i = 0; i < g.length; i++) s += rk[off + i];
      sum += s * s / g.length;
      off += g.length;
    });
    let H = 12 / (N * (N + 1)) * sum - 3 * (N + 1);
    const cnt = new Map();
    all.forEach((v) => cnt.set(v, (cnt.get(v) || 0) + 1));
    let tie = 0;
    cnt.forEach((c) => { if (c > 1) tie += c * c * c - c; });
    const corr = 1 - tie / (N * N * N - N);
    if (corr > 0) H /= corr;
    return { stat: Math.max(0, H), df: groups.length - 1, p: chi2sf(Math.max(0, H), groups.length - 1) };
  }

  /* 两组 KS：D = sup|F1 − F2|，p 用渐近式（Kolmogorov 级数），与 R ks.test 的两组口径一致 */
  function ks2(a, b) {
    const x = a.slice().sort((p, q) => p - q);
    const y = b.slice().sort((p, q) => p - q);
    let i = 0, j = 0, d = 0;
    while (i < x.length && j < y.length) {
      const v = Math.min(x[i], y[j]);
      while (i < x.length && x[i] <= v) i++;
      while (j < y.length && y[j] <= v) j++;
      d = Math.max(d, Math.abs(i / x.length - j / y.length));
    }
    return d;
  }
  function ksP(d, n1, n2) {
    const ne = Math.sqrt(n1 * n2 / (n1 + n2));
    const lam = (ne + 0.12 + 0.11 / ne) * d;
    if (!(lam > 0)) return 1;
    let sum = 0;
    for (let j = 1; j <= 100; j++) {
      const term = 2 * Math.pow(-1, j - 1) * Math.exp(-2 * j * j * lam * lam);
      sum += term;
      if (Math.abs(term) < 1e-12) break;
    }
    return Math.max(0, Math.min(1, sum));
  }

  /* k 组 KS：统计量取所有两两组合的最大 D，p 用置换（标签随机重排 2000 次）。
   * R 的 ks.test 只支持两组，多组 KS 没有闭式分布，置换是能写清口径的做法。 */
  function ksK(groups, B, seed) {
    const stat = (gs) => {
      let d = 0;
      for (let i = 0; i < gs.length; i++) {
        for (let j = i + 1; j < gs.length; j++) d = Math.max(d, ks2(gs[i], gs[j]));
      }
      return d;
    };
    const obs = stat(groups);
    const all = [].concat.apply([], groups);
    const sizes = groups.map((g) => g.length);
    let s = seed || 20261124;
    const rnd = () => { s = (1103515245 * s + 12345) % 2147483648; return s / 2147483648; };
    let hit = 0;
    for (let b = 0; b < B; b++) {
      const idx = all.map((v, i) => i);
      for (let i = idx.length - 1; i > 0; i--) {      // Fisher-Yates
        const j = Math.floor(rnd() * (i + 1));
        const t = idx[i]; idx[i] = idx[j]; idx[j] = t;
      }
      const gs = [];
      let off = 0;
      sizes.forEach((n) => {
        const g = [];
        for (let i = 0; i < n; i++) g.push(all[idx[off + i]]);
        gs.push(g);
        off += n;
      });
      if (stat(gs) >= obs - 1e-12) hit++;
    }
    return { stat: obs, df: groups.length - 1, p: (hit + 1) / (B + 1), perms: B };
  }

  /* 最小二乘 y = a + bx（x 为组序号），p 检验斜率是否为 0 */
  function linreg(xs, ys) {
    const n = xs.length;
    if (n < 3) return { slope: 0, intercept: 0, r2: 0, p: 1, n: n };
    const mx = mean(xs), my = mean(ys);
    let sxx = 0, sxy = 0, syy = 0;
    for (let i = 0; i < n; i++) {
      const dx = xs[i] - mx, dy = ys[i] - my;
      sxx += dx * dx; sxy += dx * dy; syy += dy * dy;
    }
    if (!(sxx > 0)) return { slope: 0, intercept: my, r2: 0, p: 1, n: n };
    const b = sxy / sxx, a = my - b * mx;
    const r2 = syy > 0 ? (sxy * sxy) / (sxx * syy) : 0;
    let p = 1;
    if (n > 2 && r2 < 1) {
      const t2 = (r2 * (n - 2)) / (1 - r2);
      p = betai((n - 2) / 2, 0.5, (n - 2) / (n - 2 + t2));
    } else if (n > 2 && r2 >= 1) p = 0;
    return { slope: b, intercept: a, r2: r2, p: p, n: n };
  }

  /* BH（同一指标内的两两比较） */
  function bh(ps) {
    const m = ps.length;
    const idx = ps.map((p, i) => [p, i]).sort((a, b) => a[0] - b[0]);
    const out = new Array(m);
    let prev = 1;
    for (let i = m - 1; i >= 0; i--) {
      const v = Math.min(prev, idx[i][0] * m / (i + 1));
      out[idx[i][1]] = Math.min(1, v);
      prev = out[idx[i][1]];
    }
    return out;
  }

  /* ---------------- 解析 ---------------- */
  function normKey(s) { return String(s == null ? '' : s).toLowerCase().replace(/[^a-z0-9]/g, ''); }

  function parse(rows) {
    rows = (rows || []).filter((r) => r && r.some((c) => String(c == null ? '' : c).trim() !== ''));
    if (rows.length < 3) throw new Error('至少要 2 个分组、每组 2 个样本：现在只有 ' + rows.length + ' 行');
    const head = rows[0].map((c) => String(c == null ? '' : c).trim());
    const map = {};                     // 列下标 → 指标 key
    for (let j = 1; j < head.length; j++) {
      const k = normKey(head[j]);
      const m = METRICS.find((x) => x.aliases.indexOf(k) >= 0);
      if (m && !Object.values(map).includes(m.key)) map[j] = m.key;
    }
    const used = Object.keys(map).map(Number);
    if (!used.length) {
      throw new Error('除第一列（分组）外，没认出任何一个指标列。'
        + '认得的列名：S.obs / S.chao1 / S.ACE / Shannon / Simpson / Pielou / goods_coverage / Heip。'
        + '现在读到的列名是「' + head.slice(1, 6).join('、') + '」');
    }
    const groups = [];
    const raw = {};                     // key → group → [值]
    used.forEach((j) => { raw[map[j]] = {}; });
    rows.slice(1).forEach((r, ri) => {
      const g = String(r[0] == null ? '' : r[0]).trim();
      if (!g) return;
      if (groups.indexOf(g) < 0) {
        groups.push(g);
        used.forEach((j) => { raw[map[j]][g] = []; });
      }
      used.forEach((j) => {
        const v = r[j];
        if (v == null || v === '') return;
        const f = Number(v);
        if (isFinite(f)) raw[map[j]][g].push(f);
      });
    });

    /* Heip 缺失时由 Shannon 与 Sobs 现算 */
    const has = (k) => used.some((j) => map[j] === k);
    if (!has('heip') && has('shannon') && has('sobs')) {
      raw.heip = {};
      groups.forEach((g) => {
        const S = raw.sobs[g], H = raw.shannon[g];
        const out = [];
        for (let i = 0; i < Math.min(S.length, H.length); i++) {
          if (S[i] > 1) out.push((Math.exp(H[i]) - 1) / (S[i] - 1));
        }
        raw.heip[g] = out;
      });
    }

    const metrics = METRICS.filter((m) => raw[m.key]
      && groups.some((g) => (raw[m.key][g] || []).length > 0));
    if (!metrics.length) throw new Error('所有指标列都没有可用数值');

    const thin = groups.filter((g) => metrics.some((m) => (raw[m.key][g] || []).length < 2));
    if (thin.length) {
      /* 第一列常常被误放成「样本名」：那样每个「组」只有 1 个样本，报出来的分组数会接近行数。
       * 这种情况直接点破，比让人自己数一行一个样本更快。 */
      const looksLikeId = thin.length >= rows.length * 0.6 && rows.length > 4;
      throw new Error('这些分组在至少一个指标上不足 2 个样本：' + thin.slice(0, 6).join('、')
        + (thin.length > 6 ? ' 等 ' + thin.length + ' 个' : '')
        + '。每组每个指标至少要 2 个数值'
        + (looksLikeId ? '。现在几乎每行都是一个独立分组——第一列很可能是样本名而不是分组，'
          + '请先按分组整理成「一行一个样本、首列写组名」的形式再上传。' : ''));
    }
    if (groups.length < 2) throw new Error('至少要两个分组，现在只有 ' + groups.length + ' 个');

    return {
      groups: groups, metrics: metrics, raw: raw, header: head,
      groupName: head[0] || 'group',
      nRows: rows.length - 1,
      ignored: head.filter((h, j) => j > 0 && !map[j]).filter(Boolean),
    };
  }

  /* ---------------- 计算 ---------------- */
  function compute(parsed, opts) {
    opts = opts || {};
    const method = opts.method === 'nonparam' ? 'nonparam' : 'param';
    const groups = parsed.groups;
    const k = groups.length;
    const allVals = [];

    const res = parsed.metrics.map((m) => {
      const byGroup = groups.map((g) => (parsed.raw[m.key][g] || []).slice());
      const pooled = [].concat.apply([], byGroup);
      const mu = mean(pooled), s = sd(pooled) || 1;
      const z = byGroup.map((arr) => arr.map((v) => (v - mu) / s));
      z.forEach((arr) => { for (let i = 0; i < arr.length; i++) allVals.push(arr[i]); });

      const boxes = z.map((arr, gi) => {
        const b = boxStats(arr);
        b.group = groups[gi];
        b.z = arr;
        return b;
      });

      const pairs = [];
      for (let i = 0; i < k; i++) {
        for (let j = i + 1; j < k; j++) {
          const t = method === 'param' ? welch(z[i], z[j]) : wilcox(z[i], z[j]);
          pairs.push({
            a: groups[i], b: groups[j], stat: t.stat, p: t.p,
            meanA: boxes[i].mean, meanB: boxes[j].mean,
            medA: boxes[i].med, medB: boxes[j].med,
          });
        }
      }
      const padj = bh(pairs.map((x) => x.p));
      pairs.forEach((x, i) => { x.padj = padj[i]; x.star = stars(padj[i]); });

      let overall;
      if (k > 2) {
        overall = method === 'param' ? anova1(z) : ksK(z, opts.perm || 2000);
        overall.test = method === 'param' ? 'One-way ANOVA' : 'k-sample KS (perm)';
      } else {
        overall = method === 'param' ? welch(z[0], z[1]) : wilcox(z[0], z[1]);
        overall.test = method === 'param' ? 'Welch t-test' : 'Wilcoxon rank-sum';
      }

      const xs = [], ys = [];
      z.forEach((arr, gi) => arr.forEach((v) => { xs.push(gi + 1); ys.push(v); }));
      const reg = linreg(xs, ys);

      return {
        key: m.key, label: m.label, cn: m.cn, note: m.note,
        boxes: boxes, pairs: pairs, overall: overall, reg: reg,
        mu: mu, sd: s, zmin: Math.min.apply(null, z.map((a) => Math.min.apply(null, a))),
        zmax: Math.max.apply(null, z.map((a) => Math.max.apply(null, a))),
      };
    });

    const zMin = Math.min.apply(null, allVals);
    const zMax = Math.max.apply(null, allVals);
    const pad = (zMax - zMin) * 0.06 || 0.5;
    const lo = Math.min(zMin, Math.min.apply(null, res.map((r) => Math.min.apply(null,
      r.boxes.map((b) => Math.min(b.whiskLo, b.min))))));
    const hi = Math.max(zMax, Math.max.apply(null, res.map((r) => Math.max.apply(null,
      r.boxes.map((b) => Math.max(b.whiskHi, b.max))))));

    /* 重复分组检测：所有指标逐值相同。多半是同一份数据贴了两遍——不替用户删，只提醒 */
    const dups = [];
    for (let i = 0; i < k; i++) {
      for (let j = i + 1; j < k; j++) {
        const same = parsed.metrics.every((m) => {
          const a = (parsed.raw[m.key][groups[i]] || []).slice().sort((x, y) => x - y);
          const b = (parsed.raw[m.key][groups[j]] || []).slice().sort((x, y) => x - y);
          return a.length === b.length && a.every((v, t) => v === b[t]);
        });
        if (same) dups.push([groups[i], groups[j]]);
      }
    }

    return {
      metrics: res, groups: groups, k: k, method: method,
      yMin: lo - pad, yMax: hi + pad, dups: dups,
      nSamples: groups.reduce((s2, g) => s2 + (parsed.raw[parsed.metrics[0].key][g] || []).length, 0),
      groupName: parsed.groupName,
    };
  }

  function stars(p) {
    if (p == null || !isFinite(p)) return '';
    if (p < 0.001) return '***';
    if (p < 0.01) return '**';
    if (p < 0.05) return '*';
    return '';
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

  /* 点形状：以 (x,y) 为中心、r 为半径 */
  function shapePath(kind, x, y, r, fill, stroke) {
    const f = 'fill="' + fill + '" stroke="' + stroke + '" stroke-width="0.7"';
    if (kind === 'square') {
      return '<rect x="' + (x - r * 0.88).toFixed(2) + '" y="' + (y - r * 0.88).toFixed(2)
        + '" width="' + (r * 1.76).toFixed(2) + '" height="' + (r * 1.76).toFixed(2) + '" ' + f + '></rect>';
    }
    if (kind === 'triangle') {
      return '<path d="M' + x.toFixed(2) + ' ' + (y - r * 1.15).toFixed(2)
        + 'L' + (x + r * 1.05).toFixed(2) + ' ' + (y + r * 0.78).toFixed(2)
        + 'L' + (x - r * 1.05).toFixed(2) + ' ' + (y + r * 0.78).toFixed(2) + 'Z" ' + f + '></path>';
    }
    if (kind === 'diamond') {
      return '<path d="M' + x.toFixed(2) + ' ' + (y - r * 1.25).toFixed(2)
        + 'L' + (x + r * 1.1).toFixed(2) + ' ' + y.toFixed(2)
        + 'L' + x.toFixed(2) + ' ' + (y + r * 1.25).toFixed(2)
        + 'L' + (x - r * 1.1).toFixed(2) + ' ' + y.toFixed(2) + 'Z" ' + f + '></path>';
    }
    if (kind === 'hex') {
      const pts = [];
      for (let i = 0; i < 6; i++) {
        const a = Math.PI / 3 * i - Math.PI / 6;
        pts.push((x + r * 1.1 * Math.cos(a)).toFixed(2) + ' ' + (y + r * 1.1 * Math.sin(a)).toFixed(2));
      }
      return '<path d="M' + pts.join('L') + 'Z" ' + f + '></path>';
    }
    if (kind === 'cross' || kind === 'plus' || kind === 'star') {
      const d = r * 1.05;
      if (kind === 'cross') {
        return '<path d="M' + (x - d).toFixed(2) + ' ' + (y - d).toFixed(2) + 'L' + (x + d).toFixed(2) + ' ' + (y + d).toFixed(2)
          + 'M' + (x - d).toFixed(2) + ' ' + (y + d).toFixed(2) + 'L' + (x + d).toFixed(2) + ' ' + (y - d).toFixed(2)
          + '" fill="none" stroke="' + fill + '" stroke-width="' + (r * 0.55).toFixed(2) + '"></path>';
      }
      if (kind === 'plus') {
        return '<path d="M' + (x - d).toFixed(2) + ' ' + y.toFixed(2) + 'L' + (x + d).toFixed(2) + ' ' + y.toFixed(2)
          + 'M' + x.toFixed(2) + ' ' + (y - d).toFixed(2) + 'L' + x.toFixed(2) + ' ' + (y + d).toFixed(2)
          + '" fill="none" stroke="' + fill + '" stroke-width="' + (r * 0.55).toFixed(2) + '"></path>';
      }
      const pts = [];
      for (let i = 0; i < 10; i++) {
        const a = -Math.PI / 2 + Math.PI / 5 * i;
        const rr = i % 2 === 0 ? r * 1.35 : r * 0.55;
        pts.push((x + rr * Math.cos(a)).toFixed(2) + ' ' + (y + rr * Math.sin(a)).toFixed(2));
      }
      return '<path d="M' + pts.join('L') + 'Z" ' + f + '></path>';
    }
    return '<circle cx="' + x.toFixed(2) + '" cy="' + y.toFixed(2) + '" r="' + r.toFixed(2) + '" ' + f + '></circle>';
  }

  /* 抖动：用「指标 + 组 + 序号」做种子，重绘时点位不变（否则每改一次样式点就乱跳） */
  function seeded(seed) {
    let s = seed % 2147483647;
    if (s <= 0) s += 2147483646;
    return () => { s = (s * 16807) % 2147483647; return s / 2147483647; };
  }
  function hash(str) {
    let h = 2166136261;
    for (let i = 0; i < str.length; i++) { h ^= str.charCodeAt(i); h = Math.imul(h, 16777619); }
    return Math.abs(h);
  }

  function fig(res, st) {
    st = st || {};
    const W = st.width || 900, H = st.height || 520;
    const F = st.font || 'Arial';
    const titleH = st.title ? (st.titleSize || 14) + 10 : 4;
    const nM = res.metrics.length;
    const legendRows = st.showLegend ? res.groups.length + 1 : 0;
    const legendH = st.showLegend ? 14 + legendRows * ((st.legendSize || 8) + 3) : 6;
    const top = titleH + 8;

    const ls0 = st.legendSize || 8;
    const legendW = st.showLegend === false ? 0
      : Math.max(textW(st.legendTitle == null ? 'Period' : String(st.legendTitle), ls0),
        Math.max.apply(null, res.groups.map((g) => textW(g, ls0)).concat([10]))) + ls0 + 14;
    const left = 62;
    const right = 16 + legendW;
    const bottom = (st.xSize || 8.5) + 30;
    const x0 = left, x1 = W - right;
    const y0 = top + 6, y1 = H - bottom;

    let s = '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H
      + '" viewBox="0 0 ' + W + ' ' + H + '"><rect width="' + W + '" height="' + H + '" fill="#ffffff"></rect>';

    if (st.title) {
      s += T(x0, 4 + (st.titleSize || 14), st.title,
        { size: st.titleSize || 14, fill: st.titleColor || '#1c2230', weight: 600, font: F });
    }

    /* y 轴刻度 */
    const ticks = niceTicks(res.yMin, res.yMax, 5);
    const Y = (v) => y1 - (v - res.yMin) / (res.yMax - res.yMin) * (y1 - y0);
    const grid = st.grid !== false;
    ticks.forEach((v) => {
      if (v < res.yMin - 1e-9 || v > res.yMax + 1e-9) return;
      if (grid) {
        s += '<line x1="' + x0 + '" y1="' + Y(v).toFixed(1) + '" x2="' + x1 + '" y2="' + Y(v).toFixed(1)
          + '" stroke="#eef1f6" stroke-width="1"></line>';
      }
      s += T(x0 - 6, Y(v) + (st.ySize || 8) * 0.35, String(+v.toFixed(2)),
        { size: st.ySize || 8, fill: '#5a6474', anchor: 'end', font: F });
    });
    s += '<line x1="' + x0 + '" y1="' + y0 + '" x2="' + x0 + '" y2="' + y1
      + '" stroke="#333a45" stroke-width="1"></line>';
    s += T(12, (y0 + y1) / 2, st.yTitle == null ? 'Z-score' : st.yTitle,
      { size: (st.ySize || 8) + 1, fill: '#26303f', anchor: 'middle', rotate: -90, font: F });

    /* 面板 */
    const gap = Math.max(4, Math.min(12, (x1 - x0) * 0.009));
    const pw = (x1 - x0 - gap * (nM - 1)) / nM;
    const colors = res.groups.map((g, i) => (st.colors && st.colors[g]) || PALETTE[i % PALETTE.length]);
    const pointR = Math.max(1, st.pointSize || 2.2);
    const shapeMode = st.shapeMode === 'legend' ? 'legend' : 'xaxis';

    res.metrics.forEach((m, mi) => {
      const px0 = x0 + mi * (pw + gap);
      const px1 = px0 + pw;
      const slot = (pw - 8) / res.k;
      const cx = (gi) => px0 + 4 + (gi + 0.5) * slot;

      /* 面板底色统一给一点浅灰：白底 + 白间隔时，8 个面板的边界看不出来，
       * 读者会误以为是一条连续的坐标轴。 */
      s += '<rect x="' + px0.toFixed(1) + '" y="' + y0 + '" width="' + pw.toFixed(1) + '" height="' + (y1 - y0)
        + '" fill="' + (st.panelFill || '#f7f8fb') + '"></rect>';

      /* 回归线（先画，压在箱体下面） */
      if (st.showTrend !== false && res.k >= 2) {
        const xa = cx(0), xb = cx(res.k - 1);
        const ya = m.reg.intercept + m.reg.slope * 1;
        const yb = m.reg.intercept + m.reg.slope * res.k;
        s += '<line x1="' + xa.toFixed(1) + '" y1="' + Y(ya).toFixed(1) + '" x2="' + xb.toFixed(1) + '" y2="' + Y(yb).toFixed(1)
          + '" stroke="' + (st.trendColor || '#c0392b') + '" stroke-width="' + (st.trendW || 1.3)
          + '" opacity="0.9"></line>';
      }

      /* 箱体 + 须线 + 散点 */
      m.boxes.forEach((b, gi) => {
        const x = cx(gi);
        const bw = Math.min(slot * 0.62, 30);
        const col = colors[gi];
        s += '<line x1="' + x.toFixed(1) + '" y1="' + Y(b.whiskHi).toFixed(1) + '" x2="' + x.toFixed(1)
          + '" y2="' + Y(b.q3).toFixed(1) + '" stroke="#4a5262" stroke-width="0.9"></line>'
          + '<line x1="' + x.toFixed(1) + '" y1="' + Y(b.q1).toFixed(1) + '" x2="' + x.toFixed(1)
          + '" y2="' + Y(b.whiskLo).toFixed(1) + '" stroke="#4a5262" stroke-width="0.9"></line>'
          + '<line x1="' + (x - bw * 0.28).toFixed(1) + '" y1="' + Y(b.whiskHi).toFixed(1) + '" x2="'
          + (x + bw * 0.28).toFixed(1) + '" y2="' + Y(b.whiskHi).toFixed(1) + '" stroke="#4a5262" stroke-width="0.9"></line>'
          + '<line x1="' + (x - bw * 0.28).toFixed(1) + '" y1="' + Y(b.whiskLo).toFixed(1) + '" x2="'
          + (x + bw * 0.28).toFixed(1) + '" y2="' + Y(b.whiskLo).toFixed(1) + '" stroke="#4a5262" stroke-width="0.9"></line>'
          + '<rect x="' + (x - bw / 2).toFixed(1) + '" y="' + Y(b.q3).toFixed(1) + '" width="' + bw.toFixed(1)
          + '" height="' + Math.max(0.8, Y(b.q1) - Y(b.q3)).toFixed(1) + '" fill="' + col
          + '" stroke="#333a45" stroke-width="0.85"></rect>'
          + '<line x1="' + (x - bw / 2).toFixed(1) + '" y1="' + Y(b.med).toFixed(1) + '" x2="'
          + (x + bw / 2).toFixed(1) + '" y2="' + Y(b.med).toFixed(1) + '" stroke="#333a45" stroke-width="1.5"></line>';
      });

      if (st.showPoints !== false) {
        const shapeOf = (gi) => {
          if (shapeMode === 'legend') return ['circle', 'square', 'triangle', 'diamond', 'hex', 'star', 'plus', 'cross'][gi % 8];
          return (st.shapeByMetric && st.shapeByMetric[m.key]) || 'circle';
        };
        m.boxes.forEach((b, gi) => {
          const x = cx(gi);
          const shape = shapeOf(gi);
          const col = st.pointColor === 'single' ? '#5a6474' : colors[gi];
          const rnd = seeded(hash(m.key + '|' + b.group));
          const half = Math.min(slot * 0.36, 12);
          const yOf = b.z.map((v) => Y(v));
          let xs;
          if (st.pointLayout === 'center') {
            xs = b.z.map(() => 0);
          } else if (st.pointLayout === 'swarm') {
            /* 蜂群：按数值从低到高，逐个往两侧找不撞的位置。
             * 早先那版用 while 数 k2 但判定条件不看 k2，两个点一旦靠太近就死循环（渲染器直接挂住）。 */
            const stepX = Math.max(1.6, pointR * 1.7);
            const placed = [];
            xs = [];
            const order = yOf.map((y, i) => [y, i]).sort((p1, p2) => p2[0] - p1[0]);
            order.forEach((pair) => {
              const y = pair[0];
              let dx = 0;
              for (let k2 = 0; k2 < 60; k2++) {
                const cand = (k2 % 2 === 0 ? 1 : -1) * Math.ceil(k2 / 2) * stepX;
                const hit = placed.some((q) => Math.abs(q[0] - (x + cand)) < pointR * 1.9
                  && Math.abs(q[1] - y) < pointR * 1.9);
                if (!hit) { dx = cand; break; }
                dx = cand;
              }
              placed.push([x + dx, y]);
              xs[pair[1]] = dx;
            });
          } else {
            xs = b.z.map(() => (rnd() * 2 - 1) * half);
          }
          b.z.forEach((v, i) => {
            const px = x + Math.max(-half, Math.min(half, xs[i]));
            s += shapePath(shape, px, yOf[i], pointR, col, st.pointEdge || 'rgba(40,45,55,0.55)');
          });
        });
      }

      /* 两两比较：只画显著的，最多 st.maxPairs 对；全部对比在导出表里 */
      if (st.showPairs !== false) {
        const sig = m.pairs.filter((p) => p.padj < 0.05)
          .sort((a, b) => a.padj - b.padj)
          .slice(0, Math.max(0, st.maxPairs == null ? 2 : st.maxPairs));
        let ly = y0 + 8;
        sig.forEach((p) => {
          const ia = res.groups.indexOf(p.a), ib = res.groups.indexOf(p.b);
          const xa = cx(ia), xb = cx(ib);
          const tick = 2.5;
          s += '<path d="M' + xa.toFixed(1) + ' ' + (ly + tick) + 'V' + ly + 'H' + xb.toFixed(1)
            + 'V' + (ly + tick) + '" fill="none" stroke="#333a45" stroke-width="0.8"></path>'
            + T((xa + xb) / 2, ly - 2.5, p.star, { size: 8, anchor: 'middle', fill: '#1c2230', font: F });
          ly += 11;
        });
      }

      /* 面板底部的总体检验 p */
      const ptxt = 'P=' + fmtP(m.overall.p);
      s += T((px0 + px1) / 2, y1 - 5, ptxt,
        { size: st.pSize || 6.6, anchor: 'middle', fill: '#333a45', font: F });

      /* 指标名 */
      s += T((px0 + px1) / 2, y1 + (st.xSize || 8.5) + 6, m.label,
        { size: st.xSize || 8.5, anchor: 'middle', fill: '#26303f', font: F });
    });

    s += '<line x1="' + x0 + '" y1="' + y1 + '" x2="' + x1 + '" y2="' + y1
      + '" stroke="#333a45" stroke-width="1"></line>';

    /* 图例：竖排，占右侧专门留出来的一条，不压面板 */
    if (st.showLegend !== false) {
      const ls = st.legendSize || 8;
      let ly = y0 + ls + 2;
      const lx = x1 + 10;
      s += T(lx, ly, st.legendTitle == null ? 'Period' : st.legendTitle,
        { size: ls, fill: '#26303f', weight: 600, font: F });
      res.groups.forEach((g, i) => {
        ly += ls + 3;
        const shape = shapeMode === 'legend'
          ? ['circle', 'square', 'triangle', 'diamond', 'hex', 'star', 'plus', 'cross'][i % 8] : 'square';
        if (shape === 'square') {
          s += '<rect x="' + lx.toFixed(1) + '" y="' + (ly - ls + 1).toFixed(1) + '" width="' + (ls - 1).toFixed(1)
            + '" height="' + (ls - 1).toFixed(1) + '" fill="' + colors[i] + '"></rect>';
        } else {
          s += shapePath(shape, lx + (ls - 1) / 2, ly - ls / 2 + 0.5, (ls - 1) / 2, colors[i], colors[i]);
        }
        s += T(lx + ls + 4, ly - 0.5, g, { size: ls, fill: '#3a4252', font: F });
      });
    }

    s += '</svg>';
    return s;
  }

  function fmtP(p) {
    if (p == null || !isFinite(p)) return 'NA';
    if (p < 0.0001) return '<0.0001';
    if (p < 0.001) return p.toFixed(4);
    return p.toFixed(4);
  }

  /* ---------------- 导出表 ---------------- */
  function csvOf(res) {
    const head = ['指标', '范围', '组1', '组2', '检验', '统计量', 'df', 'p', 'p_BH', '显著性',
      'n1', 'n2', '均值1(z)', '均值2(z)', '中位数1(z)', '中位数2(z)'];
    const rows = [head];
    res.metrics.forEach((m) => {
      rows.push([m.label, '总体', '', '', m.overall.test, fmtNum(m.overall.stat), fmtNum(m.overall.df),
        fmtNum(m.overall.p), '', stars(m.overall.p), '', '', '', '', '', '']);
      m.boxes.forEach((b) => {
        rows.push([m.label, '分组', b.group, '', '描述统计', '', '', '', '', '',
          b.n, '', fmtNum(b.mean), '', fmtNum(b.med), '']);
      });
      m.pairs.forEach((p) => {
        rows.push([m.label, '两两', p.a, p.b,
          res.method === 'param' ? 'Welch t' : 'Wilcoxon', fmtNum(p.stat), '', fmtNum(p.p),
          fmtNum(p.padj), p.star,
          m.boxes[res.groups.indexOf(p.a)].n, m.boxes[res.groups.indexOf(p.b)].n,
          fmtNum(p.meanA), fmtNum(p.meanB), fmtNum(p.medA), fmtNum(p.medB)]);
      });
      rows.push([m.label, '趋势', '', '', '线性回归 y=a+bx', fmtNum(m.reg.slope), '',
        fmtNum(m.reg.p), '', stars(m.reg.p), m.reg.n, '', fmtNum(m.reg.intercept), fmtNum(m.reg.r2),
        '', '']);
    });
    return rows.map((r) => r.map(csvCell).join(',')).join('\n');
  }
  function csvCell(v) {
    const s = v == null ? '' : String(v);
    return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
  }
  function fmtNum(v) {
    if (v == null || !isFinite(v)) return '';
    return Math.abs(v) >= 1e-4 ? +v.toPrecision(6) + '' : v.toExponential(3);
  }

  /* 示例数据生成不再放前端：data/microbiome/α多样性展示图.xlsx → scripts/build_alphabox_demo.py */

  root.ABX = {
    METRICS: METRICS, SHAPES: SHAPES, PALETTE: PALETTE,
    parse: parse, compute: compute, fig: fig, csvOf: csvOf, fmtP: fmtP,
    quantile: quantile, boxStats: boxStats, welch: welch, anova1: anova1,
    wilcox: wilcox, kruskal: kruskal, ks2: ks2, ksP: ksP, linreg: linreg, bh: bh,
  };
})(typeof window !== 'undefined' ? window : this);
