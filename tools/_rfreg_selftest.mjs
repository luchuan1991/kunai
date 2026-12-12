/* 随机森林（回归）内核自测 */
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';

const root = path.resolve(import.meta.dirname, '..');
const require = createRequire(import.meta.url);
require(path.join(root, 'webapp/static/tools/rfreg/rfreg_core.js'));
const R = globalThis.RFREG;

let fail = 0;
function check(name, cond, extra) {
  if (!cond) { fail++; console.log('  ✗ ' + name + (extra ? '  ' + extra : '')); }
  else console.log('  ✓ ' + name + (extra ? '  ' + extra : ''));
}

/* ---------- t 分布 ---------- */
console.log('=== t 分布上尾（与教科书值对照）');
[[1.833, 9, 0.05], [2.262, 9, 0.025], [3.250, 9, 0.005], [1.96, 1e6, 0.025]].forEach(([t, df, exp]) => {
  const v = R.studentUpperTail(t, df);
  check('t=' + t + ' df=' + df + ' → ' + v.toFixed(4), Math.abs(v - exp) < 2e-3, '期望 ' + exp);
});

/* ---------- 解析 ---------- */
const demo = JSON.parse(fs.readFileSync(path.join(root, 'webapp/static/tools/rfreg/demo_data.json'), 'utf8'));
const data = R.parse(demo.rows);
console.log('\n=== 解析');
console.log('n=' + data.n, 'p=' + data.p, 'y ' + data.yMin.toFixed(2) + '~' + data.yMax.toFixed(2));
check('107 行 10 特征', data.n === 107 && data.p === 10);

/* ---------- 主结果 ---------- */
const t0 = Date.now();
const res = R.fit(data, { ntree: 100, folds: 10, seed: 1234, nperm: 5 });
console.log('\n=== 主结果（100 棵树 × 10 折）');
console.log('耗时 ' + (Date.now() - t0) + 'ms；折外 R² ' + res.r2.toFixed(4) + '，RMSE '
  + res.rmse.toFixed(3) + '，样本内 R² ' + res.inSampleR2.toFixed(4));
res.stats.forEach((s) => console.log('  ' + s.name.padEnd(3) + s.mean.toFixed(2).padStart(9)
  + ' ± ' + s.sd.toFixed(2).padStart(6) + '  p=' + s.p.toExponential(1) + ' ' + s.star));

check('折外 R² < 样本内 R²（模型背了训练集）', res.r2 < res.inSampleR2, res.r2.toFixed(3) + ' < ' + res.inSampleR2.toFixed(3));
check('折外 R² 在 (0,1)', res.r2 > 0 && res.r2 < 1, res.r2.toFixed(3));
check('折外预测覆盖全部样本', res.nOof === data.n, res.nOof + '/' + data.n);
check('排序按均值降序', res.stats.every((s, i) => i === 0 || s.mean <= res.stats[i - 1].mean + 1e-12));
check('SD 非负', res.stats.every((s) => s.sd >= 0));
check('p 在 [0,1]', res.stats.every((s) => s.p >= 0 && s.p <= 1));
check('星号与 p 一致', res.stats.every((s) => {
  const want = s.p < 0.001 ? '***' : s.p < 0.01 ? '**' : s.p < 0.05 ? '*' : 'ns';
  return s.star === want;
}));
check('首位是 G 且显著', res.stats[0].name === 'G' && res.stats[0].p < 0.001,
  res.stats[0].name + ' p=' + res.stats[0].p.toExponential(1));
check('G 的均值是第二名的 10 倍以上（一枝独秀，图上要截断）',
  res.stats[0].mean > res.stats[1].mean * 10, res.stats[0].mean.toFixed(1) + ' vs ' + res.stats[1].mean.toFixed(1));

/* 可复现 */
const res2 = R.fit(data, { ntree: 100, folds: 10, seed: 1234, nperm: 5 });
check('同种子结果一致', Math.abs(res2.r2 - res.r2) < 1e-12
  && Math.abs(res2.stats[0].mean - res.stats[0].mean) < 1e-9);
