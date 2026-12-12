/* 关联九象限图：内核自测
 * 对照 scipy 的结果：spearman 2775 对、pearson 3662 对，
 * 象限分布逐项核对；再验样本对齐、阈值、渲染与导出。
 */
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';

const root = path.resolve(import.meta.dirname, '..');
const require = createRequire(import.meta.url);
require(path.join(root, 'webapp/static/tools/corquad/corquad_core.js'));
const C = globalThis.CQ;

let pass = 0, fail = 0;
function check(name, ok, extra) {
  if (ok) { pass++; console.log('  ok   ' + name + (extra ? '  [' + extra + ']' : '')); }
  else { fail++; console.log('  FAIL ' + name + (extra ? '  [' + extra + ']' : '')); }
}

console.log('=== 1. t 分布（p 值口径）');
const near = (a, b, t) => Math.abs(a - b) <= t;
check('t=2.228, df=10 → 0.05', near(C.tTwoSided(2.228, 10), 0.05, 4e-4), C.tTwoSided(2.228, 10).toFixed(5));
check('t=3.169, df=10 → 0.01', near(C.tTwoSided(3.169, 10), 0.01, 2e-4), C.tTwoSided(3.169, 10).toFixed(5));

console.log('\n=== 2. 宽表解析');
const demo = JSON.parse(fs.readFileSync(path.join(root, 'webapp/static/tools/corquad/demo_data.json'), 'utf8'));
const a = C.parseWide(demo.t1, '数据一');
const b = C.parseWide(demo.t2, '数据二');
check('数据一 300 行 × 12 样本', a.n === 300 && a.samples.length === 12, a.n + ' / ' + a.samples.length);
check('数据二 300 行', b.n === 300, String(b.n));
check('无丢弃行', a.dropped === 0 && b.dropped === 0, a.dropped + '/' + b.dropped);
check('样本名一致', JSON.stringify(a.samples) === JSON.stringify(b.samples), a.samples.join(','));

console.log('\n=== 3. 相关系数扫描（默认 spearman / 0.8 / 0.05）');
const sp = C.scan(a, b, { method: 'spearman', rCut: 0.8, pCut: 0.05 });
check('spearman 配对 2775', sp.length === 2775, String(sp.length));
const resS = C.analyze(sp, { t1: 1, t2: 1, method: 'spearman', rCut: 0.8, pCut: 0.05, n1: 300, n2: 300 });
check('象限分布 649/62/510/147/71/170/646/70/450',
  resS.byQ.join('/') === '649/62/510/147/71/170/646/70/450', resS.byQ.join('/'));
check('五类计数：反向1099 同向1156 仅组学1 317 仅组学2 132 无71',
  resS.counts.opposite === 1099 && resS.counts.homo === 1156 && resS.counts.sub1 === 317
  && resS.counts.sub2 === 132 && resS.counts.none === 71,
  JSON.stringify(resS.counts));

const pr = C.scan(a, b, { method: 'pearson', rCut: 0.8, pCut: 0.05 });
check('pearson 配对 3662', pr.length === 3662, String(pr.length));
const resP = C.analyze(pr, { t1: 1, t2: 1, method: 'pearson', rCut: 0.8, pCut: 0.05 });
check('pearson 象限分布 567/76/996/153/95/169/698/53/855',
  resP.byQ.join('/') === '567/76/996/153/95/169/698/53/855', resP.byQ.join('/'));

const strict = C.scan(a, b, { method: 'spearman', rCut: 0.9, pCut: 0.05 });
check('阈值 0.9 时配对数减少', strict.length > 0 && strict.length < sp.length, String(strict.length));
const loose = C.scan(a, b, { method: 'spearman', rCut: 0.8, pCut: 0.2 });
check('P 值放宽到 0.2 后配对不减', loose.length >= sp.length, String(loose.length));

console.log('\n=== 4. 类别判定（语义：横轴=组学1）');
const cls = (x, y) => C.classify(x, y, 1, 1).key;
check('Q4（只横轴超）→ sub1', cls(-2, 0) === 'sub1' && cls(2, 0) === 'sub1', cls(-2, 0));
check('Q2（只纵轴超）→ sub2', cls(0, 2) === 'sub2' && cls(0, -2) === 'sub2', cls(0, 2));
check('Q1/Q9 → opposite', cls(-2, 2) === 'opposite' && cls(2, -2) === 'opposite');
check('Q3/Q7 → homo', cls(2, 2) === 'homo' && cls(-2, -2) === 'homo');
check('中央 → none', cls(0, 0) === 'none');

