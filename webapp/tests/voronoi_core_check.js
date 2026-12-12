/* 维诺树状图内核离线自检（不需要起 HTTP 服务）
 * 用法：node webapp/tests/voronoi_core_check.js
 */
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const win = {};
new Function('window', fs.readFileSync(path.join(ROOT, 'static/tools/voronoi/voronoi_core.js'), 'utf8'))(win);
const VTM = win.VTM;

const demo = JSON.parse(fs.readFileSync(path.join(ROOT, 'static/tools/voronoi/demo_data.json'), 'utf8'));
const data = VTM.parseRows(demo.rows);
const t0 = Date.now();
const svg = VTM.render(data, VTM.DEFAULT_STYLE);
const ms = Date.now() - t0;

let pass = 0, fail = 0;
function check(name, cond, detail) {
  if (cond) { pass++; console.log('  ✓ ' + name + (detail ? ' — ' + detail : '')); }
  else { fail++; console.log('  ✗ ' + name + (detail ? ' — ' + detail : '')); }
}
const count = (re) => (svg.match(re) || []).length;

console.log('【解析】');
check('样本 4 个', data.samples.length === 4, data.samples.map((s) => s.title).join(','));
check('分组 8 个 A~H', data.nGroup === 8 && data.groups.join('') === 'ABCDEFGH', data.groups.join(''));
check('子集 6 个', data.nName === 6, String(data.nName));
check('合计 396', data.grand === 396, String(data.grand));
check('每个样本合计都是 99', data.samples.every((s) => s.total === 99),
  data.samples.map((s) => s.total).join('/'));
check('无跳过行', data.skipped === 0, 'skipped=' + data.skipped);
check('E 组每组 59', data.samples.every((s) => s.groups.find((g) => g.name === 'E').total === 59));
check('title1 的 E 组含 5 个城市',
  data.samples[0].groups.find((g) => g.name === 'E').parts.length === 5);

console.log('【几何：幂图求解】');
const disc = VTM.circlePoly(0, 0, 100, 112);
const discA = VTM.polyArea(disc);
const gVals = data.samples[0].groups.map((g) => g.total);
const sol = VTM.solvePower(disc, gVals, { iters: 400, tol: 0.0015 });
const cov = sol.areas.reduce((a, b) => a + b, 0) / discA;
const tv = gVals.reduce((a, b) => a + b, 0);
let maxRel = 0;
gVals.forEach((v, i) => {
  const target = (v / tv) * discA;
  maxRel = Math.max(maxRel, Math.abs(sol.areas[i] - target) / target);
});
check('各格拼起来正好铺满圆（覆盖率 1.000）', Math.abs(cov - 1) < 0.002, cov.toFixed(4));
check('最大面积相对误差 < 8%', maxRel < 0.08, (maxRel * 100).toFixed(1) + '%');
check('E 组占比 59.6% 对应面积占比',
  Math.abs(sol.areas[4] / discA - 59 / 99) < 0.02,
  (sol.areas[4] / discA * 100).toFixed(1) + '%');
check('没有零面积格', sol.areas.every((a) => a > 0), sol.areas.map((a) => a.toFixed(0)).join(','));

console.log('【SVG 结构】');
check('4 个方格标题都在', ['title1', 'title2', 'title3', 'title4'].every((t) => svg.includes('>' + t + '</text>')));
check('path 数 = 4×(18 二级 + 8 一级描边) = 104', count(/<path /g) === 104, count(/<path /g) + ' 个');
check('平均面积误差 < 0.5%', data.err < 0.005, (data.err * 100).toFixed(2) + '%');
check('E 的紫色是 tab10 的 #9467BD', svg.includes('#9467BD') && !svg.includes('#A883C9'));
check('8 项图例', ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H'].every((g) => svg.includes('>' + g + '</text>')));
check('白底无 alpha', !/rgba|opacity=/.test(svg));
check('画布 900×600', /width="900" height="600"/.test(svg));
check('默认不写格子标签', !svg.includes('>Nancy</text>') && !svg.includes('>Paris</text>'));
check('渲染用时 < 1200ms', ms < 1200, ms + ' ms');

console.log('【参数联动】');
const lab = VTM.render(data, Object.assign({}, VTM.DEFAULT_STYLE, { label: true, labelMin: 4 }));
check('打开标签后出现城市名', lab.includes('>Paris</text>'));
const oneCol = VTM.render(data, Object.assign({}, VTM.DEFAULT_STYLE, { cols: 1 }));
check('列数=1 时 4 块竖排（画布高度挤满）', /width="900" height="600"/.test(oneCol) && oneCol.includes('title1'));
const noLeg = VTM.render(data, Object.assign({}, VTM.DEFAULT_STYLE, { legend: false }));
check('关图例后没有 A~H 文字', !noLeg.includes('>H</text>'));
const noTitle = VTM.render(data, Object.assign({}, VTM.DEFAULT_STYLE, { title: false }));
check('关标题后没有 title1', !noTitle.includes('title1'));

console.log('【导出】');
const csv = VTM.toCsv(data).split('\n');
check('CSV 73 行（表头 + 72 行）', csv.length === 73, csv.length + ' 行');
check('CSV 表头对', csv[0] === 'Titles,Group,Name,Value', csv[0]);
check('CSV 首行数据 title1,A,Nancy,1', csv[1] === 'title1,A,Nancy,1', csv[1]);

console.log('\n' + (fail === 0 ? '全部通过 ' : '有失败 ') + pass + '/' + (pass + fail));
process.exit(fail === 0 ? 0 : 1);
