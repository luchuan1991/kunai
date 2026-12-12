/* 检查瀑布图/力图的几何是否越界、数值是否自洽 */
import fs from 'node:fs';
import { createRequire } from 'node:module';
const require = createRequire(import.meta.url);
require('../webapp/static/tools/shap/shap_core.js');
require('../webapp/static/tools/shap/shap_fig.js');
const S = globalThis.SHAPM, F = globalThis.SHAPF;

const demo = JSON.parse(fs.readFileSync(new URL('../webapp/static/tools/shap/demo_data.json', import.meta.url), 'utf8'));
const data = S.parse(demo.rows, { mode: 'surv', outcome: 'status', time: 'time' });
const m = S.trainRsf(data, { ntree: 100, maxDepth: 5, minLeaf: 5, seed: 42 });
const sm = S.summarize(m, S.shapMatrix(m));
const pred = new Float64Array(data.n);
for (let i = 0; i < data.n; i++) pred[i] = m.predict(i);
const R = {
  n: data.n, p: data.p, names: data.names, cat: data.cat, levels: data.levels,
  display: data.display, cols: data.cols, phi: sm.phi, base: sm.base, pred,
  order: sm.order, meanAbs: sm.meanAbs, model: m,
};

function geom(svg, W) {
  const rects = [...svg.matchAll(/<rect x="([\d.]+)" y="([^"]+)" width="([\d.]+)"/g)]
    .map((x) => ({ x: +x[1], w: +x[3] }));
  const maxRight = rects.length ? Math.max(...rects.map((r) => r.x + r.w)) : 0;
  const minLeft = rects.length ? Math.min(...rects.map((r) => r.x)) : 0;
  return { n: rects.length, maxRight, minLeft, over: maxRight > W + 0.5 || minLeft < 0 };
}

for (const i of [0, 11, 50]) {
  const wf = F.waterfall(R, { width: 800, height: 520, topN: 9, sampleIdx: i, labelSize: 10.5, axisSize: 10 });
  const g = geom(wf, 800);
  const texts = [...wf.matchAll(/<text[^>]*>([^<]*)<\/text>/g)].map((t) => t[1]);
  console.log('瀑布图 样本#' + (i + 1), '条数=' + g.n, '右边界=' + g.maxRight.toFixed(1), g.over ? '!! 越界' : 'OK');
  console.log('  ', texts.filter((t) => /f\(x\)/.test(t)).join(' | '));
  const seg = texts.filter((t) => /^[+-]?\d/.test(t)).map(Number);
  console.log('   段值和=' + seg.reduce((a, b) => a + b, 0).toFixed(3),
    ' f-base=' + (pred[i] - sm.base).toFixed(3));
}

for (const i of [0, 11]) {
  const fo = F.force(R, { width: 820, height: 300, topN: 6, sampleIdx: i });
  const g = geom(fo, 820);
  console.log('力图 样本#' + (i + 1), '条数=' + g.n, '右边界=' + g.maxRight.toFixed(1), g.over ? '!! 越界' : 'OK');
}

const bw = F.beeswarm(R, { width: 820, height: 520, topN: 6 });
const dp = F.dependence(R, { width: 800, height: 500, depFeature: 0 });
const br = F.bar(R, { width: 760, height: 470, topN: 6 });
console.log('蜂巢/依赖/条形 生成：', bw.length, dp.length, br.length, '字节');
console.log('依赖图文本:', [...dp.matchAll(/<text[^>]*>([^<]*)<\/text>/g)].map((t) => t[1]).slice(0, 8).join(' | '));
