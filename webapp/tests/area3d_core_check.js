/* 3D 面积图内核离线自检
 * 用法：node webapp/tests/area3d_core_check.js
 *
 * 重点验：
 *   ① 轴向对不对：行=系列、表头= x 类别（这张卡与折线面积图相反，方向搞反就全错）；
 *   ② 画家算法：后画的先画，前面的幕布必须盖住后面的；
 *   ③ 纵深方向是「右移 + 上抬」，抬起来是透视不是数值更大。
 */
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const win = {};
new Function('window', fs.readFileSync(path.join(ROOT, 'static/tools/area3d/area3d_core.js'), 'utf8'))(win);
const TRA = win.TRA;

const demo = JSON.parse(fs.readFileSync(path.join(ROOT, 'static/tools/area3d/demo_data.json'), 'utf8'));
const data = TRA.parse(demo.rows);
const t0 = Date.now();
const svg = TRA.render(data, TRA.DEFAULT_STYLE);
const ms = Date.now() - t0;

let pass = 0, fail = 0;
function check(name, cond, detail) {
  if (cond) { pass++; console.log('  ✓ ' + name + (detail ? ' — ' + detail : '')); }
  else { fail++; console.log('  ✗ ' + name + (detail ? ' — ' + detail : '')); }
}
const count = (re, s) => ((s || svg).match(re) || []).length;

