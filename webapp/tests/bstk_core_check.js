/* 计数堆叠 / 截断堆积内核离线自检 */
const fs = require('fs');
const path = require('path');
const CORE = path.join(__dirname, '..', 'static', 'tools', 'bstk', 'bstk_core.js');
const win = {};
new Function('window', fs.readFileSync(CORE, 'utf8'))(win);
const P = win.BST;
const demo = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'static', 'tools', 'bstk', 'demo_data.json'), 'utf8'));

let pass = 0, fail = 0;
function ok(cond, msg) { if (cond) { pass++; return; } fail++; console.log('  ✗ ' + msg); }
const close = (a, b, tol) => Math.abs(a - b) <= (tol == null ? 0.005 : tol);

/* ---- 普通堆叠 ---- */
const d = P.parse(demo.plain);
ok(d.nGroups === 6, '6 组 A–F，实际 ' + d.nGroups);
ok(d.nSegs === 6, '6 个段 A01–C02');
ok(d.cells[0].total === 768 && d.cells[3].total === 1958, 'A=768、D=1958');
ok(d.maxTotal === 1999 && d.grand === 7318, '最高 1999、总合计 7318');
const svg = P.render(d, P.DEFAULT_STYLE);
ok(d.geo.cutOn === false, '默认不断轴');
ok(d.geo.yMax === 2500, '纵轴取整 2500，实际 ' + d.geo.yMax);
const rects = Array.from(svg.matchAll(/<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)" fill="(#[0-9A-F]{6})"/g))
  .filter((m) => +m[3] < 200);
ok(rects.length === 36, '6 组 × 6 段 = 36 块，实际 ' + rects.length);
const cy0 = +rects[0][1];
const col0 = rects.filter((m) => Math.abs(+m[1] - cy0) < 0.6);
const hSum = col0.reduce((a, m) => a + +m[4], 0);
ok(Math.abs(hSum - (768 / d.geo.yMax) * d.geo.ph) < 1.5, 'A 柱总高 = 768/2500 × 绘图区高');

/* ---- 断轴 ---- */
const b = P.parse(demo.brk);
ok(b.nGroups === 9, '9 组（含离群行 I）');
ok(b.maxTotal === 100000, '最高柱 10 万');
const st = { cutFrom: 11000, cutTo: 100000, yMax: 104000, yTicks: 6 };
const bsvg = P.render(b, st);
ok(b.geo.cutOn === true, '断轴已开');
ok(b.geo.lowH > 0 && b.geo.highH > 0, '上下两段都有高度（' + b.geo.lowH.toFixed(0) + ' / ' + b.geo.highH.toFixed(0) + '）');
ok(bsvg.indexOf('stroke="#FFFFFF" stroke-width="4"') > 0, '断口处画了白描边斜线');
/* 断口内的段不画：I 的 mTOR（20000–40000）整段落在断口里 */
const bRects = Array.from(bsvg.matchAll(/<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)" fill="(#[0-9A-F]{6})"/g))
  .filter((m) => +m[3] < 200);
ok(bRects.length < 9 * 5, '落在断口里的段被跳过（' + bRects.length + ' < 45）');
/* 自动挑断口 */
const auto = P.autoCutRange(b);
ok(auto && auto.to > auto.from, '自动断口给出区间 ' + JSON.stringify(auto));
const asvg = P.render(b, { autoCut: true });
ok(b.geo.cutOn === true, 'autoCut 时也开了断轴');

/* ---- 参数 ---- */
ok(P.render(d, { showTotal: false }).indexOf('>768<') < 0, '关合计后不写 768');
ok(P.render(d, { showLegend: false }).indexOf('>A01</text>') < 0, '关图例后不写段名');
ok(P.render(d, { showSegLabel: true }).indexOf('>137<') > 0, '段内可写原值');
ok(P.render(d, { cutFrom: 800, cutTo: 1200 }).indexOf('stroke="#FFFFFF" stroke-width="4"') > 0, '手填断口也能生效');
ok(/width="900" height="600"/.test(P.render(d, { width: 900, height: 600 })), '宽高透传');

/* ---- 脏数据与报错 ---- */
const dirty = P.parse([['g', 'A', 'B'], ['x', 10, 5], ['x', 5, 0], ['', 1, 1], ['y', -3, -4]]);
ok(dirty.nGroups === 1, '空标签 / 全非正数行被跳过');
ok(dirty.cells[0].total === 20, '同一组相加 10+5+5=20');
ok(dirty.skipped === 2, '跳过 2 行');
let m1 = '';
try { P.parse([]); } catch (e) { m1 = e.message; }
ok(/至少要有表头/.test(m1), '空表报错');
let m2 = '';
try { P.parse([['g'], ['a']]); } catch (e) { m2 = e.message; }
ok(/至少要两列/.test(m2), '列数不足时报错');

/* ---- CSV ---- */
const csv = P.toCsv(d).split('\n');
ok(csv[0] === 'group,A01,A02,B01,B02,C01,C02,total', 'CSV 表头');
ok(csv.length === 1 + 6, '1 + 6 组 = 7 行，实际 ' + csv.length);
ok(/^A,137,155,138,103,137,98,768$/.test(csv[1]), 'A 行数值与合计 768');

console.log('bstk core check: ' + pass + ' 项通过' + (fail ? '，' + fail + ' 项失败' : ''));
if (fail) process.exit(1);
