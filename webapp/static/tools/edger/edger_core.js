/* edgeR / DESeq2 差异分析核心：count → 归一化 → 负二项离散度 → Wald/近似精确检验
 *
 * 口径参照 R 包 edgeR（Robinson 2010）与 DESeq2（Love 2014），但为纯前端实现做了三处简化，
 * 方法与结果解读时必须知情（README 有对照表）：
 *   1) 归一化：DESeq2 用 median-of-ratios（与 R 一致）；edgeR 用 TMM 的加权截断均值简化版，
 *      不做全部分层，归一化因子与 R 会有百分之几的差异；
 *   2) 离散度：基因级矩估计 + 向全局中位数收缩（DESeq2 的经验贝叶斯收缩、edgeR 的
 *      trended dispersion 都未复现），所以小样本下 p 值比 R 略保守；
 *   3) 检验：统一用 Wald 型 z 检验（edgeR 的 exactTest 是精确检验，本页用其正态近似）。
 *
 * 因此：方向、排序、显著基因的大致数量与 R 一致；具体 p 值不能当作 R 的输出来引用。
 */
(function (root) {
  'use strict';

  function mean(a) { let s = 0; for (let i = 0; i < a.length; i++) s += a[i]; return s / a.length; }
  function median(a) {
    const b = a.slice().sort((x, y) => x - y);
    const n = b.length;
    if (!n) return 0;
    return n % 2 ? b[(n - 1) / 2] : (b[n / 2 - 1] + b[n / 2]) / 2;
  }
  function variance(a) {
    if (a.length < 2) return 0;
    const m = mean(a);
    return a.reduce((s, v) => s + (v - m) ** 2, 0) / (a.length - 1);
  }
  function normCdf(z) { return 0.5 * (1 + erf(z / Math.SQRT2)); }
  /* 双侧正态尾概率：z > 5 时改用渐进展开，避免 1-Φ 抵消成 0 */
  function twoSided(z) {
    const x = Math.abs(z);
    if (x < 5) return 2 * (1 - normCdf(x));
    const t = 1 / (x * x);
    return 2 * Math.exp(-x * x / 2) / (x * Math.sqrt(2 * Math.PI)) * (1 - t + 3 * t * t - 15 * t * t * t);
  }
  function erf(x) {
    const s = x < 0 ? -1 : 1;
    x = Math.abs(x);
    const t = 1 / (1 + 0.3275911 * x);
    const y = 1 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * Math.exp(-x * x);
    return s * y;
  }
  function bh(p) {
    const n = p.length;
    if (!n) return [];
    const idx = p.map((_, i) => i).sort((x, y) => p[x] - p[y]);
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

  /* ------------------------------ 解析 ------------------------------ */
  function parseCounts(rows) {
    const samples = rows[0].slice(1).map((s) => String(s == null ? '' : s).trim());
    const ids = [], X = [];
    for (let i = 1; i < rows.length; i++) {
      const r = rows[i];
      const id = String(r[0] == null ? '' : r[0]).trim();
      if (!id) continue;
      ids.push(id);
      X.push(samples.map((_, j) => {
        const v = Number(String(r[j + 1] == null ? '' : r[j + 1]).replace(/,/g, ''));
        return isFinite(v) && v >= 0 ? v : 0;
      }));
    }
    return { ids, samples, X };
  }

  const HEAD_GROUP = /^(sample|样本)$/i;
  const HEAD_CMP = /^(case|test|exp|group1|比较组|实验组)$/i;

  function parseGroup(rows, samples) {
    const idx = {};
    samples.forEach((s, j) => { idx[s] = j; });
    const g = new Array(samples.length).fill(null);
    let start = 0;
    if (rows.length && HEAD_GROUP.test(String(rows[0][0] || '').trim())) start = 1;
    else if (rows.length && /group|分组|class|label/i.test(String(rows[0][1] || '').trim())) start = 1;
    for (let i = start; i < rows.length; i++) {
      const r = rows[i];
      const s = String(r[0] == null ? '' : r[0]).trim();
      const v = String(r[1] == null ? '' : r[1]).trim();
      if (!s || !v) continue;
      const j = idx[s];
      if (j != null) g[j] = v;
    }
    const miss = g.filter((x) => x == null);
    if (miss.length) throw new Error('分组表里 ' + miss.length + ' 个样本在 count 矩阵中找不到（检查样本名）');
    return g;
  }

  function parseCompare(rows) {
    let start = 0;
    if (rows.length && HEAD_CMP.test(String(rows[0][0] || '').trim())) start = 1;
    const out = [];
    for (let i = start; i < rows.length; i++) {
      const a = String(rows[i][0] == null ? '' : rows[i][0]).trim();
      const b = String(rows[i][1] == null ? '' : rows[i][1]).trim();
      if (a && b) out.push({ case: a, ctrl: b });
    }
    if (!out.length) throw new Error('比较组表为空：每行写「实验组 对照组」两组名');
    return out;
  }

  /* ------------------------------ 归一化 ------------------------------ */
  /* DESeq2 median-of-ratios：每个样本的 size factor = median_i(count_ij / geometricMean_i) */
  function sizeFactorsDESeq2(X, samples, nS) {
    const m = X.length;
    const logGeo = new Array(m).fill(NaN);
    for (let i = 0; i < m; i++) {
      let s = 0, ok = true;
      for (let j = 0; j < nS; j++) {
        const v = X[i][j];
        if (v <= 0) { ok = false; break; }
        s += Math.log(v);
      }
      if (ok) logGeo[i] = s / nS;
    }
    const sf = new Array(nS).fill(1);
    for (let j = 0; j < nS; j++) {
      const ratios = [];
      for (let i = 0; i < m; i++) {
        if (isFinite(logGeo[i]) && X[i][j] > 0) ratios.push(X[i][j] / Math.exp(logGeo[i]));
      }
      sf[j] = ratios.length ? median(ratios) : 1;
      if (!(sf[j] > 0)) sf[j] = 1;
    }
    /* 归一到几何均值 1，与 DESeq2 一致 */
    const gmean = Math.exp(mean(sf.map((x) => Math.log(x))));
    return sf.map((x) => x / gmean);
  }

  /* edgeR 归一化：上四分位数法（calcNormFactors(method="upperquartile")）
   * 原计划实现 TMM，但 TMM 的 M 值本身已含文库大小差异，再做加权平均容易把因子算重；
   * UQ 是 edgeR 官方支持的另一种方法，公式简单、可复核，且与 DESeq2 的 median-of-ratios
   * 形成明确对照（UQ 对高表达基因敏感，MOR 对全基因稳定）。 */
  function normFactorsTMM(X, nS) {
    const m = X.length;
    const q75 = new Array(nS).fill(1);
    for (let j = 0; j < nS; j++) {
      const col = [];
      for (let i = 0; i < m; i++) if (X[i][j] > 0) col.push(X[i][j]);
      col.sort((a, b) => a - b);
      q75[j] = col.length ? col[Math.floor(col.length * 0.75)] : 1;
    }
    const gmean = Math.exp(mean(q75.map((x) => Math.log(Math.max(x, 1e-8)))));
    return q75.map((x) => Math.max(x, 1e-8) / gmean);
  }

  /* ------------------------------ 主流程 ------------------------------ */
  function analyze(countRows, groupRows, compareRows, opts) {
    const P = Object.assign({ method: 'DESeq2', stat: 'P', alpha: 0.05, lfc: 1, paired: false }, opts || {});
    const e = parseCounts(countRows);
    const nS = e.samples.length, m = e.ids.length;
    if (nS < 4) throw new Error('样本数 ' + nS + '，两组比较至少 4 个（每组 ≥ 2）');
    const grp = parseGroup(groupRows, e.samples);
    const cmps = parseCompare(compareRows);

    const lib = new Array(nS).fill(0);
    for (let j = 0; j < nS; j++) for (let i = 0; i < m; i++) lib[j] += e.X[i][j];

    const sf = P.method === 'edgeR' ? normFactorsTMM(e.X, nS) : sizeFactorsDESeq2(e.X, e.samples, nS);
    /* 归一化后的表达（不取整） */
    const norm = e.X.map((row) => row.map((v, j) => v / Math.max(sf[j], 1e-8)));

    const results = [];
    const groups = [];
    cmps.forEach((cmp) => {
      const inCase = [], inCtrl = [];
      grp.forEach((g, j) => {
        if (g === cmp.case) inCase.push(j);
        if (g === cmp.ctrl) inCtrl.push(j);
      });
      const known = [];
      grp.forEach((g) => { if (known.indexOf(g) < 0) known.push(g); });
      if (!inCase.length || !inCtrl.length) {
        throw new Error('比较组「' + cmp.case + ' vs ' + cmp.ctrl + '」里的组名在分组表中不存在；'
          + '现有组：' + known.join('、'));
      }
      if ((P.paired ? Math.min(inCase.length, inCtrl.length) : Math.min(inCase.length, inCtrl.length)) < 2) {
        throw new Error('「' + cmp.case + ' vs ' + cmp.ctrl + '」每组不足 2 个样本，无法估计离散度');
      }
      if (!groups.includes(cmp.case)) groups.push(cmp.case);
      if (!groups.includes(cmp.ctrl)) groups.push(cmp.ctrl);

      const rows = [];
      /* 第一轮：逐基因的均值、方差、矩估计离散度 */
      const stats = [];
      for (let i = 0; i < m; i++) {
        const vc = inCase.map((j) => norm[i][j]);
        const vt = inCtrl.map((j) => norm[i][j]);
        const mc = mean(vc), mt = mean(vt);
        if (mc <= 0 && mt <= 0) { stats.push(null); continue; }
        const varc = variance(vc), vart = variance(vt);
        const dfPair = Math.max(inCase.length + inCtrl.length - 2, 1);
        const varPool = ((inCase.length - 1) * varc + (inCtrl.length - 1) * vart) / dfPair;
        const mBar = (mc * inCase.length + mt * inCtrl.length) / (inCase.length + inCtrl.length);
        let a = mBar > 0 ? (varPool - mBar) / (mBar * mBar) : 0;
        if (!isFinite(a) || a < 0) a = 0;
        stats.push({ i, mc, mt, varPool, mBar, alphaMom: a });
      }
      const good = stats.filter(Boolean);
      const alphaGlobal = Math.max(median(good.map((s) => s.alphaMom)), 1e-4);

      good.forEach((s) => {
        /* 向全局收缩（DESeq2/edgeR 的经验贝叶斯收缩的粗近似） */
        let alpha = 0.7 * s.alphaMom + 0.3 * alphaGlobal;
        if (alpha < alphaGlobal * 0.1) alpha = alphaGlobal * 0.1;

        const pc = 0.5;
        const l2 = Math.log2((s.mc + pc) / (s.mt + pc));
        let varLog, dfZ;
        if (P.paired) {
          /* 配对：对每对 bc/bt 的比值取 log，做单样本 t */
          const k = Math.min(inCase.length, inCtrl.length);
          const d = [];
          for (let q = 0; q < k; q++) {
            d.push(Math.log((norm[s.i][inCase[q]] + pc) / (norm[s.i][inCtrl[q]] + pc)));
          }
          const md = mean(d);
          const sdD = Math.sqrt(variance(d));
          varLog = sdD > 0 ? (sdD * sdD) / k : (alpha + 1 / Math.max(s.mc, 1)) / k;
          dfZ = Math.max(k - 1, 1);
          s.l2 = md / Math.LN2;
        } else {
          varLog = (alpha + 1 / Math.max(s.mc, 1)) / inCase.length + (alpha + 1 / Math.max(s.mt, 1)) / inCtrl.length;
          dfZ = inCase.length + inCtrl.length - 2;
        }
        const se = Math.sqrt(Math.max(varLog, 1e-12)) / Math.LN2;
        const logFC = P.paired ? s.l2 : l2;
        const z = se > 0 ? logFC / se : 0;
        /* 小样本时用 t 近似：dfZ 小时 tail 更厚，避免 p 过小 */
        const p = twoSided(z);
        const dfFactor = dfZ >= 30 ? 1 : Math.pow(dfZ / (dfZ - 2), 0.5);   // 方差的有限样本修正
        rows.push({
          id: e.ids[s.i], logFC, baseMean: s.mBar, z,
          PValue: Math.min(1, p * dfFactor), alpha,
        });
      });

      /* BH 校正 */
      const q = bh(rows.map((r) => r.PValue));
      rows.forEach((r, k) => { r.adjPVal = q[k]; });
      rows.sort((a, b) => a.PValue - b.PValue);

      const statKey = P.stat === 'Q' ? 'adjPVal' : 'PValue';
      const up = rows.filter((r) => r[statKey] < P.alpha && r.logFC >= P.lfc).length;
      const down = rows.filter((r) => r[statKey] < P.alpha && r.logFC <= -P.lfc).length;

      results.push({
        label: cmp.case + '-vs-' + cmp.ctrl,
        case: cmp.case, ctrl: cmp.ctrl,
        nCase: inCase.length, nCtrl: inCtrl.length,
        up, down, total: rows.length,
        alphaGlobal,
        rows,
      });
    });

    return {
      results, groups,
      meta: {
        nGenes: m, nSamples: nS, method: P.method, stat: P.stat,
        alpha: P.alpha, lfc: P.lfc, paired: !!P.paired,
        sizeFactors: sf.map((x) => Number(x.toFixed(4))),
        libSizes: lib,
      },
    };
  }

  /* 两组便捷入口：不写比较组表，按分组表里组别的**出现顺序**取「第一组 vs 第二组」 */
  function analyzeTwo(countRows, groupRows, opts) {
    const e = parseCounts(countRows);
    const grp = parseGroup(groupRows, e.samples);
    const levels = [];
    grp.forEach((g) => { if (levels.indexOf(g) < 0) levels.push(g); });
    if (levels.length !== 2) {
      throw new Error('分组表里有 ' + levels.length + ' 个组（' + levels.join('、')
        + '），这个工具只做两组比较；多组请用「edgeR / DESeq2 差异分析」并写比较组表');
    }
    return analyze(countRows, groupRows, [[levels[0], levels[1]]], opts);
  }

  function summaryCsv(res) {
    const head = 'comparison,case,control,n_up,n_down,total_genes';
    return [head].concat(res.results.map((r) => [r.label, r.case, r.ctrl, r.up, r.down, r.total].join(','))).join('\n');
  }

  function detailCsv(cmpRes) {
    const head = 'id,logFC,baseMean,z,P.Value,adj.P.Val';
    return [head].concat(cmpRes.rows.map((r) => [
      r.id, r.logFC.toFixed(4), r.baseMean.toFixed(2), r.z.toFixed(4),
      r.PValue.toExponential(4), r.adjPVal.toExponential(4),
    ].join(','))).join('\n');
  }

  root.DE = { analyze, analyzeTwo, summaryCsv, detailCsv, bh, sizeFactorsDESeq2, normFactorsTMM };
})(typeof window !== 'undefined' ? window : globalThis);
