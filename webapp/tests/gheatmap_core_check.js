/* 分组热图内核离线自检（两份数据：系数 + 显著性）
 * 用法：node webapp/tests/gheatmap_core_check.js
 */
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const win = {};
new Function('window', fs.readFileSync(path.join(ROOT, 'static/tools/gheatmap/gheatmap_core.js'), 'utf8'))(win);
const GHM = win.GHM;

const corr = JSON.parse(fs.readFileSync(path.join(ROOT, 'static/tools/gheatmap/demo_corr.json'), 'utf8')).rows;
const pv = JSON.parse(fs.readFileSync(path.join(ROOT, 'static/tools/gheatmap/demo_p.json'), 'utf8')).rows;
const data = GHM.parse(corr, pv);
const t0 = Date.now();
const svg = GHM.render(data, GHM.DEFAULT_STYLE);
const ms = Date.now() - t0;

let pass = 0, fail = 0;
function check(name, cond, detail) {
  if (cond) { pass++; console.log('  ✓ ' + name + (detail ? ' — ' + detail : '')); }
  else { fail++; console.log('  ✗ ' + name + (detail ? ' — ' + detail : '')); }
}
const count = (re) => (svg.match(re) || []).length;

console.log('【解析：两份数据对齐】');
check('35 个特征 × 40 个 ID', data.nRow === 35 && data.nCol === 40, data.nRow + '×' + data.nCol);
check('5 个分组且顺序对', data.groups.join('/') === 'Cardiovascular/Gastrointestinal/Mental/Other/Healthy', data.groups.join('/'));
check('系数范围 -10.03 ~ 7.44', Math.abs(data.vmin + 10.034) < 0.01 && Math.abs(data.vmax - 7.442) < 0.01,
  data.vmin.toFixed(3) + ' ~ ' + data.vmax.toFixed(3));
check('数据一 40 行全部可用', data.rows.length === 40 && data.skipped === 0, 'skipped=' + data.skipped);
check('数据二按 ID 全部对齐', data.pMissing === 0 && data.hasP, '缺 p 的 ID ' + data.pMissing);
check('列按分组连续排（同组相邻）',
  data.cols.every((c, i) => i === 0 || data.groups.indexOf(data.cols[i - 1].group) <= data.groups.indexOf(c.group)));

console.log('【显著性符号】');
const tot = data.nRow * data.nCol;
check('格子总数 1400', tot === 1400, String(tot));
check('显著 + 310 格 / 不显著 − 1090 格', data.nSig === 310 && data.nNonSig === 1090,
  data.nSig + ' / ' + data.nNonSig);
check('比例约 22%（与 p<0.05 占比一致）', Math.abs(data.nSig / tot - 0.2214) < 0.005,
  (data.nSig / tot * 100).toFixed(1) + '%');

console.log('【SVG 结构】');
check('格子 rect ≥1400 个', count(/<rect [^>]*fill="#[0-9A-Fa-f]{6}"\/>/g) >= 1400, count(/<rect [^>]*fill="#[0-9A-Fa-f]{6}"\/>/g) + ' 个（含分组条与图例）');
check('符号文字 1400 条', count(/text-anchor="middle">[+−]<\/text>/g) === 1400, count(/text-anchor="middle">[+−]<\/text>/g) + ' 条');
check('行标签 35 条', data.featNames.every((f) => svg.includes('>' + f + '</text>')));
check('列标签旋转 -45° 共 40 处', count(/rotate\(-45/g) === 40, count(/rotate\(-45/g) + ' 处');
check('分组名 5 个都在', data.groups.every((g) => svg.includes('>' + g + '</text>')));
check('图例标题 effect direction', svg.includes('effect direction'));
check('图例两端 -10 / 7', svg.includes('>-10</text>') && svg.includes('>7</text>'));
check('渐变 defs 存在', svg.includes('<linearGradient id="ghm-ramp"'));
check('白底无 alpha', !/rgba|opacity=/.test(svg));
check('渲染 < 1500ms', ms < 1500, ms + ' ms');

console.log('【色标】');
check('最小值对应低值色', GHM.ramp(0, '#F9A50E', '#FFFBF0', '#1B1F9C').toUpperCase() === '#F9A50E');
check('中点是中间色', GHM.ramp(0.5, '#F9A50E', '#FFFBF0', '#1B1F9C').toUpperCase() === '#FFFBF0');
check('最大值对应高值色', GHM.ramp(1, '#F9A50E', '#FFFBF0', '#1B1F9C').toUpperCase() === '#1B1F9C');
const t0v = (0 - data.vmin) / (data.vmax - data.vmin);
check('0 落在量程 57.4% 处（所以是淡紫不是纯白）', Math.abs(t0v - 0.574) < 0.01, t0v.toFixed(3));

console.log('【参数联动】');
const strict = GHM.render(data, Object.assign({}, GHM.DEFAULT_STYLE, { pCut: 0.001 }));
check('阈值改 0.001 后显著格变少', strict.includes('+') && data.nSig < 310, '显著 ' + data.nSig + ' 格');
const noBar = GHM.render(data, Object.assign({}, GHM.DEFAULT_STYLE, { groupBar: 'none' }));
check('关分组条后没有分组名', !data.groups.some((g) => noBar.includes('>' + g + '</text>')));
const topOnly = GHM.render(data, Object.assign({}, GHM.DEFAULT_STYLE, { groupBar: 'top' }));
check('只画顶部时分组条少一半', (topOnly.match(/<rect [^>]*fill="#(3A7AB8|95D3BC|EAFFC7|F2925F|A00940)"/g) || []).length === 5,
  (topOnly.match(/<rect [^>]*fill="#(3A7AB8|95D3BC|EAFFC7|F2925F|A00940)"/g) || []).length + ' 条');
const marks = GHM.render(data, Object.assign({}, GHM.DEFAULT_STYLE, { posMark: '*', negMark: '·' }));
check('自定义符号生效', marks.includes('>*</text>') && marks.includes('>·</text>'));
const noLeg = GHM.render(data, Object.assign({}, GHM.DEFAULT_STYLE, { legend: false }));
check('关图例后没有 effect direction', !noLeg.includes('effect direction'));
const fixed = GHM.render(data, Object.assign({}, GHM.DEFAULT_STYLE, { vmin: -10, vmax: 10 }));
check('手填色标后图例端点跟随', fixed.includes('>-10</text>') && fixed.includes('>10</text>'));

console.log('【无数据二的兜底】');
const noP = GHM.parse(corr, null);
const noPSvg = GHM.render(noP, GHM.DEFAULT_STYLE);
check('只给数据一也能画（无符号）', (noPSvg.match(/text-anchor="middle">[+−]<\/text>/g) || []).length === 0);
check('并统计「缺 p 值 1400 格」', noP.nNoP === 1400, String(noP.nNoP));

console.log('【导出】');
const csv = GHM.toCsv(data).split('\n');
check('CSV 41 行（表头 + 40 行）', csv.length === 41, csv.length + ' 行');
check('CSV 表头 Group,ID + 35 列', csv[0].split(',').length === 37, csv[0].split(',').length + ' 列');

console.log('\n' + (fail === 0 ? '全部通过 ' : '有失败 ') + pass + '/' + (pass + fail));
process.exit(fail === 0 ? 0 : 1);
