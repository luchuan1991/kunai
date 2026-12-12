/* K-means 内核自测：数值正确性 + 与 R 对照 + 边界情况 */
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';

const root = path.resolve(import.meta.dirname, '..');
const require = createRequire(import.meta.url);
require(path.join(root, 'webapp/static/tools/kmeans/kmeans_core.js'));
const K = globalThis.KMEANS;
if (!K) throw new Error('内核没加载上');

const demo = JSON.parse(fs.readFileSync(path.join(root, 'webapp/static/tools/kmeans/demo_data.json'), 'utf8'));
const data = K.parse(demo.rows);
console.log('=== 解析');
console.log('样本', data.n, '指标', data.p, data.names.join('/'), '剔除', data.dropped, '跳过列', data.skipped);

const t0 = Date.now();
const r = K.run(data, { k: 4, maxK: 10, standardize: true, seed: 20261124 });
const ms = Date.now() - t0;
console.log('\n=== 主结果（k=4，标准化）', ms + 'ms');
console.log('WSS', r.wss.toFixed(4), 'R²', r.r2.toFixed(4), '轮廓', r.silhouette.toFixed(3),
  'PCA', r.ratios.map((v) => (v * 100).toFixed(2) + '%').join(' / '));
console.log('簇大小', r.clusters.map((c) => c.n).join(' / '), '合计', r.clusters.reduce((s, c) => s + c.n, 0));
console.log('簇内轮廓', r.clusters.map((c) => c.sil.toFixed(3)).join(' '));

let fail = 0;
function check(name, cond, extra) {
  if (!cond) { fail++; console.log('  ✗ ' + name + (extra ? '  ' + extra : '')); }
  else console.log('  ✓ ' + name + (extra ? '  ' + extra : ''));
}

console.log('\n=== 断言');
check('肘部 WSS 单调下降', r.elbow.points.every((o, i) => i === 0 || o.wss <= r.elbow.points[i - 1].wss + 1e-9),
  r.elbow.points.map((o) => o.wss.toFixed(1)).join('>'));
check('建议 k = 4（与截图一致）', r.elbow.suggest === 4, 'suggest=' + r.elbow.suggest);
check('PCA 解释率与 R prcomp 一致（62.01 / 24.74）',
  Math.abs(r.ratios[0] * 100 - 62.01) < 0.05 && Math.abs(r.ratios[1] * 100 - 24.74) < 0.05,
  r.ratios.map((v) => (v * 100).toFixed(2)).join(' / '));
check('簇大小合计等于样本数', r.clusters.reduce((s, c) => s + c.n, 0) === r.n);
check('簇编号按大小降序', r.clusters.every((c, i) => i === 0 || c.n <= r.clusters[i - 1].n),
  r.clusters.map((c) => c.n).join('/'));
check('轮廓系数在 [-1,1]', r.silhouette >= -1 && r.silhouette <= 1, r.silhouette.toFixed(3));
check('R² 在 (0,1)', r.r2 > 0 && r.r2 < 1, r.r2.toFixed(3));

/* 可复现性 */
const r2 = K.run(data, { k: 4, maxK: 10, standardize: true, seed: 20261124 });
check('同种子结果完全一致', Array.from(r.asg).join() === Array.from(r2.asg).join());
const r3 = K.run(data, { k: 4, maxK: 10, standardize: true, seed: 7 });
console.log('  换种子 WSS：' + r.wss.toFixed(4) + ' vs ' + r3.wss.toFixed(4)
  + '，簇大小 ' + r3.clusters.map((c) => c.n).join('/'));

/* 标准化 vs 不标准化 */
const raw = K.run(data, { k: 4, maxK: 10, standardize: false, seed: 20261124 });
console.log('\n=== 不标准化对照');
console.log('WSS', raw.wss.toFixed(2), '簇大小', raw.clusters.map((c) => c.n).join('/'),
  '与标准化一致？', Array.from(raw.asg).join() === Array.from(r.asg).join());
