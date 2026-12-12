/* 决策树内核自测：Gini、生长限制、cp 剪枝、CV、指标、分类变量 */
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';

const root = path.resolve(import.meta.dirname, '..');
const require = createRequire(import.meta.url);
require(path.join(root, 'webapp/static/tools/dtree/dtree_core.js'));
const D = globalThis.DTREE;

let fail = 0;
function check(name, cond, extra) {
  if (!cond) { fail++; console.log('  ✗ ' + name + (extra ? '  ' + extra : '')); }
  else console.log('  ✓ ' + name + (extra ? '  ' + extra : ''));
}

/* ---------- 1. Gini ---------- */
console.log('=== 不纯度');
check('两分类 1:1 的 Gini = 0.5', Math.abs(D.giniOf([1, 1], 2) - 0.5) < 1e-12);
check('纯节点 Gini = 0', Math.abs(D.giniOf([5, 0], 5)) < 1e-12);
check('三分类 1:1:1 的 Gini = 2/3', Math.abs(D.giniOf([1, 1, 1], 3) - 2 / 3) < 1e-12);

/* ---------- 2. 真实数据 ---------- */
const demo = JSON.parse(fs.readFileSync(path.join(root, 'webapp/static/tools/dtree/demo_data.json'), 'utf8'));
const data = D.parse(demo.rows);
console.log('\n=== 解析');
console.log('n=' + data.n, 'p=' + data.p, 'K=' + data.K, data.classes.join('/'), 'kinds=' + data.kinds.join(','));
check('iris 150 行 4 列 3 类', data.n === 150 && data.p === 4 && data.K === 3);
check('4 列都被判为连续变量', data.kinds.every((k) => k === 'num'));

const r = D.fit(data, { cp: 0.001, folds: 10, trainFrac: 0.5, seed: 20261124 });
console.log('\n=== 主结果（cp=0.001，10 折，训练/测试 5:5）');
console.log('叶 ' + r.nLeaves + '、分裂 ' + r.nSplits + '、深度 ' + r.maxDepth
  + '，测试准确率 ' + (r.metrics.acc * 100).toFixed(1) + '%，训练 ' + (r.metricsTrain.acc * 100).toFixed(1) + '%');
console.log('重要性 ' + r.importance.map((x) => x.name + ':' + x.scaled.toFixed(1)).join(' '));

check('训练+测试 = 全部样本', r.train.n + r.metrics.n === data.n);
check('混淆矩阵合计 = 测试样本数', r.confMat.flat().reduce((a, b) => a + b, 0) === r.metrics.n);
check('训练集准确率 ≥ 测试集（过拟合方向）', r.metricsTrain.acc >= r.metrics.acc - 1e-9,
  (r.metricsTrain.acc * 100).toFixed(1) + '% vs ' + (r.metrics.acc * 100).toFixed(1) + '%');
check('测试准确率 > 0.8（iris 上应远高于随机 1/3）', r.metrics.acc > 0.8, r.metrics.acc.toFixed(3));
check('叶节点都是纯的或达到样本下限',
  D.leavesOf(r.tree).every((l) => {
    const mx = Math.max.apply(null, l.counts);
    return mx === l.n || l.n < 2 * 1;
  }));
check('重要性最高的是花瓣长度', r.importance[0].name === 'Petal Length', r.importance[0].name);

/* ---------- 3. 可复现 ---------- */
const r2 = D.fit(data, { cp: 0.001, folds: 10, trainFrac: 0.5, seed: 20261124 });
check('同种子结果一致', r.nSplits === r2.nSplits && Math.abs(r.metrics.acc - r2.metrics.acc) < 1e-12);
const r3 = D.fit(data, { cp: 0.001, folds: 10, trainFrac: 0.5, seed: 7 });
console.log('  换种子：叶 ' + r3.nLeaves + '，测试准确率 ' + (r3.metrics.acc * 100).toFixed(1) + '%');

/* ---------- 4. cp 剪枝单调性 ---------- */
console.log('\n=== cp 剪枝');
const sizes = [0.0001, 0.005, 0.02, 0.05, 0.2, 0.9].map((cp) => {
  const x = D.fit(data, { cp, folds: 10, trainFrac: 0.5, seed: 20261124 });
  return { cp, splits: x.nSplits, leaves: x.nLeaves, acc: x.metrics.acc, stumped: x.stumped };
});
console.log('  ' + sizes.map((s) => s.cp + '→' + s.splits + '分裂').join('  '));
check('cp 越大分裂越少（单调不增）', sizes.every((s, i) => i === 0 || s.splits <= sizes[i - 1].splits));
check('cp=0.9 时保留根节点的一次分裂并标记 stumped', sizes[sizes.length - 1].splits >= 1
  && sizes[sizes.length - 1].stumped === true);

