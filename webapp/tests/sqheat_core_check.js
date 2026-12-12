/* 方块热图内核离线自检
 * 用法：node webapp/tests/sqheat_core_check.js
 */
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const win = {};
new Function('window', fs.readFileSync(path.join(ROOT, 'static/tools/sqheat/sqheat_core.js'), 'utf8'))(win);
const SQH = win.SQH;

const demo = JSON.parse(fs.readFileSync(path.join(ROOT, 'static/tools/sqheat/demo_data.json'), 'utf8'));
const data = SQH.parse(demo.rows);
const t0 = Date.now();
const svg = SQH.render(data, SQH.DEFAULT_STYLE);
const ms = Date.now() - t0;

let pass = 0, fail = 0;
function check(name, cond, detail) {
  if (cond) { pass++; console.log('  ✓ ' + name + (detail ? ' — ' + detail : '')); }
  else { fail++; console.log('  ✗ ' + name + (detail ? ' — ' + detail : '')); }
}
const count = (re) => (svg.match(re) || []).length;

console.log('【解析】');
check('10 行 × 10 列', data.nRow === 10 && data.nCol === 10, data.nRow + '×' + data.nCol);
check('列名 2010~2019', data.colNames[0] === '2010' && data.colNames[9] === '2019');
check('值域 14~109', data.vmin === 14 && data.vmax === 109, data.vmin + '~' + data.vmax);
check('无跳过行', data.skipped === 0);
check('行名 A~J', data.items[0].name === 'A' && data.items[9].name === 'J');

console.log('【SVG 结构】');
check('100 个格子 + 100 个方块 + 背景 + 色标 = 202 rect', count(/<rect /g) === 202, count(/<rect /g) + ' 个');
check('格子有浅灰描边', count(/stroke="#D9D9D9"/g) === 100, count(/stroke="#D9D9D9"/g) + ' 个');
check('色标渐变存在', svg.includes('id="sqh-ramp"'));
check('白底无 alpha', svg.includes('fill="#ffffff"') && !/rgba|opacity=/.test(svg));
check('画布 880×640', /width="880" height="640"/.test(svg));
check('渲染 < 800ms', ms < 800, ms + ' ms');

console.log('【方块尺寸映射】');
const ratioMin = data.sideMin / Math.min(data.cellW, data.cellH);
const ratioMax = data.sideMax / Math.min(data.cellW, data.cellH);
check('最小/最大边长占格短边 0.28 / 0.71', Math.abs(ratioMin - 0.28) < 0.01 && Math.abs(ratioMax - 0.71) < 0.01,
  ratioMin.toFixed(2) + ' / ' + ratioMax.toFixed(2));
/* 取两个极端值对比：109（最大）与 14（最小） */
const blocks = [...svg.matchAll(/<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)" fill="(#[0-9A-Fa-f]{6})"\/>/g)]
  .map((m) => ({ x: +m[1], y: +m[2], w: +m[3], h: +m[4], fill: m[5] }));
const biggest = blocks.reduce((a, b) => (b.w > a.w ? b : a));
const smallest = blocks.reduce((a, b) => (b.w < a.w ? b : a));
check('最大块 ≈ sideMax、最小块 ≈ sideMin',
  Math.abs(biggest.w - data.sideMax) < 0.5 && Math.abs(smallest.w - data.sideMin) < 0.5,
  biggest.w.toFixed(1) + ' / ' + smallest.w.toFixed(1));
check('最大块是红的、最小块是蓝的', biggest.fill.toUpperCase() === '#DF5852' && smallest.fill.toUpperCase() === '#5A5DAA',
  biggest.fill + ' / ' + smallest.fill);
check('方块都是正方形', blocks.every((b) => Math.abs(b.w - b.h) < 0.01));

console.log('【轴标签】');
const yLabels = [...svg.matchAll(/<text x="[\d.]+" y="([\d.]+)" font-size="[\d.]+" fill="#2B2F45" text-anchor="end">([^<]*)<\/text>/g)]
  .map((m) => ({ y: +m[1], t: m[2] })).sort((a, b) => a.y - b.y);
check('行标签自上而下 9…0', yLabels.map((o) => o.t).join(',') === '9,8,7,6,5,4,3,2,1,0',
  yLabels.map((o) => o.t).join(','));
check('列标签 0~9', [...svg.matchAll(/text-anchor="middle">(\d)<\/text>/g)].map((m) => m[1]).join('') === '0123456789');

console.log('【色标与配色】');
check('最高值 = #DF5852', SQH.colorAt(1, SQH.PALETTES.ryb.stops, false).toUpperCase() === '#DF5852');
check('最低值 = #5A5DAA', SQH.colorAt(0, SQH.PALETTES.ryb.stops, false).toUpperCase() === '#5A5DAA');
check('反转后互换', SQH.colorAt(1, SQH.PALETTES.ryb.stops, true).toUpperCase() === '#5A5DAA');
check('色标 5 个一位小数刻度', count(/>\d+\.\d<\/text>/g) === 5, count(/>\d+\.\d<\/text>/g) + ' 个');
check('色标显示真实范围 109.0 / 14.0', svg.includes('>109.0</text>') && svg.includes('>14.0</text>'));

console.log('【参数联动】');
const named = SQH.render(data, Object.assign({}, SQH.DEFAULT_STYLE, { axisNames: true }));
check('轴标签换成真实名称', named.includes('>2010</text>') && named.includes('>A</text>'));
const noGrid = SQH.render(data, Object.assign({}, SQH.DEFAULT_STYLE, { showGrid: false }));
check('关格线后没有描边矩形', !noGrid.includes('stroke="#D9D9D9"'));
const noLeg = SQH.render(data, Object.assign({}, SQH.DEFAULT_STYLE, { legend: false }));
check('关色标后少 1 个 rect', (noLeg.match(/<rect /g) || []).length === 201);
const flat = SQH.render(data, Object.assign({}, SQH.DEFAULT_STYLE, { minSize: 0.7, maxSize: 0.7 }));
/* 只认「fill 紧跟 />」的方块，别把带 stroke 的格子算进来 */
const flatW = [...flat.matchAll(/<rect x="[\d.]+" y="[\d.]+" width="([\d.]+)" height="[\d.]+" fill="#[0-9A-Fa-f]{6}"\/>/g)].map((m) => m[1]);
check('固定尺寸后所有方块一样大', flatW.length === 100 && new Set(flatW).size === 1,
  flatW.length + ' 个方块，唯一宽度 ' + new Set(flatW).size);
const fixed = SQH.render(data, Object.assign({}, SQH.DEFAULT_STYLE, { vmin: 0, vmax: 200 }));
check('手填色标（vmin=0 真的生效）', fixed.includes('>200.0</text>') && fixed.includes('>0.0</text>'));
const ttl = SQH.render(data, Object.assign({}, SQH.DEFAULT_STYLE, { titleText: '方块热图' }));
check('标题参数生效', ttl.includes('>方块热图</text>'));

console.log('【导出】');
const csv = SQH.toCsv(data).split('\n');
check('CSV 11 行（表头 + 10 行）', csv.length === 11, csv.length + ' 行');
check('CSV 表头 name,2010,…', csv[0] === 'name,2010,2011,2012,2013,2014,2015,2016,2017,2018,2019', csv[0]);

console.log('\n' + (fail === 0 ? '全部通过 ' : '有失败 ') + pass + '/' + (pass + fail));
process.exit(fail === 0 ? 0 : 1);
