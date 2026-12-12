/* 线型热图内核离线自检
 * 用法：node webapp/tests/lineheat_core_check.js
 */
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const win = {};
new Function('window', fs.readFileSync(path.join(ROOT, 'static/tools/lineheat/lineheat_core.js'), 'utf8'))(win);
const LHM = win.LHM;

const demo = JSON.parse(fs.readFileSync(path.join(ROOT, 'static/tools/lineheat/demo_data.json'), 'utf8'));
const data = LHM.parse(demo.rows);
const t0 = Date.now();
const svg = LHM.render(data, LHM.DEFAULT_STYLE);
const ms = Date.now() - t0;

let pass = 0, fail = 0;
function check(name, cond, detail) {
  if (cond) { pass++; console.log('  ✓ ' + name + (detail ? ' — ' + detail : '')); }
  else { fail++; console.log('  ✗ ' + name + (detail ? ' — ' + detail : '')); }
}
const count = (re) => (svg.match(re) || []).length;

console.log('【解析】');
check('13 行 × 10 列', data.nRow === 13 && data.nCol === 10, data.nRow + '×' + data.nCol);
check('x 坐标取表头 1~10', data.xs.join(',') === '1,2,3,4,5,6,7,8,9,10', data.xs.join(','));
check('值域 14~109', data.vmin === 14 && data.vmax === 109, data.vmin + '~' + data.vmax);
check('无跳过行', data.skipped === 0);
check('行名保留原样（A 在第一行）', data.items[0].name === 'A' && data.items[12].name === 'M');
check('A 行第一格 80', data.items[0].vals[0] === 80 && data.items[0].vals[8] === 109,
  data.items[0].vals.join(','));

console.log('【解析：表头非数字】');
const t2 = LHM.parse([['name', 'a', 'b', 'c'], ['r1', 1, 2, 3], ['r2', 4, 5, 6]]);
check('表头不是数字时按列序 0,1,2', t2.xs.join(',') === '0,1,2', t2.xs.join(','));
const t3 = LHM.parse([['name', 1, 2], ['r1', 5, ''], ['r2', '', '']]);
check('全空行被跳过', t3.nRow === 1 && t3.skipped === 1, 'skipped=' + t3.skipped);

console.log('【SVG 结构】');
check('13 条色带 + 背景 + 色标 = 15 个 rect', count(/<rect /g) === 15, count(/<rect /g) + ' 个');
check('每行一个渐变（13 行 + 色标 = 14）', count(/<linearGradient /g) === 14, count(/<linearGradient /g) + ' 个');
check('行名 13 个都在', data.items.every((r) => svg.includes('>' + r.name + '</text>')));
check('底色白、无 alpha', svg.includes('fill="#ffffff"') && !/rgba|opacity=/.test(svg));
check('左轴 + 下轴线各一条', count(/stroke="#333333" stroke-width="1"/g) >= 2);
check('画布 940×620', /width="940" height="620"/.test(svg));
check('渲染 < 800ms', ms < 800, ms + ' ms');

console.log('【色标与配色】');
check('最高值 = 深枣红 #A60843', LHM.colorAt(1, LHM.PALETTES.spectral.stops, false).toUpperCase() === '#A60843');
check('最低值 = 蓝 #4885B2', LHM.colorAt(0, LHM.PALETTES.spectral.stops, false).toUpperCase() === '#4885B2');
check('反转后最高值变蓝', LHM.colorAt(1, LHM.PALETTES.spectral.stops, true).toUpperCase() === '#4885B2');
check('色标 5 个一位小数刻度', count(/>\d+\.\d<\/text>/g) === 5, count(/>\d+\.\d<\/text>/g) + ' 个');
check('色标显示真实范围 109.0 / 14.0', svg.includes('>109.0</text>') && svg.includes('>14.0</text>'));

console.log('【参数联动】');
const thick = LHM.render(data, Object.assign({}, LHM.DEFAULT_STYLE, { bandRatio: 1 }));
check('色带厚度改动后仍 13 条带', (thick.match(/<rect x="[\d.]+" y="[\d.]+" width="[\d.]+" height="[\d.]+" rx/g) || []).length === 13);
const flat = LHM.render(data, Object.assign({}, LHM.DEFAULT_STYLE, { smooth: false }));
const stopsOf = (s) => (s.match(/<stop /g) || []).length;
check('关插值后停靠点变少', stopsOf(flat) < stopsOf(svg), stopsOf(flat) + ' vs ' + stopsOf(svg));
check('关插值仍是 13 条带', (flat.match(/fill="url\(#glh-/g) || []).length === 13);
const noLeg = LHM.render(data, Object.assign({}, LHM.DEFAULT_STYLE, { legend: false }));
check('关色标后少一个 rect', (noLeg.match(/<rect /g) || []).length === 14, (noLeg.match(/<rect /g) || []).length + ' 个');
const fixed = LHM.render(data, Object.assign({}, LHM.DEFAULT_STYLE, { vmin: 0, vmax: 200 }));
const autoSvg = LHM.render(data, Object.assign({}, LHM.DEFAULT_STYLE, { vmin: null, vmax: null }));
check('留空时自动用数据范围 109.0/14.0', autoSvg.includes('>109.0</text>'));
check('手填色标后刻度跟随 200 / 0', fixed.includes('>200.0</text>') && fixed.includes('>0.0</text>'));
const ttl = LHM.render(data, Object.assign({}, LHM.DEFAULT_STYLE, { titleText: '线型热图' }));
check('标题参数生效', ttl.includes('>线型热图</text>'));

console.log('【导出】');
const csv = LHM.toCsv(data).split('\n');
check('CSV 14 行（表头 + 13 行）', csv.length === 14, csv.length + ' 行');
check('CSV 表头 name,1..10', csv[0] === 'name,1,2,3,4,5,6,7,8,9,10', csv[0]);
check('CSV 首行 A,80,…', csv[1].startsWith('A,80,74,57'), csv[1].slice(0, 20));

console.log('\n' + (fail === 0 ? '全部通过 ' : '有失败 ') + pass + '/' + (pass + fail));
process.exit(fail === 0 ? 0 : 1);
