/* limma 差异分析核心：线性模型 + 经验贝叶斯方差收缩（eBayes）
 *
 * 口径对齐 R 包 limma（Smyth 2004, Stat Appl Genet Mol Biol 3:Article3）：
 *   两组设计：X = [1, 0]（对照）/ [1, 1]（实验），logFC = β1 = 实验 − 对照
 *   每基因拟合 y = Xβ + ε，s² = Σres²/df，df = n − 2
 *   eBayes：s² 的先验为 s0²·χ²(d0)/d0，d0 与 s0² 用矩估计（fitFDist）
 *   moderated t = β1 / sqrt(s̃²·c)，s̃² = (d0·s0² + df·s²)/(d0+df)，df_t = d0 + df
 *
 * 与 limma 的差异：
 *   * 只支持两组件设计（limma 支持任意 design），够覆盖芯片/RNA-seq 的两组比较；
 *   * arrayWeights 用「样本残差方差倒数」的迭代近似，不是 limma 的 REML 版本；
 *   * 不做 voom（RNA-seq count 请先自行 TMM/CPM 并 log）。
 */
(function (root) {
  'use strict';

  /* ------------------------------ 特殊函数 ------------------------------ */
  function digamma(x) {
    let r = 1 / x;
    while (x < 6) { r -= 1 / x; x += 1; }
    const f = 1 / (x * x);
    return r + Math.log(x) - 0.5 / x - f * (1 / 12 - f * (1 / 120 - f * (1 / 252 - f / 240)));
  }
  function trigamma(x) {
    let r = 0;
    while (x < 6) { r += 1 / (x * x); x += 1; }
    const f = 1 / (x * x);
    return r + 1 / x + f / 2 + f / x * (1 / 6 - f * (1 / 30 - f / 42));
  }
  function trigammaDeriv(x) {
    /* trigamma'(x) = psigamma(x, 2)，对 x>0 恒为负 */
    let r = 0;
    while (x < 6) { r -= 2 / (x * x * x); x += 1; }
    const f = 1 / (x * x);
    return r - f / x - f / (x * x) - f / (x * x * x) * (1 / 3 - f / 3);
  }
  /* 解 trigamma(y) = target，y > 0（Newton + 兜底二分） */
  function trigammaInv(target) {
    if (!(target > 0)) return Infinity;
    let y = target < 1e-3 ? 1 / Math.sqrt(target) : 0.5 / Math.sqrt(target);
    y = Math.max(y, 1e-4);
    for (let i = 0; i < 80; i++) {
      const f = trigamma(y) - target;
      const d = trigammaDeriv(y);
      if (!isFinite(f) || d === 0) break;
      let ny = y - f / d;
      if (!(ny > 0) || !isFinite(ny)) ny = y / 2;
      if (Math.abs(ny - y) < 1e-8 * Math.max(1, y)) { y = ny; break; }
      y = ny;
    }
    return y;
  }
  /* t 分布双尾 p：P(|T| > |t|) */
  function tTail(t, df) {
    if (!isFinite(t)) return 0;
    if (!isFinite(df)) return 2 * (1 - normCdf(Math.abs(t)));
    const x = df / (df + t * t);
    return betai(df / 2, 0.5, x);
  }
  function normCdf(z) {
    return 0.5 * (1 + erf(z / Math.SQRT2));
  }
  function erf(x) {
    const s = x < 0 ? -1 : 1;
    x = Math.abs(x);
    const t = 1 / (1 + 0.3275911 * x);
    const y = 1 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * Math.exp(-x * x);
    return s * y;
  }
  function lgamma(z) {
    const g = [76.18009172947146, -86.50532032941677, 24.01409824083091,
      -1.231739572450155, 0.1208650973866179e-2, -0.5395239384953e-5];
    let y = z, tmp = z + 5.5;
    tmp -= (z + 0.5) * Math.log(tmp);
    let ser = 1.000000000190015;
    for (let j = 0; j < 6; j++) ser += g[j] / ++y;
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
    if (x < (a + 1) / (a + b + 2)) return bt * betacf(a, b, x) / a;
    return 1 - bt * betacf(b, a, 1 - x) / b;
  }

  function mean(a) { let s = 0; for (let i = 0; i < a.length; i++) s += a[i]; return s / a.length; }
  function median(a) {
    const b = a.slice().sort((x, y) => x - y);
    const n = b.length;
    return n % 2 ? b[(n - 1) / 2] : (b[n / 2 - 1] + b[n / 2]) / 2;
  }
  function bh(p) {
    const n = p.length;
    const idx = p.map((v, i) => i).sort((x, y) => p[x] - p[y]);
    const out = new Array(n);
    let prev = 1;
    for (let k = n - 1; k >= 0; k--) {
      const i = idx[k];
      const v = Math.min(prev, p[i] * n / (k + 1));
      out[i] = v;
      prev = v;
    }
    return out;
  }

  /* ------------------------------ 预处理 ------------------------------ */
  /* 分位数归一化：把每个样本的分布拉到均值分布 */
  function quantileNormalize(cols) {
    const m = cols[0].length, nS = cols.length;
    const order = cols.map((c) => c.map((v, i) => i).sort((a, b) => c[a] - c[b]));
    const ref = new Array(m);
    for (let k = 0; k < m; k++) {
      let s = 0;
      for (let j = 0; j < nS; j++) s += cols[j][order[j][k]];
      ref[k] = s / nS;
    }
    return cols.map((c, j) => {
      const out = new Array(m);
      order[j].forEach((gi, k) => { out[gi] = ref[k]; });
      return out;
    });
  }

  /* ------------------------------ 主流程 ------------------------------ */
  function parseExpr(rows) {
    const samples = rows[0].slice(1).map((s) => String(s == null ? '' : s).trim());
    const ids = [], X = [];
    for (let i = 1; i < rows.length; i++) {
      const r = rows[i];
      const id = String(r[0] == null ? '' : r[0]).trim();
      if (!id) continue;
      ids.push(id);
      X.push(samples.map((_, j) => {
        const v = Number(String(r[j + 1] == null ? '' : r[j + 1]).replace(/,/g, ''));
        return isFinite(v) ? v : 0;
      }));
    }
    return { ids, samples, X };
  }

  function parseGroup(rows, samples) {
    const idx = {};
    samples.forEach((s, j) => { idx[s] = j; });
    const g = new Array(samples.length).fill(null);
    for (let i = 1; i < rows.length; i++) {
      const r = rows[i];
      const s = String(r[0] == null ? '' : r[0]).trim();
      const v = String(r[1] == null ? '' : r[1]).trim();
      if (!s || !v) continue;
      const j = idx[s];
      if (j != null) g[j] = v;
    }
    const miss = g.filter((x) => x == null).length;
    if (miss) throw new Error('分组表缺 ' + miss + ' 个样本（与表达矩阵的样本名对不上）');
    return g;
  }

  function analyze(exprRows, groupRows, opts) {
    const P = Object.assign({ log2: false, normalize: false, weights: false }, opts || {});
    const e = parseExpr(exprRows);
    const n = e.samples.length, m = e.ids.length;
    if (n < 4) throw new Error('样本数 ' + n + '，两组比较至少需要 4 个样本（每组 ≥ 2）');
    const grp = parseGroup(groupRows, e.samples);

    /* 组别：第一组=实验组，第二组=对照组 */
    const levels = [];
    grp.forEach((g) => { if (levels.indexOf(g) < 0) levels.push(g); });
    if (levels.length !== 2) throw new Error('分组只有 ' + levels.length + ' 个水平，limma 两组比较需要恰好 2 组');
    const nCase = grp.filter((x) => x === levels[0]).length;
    const nCtrl = grp.filter((x) => x === levels[1]).length;
    if (nCase < 2 || nCtrl < 2) throw new Error('每组至少 2 个样本（当前 ' + nCase + ' vs ' + nCtrl + '），否则方差无法估计');

    /* 预处理：按样本取列 */
    let cols = e.samples.map((_, j) => e.X.map((row) => row[j]));
    if (P.log2) {
      let need = false;
      cols.forEach((c) => c.forEach((v) => { if (v > 50) need = true; }));
      cols = cols.map((c) => c.map((v) => (v > 0 ? Math.log2(v) : 0)));
      if (!need) { /* 已在 log 尺度，仍按用户要求转换 */ }
    }
    if (P.normalize) cols = quantileNormalize(cols);

    /* 设计矩阵：实验组 1，对照组 0 */
    const isCase = grp.map((g) => (g === levels[0] ? 1 : 0));
    const p = 2, df = n - p;
    const XtXinv00 = 1 / nCtrl + 1 / nCase;   // c = (X'X)^-1[1,1]
    const cFactor = XtXinv00;

    /* 样本权重（arrayWeights 的简化迭代） */
    let w = new Array(n).fill(1);
    const rowsOut = [];
    let s2Arr = null, logFC = null, s2 = null;

    for (let iter = 0; iter < (P.weights ? 4 : 1); iter++) {
      logFC = new Array(m);
      s2 = new Array(m);
      for (let g = 0; g < m; g++) {
        let sw = 0, swy = 0, swg = 0, swgy = 0;
        for (let j = 0; j < n; j++) {
          const y = cols[j][g];
          sw += w[j]; swy += w[j] * y;
          if (isCase[j]) { swg += w[j]; swgy += w[j] * y; }
        }
        const meanAll = swy / sw;
        const meanCase = swg > 0 ? swgy / swg : meanAll;
        const meanCtrl = (sw - swg) > 0 ? (swy - swgy) / (sw - swg) : meanAll;
        const lfc = meanCase - meanCtrl;
        let rss = 0;
        for (let j = 0; j < n; j++) {
          const fit = isCase[j] ? meanCase : meanCtrl;
          const d = cols[j][g] - fit;
          rss += w[j] * d * d;
        }
        logFC[g] = lfc;
        s2[g] = df > 0 ? rss / df : 0;
      }

      if (P.weights && iter < 3) {
        /* 每个样本的残差方差 → 权重 ∝ 1/方差（limma arrayWeights 的迭代近似） */
        const ctrlMean = new Array(m);
        for (let g = 0; g < m; g++) {
          let sc = 0, sg = 0;
          for (let k = 0; k < n; k++) if (!isCase[k]) { sc += w[k]; sg += w[k] * cols[k][g]; }
          ctrlMean[g] = sc > 0 ? sg / sc : 0;
        }
        const resid = new Array(n).fill(0);
        for (let j = 0; j < n; j++) {
          let s = 0;
          for (let g = 0; g < m; g++) {
            const fit = isCase[j] ? ctrlMean[g] + logFC[g] : ctrlMean[g];
            const d = cols[j][g] - fit;
            s += d * d;
          }
          resid[j] = s / Math.max(m, 1);
        }
        const invMean = mean(resid.map((x) => 1 / Math.max(x, 1e-8)));
        w = resid.map((x) => Math.max(0.05, Math.min(20, (1 / Math.max(x, 1e-8)) / invMean)));
        w = w.map((x) => x / mean(w));
      } else {
        break;
      }
    }

    /* eBayes：估计先验自由度 d0 与先验方差 s0² */
    const good = s2.filter((x) => x > 0 && isFinite(x));
    let d0 = Infinity, s0sq = 0;
    if (good.length > 5) {
      const logs = good.map((x) => Math.log(x));
      const med = median(logs);
      /* winsorize 掉 3 个 MAD 之外的极端值（limma 也做了截断，否则 d0 会被少数基因带偏） */
      const mad = median(logs.map((x) => Math.abs(x - med))) || 1e-6;
      const clipped = logs.map((x) => Math.max(med - 3 * mad, Math.min(med + 3 * mad, x)));
      const emean = mean(clipped);
      const evar = mean(clipped.map((x) => (x - emean) ** 2)) * clipped.length / Math.max(clipped.length - 1, 1);
      const t1 = trigamma(df / 2);
      const target = evar - t1;
      if (target > 1e-8) {
        const d0half = trigammaInv(target);
        d0 = 2 * d0half;
        s0sq = Math.exp(emean + digamma(d0half) - Math.log(d0half));
      } else {
        d0 = Infinity;
        s0sq = Math.exp(emean + Math.log(df / 2) - digamma(df / 2));
      }
    } else {
      d0 = Infinity;
      s0sq = mean(good.length ? good : [1]);
    }
    if (!(s0sq > 0)) s0sq = 1e-8;

    const dfTotal = isFinite(d0) ? d0 + df : Infinity;
    const tStat = new Array(m), pVal = new Array(m), s2post = new Array(m);
    for (let g = 0; g < m; g++) {
      const s2p = isFinite(d0)
        ? (d0 * s0sq + df * s2[g]) / (d0 + df)
        : s2[g];
      s2post[g] = s2p;
      const se = Math.sqrt(Math.max(s2p, 1e-12) * cFactor);
      const t = se > 0 ? logFC[g] / se : 0;
      tStat[g] = t;
      pVal[g] = tTail(t, dfTotal);
    }
    const padj = bh(pVal);
    const aveExpr = e.ids.map((_, g) => {
      let s = 0;
      for (let j = 0; j < n; j++) s += cols[j][g];
      return s / n;
    });

    const out = e.ids.map((id, g) => ({
      id, logFC: logFC[g], AveExpr: aveExpr[g], t: tStat[g],
      PValue: pVal[g], adjPVal: padj[g], s2: s2[g], s2post: s2post[g],
    }));
    out.sort((a, b) => a.PValue - b.PValue);

    return {
      rows: out,
      meta: {
        nGenes: m, nSamples: n, design: levels[0] + ' vs ' + levels[1],
        nCase, nCtrl, df, d0: isFinite(d0) ? d0 : null,
        s0sq, log2: !!P.log2, normalize: !!P.normalize, weights: !!P.weights,
        up: out.filter((r) => r.adjPVal < 0.05 && r.logFC > 0).length,
        down: out.filter((r) => r.adjPVal < 0.05 && r.logFC < 0).length,
      },
    };
  }

  function toCsv(res) {
    const head = 'ID,logFC,AveExpr,t,P.Value,adj.P.Val';
    return [head].concat(res.rows.map((r) => [
      r.id, r.logFC.toFixed(6), r.AveExpr.toFixed(6), r.t.toFixed(6),
      r.PValue.toExponential(4), r.adjPVal.toExponential(4),
    ].join(','))).join('\n');
  }

  /* 导出为 Excel 可直接打开的 .xls（HTML 表格，比手写 xlsx 稳） */
  function toXls(res) {
    const head = ['ID', 'logFC', 'AveExpr', 't', 'P.Value', 'adj.P.Val'];
    const body = res.rows.map((r) => [r.id, r.logFC, r.AveExpr, r.t, r.PValue, r.adjPVal]);
    const esc = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;');
    return '<html xmlns:x="urn:schemas-microsoft-com:office:excel"><head><meta charset="utf-8"></head><body>'
      + '<table border="1"><tr>' + head.map((h) => '<th>' + h + '</th>').join('') + '</tr>'
      + body.map((row) => '<tr>' + row.map((v) => '<td>' + esc(v) + '</td>').join('') + '</tr>').join('')
      + '</table></body></html>';
  }

  root.LM = { analyze, toCsv, toXls, digamma, trigamma, tTail, bh, quantileNormalize };
})(typeof window !== 'undefined' ? window : globalThis);
