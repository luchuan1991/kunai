/* 卡方检验：r×c 列联表 → Pearson χ² 或 Yates 连续性校正 χ² + p 值（纯 JS）
 *
 * 口径同 R chisq.test() / scipy.stats.chi2_contingency：
 *   E_ij = row_i · col_j / N
 *   Pearson     χ² = Σ (O−E)² / E
 *   Yates(2×2)  χ² = Σ (|O−E|−0.5)² / E
 *   df = (r−1)(c−1)，p = P(χ²_df ≥ χ²_obs) = Q(df/2, χ²/2)
 * Q 用不完全 gamma（Numerical Recipes 6.2 的级数 + 连分式）。
 */
(function (root) {
  'use strict';

  const METHODS = [
    { id: 'yates', name: '连续性校正的卡方检验',
      note: '2×2 表用 Yates 校正，(|O−E|−0.5)²/E，结果更保守。理论频数 1<T<5 且 n≥40 时推荐。' },
    { id: 'pearson', name: 'pearson卡方检验',
      note: '标准 Pearson χ² = Σ(O−E)²/E。所有理论频数 T≥5 且 n≥40 时推荐。' },
  ];

  function num(v) {
    const s = String(v == null ? '' : v).trim().replace(/,/g, '');
    if (s === '' || /^(na|nan|null|-)$/i.test(s)) return NaN;
    const x = Number(s);
    return isFinite(x) ? x : NaN;
  }

  /* ---------------- 不完全 gamma ---------------- */
  function gammaln(z) {
    const cof = [76.18009172947146, -86.50532032941677, 24.01409824083091,
      -1.231739572450155, 0.1208650973866179e-2, -0.5395239384953e-5];
    let x = z, y = z, tmp = x + 5.5;
    tmp -= (x + 0.5) * Math.log(tmp);
    let ser = 1.000000000190015;
    for (let j = 0; j < 6; j++) { y += 1; ser += cof[j] / y; }
    return -tmp + Math.log(2.5066282746310005 * ser / x);
  }
  function gser(a, x) {
    const EPS = 1e-12, MAXIT = 500;
    let ap = a, sum = 1 / a, del = sum;
    for (let n = 1; n <= MAXIT; n++) {
      ap += 1;
      del *= x / ap;
      sum += del;
      if (Math.abs(del) < Math.abs(sum) * EPS) break;
    }
    return sum * Math.exp(-x + a * Math.log(x) - gammaln(a));
  }
  function gcf(a, x) {
    const EPS = 1e-12, MAXIT = 500, FPMIN = 1e-300;
    let b = x + 1 - a, c = 1 / FPMIN, d = 1 / b, h = d;
    for (let i = 1; i <= MAXIT; i++) {
      const an = -i * (i - a);
      b += 2;
      d = an * d + b; if (Math.abs(d) < FPMIN) d = FPMIN;
      c = b + an / c; if (Math.abs(c) < FPMIN) c = FPMIN;
      d = 1 / d;
      const del = d * c;
      h *= del;
      if (Math.abs(del - 1) < EPS) break;
    }
    return Math.exp(-x + a * Math.log(x) - gammaln(a)) * h;
  }
  function gammaQ(a, x) {
    if (x <= 0) return 1;
    return x < a + 1 ? 1 - gser(a, x) : gcf(a, x);
  }
  function chi2SF(chi2, df) { return gammaQ(df / 2, chi2 / 2); }

  /* rows[0] = [行名表头, 列名1, ...]；其后每行 = [行名, 计数...] */
  function compute(rows, method) {
    method = (method === 'pearson') ? 'pearson' : 'yates';
    if (!rows || rows.length < 3) throw new Error('至少要表头 + 2 行分组');
    const head = (rows[0] || []).map((s) => String(s == null ? '' : s).trim());
    const colnames = head.slice(1).filter(Boolean);
    if (colnames.length < 2) throw new Error('分类变量（列）至少要 2 个');

    const rownames = [], table = [];
    for (let i = 1; i < rows.length; i++) {
      const r = rows[i] || [];
      const name = String(r[0] == null ? '' : r[0]).trim();
      if (!name) continue;
      const cells = colnames.map((_, j) => num(r[j + 1]));
      if (!cells.every((v) => isFinite(v) && v >= 0 && Math.abs(v - Math.round(v)) < 1e-9)) {
        throw new Error('第 ' + (i + 1) + ' 行含有非整数或负数：列联表必须填非负整数计数');
      }
      rownames.push(name); table.push(cells.map(Math.round));
    }
    if (table.length < 2) throw new Error('分组（行）至少要 2 个');
    const nr = table.length, nc = colnames.length;
    const rs = table.map((r) => r.reduce((a, b) => a + b, 0));
    const cs = Array.from({ length: nc }, (_, j) => table.reduce((s, r) => s + r[j], 0));
    const N = rs.reduce((a, b) => a + b, 0);
    if (!N) throw new Error('所有计数都是 0');
    if (rs.some((v) => !v) || cs.some((v) => !v)) {
      throw new Error('存在全 0 的行或列，请删除后再检验');
    }

    const expected = table.map((r, i) => r.map((_, j) => rs[i] * cs[j] / N));
    const minT = Math.min.apply(null, expected.map((r) => Math.min.apply(null, r)));
    const df = (nr - 1) * (nc - 1);
    const is2x2 = nr === 2 && nc === 2;
    const applied = (method === 'yates' && is2x2) ? 'yates' : 'pearson';
    let chi2 = 0;
    for (let i = 0; i < nr; i++) {
      for (let j = 0; j < nc; j++) {
        const diff = Math.abs(table[i][j] - expected[i][j]);
        const d = applied === 'yates' ? Math.max(0, diff - 0.5) : diff;
        chi2 += d * d / expected[i][j];
      }
    }
    let pearson = 0;
    for (let i = 0; i < nr; i++) {
      for (let j = 0; j < nc; j++) {
        const d = table[i][j] - expected[i][j];
        pearson += d * d / expected[i][j];
      }
    }
    const p = Math.min(1, Math.max(0, chi2SF(chi2, df)));
    const pPearson = Math.min(1, Math.max(0, chi2SF(pearson, df)));
    const v = Math.sqrt(pearson / (N * Math.min(nr - 1, nc - 1)));

    let advice;
    if (N < 40 || minT < 1) advice = 'T<1 或 n<40：建议改用 Fisher 精确检验';
    else if (minT < 5) advice = '1<T<5 且 n≥40：建议用连续性校正卡方检验';
    else advice = 'T≥5 且 n≥40：Pearson 卡方检验适用';

    return {
      rownames, colnames, table, expected, rs, cs, N, nr, nc, df,
      method: applied, requested: method,
      chi2, p, pearson, pPearson, minT, cramersV: v, advice,
      sig: p < 0.05, yatesApplied: applied === 'yates', is2x2,
    };
  }

  function fmtP(p) { return p < 0.001 ? p.toExponential(4) : p.toFixed(6); }

  function toCsv(res) {
    if (!res) return '';
    const add = (k, v) => [k, v].join(',');
    const lines = ['项目,结果'];
    lines.push(add('检验方法', res.yatesApplied ? '连续性校正卡方检验（Yates）' : 'Pearson 卡方检验'));
    lines.push(add('列联表维度', res.nr + ' × ' + res.nc));
    lines.push(add('总样本数 N', res.N));
    lines.push(add('自由度 df', res.df));
    lines.push(add('最小理论频数 Tmin', res.minT.toFixed(4)));
    lines.push(add('χ² 统计量', res.chi2.toFixed(6)));
    lines.push(add('P 值', fmtP(res.p)));
    lines.push(add('χ²（Pearson 对照）', res.pearson.toFixed(6)));
    lines.push(add('P 值（Pearson 对照）', fmtP(res.pPearson)));
    lines.push(add("Cramér's V", res.cramersV.toFixed(4)));
    lines.push(add('显著性（α=0.05）', res.sig ? '显著' : '不显著'));
    lines.push(add('方法学提示', res.advice));
    lines.push('');
    lines.push(add('理论频数', ''));
    res.rownames.forEach((nm, i) => lines.push(
      [nm].concat(res.expected[i].map((v) => v.toFixed(2))).join(',')));
    return lines.join('\n');
  }

  root.CHISQ = { METHODS, compute, toCsv, chi2SF };
})(window);
