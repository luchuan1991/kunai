/* 复合柱饼内核离线自检 */
const fs = require('fs');
const path = require('path');
const CORE = path.join(__dirname, '..', 'static', 'tools', 'barpie', 'barpie_core.js');
const win = {};
new Function('window', fs.readFileSync(CORE, 'utf8'))(win);
const P = win.BPI;
const demo = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'static', 'tools', 'barpie', 'demo_data.json'), 'utf8'));

let pass = 0, fail = 0;
function ok(cond, msg) { if (cond) { pass++; return; } fail++; console.log('  ✗ ' + msg); }
const close = (a, b, tol) => Math.abs(a - b) <= (tol == null ? 0.005 : tol);

const d = P.parse(demo.rows);
ok(d.nGroups === 5, '5 个年龄段');
ok(d.nSegs === 5, '5 种病原');
ok(d.cells[0].total === 122 && d.cells[3].total === 213, '<20 合计 122、60~80 合计 213');
ok(d.maxTotal === 213 && d.grand === 721, '最高 213、总合计 721');
ok(close(d.cells[0].items.reduce((a, it) => a + it.v / d.cells[0].total, 0), 1), '每格成分占比之和 = 1');

const svg = P.render(d, P.DEFAULT_STYLE);
ok(d.geo.yMax === 250, '纵轴取整 250，实际 ' + d.geo.yMax);
const bars = Array.from(svg.matchAll(/<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)" fill="(#[0-9A-F]{6})"/g))
  .filter((m) => +m[3] < 200);
ok(bars.length === 5, '5 根柱，实际 ' + bars.length);
const h0 = +bars[0][4];
ok(Math.abs(h0 - (122 / d.geo.yMax) * d.geo.ph) < 1.5, '<20 柱高 = 122/250 × 绘图区高');
/* 每个饼 5 块扇形 */
const paths = Array.from(svg.matchAll(/<path d="M[\d. ]+A/g));
ok(paths.length === 25, '5 个饼 × 5 块 = 25 个扇形，实际 ' + paths.length);
/* 等大模式：所有饼半径相同 */
const radii = Array.from(svg.matchAll(/A([\d.]+) \1 0/g)).map((m) => +m[1]).filter((r) => r > 1);
const uniq = Array.from(new Set(radii.map((r) => Math.round(r * 10) / 10)));
ok(uniq.length === 1 && Math.abs(uniq[0] - 26) < 0.6, '等大模式半径都是 26（实际 ' + uniq.join(',') + '）');

/* 按合计放大：半径大小不同，且与 √合计 成比例 */
const tsvg = P.render(d, { pieSize: 'total' });
const r2 = Array.from(tsvg.matchAll(/A([\d.]+) \1 0/g)).map((m) => +m[1]).filter((r) => r > 1);
const uniq2 = Array.from(new Set(r2.map((r) => Math.round(r * 10) / 10)));
ok(uniq2.length > 1, '按合计模式半径不全相同（' + uniq2.join(',') + '）');
const ratio = (Math.max.apply(null, r2) / Math.min.apply(null, r2));
const sqrtRatio = Math.sqrt(213 / 112);
ok(Math.abs(ratio - sqrtRatio) < 0.05, '半径比 ≈ √(合计比)：' + ratio.toFixed(3) + ' vs ' + sqrtRatio.toFixed(3));

ok(P.render(d, { showPiePct: true }).indexOf('font-weight="600"') > 0, '饼内可写百分比');
ok(P.render(d, { showTotal: false }).indexOf('>213<') < 0, '关合计后不写 213');
ok(!/<text[^>]*>鼻病毒<\/text>/.test(P.render(d, { showLegend: false })), '关图例后不再画成分名的文字');
ok(/width="1000" height="620"/.test(P.render(d, { width: 1000, height: 620 })), '宽高透传');

const dirty = P.parse([['g', 'A', 'B'], ['x', 10, 5], ['x', 5, 0], ['', 1, 1], ['y', -3, -4]]);
ok(dirty.nGroups === 1 && dirty.cells[0].total === 20, '空行/负值行跳过，同组相加');
ok(dirty.skipped === 2, '跳过 2 行');
let m1 = '';
try { P.parse([]); } catch (e) { m1 = e.message; }
ok(/至少要有表头/.test(m1), '空表报错');

const csv = P.toCsv(d).split('\n');
ok(csv[0].indexOf('group,甲流流感病毒') === 0 && csv[0].indexOf('_pct') > 0, 'CSV 带百分比列');
ok(csv.length === 1 + 5, '1 + 5 = 6 行，实际 ' + csv.length);
ok(/^<20,23,34,12,11,42,122,/.test(csv[1]), '<20 行数值与合计 122');

console.log('barpie core check: ' + pass + ' 项通过' + (fail ? '，' + fail + ' 项失败' : ''));
if (fail) process.exit(1);
