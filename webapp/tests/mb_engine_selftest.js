/* 微生物生信内核自测：node webapp/tests/mb_engine_selftest.js
 *
 * 为什么用 Node 而不是 pytest
 * --------------------------
 * 被测的是 `static/assets/mb_engine.js`（浏览器脚本，无构建、无 import），
 * Node 能直接 require 它；用 Python 测只能测文件存在，测不到数值。
 * 这里挑的是「错了会静默出错」的地方：归一化方向、PCoA 解释率范围、
 * 置换检验的 p 边界、抽平后深度是否一致、Newick 容错。
 */
'use strict';

const path = require('path');
const E = require(path.join(__dirname, '..', 'static', 'assets', 'mb_engine.js'));

let failed = 0;
function ok(cond, msg) {
  if (cond) { console.log('ok   ' + msg); return; }
  failed++;
  console.error('FAIL ' + msg);
}
const near = (a, b, tol) => Math.abs(a - b) <= tol;

// ---- 1. 读表 ----
const demo = E.demoOtu();
const csv = ['OTU ID,Taxonomy,' + demo.samples.join(',')]
  .concat(demo.ids.map((id, i) => [id, demo.taxa[i]].concat(demo.mat[i]).join(','))).join('\n');
const t = E.parseOtu(csv);
ok(t.nF === 72 && t.nS === 18, '示例表往返解析 72×18（实际 ' + t.nF + '×' + t.nS + '）');
ok(/^Bacteria/.test(t.taxa[0]), '识别出分类注释列');

const transposed = [['Sample'].concat(t.ids).join('\t')]
  .concat(t.samples.map((s, si) => [s].concat(t.ids.map((_, f) => t.mat[f][si])).join('\t'))).join('\n');
const tt = E.parseOtu(transposed);
ok(tt.nF === 72 && tt.nS === 18, '转置表自动识别（实际 ' + tt.nF + '×' + tt.nS + '）');

const g = E.deriveGroups(t.samples);
ok(g.levels.join(',') === 'CK,A,B', '样本名前缀推断分组：' + g.levels.join(','));

// ---- 2. 预处理 ----
const fr = E.filterFeatures(t, { minPrev: 0.3, minRel: 0.0005 });
ok(fr.summary.after > 0 && fr.summary.after <= 72, '过滤后保留 ' + fr.summary.after + ' 个特征');
const rr = E.rarefy(t, { depth: 5000, seed: 1 });
const colSums = rr.table.samples.map((_, s) => rr.table.ids.reduce((a, __, f) => a + rr.table.mat[f][s], 0));
ok(colSums.every((v) => v === 5000), '抽平后每列深度都是 5000');

// ---- 3. α 多样性：解析解校验 ----
const flat = { ids: [0, 1, 2, 3, 4, 5, 6, 7].map((i) => 'x' + i), taxa: [], samples: ['s1'], nF: 8, nS: 1, depth: [80], mat: new Array(8).fill([10]) };
const a1 = E.alpha(flat, { s1: 'g' })[0];
ok(near(a1.shannon, Math.log(8), 1e-9), '均匀群落 Shannon = ln8');
ok(near(a1.pielou, 1, 1e-9), '均匀群落 Pielou = 1');
ok(near(a1.simpson, 1 - 1 / 8, 1e-9), '均匀群落 Simpson = 1-1/S');

// ---- 4. β 多样性 / 排序 ----
const dist = E.distance(t, 'bray');
ok(dist.D[0][0] === 0 && dist.D[0][1] === dist.D[1][0], 'Bray-Curtis 对称且对角为 0');
const pc = E.pcoa(dist.D, 2);
const ex = pc.explained[0] + pc.explained[1];
ok(ex > 0 && ex <= 1 + 1e-9, 'PCoA 前两轴解释率合计 ' + (ex * 100).toFixed(1) + '%');

// ---- 5. 置换检验：构造数据必须显著，且 p 有下界 ----
const pm = E.permanova(dist.D, g.groups, { samples: t.samples, perms: 499, seed: 3 });
ok(pm.F > 1 && pm.r2 > 0 && pm.r2 < 1, 'PERMANOVA F=' + pm.F.toFixed(2) + ' R²=' + pm.r2.toFixed(2));
ok(pm.p >= 1 / 500 && pm.p <= 1, 'PERMANOVA p 在置换下界之上：' + pm.p);
const an = E.anosim(dist.D, g.groups, { samples: t.samples, perms: 499, seed: 3 });
ok(an.R > 0 && an.R <= 1, 'ANOSIM R=' + an.R.toFixed(2) + ' p=' + an.p);

