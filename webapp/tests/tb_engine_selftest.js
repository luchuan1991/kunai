/* 肿瘤生信内核自测：node webapp/tests/tb_engine_selftest.js
 *
 * 只测「错了会静默出错」的地方：TMB 的分母、频谱的方向（互补归一）、
 * 共现矩阵的对称性、棒棒糖对缺失蛋白注释的处理、MAF 列名识别的报错。
 */
'use strict';

const path = require('path');
const E = require(path.join(__dirname, '..', 'static', 'assets', 'tb_engine.js'));

let failed = 0;
function ok(cond, msg) {
  if (cond) { console.log('ok   ' + msg); return; }
  failed++;
  console.error('FAIL ' + msg);
}
const near = (a, b, tol) => Math.abs(a - b) <= tol;

// ---- 1. 解析示例 MAF ----
const text = E.demoMafText();
const m = E.parseMaf(text);
ok(m.nS === 45 && m.nG >= 70, '示例队列 45 例 / ' + m.nG + ' 个基因');
ok(m.levels.join(',') === 'LU,BA,HE', '从样本名前缀识别亚型：' + m.levels.join(','));
ok(m.columns.sample === 'Tumor_Sample_Barcode' && m.columns.protein === 'HGVSp_Short', '列名识别正确');
ok(m.hasProtein && m.hasSubs, '含蛋白位置与碱基替换信息');
ok(m.stats.geneRows[0].gene === 'TP53', 'TP53 是最高频基因（' + Math.round(m.stats.geneRows[0].freq * 100) + '%）');

// ---- 2. TMB ----
const t30 = E.tmb(m, 30);
ok(t30.reduce((s, r) => s + r.n, 0) === m.nMutations, 'TMB 表的突变数合计等于记录数');
ok(t30.every((r) => near(r.tmb, r.n / 30, 1e-9)), 'TMB = 突变数 / 区间大小');
const t1 = E.tmb(m, 1);
ok(near(t1[0].tmb, t30[0].tmb * 30, 1e-6), '区间换 1 Mb 时 TMB 放大 30 倍');
ok(t30[0].tmb >= t30[t30.length - 1].tmb, 'TMB 按从高到低排序');

// ---- 3. 突变频谱：互补归一与构成比 ----
const spec = E.spectrum(m);
ok(spec.used > 0 && spec.rows.length === 3, '频谱 3 组，可用替换 ' + spec.used + ' 条');
ok(spec.rows.every((r) => near(E.SUBS.reduce((s, k) => s + r[k], 0), 1, 1e-9)), '每组 6 类构成比合计为 1');
ok(spec.rows.every((r) => E.SUBS.every((k) => r[k] >= 0 && r[k] <= 1)), '构成比都在 [0,1]');

// ---- 4. 共现/互斥 ----
const co = E.cooccur(m, { topGenes: 10 });
ok(co.genes.length === 10, '共现矩阵 10 个基因');
let sym = true;
for (let i = 0; i < co.genes.length; i++) {
  for (let j = i + 1; j < co.genes.length; j++) {
    if (!near(co.OR[i][j], co.OR[j][i], 1e-12)) sym = false;
    if (!(co.P[i][j] >= 0 && co.P[i][j] <= 1)) sym = false;
  }
}
ok(sym, '优势比对称、p 值在 [0,1]');

// ---- 5. 绘图 ----
const figs = {
  瀑布图: E.figOncoplot(m, { genes: E.topGenes(m, 20) }),
  棒棒糖: E.figLollipop(m, 'TP53'),
  突变热图: E.figMutHeat(m, { genes: E.topGenes(m, 20) }),
  泳道图: E.figSwimlane(m, { genes: E.topGenes(m, 15) }),
  热图泳道: E.figHeatLane(m, { panelMb: 30 }),
  基因频率: E.figGeneFreq(m, { topGenes: 12 }),
  TMB: E.figTMB(m, { panelMb: 30 }),
  频谱: E.figSpectrum(spec),
  共现: E.figCooccur(co),
};
Object.keys(figs).forEach((k) => ok(figs[k].indexOf('<svg') === 0 && figs[k].length > 800, '绘图 ' + k + '（' + figs[k].length + ' 字符）'));

// 瀑布图的格子数应与 基因 × 样本 同阶（每格至少一个 rect）
const cells = (figs.瀑布图.match(/<rect/g) || []).length;
ok(cells >= 20 * 45, '瀑布图格子数 ' + cells + ' ≥ 20×45');

// ---- 6. 边界：缺蛋白注释的基因、坏表 ----
let threw = false;
try { E.figLollipop(m, 'NOT_A_GENE'); } catch (e) { threw = true; }
ok(threw, '不存在的基因应报错而不是画空图');

threw = false;
try { E.parseMaf('sample\tvalue\na\t1\n'); } catch (e) { threw = true; }
ok(threw, '缺基因列应报错');

threw = false;
try { E.parseMaf('Sample\tHugo_Symbol\n'); } catch (e) { threw = true; }
ok(threw, '只有表头没有数据应报错');

// 中文表头也要能认
const cn = E.parseMaf('样本\t基因\t突变类型\t蛋白突变\t分组\nS1\tKRAS\t错义突变\tp.G12D\tA\nS2\tTP53\t无义突变\tp.R175H\tB\nS3\tKRAS\t错义突变\tp.G12V\tA\n');
ok(cn.nS === 3 && cn.nG === 2, '中文列名可解析：' + cn.nS + ' 例 / ' + cn.nG + ' 基因');
ok(cn.records[0].cls === 'Missense' && cn.records[1].cls === 'Nonsense', '中文突变类型归一为 Missense/Nonsense');
ok(cn.levels.join(',') === 'A,B', '分组列优先于前缀推断');

console.log(failed ? '\n' + failed + ' 项失败' : '\n全部通过');
process.exit(failed ? 1 : 0);
