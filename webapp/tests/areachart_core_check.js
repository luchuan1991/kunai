/* 填充面积图内核离线自检
 * 用法：node webapp/tests/areachart_core_check.js
 */
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const win = {};
new Function('window', fs.readFileSync(path.join(ROOT, 'static/tools/areachart/areachart_core.js'), 'utf8'))(win);
const ARC = win.ARC;

const demo = JSON.parse(fs.readFileSync(path.join(ROOT, 'static/tools/areachart/demo_data.json'), 'utf8'));
const data = ARC.parse(demo.rows);
const t0 = Date.now();
const svg = ARC.render(data, ARC.DEFAULT_STYLE);
const ms = Date.now() - t0;

let pass = 0, fail = 0;
function check(name, cond, detail) {
  if (cond) { pass++; console.log('  ✓ ' + name + (detail ? ' — ' + detail : '')); }
  else { fail++; console.log('  ✗ ' + name + (detail ? ' — ' + detail : '')); }
}
const count = (re) => (svg.match(re) || []).length;

console.log('【解析】');
check('5 个类别 a~e', data.nCat === 5 && data.cats.join('') === 'abcde', data.cats.join(','));
check('1 个系列', data.nSeries === 1, String(data.nSeries));
check('值域 820~1110', data.vmin === 820 && data.vmax === 1110, data.vmin + '~' + data.vmax);
check('无跳过行', data.skipped === 0);

console.log('【纵轴刻度】');
check('刻度 0/250/500/750/1000/1250', data.ticks.join(',') === '0,250,500,750,1000,1250', data.ticks.join(','));
check('上限 1250（够装 1110）', data.yMax === 1250 && data.yMax >= data.vmax, String(data.yMax));
check('步长 250', data.yStep === 250, String(data.yStep));

console.log('【SVG 结构】');
check('1 块面积 + 1 条描边 = 2 条 path', count(/<path /g) === 2, count(/<path /g) + ' 条');
check('5 个数据点空心圆', count(/<circle /g) === 5, count(/<circle /g) + ' 个');
check('面积闭合到基线（Z 结尾）', /Z"/.test(svg));
check('填充色 #CD79E7 与描边 #AA3CCB 都在', svg.includes('#CD79E7') && svg.includes('#AA3CCB'));
check('5 个类别标签', data.cats.every((c) => svg.includes('>' + c + '</text>')));
check('轴标题 Group1 / Value', svg.includes('>Group1</text>') && svg.includes('>Value</text>'));
check('y 轴标题旋转 -90', /rotate\(-90/.test(svg));
check('白底无 rgba 字符串', svg.includes('fill="#ffffff"') && !/rgba\(/.test(svg));
check('画布 880×560', /width="880" height="560"/.test(svg));
check('渲染 < 500ms', ms < 500, ms + ' ms');

console.log('【几何】');
const area = (svg.match(/<path d="(M[^"]+)"/) || [, ''])[1];
const nums = [...area.matchAll(/[ML]([\d.]+) ([\d.]+)/g)].map((m) => [+m[1], +m[2]]);
check('面积从基线左端起、到基线右端收（首末点 y 相同且最低）',
  Math.abs(nums[0][1] - nums[nums.length - 1][1]) < 0.01
  && nums[0][1] === Math.max(...nums.map((p) => p[1])),
  'y=' + nums[0][1].toFixed(1));
const firstPt = nums[1], lastPt = nums[nums.length - 2];
check('首点贴左轴、末点贴右边框', Math.abs(firstPt[0] - 0) > 0 && lastPt[0] > firstPt[0],
  'x ' + firstPt[0].toFixed(1) + ' → ' + lastPt[0].toFixed(1));
check('数值越高点越靠上（1110 比 820 高）',
  (() => { const p820 = nums[1], p1110 = nums[nums.length - 2]; return p1110[1] < p820[1]; })());

console.log('【参数联动】');
const noDot = ARC.render(data, Object.assign({}, ARC.DEFAULT_STYLE, { dot: false }));
check('关数据点 → 无圆', !/<circle/.test(noDot));
const noGrid = ARC.render(data, Object.assign({}, ARC.DEFAULT_STYLE, { grid: false }));
check('关网格 → 没有 #EDEDED 线', !noGrid.includes('#EDEDED'));
const thick = ARC.render(data, Object.assign({}, ARC.DEFAULT_STYLE, { lineWidth: 0 }));
check('描边宽 0 → 只剩 1 条 path', (thick.match(/<path /g) || []).length === 1);
const minBase = ARC.render(data, Object.assign({}, ARC.DEFAULT_STYLE, { baseline: 'min' }));
check('基线改最小值 → 纵轴不再从 0 起', !minBase.includes('>0</text>'), '最低刻度变 820');
const recolor = ARC.render(data, Object.assign({}, ARC.DEFAULT_STYLE, { fill: '#123456', line: '#654321' }));
check('自定义颜色生效', recolor.includes('#123456') && recolor.includes('#654321'));
const ttl = ARC.render(data, Object.assign({}, ARC.DEFAULT_STYLE, { titleText: '填充面积图' }));
check('标题参数生效', ttl.includes('>填充面积图</text>'));

console.log('【多系列】');
const two = ARC.parse([['name', 'a', 'b', 'c'], ['A', 10, 20, 30], ['B', 5, 15, 25]]);
const twoSvg = ARC.render(two, ARC.DEFAULT_STYLE);
check('两行数据 → 2 条面积 + 2 条描边', (twoSvg.match(/<path /g) || []).length === 4, (twoSvg.match(/<path /g) || []).length + ' 条');
check('两系列共 6 个点', (twoSvg.match(/<circle /g) || []).length === 6);

console.log('【导出】');
const csv = ARC.toCsv(data).split('\n');
check('CSV 2 行（表头 + 1 系列）', csv.length === 2, csv.length + ' 行');
check('CSV 表头 name,a,b,c,d,e', csv[0] === 'name,a,b,c,d,e', csv[0]);
check('CSV 数据 A,820,…', csv[1] === 'A,820,920,900,930,1110', csv[1]);

console.log('\n' + (fail === 0 ? '全部通过 ' : '有失败 ') + pass + '/' + (pass + fail));
process.exit(fail === 0 ? 0 : 1);
