/* DCA 内核自测：净获益公式、参考线、归一化、耗时 */
import fs from 'node:fs';
import { createRequire } from 'node:module';
const require = createRequire(import.meta.url);
require('../webapp/static/tools/dca/dca_core.js');
const D = globalThis.DCA;

const demo = JSON.parse(fs.readFileSync(new URL('../webapp/static/tools/dca/demo_data.json', import.meta.url), 'utf8'));
const data = D.parse(demo.rows);
console.log('n=' + data.n, '阳性 ' + data.nPos + ' / 阴性 ' + data.nNeg, '患病率 ' + (data.prev * 100).toFixed(1) + '%');
console.log('模型：', data.models.map((m) => m.name + '(' + m.how + ', ' + m.min + '~' + m.max + ')').join('  '));
console.log('被归一化的列：', data.normalized.length ? data.normalized.join(',') : '无');

const t0 = performance.now();
const res = D.compute(data, {});
console.log('阈值点 ' + res.pts.length + ' 个，耗时 ' + (performance.now() - t0).toFixed(1) + 'ms');

// 1) All 线手算对照
const chk = [0.05, 0.2, 0.35];
console.log('\nAll 线核对：');
chk.forEach((pt) => {
  const idx = res.pts.findIndex((v) => Math.abs(v - pt) < 1e-9);
  const manual = data.prev - (1 - data.prev) * (pt / (1 - pt));
  console.log('  pt=' + pt + '  计算=' + res.all[idx].toFixed(6) + '  手算=' + manual.toFixed(6)
    + (Math.abs(res.all[idx] - manual) < 1e-9 ? '  ✓' : '  ✗'));
});

// 2) 模型 NB 手算对照（第一个模型，pt=0.2）
const pt = 0.2;
const idx = res.pts.findIndex((v) => Math.abs(v - pt) < 1e-9);
const m0 = data.models[0];
let tp = 0, fp = 0;
for (let i = 0; i < data.n; i++) {
  if (m0.p[i] >= pt) { if (data.y[i]) tp++; else fp++; }
}
const manualNb = tp / data.n - (fp / data.n) * (pt / (1 - pt));
console.log('\n模型 NB 核对（' + m0.name + '，pt=0.2）：TP=' + tp + ' FP=' + fp
  + '  计算=' + res.series[0].nb[idx].toFixed(6) + '  手算=' + manualNb.toFixed(6)
  + (Math.abs(res.series[0].nb[idx] - manualNb) < 1e-9 ? '  ✓' : '  ✗'));

// 3) 端点行为
const first = res.series.map((s) => s.nb[0]);
const last = res.series.map((s) => s.nb[s.nb.length - 1]);
console.log('\npt=0.01 时各模型 NB：' + first.map((v) => v.toFixed(3)).join(' / ')
  + '（应接近患病率 ' + data.prev.toFixed(3) + '）');
console.log('pt=0.99 时各模型 NB：' + last.map((v) => v.toFixed(3)).join(' / ') + '（应接近 0）');

// 4) 与 All / None 的比较：统计每个模型高出 All 的阈值区间
console.log('\n相对 All 的净获益（NB_model − NB_All）：');
res.series.forEach((s, i) => {
  let better = 0, total = 0;
  for (let k = 0; k < res.pts.length; k++) {
    total++;
    if (s.nb[k] > res.all[k] + 1e-9) better++;
  }
  const maxGain = Math.max.apply(null, s.nb.map((v, k) => v - res.all[k]));
  console.log('  ' + s.name.padEnd(8) + ' 有 ' + better + '/' + total + ' 个阈值高于 All，'
    + '最大超出 ' + maxGain.toFixed(4));
});

// 5) 曲线形状：中段应高于 None
console.log('\npt=0.3 时：' + res.series.map((s, i) => {
  const k = res.pts.findIndex((v) => Math.abs(v - 0.3) < 1e-9);
  return s.name + '=' + s.nb[k].toFixed(3);
}).join('  ') + '  All=' + res.all[res.pts.findIndex((v) => Math.abs(v - 0.3) < 1e-9)].toFixed(3));
