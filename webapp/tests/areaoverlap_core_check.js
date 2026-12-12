/* 面积图内核离线自检
 * 用法：node webapp/tests/areaoverlap_core_check.js
 *
 * 重点验：
 *   ① 是「叠加」不是「堆叠」—— 每条曲线都从基线 0 起，不能在上一条的顶上累加；
 *   ② y 轴取整口径（0.99 → 0~1、步长 0.2，与截图一致）；
 *   ③ 半透明填充与边框/图例。
 */
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const win = {};
new Function('window', fs.readFileSync(path.join(ROOT, 'static/tools/areaoverlap/areaoverlap_core.js'), 'utf8'))(win);
const ARO = win.ARO;

const demo = JSON.parse(fs.readFileSync(path.join(ROOT, 'static/tools/areaoverlap/demo_data.json'), 'utf8'));
const data = ARO.parse(demo.rows);
const t0 = Date.now();
const svg = ARO.render(data, ARO.DEFAULT_STYLE);
const ms = Date.now() - t0;

let pass = 0, fail = 0;
function check(name, cond, detail) {
  if (cond) { pass++; console.log('  ✓ ' + name + (detail ? ' — ' + detail : '')); }
  else { fail++; console.log('  ✗ ' + name + (detail ? ' — ' + detail : '')); }
}
const count = (re, s) => ((s || svg).match(re) || []).length;
function areas(s) {
  return [...(s || svg).matchAll(/<path d="([^"]+)" fill="(#[0-9A-Fa-f]{6})" fill-opacity="([\d.]+)"/g)]
    .map((m) => ({ d: m[1], fill: m[2], alpha: +m[3], pts: [...m[1].matchAll(/[ML]\s*([\d.]+) ([-\d.]+)/g)].map((q) => [+q[1], +q[2]]) }));
}

console.log('【解析】');
check('10 个 x 标签 0~9', data.nCat === 10 && data.cats.join('') === '0123456789', data.cats.join(''));
check('4 个系列 a/b/c/d', data.nSeries === 4 && data.series.map((s) => s.name).join('') === 'abcd',
  data.series.map((s) => s.name).join(','));
check('最大值 0.99', data.vmax === 0.99, String(data.vmax));
check('a 列（沿 x）数值 0.65/0.35/0.2/0.7 开头',
  data.series[0].vals.slice(0, 4).join(',') === '0.65,0.35,0.2,0.7', data.series[0].vals.slice(0, 4).join(','));
check('无跳过行', data.skipped === 0);

console.log('\n【y 轴口径】');
check('y 轴 0~1（0.99 向上取整到 1）', data.yMax === 1, String(data.yMax));
check('步长 0.2、共 6 个刻度', data.yStep === 0.2 && data.ticks.length === 6, data.ticks.join(','));
const hr = ARO.parse(demo.rows);
ARO.render(hr, Object.assign({}, ARO.DEFAULT_STYLE, { yHeadroom: 1.5 }));
check('余量调 1.5 → 轴上限抬高', hr.yMax > 1, String(hr.yMax));

console.log('\n【叠加而不是堆叠】');
const as = areas();
check('4 条面积', as.length === 4, as.length + ' 条');
check('每条都从基线起（首点 y = 末点 y = 同一基线值）',
  as.every((a) => Math.abs(a.pts[0][1] - a.pts[a.pts.length - 1][1]) < 0.01),
  as.map((a) => a.pts[0][1].toFixed(1)).join(','));
/* 关键：不堆叠 —— 每条曲线的顶点 y 只由自己的值决定，与别的系列无关 */
const d3 = ARO.parse([['name', 'p', 'q'], ['0', 0.4, 0.3]]);
const svg3 = ARO.render(d3, ARO.DEFAULT_STYLE);
const a3 = [...svg3.matchAll(/<path d="([^"]+)" fill="#[0-9A-Fa-f]{6}" fill-opacity="[\d.]+"/g)]
  .map((m) => [...m[1].matchAll(/[ML]\s*([\d.]+) ([-\d.]+)/g)].map((q) => +q[2]));
/* 单点面积是退化的：M(基线) → L(顶点) → L(基线)。要取顶点得用整条路径的最小 y */
const tops = a3.map((ys) => Math.min(...ys));
check('两系列同点叠加：顶点高度各自独立（不是 0.4 与 0.4+0.3）',
  tops.length === 2 && Math.abs(tops[0] - tops[1]) > 1,
  tops.map((v) => v.toFixed(1)).join(' vs '));
check('数值 0.4 比 0.3 画得高（顶点 y 更小）', tops[0] < tops[1],
  tops[0].toFixed(1) + ' < ' + tops[1].toFixed(1));

console.log('\n【半透明与配色】');
check('默认 alpha 0.5', as.every((a) => Math.abs(a.alpha - 0.5) < 1e-9), as.map((a) => a.alpha).join(','));
check('四色取自图例色块（#E87437/#808A7F/#683325/#51DDD0）',
  as.map((a) => a.fill.toUpperCase()).join(',') === '#E87437,#808A7F,#683325,#51DDD0',
  as.map((a) => a.fill).join(','));
const solid = ARO.render(ARO.parse(demo.rows), Object.assign({}, ARO.DEFAULT_STYLE, { fillAlpha: 1 }));
check('alpha 调到 1 后完全不透明', areas(solid).every((a) => a.alpha === 1));
check('图例色块用不透明原色（比面积深）', count(/<rect [^>]*fill="#E87437"\/>/g) >= 1);

console.log('\n【边框、轴与图例】');
check('四周闭合边框 1 个', count(/<rect [^>]*fill="none" stroke="#333333"/g) === 1);
check('无网格线（默认关）', count(/stroke="#E8E8E8"/g) === 0);
const gridOn = ARO.render(ARO.parse(demo.rows), Object.assign({}, ARO.DEFAULT_STYLE, { grid: true }));
check('打开网格后有 6 条横线', count(/stroke="#E8E8E8"/g, gridOn) === 6,
  count(/stroke="#E8E8E8"/g, gridOn) + ' 条');
const tx = [...svg.matchAll(/<text[^>]*>([^<]*)<\/text>/g)].map((m) => m[1]);
check('轴标题 Group / Value 在', tx.includes('Group') && tx.includes('Value'), tx.filter((t) => ['Group', 'Value'].includes(t)).join(','));
check('y 刻度标签 0/0.2/…/1', ['0', '0.2', '1'].every((v) => tx.includes(v)),
  tx.filter((t) => /^[\d.]+$/.test(t)).join(','));
check('x 标签 0~9 共 10 个', ['0', '9'].every((v) => tx.includes(v)));
check('图例 4 项 a/b/c/d', ['a', 'b', 'c', 'd'].every((v) => tx.includes(v)));
const noLeg = ARO.render(ARO.parse(demo.rows), Object.assign({}, ARO.DEFAULT_STYLE, { legend: false }));
check('关图例后 a/b/c/d 消失',
  !['a', 'b', 'c', 'd'].every((v) => [...noLeg.matchAll(/<text[^>]*>([^<]*)<\/text>/g)].map((m) => m[1]).includes(v)));

console.log('\n【参数与容错】');
check('白底', svg.includes('fill="#FFFFFF"'));
check('标题写进 SVG',
  ARO.render(ARO.parse(demo.rows), Object.assign({}, ARO.DEFAULT_STYLE, { titleText: '四组走势' })).includes('四组走势'));
const custom = ARO.render(ARO.parse(demo.rows), Object.assign({}, ARO.DEFAULT_STYLE, { colors: ['#111111'] }));
check('逐系列自定义色生效', custom.includes('#111111'));
const noFrame = ARO.render(ARO.parse(demo.rows), Object.assign({}, ARO.DEFAULT_STYLE, { frame: false }));
check('关边框后只剩两条轴线', count(/<rect [^>]*fill="none" stroke/g, noFrame) === 0);
const nanD = ARO.parse([['name', 'x'], ['0', 1], ['1', ''], ['2', 3]]);
check('缺测值断口（1 条面积变 2 段）', areas(ARO.render(nanD, ARO.DEFAULT_STYLE)).length === 2,
  areas(ARO.render(nanD, ARO.DEFAULT_STYLE)).length + ' 段');
check('空数据不抛错并给提示', ARO.render(ARO.parse([]), ARO.DEFAULT_STYLE).includes('没有可画的数据'));

console.log('\n【导出】');
const csv = ARO.toCsv(data).split('\n');
check('CSV 11 行（表头 + 10 点）', csv.length === 11, csv.length + ' 行');
check('CSV 表头 name,a,b,c,d', csv[0] === 'name,a,b,c,d', csv[0]);
check('CSV 首行 0,0.65,0.17,0.3,0.64', csv[1] === '0,0.65,0.17,0.3,0.64', csv[1]);

console.log('\n渲染用时 ' + ms + ' ms');
console.log('\n' + (fail === 0 ? '全部通过 ' : '有失败 ') + pass + '/' + (pass + fail));
process.exit(fail === 0 ? 0 : 1);
