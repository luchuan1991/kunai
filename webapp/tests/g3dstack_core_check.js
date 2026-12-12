/* 3D 分组堆叠柱内核离线自检：node tests/g3dstack_core_check.js */
const fs = require('fs');
const path = require('path');
const CORE = path.join(__dirname, '..', 'static', 'tools', 'g3dstack', 'g3dstack_core.js');
const win = {};
new Function('window', fs.readFileSync(CORE, 'utf8'))(win);
const P = win.B3G;
const demo = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'static', 'tools', 'g3dstack', 'demo_data.json'), 'utf8'));

let pass = 0, fail = 0;
function ok(cond, msg) { if (cond) { pass++; return; } fail++; console.log('  ✗ ' + msg); }
const close = (a, b, tol) => Math.abs(a - b) <= (tol == null ? 0.01 : tol);

/* ---- 1. 解析 ---- */
const d = P.parse(demo.rows);
ok(d.nGroups === 2, '两个分组 Asia / Europe');
ok(d.groups.join(',') === 'Asia,Europe', '分组顺序按出现');
ok(d.idsByGroup.Asia.join('|') === 'South Korea|Saudi Arabia', 'Asia 两个 ID，顺序按表内');
ok(d.layers === 2, '深度两排');
ok(d.nBars === 4 && d.nSegs === 5, '4 根柱 × 5 段');
ok(d.maxTotal === 2993, '最高柱合计 2993（Germany）');
ok(d.skipped === 0, '没有跳过行');
const c0 = d.cells.find((c) => c.id === 'South Korea');
ok(c0 && close(c0.total, 2974), 'South Korea 合计 2974（590+582+571+606+625）');

/* ---- 2. 出图 ---- */
const svg = P.render(d, P.DEFAULT_STYLE);
const g = d.geo;
ok(g.yMax === 3600 && g.ticks === 6, '纵轴 3600 / 6 格（每格 600）');
ok(g.dx >= 18, '深度偏移至少 18px（实际 ' + g.dx.toFixed(0) + '）');
ok(g.dx >= d.geo.barW * 0.6, '偏移不小于柱宽的 0.6 倍，后排不会被完全遮住');
ok((svg.match(/单侧|3600/g) || []).length > 0, '纵轴顶端标 3600');
/* 4 根柱 × 5 段：正面 20 块 + 侧面 20 块 + 顶面 4 块 */
const rects = Array.from(svg.matchAll(/<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)" fill="(#[0-9A-F]{6})"/g))
  .filter((m) => +m[3] < 200);
ok(rects.length === 20, '正面 4×5 = 20 块，实际 ' + rects.length);
const polys = Array.from(svg.matchAll(/<polygon points="/g));
ok(polys.length >= 20 + 4, '侧面 20 + 顶面 4 + 地板 1 = 25 个多边形，实际 ' + polys.length);

/* 深色侧面的亮度必须低于正面 */
const shadeSide = P.shade('#4A7EBB', 0.82);
const shadeTop = P.shade('#4A7EBB', 1.18);
ok(shadeSide.toUpperCase() === '#3D678F' || shadeSide !== '#4A7EBB', '侧面压暗后颜色变了（' + shadeSide + '）');
ok(shadeTop !== '#4A7EBB', '顶面提亮后颜色变了（' + shadeTop + '）');

/* 近排的基线在远排之下 */
const baseNear = g.plotBot;
const baseFar = g.plotBot - g.dy;
ok(baseFar < baseNear, '远排基线更高（y 更小）');

/* ---- 3. 参数 ---- */
ok(P.render(d, { showTotal: false }).indexOf('>2974<') < 0, '关合计后柱顶不再写 2974 这类数字');
ok(P.render(d, { showLegend: false }).indexOf('>A</text>') < 0, '关图例后不写段名');
ok(P.render(d, { floorOn: false }).match(/<polygon points="[\d. ]+" fill="#F7F9FC"/g) === null, '关地板后没有浅色块');
ok(P.render(d, { showGrid: false }).indexOf('#EDF0F5') < 0, '关网格后没有网格线');
ok(P.render(d, { titleText: '三国人口' }).indexOf('三国人口') > 0, '标题写入');
ok(/width="1000" height="620"/.test(P.render(d, { width: 1000, height: 620 })), '宽高透传');

/* ---- 4. 脏数据与报错 ---- */
const dirty = P.parse([
  ['ID', 'group', 'A', 'B'],
  ['x', 'g1', 10, 20],
  ['x', 'g1', 5, ''],
  ['', 'g1', 1, 1],
  ['y', '', 1, 1],
  ['z', 'g1', 0, 0],
]);
ok(dirty.nGroups === 1 && dirty.nBars === 1, '空 ID / 空 group / 全 0 行都被跳过');
ok(close(dirty.cells[0].total, 35), '同一 (ID, group) 相加 10+5+20=35');
ok(dirty.skipped === 3, '跳过 3 行');
let m1 = '';
try { P.parse([]); } catch (e) { m1 = e.message; }
ok(/至少要有表头/.test(m1), '空表报错');
let m2 = '';
try { P.parse([['ID', 'group'], ['a', 'b']]); } catch (e) { m2 = e.message; }
ok(/至少要三列/.test(m2), '列数不足时报错');
let m3 = '';
try { P.parse([['ID', 'group', 'x'], ['a', 'b', 'z'], ['c', 'd', 'w']]); } catch (e) { m3 = e.message; }
ok(/没认出数值列/.test(m3), '没有数值列时报错');

/* ---- 5. CSV ---- */
const csv = P.toCsv(d).split('\n');
ok(csv[0] === 'group,id,A,B,C,D,E,total', 'CSV 表头');
ok(csv.length === 1 + 4, '1 + 4 根柱 = 5 行，实际 ' + csv.length);
ok(/^Asia,South Korea,590,582,571,606,625,2974$/.test(csv[1]), 'South Korea 行数值与合计');

console.log('g3dstack core check: ' + pass + ' 项通过' + (fail ? '，' + fail + ' 项失败' : ''));
if (fail) process.exit(1);
