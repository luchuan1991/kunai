/* SHAP 内核自测：两个模型 + 可加性 + 变量排序 + 耗时
 * 用法：node tools/_shap_selftest.mjs
 */
import fs from 'node:fs';
import { createRequire } from 'node:module';
const require = createRequire(import.meta.url);
require('../webapp/static/tools/shap/shap_core.js');
const S = globalThis.SHAPM;

const demo = JSON.parse(fs.readFileSync(new URL('../webapp/static/tools/shap/demo_data.json', import.meta.url), 'utf8'));

function run(mode, opts) {
  const data = S.parse(demo.rows, { mode, outcome: 'status', time: 'time', includeTime: !!opts.includeTime });
  const t0 = performance.now();
  const model = mode === 'surv' ? S.trainRsf(data, opts) : S.trainGbdt(data, opts);
  const tTrain = performance.now() - t0;
  const t1 = performance.now();
  const sm = S.shapMatrix(model);
  const sum = S.summarize(model, sm);
  const tShap = performance.now() - t1;

  // 可加性自检
  let maxErr = 0;
  for (let i = 0; i < data.n; i++) {
    let s = sum.base;
    for (let j = 0; j < data.p; j++) s += sum.phi[i * data.p + j];
    maxErr = Math.max(maxErr, Math.abs(s - model.predict(i)));
  }
  return { data, model, sum, tTrain, tShap, maxErr };
}

function show(title, r) {
  console.log('\n=== ' + title + ' ===');
  console.log('n=' + r.data.n + ' p=' + r.data.p
    + ' 特征=' + r.data.names.join(',')
    + '\n训练 ' + r.tTrain.toFixed(0) + 'ms  SHAP ' + r.tShap.toFixed(0) + 'ms'
    + '  ' + r.model.metric.label + '=' + r.model.metric.value.toFixed(3)
    + '  可加性最大误差=' + r.maxErr.toExponential(2)
    + (r.model.tEval ? '  t=' + r.model.tEval : ''));
  const top = r.sum.order.slice(0, 8);
  console.log('  base=' + r.sum.base.toFixed(4));
  top.forEach((j) => {
    let lo = Infinity, hi = -Infinity;
    for (let i = 0; i < r.data.n; i++) {
      const v = r.data.cols[j][i];
      if (v < lo) lo = v;
      if (v > hi) hi = v;
    }
    console.log('  ' + r.data.names[j].padEnd(9)
      + ' mean|SHAP|=' + r.sum.meanAbs[j].toFixed(4).padStart(8)
      + '  meanSHAP=' + r.sum.meanSigned[j].toFixed(4).padStart(8)
      + '  范围 ' + lo + '~' + hi
      + (r.data.cat[j] ? ' [分类]' : ''));
  });
}

const a = run('surv', { ntree: 100, maxDepth: 5, minLeaf: 5, seed: 42 });
show('生存分析随机森林（time 不进特征）', a);

const b = run('xgb', { ntree: 100, maxDepth: 3, minLeaf: 5, seed: 42 });
show('XGBoost（平方损失 GBDT）', b);

const c = run('surv', { ntree: 100, maxDepth: 5, minLeaf: 5, seed: 42, includeTime: true });
show('生存 RF + 把 time 也当特征（泄漏对照）', c);

console.log('\n分类列判定：', a.data.cat.map((x, j) => a.data.names[j] + (x ? '(cat ' + (a.data.levels[j] || []).join('/') + ')' : '(num)')).join('  '));
console.log('剔除行：结局空 ' + a.data.dropped + '，时间非法 ' + a.data.droppedTime);