const res3 = R.fit(data, { ntree: 100, folds: 10, seed: 99, nperm: 5 });
console.log('  换种子：R² ' + res3.r2.toFixed(4) + '，首位 ' + res3.stats[0].name);

/* 折数 */
const f3 = R.fit(data, { ntree: 60, folds: 3, seed: 1, nperm: 3 });
check('折数参数生效', f3.foldsUsed === 3, 'foldsUsed=' + f3.foldsUsed);
check('折数少时样本仍全覆盖', f3.nOof === data.n, f3.nOof + '');

/* 树数越多越稳：R² 不该差太多 */
const t20 = R.fit(data, { ntree: 20, folds: 5, seed: 7, nperm: 3 });
const t200 = R.fit(data, { ntree: 200, folds: 5, seed: 7, nperm: 3 });
console.log('  ntree 20 → R² ' + t20.r2.toFixed(3) + '；ntree 200 → R² ' + t200.r2.toFixed(3));
check('树数对 R² 的影响有限（相差 < 0.1）', Math.abs(t20.r2 - t200.r2) < 0.1);

/* ---------- 合成数据：有真信号 ---------- */
console.log('\n=== 合成数据（3 个真特征 + 3 个纯噪声）');
const rows = [['y', 'x1', 'x2', 'x3', 'n1', 'n2', 'n3']];
let s = 42;
const rnd = () => { s = (s * 1103515245 + 12345) & 0x7fffffff; return s / 0x7fffffff; };
for (let i = 0; i < 120; i++) {
  const x1 = rnd() * 4, x2 = rnd() * 3, x3 = rnd() * 2;
  const y = 2 * x1 - 1.5 * x2 + 0.8 * x3 + (rnd() - 0.5) * 1.2;
  rows.push([+y.toFixed(4), +x1.toFixed(4), +x2.toFixed(4), +x3.toFixed(4),
    +rnd().toFixed(4), +rnd().toFixed(4), +rnd().toFixed(4)]);
}
const syn = R.parse(rows);
const sr = R.fit(syn, { ntree: 120, folds: 5, seed: 11, nperm: 4 });
console.log('  R² ' + sr.r2.toFixed(3) + '，排序 ' + sr.stats.map((x) => x.name + '(' + x.mean.toFixed(1) + ')').join(' '));
check('合成数据 R² 较高', sr.r2 > 0.6, sr.r2.toFixed(3));
check('前三个是 x1/x2/x3（真特征）', ['x1', 'x2', 'x3'].every((n) => sr.stats.slice(0, 3).some((x) => x.name === n)),
  sr.stats.slice(0, 3).map((x) => x.name).join(','));
check('噪声特征不显著', sr.stats.filter((x) => x.name.startsWith('n')).every((x) => x.p > 0.05),
  sr.stats.filter((x) => x.name.startsWith('n')).map((x) => x.name + ':' + x.star).join(' '));

/* ---------- 边界 ---------- */
console.log('\n=== 边界');
const cat = [['y', 'a', 'b']];
for (let i = 0; i < 20; i++) cat.push([i % 2 ? 'case' : 'ctrl', i, i * 2]);
try {
  R.parse(cat);
  check('分类结局应被拦下', false);
} catch (e) { check('分类结局会拦下并提示换卡片', /分类结局/.test(e.message), e.message.slice(0, 40)); }
try {
  R.parse([['y', 'a'], [1, 2]]);
  check('样本过少应报错', false);
} catch (e) { check('样本过少会拦下', /14 行|15/.test(e.message), e.message); }

const csv = R.csvOf(res).split('\n');
check('CSV 行数 = 1 + 特征数', csv.length === data.p + 1, csv.length + ' 行');

console.log('\n' + (fail ? '❌ ' + fail + ' 项未通过' : '✅ 全部通过'));
process.exit(fail ? 1 : 0);