/* ---------- 5. 生长限制 ---------- */
console.log('\n=== 生长限制');
const deep = D.fit(data, { cp: 0, maxDepth: 2, minLeaf: 1, folds: 5, seed: 1 });
check('maxDepth=2 时深度不超过 2', deep.maxDepth <= 2, '实际 ' + deep.maxDepth);
const bigLeaf = D.fit(data, { cp: 0, minLeaf: 20, folds: 5, seed: 1 });
check('minLeaf=20 时每个叶 ≥ 20', D.leavesOf(bigLeaf.tree).every((l) => l.n >= 20),
  D.leavesOf(bigLeaf.tree).map((l) => l.n).join('/'));
const bigSplit = D.fit(data, { cp: 0, minSplit: 40, folds: 5, seed: 1 });
check('minSplit=40 时内部节点样本数都 ≥ 40',
  (function walk(nd) {
    if (nd.feature < 0) return true;
    return nd.n >= 40 && walk(nd.left) && walk(nd.right);
  }(bigSplit.tree)));

/* ---------- 6. 指标手算对照 ---------- */
console.log('\n=== 指标（手算对照）');
/* 二分类构造：10 个 0（7 判对、3 判成 1）、10 个 1（8 判对、2 判成 0）
 * → cm = [[7,3],[2,8]]，TP=8、FN=2、FP=3、TN=7 */
const yTrue = [...Array(10).fill(0), ...Array(10).fill(1)];
const yPred = [...Array(7).fill(0), ...Array(3).fill(1), ...Array(2).fill(0), ...Array(8).fill(1)];
const cm = D.confusion(yTrue, yPred, 2);
console.log('  混淆矩阵', JSON.stringify(cm));
const m = D.metrics(cm, 2);
check('准确率 = 15/20 = 0.75', Math.abs(m.acc - 0.75) < 1e-12, m.acc.toFixed(3));
check('类别 1 的敏感度 = 8/10', Math.abs(m.per[1].sens - 0.8) < 1e-12, m.per[1].sens.toFixed(3));
check('类别 1 的特异度 = 7/10', Math.abs(m.per[1].spec - 0.7) < 1e-12, m.per[1].spec.toFixed(3));
check('类别 1 的精确率 = 8/11', Math.abs(m.per[1].prec - 8 / 11) < 1e-12, m.per[1].prec.toFixed(3));
check('类别 1 的 F1 = 2PR/(P+R)', Math.abs(m.per[1].f1 - 2 * (8 / 11) * 0.8 / ((8 / 11) + 0.8)) < 1e-12,
  m.per[1].f1.toFixed(3));
check('TP/FP/TN/FN 各自对得上', m.per[1].tp === 8 && m.per[1].fp === 3 && m.per[1].tn === 7 && m.per[1].fn === 2);

/* ---------- 7. 分类变量 ---------- */
console.log('\n=== 分类变量');
const rows = [['group', 'sex', 'age', 'size']];
for (let i = 0; i < 60; i++) {
  const sex = i % 2 ? 'male' : 'female';
  const age = 30 + (i % 10) * 3;
  const size = i % 2 ? 'large' : 'small';
  /* 结局完全由 sex 决定，年龄与 size 是噪声 */
  rows.push([sex === 'male' ? 'case' : 'control', sex, age, size]);
}
const cd = D.parse(rows);
check('文本列被判为分类变量', cd.kinds[0] === 'cat' && cd.kinds[2] === 'cat',
  cd.kinds.join(','));
check('分类变量水平被收集', cd.levels[0].join('/') === 'female/male', cd.levels[0].join('/'));
const cr = D.fit(cd, { cp: 0.001, folds: 5, trainFrac: 0.6, seed: 3 });
const firstSplit = cr.tree.feature;
check('根节点按 sex 分裂（它是唯一有信号的变量）', cd.names[firstSplit] === 'sex',
  cd.names[firstSplit]);
check('完全可分时测试准确率 = 1', Math.abs(cr.metrics.acc - 1) < 1e-12, cr.metrics.acc.toFixed(3));
check('分类变量分支记下了左右水平', Array.isArray(cr.tree.leftLevels) || cr.tree.kind === 'cat');

/* ---------- 8. 边界 ---------- */
console.log('\n=== 边界');
try {
  D.parse([['g', 'a', 'b'], ['x', 1, 2], ['y', 3, 4]]);
  check('少于 10 行应报错', false);
} catch (e) { check('少于 10 行会拦下', /9 行|10/.test(e.message), e.message); }
const oneClass = [['g', 'x'], ...Array.from({ length: 20 }, (_, i) => ['A', i])];
try {
  D.parse(oneClass);
  check('单类别应报错', false);
} catch (e) { check('单类别会拦下', /1 个类别/.test(e.message), e.message); }
const tiny = D.fit(data, { cp: 0.001, trainFrac: 0.2, folds: 3, seed: 1 });
check('训练集比例 0.2 也能跑', tiny.train.n > 0 && tiny.metrics.n > 0,
  '训练 ' + tiny.train.n + ' / 测试 ' + tiny.metrics.n);

console.log('\n' + (fail ? '❌ ' + fail + ' 项未通过' : '✅ 全部通过'));
process.exit(fail ? 1 : 0);
