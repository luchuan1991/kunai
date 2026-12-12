/* 相关性和弦图内核自测：解析、相关系数、p 值、筛选逻辑、几何一致性 */
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';

const root = path.resolve(import.meta.dirname, '..');
const require = createRequire(import.meta.url);
require(path.join(root, 'webapp/static/tools/corchord/corchord_core.js'));
const CR = globalThis.CR;

let fail = 0;
function check(name, cond, extra) {
  if (!cond) { fail++; console.log('  ✗ ' + name + (extra ? '  ' + extra : '')); }
  else console.log('  ✓ ' + name + (extra ? '  ' + extra : ''));
}

/* ---------- 手算对照 ---------- */
/* x 与 y 完全线性（y = 2x + 1）→ r = 1、p = 0；y 与 -x → r = -1 */
const exact = [
  ['Name', 'S1', 'S2', 'S3', 'S4', 'S5', 'S6'],
  ['a', 1, 2, 3, 4, 5, 6],
  ['b', 3, 5, 7, 9, 11, 13],
  ['c', 6, 5, 4, 3, 2, 1],
];
const dx = CR.parse(exact);
const rx = CR.analyze(dx, { method: 'pearson', pCut: 0.05, topN: 10 });
console.log('=== 手算对照（完全线性）');
const ab = rx.links.find((l) => (l.a === 'a' && l.b === 'b'));
const ac = rx.links.find((l) => (l.a === 'a' && l.b === 'c'));
check('a 与 b 完全正相关 r = 1', ab && Math.abs(ab.r - 1) < 1e-9, ab && ab.r.toFixed(6));
check('a 与 c 完全负相关 r = -1', ac && Math.abs(ac.r + 1) < 1e-9, ac && ac.r.toFixed(6));
check('完全相关时 p ≈ 0', ab && ab.p < 1e-12, ab && ab.p.toExponential(1));

/* 已知值：r = 0.5、n = 10 → t = 1.63299、df = 8、双侧 p = 0.14111（scipy 复核） */
const p05 = CR.rPvalue(0.5, 10);
check('r=0.5, n=10 的 p = 0.14111', Math.abs(p05 - 0.141113) < 1e-5, p05.toFixed(5));
/* n = 12 时 |r| = 0.576 才刚好 p = 0.05 */
const pEdge = CR.rPvalue(0.5760, 12);
check('n=12 时 r=0.576 的 p ≈ 0.05', Math.abs(pEdge - 0.05) < 0.002, pEdge.toFixed(4));

/* ---------- 真实数据 ---------- */
console.log('\n=== 示例数据（50 物质 × 12 样本）');
const csv = fs.readFileSync(path.join(root, 'webapp/static/tools/corchord/demo.csv'), 'utf8');
const rows = csv.replace(/^\ufeff/, '').trim().split(/\r?\n/).map((ln) => ln.split(','));
const data = CR.parse(rows);
check('解析出 50 个物质 12 个样本', data.names.length === 50 && data.samples.length === 12,
  data.names.length + '×' + data.samples.length);

const rp = CR.analyze(data, { method: 'pearson', pCut: 0.05, topN: 20, order: 'greedy' });
console.log('pearson：显著 ' + rp.nSig + ' / ' + rp.nPairs + ' 对，画出 ' + rp.links.length + ' 条');
check('参与检验的对数 = C(50,2) = 1225', rp.nPairs === 1225, rp.nPairs + '');
check('显著对数 149（与 scipy 一致）', rp.nSig === 149, rp.nSig + '');
check('画出色带 20 条', rp.links.length === 20);
check('每条边 |r| 单调递减', rp.links.every((l, i) => i === 0 || Math.abs(l.r) <= Math.abs(rp.links[i - 1].r) + 1e-12));
check('所有保留边都通过 P 阈值', rp.links.every((l) => l.p < 0.05));
check('最强一对是 Meta9–Meta15，r≈0.957',
  rp.links[0].a === 'Meta9' && rp.links[0].b === 'Meta15' && Math.abs(rp.links[0].r - 0.9569) < 1e-3,
  rp.links[0].a + '-' + rp.links[0].b + ' r=' + rp.links[0].r.toFixed(4));

