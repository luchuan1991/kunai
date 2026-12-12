/* Fisher 精确检验：r×c 列联表 → 超几何分布精确 p 值（纯 JS）
 *
 * 口径同 R fisher.test / scipy.stats.fisher_exact：
 *   在行列边际固定的条件下枚举所有列联表，
 *   P(T) = (∏row! · ∏col!) / (N! · ∏cell!)，
 *   双侧 p = Σ P(T) where P(T) <= P(T_obs)·(1+1e-7)。
 * 2×2 另给 sample OR = (a·d)/(b·c) 与单侧 p。
 *
 * 枚举上限 2,000,000 张表：超限会明确报错，避免浏览器卡死。
 */
(function (root) {
  'use strict';

  /* Lanczos lgamma，logFact(n) = lgamma(n+1) */
  function lgamma(z) {
    const g = [676.5203681218851, -1259.1392167224028, 771.32342877765313,
      -176.61502916214059, 12.507343278686905, -0.13857109526572012,
      9.9843695780195716e-6, 1.5056327351493116e-7];
    if (z < 0.5) return Math.log(Math.PI / Math.sin(Math.PI * z)) - lgamma(1 - z);
    z -= 1;
    let x = 0.99999999999980993;
    for (let i = 0; i < g.length; i++) x += g[i] / (z + i + 1);
    const t = z + g.length - 0.5;
    return 0.5 * Math.log(2 * Math.PI) + (z + 0.5) * Math.log(t) - t + Math.log(x);
  }
  function logFact(n) { return lgamma(n + 1); }

  function num(v) {
    const s = String(v == null ? '' : v).trim().replace(/,/g, '');
    if (s === '' || /^(na|nan|null|-)$/i.test(s)) return NaN;
    const x = Number(s);
    return isFinite(x) ? x : NaN;
  }

  /* rows[0] = [行名表头, 列名1, 列名2, ...]；其后每行 = [行名, 计数...] */
  function compute(rows) {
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
      rownames.push(name);
      table.push(cells.map(Math.round));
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

    const logRow = rs.map(logFact), logCol = cs.map(logFact), logN = logFact(N);
    const logProb = (t) => {
      let lp = logN * -1;
      for (let i = 0; i < nr; i++) lp += logRow[i];
      for (let j = 0; j < nc; j++) lp += logCol[j];
      for (let i = 0; i < nr; i++) for (let j = 0; j < nc; j++) lp -= logFact(t[i][j]);
      return lp;
    };
    const obsLp = logProb(table);
    const obsA = nr === 2 && nc === 2 ? table[0][0] : null;

    let pTwo = 0, pLess = 0, pGreater = 0, nTables = 0;
    const LIMIT = 2000000;
    const cur = Array.from({ length: nr }, () => new Array(nc).fill(0));
    const remR = rs.slice(), remC = cs.slice();

    function walk(idx) {
      if (idx === nr * nc) {
        nTables += 1;
        const lp = logProb(cur);
        const pr = Math.exp(lp);
        if (lp <= obsLp + 1e-7) pTwo += pr;
        if (obsA != null) {
          if (cur[0][0] <= obsA) pLess += pr;
          if (cur[0][0] >= obsA) pGreater += pr;
        }
        return;
      }
      const i = Math.floor(idx / nc), j = idx % nc;
      let lo = 0, hi = Math.min(remR[i], remC[j]);
      if (j === nc - 1) lo = hi = remR[i];
      for (let v = lo; v <= hi; v++) {
        if (v > remC[j]) break;
        cur[i][j] = v;
        remR[i] -= v; remC[j] -= v;
        if (remR[i] >= 0 && remC[j] >= 0) walk(idx + 1);
        remR[i] += v; remC[j] += v;
        if (nTables > LIMIT) throw new Error('组合数超过 ' + LIMIT
          + ' 张表，精确枚举不可行。请改用 2×2 或更小的列联表。');
      }
      cur[i][j] = 0;
    }
    walk(0);

    pTwo = Math.min(1, Math.max(0, pTwo));
    pLess = Math.min(1, Math.max(0, pLess));
    pGreater = Math.min(1, Math.max(0, pGreater));
    const is2x2 = nr === 2 && nc === 2;
    const a = is2x2 ? table[0][0] : 0, b = is2x2 ? table[0][1] : 0;
    const c = is2x2 ? table[1][0] : 0, d = is2x2 ? table[1][1] : 0;
    const or = is2x2 ? (b * c === 0 ? (a * d > 0 ? Infinity : 0) : (a * d) / (b * c)) : null;

    return {
      rownames, colnames, table, rs, cs, N, nr, nc,
      pTwo, pLess, pGreater, or, is2x2,
      sig: pTwo < 0.05, nTables,
    };
  }

  function toCsv(res) {
    if (!res) return '';
    const lines = ['项目,结果'];
    const add = (k, v) => lines.push([k, v].join(','));
    add('检验方法', "Fisher's exact test（双侧）");
    add('列联表维度', res.nr + ' × ' + res.nc);
    add('行水平', '"' + res.rownames.join(' / ') + '"');
    add('列水平', '"' + res.colnames.join(' / ') + '"');
    add('总样本数 N', res.N);
    add('P 值（双侧）', res.pTwo.toExponential(6));
    if (res.is2x2) {
      add('P 值（单侧 less）', res.pLess.toExponential(6));
      add('P 值（单侧 greater）', res.pGreater.toExponential(6));
      add('优势比 OR', isFinite(res.or) ? res.or.toFixed(4) : 'Infinity');
    }
    add('显著性（α=0.05）', res.sig ? '显著' : '不显著');
    add('枚举表数', res.nTables);
    lines.push('');
    lines.push(['行名'].concat(res.colnames).concat(['合计']).join(','));
    res.table.forEach((r, i) => lines.push([res.rownames[i]].concat(r).concat([res.rs[i]]).join(',')));
    lines.push(['合计'].concat(res.cs).concat([res.N]).join(','));
    return lines.join('\n');
  }

  root.FEX = { compute, toCsv };
})(window);
