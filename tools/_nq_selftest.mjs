/* 九象限图：内核自测
 * 对照 Python 逐点算出的象限分布（91/104/92/117/263/112/103/113/95），
 * 并校验名对齐、阈值调整、渲染点数、表格与 CSV。
 */
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';

const root = path.resolve(import.meta.dirname, '..');
const require = createRequire(import.meta.url);
require(path.join(root, 'webapp/static/tools/ninequad/ninequad_core.js'));
const N = globalThis.NQ;

let pass = 0, fail = 0;
function check(name, ok, extra) {
  if (ok) { pass++; console.log('  ok   ' + name + (extra ? '  [' + extra + ']' : '')); }
  else { fail++; console.log('  FAIL ' + name + (extra ? '  [' + extra + ']' : '')); }
}

console.log('=== 1. 象限判定');
const cases = [
  [-2, 2, 1], [0, 2, 2], [2, 2, 3], [-2, 0, 4], [0, 0, 5], [2, 0, 6],
  [-2, -2, 7], [0, -2, 8], [2, -2, 9],
  [-1, 1, 5], [1, -1, 5], [-1.001, 1.001, 1],
];
cases.forEach(([x, y, q]) => {
  const g = N.quadrantOf(x, y, 1, 1);
  check('(' + x + ',' + y + ') → Q' + q, g === q, 'Q' + g);
});

console.log('\n=== 2. 真实数据（1090 个物质）');
const demo = JSON.parse(fs.readFileSync(path.join(root, 'webapp/static/tools/ninequad/demo_data.json'), 'utf8'));
const a = N.parseOne(demo.t1, '数据一');
const b = N.parseOne(demo.t2, '数据二');
check('两表各 1090 行', a.n === 1090 && b.n === 1090, a.n + ' / ' + b.n);
const j = N.join(a, b);
check('按名对齐后 1090 个', j.n === 1090, String(j.n));
check('无单侧缺失', j.onlyA === 0 && j.onlyB === 0, j.onlyA + '/' + j.onlyB);

const res = N.analyze(j, { t1: 1, t2: 1 });
const got = res.byQ.join('/');
check('象限分布 91/104/92/117/263/112/103/113/95', got === '91/104/92/117/263/112/103/113/95', got);
check('四类计数：反向186 同向195 仅一229 仅二217 无263',
  res.counts.opposite === 186 && res.counts.same === 195 && res.counts.xOnly === 229
  && res.counts.yOnly === 217 && res.counts.none === 263,
  JSON.stringify(res.counts));

const res2 = N.analyze(j, { t1: 0.58, t2: 1 });
check('改阈值 1→0.58 后 Q5 变少', res2.byQ[4] === 206, String(res2.byQ[4]));
check('阈值组合写回结果', res2.t1 === 0.58 && res2.t2 === 1);

console.log('\n=== 3. 名对齐的边界');
const one = N.parseOne([['Name', 'v'], ['A', 2], ['B', -2], ['C', 0.5], ['A', 3]], '一');
check('重复名只保留第一条', one.n === 4, String(one.n));
const two = N.parseOne([['Name', 'v'], ['B', 2], ['C', 2], ['D', 2]], '二');
const jj = N.join(one, two);
check('交集 2 个（B、C）', jj.n === 2, jj.points.map((p) => p.name).join(','));
check('仅数据一 1 个（D 不在）', jj.onlyA === 1, String(jj.onlyA));
check('仅数据二 1 个（D）', jj.onlyB === 1, String(jj.onlyB));
check('重复名计数 1', jj.dupA === 1, String(jj.dupA));

let threw = '';
try { N.join(N.parseOne([['n', 'v'], ['X', 1], ['Y', 2]], '一'), N.parseOne([['n', 'v'], ['Z', 3], ['W', 4]], '二')); }
catch (e) { threw = e.message; }
check('没有同名物质时给出明确错误', /没有同名物质/.test(threw), threw);

console.log('\n=== 4. 渲染');
const svg = N.render(res, {});
const W = +svg.match(/width="(\d+)"/)[1], H = +svg.match(/height="(\d+)"/)[1];
check('画布 760x540', W === 760 && H === 540, W + 'x' + H);
check('点数 1090', (svg.match(/<circle/g) || []).length >= 1090, String((svg.match(/<circle/g) || []).length));
check('九种颜色都用上', N.COLORS.every((c) => svg.includes(c)));
check('四条阈值虚线', (svg.match(/stroke-dasharray="4 3"/g) || []).length === 4);
check('图例九行', (svg.match(/Q[1-9] /g) || []).length >= 9);
check('无 NaN', !/NaN|Infinity/.test(svg));

/* 阈值超出数据范围时仍能画（不越界、不 NaN） */
const big = N.render(N.analyze(j, { t1: 20, t2: 20 }), {});
check('阈值超大不崩', !/NaN/.test(big) && /<svg/.test(big));

console.log('\n=== 5. 表格与 CSV');
const tbl = N.tableFig(res, { rowCap: 12 });
check('表格含表头「象限」', tbl.includes('象限'));
check('表格只画 12 行 + 表头', (tbl.match(/<circle/g) || []).length === 12, String((tbl.match(/<circle/g) || []).length));
check('表格注明总数', tbl.includes('1090'));

const csv = N.toCsv(res).trim().split('\n');
check('CSV 1 + 1090 行', csv.length === 1091, String(csv.length));
check('CSV 表头 name,logFC_1,logFC_2,quadrant', csv[0] === 'name,logFC_1,logFC_2,quadrant', csv[0]);
check('CSV 第四列是 1–9', csv.slice(1).every((l) => /,[1-9]$/.test(l)));

console.log('\n通过 ' + pass + ' 项，失败 ' + fail + ' 项');
process.exit(fail ? 1 : 0);
