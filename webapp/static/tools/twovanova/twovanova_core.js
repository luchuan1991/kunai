/* 双因素方差分析：两分组因子 + 一个数值因变量 → ANOVA 表（纯 JS，无依赖图表库）
 *
 * 口径：固定效应 OLS + Type II 平方和（与 statsmodels anova_lm(typ=2) 一致；
 * 平衡设计下与 R aov() 的 Type I/III 结果相同）。
 *   SS_A  = SSE(B) − SSE(A+B)
 *   SS_B  = SSE(A) − SSE(A+B)
 *   SS_AB = SSE(A+B) − SSE(A+B+A:B)
 * F 检验 p 用右尾 F 分布：p = I_{df2/(df2+df1·F)}(df2/2, df1/2)，复用 CH.ibeta。
 * 依赖 corrheat_core.js（CH.ibeta），须先加载。
 */
(function (root) {
  'use strict';

  function num(v) {
    const s = String(v == null ? '' : v).trim().replace(/,/g, '');
    if (s === '' || /^(na|nan|null|#n\/a|-)$/i.test(s)) return NaN;
    const x = Number(s);
    return isFinite(x) ? x : NaN;
  }
  function dot(a, b) {
    let s = 0;
    for (let i = 0; i < a.length; i++) s += a[i] * b[i];
    return s;
  }
  function inverse(M) {
    const n = M.length;
    const A = M.map((row, i) => row.concat(
      Array.from({ length: n }, (_, j) => (i === j ? 1 : 0))));
    for (let col = 0; col < n; col++) {
      let piv = col;
      for (let r = col + 1; r < n; r++) {
        if (Math.abs(A[r][col]) > Math.abs(A[piv][col])) piv = r;
      }
      if (Math.abs(A[piv][col]) < 1e-10) throw new Error('设计矩阵奇异：检查是否有空单元格或重复水平');
      if (piv !== col) { const t = A[piv]; A[piv] = A[col]; A[col] = t; }
      const d = A[col][col];
      for (let c = 0; c < 2 * n; c++) A[col][c] /= d;
      for (let r = 0; r < n; r++) {
        if (r === col) continue;
        const f = A[r][col];
        if (!f) continue;
        for (let c = 0; c < 2 * n; c++) A[r][c] -= f * A[col][c];
      }
    }
    return A.map((row) => row.slice(n));
  }

  /* OLS：用修正 Gram-Schmidt 剔除共线列（空单元格会让交互列全 0），
   * 再在保留列上解正规方程；SSE 用原始残差直接算，避免消去误差。 */
  function ols(X, y) {
    const n = X.length, p = X[0].length;
    const q = [], keep = [];
    for (let c = 0; c < p; c++) {
      let v = X.map((row) => row[c]);
      /* 对已保留的正交基做投影并扣除，残差范数太小说明该列共线（如空单元格） */
      for (let k = 0; k < q.length; k++) {
        const proj = dot(q[k], v);
        v = v.map((vi, i) => vi - proj * q[k][i]);
      }
      const norm = Math.sqrt(dot(v, v));
      if (norm < 1e-8) continue;
      q.push(v.map((vi) => vi / norm));
      keep.push(c);
    }
    const Xk = keep.map((c) => X.map((row) => row[c]));
    const m = keep.length;
    const XtX = Array.from({ length: m }, (_, i) =>
      Array.from({ length: m }, (_, j) => dot(Xk[i], Xk[j])));
    const Xty = Xk.map((col) => dot(col, y));
    const bk = m ? (function () {
      const inv = inverse(XtX);
      return inv.map((row) => dot(row, Xty));
    })() : [];
    const beta = new Array(p).fill(0);
    keep.forEach((c, i) => { beta[c] = bk[i]; });
    let sse = 0;
    for (let i = 0; i < n; i++) {
      const fit = dot(X[i], beta);
      sse += (y[i] - fit) * (y[i] - fit);
    }
    return { beta, sse, rank: m, dfError: n - m };
  }

  function dummies(vals, levels) {
    return levels.slice(1).map((lv) => vals.map((v) => (v === lv ? 1 : 0)));
  }
  function design(valsA, valsB, la, lb, withInt) {
    const cols = [valsA.map(() => 1)];
    const da = dummies(valsA, la), db = dummies(valsB, lb);
    da.forEach((c) => cols.push(c));
    db.forEach((c) => cols.push(c));
    if (withInt) {
      da.forEach((a) => db.forEach((b) => cols.push(a.map((v, i) => v * b[i]))));
    }
    const n = valsA.length;
    return Array.from({ length: n }, (_, i) => cols.map((c) => c[i]));
  }
  function fP(F, df1, df2) {
    if (!(df1 > 0) || !(df2 > 0)) return NaN;
    if (!isFinite(F) || F < 0) return NaN;
    if (F === 0) return 1;
    if (typeof CH === 'undefined' || typeof CH.ibeta !== 'function') {
      throw new Error('统计核心没有加载：本工具依赖 corrheat_core.js');
    }
    return CH.ibeta(df2 / 2, df1 / 2, df2 / (df2 + df1 * F));
  }
  function stars(p) {
    if (!isFinite(p)) return '';
    if (p < 0.001) return '****';
    if (p < 0.01) return '**';
    if (p < 0.05) return '*';
    return 'ns';
  }

  /* rows[0] = [因子1名, 因子2名, 因变量名]；其后每行 [水平1, 水平2, 数值] */
  function compute(rows, withInteraction) {
    withInteraction = withInteraction !== false;
    if (!rows || rows.length < 4) throw new Error('至少要表头 + 3 行数据');
    const head = (rows[0] || []).map((s) => String(s == null ? '' : s).trim());
    const nameA = head[0] || 'Factor1', nameB = head[1] || 'Factor2', nameY = head[2] || 'Value';
    const A = [], B = [], Y = [], dropped = [];
    for (let i = 1; i < rows.length; i++) {
      const r = rows[i] || [];
      const a = String(r[0] == null ? '' : r[0]).trim();
      const b = String(r[1] == null ? '' : r[1]).trim();
      const y = num(r[2]);
      if (!a || !b || !isFinite(y)) { dropped.push(i + 1); continue; }
      A.push(a); B.push(b); Y.push(y);
    }
    if (Y.length < 6) throw new Error('有效数据不足 6 行');
    const la = Array.from(new Set(A)), lb = Array.from(new Set(B));
    if (la.length < 2 || lb.length < 2) throw new Error('两个因子都至少要有 2 个水平');

    const main = design(A, B, la, lb, false);
    const full = design(A, B, la, lb, true);
    const onlyA = design(A, B, la, lb, false).map((row, i) =>
      row.filter((_, j) => j === 0 || j < la.length));
    const onlyB = design(A, B, la, lb, false).map((row, i) =>
      row.filter((_, j) => j === 0 || (j >= la.length && j < la.length + lb.length - 1)));

    const fitMain = ols(main, Y);
    const fitA = ols(onlyA, Y);
    const fitB = ols(onlyB, Y);
    const fitFull = withInteraction ? ols(full, Y) : fitMain;
    const errFit = withInteraction ? fitFull : fitMain;
    if (errFit.dfError < 1) throw new Error('残差自由度为 0，无法做 F 检验');
    const mse = errFit.sse / errFit.dfError;

    const dfA = la.length - 1, dfB = lb.length - 1;
    const dfAB = fitFull.rank - fitMain.rank;
    const ssA = Math.max(0, fitB.sse - fitMain.sse);
    const ssB = Math.max(0, fitA.sse - fitMain.sse);
    const ssAB = Math.max(0, fitMain.sse - fitFull.sse);
    const sst = Y.reduce((s, v) => s + (v - Y.reduce((a, b) => a + b, 0) / Y.length) ** 2, 0);

    const rowsOut = [];
    function add(source, df, ss) {
      const ms = df > 0 ? ss / df : NaN;
      const F = (df > 0 && mse > 0) ? ms / mse : NaN;
      const p = fP(F, df, errFit.dfError);
      rowsOut.push({ source, df, ss, ms, F, p, sig: stars(p),
        eta2: sst > 0 ? ss / sst : NaN });
    }
    add(nameA + '（因子1）', dfA, ssA);
    add(nameB + '（因子2）', dfB, ssB);
    if (withInteraction && dfAB > 0) add(nameA + ' × ' + nameB + '（交互）', dfAB, ssAB);
    rowsOut.push({ source: '残差 / Residual', df: errFit.dfError,
      ss: errFit.sse, ms: mse, F: NaN, p: NaN, sig: '',
      eta2: sst > 0 ? errFit.sse / sst : NaN });

    /* 描述统计 */
    const cells = [];
    la.forEach((a) => lb.forEach((b) => {
      const v = Y.filter((_, i) => A[i] === a && B[i] === b);
      if (!v.length) return;
      const mu = v.reduce((x, y) => x + y, 0) / v.length;
      const sd = v.length > 1
        ? Math.sqrt(v.reduce((s, x) => s + (x - mu) ** 2, 0) / (v.length - 1)) : 0;
      cells.push({ a, b, n: v.length, mean: mu, sd });
    }));

    return {
      nameA, nameB, nameY, levelsA: la, levelsB: lb,
      n: Y.length, withInteraction, rows: rowsOut, cells, dropped,
      r2: sst > 0 ? 1 - errFit.sse / sst : NaN,
      sst, sse: errFit.sse, mse, dfError: errFit.dfError,
    };
  }

  function toCsv(res) {
    if (!res) return '';
    const head = '变异来源,df,SS 平方和,MS 均方,F,P 值,显著性,η²';
    const lines = res.rows.map((r) => [
      r.source, r.df, r.ss.toFixed(4), r.ms.toFixed(4),
      isFinite(r.F) ? r.F.toFixed(4) : '',
      isFinite(r.p) ? r.p.toExponential(4) : '',
      r.sig, isFinite(r.eta2) ? r.eta2.toFixed(4) : '',
    ].join(','));
    return [head].concat(lines).join('\n');
  }

  root.TWA = { compute, toCsv };
})(window);
