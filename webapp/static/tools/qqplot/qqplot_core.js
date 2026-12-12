/* GWAS Q-Q 图内核
 *
 * 输入：SNP / Chromosome / Position + 若干列 P 值。
 * 每列 P 升序排列，横轴是理论分位数 −log10((i−0.5)/n)，纵轴是观测 −log10(p)。
 * 置信带用对数尺度 delta 法：Var(log p_i) ≈ ψ'(i) − ψ'(n+1)，ψ' 为 trigamma。
 * 另算基因组膨胀因子 λGC = median(χ²) / 0.4549。
 */
(function (root) {
  'use strict';

  const NA_RE = /^(na|n\/a|null|nan|none|\.|-|—|\/|)$/i;

  function toNum(v) {
    if (v == null) return NaN;
    if (typeof v === 'number') return isFinite(v) ? v : NaN;
    const s = String(v).trim();
    if (!s || NA_RE.test(s)) return NaN;
    const cleaned = s.replace(/,/g, '').replace(/[^\d.eE+\-]/g, '');
    if (!/\d/.test(cleaned)) return NaN;
    const x = Number(cleaned);
    return isFinite(x) ? x : NaN;
  }

  /* trigamma：小参数用递推，大参数用渐近展开 */
  function trigamma(x) {
    let s = 0;
    let v = x;
    while (v < 6) { s += 1 / (v * v); v += 1; }
    return s + 1 / v + 1 / (2 * v * v) + 1 / (6 * v * v * v)
      - 1 / (30 * Math.pow(v, 5)) + 1 / (42 * Math.pow(v, 7));
  }

  /* 标准正态分位数（Acklam 近似，相对误差 < 1.15e-9） */
  function qnorm(p) {
    if (p <= 0) return -Infinity;
    if (p >= 1) return Infinity;
    const a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02,
      1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00];
    const b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02,
      6.680131188771972e+01, -1.328068155288572e+01];
    const c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00,
      -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00];
    const d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00,
      3.754408661907416e+00];
    const pl = 0.02425;
    let q, r;
    if (p < pl) {
      q = Math.sqrt(-2 * Math.log(p));
      return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5])
        / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1);
    }
    if (p > 1 - pl) {
      q = Math.sqrt(-2 * Math.log(1 - p));
      return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5])
        / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1);
    }
    q = p - 0.5;
    r = q * q;
    return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q
      / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1);
  }

  function median(arr) {
    const a = arr.slice().sort((x, y) => x - y);
    const n = a.length;
    if (!n) return NaN;
    return n % 2 ? a[(n - 1) / 2] : (a[n / 2 - 1] + a[n / 2]) / 2;
  }

  /* ============================ 解析 ============================ */
  function parse(aoa) {
    if (!aoa || aoa.length < 2) throw new Error('至少要有表头 + 1 行数据');
    const header = aoa[0].map((v) => String(v == null ? '' : v).trim());
    const findCol = (re, fb) => {
      for (let j = 0; j < header.length; j++) if (re.test(header[j])) return j;
      return fb;
    };
    const iSnp = findCol(/^snp$|^rs|标记/i, 0);
    const iChr = findCol(/^chr|chromosome|染色体/i, 1);
    const iPos = findCol(/^pos|position|位置/i, 2);

    const tCols = [];
    header.forEach((h, j) => {
      if (j === iSnp || j === iChr || j === iPos) return;
      let ok = 0;
      for (let i = 1; i < Math.min(aoa.length, 200); i++) {
        if (isFinite(toNum(aoa[i] && aoa[i][j]))) ok++;
      }
      if (ok >= 3) tCols.push(j);
    });
    if (!tCols.length) throw new Error('没找到 P 值列：前三列之后应至少有一列 0–1 的 P 值');

    const traits = tCols.map((j) => ({ name: header[j] || ('trait' + (j + 1)), p: [] }));
    for (let i = 1; i < aoa.length; i++) {
      const r = aoa[i];
      if (!r) continue;
      tCols.forEach((j, ti) => {
        const v = toNum(r[j]);
        if (!isFinite(v)) return;
        traits[ti].p.push(Math.min(Math.max(v, 0), 1));
      });
    }
    traits.forEach((t) => {
      if (t.p.length < 5) throw new Error('「' + t.name + '」有效 P 值不足 5 个');
    });

    return { traits: traits, nSnp: aoa.length - 1, names: traits.map((t) => t.name) };
  }

  /* ============================ 计算 ============================ */
  function compute(aoa, opt) {
    const o = opt || {};
    const parsed = parse(aoa);
    const out = [];
    const warnings = [];

    parsed.traits.forEach((tr) => {
      /* P=0（下溢）用最小正值的 1/10 兜底，否则 −log10 是无穷 */
      let minPos = Infinity;
      tr.p.forEach((p) => { if (p > 0 && p < minPos) minPos = p; });
      const floor = isFinite(minPos) ? minPos / 10 : 1e-300;

      const arr = tr.p.map((p) => (p > 0 ? p : floor)).sort((a, b) => a - b);
      const n = arr.length;
      const pts = [];
      for (let i = 1; i <= n; i++) {
        const ex = -Math.log10((i - 0.5) / n);
        const ob = -Math.log10(arr[i - 1]);
        pts.push({ ex: ex, ob: ob });
      }
      /* pts 的 ex 递减，反转成从小到大的顺序 */
      pts.reverse();

      /* 置信带：log 尺度 delta 法，采样 160 个点足够画带子 */
      const nBand = Math.min(160, n);
      const band = [];
      for (let k = 0; k < nBand; k++) {
        const i = Math.max(1, Math.round(1 + k * (n - 1) / Math.max(1, nBand - 1)));
        const pExp = (i - 0.5) / n;
        const seLog = Math.sqrt(Math.max(0, trigamma(i) - trigamma(n + 1)));
        const seY = seLog / Math.LN10;
        band.push({
          ex: -Math.log10(pExp),
          lo: -Math.log10(pExp) - 1.959964 * seY,
          hi: -Math.log10(pExp) + 1.959964 * seY,
        });
      }

      /* λGC */
      const chi = arr.map((p) => {
        const z = qnorm(1 - Math.min(p, 1 - 1e-12) / 2);
        return z * z;
      });
      const lambda = median(chi) / 0.4549364;

      const maxEx = pts[pts.length - 1].ex;
      const maxOb = Math.max.apply(null, pts.map((p) => p.ob));
      out.push({
        name: tr.name,
        points: pts,
        band: band,
        n: n,
        maxEx: maxEx,
        maxOb: maxOb,
        lambda: lambda,
        nSig: arr.filter((p) => p < 5e-8).length,
      });
    });

    const maxEx = Math.max.apply(null, out.map((t) => t.maxEx));
    const maxOb = Math.max.apply(null, out.map((t) => t.maxOb));

    return {
      traits: out,
      maxEx: maxEx,
      maxOb: maxOb,
      nSnp: parsed.nSnp,
      warnings: warnings,
    };
  }

  root.QQ = {
    toNum: toNum,
    parse: parse,
    compute: compute,
    trigamma: trigamma,
    qnorm: qnorm,
    median: median,
  };
})(window);