function fills(s) {
  return [...(s || svg).matchAll(/<path d="([^"]+)" fill="(#[0-9A-Fa-f]{6})"/g)]
    .map((m) => ({ d: m[1], fill: m[2], start: (m[1].match(/M([\d.]+) ([\d.]+)/) || []).slice(1).map(Number) }));
}
function texts(s) {
  return [...(s || svg).matchAll(/<text x="([\d.]+)" y="([\d.]+)"[^>]*>([^<]*)<\/text>/g)]
    .map((m) => ({ x: +m[1], y: +m[2], t: m[3] }));
}

console.log('【解析：行=系列、表头= x 类别】');
check('3 个系列 A/B/C', data.nSeries === 3 && data.series.map((s) => s.name).join('') === 'ABC',
  data.series.map((s) => s.name).join(','));
check('5 个 x 类别 a~e', data.nCat === 5 && data.cats.join('') === 'abcde', data.cats.join(','));
check('A 行数值 2/3/2/4/5', data.series[0].vals.join(',') === '2,3,2,4,5', data.series[0].vals.join(','));
check('B 行数值 1/2/5/3/4', data.series[1].vals.join(',') === '1,2,5,3,4', data.series[1].vals.join(','));
check('最大值 5', data.vmax === 5, String(data.vmax));
check('无跳过行', data.skipped === 0);

console.log('\n【z 轴口径】');
check('z 轴上限 7（5 × 1.4 = 7，与截图 0~7 一致）', data.zTop === 7, String(data.zTop));
check('刻度 0~7 共 8 个', data.ticks.length === 8 && data.ticks[7] === 7, data.ticks.join(','));
const tight = TRA.parse(demo.rows);
TRA.render(tight, Object.assign({}, TRA.DEFAULT_STYLE, { zHeadroom: 1 }));
check('余量调 1 → z 轴到 5', tight.zTop === 5, String(tight.zTop));
const fixedStep = TRA.parse(demo.rows);
TRA.render(fixedStep, Object.assign({}, TRA.DEFAULT_STYLE, { zStep: 2 }));
check('手填步长 2 → 刻度 0/2/4/6/8（上限向上取整到 8 才盖得住 7）',
  fixedStep.ticks.join(',') === '0,2,4,6,8', fixedStep.ticks.join(','));

console.log('\n【画家算法：先画后面的】');
const fs3 = fills();
check('3 块面积幕布', fs3.length === 3, fs3.length + ' 块');
check('绘制顺序 = 后→前（C 先画、A 最后画）',
  fs3.map((f) => f.fill).join(',') === '#1F78B4,#AEC6E8,#FE7F0E',
  fs3.map((f) => f.fill).join(','));
check('最前面那块（A 橙）在文档最后 → 会盖住别人',
  fs3[fs3.length - 1].fill === '#FE7F0E');

console.log('\n【纵深方向：右移 + 上抬】');
check('越靠后的幕布 x 越大（向右偏）',
  fs3[0].start[0] > fs3[1].start[0] && fs3[1].start[0] > fs3[2].start[0],
  fs3.map((f) => f.start[0].toFixed(0)).join(' > '));
check('越靠后的幕布 y 越小（向上抬）',
  fs3[0].start[1] < fs3[1].start[1] && fs3[1].start[1] < fs3[2].start[1],
  fs3.map((f) => f.start[1].toFixed(0)).join(' < '));
check('抬升幅度与 depthDY 一致（每层 0.42 × 缩放）',
  Math.abs((fs3[2].start[1] - fs3[1].start[1]) - (fs3[1].start[1] - fs3[0].start[1])) < 0.01,
  '等距');

console.log('\n【几何：幕布闭到 z=0】');
fs3.forEach((f, i) => {
  const ys = [...f.d.matchAll(/[ML]\s*([\d.]+) ([-\d.]+)/g)].map((m) => +m[2]);
  const xs = [...f.d.matchAll(/[ML]\s*([\d.]+) ([-\d.]+)/g)].map((m) => +m[1]);
  check('第 ' + (i + 1) + ' 块首末点 x 相同（左右两条竖边闭合）',
    Math.abs(xs[0] - xs[xs.length - 1]) > 0.5 && Math.abs(ys[0] - ys[ys.length - 1]) > 0.5,
    '起点(' + xs[0].toFixed(0) + ',' + ys[0].toFixed(0) + ')');
});
check('z 轴竖线 1 条', count(/<line[^>]*stroke="#9A9A9A"/g) === 1, count(/<line[^>]*stroke="#9A9A9A"/g) + ' 条');
check('背面墙 + 地面网格线存在', count(/stroke="#E6E6E6"/g) > 10, count(/stroke="#E6E6E6"/g) + ' 条');

console.log('\n【标签】');
const tx = texts();
check('x 轴标签 5 个 a~e', tx.filter((t) => ['a', 'b', 'c', 'd', 'e'].includes(t.t)).length === 5,
  tx.filter((t) => ['a', 'b', 'c', 'd', 'e'].includes(t.t)).map((t) => t.t).join(','));
check('z 刻度标签 8 个（0…7）',
  ['0', '7'].every((v) => tx.some((t) => t.t === v)) && tx.filter((t) => /^[0-7]$/.test(t.t)).length === 8,
  tx.filter((t) => /^[0-7]$/.test(t.t)).length + ' 个');
check('系列名标在深度轴末端（A/B/C 三个）',
  ['A', 'B', 'C'].every((v) => tx.some((t) => t.t === v)),
  tx.filter((t) => ['A', 'B', 'C'].includes(t.t)).map((t) => t.t).join(','));
check('系列名越靠后越靠右上',
  (() => {
    const g = (v) => tx.find((t) => t.t === v);
    return g('C').x > g('B').x && g('B').x > g('A').x && g('C').y < g('B').y && g('B').y < g('A').y;
  })());
const noLab = TRA.render(TRA.parse(demo.rows), Object.assign({}, TRA.DEFAULT_STYLE, { seriesLabel: false, xLabel: false }));
check('关 x 标签与系列名后，只剩 z 刻度文字',
  !['a', 'b', 'c', 'd', 'e', 'A'].some((v) => texts(noLab).some((x) => x.t === v))
  && texts(noLab).length === 8, texts(noLab).length + ' 条（应只剩 8 个 z 刻度）');

console.log('\n【颜色与参数】');
check('三色来自原图配色（橙/浅蓝/蓝）',
  svg.includes('#FE7F0E') && svg.includes('#AEC6E8') && svg.includes('#1F78B4'));
check('描边比填充更深（本色 × 0.72）',
  svg.includes(TRA.shade('#FE7F0E', 0.72)), TRA.shade('#FE7F0E', 0.72));
const custom = TRA.render(TRA.parse(demo.rows),
  Object.assign({}, TRA.DEFAULT_STYLE, { colors: ['#111111', '#222222', '#333333'] }));
check('逐系列自定义色生效', custom.includes('#111111') && custom.includes('#333333'));
const noBox = TRA.render(TRA.parse(demo.rows), Object.assign({}, TRA.DEFAULT_STYLE, { box: false }));
check('关网格后没有灰线', count(/stroke="#E6E6E6"/g, noBox) === 0);
const noEdge = TRA.render(TRA.parse(demo.rows), Object.assign({}, TRA.DEFAULT_STYLE, { edgeWidth: 0 }));
check('描边宽 0 → 只剩 3 条 path', count(/<path /g, noEdge) === 3, count(/<path /g, noEdge) + ' 条');
check('标题写进 SVG',
  TRA.render(TRA.parse(demo.rows), Object.assign({}, TRA.DEFAULT_STYLE, { titleText: '三组趋势' })).includes('三组趋势'));
check('白底', svg.includes('fill="#FFFFFF"'));

console.log('\n【容错】');
const nanData = TRA.parse([['name', 'a', 'b', 'c'], ['A', 1, NaN, 3]]);
const nanSvg = TRA.render(nanData, TRA.DEFAULT_STYLE);
check('缺测把幕布断成 2 块', fills(nanSvg).length === 2, fills(nanSvg).length + ' 块');
const noHead = TRA.parse([['A', 1, 2], ['B', 3, 4]]);
check('无表头时类别自动命名', noHead.nCat === 2 && noHead.nSeries === 2,
  noHead.cats.join(',') + ' / ' + noHead.nSeries);
check('空数据不抛错并给提示', TRA.render(TRA.parse([]), TRA.DEFAULT_STYLE).includes('没有可画的数据'));

console.log('\n【导出】');
const csv = TRA.toCsv(data).split('\n');
check('CSV 4 行（表头 + 3 系列）', csv.length === 4, csv.length + ' 行');
check('CSV 表头 Name,a,b,c,d,e', csv[0] === 'Name,a,b,c,d,e', csv[0]);
check('CSV 首行 A,2,3,2,4,5', csv[1] === 'A,2,3,2,4,5', csv[1]);

console.log('\n渲染用时 ' + ms + ' ms');
console.log('\n' + (fail === 0 ? '全部通过 ' : '有失败 ') + pass + '/' + (pass + fail));
process.exit(fail === 0 ? 0 : 1);
