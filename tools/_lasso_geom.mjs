/* LASSO 三张图的几何与文本检查 */
import fs from 'node:fs';
import { createRequire } from 'node:module';
const require = createRequire(import.meta.url);
require('../webapp/static/tools/lasso/lasso_core.js');
require('../webapp/static/tools/lasso/lasso_fig.js');
const L = globalThis.LASSO, F = globalThis.LASSOF;

const demo = JSON.parse(fs.readFileSync(new URL('../webapp/static/tools/lasso/demo_data.json', import.meta.url), 'utf8'));
const data = L.parse(demo.rows);
const path = L.fitFull(data, 100);
const cv = L.crossValidate(data, path.lambdas, 10, 20261124);

const st = { width: 800, height: 520, font: 'Arial', labelSize: 11, axisSize: 10, titleSize: 15, lineWidth: 1.5 };

function geom(svg, W, H, tag) {
  const rects = [...svg.matchAll(/<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)"/g)]
    .map((x) => ({ x: +x[1], y: +x[2], w: +x[3], h: +x[4] }));
  const bad = rects.filter((r) => r.x < -0.5 || r.y < -0.5 || r.x + r.w > W + 0.5 || r.y + r.h > H + 0.5);
  console.log(tag, 'svg=' + svg.length + 'B', 'rect=' + rects.length, bad.length ? ('越界 ' + bad.length) : 'OK');
  return svg;
}

const p1 = geom(F.pathFig(path, data, cv, st), 800, 520, '路径图');
const p2 = geom(F.cvFig(path, data, cv, { width: 760, height: 500, font: 'Arial', axisSize: 10, titleSize: 15 }), 760, 500, 'CV 图');
const p3 = geom(F.tableFig(path, data, cv, { width: 720, height: 0, font: 'Arial', labelSize: 11 }), 720, 600, '系数表');

const texts = (svg) => [...svg.matchAll(/<text[^>]*>([^<]*)<\/text>/g)].map((t) => t[1]);
console.log('\n路径图文本:', texts(p1).join(' | ').slice(0, 320));
console.log('\nCV 图文本:', texts(p2).join(' | ').slice(0, 320));
console.log('\n系数表文本:', texts(p3).join(' | ').slice(0, 400));

fs.writeFileSync('D:/kunai_npu/_outputs/lasso_path.svg', p1);
fs.writeFileSync('D:/kunai_npu/_outputs/lasso_cv.svg', p2);
fs.writeFileSync('D:/kunai_npu/_outputs/lasso_table.svg', p3);
console.log('\nSVG 已写入 _outputs/');
