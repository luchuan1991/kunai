/* DCA（决策曲线分析）· 自动建模版内核
 *
 * 与「DCA 曲线（自定义模型）」的区别：那边输入的是各模型的预测概率，这边输入的是原始特征，
 * 由本模块拟合 logistic 回归得到概率，再算净获益。
 *
 *   首列 status（0/1），其余列特征；
 *   模型数 n：模型1 用全部 k 个特征，模型2 用前 k-1 个，依此类推（优先保留靠前的列）；
 *   每个阈值 pt：NB = TP/n − FP/n × pt/(1−pt)；
 *   参考线：All = prev − (1−prev)·w，None = 0。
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

  /* 高斯-约当消元解 Ax=b */
  function solve(A, b) {
    const n = A.length;
    const M = A.map((row, i) => row.concat([b[i]]));
    for (let i = 0; i < n; i++) {
      let p = i;
      for (let r = i + 1; r < n; r++) if (Math.abs(M[r][i]) > Math.abs(M[p][i])) p = r;
      if (Math.abs(M[p][i]) < 1e-12) throw new Error('设计矩阵奇异，检查特征是否共线');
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

  /* ============================ 解析 ============================ */
  function parse(aoa) {
    if (!aoa || aoa.length < 3) throw new Error('至少要有表头 + 2 行数据');
    const header = aoa[0].map((v) => String(v == null ? '' : v).trim());
    if (header.length < 2) throw new Error('至少要有 1 列结局 + 1 列特征');

    const body = aoa.slice(1).filter((r) => r && r.some((v) => String(v == null ? '' : v).trim() !== ''));
    if (!body.length) throw new Error('表头下面没有数据');

    /* 结局列：优先认 status / outcome / y 这类列名，否则取第一列 */
    let iY = 0;
    for (let j = 0; j < header.length; j++) {
      if (/^(status|outcome|label|group|y|结局|状态)$/i.test(header[j])) { iY = j; break; }
    }
    const iF = [];
    for (let j = 0; j < header.length; j++) if (j !== iY) iF.push(j);
    if (!iF.length) throw new Error('没有特征列');

    const y = [];
    const X = [];
    const names = iF.map((j) => header[j] || ('X' + (j + 1)));
    let skipped = 0;

    body.forEach((r) => {
      const yy = toNum(r[iY]);
      if (yy !== 0 && yy !== 1) { skipped++; return; }
      const row = [];
      for (const j of iF) {
        const v = toNum(r[j]);
        if (!isFinite(v)) { skipped++; return; }
        row.push(v);
      }
      y.push(yy);
      X.push(row);
    });

    if (y.length < 10) throw new Error('有效样本只有 ' + y.length + ' 行，太少');
    const n1 = y.filter((v) => v === 1).length;
    if (n1 < 3 || y.length - n1 < 3) throw new Error('阳性或阴性例数太少（阳性 ' + n1 + '）');

    return { y: y, X: X, names: names, n: y.length, nPos: n1, prev: n1 / y.length, header: header, skipped: skipped };
  }

  /* ============================ logistic（IRLS） ============================ */
  function fitLogit(X, y, cols) {
    const n = X.length;
    const idx = cols || X[0].map((_, j) => j);
    const p = idx.length + 1;

    /* 特征标准化：ANLN 到 14、GPR182 只有 0.3，不标准会让 IRLS 走得很慢 */
    const mu = [];
    const sd = [];
    idx.forEach((j) => {
      let s = 0;
      for (let i = 0; i < n; i++) s += X[i][j];
      const m = s / n;
      let v = 0;
      for (let i = 0; i < n; i++) v += (X[i][j] - m) * (X[i][j] - m);
      mu.push(m);
      sd.push(Math.sqrt(v / Math.max(1, n - 1)) || 1);
    });

    const Z = [];
    for (let i = 0; i < n; i++) {
      const row = [1];
      idx.forEach((j, k) => row.push((X[i][j] - mu[k]) / sd[k]));
      Z.push(row);
    }

    let beta = new Array(p).fill(0);
    let iter = 0;
    for (iter = 1; iter <= 60; iter++) {
      const A = [];
      for (let a = 0; a < p; a++) A.push(new Array(p).fill(0));
      const b = new Array(p).fill(0);

      for (let i = 0; i < n; i++) {
        let eta = 0;
        for (let a = 0; a < p; a++) eta += Z[i][a] * beta[a];
        if (eta > 30) eta = 30;
        if (eta < -30) eta = -30;
        const pr = 1 / (1 + Math.exp(-eta));
        const w = Math.max(pr * (1 - pr), 1e-6);
        const z = eta + (y[i] - pr) / w;
        for (let a = 0; a < p; a++) {
          const wz = w * Z[i][a];
          b[a] += wz * z;
          for (let c = 0; c <= a; c++) A[a][c] += wz * Z[i][c];
        }
      }
      for (let a = 0; a < p; a++) {
        for (let c = 0; c < a; c++) A[c][a] = A[a][c];
        A[a][a] += 1e-8;
      }
      const nb = solve(A, b);
      let diff = 0;
      for (let a = 0; a < p; a++) diff = Math.max(diff, Math.abs(nb[a] - beta[a]));
      beta = nb;
      if (diff < 1e-9) break;
    }

    const pred = [];
    for (let i = 0; i < n; i++) {
      let eta = 0;
      for (let a = 0; a < p; a++) eta += Z[i][a] * beta[a];
      if (eta > 30) eta = 30;
      if (eta < -30) eta = -30;
      pred.push(1 / (1 + Math.exp(-eta)));
    }
    return { beta: beta, pred: pred, iter: iter, p: p };
  }

  /* ============================ 净获益 ============================ */
  function netBenefit(pred, y, pt) {
    const n = y.length;
    const w = pt / (1 - pt);
    let tp = 0, fp = 0;
    for (let i = 0; i < n; i++) {
      if (pred[i] >= pt) {
        if (y[i] === 1) tp++; else fp++;
      }
    }
    return tp / n - (fp / n) * w;
  }

  /* ============================ 主流程 ============================ */
  function run(aoa, opt) {
    const o = opt || {};
    const data = parse(aoa);
    const k = data.names.length;

    const nModels = Math.max(1, Math.min(k, Math.round(o.nModels || k)));
    const step = o.step || 0.01;
    const tMin = o.tMin == null ? 0.01 : o.tMin;
    const tMax = o.tMax == null ? 0.90 : o.tMax;

    const thresholds = [];
    for (let t = tMin; t <= tMax + 1e-9; t += step) thresholds.push(Math.round(t * 1000) / 1000);

    const curves = [];
    const warnings = [];
    const aucs = [];

    for (let m = 0; m < nModels; m++) {
      const useK = k - m;
      if (useK < 1) break;
      const cols = [];
      for (let j = 0; j < useK; j++) cols.push(j);
      const fit = fitLogit(data.X, data.y, cols);
      if (fit.iter >= 60) warnings.push('模型' + (m + 1) + ' 未在 60 次内收敛，结果可能不稳');
      curves.push({
        name: 'model' + (m + 1),
        terms: cols.map((j) => data.names[j]),
        points: thresholds.map((pt) => ({ x: pt, y: netBenefit(fit.pred, data.y, pt) })),
        iter: fit.iter,
        auc: aucOf(fit.pred, data.y),
      });
    }

    const prev = data.prev;
    const allPts = thresholds.map((pt) => ({ x: pt, y: prev - (1 - prev) * (pt / (1 - pt)) }));
    const nonePts = thresholds.map((pt) => ({ x: pt, y: 0 }));

    let maxNB = -Infinity, minNB = Infinity;
    curves.concat([{ points: allPts }]).forEach((c) => {
      c.points.forEach((q) => { if (q.y > maxNB) maxNB = q.y; if (q.y < minNB) minNB = q.y; });
    });

    return {
      curves: curves,
      all: allPts,
      none: nonePts,
      thresholds: thresholds,
      n: data.n,
      nPos: data.nPos,
      prev: prev,
      nModels: curves.length,
      nFeatures: k,
      names: data.names,
      maxNB: maxNB,
      minNB: minNB,
      skipped: data.skipped,
      warnings: warnings,
    };
  }

  /* 顺带算个 AUC，方便判断模型本身有没有区分度 */
  function aucOf(scores, y) {
    const idx = scores.map((s, i) => i).sort((a, b) => scores[a] - scores[b]);
    let rank = 1, sumPosRank = 0, nPos = 0, nNeg = 0;
    let i = 0;
    while (i < idx.length) {
      let j = i;
      while (j + 1 < idx.length && scores[idx[j + 1]] === scores[idx[i]]) j++;
      const avgRank = (rank + (rank + (j - i))) / 2;
      for (let m = i; m <= j; m++) {
        if (y[idx[m]] === 1) { sumPosRank += avgRank; nPos++; } else nNeg++;
      }
      rank += (j - i + 1);
      i = j + 1;
    }
    if (!nPos || !nNeg) return NaN;
    return (sumPosRank - nPos * (nPos + 1) / 2) / (nPos * nNeg);
  }

  function csvOf(res) {
    const head = ['threshold'].concat(res.curves.map((c) => c.name)).concat(['All', 'None']);
    const lines = [head.join(',')];
    res.thresholds.forEach((t, i) => {
      const row = [t];
      res.curves.forEach((c) => row.push(c.points[i].y.toFixed(5)));
      row.push(res.all[i].y.toFixed(5));
      row.push('0');
      lines.push(row.join(','));
    });
    return lines.join('\n');
  }

  root.DCAL = {
    toNum: toNum,
    parse: parse,
    fitLogit: fitLogit,
    netBenefit: netBenefit,
    run: run,
    aucOf: aucOf,
    csvOf: csvOf,
  };
})(window);