console.log('\n=== 5. 样本对齐');
const shuffled = {
  names: b.names, fc: b.fc,
  M: b.M.map((row) => b.samples.map((_, i) => row[b.samples.length - 1 - i])),
  samples: b.samples.slice().reverse(),
  n: b.n, dropped: 0, zeroRows: 0, label: '数据二（倒序）',
};
const al = C.alignSamples(a, shuffled);
check('样本顺序不同也能对齐', JSON.stringify(al.samples) === JSON.stringify(a.samples), al.samples.slice(0, 3).join(','));
const sp2 = C.scan(a, al, { method: 'spearman', rCut: 0.8, pCut: 0.05 });
check('对齐后配对数与原文一致', sp2.length === sp.length, sp2.length + ' vs ' + sp.length);

let threw = '';
try { C.alignSamples(a, Object.assign({}, b, { samples: b.samples.slice(0, 10) })); } catch (e) { threw = e.message; }
check('样本数不一致会拦下', /样本数不同/.test(threw), threw);
threw = '';
try { C.alignSamples(a, Object.assign({}, b, { samples: b.samples.map((s, i) => (i === 2 ? 'ZZ' : s)) })); }
catch (e) { threw = e.message; }
check('样本名对不上会拦下', /样本名对不上/.test(threw), threw);

console.log('\n=== 6. 解析容错');
const small = [['name', 's1', 's2', 's3', 's4', 'logFC'], ['A', 1, 2, 3, 4, 0.5], ['B', 1, 1, 1, 1, 0.2]];
threw = '';
try { C.parseWide(small, '数据一'); } catch (e) { threw = e.message; }
check('样本少于 5 个会拦下', /至少/.test(threw), threw);

const zero = [['name', 's1', 's2', 's3', 's4', 's5', 'logFC']];
zero.push(['A', 1, 2, 3, 4, 5, 0.3]);
zero.push(['Z', 0, 0, 0, 0, 0, 0.1]);
zero.push(['B', 2, 3, 4, 5, 6, -0.2]);
const z = C.parseWide(zero, '数据一');
check('全零行被剔除并计数', z.n === 2 && z.zeroRows === 1, 'n=' + z.n + ' zero=' + z.zeroRows);

console.log('\n=== 7. 渲染');
const svg = C.render(resS, {});
const W = +svg.match(/width="(\d+)"/)[1], H = +svg.match(/height="(\d+)"/)[1];
check('画布 720x560', W === 720 && H === 560, W + 'x' + H);
check('点数不超过上限且>2000', (svg.match(/<circle/g) || []).length > 2000, String((svg.match(/<circle/g) || []).length));
check('五种颜色都用上', Object.values(C.COLORS).every((c) => svg.includes(c)));
check('四条阈值虚线', (svg.match(/stroke-dasharray="3.5 3"/g) || []).length === 4);
check('图例五项齐全', ['Opposite changes', 'Homodirectional changes', 'Substance 1 changes',
  'Substance 2 changes', 'None'].every((t) => svg.includes(t)));
check('无 NaN', !/NaN/.test(svg));

const big = C.render(resS, { maxPoints: 2000 });
check('可限制显示点数', (big.match(/<circle/g) || []).length < 2200, String((big.match(/<circle/g) || []).length));

console.log('\n=== 8. 表格与 CSV');
const tbl = C.tableFig(resS, { rowCap: 10 });
check('表格含表头', tbl.includes('物质 1') && tbl.includes('象限'));
check('表格 10 行', (tbl.match(/<circle/g) || []).length === 10, String((tbl.match(/<circle/g) || []).length));
const csv = C.toCsv(resS).trim().split('\n');
check('CSV 1 + 2775 行', csv.length === 2776, String(csv.length));
check('CSV 表头', csv[0] === 'substance1,substance2,r,p,log2FC_1,log2FC_2,quadrant', csv[0]);

console.log('\n通过 ' + pass + ' 项，失败 ' + fail + ' 项');
process.exit(fail ? 1 : 0);
