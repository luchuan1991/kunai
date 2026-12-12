/* 极坐标气泡图+面积图 内核离线自检
 * 用法：node webapp/tests/polararea_core_check.js
 */
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const win = {};
new Function('window', fs.readFileSync(path.join(ROOT, 'static/tools/polararea/polararea_core.js'), 'utf8'))(win);
const PBH = win.PBH;

const areaRows = JSON.parse(fs.readFileSync(path.join(ROOT, 'static/tools/polararea/demo_area.json'), 'utf8')).rows;
const bubRows = JSON.parse(fs.readFileSync(path.join(ROOT, 'static/tools/polararea/demo_bubble.json'), 'utf8')).rows;
const data = PBH.parse(areaRows, bubRows);
const t0 = Date.now();
const svg = PBH.render(data, PBH.DEFAULT_STYLE);
const ms = Date.now() - t0;

let pass = 0, fail = 0;
function check(name, cond, detail) {
  if (cond) { pass++; console.log('  ✓ ' + name + (detail ? ' — ' + detail : '')); }
  else { fail++; console.log('  ✗ ' + name + (detail ? ' — ' + detail : '')); }
}
const count = (re) => (svg.match(re) || []).length;

console.log('【解析】');
check('31 个地区', data.nRegion === 31 && data.area.regions[0] === 'BJ', String(data.nRegion));
check('面积 3 组、气泡 3 组', data.nSeries === 3 && data.bubble.series.length === 3);
check('面积最大值 6631.76', Math.abs(data.area.vmax - 6631.76) < 0.01, data.area.vmax.toFixed(2));
check('气泡最大值 10168.26（与图例一致）', Math.abs(data.bubble.vmax - 10168.26) < 0.01, data.bubble.vmax.toFixed(2));
check('气泡最小值 45.82（与图例 45.8 一致）', Math.abs(data.bubble.vmin - 45.82) < 0.01, data.bubble.vmin.toFixed(2));

console.log('【刻度】');
check('面积轴 3 圈：2000/4000/6000', PBH.niceTicks(data.area.vmax).ticks.join(',') === '2000,4000,6000',
  PBH.niceTicks(data.area.vmax).ticks.join(','));
check('两表共用时 5 圈：2000~10000',
  PBH.niceTicks(Math.max(data.area.vmax, data.bubble.vmax)).ticks.join(',') === '2000,4000,6000,8000,10000');
check('默认各自归一 → 刻度上限 = 面积最大值', Math.abs(data.rmaxUsed - 6631.76) < 0.01, PBH.fmtInt(data.rmaxUsed));

console.log('【SVG 结构】');
check('3 条面积路径', count(/<path /g) === 3, count(/<path /g) + ' 条');
check('3 条都用 evenodd（中心留白）', count(/fill-rule="evenodd"/g) === 3);
check('93 个顶点小点 + 93 个气泡 + 网格/图例圈 = 193', count(/<circle /g) === 193, count(/<circle /g) + ' 个');
check('31 个地区标签齐全', data.area.regions.every((r) => svg.includes('>' + r + '</text>')));
check('刻度文字带千分位', svg.includes('>2,000</text>') && svg.includes('>6,000</text>'));
check('图例有 size 与 group', svg.includes('>size</text>') && svg.includes('>group</text>'));
check('图例气泡三档 45.8 / 5,107 / 10,168',
  svg.includes('>45.8</text>') && svg.includes('>5,107</text>') && svg.includes('>10,168</text>'));
check('白底无 rgba 字符串', svg.includes('fill="#ffffff"') && !/rgba\(/.test(svg));
check('渲染 < 800ms', ms < 800, ms + ' ms');

console.log('【参数联动】');
const shared = PBH.render(data, Object.assign({}, PBH.DEFAULT_STYLE, { scaleMode: 'shared' }));
check('共用刻度 → 上限变 10168、5 圈', Math.abs(data.rmaxUsed - 10168.26) < 0.01 && shared.includes('>10,000</text>'),
  PBH.fmtInt(data.rmaxUsed));
const noHole = PBH.render(data, Object.assign({}, PBH.DEFAULT_STYLE, { innerHole: 0 }));
check('中心留白设 0 → 不再有 evenodd', !noHole.includes('evenodd'));
const four = PBH.render(data, Object.assign({}, PBH.DEFAULT_STYLE, { ticks: 4 }));
check('圈数设 4 → 网格圈 4 个', (four.match(/<circle cx="[\d.]+" cy="[\d.]+" r="[\d.]+" fill="none" stroke="#DDDDDD"/g) || []).length === 4,
  (four.match(/<circle cx="[\d.]+" cy="[\d.]+" r="[\d.]+" fill="none" stroke="#DDDDDD"/g) || []).length + ' 个');
const noGrid = PBH.render(data, Object.assign({}, PBH.DEFAULT_STYLE, { showGrid: false }));
check('关网格 → 没有灰圈', !noGrid.includes('stroke="#DDDDDD"'));
const noLeg = PBH.render(data, Object.assign({}, PBH.DEFAULT_STYLE, { legend: false }));
check('关图例 → 没有 size 字样', !noLeg.includes('>size</text>'));
const ttl = PBH.render(data, Object.assign({}, PBH.DEFAULT_STYLE, { titleText: '极坐标图' }));
check('标题参数生效', ttl.includes('>极坐标图</text>'));
const onlyArea = PBH.parse(areaRows, null);
const onlyAreaSvg = PBH.render(onlyArea, PBH.DEFAULT_STYLE);
check('只给面积表也能画（无气泡）', onlyArea.bubble.series.length === 0
  && (onlyAreaSvg.match(/<circle /g) || []).length < 193, (onlyAreaSvg.match(/<circle /g) || []).length + ' 个圆');

console.log('【导出】');
const csv = PBH.toCsv(data).split('\n');
check('CSV 32 行（表头 + 31 地区）', csv.length === 32, csv.length + ' 行');
check('CSV 表头 地区,2000年,…', csv[0] === '地区,2000年,2010年,2020年', csv[0]);
check('CSV 首行 BJ', csv[1].startsWith('BJ,'), csv[1].slice(0, 16));

console.log('\n' + (fail === 0 ? '全部通过 ' : '有失败 ') + pass + '/' + (pass + fail));
process.exit(fail === 0 ? 0 : 1);
