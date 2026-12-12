/* LASSO 内核自测：路径端点、CV 形状、λ.min/1se、耗时
 * 用法：node tools/_lasso_selftest.mjs
 */
import fs from 'node:fs';
import { createRequire } from 'node:module';
const require = createRequire(import.meta.url);
require('../webapp/static/tools/lasso/lasso_core.js');
const L = globalThis.LASSO;

const demo = JSON.parse(fs.readFileSync(new URL('../webapp/static/tools/lasso/demo_data.json', import.meta.url), 'utf8'));

const data = L.parse(demo.rows);
console.log('n=' + data.n, 'p=' + data.p, '正类=' + data.posLabel, '(' + data.nPos + '/' + data.nNeg + ')',
  '特征=' + data.names.join(','));

const t0 = performance.now();
const path = L.fitFull(data, 100);
const tFit = performance.now() - t0;
console.log('\n路径拟合 ' + tFit.toFixed(0) + 'ms，λ 共 ' + path.lambdas.length + ' 个');
console.log('λ 范围 ' + path.lambdas[0].toExponential(3) + ' → ' + path.lambdas[path.lambdas.length - 1].toExponential(3));
console.log('df 序列（每 10 个取一个）：', path.df.filter((_, i) => i % 10 === 0).join(' '));

const t1 = performance.now();
const cv = L.crossValidate(data, path.lambdas, 10, 20261124, (k, K) => {
  if (k === K) process.stdout.write('');
});
const tCv = performance.now() - t1;
console.log('\n10 折 CV ' + tCv.toFixed(0) + 'ms');
console.log('λ.min  index=' + cv.iMin, 'λ=' + path.lambdas[cv.iMin].toExponential(3),
  'cvm=' + cv.cvm[cv.iMin].toFixed(4), '±' + cv.cvsd[cv.iMin].toFixed(4), 'df=' + path.df[cv.iMin]);
console.log('λ.1se  index=' + cv.i1se, 'λ=' + path.lambdas[cv.i1se].toExponential(3),
  'cvm=' + cv.cvm[cv.i1se].toFixed(4), 'df=' + path.df[cv.i1se]);

console.log('\n系数（原始尺度）：');
const a = L.coefAt(path, cv.iMin), b = L.coefAt(path, cv.i1se);
console.log('  Intercept   min=' + a.intercept.toFixed(4) + '  1se=' + b.intercept.toFixed(4));
data.names.forEach((nm, j) => {
  if (Math.abs(a.beta[j]) > 1e-8 || Math.abs(b.beta[j]) > 1e-8) {
    console.log('  ' + nm.padEnd(4) + ' min=' + a.beta[j].toFixed(4).padStart(9) + '   1se=' + b.beta[j].toFixed(4).padStart(9));
  }
});

// 预测与类别分离度
const pr = L.predictAt(path, data, cv.iMin);
let pPos = 0, pNeg = 0;
for (let i = 0; i < data.n; i++) { if (data.y[i] > 0.5) pPos += pr[i]; else pNeg += pr[i]; }
console.log('\n平均预测概率：正类 ' + (pPos / data.nPos).toFixed(3) + '，负类 ' + (pNeg / data.nNeg).toFixed(3));

// 自检：λ_max 处应全为 0；CV 曲线应呈 U 形（两端高于最小值）
const firstDf = path.df[0];
const minIdx = cv.iMin;
const leftAvg = cv.cvm.slice(0, Math.max(1, minIdx)).reduce((s, v) => s + v, 0) / Math.max(1, minIdx);
const rightAvg = cv.cvm.slice(minIdx + 1).reduce((s, v) => s + v, 0) / Math.max(1, cv.cvm.length - minIdx - 1);
console.log('\n自检：λ_max 处 df=' + firstDf + (firstDf === 0 ? '  ✓' : '  ✗ 应为 0'));
console.log('  CV 左端均值 ' + leftAvg.toFixed(4) + '，最小值 ' + cv.cvm[minIdx].toFixed(4)
  + '，右端均值 ' + rightAvg.toFixed(4)
  + (rightAvg > cv.cvm[minIdx] ? '  ✓ 右侧上升（λ 过大欠拟合）' : '  ✗ 右侧未上升'));
