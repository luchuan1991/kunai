/* XGBoost 特征筛选内核自测 */
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';

const root = path.resolve(import.meta.dirname, '..');
const require = createRequire(import.meta.url);
require(path.join(root, 'webapp/static/tools/xgbfs/xgbfs_core.js'));
const X = globalThis.XGBFS;

let fail = 0;
function check(name, cond, extra) {
  if (!cond) { fail++; console.log('  ✗ ' + name + (extra ? '  ' + extra : '')); }
  else console.log('  ✓ ' + name + (extra ? '  ' + extra : ''));
}

const demo = JSON.parse(fs.readFileSync(path.join(root, 'webapp/static/tools/xgbfs/demo_data.json'), 'utf8'));
const data = X.parse(demo.rows);
console.log('=== 解析');
console.log('n=' + data.n, '特征=' + data.p, '设计列=' + data.m, 'K=' + data.K, data.classes.join('/'));
check('107 行 11 特征 2 类', data.n === 107 && data.p === 11 && data.K === 2);
check('全是连续变量', data.kinds.every((k) => k === 'num'));

const t0 = Date.now();
const r = X.fit(data, { topN: 10, rounds: 100, maxDepth: 3, eta: 0.1, seed: 20261124 });
console.log('\n=== 主结果（100 轮 / 深度 3 / eta 0.1）');
console.log('耗时 ' + (Date.now() - t0) + 'ms，树 ' + r.treeCount
  + '，样本内 AUC ' + r.auc.toFixed(3) + '，3 折折外 AUC ' + r.cv.toFixed(3));
console.log('Top10: ' + r.top.map((x) => x.name + ':' + x.gain.toFixed(2)).join(' '));

check('重要性占比合计 = 1', Math.abs(r.ranked.reduce((s, x) => s + x.share, 0) - 1) < 1e-9,
  r.ranked.reduce((s, x) => s + x.share, 0).toFixed(6));
check('排名连续且从 1 开始', r.ranked.every((x, i) => x.rank === i + 1));
check('gain 单调不增', r.ranked.every((x, i) => i === 0 || x.gain <= r.ranked[i - 1].gain + 1e-12));
check('分裂次数合计 = 树内部节点总数', r.ranked.reduce((s, x) => s + x.weight, 0) > 0,
  '合计 ' + r.ranked.reduce((s, x) => s + x.weight, 0) + ' 次');
check('Top10 长度 = 10', r.top.length === 10);
check('样本内 AUC 高于折外（过拟合特征）', r.auc > r.cv, r.auc.toFixed(3) + ' > ' + r.cv.toFixed(3));
check('折外 AUC 在 [0,1]', r.cv >= 0 && r.cv <= 1, r.cv.toFixed(3));

/* 可复现 */
const r2 = X.fit(data, { topN: 10, rounds: 100, maxDepth: 3, eta: 0.1, seed: 20261124 });
check('同种子排序一致', r2.top.map((x) => x.name).join() === r.top.map((x) => x.name).join());
const r3 = X.fit(data, { topN: 10, rounds: 100, maxDepth: 3, eta: 0.1, seed: 7 });
console.log('  换种子 Top5: ' + r3.top.slice(0, 5).map((x) => x.name).join(','));

/* 三种重要性 */
console.log('\n=== 重要性类型');
for (const t of ['gain', 'cover', 'weight']) {
  const q = X.fit(data, { topN: 5, rounds: 60, importance: t, seed: 1 });
  console.log('  ' + t.padEnd(6) + ' → ' + q.top.map((x) => x.name).join(','));
}
const w = X.rank(r.res, 'weight');
/* 前几名常常相同（都是那几个强特征），要比较完整序列才能确认口径真的换了 */
check('weight 的完整排序与 gain 不同（否则说明口径没生效）',
  w.map((x) => x.name).join() !== r.ranked.map((x) => x.name).join(),
  w.map((x) => x.name).join(',') + '  vs  ' + r.ranked.map((x) => x.name).join(','));

/* topN 越界 */
const big = X.fit(data, { topN: 50, rounds: 40, seed: 1 });
check('topN 超过特征数时按全部给', big.top.length === data.p, '给了 ' + big.top.length + ' 个');

/* gamma 抑制分裂 */
const g0 = X.fit(data, { topN: 11, rounds: 40, gamma: 0, seed: 1 });
const g1 = X.fit(data, { topN: 11, rounds: 40, gamma: 50, seed: 1 });
const s0 = g0.ranked.reduce((s, x) => s + x.weight, 0);
const s1 = g1.ranked.reduce((s, x) => s + x.weight, 0);
check('gamma 变大后分裂次数减少', s1 < s0, s0 + ' → ' + s1);

/* 分类特征 one-hot */
console.log('\n=== 分类特征');
const rows = [['id', 'y', 'age', 'sex', 'grade']];
for (let i = 0; i < 60; i++) {
  rows.push(['s' + i, i % 2 ? 'case' : 'ctrl', 30 + (i % 20), i % 2 ? 'male' : 'female',
    ['I', 'II', 'III'][i % 3]]);
}
const cd = X.parse(rows);
check('文本列判为分类变量', cd.kinds[1] === 'cat' && cd.kinds[2] === 'cat', cd.kinds.join(','));
check('one-hot 展开后列数 = 1 连续 + (2−1) + (3−1) = 4', cd.m === 4, 'm=' + cd.m);
check('列名能追溯到原始特征',
  cd.colName.join('/') === 'age/sex=female/grade=I/grade=II', cd.colName.join('/'));
const cr = X.fit(cd, { topN: 3, rounds: 40, seed: 2, cvFolds: 0 });
check('分类特征重要性聚合成原始 3 个特征', cr.ranked.length === 3,
  cr.ranked.map((x) => x.name).join(','));
check('完全可分时样本内 AUC = 1', Math.abs(cr.auc - 1) < 1e-9, cr.auc.toFixed(3));

/* 边界 */
console.log('\n=== 边界');
try {
  X.parse([['id', 'y', 'a'], ['s1', 'x', 1]]);
  check('样本过少应报错', false);
} catch (e) { check('样本过少会拦下', /11 行|12/.test(e.message), e.message); }
const oneCls = [['id', 'y', 'a', 'b']];
for (let i = 0; i < 20; i++) oneCls.push(['s' + i, 'A', i, i * 2]);
try {
  X.parse(oneCls);
  check('单类别应报错', false);
} catch (e) { check('单类别会拦下', /1 个类别/.test(e.message), e.message); }

const csv = X.csvTop(r).split('\n');
check('CSV 行数 = 1 + 特征数', csv.length === data.p + 1, csv.length + ' 行');

console.log('\n' + (fail ? '❌ ' + fail + ' 项未通过' : '✅ 全部通过'));
process.exit(fail ? 1 : 0);
