/* 双向分组柱状图内核离线自检：node tests/divgroup_core_check.js */
const fs = require('fs');
const path = require('path');
const CORE = path.join(__dirname, '..', 'static', 'tools', 'divgroup', 'divgroup_core.js');
const win = {};
new Function('window', fs.readFileSync(CORE, 'utf8'))(win);
const P = win.DVG;
const demo = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'static', 'tools', 'divgroup', 'demo_data.json'), 'utf8'));

let pass = 0, fail = 0;
function ok(cond, msg) { if (cond) { pass++; return; } fail++; console.log('  ✗ ' + msg); }
const close = (a, b, tol) => Math.abs(a - b) <= (tol == null ? 1e-6 : tol);

const d = P.parse(demo.rows);
ok(d.nBars === 8, '8 条通路，实际 ' + d.nBars);
ok(d.nSegs === 9, '9 个贡献者（全 0 的那行跳过），实际 ' + d.nSegs);
ok(d.skipped === 1, '跳过 1 行');
ok(d.maxPos === 99 && d.maxNeg === 97, '正侧最大 99、负侧最大 97');
ok(d.bars[0].posSum === 99 && d.bars[0].negSum === 0, 'CITRULBIO-PWY 全在正侧');
ok(d.bars[4].posSum === 0 && d.bars[4].negSum === 87, 'PWY0-1298 全在负侧');

const svg = P.render(d, P.DEFAULT_STYLE);
const g = d.geo;
ok(close(g.xMax, 120), '单侧尺取整到 120，实际 ' + g.xMax);
ok(Math.abs(g.x0 - (g.L + g.half)) < 0.01, '零线在绘图区正中');
const ticks = Array.from(svg.matchAll(/<text[^>]*>(-?\d+)<\/text>/g)).map((m) => m[1]);
ok(ticks.includes('-120') && ticks.includes('120') && ticks.filter((t) => t === '0').length === 1, '镜像刻度 -120…120，0 只写一次');

const rects = Array.from(svg.matchAll(/<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)" fill="(#[0-9A-F]{6})" stroke="#FFFFFF"/g));
ok(rects.length > 0 && rects.length < 8 * 9, '有段块（' + rects.length + ' 段，0 不占段）');
const right = rects.filter((m) => +m[1] >= g.x0 - 0.01);
const left = rects.filter((m) => +m[1] + +m[3] <= g.x0 + 0.01);
ok(right.length > 0 && left.length > 0, '左右两侧都有段');
ok(right.every((m) => +m[1] + +m[3] <= g.x0 + g.half + 0.5), '正侧不越过右沿');

/* 条长 = 合计 / xMax × 半宽 */
const y0 = +rects[0][2];
const b0 = rects.filter((m) => Math.abs(+m[2] - y0) < 0.6).reduce((a, m) => a + +m[3], 0);
ok(Math.abs(b0 - (99 / g.xMax) * g.half) < 2, '第一条长度 = 99/120 × 半宽（' + b0.toFixed(1) + '）');

ok(P.render(d, { showValue: true }).indexOf('>99<') > 0, '段内可写数值');
ok(P.render(d, { xMax: 150 }) !== svg, '单侧最大值可手填');
ok(P.render(d, { segOrder: 'data' }) !== svg, '段顺序可切');
ok(P.render(d, { rowOrder: 'pos-desc' }) !== svg, '条顺序可切');
ok(P.render(d, { showLegend: false }).indexOf('>unclassified</text>') < 0, '关图例后不写贡献者名');
ok(/width="900" height="600"/.test(P.render(d, { width: 900, height: 600 })), '宽高透传');

let m1 = '';
try { P.parse([]); } catch (e) { m1 = e.message; }
ok(/没有数据/.test(m1), '空表报错');
let m2 = '';
try { P.parse([['g'], ['a']]); } catch (e) { m2 = e.message; }
ok(/没认出列/.test(m2), '只有一列时报错');

const csv = P.toCsv(d).split('\n');
ok(csv[0].indexOf('item,') === 0 && csv[0].indexOf('pos_sum') > 0, 'CSV 表头含 pos_sum/neg_sum');
ok(csv.length === 9, '1 + 8 条 = 9 行，实际 ' + csv.length);

console.log('divgroup core check: ' + pass + ' 项通过' + (fail ? '，' + fail + ' 项失败' : ''));
if (fail) process.exit(1);
