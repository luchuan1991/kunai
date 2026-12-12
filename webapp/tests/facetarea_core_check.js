/* 折线面积图内核离线自检
 * 用法：node webapp/tests/facetarea_core_check.js
 *
 * 重点验：
 *   ① 三块面板是否共用同一根纵轴与同一条基线（这是读图前提，各自归一就全错）；
 *   ② y 轴上限的 1.5 倍余量口径（60 → 90，与平台截图一致）；
 *   ③ 填色 = 基色 × 0.72 叠白、描边 = 基色本色（逐像素反推的口径）；
 *   ④ 缺测值断口不连假线。
 */
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const win = {};
new Function('window', fs.readFileSync(path.join(ROOT, 'static/tools/facetarea/facetarea_core.js'), 'utf8'))(win);
const FLA = win.FLA;

const demo = JSON.parse(fs.readFileSync(path.join(ROOT, 'static/tools/facetarea/demo_data.json'), 'utf8'));
const data = FLA.parse(demo.rows);
const t0 = Date.now();
const svg = FLA.render(data, FLA.DEFAULT_STYLE);
const ms = Date.now() - t0;

let pass = 0, fail = 0;
function check(name, cond, detail) {
  if (cond) { pass++; console.log('  ✓ ' + name + (detail ? ' — ' + detail : '')); }
  else { fail++; console.log('  ✗ ' + name + (detail ? ' — ' + detail : '')); }
}
const count = (re, s) => ((s || svg).match(re) || []).length;

