/* 多组华夫图内核离线自检（不需要起 HTTP 服务）
 * 用法：node webapp/tests/waffle_core_check.js
 */
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const win = {};
new Function('window', fs.readFileSync(path.join(ROOT, 'static/tools/waffle/waffle_core.js'), 'utf8'))(win);
const WFM = win.WFM;

const demo = JSON.parse(fs.readFileSync(path.join(ROOT, 'static/tools/waffle/demo_data.json'), 'utf8'));
const data = WFM.parseRows(demo.rows);
const svg = WFM.render(data, WFM.DEFAULT_STYLE);

let pass = 0, fail = 0;
function check(name, cond, detail) {
  if (cond) { pass++; console.log('  ✓ ' + name + (detail ? ' — ' + detail : '')); }
  else { fail++; console.log('  ✗ ' + name + (detail ? ' — ' + detail : '')); }
}
const count = (re) => (svg.match(re) || []).length;

console.log('【解析】');
check('分组 4 个', data.groups.length === 4, data.groups.map((g) => g.name).join(' / '));
check('党派 11 个', data.nParty === 11, data.parties.map((p) => p.name).join(','));
check('合计 572', data.grand === 572, String(data.grand));
check('最高块 POUR 515', data.maxTotal === 515 && data.groups[0].name === 'POUR', String(data.maxTotal));
check('各组合计 515/17/24/16',
  data.groups.map((g) => g.total).join(',') === '515,17,24,16',
  data.groups.map((g) => g.total).join(','));
check('无跳过行', data.skipped === 0, 'skipped=' + data.skipped);
check('党派首现顺序 = 数据行序',
  data.parties[0].name === 'RENAISSANCE' && data.parties[10].name === 'NI');
check('CONRE 只有 LR 与 LIOT',
  data.groups[3].parts.length === 1 && data.groups[3].parts[0].party === 'LR',
  data.groups[3].parts.map((p) => p.party + ':' + p.value).join(','));

console.log('【单位与点数】');
check('自动单位 = 2', data.unit === 2, 'unit=' + data.unit);
check('总点数 287', data.cells === 287, 'cells=' + data.cells);
check('最高块 26 行', data.rowsMax === 26, 'rowsMax=' + data.rowsMax);

console.log('【SVG 结构】');
check('圆点数 = 总点数', count(/<circle /g) === 287, count(/<circle /g) + ' circles');
check('图例 11 个方块', count(/<rect [^>]*stroke="#d5d9e0"/g) === 11, count(/<rect [^>]*stroke="#d5d9e0"/g) + ' 个');
check('默认不画坐标轴', !/stroke="#333333" stroke-width="1"/.test(svg));
check('四个类别标签齐全',
  ['POUR', 'RESERVES', 'ABSTENTION', 'CONTRE'].every((t) => svg.includes('>' + t + '</text>')));
check('11 个党派名进图例',
  data.parties.every((p) => svg.includes('>' + p.name + '</text>')));
check('原图配色 #F6B923 出现', svg.includes('#F6B923'));
check('画布 900×560', /width="900" height="560"/.test(svg));

console.log('【填充顺序与配色】');
/* 最后一个 circle 应该是 CONTRE 块最后一个点；按 y 从下往上，先画底下那行 */
const circles = [...svg.matchAll(/<circle cx="([\d.]+)" cy="([\d.]+)" r="([\d.]+)" fill="([^"]+)"/g)]
  .map((m) => ({ x: +m[1], y: +m[2], fill: m[4] }));
const pourFirst = circles[0];
check('首点是最左下（POUR 块底行第一点）', pourFirst.fill === '#F6B923' ? true : false, pourFirst.fill);
const ys = [...new Set(circles.map((c) => Math.round(c.y)))].sort((a, b) => b - a);
check('共 26 行', ys.length === 26, ys.length + ' 行');
const bottomRow = circles.filter((c) => Math.abs(c.y - ys[0]) < 0.5);
/* 底行 = POUR 10 + RESERVES 9 + ABSTENTION 10 + CONTRE 8 = 37（RESERVES 9 点不满一行） */
check('底行 37 点（10 + 9 + 10 + 8）', bottomRow.length === 37, bottomRow.length + ' 点');
check('底行 POUR 段 10 点全为 RENAISSANCE 色',
  bottomRow.slice(0, 10).every((c) => c.fill === '#F6B923'), bottomRow[0].fill);

console.log('【参数联动】');
const big = WFM.render(data, Object.assign({}, WFM.DEFAULT_STYLE, { showAxis: true }));
check('打开坐标轴后有线', /stroke="#333333" stroke-width="1"/.test(big));
const tiles = WFM.render(data, Object.assign({}, WFM.DEFAULT_STYLE, { cols: 20, maxRows: 30 }));
check('每行 20 点后自动细化单位（unit 降到 1、点数变 572）',
  (tiles.match(/<circle /g) || []).length === 572 && data.unit === 1,
  (tiles.match(/<circle /g) || []).length + ' circles, unit=' + data.unit);
const manual = WFM.render(data, Object.assign({}, WFM.DEFAULT_STYLE, { unit: 10 }));
check('手动 unit=10 时点数减少', (manual.match(/<circle /g) || []).length < 287,
  (manual.match(/<circle /g) || []).length + ' circles, unit=' + data.unit);
const noLeg = WFM.render(data, Object.assign({}, WFM.DEFAULT_STYLE, { legend: false }));
check('关图例后无图例方块', !/<rect [^>]*stroke="#d5d9e0"/.test(noLeg));

console.log('【导出】');
const csv = WFM.toCsv(data).split('\n');
check('CSV 13 行（表头 + 11 党派 + 合计）', csv.length === 13, csv.length + ' 行');
check('CSV 表头对', csv[0] === 'Parti,POUR,RESERVES,ABSTENTION,CONTRE', csv[0]);
check('CSV 合计行 515,17,24,16', csv[12] === '合计,515,17,24,16', csv[12]);

console.log('\n' + (fail === 0 ? '全部通过 ' : '有失败 ') + pass + '/' + (pass + fail));
process.exit(fail === 0 ? 0 : 1);
