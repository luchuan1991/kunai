/* 维诺树状图（单圆）内核离线自检
 * 用法：node webapp/tests/voronoi1_core_check.js
 */
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const win = {};
new Function('window', fs.readFileSync(path.join(ROOT, 'static/tools/voronoi/voronoi_core.js'), 'utf8'))(win);
const VTM = win.VTM;

const demo = JSON.parse(fs.readFileSync(path.join(ROOT, 'static/tools/voronoi/demo_single.json'), 'utf8'));
const data = VTM.parseRows3(demo.rows);
const ST = Object.assign({}, VTM.DEFAULT_STYLE, { label: true, labelMin: 0.8, labelSize: 8 });
const t0 = Date.now();
const svg = VTM.renderSingle(data, ST);
const ms = Date.now() - t0;

let pass = 0, fail = 0;
function check(name, cond, detail) {
  if (cond) { pass++; console.log('  ✓ ' + name + (detail ? ' — ' + detail : '')); }
  else { fail++; console.log('  ✗ ' + name + (detail ? ' — ' + detail : '')); }
}
const count = (re) => (svg.match(re) || []).length;

console.log('【解析：三列 Group / Name / Value】');
check('分组 8 个 A~H', data.nGroup === 8 && data.groups.join('') === 'ABCDEFGH', data.groups.join(''));
check('子集 6 个', data.nName === 6, String(data.nName));
check('合计 99', data.grand === 99, String(data.grand));
check('表头被识别并跳过', data.skipped === 0 && data.samples[0].groups.length === 8);
check('E 组 59（5 个城市）',
  data.samples[0].groups.find((g) => g.name === 'E').total === 59
  && data.samples[0].groups.find((g) => g.name === 'E').parts.length === 5);
check('B 组 17（Paris 16 + Reims 1）',
  data.samples[0].groups.find((g) => g.name === 'B').total === 17);

console.log('【解析：容错】');
const bad = VTM.parseRows3([
  ['Group', 'Name', 'Value'],
  ['A', 'Paris', 5],
  ['A', '', 3],          /* 空子集 */
  ['', 'Paris', 4],      /* 空分组 */
  ['A', 'Paris', 0],     /* 非正数 */
  ['A', 'Paris', -2],    /* 负数 */
  ['B', 'Reims', '7'],   /* 字符串数字要能转 */
]);
check('4 行非法被跳过', bad.skipped === 4, 'skipped=' + bad.skipped);
check('剩余 2 行、合计 12', bad.grand === 12, String(bad.grand));
check('字符串数值被转换', bad.samples[0].groups[1].total === 7);
const noHead = VTM.parseRows3([['A', 'Paris', 5], ['A', 'Reims', 5]]);
check('无表头也能读（首行是数据）', noHead.grand === 10 && noHead.skipped === 0, String(noHead.grand));

console.log('【几何】');
const discA = Math.PI * Math.pow(data.circleR, 2);
check('一级面积误差 < 0.5%', data.err < 0.005, (data.err * 100).toFixed(2) + '%');
check('圆半径合理（画布 900×600 下 200~280）', data.circleR > 200 && data.circleR < 280, data.circleR.toFixed(1) + ' px');

console.log('【SVG 结构】');
check('path 26 个 = 18 叶子 + 8 分组描边', count(/<path /g) === 26, count(/<path /g) + ' 个');
check('标签 20 条文字（10 个格子 × 名称+数值）', count(/text-anchor="middle"/g) === 20, count(/text-anchor="middle"/g) + ' 条');
check('图例 8 项', ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H'].every((g) => svg.includes('>' + g + '</text>')));
check('配色是 tab10', svg.includes('#1F77B4') && svg.includes('#9467BD') && svg.includes('#FF7F0E'));
check('不再用旧的浅色 #A883C9', !svg.includes('#A883C9'));
check('白底无 alpha', !/rgba|opacity=/.test(svg));
check('画布 900×600', /width="900" height="600"/.test(svg));
check('渲染用时 < 800ms', ms < 800, ms + ' ms');

console.log('【标签收敛】');
const sizes = [...svg.matchAll(/<text[^>]*font-size="([\d.]+)"[^>]*text-anchor="middle"/g)].map((m) => +m[1]);
check('字号都不小于 6.0（不出现碎字）', sizes.every((s) => s >= 6 - 1e-9), sizes.join(','));
check('大格子用满 8.0', sizes.includes(8), Math.max(...sizes) + '');
check('小于最小面积的格子不写标签', count(/text-anchor="middle"/g) < 36, '18 个叶子里只标了关键块');
const noLab = VTM.renderSingle(data, Object.assign({}, ST, { label: false }));
check('关标签后没有中心文字', (noLab.match(/text-anchor="middle"/g) || []).length === 0);

console.log('【参数联动】');
const ttl = VTM.renderSingle(data, Object.assign({}, ST, { titleText: '国会投票' }));
check('标题参数生效', ttl.includes('>国会投票</text>'));
const noLeg = VTM.renderSingle(data, Object.assign({}, ST, { legend: false }));
check('关图例后没有 H', !noLeg.includes('>H</text>'));
const noRing = VTM.renderSingle(data, Object.assign({}, ST, { ring: false }));
check('关描边后没有 circle', !/<circle/.test(noRing));
const small = VTM.renderSingle(data, Object.assign({}, ST, { width: 520, height: 380 }));
check('缩小画布后仍能渲染', /width="520" height="380"/.test(small) && small.includes('<path'));

console.log('\n' + (fail === 0 ? '全部通过 ' : '有失败 ') + pass + '/' + (pass + fail));
process.exit(fail === 0 ? 0 : 1);