/* 节点与边的自洽 */
const inNodes = new Set(rp.nodes);
check('所有边的两端都在节点表里', rp.links.every((l) => inNodes.has(l.a) && inNodes.has(l.b)));
check('节点数 ≤ 2×边数（被选中的物质才成节点）', rp.nodes.length <= rp.links.length * 2,
  rp.nodes.length + ' 个节点');
check('节点无重复', new Set(rp.nodes).size === rp.nodes.length);

/* spearman */
const rs = CR.analyze(data, { method: 'spearman', pCut: 0.05, topN: 20 });
console.log('spearman：显著 ' + rs.nSig + ' 对，画出 ' + rs.links.length + ' 条');
check('spearman 显著对数 131（与 scipy 一致）', rs.nSig === 131, rs.nSig + '');
/* 秩相关下最强的是负相关那对（|ρ| 0.909），Meta9–Meta15 落到 0.853 */
check('spearman 最强一对 |ρ| ≈ 0.909', Math.abs(Math.abs(rs.links[0].r) - 0.9091) < 2e-3,
  rs.links[0].a + '-' + rs.links[0].b + ' ρ=' + rs.links[0].r.toFixed(4));
const mp = rs.links.find((l) => (l.a === 'Meta9' && l.b === 'Meta15') || (l.a === 'Meta15' && l.b === 'Meta9'));
check('Meta9–Meta15 的 ρ ≈ 0.853（scipy 一致）', mp && Math.abs(mp.r - 0.8531) < 2e-3,
  mp ? mp.r.toFixed(4) : '未入选');
check('两种方法结果不同（否则没切开）', rs.links[0].r !== rp.links[0].r);
check('spearman 出现负相关（该数据确有）', rs.links.some((l) => l.r < 0),
  rs.links.filter((l) => l.r < 0).length + ' 条');

/* topN 生效 */
const r3 = CR.analyze(data, { method: 'pearson', pCut: 0.05, topN: 5 });
check('topN=5 只画 5 条', r3.links.length === 5, r3.links.length + '');

/* P 阈值收紧 */
const rStrict = CR.analyze(data, { method: 'pearson', pCut: 0.001, topN: 20 });
console.log('p<0.001：显著 ' + rStrict.nSig + ' 对');
check('pCut=0.001 时显著对数变少', rStrict.nSig < rp.nSig, rStrict.nSig + '');

/* ---------- 报错 ---------- */
console.log('\n=== 边界');
const few = [['Name', 'S1', 'S2', 'S3'], ['a', 1, 2, 3], ['b', 3, 4, 5]];
try {
  CR.parse(few);
  check('样本少于 5 个应报错', false);
} catch (e) { check('样本 <5 会拦下', /样本数|至少/.test(e.message), e.message); }

const dup = [['Name', 'S1', 'S2', 'S3', 'S4', 'S5'], ['a', 1, 2, 3, 4, 5], ['a', 2, 3, 4, 5, 6]];
try {
  CR.parse(dup);
  check('重复物质名应报错', false);
} catch (e) { check('重复名会拦下', /重复/.test(e.message), e.message); }

/* ---------- 导出 ---------- */
const tcsv = CR.tableCsv(rp).split('\n');
check('相关对 CSV 行数 = 1 + 边数', tcsv.length === 21, tcsv.length + ' 行');
/* 全量导出是长表：item1,item2,r,pvalue，一行一对 */
const fcsv = CR.fullCsv(data, { method: 'pearson' }).split('\n');
check('全量 CSV 行数 = 1 + C(50,2)', fcsv.length === 1 + 1225, fcsv.length + ' 行');
check('全量 CSV 表头正确', fcsv[0].replace(/^\ufeff/, '').startsWith('item1,item2,r,pvalue'), fcsv[0]);

/* ---------- 渲染 ---------- */
const svg = CR.render(rp, {});
check('SVG 含 20 条色带 + 17 个节点弧',
  (svg.match(/<path/g) || []).length === rp.links.length + rp.nodes.length,
  (svg.match(/<path/g) || []).length + '');
check('SVG 尺寸 900×900', /width="900" height="900"/.test(svg));

console.log('\n' + (fail ? '❌ ' + fail + ' 项未通过' : '✅ 全部通过'));
process.exit(fail ? 1 : 0);
