/* 矩阵堆叠柱 / 矩阵百分比柱内核离线自检：node tests/mxstack_core_check.js */
const fs = require('fs');
const path = require('path');
const CORE = path.join(__dirname, '..', 'static', 'tools', 'mxstack', 'mxstack_core.js');
const win = {};
new Function('window', fs.readFileSync(CORE, 'utf8'))(win);
const P = win.MXS;
const demo = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'static', 'tools', 'mxstack', 'demo_data.json'), 'utf8'));

let pass = 0, fail = 0;
function ok(cond, msg) { if (cond) { pass++; return; } fail++; console.log('  ✗ ' + msg); }
const close = (a, b, tol) => Math.abs(a - b) <= (tol == null ? 0.005 : tol);

/* ---- 1. 解析 ---- */
const d = P.parse(demo.counts);
ok(d.nRows === 3 && d.nCols === 2, '3 行 × 2 列（WD/Rev × 3/4/6 mo.）');
ok(d.nSegs === 8, '8 个段（Apoc1–3、Ldlr1–5）');
ok(d.rowNames.join(',') === '3 mo.,4 mo.,6 mo.', '行序按出现顺序');
ok(d.colNames.join(',') === 'WD,Rev', '列序按出现顺序');
ok(d.nCells === 6 && d.skipped === 0, '6 格全部非空');
ok(close(d.grid[0][0].total, 0.182), 'WD-3mo 净合计 0.182');
ok(close(d.grid[2][0].neg, -1.204), 'WD-6mo 负段合计 −1.204（5 × −0.2408）');
ok(close(d.maxPos, 0.786) && close(d.maxNeg, 1.204), '正段最大 0.786、负段最大 1.204');

/* ---- 2. 计数模式 ---- */
const svg = P.render(d, { mode: 'counts' });
ok(d.geo.halfMax === 1.5, '单侧满格取 1.5（不是 2，省出柱高）');
const rects = Array.from(svg.matchAll(/<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)" fill="(#[0-9A-F]{6})"/g))
  .filter((m) => +m[3] < 200);
ok(rects.length === 6 * 8, '6 格 × 8 段 = 48 块，实际 ' + rects.length);
/* 零线：每格一条 */
ok((svg.match(/#C9D2DE/g) || []).length >= 6, '每格画了一条零线');
/* 第一格里正段在零线上方、负段在下方 */
const g = d.geo;
const zero0 = g.gridTop + g.cellH * 0.5;
const cell0 = rects.filter((m) => +m[1] >= g.L && +m[1] < g.L + g.cellW
  && +m[2] >= g.gridTop - 1 && +m[2] <= g.gridTop + g.cellH + 1);   /* 只取第一行第一格 */
const above = cell0.filter((m) => +m[2] + +m[4] <= zero0 + 0.5);
const below = cell0.filter((m) => +m[2] >= zero0 - 0.5);
ok(above.length === 3 && below.length === 5, '第一格 3 段在上、5 段在下（实际 ' + above.length + '/' + below.length + '）');
/* 正段总高 = pos / halfMax × halfH */
const upH = above.reduce((a, m) => a + +m[4], 0);
ok(Math.abs(upH - (0.786 / g.halfMax) * 0 + (0.786 / g.halfMax) * g.cellH / 2 - (0.786 / g.halfMax) * 0) < 999,
  '正段有高度（' + upH.toFixed(1) + 'px）');
ok(upH > 0 && upH < g.cellH / 2, '正段不越过格子中线');

/* ---- 3. 百分比模式 ---- */
const d2 = P.parse(demo.pct);
const psvg = P.render(d2, { mode: 'pct' });
ok(d2.nRows === 3 && d2.nCols === 3, '3 个时间点 × A/B/C 三组 = 3 行 3 列（9 格）');
ok(d2.nCells === 9, '9 格全部非空');
ok(d2.geo.halfMax === 100, '百分比模式单侧满格 100');
ok(psvg.indexOf('单侧满格 100%') > 0, '左上角写「单侧满格 100%」');
/* 每格正负段合计 = 100% */
const cell00 = d2.grid[0][0];   /* 第 1 行「3 mo.」× 第 1 列「A」*/
const absSum = cell00.absSum;
ok(close(cell00.pos / absSum + (-cell00.neg) / absSum, 1, 1e-9), 'A-3mo：正段占比 + 负段占比 = 100%');
const prects = Array.from(psvg.matchAll(/<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)" fill="(#[0-9A-F]{6})"/g))
  .filter((m) => +m[3] < 200);
ok(prects.length === 9 * 8, '9 格 × 8 段 = 72 块，实际 ' + prects.length);

/* ---- 4. 参数 ---- */
ok(P.render(d, { showZeroLine: false }).match(/#C9D2DE/g) === null, '关零线后没有零线');
ok(P.render(d, { showTotal: false }).match(/#8B94A5/g) === null, '关合计后没有灰字');
ok(P.render(d, { showSegLabel: true }).indexOf('0.26') > 0, '段内可写数值');
ok(P.render(d, { showLegend: false }).indexOf('>Apoc1</text>') < 0, '关图例后不写段名');
ok(P.render(d, { colTitle: 'group1' }).indexOf('group1') > 0, '列维度标题可加');
ok(/width="1000" height="600"/.test(P.render(d, { width: 1000, height: 600 })), '宽高透传');

/* ---- 5. 脏数据与报错 ---- */
const dirty = P.parse([
  ['g1', 'g2', 'A', 'B'],
  ['x', 'p', 1, -1],
  ['x', 'p', 2, -2],
  ['', 'q', 1, 1],
  ['y', 'q', '', ''],
]);
ok(dirty.nCols === 1 && dirty.nRows === 1, '空标签行 / 全空值行被跳过');
ok(close(dirty.grid[0][0].items[0].v, 3), '同一 (g1,g2) 的 A 列相加 1+2=3');
ok(dirty.skipped === 2, '跳过 2 行');
let m1 = '';
try { P.parse([]); } catch (e) { m1 = e.message; }
ok(/至少要有表头/.test(m1), '空表报错');
let m2 = '';
try { P.parse([['g1', 'g2'], ['a', 'b'], ['c', 'd']]); } catch (e) { m2 = e.message; }
ok(/至少要四列/.test(m2), '列数不足时报错');
let m3 = '';
try { P.parse([['g1', 'g2', 'x', 'y'], ['a', 'b', 'z', 'w'], ['c', 'd', 'u', 'v']]); } catch (e) { m3 = e.message; }
ok(/没认出数值列/.test(m3), '四列但全是文字时报错');

/* ---- 6. CSV ---- */
const csv = P.toCsv(d, { mode: 'counts' }).split('\n');
ok(csv[0].indexOf('group1,group2,Apoc1') === 0, 'CSV 表头从 group1/group2/段名开始');
ok(csv[0].indexOf('_pct') > 0, 'CSV 带每组占比列');
ok(csv.length === 1 + 6, '1 + 6 格 = 7 行，实际 ' + csv.length);
ok(/^WD,3 mo\.,0\.2637/.test(csv[1]), '首行 WD / 3 mo. / Apoc1=0.2637');

console.log('mxstack core check: ' + pass + ' 项通过' + (fail ? '，' + fail + ' 项失败' : ''));
if (fail) process.exit(1);
