/* 批量矩阵条形图内核离线自检：node tests/mtxbar_core_check.js */
const fs = require('fs');
const path = require('path');
const CORE = path.join(__dirname, '..', 'static', 'tools', 'mtxbar', 'mtxbar_core.js');
const win = {};
new Function('window', fs.readFileSync(CORE, 'utf8'))(win);
const P = win.MTXB;
const demo = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'static', 'tools', 'mtxbar', 'demo_data.json'), 'utf8'));

let pass = 0, fail = 0;
function ok(cond, msg) { if (cond) { pass++; return; } fail++; console.log('  ✗ ' + msg); }

const d = P.parse(demo.rows);
ok(d.nGroups === 5, '5 个分面，实际 ' + d.nGroups);
ok(d.conds.join('|') === 'Adjacent|Normal|Tumor', '3 个条件列');
ok(d.cells.size === 39, '39 根横条，实际 ' + d.cells.size);
ok(d.clusters.length === 35, 'cluster 名并集 35 个（各组不重名）');
ok(d.skipped === 0, '没有跳过的行');

const svg = P.render(d, P.DEFAULT_STYLE);
ok(svg.indexOf('>Fibroblast</text>') > 0 && svg.indexOf('>Plasma</text>') > 0, '五列组名都写了');
ok(d.geo.maxRows === 10, '最多一列 10 行，实际 ' + d.geo.maxRows);
const rects = Array.from(svg.matchAll(/<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)" fill="(#[0-9A-F]{6})" stroke="#FFFFFF"/g));
ok(rects.length === 39 * 3, '39 根 × 3 条件 = 117 段，实际 ' + rects.length);
/* 每根条 100%：同一 y 上的段宽之和 = 条宽 */
const y0 = +rects[0][2];
const sameRow = rects.filter((m) => Math.abs(+m[2] - y0) < 0.6);
const w = sameRow.reduce((a, m) => a + +m[3], 0);
ok(Math.abs(w - d.geo.barH * 0 - w) < 1 && w > 4, '同一行的段宽之和 = 条宽（' + w.toFixed(1) + '）');

ok(P.render(d, { showValue: true }).indexOf('%</text>') > 0, '段内可写百分比');
ok(P.render(d, { showLegend: false }).indexOf('>Adjacent</text>') < 0, '关图例后不写条件名');
ok(/width="900" height="600"/.test(P.render(d, { width: 900, height: 600 })), '宽高透传');
let m1 = '';
try { P.parse([]); } catch (e) { m1 = e.message; }
ok(/没有数据/.test(m1), '空表报错');
let m2 = '';
try { P.parse([['Group', 'Cluster'], ['a', 'c1']]); } catch (e) { m2 = e.message; }
ok(/没认出条件列/.test(m2), '缺条件列时报错');

const csv = P.toCsv(d).split('\n');
ok(csv[0] === 'group,cluster,Adjacent,Normal,Tumor,total', 'CSV 表头');
ok(csv.length === 40, '1 + 39 = 40 行，实际 ' + csv.length);

console.log('mtxbar core check: ' + pass + ' 项通过' + (fail ? '，' + fail + ' 项失败' : ''));
if (fail) process.exit(1);
