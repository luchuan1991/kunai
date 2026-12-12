/* 转录组内核自测：node webapp/tests/tr_engine_selftest.js
 *
 * 重点：差异方向、padj 与 p 的关系、富集是否能把植入的通路捞回来、
 * ssGSEA 的标准化、GSEA 的 p 边界，以及「只有一组」「没有显著基因」的报错。
 */
'use strict';

const path = require('path');
const E = require(path.join(__dirname, '..', 'static', 'assets', 'tr_engine.js'));

let failed = 0;
function ok(cond, msg) {
  if (cond) { console.log('ok   ' + msg); return; }
  failed++;
  console.error('FAIL ' + msg);
}
const near = (a, b, tol) => Math.abs(a - b) <= tol;

// ---- 1. 解析 ----
const m = E.parseExpr(E.demoExpr());
ok(m.nG > 500 && m.nS === 24, '示例矩阵 ' + m.nG + ' 基因 × ' + m.nS + ' 样本');
ok(m.levels.join(',') === 'Control,TreatA,TreatB', '分组推断：' + m.levels.join(','));

let threw = false;
try { E.parseExpr('Gene\tA\nTP53\t1\n'); } catch (e) { threw = true; }
ok(threw, '样本不足 2 个应报错');

// ---- 2. 差异分析 ----
const de = E.diff(m, 'Control', 'TreatA');
ok(de.contrast === 'TreatA vs Control', '对比标签：' + de.contrast);
ok(de.nRef === 8 && de.nAlt === 8, '每组样本数 8/8');
const cdk2 = de.rows.find((r) => r.gene === 'CDK2');
ok(cdk2 && cdk2.log2FC > 1, '植入上调的 CDK2 log2FC = ' + (cdk2 ? cdk2.log2FC.toFixed(2) : '—'));
const cd8a = de.rows.find((r) => r.gene === 'CD8A');
ok(cd8a && cd8a.log2FC < -1, '植入下调的 CD8A log2FC = ' + (cd8a ? cd8a.log2FC.toFixed(2) : '—'));
ok(de.rows.every((r) => (r.padj + 1e-12) >= r.p), 'padj ≥ p');
ok(near(E.tTwoSided(2.0, 10), 0.0734, 0.001), 't 双侧 p（t=2, df=10）≈ 0.0734，实际 '
  + E.tTwoSided(2.0, 10).toFixed(4));

const sig = E.sigGenes(de, { lfc: 1, q: 0.05 });
ok(sig.length > 20, '显著基因 ' + sig.length + ' 个');

threw = false;
try {
  const one = E.parseExpr('Gene\tA1\tA2\tA3\nTP53\t1\t2\t3\nEGFR\t2\t3\t4\nMYC\t3\t4\t5\n');
  E.diff(one, 'A', null);
} catch (e) { threw = true; }
ok(threw, '只有 1 个分组时差异分析报错');

// ---- 3. 富集 ----
const en = E.enrichment(de, E.PATHWAYS, { lfc: 1, q: 0.05 });
ok(en.rows.length >= 3, '富集命中 ' + en.rows.length + ' 条通路');
const topTerms = en.rows.slice(0, 4).map((r) => r.term).join('|');
ok(/细胞周期|氧化磷酸化/.test(topTerms), '植入的上调通路出现在前 4：' + topTerms);
ok(en.rows.every((r) => r.count <= r.size && r.geneRatio <= 1), '命中数不超过通路大小');
ok(en.rows.every((r) => (r.padj + 1e-12) >= r.p), '富集 padj ≥ p');
ok(near(E.hypergeom(3, 3, 3, 10), 1 / 120, 1e-9), '超几何边界：3/3 命中 3/10 背景 = 1/120');

threw = false;
try { E.enrichment(de, E.PATHWAYS, { lfc: 10, q: 0.001 }); } catch (e) { threw = true; }
ok(threw, '没有显著基因时富集给出明确错误');

// ---- 4. ssGSEA ----
const ss = E.ssgsea(m, E.PATHWAYS);
ok(ss.terms.length === 10 && ss.samples.length === 24, 'ssGSEA 维度 24 × 10');
ok(ss.z.every((row) => near(row.reduce((a, b) => a + b, 0), 0, 1e-6)), '每个通路跨样本 z 分数均值为 0');
const ci = ss.terms.indexOf('细胞周期 Cell cycle');
const treatAIdx = ss.samples.map((s, i) => (/^TreatA/.test(s) ? i : -1)).filter((i) => i >= 0);
const ctrlIdx = ss.samples.map((s, i) => (/^Control/.test(s) ? i : -1)).filter((i) => i >= 0);
const meanA = treatAIdx.reduce((a, i) => a + ss.z[ci][i], 0) / treatAIdx.length;
const meanC = ctrlIdx.reduce((a, i) => a + ss.z[ci][i], 0) / ctrlIdx.length;
ok(meanA > meanC, 'TreatA 的细胞周期评分高于 Control（' + meanA.toFixed(2) + ' vs ' + meanC.toFixed(2) + '）');

// ---- 5. GSEA ----
const gs = E.gsea(de, E.PATHWAYS, { perms: 100 });
ok(gs.terms.length >= 3, 'GSEA 返回 ' + gs.terms.length + ' 条通路');
ok(gs.terms.every((t, i) => i === 0 || gs.terms[i - 1].nes >= t.nes), 'NES 降序');
ok(gs.terms.every((t) => t.p >= 1 / 101 && t.p <= 1), 'p 在置换下界之上');
ok(gs.terms[0].term.indexOf('细胞周期') >= 0 || gs.terms[0].nes > 1.5, '最强通路是细胞周期或 NES>1.5（' + gs.terms[0].term + '）');

// ---- 6. 绘图 ----
const multi = E.diffMulti(m, 'Control');
const figs = {
  火山图: E.figVolcano(de, {}),
  多组火山: E.figVolcanoMulti(multi, {}),
  差异条形: E.figDiffBar(multi, {}),
  差异气泡: E.figDiffBubble(de, {}),
  热图: E.figHeatmap(m, de, {}),
  ssGSEA热图: E.figSsGsea(m, ss, {}),
  GSEA曲线: E.figGsea(gs, {}),
  富集气泡: E.figEnrichBubble(en, {}),
  富集圈图: E.figEnrichCircle(en, {}),
  富集网络: E.figEnrichNetwork(en, {}),
  富集和弦: E.figEnrichChord(en, {}),
  相关弦图: E.figCorrChord(m, E.PATHWAYS['细胞周期 Cell cycle'], E.PATHWAYS['凋亡 Apoptosis'], {}).svg,
};
Object.keys(figs).forEach((k) => ok(figs[k].indexOf('<svg') === 0 && figs[k].length > 800, '绘图 ' + k + '（' + figs[k].length + ' 字符）'));

const cc = E.figCorrChord(m, E.PATHWAYS['细胞周期 Cell cycle'], E.PATHWAYS['凋亡 Apoptosis'], {});
ok(cc.pairs.every((p) => Math.abs(p.r) >= 0.6), '相关弦图只保留 |r| ≥ 0.6');

console.log(failed ? '\n' + failed + ' 项失败' : '\n全部通过');
process.exit(failed ? 1 : 0);
