/* 七模型 ROC 内核自测：AUC 量级、ROC 单调性、指标自洽、耗时 */
import fs from 'node:fs';
import { createRequire } from 'node:module';
const require = createRequire(import.meta.url);
require('../webapp/static/tools/mlmodels/mlmodels_core.js');
const M = globalThis.MLMS;

const demo = JSON.parse(fs.readFileSync(new URL('../webapp/static/tools/mlmodels/demo_data.json', import.meta.url), 'utf8'));
const data = M.parse(demo.rows, demo.groups);
console.log('样本 ' + data.n + '（正类 ' + data.levels[1] + ' ' + data.nPos + '，负类 ' + data.levels[0] + ' ' + data.nNeg + '）'
  + ' × 特征 ' + data.p);
console.log('两表对齐：缺分组 ' + data.droppedMissing + '，分组表多余样本 ' + data.extraSamples);

const t0 = performance.now();
const res = M.run(data, { K: 10, seed: 20261124 }, (i, n, id) => {
  process.stdout.write('  [' + i + '/' + n + '] ' + id + '  ');
});
console.log('\n总耗时 ' + (performance.now() - t0).toFixed(0) + 'ms，' + res.K + ' 折');

console.log('\n模型'.padEnd(22) + 'AUC    准确率  敏感度  特异度  阈值    F1');
res.rows.forEach((r) => {
  console.log(r.label.padEnd(22)
    + r.auc.toFixed(4) + '  ' + r.acc.toFixed(3) + '   ' + r.sens.toFixed(3) + '   ' + r.spec.toFixed(3)
    + '   ' + r.thr.toFixed(2) + '   ' + r.f1.toFixed(3));
});

// 自检
let bad = [];
res.rows.forEach((r) => {
  const { fpr, tpr } = r.roc;
  for (let i = 1; i < fpr.length; i++) {
    if (fpr[i] < fpr[i - 1] - 1e-12) bad.push(r.id + ' fpr 非单调');
    if (tpr[i] < tpr[i - 1] - 1e-12) bad.push(r.id + ' tpr 非单调');
  }
  if (fpr[0] !== 0 || tpr[0] !== 0) bad.push(r.id + ' 起点不是 (0,0)');
  if (Math.abs(fpr[fpr.length - 1] - 1) > 1e-9 || Math.abs(tpr[tpr.length - 1] - 1) > 1e-9) bad.push(r.id + ' 终点不是 (1,1)');
  if (!(r.auc >= 0.45 && r.auc <= 1)) bad.push(r.id + ' AUC 异常 ' + r.auc);
  if (!(r.sens >= 0 && r.sens <= 1 && r.spec >= 0 && r.spec <= 1)) bad.push(r.id + ' 敏感度/特异度越界');
});
console.log('\n自检：' + (bad.length ? '✗ ' + bad.join('；') : '✓ 全部通过（ROC 单调、端点齐全、指标在 0–1）'));
console.log('AUC 排序：' + res.rows.map((r) => r.label + '=' + r.auc.toFixed(3)).join(' > '));

// 与随机分类器对照：标签打乱后 AUC 应接近 0.5
const shuffled = new Uint8Array(data.y);
const rnd = M.mulberry32(7);
for (let i = shuffled.length - 1; i > 0; i--) { const j = Math.floor(rnd() * (i + 1)); const t = shuffled[i]; shuffled[i] = shuffled[j]; shuffled[j] = t; }
const fake = { ...data, y: shuffled };
const res2 = M.run(fake, { K: 5, seed: 3, models: ['rf'] }, null);
console.log('打乱标签后 RF 的 AUC = ' + res2.rows[0].auc.toFixed(3) + '（应接近 0.5）');