// ---- 6. 环境因子：两种摆法都能读 ----
const envRows = 'Sample\tpH\tTN\n' + t.samples.map((s, i) => s + '\t' + (6.5 + i % 3) + '\t' + (1 + i % 4)).join('\n');
const e1 = E.envMatrix(envRows, t.samples);
ok(e1.factors.join(',') === 'pH,TN', '环境表（行=样本）解析：' + e1.factors.join(','));
const e2 = E.envMatrix(E.demoEnv(t.samples), t.samples);
ok(e2.factors.length === 4, '环境表（行=因子）解析：' + e2.factors.join(','));
const ec = E.envCorrelation(t, e2, { topN: 8 });
ok(ec.rows.length === 8 && ec.rows[0].cells.length === 4, '相关矩阵 8×4');
ok(ec.rows.some((r) => r.cells.some((c) => c.r !== ec.rows[0].cells[0].r)), '不同物种的相关系数不应完全相同');

// ---- 7. LEfSe / PLS-DA ----
const lf = E.lefse(t, g.groups, { minRel: 0.0005, minEffect: 1, alpha: 0.05 });
ok(lf.rows.length > 0, 'LEfSe-like 命中 ' + lf.rows.length + ' 个分类单元');
ok(lf.rows.every((r) => Math.abs(r.effect) < 12), '效应量没有被零值比值放大到离谱');
const pl = E.plsda(t, g.groups, { comps: 2 });
ok(pl.components === 2 && pl.scores.every((s) => isFinite(s[0])), 'PLS-DA 两成分得分有限');

// ---- 8. 组成 / 曲线 / 花瓣 / 网络 ----
const comp = E.composition(t, 'phylum', { topN: 5 });
ok(near(comp.rows.reduce((s, r) => s + r.values[0], 0), 1, 1e-9), '门水平组成按样本归一');
const rank = E.rankAbundance(t, g.groups);
ok(rank.curves.length === 3 && rank.curves[0].values.length > 10, '丰度等级曲线 3 条');
const rare = E.rarefaction(t, g.groups, { steps: 8 });
ok(rare.perSample[0].y[7] > 5, '稀疏化曲线终点 ' + rare.perSample[0].y[7].toFixed(1));
const fl = E.flower(t, g.groups);
ok(fl.core > 0 && fl.perGroup.every((p) => p.unique > 0), '核心 ' + fl.core + '，各组特有 ' + fl.perGroup.map((p) => p.unique).join('/'));
const net = E.network(t, g.groups, { topN: 24, minR: 0.5, alpha: 0.1, maxEdges: 80 });
ok(net.nodes.length === 24 && net.edges.length > 0, '网络 节点 ' + net.nodes.length + ' 边 ' + net.edges.length);

// ---- 9. Newick ----
const tr = E.parseNewick(E.demoNewick());
const lay = E.treeLayout(tr);
ok(lay.nLeaves === 12, 'Newick 叶节点 ' + lay.nLeaves);
let threw = false;
try { E.parseNewick('((a,b)'); } catch (e) { threw = true; }
ok(threw, 'Newick 括号不匹配应报错');

// ---- 10. 每种图都能出 SVG ----
const figs = {
  组成: E.figComposition(comp, t.samples, g.groups),
  丰度等级: E.figRank(rank),
  稀疏化: E.figRarefaction(rare, g),
  α箱线: E.figAlphaBox(E.alpha(t, g.groups), g.levels, 'shannon', 'Shannon'),
  β热图: E.figBetaHeat(dist, t.samples, g.groups, { levels: g.levels }),
  PCoA: E.figPCoA(pc, t.samples, g.groups, {}),
  花瓣图: E.figFlower(fl),
  矩形树: E.figTree(tr, { colorOf: () => '#4C72B0' }),
  环形树: E.figTree(tr, { circular: true, colorOf: () => '#55A868' }),
  网络: E.figNetwork(net),
  LEfSe: E.figLefse(lf),
  PLS: E.figPLS(pl),
  环境热图: E.figEnvHeat(ec),
  条形: E.figBars([{ label: 'a', value: 3 }, { label: 'b', value: 7 }]),
};
Object.keys(figs).forEach((k) => {
  ok(figs[k].indexOf('<svg') === 0 && figs[k].length > 500, '绘图 ' + k + '（' + figs[k].length + ' 字符）');
});

console.log(failed ? '\n' + failed + ' 项失败' : '\n全部通过');
process.exit(failed ? 1 : 0);
