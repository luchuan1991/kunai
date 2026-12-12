/* 时间序列 ACF / PACF 内核
 *
 * 三种建模口径：
 *   NONE —— 直接对目标列求自相关；
 *   GLM  —— Poisson 回归（log 连接），time 取线性项，其余数值列为自变量，对 Pearson 残差求 ACF；
 *   GAM  —— 同上，但 time 换成限制性立方样条（RCS，4 节点，df=3）。
 *
 * 残差用 Pearson 残差 (y-μ)/√μ；ACF 用样本自相关，PACF 用 Durbin-Levinson 递推。
 * 置信带取 ±1.96/√n（白噪声近似）。
 */
(function (root) {
  'use strict';

  const NA_RE = /^(na|n\/a|null|nan|none|\.|-|—|\/)$/i;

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

  /* ============================ 数据 ============================ */
  function loadTable(aoa) {
    if (!aoa || aoa.length < 3) throw new Error('至少要有表头 + 2 行数据');
    const header = aoa[0].map((v) => String(v == null ? '' : v).trim());
    const body = aoa.slice(1).filter((r) => r && r.some((v) => String(v == null ? '' : v).trim() !== ''));
    if (!body.length) throw new Error('表头下面没有数据');

    const cols = header.map((name, j) => {
      const vals = body.map((r) => toNum(r[j]));
      const ok = vals.filter(isFinite).length;
      return { name: name, index: j, values: vals, ok: ok, miss: vals.length - ok };
    });

    /* 目标列：优先叫 death 的列，否则第一个全数值列 */
    let target = cols.find((c) => /^(death|deaths|死亡|y)$/i.test(c.name) && c.ok > 0);
    if (!target) target = cols.find((c) => c.ok >= body.length * 0.95 && !/^(date|time|日期|时间)$/i.test(c.name));
    if (!target) throw new Error('找不到目标列：需要一列数值作为被分析的时间序列');
    if (target.ok < 10) throw new Error('目标列有效数据太少（< 10 条）');

    const timeCol = cols.find((c) => /^time$/i.test(c.name));
    const dateCol = cols.find((c) => /^date$/i.test(c.name));

    return { header: header, body: body, cols: cols, target: target, timeCol: timeCol, dateCol: dateCol, n: body.length };
  }

  /* ============================ 线性代数 ============================ */
  function solve(A, b) {
    const n = A.length;
    const M = A.map((row, i) => row.concat([b[i]]));
    for (let i = 0; i < n; i++) {
      let p = i;
      for (let r = i + 1; r < n; r++) if (Math.abs(M[r][i]) > Math.abs(M[p][i])) p = r;
      if (Math.abs(M[p][i]) < 1e-12) throw new Error('设计矩阵奇异，检查自变量是否共线');
      const t = M[i]; M[i] = M[p]; M[p] = t;
      const d = M[i][i];
      for (let c = i; c <= n; c++) M[i][c] /= d;
      for (let r = 0; r < n; r++) {
        if (r === i) continue;
        const f = M[r][i];
        if (f === 0) continue;
        for (let c = i; c <= n; c++) M[r][c] -= f * M[i][c];
      }
    }
    return M.map((row) => row[n]);
  }

  /* 限制性立方样条基（Harrell）：x 本身 + (k-2) 个非线性项 */
  function rcsBasis(x, knots) {
    const k = knots.length;
    const p3 = (v) => (v > 0 ? v * v * v : 0);
    const cols = [x.slice()];
    const xk1 = knots[k - 2];
    const xk = knots[k - 1];
    for (let j = 0; j < k - 2; j++) {
      const xj = knots[j];
      const a = (xk - xj) / (xk - xk1);
      const b = (xk1 - xj) / (xk - xk1);
      cols.push(x.map((v) => p3(v - xj) - p3(v - xk1) * a + p3(v - xk) * b));
    }
    return cols;
  }

  function quantile(sorted, q) {
    const pos = (sorted.length - 1) * q;
    const lo = Math.floor(pos), hi = Math.ceil(pos);
    if (lo === hi) return sorted[lo];
    return sorted[lo] + (sorted[hi] - sorted[lo]) * (pos - lo);
  }

  /* ============================ Poisson IRLS ============================ */
  function fitPoisson(X, y, maxIter) {
    const n = X.length, p = X[0].length;
    let beta = new Array(p).fill(0);
    let mu = new Array(n).fill(0);
    let iter = 0;
    const lim = maxIter || 50;

    for (iter = 1; iter <= lim; iter++) {
      const A = [];
      for (let i = 0; i < p; i++) A.push(new Array(p).fill(0));
      const b = new Array(p).fill(0);

      for (let i = 0; i < n; i++) {
        let eta = 0;
        for (let j = 0; j < p; j++) eta += X[i][j] * beta[j];
        if (eta > 20) eta = 20;
        if (eta < -20) eta = -20;
        const m = Math.exp(eta);
        mu[i] = m;
        const z = eta + (y[i] - m) / Math.max(m, 1e-9);
        const w = m;
        for (let j = 0; j < p; j++) {
          const wx = w * X[i][j];
          b[j] += wx * z;
          for (let k = 0; k <= j; k++) A[j][k] += wx * X[i][k];
        }
      }
      for (let j = 0; j < p; j++) {
        for (let k = 0; k < j; k++) A[k][j] = A[j][k];
        A[j][j] += 1e-8;          /* 轻微 ridge，防止完全分离时奇异 */
      }

      const nb = solve(A, b);
      let diff = 0;
      for (let j = 0; j < p; j++) diff = Math.max(diff, Math.abs(nb[j] - beta[j]));
      beta = nb;
      if (diff < 1e-9) break;
    }

    /* 收尾再算一次 μ */
    let dev = 0;
    for (let i = 0; i < n; i++) {
      let eta = 0;
      for (let j = 0; j < p; j++) eta += X[i][j] * beta[j];
      if (eta > 20) eta = 20;
      if (eta < -20) eta = -20;
      mu[i] = Math.exp(eta);
      const yi = y[i];
      dev += 2 * (yi * Math.log(Math.max(yi, 1e-9) / mu[i]) - (yi - mu[i]));
    }
    return { beta: beta, mu: mu, deviance: dev, iter: iter };
  }

  /* ============================ ACF / PACF ============================ */
  function acfOf(x, maxLag) {
    const n = x.length;
    let mean = 0;
    for (let i = 0; i < n; i++) mean += x[i];
    mean /= n;
    let den = 0;
    for (let i = 0; i < n; i++) { const d = x[i] - mean; den += d * d; }
    if (den <= 0) throw new Error('序列方差为 0，无法计算自相关');

    const out = [];
    for (let k = 0; k <= maxLag; k++) {
      let num = 0;
      for (let t = k; t < n; t++) num += (x[t] - mean) * (x[t - k] - mean);
      out.push(num / den);
    }
    return out;
  }

  /* Durbin-Levinson：由 ACF 递推 PACF */
  function pacfOf(r, maxLag) {
    const out = [1];
    let phi = [];
    for (let m = 1; m <= maxLag; m++) {
      let num = r[m];
      for (let j = 1; j < m; j++) num -= phi[j - 1] * r[m - j];
      let den = 1;
      for (let j = 1; j < m; j++) den -= phi[j - 1] * r[j];
      const phimm = Math.abs(den) < 1e-12 ? 0 : num / den;
      const next = phi.slice();
      for (let j = 1; j < m; j++) next[j - 1] = phi[j - 1] - phimm * phi[m - j - 1];
      next[m - 1] = phimm;
      phi = next;
      out.push(phimm);
    }
    return out;
  }

  /* ============================ 主流程 ============================ */
  function compute(aoa, opt) {
    const o = opt || {};
    const method = /^(GLM|GAM|NONE)$/i.test(String(o.method || '')) ? String(o.method).toUpperCase() : 'GLM';
    const maxLag = Math.max(1, Math.min(200, Math.round(o.maxLag || 36)));

    const tab = loadTable(aoa);
    const warnings = [];

    let series = null;
    let usedN = tab.n;
    let model = null;
    let terms = [];

    if (method === 'NONE') {
      series = tab.target.values.filter(isFinite);
      usedN = series.length;
      if (tab.target.miss) warnings.push('目标列有 ' + tab.target.miss + ' 个缺失，已剔除');
      if (usedN - 1 < maxLag * 3) warnings.push('样本量 ' + usedN + ' 相对滞后阶数偏小，ACF 尾部估计不稳');
    } else {
      /* 自变量：除目标 / time / date 外的数值列，缺失过半的不用 */
      const preds = tab.cols.filter((c) => c !== tab.target && c !== tab.timeCol && c !== tab.dateCol
        && c.ok > 0 && c.miss < tab.n * 0.5);
      const need = [tab.target].concat(preds).concat(tab.timeCol ? [tab.timeCol] : []);

      const rows = [];
      for (let i = 0; i < tab.n; i++) {
        let ok = true;
        for (const c of need) {
          if (!isFinite(c.values[i])) { ok = false; break; }
        }
        if (ok) rows.push(i);
      }
      if (rows.length < 20) throw new Error('完整病例只有 ' + rows.length + ' 行，无法建模');
      usedN = rows.length;

      const dropped = tab.n - rows.length;
      if (dropped) {
        const lost = need.filter((c) => c.miss > 0).map((c) => c.name + '(' + c.miss + ')').join('、');
        warnings.push('按完整病例剔除 ' + dropped + ' 行（缺失：' + lost + '）');
      }

      if (!tab.timeCol) {
        warnings.push('没有 time 列：模型只纳入协变量，未做时间趋势调整');
      } else if (!preds.length) {
        warnings.push('除 time 外没有其他协变量：模型只含时间项');
      }

      const y = rows.map((i) => tab.target.values[i]);
      if (y.some((v) => v < 0)) throw new Error('目标列出现负值，Poisson 模型不适合；请改用 NONE 或换连续型模型');

      /* 自变量标准化，避免 time 的量级把矩阵搞病态 */
      const rawCols = [];
      preds.forEach((c) => rawCols.push({ name: c.name, data: rows.map((i) => c.values[i]) }));
      if (tab.timeCol) rawCols.push({ name: 'time', data: rows.map((i) => tab.timeCol.values[i]) });

      const scaled = rawCols.map((c) => {
        const m = c.data.reduce((a, b) => a + b, 0) / c.data.length;
        const sd = Math.sqrt(c.data.reduce((a, b) => a + (b - m) * (b - m), 0) / Math.max(1, c.data.length - 1)) || 1;
        return { name: c.name, s: c.data.map((v) => (v - m) / sd), m: m, sd: sd, raw: c.data };
      });

      const X = [];
      for (let r = 0; r < rows.length; r++) X.push([1]);

      scaled.forEach((c) => {
        if (method === 'GAM' && c.name === 'time') {
          const sorted = c.raw.slice().sort((a, b) => a - b);
          const knots = [0.05, 0.35, 0.65, 0.95].map((q) => quantile(sorted, q));
          const basis = rcsBasis(c.raw, knots);
          basis.forEach((colv, bi) => {
            const mm = colv.reduce((a, b) => a + b, 0) / colv.length;
            const ss = Math.sqrt(colv.reduce((a, b) => a + (b - mm) * (b - mm), 0) / Math.max(1, colv.length - 1)) || 1;
            for (let r = 0; r < rows.length; r++) X[r].push((colv[r] - mm) / ss);
            terms.push('s(time)' + (bi === 0 ? '' : '·' + bi));
          });
        } else {
          for (let r = 0; r < rows.length; r++) X[r].push(c.s[r]);
          terms.push(c.name);
        }
      });

      const fit = fitPoisson(X, y);
      const resid = [];
      for (let i = 0; i < y.length; i++) resid.push((y[i] - fit.mu[i]) / Math.sqrt(Math.max(fit.mu[i], 1e-9)));
      series = resid;
      model = { deviance: fit.deviance, iter: fit.iter, p: X[0].length };

      if (fit.iter >= 50) warnings.push('IRLS 未在 50 次内收敛，结果可能不稳');
      const big = resid.filter((v) => Math.abs(v) > 8).length;
      if (big) warnings.push(big + ' 个 Pearson 残差绝对值 > 8，可能存在离群点');
    }

    /* 滞后阶数不能超过样本量的 1/3，否则尾部估计无意义 */
    const capLag = Math.floor((usedN - 1) / 3);
    const lag = Math.min(maxLag, Math.max(1, capLag));
    if (lag < maxLag) warnings.push('滞后阶数上限按样本量的 1/3 截到 ' + lag);

    const acf = acfOf(series, lag);
    const pacf = pacfOf(acf, lag);
    const ci = 1.959964 / Math.sqrt(usedN);

    const lags = [];
    for (let k = 0; k <= lag; k++) lags.push(k);

    return {
      method: method,
      series: series,
      acf: acf,
      pacf: pacf,
      lags: lags,
      maxLag: lag,
      ci: ci,
      n: usedN,
      totalN: tab.n,
      target: tab.target.name,
      terms: terms,
      model: model,
      warnings: warnings,
      /* 前几阶的数值，界面与导出用 */
      summary: lags.slice(1, 11).map((k) => ({ lag: k, acf: acf[k], pacf: pacf[k] })),
    };
  }

  function csvOf(res) {
    const head = ['lag', 'ACF', 'PACF', 'lower', 'upper'];
    const lines = [head.join(',')];
    res.lags.forEach((k) => {
      lines.push([k, res.acf[k].toFixed(6), res.pacf[k].toFixed(6),
        (-res.ci).toFixed(6), res.ci.toFixed(6)].join(','));
    });
    return lines.join('\n');
  }

  root.TSACF = {
    toNum: toNum,
    loadTable: loadTable,
    compute: compute,
    acfOf: acfOf,
    pacfOf: pacfOf,
    rcsBasis: rcsBasis,
    csvOf: csvOf,
  };
})(window);
