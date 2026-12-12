/* 多组分类柱状图内核离线自检：node tests/multicat_core_check.js */
const fs = require('fs');
const path = require('path');
const CORE = path.join(__dirname, '..', 'static', 'tools', 'multicat', 'multicat_core.js');
const win = {};
new Function('window', fs.readFileSync(CORE, 'utf8'))(win);
const P = win.MCB;
const demo = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'static', 'tools', 'multicat', 'demo_data.json'), 'utf8'));

let pass = 0, fail = 0;
function ok(cond, msg) { if (cond) { pass++; return; } fail++; console.log('  ✗ ' + msg); }
const close = (a, b, tol) => Math.abs(a - b) <= (tol == null ? 0.005 : tol);

/* ---- 1. 解析：同一分类多行 = 重复 ---- */
const d = P.parse(demo.rows);
ok(d.nGroups === 8, '8 个分类，实际 ' + d.nGroups);
ok(d.nMetrics === 4, '4 个指标 P1–P4，实际 ' + d.nMetrics);
ok(d.metrics.join('/') === 'P1/P2/P3/P4', '表头顺序 P1..P4');
ok(d.nVals === 160, '8 × 4 × 5 = 160 个数据点，实际 ' + d.nVals);
ok(d.reps === 5, '每格最多 5 个重复');
ok(d.skipped === 0, '没有跳过行');
ok(d.groups[0].cells[0].n === 5 && close(d.groups[0].cells[0].mean, 50.0),
  'C1 的 P1 均值 50.0（5 个重复）');
ok(close(d.groups[0].cells[0].sd, 3.7417, 0.001), 'C1 的 P1 SD = 3.7417');
ok(close(d.groups[5].cells[0].mean, 77.4), 'C6 的 P1 最高 77.4');

/* ---- 2. 三种误差口径 ---- */
const rec = d.groups[0].cells[0];
ok(close(P.errOf(rec, 'sd'), 3.7417, 0.001), 'SD 口径');
ok(close(P.errOf(rec, 'se'), 3.7417 / Math.sqrt(5), 0.001), 'SE = SD/√5');
ok(close(P.errOf(rec, 'ci'), 2.776 * 3.7417 / Math.sqrt(5), 0.001), 'CI = t(0.975,4)=2.776 × SE');
ok(P.errOf(rec, 'none') === 0, 'none 口径返回 0');
ok(P.errOf({ vals: [5], mean: 5, sd: 0 }, 'sd') === 0, '单样本不画误差');

/* ---- 3. 出图 ---- */
const svg = P.render(d, P.DEFAULT_STYLE);
const g = d.geo;
ok(g.yMax === 100, 'Y 轴取整到 100，实际 ' + g.yMax);
ok(close(g.slotU, g.pw / (8 * (4 + 0.34)), 0.02), '槽位 = 绘图区 / (8 组 × 4.34)');
const rects = Array.from(svg.matchAll(/<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)" fill="(#[0-9A-F]{6})"/g))
  .filter((m) => +m[3] < 100);   /* 去掉整张白底 */
ok(rects.length === 32, '8 组 × 4 指标 = 32 根柱，实际 ' + rects.length);
/* 柱高 = 均值 / yMax × 绘图区高 */
const h0 = +rects[0][4];
ok(Math.abs(h0 - (50 / g.yMax) * g.ph) < 1.5, 'C1-P1 柱高 = 50/100 × 绘图区高（' + h0.toFixed(1) + '）');
/* C6 的 P1 比 C1 高 */
ok(+rects[20][4] > +rects[0][4], 'C6-P1 的柱比 C1-P1 高');
/* 每根柱一根误差竖线 + 一根端帽 */
const caps = Array.from(svg.matchAll(/<line x1="([\d.]+)" y1="([\d.]+)" x2="([\d.]+)" y2="([\d.]+)" stroke="#3A3F4B" stroke-width="1.2"\/>/g));
ok(caps.length === 32 * 2, '32 根柱 × (竖线 + 端帽) = 64 条线，实际 ' + caps.length);
/* 散点：32 格 × 5 个点 */
const dots = Array.from(svg.matchAll(/<circle /g));
ok(dots.length === 160, '160 个重复散点，实际 ' + dots.length);

/* ---- 4. 参数 ---- */
ok(P.render(d, { showPoints: false }).match(/<circle /g) === null, '关散点后没有 circle');
ok(P.render(d, { errMode: 'none' }).match(/<line[^>]*stroke="#3A3F4B"/g) === null,
  '不画误差时没有误差线（散点的 circle 仍在）');
ok(P.render(d, { showValue: true }).indexOf('>50.0<') > 0, '柱顶可写均值');
ok(P.render(d, { legendPos: 'right' }) !== svg, '图例可挪到右侧');
ok(P.render(d, { legendPos: 'none' }).indexOf('>P1</text>') < 0, '关图例后不写指标名');
ok(P.render(d, { xLabelRotate: 45 }).indexOf('rotate(-45') > 0, 'X 标签可斜排');
ok(P.render(d, { yMax: 120 }).indexOf('120') > 0, 'Y 上限可手填');
ok(/width="900" height="600"/.test(P.render(d, { width: 900, height: 600 })), '宽高透传');

/* ---- 5. 脏数据与报错 ---- */
const dirty = P.parse([['Name', 'A', 'B'], ['g1', 1, 2], ['g1', 3, ''], ['', 9, 9], ['g2', '', '']]);
ok(dirty.nGroups === 1 && dirty.skipped === 2, '空分类名与全空行被跳过（跳过 2 行）');
ok(dirty.groups[0].cells[0].n === 2 && dirty.groups[0].cells[1].n === 1, 'A 列 n=2、B 列 n=1');
let m1 = '';
try { P.parse([]); } catch (e) { m1 = e.message; }
ok(/没有数据/.test(m1), '空表报错');
let m2 = '';
try { P.parse([['Name'], ['a']]); } catch (e) { m2 = e.message; }
ok(/至少要两列/.test(m2), '只有一列时报错');
let m3 = '';
try { P.parse([['Name', 'X'], ['a', 'y'], ['b', 'z']]); } catch (e) { m3 = e.message; }
ok(/没认出数值列/.test(m3), '没有数值列时报错');

/* ---- 6. CSV ---- */
const csv = P.toCsv(d).split('\n');
ok(csv[0] === 'category,metric,n,mean,sd,sem,ci95,values', 'CSV 表头');
ok(csv.length === 1 + 32, '1 + 32 格 = 33 行，实际 ' + csv.length);
ok(/^C1,P1,5,50\.0000,3\.741\d,1\.673\d,4\.645\d,51\|51\|48\|55\|45$/.test(csv[1]),
  'C1/P1 行：n=5、均值 50、原始值 51|51|48|55|45');

console.log('multicat core check: ' + pass + ' 项通过' + (fail ? '，' + fail + ' 项失败' : ''));
if (fail) process.exit(1);
