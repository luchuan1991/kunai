/* 正负误差条形图内核离线自检：node tests/posnegbar_core_check.js */
const fs = require('fs');
const path = require('path');
const ROOT = path.resolve(__dirname, '..');
const win = {};
new Function('window', fs.readFileSync(path.join(ROOT, 'static/tools/posnegbar/posnegbar_core.js'), 'utf8'))(win);
const P = win.PNB;
let pass = 0;
function ok(c, m) { if (!c) { console.error('FAIL ' + m); process.exitCode = 1; return; } pass++; }

const demo = JSON.parse(fs.readFileSync(path.join(ROOT, 'static/tools/posnegbar/demo_data.json'), 'utf8'));
const d = P.parse(demo.rows);

/* 1 解析 */
ok(d.facets.length === 6 && d.groups.length === 10, '6 分面 × 10 组，实际 ' + d.facets.length + '×' + d.groups.length);
ok(d.cells.length === 60, '60 个格子，实际 ' + d.cells.length);
ok(d.skipped === 0, '没有跳过');
const c1 = d.cells.find((c) => c.facet === 'tumor1' && c.group === 'A1');
ok(c1.n === 10, 'tumor1·A1 有 10 个观测');
const vals = demo.rows.slice(1).filter((r) => r[0] === 'A1').map((r) => +r[1]);
const mean = vals.reduce((a, b) => a + b, 0) / vals.length;
const sd = Math.sqrt(vals.reduce((a, b) => a + (b - mean) * (b - mean), 0) / (vals.length - 1));
ok(Math.abs(c1.mean - mean) < 1e-9, '均值对得上');
ok(Math.abs(c1.sd - sd) < 1e-9, '标准差对得上');
ok(Math.abs(c1.se - sd / Math.sqrt(10)) < 1e-12, 'se = sd/√n');

/* 2 渲染 */
const svg = P.render(d, P.DEFAULT_STYLE);
let data0;
ok(svg.indexOf('<svg') === 0 && svg.indexOf('</svg>') > 0, '出完整 svg');
const bars = Array.from(svg.matchAll(/<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)" fill="(#7CC70F|#E494E0)"/g));
ok(bars.length === 60, '60 根条，实际 ' + bars.length);
const green = bars.filter((b) => b[5] === '#7CC70F').length;
ok(green > 0 && green < 60, '正负都有（绿 ' + green + ' / 粉 ' + (60 - green) + '）');
ok((svg.match(/<text[^>]*font-size="12"/g) || []).length === 6, '6 个分面标题');

/* 3 正条从中心往右长、负条从中心往左长 */
const mC = svg.match(/<line x1="([\d.]+)" y1="[\d.-]+" x2="[\d.]+" y2="[\d.-]+" stroke="#333333" stroke-width="0.9"/);
ok(!!mC, '找到 0 中线');
const cxx = +mC[1];
const barPos = bars.find((b) => Math.abs(+b[1] - cxx) < 0.6);
ok(!!barPos, '有条从中心线起画（正条往右）');

/* 4 刻度写绝对值 */
const ticks = Array.from(svg.matchAll(/<text[^>]*font-size="8"[^>]*>([^<]*)<\/text>/g)).map((m) => m[1]);
ok(ticks.indexOf('2') >= 0 && ticks.indexOf('1') >= 0 && ticks.indexOf('0') >= 0, '刻度有 2/1/0');
ok(ticks.every((t) => !t.startsWith('-')), '刻度都是绝对值，没有负号');

/* 5 误差棒口径切换 */
const sdSvg = P.render(d, Object.assign({}, P.DEFAULT_STYLE, { errType: 'sd' }));
const seSvg = P.render(d, Object.assign({}, P.DEFAULT_STYLE, { errType: 'se' }));
ok(sdSvg !== seSvg, 'sd / se 画出来不一样');
const noErr = P.render(d, Object.assign({}, P.DEFAULT_STYLE, { errWidth: 0 }));
ok((noErr.match(/stroke="#111111"/g) || []).length === 0, '线宽 0 就不画误差棒');

/* 6 行底带与中线 */
ok((svg.match(/fill="#EFEFEF"/g) || []).length === 60, '10 行 × 6 分面 = 60 条底带');
ok((svg.match(/stroke="#333333" stroke-width="0.9"/g) || []).length === 6, '6 条 0 中线');

/* 7 标题 / 尺寸 / 空表 */
const t2 = P.render(d, Object.assign({}, P.DEFAULT_STYLE, { titleText: '差异表达' }));
ok(t2.indexOf('>差异表达<') > 0, '总标题能写');
const big = P.render(d, Object.assign({}, P.DEFAULT_STYLE, { width: 1000, height: 600 }));
ok(big.indexOf('width="1000" height="600"') > 0, '画布尺寸可调');
ok(P.parse([]).empty === true, '空表返回 empty');
ok(P.render(P.parse([]), P.DEFAULT_STYLE).indexOf('没有可画的数据') > 0, '空表有提示');

/* 8 脏表与 CSV */
const dirty = [['g', 'A', 'B'], ['x', 1, 2], ['', 3, 4], ['y', 'z', 5]];
const dd = P.parse(dirty);
ok(dd.groups.join(',') === 'x,y' && dd.skipped === 1, '空分组跳过');
ok(P.toCsv(d).split('\n').length === 61, 'CSV 表头 + 60 行');

console.log('posnegbar core check: ' + pass + ' 项通过');