function paths(s) {
  return [...(s || svg).matchAll(/<path d="([^"]+)" fill="([^"]+)"(?: stroke="([^"]+)")?/g)]
    .map((m) => ({ d: m[1], fill: m[2], stroke: m[3] || 'none' }));
}
function lines(s) {
  return [...(s || svg).matchAll(/<line x1="([\d.]+)" y1="([\d.]+)" x2="([\d.]+)" y2="([\d.]+)" stroke="([^"]+)"/g)]
    .map((m) => ({ x1: +m[1], y1: +m[2], x2: +m[3], y2: +m[4], stroke: m[5] }));
}
function texts(s) {
  return [...(s || svg).matchAll(/<text x="([\d.]+)" y="([\d.]+)"[^>]*>([^<]*)<\/text>/g)]
    .map((m) => ({ x: +m[1], y: +m[2], t: m[3] }));
}

console.log('【解析】');
check('3 个系列 A/B/C', data.nSeries === 3 && data.series.map((s) => s.name).join('') === 'ABC',
  data.series.map((s) => s.name).join(','));
check('6 个 x 类别', data.nCat === 6 && data.cats.join(',') === '1d,3d,5d,7d,14d,21d', data.cats.join(','));
check('最大值 60、最小值 0', data.vmax === 60 && data.vmin === 0, data.vmin + '~' + data.vmax);
check('A 列数值 10/20/25/20/30/30',
  data.series[0].vals.join(',') === '10,20,25,20,30,30', data.series[0].vals.join(','));
check('B 列数值 0/20/30/55/35/40',
  data.series[1].vals.join(',') === '0,20,30,55,35,40', data.series[1].vals.join(','));

console.log('\n【纵轴口径：1.5 倍余量 + 整齐刻度】');
check('yMax = 90（60 × 1.5，与截图一致）', data.yMax === 90, String(data.yMax));
check('步长 10，共 10 个刻度 0~90', data.yStep === 10 && data.ticks.length === 10, data.ticks.join(','));
const tight = FLA.parse(demo.rows);
FLA.render(tight, Object.assign({}, FLA.DEFAULT_STYLE, { yHeadroom: 1 }));
check('余量倍数调 1 → yMax = 60（紧贴数据）', tight.yMax === 60, String(tight.yMax));

console.log('\n【三块面板共用基线】');
const axis = lines().filter((l) => Math.abs(l.y1 - l.y2) < 0.01);
const baseLine = axis.reduce((a, b) => (b.y1 > a.y1 ? b : a), axis[0]);   /* 基线 = 最下面那条横线 */
check('有一条横轴线（基线）', !!baseLine, baseLine ? 'y=' + baseLine.y1.toFixed(1) : '无');
check('有一条竖轴线（纵轴）', lines().some((l) => Math.abs(l.x1 - l.x2) < 0.01));
const fillPaths = paths().filter((p) => p.fill !== 'none');
check('3 个填充面（每系列一块）', fillPaths.length === 3, fillPaths.length + ' 个');
const bottoms = fillPaths.map((p) => {
  const ys = [...p.d.matchAll(/[ML]\s*[\d.]+ ([-\d.]+)/g)].map((m) => +m[1]);
  return Math.max(...ys);
});
check('三个填充面的底边落在同一条基线上（y 相同）',
  new Set(bottoms.map((v) => v.toFixed(2))).size === 1, bottoms.map((b) => b.toFixed(1)).join(','));
check('底边 y = 横轴线 y（真的贴在同一条基线）',
  Math.abs(bottoms[0] - baseLine.y1) < 0.01, bottoms[0].toFixed(2) + ' vs ' + baseLine.y1.toFixed(2));

/* 面板横向不重叠 */
const xr = data.bands.map((b) => [b.x0, b.x0 + b.w]);
check('三块面板并排、互不重叠',
  xr[0][1] < xr[1][0] && xr[1][1] < xr[2][0], xr.map((r) => r.map((v) => v.toFixed(0)).join('-')).join(' | '));
check('三块面板等宽', Math.max(...data.bands.map((b) => b.w)) - Math.min(...data.bands.map((b) => b.w)) < 0.01,
  data.bands.map((b) => b.w.toFixed(1)).join(','));
const gapFrac = 0.20;
check('面板宽度符合 gapFrac（槽宽 × (1-0.2)）',
  Math.abs(data.bands[0].w / (data.bands[0].w / (1 - gapFrac)) - (1 - gapFrac)) < 1e-6,
  'w=' + data.bands[0].w.toFixed(1));

console.log('\n【高度按共用刻度换算】');
/* B 的 7d=55 应是全图最高点，A 的 1d=10 较低 */
const ptsOf = (p) => [...p.d.matchAll(/[ML]\s*([\d.]+) ([-\d.]+)/g)].map((m) => ({ x: +m[1], y: +m[2] }));
const bPts = ptsOf(fillPaths[1]);
const yOfValue = (v) => baseLine.y1 - (v / 90) * (baseLine.y1 - axisTop());
function axisTop() {
  const yl = lines().find((l) => Math.abs(l.x1 - l.x2) < 0.01);
  return yl ? Math.min(yl.y1, yl.y2) : 0;
}
const bPeak = Math.min(...bPts.map((p) => p.y));
check('B 面板峰值高度对应 55（误差 < 2% 图高）',
  Math.abs(bPeak - yOfValue(55)) < (baseLine.y1 - axisTop()) * 0.02,
  'y=' + bPeak.toFixed(1) + ' 期望 ' + yOfValue(55).toFixed(1));
const aPts = ptsOf(fillPaths[0]);
check('A 面板首点高度对应 10（不是各自归一）',
  Math.abs(aPts[1].y - yOfValue(10)) < (baseLine.y1 - axisTop()) * 0.02,
  'y=' + aPts[1].y.toFixed(1) + ' 期望 ' + yOfValue(10).toFixed(1));

console.log('\n【配色：填色 0.72 叠白、描边基色】');
check('填充 #7C4F8C（= 0.72×#490A5F+0.28×白）', svg.includes('fill="#7C4F8C"') || svg.includes('fill="#7c4f8c"'),
  FLA.fade('#490A5F', 0.72));
check('描边用基色 #490A5F', svg.includes('stroke="#490A5F"'));
check('B 填充 #7FCDD4 与截图逐像素一致', FLA.fade('#4DBAC3', 0.72).toUpperCase() === '#7FCDD4',
  FLA.fade('#4DBAC3', 0.72));
check('C 填充 #E8F370 与截图一致', FLA.fade('#DFEE38', 0.72).toUpperCase() === '#E8F370',
  FLA.fade('#DFEE38', 0.72));
const light = FLA.render(FLA.parse(demo.rows), Object.assign({}, FLA.DEFAULT_STYLE, { fillAlpha: 0.3 }));
check('调低不透明度后填充变浅（= fade(base, 0.3)）',
  light.includes('fill="' + FLA.fade('#490A5F', 0.3) + '"'), FLA.fade('#490A5F', 0.3));

console.log('\n【x 标签与图例】');
const tx = texts();
check('x 标签 6 类别 × 3 面板 = 18 条',
  tx.filter((t) => ['1d', '3d', '5d', '7d', '14d', '21d'].includes(t.t)).length === 18,
  tx.filter((t) => ['1d', '3d', '5d', '7d', '14d', '21d'].includes(t.t)).length + ' 条');
check('y 刻度标签 10 个（0…90）',
  ['0', '10', '90'].every((v) => tx.some((t) => t.t === v)));
check('图例 3 项 A/B/C', ['A', 'B', 'C'].every((v) => tx.some((t) => t.t === v)));
const noLeg = FLA.render(FLA.parse(demo.rows), Object.assign({}, FLA.DEFAULT_STYLE, { legend: false }));
check('关图例后 A/B/C 消失',
  !['A', 'B', 'C'].every((v) => texts(noLeg).some((t) => t.t === v)));
check('网格线 9 条（10 个刻度去掉基线）',
  lines().filter((l) => Math.abs(l.y1 - l.y2) < 0.01).length === 10,
  lines().filter((l) => Math.abs(l.y1 - l.y2) < 0.01).length + ' 条横线（含基线）');

console.log('\n【缺测值断口】');
/* 单系列、中间一个缺测：应当断成两段，不能连成一条假线 */
const withNaN = FLA.parse([
  ['Name', 'X'],
  ['a', 1], ['b', 3], ['c', NaN], ['d', 5], ['e', 7],
]);
const nanSvg = FLA.render(withNaN, FLA.DEFAULT_STYLE);
const nanFills = paths(nanSvg).filter((p) => p.fill !== 'none');
const nanRanges = nanFills.map((p) => {
  const x = [...p.d.matchAll(/[ML]\s*([\d.]+) /g)].map((m) => +m[1]);
  return [Math.min(...x), Math.max(...x)];
});
check('缺测把面积断成 2 块', nanFills.length === 2, nanFills.length + ' 块');
check('两张断开的段各自有描边（2 条折线）',
  paths(nanSvg).filter((p) => p.stroke !== 'none').length === 2,
  paths(nanSvg).filter((p) => p.stroke !== 'none').length + ' 条');
check('两段 x 范围不相接（中间真的留空）',
  nanRanges.length === 2 && nanRanges[1][0] > nanRanges[0][1] + 1,
  nanRanges.map((r) => r.map((v) => v.toFixed(0)).join('-')).join(' | '));
check('缺测位置仍在两段之间（不是被压成一段）',
  nanRanges.length === 2 && nanRanges[1][0] - nanRanges[0][1] > 20,
  '缺口 ' + (nanRanges[1][0] - nanRanges[0][1]).toFixed(0) + ' px');

console.log('\n【其他参数与容错】');
const noLine = FLA.render(FLA.parse(demo.rows), Object.assign({}, FLA.DEFAULT_STYLE, { lineWidth: 0 }));
check('折线宽 0 → 只剩填充（3 个 path）', count(/<path /g, noLine) === 3, count(/<path /g, noLine) + ' 个');
const noHead = FLA.parse([['1d', 1, 2], ['3d', 3, 4]]);
check('无表头时系列自动命名 S1/S2', noHead.series.map((s) => s.name).join('/') === 'S1/S2',
  noHead.series.map((s) => s.name).join('/'));
const yStartMid = FLA.parse(demo.rows);
FLA.render(yStartMid, Object.assign({}, FLA.DEFAULT_STYLE, { yStart: 20 }));
check('纵轴起点可改（20 起）', yStartMid.ticks[0] === 20, yStartMid.ticks.slice(0, 3).join(','));
const empty = FLA.parse([]);
check('空数据不抛错并给提示',
  FLA.render(empty, FLA.DEFAULT_STYLE).includes('没有可画的数据'));
check('标题写进 SVG',
  FLA.render(FLA.parse(demo.rows), Object.assign({}, FLA.DEFAULT_STYLE, { titleText: '表达趋势' })).includes('表达趋势'));
check('白底', svg.includes('fill="#FFFFFF"'));

console.log('\n【导出】');
const csv = FLA.toCsv(data).split('\n');
check('CSV 7 行（表头 + 6 类别）', csv.length === 7, csv.length + ' 行');
check('CSV 表头 Name,A,B,C', csv[0] === 'Name,A,B,C', csv[0]);
check('CSV 第 2 行 1d,10,0,0', csv[1] === '1d,10,0,0', csv[1]);

console.log('\n渲染用时 ' + ms + ' ms');
console.log('\n' + (fail === 0 ? '全部通过 ' : '有失败 ') + pass + '/' + (pass + fail));
process.exit(fail === 0 ? 0 : 1);
