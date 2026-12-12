/* ssGSEA 核心：单样本基因集富集分数（Barbie 2009 / GSVA 口径）
 *
 * 对每个样本：
 *   1) 基因按表达量降序排；
 *   2) 对每个基因集，命中基因给 +1/k（k = 该集在本样本里命中的基因数），未命中给 −1/(N−k)；
 *   3) 累积成 running sum，取其**总和**为富集分数（注意：这是 ssGSEA 的算法，
 *      GSEA 的 ES 取的是最大偏离，两者不要混）。
 *
 * 与 GSVA::gsva(method="ssgsea", ssgsea.norm=TRUE) 的差异：本页输出原始累积和，
 * 不做跨基因集的标准化，所以**同一基因集的样本间可比，不同基因集之间不可直接比大小**。
 */
(function (root) {
  'use strict';

  function parseExpr(rows) {
    const samples = rows[0].slice(1).map((s) => String(s == null ? '' : s).trim());
    const genes = [], X = [];
    const seen = new Set();
    for (let i = 1; i < rows.length; i++) {
      const r = rows[i];
      const g = String(r[0] == null ? '' : r[0]).trim();
      if (!g) continue;
      const key = g.toUpperCase();
      if (seen.has(key)) continue;      // 重复基因只留第一次出现
      seen.add(key);
      genes.push(g);
      X.push(samples.map((_, j) => {
        const v = Number(String(r[j + 1] == null ? '' : r[j + 1]).replace(/,/g, ''));
        return isFinite(v) ? v : 0;
      }));
    }
    return { genes, samples, X };
  }

  /* gmt：每行 "setName<TAB>url<TAB>g1<TAB>g2…" */
  function parseGmt(text) {
    const out = [];
    String(text || '').replace(/^\ufeff/, '').split(/\r?\n/).forEach((line) => {
      if (!line.trim()) return;
      const c = line.split('\t').map((s) => s.trim());
      if (c.length < 4) return;
      const genes = c.slice(2).filter(Boolean);
      if (genes.length >= 3) out.push({ name: c[0], genes });
    });
    return out;
  }

  function score(expr, sets, opts) {
    const P = Object.assign({ minOverlap: 3, alpha: 0.75 }, opts || {});   // alpha=0 等权（Barbie 原版），0.75 为 GSVA 实现
    const genes = expr.genes, samples = expr.samples, X = expr.X;
    const nG = genes.length, nS = samples.length;

    const idx = {};
    genes.forEach((g, i) => { idx[g.toUpperCase()] = i; });

    const kept = [], dropped = [];
    sets.forEach((st) => {
      const hit = [], seen = new Set();
      (st.genes || []).forEach((g) => {
        const i = idx[String(g).toUpperCase()];
        if (i != null && !seen.has(i)) { seen.add(i); hit.push(i); }
      });
      if (hit.length < P.minOverlap) dropped.push({ name: st.name, overlap: hit.length });
      else kept.push({ name: st.name, size: (st.genes || []).length, rows: hit });
    });

    /* 每个样本的降序名次表：order[j][r] = 第 r 名的基因行号 */
    const order = samples.map((_, j) => genes.map((_, i) => i).sort((a, b) => X[b][j] - X[a][j]));

    const rows = kept.map((st) => {
      const inSet = new Uint8Array(nG);
      st.rows.forEach((i) => { inSet[i] = 1; });
      const k = st.rows.length;
      const pOut = 1 / Math.max(nG - k, 1);
      const values = [];
      for (let j = 0; j < nS; j++) {
        const ord = order[j];
        /* P_hit 按名次的 α 次幂加权（α=0 退化为等权，即 Barbie 原版） */
        const w = new Float64Array(nG);
        let wsum = 0;
        for (let r = 0; r < nG; r++) {
          if (inSet[ord[r]]) { w[r] = Math.pow(r + 1, P.alpha); wsum += w[r]; }
        }
        if (!(wsum > 0)) { values.push(0); continue; }
        let run = 0, sum = 0;
        for (let r = 0; r < nG; r++) {
          run += inSet[ord[r]] ? w[r] / wsum : -pOut;
          sum += run;
        }
        values.push(sum);
      }
      return { name: st.name, size: st.size, overlap: k, values };
    });

    return {
      samples, rows,
      meta: {
        nGenes: nG, nSamples: nS, nSets: (sets || []).length, nKept: kept.length,
        nDropped: dropped.length, minOverlap: P.minOverlap, alpha: P.alpha,
        dropped: dropped.slice(0, 30),
      },
    };
  }

  function toCsv(res) {
    const head = ['GeneSet'].concat(res.samples);
    return [head.join(',')].concat(res.rows.map((r) =>
      [r.name].concat(r.values.map((v) => v.toFixed(5))).join(','))).join('\n');
  }

  root.SG = { parseExpr, parseGmt, score, toCsv };
})(typeof window !== 'undefined' ? window : globalThis);
