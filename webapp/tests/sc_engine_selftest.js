/* 单细胞内核自测：node webapp/tests/sc_engine_selftest.js
 *
 * 重点测「错了会静默出错」的地方：组成比是否按样本归一、比例检验的自由度与 p、
 * 周期判定的总数守恒、点图对缺基因的处理、坐标列缺失的报错。
 */
'use strict';

const path = require('path');
const E = require(path.join(__dirname, '..', 'static', 'assets', 'sc_engine.js'));

let failed = 0;
function ok(cond, msg) {
  if (cond) { console.log('ok   ' + msg); return; }
  failed++;
  console.error('FAIL ' + msg);
}
const near = (a, b, tol) => Math.abs(a - b) <= tol;

// ---- 1. 示例数据与解析 ----
const m = E.parseCells(E.demoCells());
ok(m.n > 1000, '示例细胞数 ' + m.n);
ok(m.clusters.length === 8, '8 个亚群：' + m.clusters.join('/'));
ok(m.samples.length === 4 && m.groups.length === 2, '4 样本 / 2 组：' + m.samples.join(',') + ' | ' + m.groups.join(','));
ok(m.genes.length >= 40, '基因列 ' + m.genes.length + ' 个');
ok(m.columns.cluster === 'cluster' && m.columns.umap1 === 'UMAP1', '列识别正确');

// 最小宽表：只有必需列
const mini = 'cell,cluster,UMAP1,UMAP2\nc1,A,0,0\nc2,A,0.1,0.1\nc3,B,1,1\nc4,B,1.1,1.1\n'
  + Array.from({ length: 20 }, (_, i) => 'c' + (i + 5) + ',' + (i % 2 ? 'A' : 'B') + ',' + (i / 10) + ',' + (i / 20)).join('\n');
const mm = E.parseCells(mini);
ok(mm.samples.length === 1 && mm.samples[0] === 'all', '缺样本列时归为 all');
ok(mm.genes.length === 0, '没有数值列时不臆造基因');

// 缺关键列要报错
let threw = false;
try { E.parseCells('cell,UMAP1,UMAP2\na,0,0\nb,1,1\n'); } catch (e) { threw = true; }
ok(threw, '缺亚群列应报错');
threw = false;
try { E.parseCells('cell,cluster\na,A\nb,B\n'); } catch (e) { threw = true; }
ok(threw, '缺 UMAP 坐标应报错');

// ---- 2. 组成 ----
const comp = E.composition(m, 'sample');
ok(comp.rows.length === 4 && comp.clusters.length === 8, '组成矩阵 4 × 8');
ok(comp.frac.every((row) => near(row.reduce((a, b) => a + b, 0), 1, 1e-9)), '每个样本的亚群占比合计为 1');
ok(comp.totals.reduce((a, b) => a + b, 0) === m.n, '各样本细胞数合计等于总数');

// ---- 3. 比例比较 ----
const st = E.proportionStats(m);
ok(st.df === (8 - 1) * (2 - 1), '卡方自由度 (8-1)(2-1) = ' + st.df);
ok(st.p >= 0 && st.p <= 1, 'p 值范围 ' + st.p.toExponential(2));
ok(st.p < 0.05, '示例数据组间构成差异显著（p=' + st.p.toExponential(2) + '）');
ok(st.rows.every((r) => r.byGroup.every((b) => b.se >= 0)), 'SE 非负');
ok(near(E.chi2sf(3.841, 1), 0.05, 0.005), 'chi2sf(3.841,1) ≈ 0.05（' + E.chi2sf(3.841, 1).toFixed(3) + '）');

// ---- 4. 细胞周期 ----
const cc = E.cellCycle(m);
const total = cc.byPhase.G1 + cc.byPhase.S + cc.byPhase.G2M;
ok(total === m.n, '周期判定总数等于细胞数');
ok(cc.byPhase.S > 0 && cc.byPhase.G2M > 0, 'S / G2M 都有细胞：' + cc.byPhase.S + ' / ' + cc.byPhase.G2M);
ok(cc.sGenes.length >= 5 && cc.g2mGenes.length >= 5, '识别到 S ' + cc.sGenes.length + ' 个、G2M ' + cc.g2mGenes.length + ' 个标记');
ok(cc.byGroup.every((g) => near(g.G1 + g.S + g.G2M, 1, 1e-9)), '各组周期构成合计为 1');

// 缺周期基因时应报错而不是全判 G1
threw = false;
try { E.cellCycle(E.parseCells(mini)); } catch (e) { threw = true; }
ok(threw, '没有周期标记基因时给出明确错误');

// ---- 5. 丰度-表达 ----
const ab = E.abundanceExpr(m, 'CD3D');
ok(ab.points.length >= 8, '丰度-表达散点 ' + ab.points.length + ' 个格子');
ok(isFinite(ab.r) && Math.abs(ab.r) <= 1, 'Spearman ρ 合法 ' + ab.r.toFixed(3));

// ---- 6. 绘图 ----
const figs = {
  UMAP分群: E.figUmap(m, {}),
  基因表达UMAP: E.figUmap(m, { colorBy: 'expr', gene: 'CD3D' }),
  分面UMAP: E.figUmapFacet(m, { by: 'group' }),
  组成堆叠: E.figComposition(m, { by: 'sample' }),
  比例比较: E.figProportion(m).svg,
  气泡图: E.figBubble(m, {}),
  点图: E.figDotplot(m, ['CD3D', 'MS4A1', 'LYZ']),
  小提琴: E.figViolinGrid(m, ['CD3D', 'LYZ']),
  周期UMAP: E.figCellCycleUmap(m, cc),
  周期比较: E.figCellCycleBar(cc),
  流程: E.figPipeline(),
};
Object.keys(figs).forEach((k) => ok(figs[k].indexOf('<svg') === 0 && figs[k].length > 800, '绘图 ' + k + '（' + figs[k].length + ' 字符）'));

threw = false;
try { E.figDotplot(m, ['NOT_A_GENE']); } catch (e) { threw = true; }
ok(threw, '点图遇到不存在的基因应报错');

threw = false;
try { E.abundanceExpr(m, 'NOT_A_GENE'); } catch (e) { threw = true; }
ok(threw, '丰度-表达遇到不存在的基因应报错');

console.log(failed ? '\n' + failed + ' 项失败' : '\n全部通过');
process.exit(failed ? 1 : 0);
