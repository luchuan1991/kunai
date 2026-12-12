/* 多列森林图内核自测 */
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';

const root = path.resolve(import.meta.dirname, '..');
const require = createRequire(import.meta.url);
require(path.join(root, 'webapp/static/tools/forestmulti/forestmulti_core.js'));
const M = globalThis.FMULTI;

let fail = 0;
function check(name, cond, extra) {
  if (!cond) { fail++; console.log('  ✗ ' + name + (extra ? '  ' + extra : '')); }
  else console.log('  ✓ ' + name + (extra ? '  ' + extra : ''));
}

const demo = JSON.parse(fs.readFileSync(path.join(root, 'webapp/static/tools/forestmulti/demo_data.json'), 'utf8'));
const res = M.parse(demo.rows, {});

console.log('=== 解析');
console.log('分组 ' + res.nBlocks + '，行 ' + res.nRows + '，数据 ' + res.nData
  + '，标题 ' + res.items.filter((i) => i.isHeader).length);
check('识别到 4 个分组', res.nBlocks === 4);
check('四组列位正确',
  JSON.stringify(res.blocks.map((b) => [b.est, b.low, b.up, b.text, b.graph]))
  === JSON.stringify([[1, 2, 3, 4, 5], [6, 7, 8, 9, 10], [11, 12, 13, 14, 15], [16, 17, 18, 19, 20]]));
check('数据行 28 行', res.nData === 28, res.nData + '');
check('亚组标题 10 个', res.items.filter((i) => i.isHeader).length === 10);

const hdrs = res.items.filter((i) => i.isHeader).map((i) => i.label);
check('标题识别正确（Age/ADL level/…）',
  hdrs[0] === 'Age' && hdrs[1] === 'ADL level' && hdrs.length === 10, hdrs.slice(0, 3).join(','));

/* 参照组不能被误判成标题：它们上一行也是空行 */
const byLabel = (s) => res.items.find((i) => i.label === s);
check('「60-70」不是标题', byLabel('60-70') && !byLabel('60-70').isHeader);
check('「Fully Independent」不是标题', byLabel('Fully Independent') && !byLabel('Fully Independent').isHeader);
check('「Age」是标题', byLabel('Age').isHeader);

/* 每组范围都要包住 1 */
check('每组范围都包含 1', res.blocks.every((b) => b.range.lo <= 1 && b.range.hi >= 1),
  res.blocks.map((b) => b.range.lo.toFixed(2) + '~' + b.range.hi.toFixed(1)).join(' | '));

/* ---------- 刻度 ---------- */
console.log('\n=== 对数刻度');
const t1 = M.logTicks(0.02, 4.3).map((t) => t.label);
console.log('  0.02–4.3 →', t1.join(' '));
check('刻度都在范围内', M.logTicks(0.02, 4.3).every((t) => t.v >= 0.02 * 0.999 && t.v <= 4.3 * 1.001));
check('刻度按 1-2-5 走', t1.join(' ') === '0.02 0.05 0.1 0.2 0.5 1 2', t1.join(' '));
check('小数位不拖尾（0.1 不写成 0.100）', t1.indexOf('0.1') >= 0 && t1.indexOf('0.100') < 0);
check('大范围也不会漏掉 1', M.logTicks(0.001, 100).some((t) => Math.abs(t.v - 1) < 1e-9));

/* ---------- overall ---------- */
console.log('\n=== overall 行');
/* 本表首行是亚组标题 Age，不是 overall —— 选「是」也不该乱抽 */
const rNo = M.parse(demo.rows, { overall: true });
check('首行是标题时不抽 overall', rNo.overall === null, 'overall=' + (rNo.overall ? rNo.overall.label : 'null'));

/* 构造一张首行就是总体统计的表 */
const withOverall = [
  ['Variables', 'Estimate', 'Lower', 'Upper', 'OR(95%CI)', 'ColumnForGraph'],
  ['Overall', 1.25, 1.02, 1.53, '1.25 (1.02, 1.53)', null],
  ['Age', null, null, null, null, null],
  ['60-70', null, null, null, null, null],
  ['71-80', 1.264, 0.3743, 1.694, '1.264 (0.374, 1.694)', null],
];
const r2 = M.parse(withOverall, { overall: true });
check('overall 被抽出', !!r2.overall, r2.overall ? r2.overall.label : '无');
check('抽出后行数少 1', r2.nRows === 3, r2.nRows + '');
check('overall 是原首行', r2.overall && r2.overall.label === 'Overall', r2.overall && r2.overall.label);
check('overall 行有完整数值', isFinite(r2.overall.cells[0].est) && isFinite(r2.overall.cells[0].up));
check('抽走后「Age」仍是标题、「60-70」仍是参照行',
  r2.items[0].label === 'Age' && r2.items[0].isHeader && r2.items[1].label === '60-70' && !r2.items[1].isHeader,
  r2.items.map((i) => i.label + (i.isHeader ? '(H)' : '')).join(','));

/* ---------- 文本 ---------- */
check('autoText 三位小数不拖尾', M.autoText({ est: 1.2, low: 0.37, up: 1.69 }, 2) === '1.20 (0.37, 1.69)',
  M.autoText({ est: 1.2, low: 0.37, up: 1.69 }, 2));

/* ---------- 报错 ---------- */
console.log('\n=== 错误提示');
const bad1 = [['V', 'Estimate', 'Lower', 'Upper', 'ColumnForGraph'],
  ['a', 1, 0.5, 2, null], ['b', 2, 1, 3, null]];
try {
  M.parse(bad1, {});
  check('单组应该能过', true);
} catch (e) { check('单组应该能过', false, e.message); }

const bad2 = [['V', 'Estimate', 'Lower', 'Upper'], ['a', 1, 0.5, 2], ['b', 2, 1, 3]];
try {
  M.parse(bad2, {});
  check('缺 ColumnForGraph 应报错', false);
} catch (e) { check('缺 ColumnForGraph 会拦下', /ColumnForGraph/.test(e.message), e.message.slice(0, 40)); }

const bad3 = [['V', 'Estimate', 'Upper', 'Lower', 'ColumnForGraph'], ['a', 1, 2, 0.5, null], ['b', 2, 3, 1, null]];
try {
  M.parse(bad3, {});
  check('Lower/Upper 顺序错应报错', false);
} catch (e) { check('Lower/Upper 顺序错会拦下', /Lower|Upper/.test(e.message), e.message.slice(0, 40)); }

const bad4 = [['V', 'foo'], ['a', 1], ['b', 2]];
try {
  M.parse(bad4, {});
  check('没有三连列应报错', false);
} catch (e) { check('没有三连列会拦下', /Estimate/.test(e.message), e.message.slice(0, 40)); }

/* ---------- CSV ---------- */
const csv = M.csvOf(res).split('\n');
/* CSV 保留所有非标题行（含「60-70」这种空参照行），方便与原表逐行对照 */
check('CSV 行数 = 1 + 非标题行', csv.length === 1 + (res.nRows - res.items.filter((i) => i.isHeader).length),
  csv.length + ' 行');
check('CSV 表头含四组', csv[0].split(',').length === 1 + 4 * 3, csv[0]);

console.log('\n' + (fail ? '❌ ' + fail + ' 项未通过' : '✅ 全部通过'));
process.exit(fail ? 1 : 0);
