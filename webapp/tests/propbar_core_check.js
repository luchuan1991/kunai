/* 比例柱状图内核离线自检：node tests/propbar_core_check.js */
const fs = require('fs');
const path = require('path');
const CORE = path.join(__dirname, '..', 'static', 'tools', 'propbar', 'propbar_core.js');
const win = {};
new Function('window', fs.readFileSync(CORE, 'utf8'))(win);
const P = win.PPB;
const demo = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'static', 'tools', 'propbar', 'demo_data.json'), 'utf8'));

let pass = 0, fail = 0;
function ok(cond, msg) { if (cond) { pass++; return; } fail++; console.log('  ✗ ' + msg); }

const d = P.parse(demo.rows);
ok(d.nGroups === 21, '21 组，实际 ' + d.nGroups);
ok(d.types.join('/') === 'KO/WT', '两个 type：KO/WT');
ok(d.series.join('/') === 'R1/R2', '两个重复列 R1/R2');
ok(d.nBars === 42, '21 × 2 = 42 根柱，实际 ' + d.nBars);
ok(d.bars[0].vals.join(',') === '30,20' && Math.abs(d.bars[0].pct[0] - 60) < 1e-9, '第一根 KO=30/WT=20 → 60%');
ok(Math.abs(d.bars[1].pct[0] - 40 / 70 * 100) < 1e-9, 'R2 的 KO 占 40/70');
d.bars.forEach((b) => { if (Math.abs(b.pct.reduce((a, x) => a + x, 0) - 100) > 1e-9) ok(false, '占比和≠100'); });

const svg = P.render(d, P.DEFAULT_STYLE);
const g = d.geo;
ok(g.nGrp === 21, 'geo.nGrp = 21');
const rects = Array.from(svg.matchAll(/<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)" fill="(#[0-9A-F]{6})" stroke="#FFFFFF"/g));
ok(rects.length === 42 * 2, '42 根 × 2 段 = 84 块，实际 ' + rects.length);
const y0 = +rects[0][2];
const first = rects.filter((m) => Math.abs(+m[1] - (+rects[0][1])) < 0.1);
const h0 = first.reduce((a, m) => a + +m[4], 0);
ok(Math.abs(h0 - g.ph) < 1.5, '第一根柱总高 = 绘图区高（归一到 1.0）');
ok(svg.indexOf('>R1</text>') > 0 && svg.indexOf('>R2</text>') > 0, '柱下标了 R1/R2');
ok(/0\.00|1\.00/.test(svg), 'y 轴写 0.00 / 1.00');

ok(P.render(d, { seriesMode: 'first' }).indexOf('>R2</text>') < 0, '只画 R1 时不再出现 R2');
ok(P.render(d, { showPct: true }).indexOf('%</text>') > 0, '段内可写百分比');
ok(P.render(d, { showLegend: false }).indexOf('>KO</text>') < 0, '关图例后不写 KO');
ok(/width="900" height="600"/.test(P.render(d, { width: 900, height: 600 })), '宽高透传');

let m1 = '';
try { P.parse([]); } catch (e) { m1 = e.message; }
ok(/没有数据/.test(m1), '空表报错');
let m2 = '';
try { P.parse([['Group', 'type'], ['a', 'KO']]); } catch (e) { m2 = e.message; }
ok(/没认出数值列/.test(m2), '缺数值列时报错');

const csv = P.toCsv(d).split('\n');
ok(csv[0] === 'group,type,R1,R2', 'CSV 表头');
ok(csv.length === 1 + 21 * 2, '1 + 42 行，实际 ' + csv.length);

console.log('propbar core check: ' + pass + ' 项通过' + (fail ? '，' + fail + ' 项失败' : ''));
if (fail) process.exit(1);