check('不标准化时结果确实不同（否则标准化开关没生效）',
  Array.from(raw.asg).join() !== Array.from(r.asg).join());

/* 椭圆覆盖率 */
console.log('\n=== 椭圆覆盖率（95% 口径应接近 0.95）');
function inside(el, x, y) {
  const c = Math.cos(-el.ang), s = Math.sin(-el.ang);
  const dx = x - el.cx, dy = y - el.cy;
  const u = (dx * c - dy * s) / el.rx, v = (dx * s + dy * c) / el.ry;
  return u * u + v * v <= 1;
}
r.clusters.forEach((c) => {
  const pts = c.idx.map((i) => [r.xs[i], r.ys[i]]);
  const nIn = pts.filter((p) => inside(c.ellipse, p[0], p[1])).length;
  console.log('  Cluster ' + c.id + '：' + nIn + '/' + pts.length + ' 在椭圆内（'
    + ((nIn / pts.length) * 100).toFixed(0) + '%），半轴 ' + c.ellipse.rx.toFixed(2) + '/' + c.ellipse.ry.toFixed(2));
});
check('χ² 分位（df=2, 95%）≈ 5.991', Math.abs(K.chi2Quantile(2, 0.95) - 5.991) < 1e-3,
  K.chi2Quantile(2, 0.95).toFixed(4));

/* 边界情况 */
console.log('\n=== 边界');
/* k 超过样本数：run() 会先按 maxK 收口再按 n−1 收口，kmeans() 本身则直接抛错 */
let thrown = '';
try { K.kmeans(data.X.flatMap((r) => Array.from(r)), 50, 4, 60, 1, 2); } catch (e) { thrown = e.message; }
check('kmeans 层面拒绝 k > 样本数', /样本数/.test(thrown), thrown);
const big = K.run(data, { k: 60, maxK: 40 });
check('run 层面把 k 收到 n−1 以内并提示', big.k <= 49 && !!big.clamped, 'k=' + big.k + '，' + big.clamped);
const bigK = K.run(data, { k: 12, maxK: 10 });
check('k > maxK 自动降到 maxK 并提示', bigK.k === 10 && /最大聚类数量/.test(bigK.clamped), bigK.clamped);
const k2 = K.run(data, { k: 2, maxK: 3 });
check('k=2 正常', k2.k === 2 && k2.clusters.length === 2);
const one = K.run(data, { k: 2, maxK: 2, nstart: 1 });
check('nstart=1 也能出结果', one.clusters.reduce((s, c) => s + c.n, 0) === 50);

/* 两列数据走原始轴 */
const twoCol = { rows: [['id', 'x', 'y'], ...Array.from({ length: 40 }, (_, i) => ['s' + i,
  (i % 2 ? 3 : 0) + Math.random() * 0.4, (i % 2 ? 0 : 3) + Math.random() * 0.4])] };
const d2 = K.parse(twoCol.rows);
const r4 = K.run(d2, { k: 2, maxK: 4 });
check('两列数据用原始轴、不走 PCA', r4.projKind === 'raw' && r4.axisX.indexOf('x') === 0, r4.axisX + ' / ' + r4.axisY);
check('两列数据能分开两团', r4.clusters.every((c) => c.n === 20), r4.clusters.map((c) => c.n).join('/'));

/* 缺失与非数值列 */
const messy = { rows: [['id', 'a', 'b', 'group'], ['s1', 1, 2, 'X'], ['s2', 2, 3, 'X'], ['s3', 3, '', 'Y'],
  ['s4', 4, 5, 'Y'], ['s5', 5, 6, 'X'], ['s6', 6, 7, 'Y']] };
const dm = K.parse(messy.rows);
check('非数值列被跳过', dm.skipped.length === 1 && dm.skipped[0] === 'group', dm.skipped.join(','));
check('缺行被剔除', dm.dropped === 1 && dm.n === 5, 'n=' + dm.n + ' dropped=' + dm.dropped);

console.log('\n' + (fail ? '❌ ' + fail + ' 项未通过' : '✅ 全部通过'));
process.exit(fail ? 1 : 0);
