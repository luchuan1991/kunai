/* 组学内核自测：node webapp/tests/om_engine_selftest.js
 *
 * 覆盖蛋白/代谢/甲基化三种矩阵的差异检验、PCA/PLS-DA、代谢通路富集、PPI 解析，
 * 以及最容易错的一处：从样本名推分组时不能把组名末尾的 r 当重复标记。
 */
'use strict';

const path = require('path');
const E = require(path.join(__dirname, '..', 'static', 'assets', 'om_engine.js'));

let failed = 0;
function ok(cond, msg) {
  if (cond) { console.log('ok   ' + msg); return; }
  failed++;
  console.error('FAIL ' + msg);
}
const near = (a, b, tol) => Math.abs(a - b) <= tol;

// ---- 0. 分组推断的回归测试 ----
const g1 = E.deriveGroups(['Tumor1', 'Tumor2', 'Normal1', 'Normal2']).groups;
ok(g1.Tumor1 === 'Tumor', 'Tumor1 → Tumor（不能剥成 Tumo）');
const g2 = E.deriveGroups(['HER2_1', 'HER2_2']).groups;
ok(g2.HER2_1 === 'HER2', 'HER2_1 → HER2');
const g3 = E.deriveGroups(['CK_rep1', 'CK_rep2', 'CK_rep3']).groups;
ok(g3.CK_rep1 === 'CK', 'CK_rep1 → CK');
const g4 = E.deriveGroups(['TreatA1', 'Control1']).groups;
ok(g4.TreatA1 === 'TreatA', 'TreatA1 → TreatA');

// ---- 1. 蛋白组 ----
const prot = E.parseMatrix(E.demoProt());
ok(prot.nF === 200 && prot.nS === 12, '蛋白矩阵 ' + prot.nF + ' × ' + prot.nS);
ok(prot.levels.join(',') === 'Control,Treat', '蛋白分组');
const dP = E.diff(prot, 'Control', 'Treat');
ok(dP.contrast === 'Treat vs Control', '对比标签');
const sigP = E.sigRows(dP, { delta: 1, q: 0.05 });
ok(sigP.length >= 20, '差异蛋白 ' + sigP.length + ' 个（植入 30 个）');
ok(dP.rows.every((r) => (r.padj + 1e-12) >= r.p), 'padj ≥ p');
ok(near(E.tTwoSided(2.0, 10), 0.0734, 0.001), 't 分布双侧 p 校验');

// ---- 2. 代谢组 ----
const meta = E.parseMatrix(E.demoMeta());
ok(meta.levels.join(',') === 'Control,Model,Drug', '代谢组 3 组');
const dM = E.diff(meta, 'Control', 'Model');
const en = E.enrichment(dM, E.META_PATHWAYS, { delta: 1, q: 0.05 });
ok(en.rows.length >= 2, '富集命中 ' + en.rows.length + ' 条通路');
const topTerms = en.rows.slice(0, 3).map((r) => r.term).join('|');
ok(/糖酵解|三羧酸循环|脂肪酸/.test(topTerms), '植入的通路出现在前 3：' + topTerms);
ok(en.rows.every((r) => r.count <= r.size), '命中数不超过通路大小');

// ---- 3. 甲基化 ----
const meth = E.parseMatrix(E.demoMethyl());
ok(meth.levels.join(',') === 'Normal,Tumor', '甲基化分组（原先会剥成 Tumo）');
const dG = E.diff(meth, 'Normal', 'Tumor', { scale: 'beta' });
ok(dG.scale === 'beta', '差异结果带 beta 标记');
const sigG = E.sigRows(dG, { delta: 0.1, q: 0.05 });
ok(sigG.length >= 30, '差异甲基化位点 ' + sigG.length + ' 个（植入 40 个）');
ok(dG.rows.every((r) => Math.abs(r.delta) <= 1), 'Δβ 在 [-1,1] 之间');
ok(sigG.every((r) => Math.abs(r.delta) >= 0.1), 'Δβ 阈值生效');

// ---- 4. 降维 ----
const pc = E.pca(meta);
ok(pc.explained.every((v) => v >= 0 && v <= 1), 'PCA 解释率在 [0,1]');
ok(pc.coords.every((c) => isFinite(c[0]) && isFinite(c[1])), 'PCA 坐标有限');
const pl = E.plsda(meta);
ok(pl.scores[0].length === 2 && pl.explained.length === 2, 'PLS-DA 两个成分');

// ---- 5. 图形 ----
const figs = {
  火山: E.figVolcano(dM, {}),
  甲基化火山: E.figVolcano(dG, {}),
  热图: E.figHeatmap(meta, dM.rows, { top: 20 }),
  PCA: E.figScores(pc.coords, pc.explained, meta, {}),
  PLS: E.figScores(pl.scores, pl.explained, meta, { title: 'PLS-DA' }),
  PPI: E.figPpi(E.parseEdges(E.demoEdges()), {}),
  富集: E.figEnrich(en, {}),
  流程: E.figMlFlow(),
};
Object.keys(figs).forEach((k) => ok(figs[k].indexOf('<svg') === 0 && figs[k].length > 800, '绘图 ' + k + '（' + figs[k].length + ' 字符）'));

// ---- 6. 边界 ----
let threw = false;
try {
  const one = E.parseMatrix('F\tA1\tA2\tA3\nX1\t1\t2\t3\nX2\t2\t3\t4\nX3\t3\t4\t5\nX4\t4\t5\t6\nX5\t5\t6\t7\n');
  E.diff(one, 'A', null);
} catch (e) { threw = true; }
ok(threw, '只有 1 组时差异分析报错');

threw = false;
try { E.parseEdges('onlyonecolumn\n'); } catch (e) { threw = true; }
ok(threw, '互作表只有一列时报错');

threw = false;
try { E.enrichment(dM, E.META_PATHWAYS, { delta: 10, q: 0.001 }); } catch (e) { threw = true; }
ok(threw, '没有差异代谢物时富集报错');

const edges = E.parseEdges(E.demoEdges());
ok(edges.length > 20 && edges[0].a === 'TP53', '互作表解析 ' + edges.length + ' 条边，跳表头');

console.log(failed ? '\n' + failed + ' 项失败' : '\n全部通过');
process.exit(failed ? 1 : 0);
