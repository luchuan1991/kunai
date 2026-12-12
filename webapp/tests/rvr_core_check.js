/* 折纸河流图内核离线自检：node tests/rvr_core_check.js */
const fs = require('fs');
const path = require('path');
const CORE = path.join(__dirname, '..', 'static', 'tools', 'rvr', 'rvr_core.js');
const win = {};
new Function('window', fs.readFileSync(CORE, 'utf8'))(win);
const P = win.RVR;
const demo = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'static', 'tools', 'rvr', 'demo_data.json'), 'utf8'));

let pass = 0, fail = 0;
function ok(cond, msg) { if (cond) { pass++; return; } fail++; console.log('  ✗ ' + msg); }
const close = (a, b, tol) => Math.abs(a - b) <= (tol == null ? 0.01 : tol);

/* ---- 1. 解析 ---- */
const d = P.parse(demo.rows);
ok(d.nX === 5 && d.xs[0] === 'day01' && d.xs[4] === 'day05', '5 个时间点 day01–day05');
ok(d.nCats === 10 && d.cats[0] === 'A1' && d.cats[9] === 'A10', '10 个分类 A1–A10');
ok(d.totals.join(',') === '515,1086,1610,324,2720', '各时间点合计');
ok(d.maxTotal === 2720 && d.grand === 6255, '最大合计 2720、总合计 6255');
ok(d.series[0][0] === 20 && d.series[9][4] === 270, '取值抽查：A1-day01=20、A10-day05=270');

/* ---- 2. 河流模式（默认） ---- */
const svg = P.render(d, P.DEFAULT_STYLE);
const g = d.geo;
ok(g.stream === true, '默认河流模式');
ok((svg.match(/<polygon /g) || []).length === 10, '10 条色带，实际 ' + (svg.match(/<polygon /g) || []).length);
/* 河流模式不标纵轴数字（累计偏移不可读），只画中线 */
ok(!/>1360</.test(svg) && !/>680</.test(svg), '河流模式不给纵轴刻度数字');
ok(svg.indexOf('stroke="#EDF0F5"') > 0, '河流模式画了中线');
/* 折痕：5 个时间点 × 10 条带 */
ok((svg.match(/stroke="#FFFFFF" stroke-width="1"\/>/g) || []).length >= 40, '折痕竖线存在');

/* 对称性：整叠的上边界与下边界关于中线对称 */
const polys = Array.from(svg.matchAll(/<polygon points="([^"]+)"/g)).map((m) => m[1]);
const first = polys[0].split(' ').map((p) => p.split(',').map(Number));
const last = polys[polys.length - 1].split(' ').map((p) => p.split(',').map(Number));
const midY = g.plotTop + g.ph / 2;
const topY = Math.min.apply(null, first.map((p) => p[1]));
const botY = Math.max.apply(null, last.map((p) => p[1]));
ok(Math.abs((topY + botY) / 2 - midY) < 2, '整叠关于中线对称（顶 ' + topY.toFixed(1) + '、底 '
  + botY.toFixed(1) + '、中线 ' + midY.toFixed(1) + '）');

/* ---- 3. 堆叠模式 ---- */
const ssvg = P.render(d, { mode: 'stack', curve: 'fold' });
ok(d.geo.stream === false, '切到堆叠模式');
ok(ssvg.indexOf('>' + d.geo.yMax + '<') > 0, '堆叠模式标出轴顶 ' + d.geo.yMax);
/* 第一根柱（day01）的色带之和不等于 0 —— 即确实在 0 之上堆 */
const sPolys = Array.from(ssvg.matchAll(/<polygon points="([^"]+)"/g)).map((m) => m[1]);
ok(sPolys.length === 10, '堆叠模式同样 10 条带');
const lowest = Math.max.apply(null, sPolys.map((p) => Math.max.apply(null,
  p.split(' ').map((q) => +q.split(',')[1]))));
ok(Math.abs(lowest - d.geo.plotBot) < 1.5, '堆叠模式底边贴住基线（' + lowest.toFixed(1) + ' vs ' + d.geo.plotBot + '）');

/* ---- 4. 平滑模式 ---- */
const msvg = P.render(d, { curve: 'smooth' });
ok(msvg !== svg, '平滑与折纸的输出不同');
ok((msvg.match(/<polygon /g) || []).length === 10, '平滑模式仍 10 条带');
/* 平滑模式不画折痕 */
ok(msvg.indexOf('stroke="#FFFFFF" stroke-width="1"/>') < 0, '平滑模式不画折痕竖线');
/* 单调插值不失真：采样点落在相邻两点之间 */
const f = P.monoSpline([0, 10, 20], [0, 5, 6]);
ok(f(1, 0.5) > 4.5 && f(1, 0.5) < 5.6, '单调插值在中点落在两端之间（' + f(1, 0.5).toFixed(2) + '）');

/* ---- 5. 参数 ---- */
ok(P.render(d, { showValue: true }).indexOf('font-weight="600"') > 0, '可写带内数值');
ok(P.render(d, { showLegend: false }).indexOf('>A1</text>') < 0, '关图例后不写分类名');
ok(P.render(d, { legendPos: 'bottom' }) !== svg, '图例可挪到底部');
ok(P.render(d, { crease: false }).indexOf('stroke="#FFFFFF" stroke-width="1"/>') < 0, '关折痕后没有竖线');
ok(P.render(d, { titleText: '群落演替' }).indexOf('群落演替') > 0, '标题写入');
ok(/width="1000" height="600"/.test(P.render(d, { width: 1000, height: 600 })), '宽高透传');

/* ---- 6. 脏数据与报错 ---- */
const dirty = P.parse([
  ['x', 'A', 'B'],
  ['d1', 10, 5],
  ['', 1, 1],
  ['d2', '', ''],
  ['d3', -5, 3],
]);
ok(dirty.nX === 2, '空标签 / 全空行被跳过（剩 d1、d3）');
ok(dirty.series[0][1] === 0, '负值按 0 处理');
ok(dirty.skipped === 2, '跳过 2 行');
let m1 = '';
try { P.parse([]); } catch (e) { m1 = e.message; }
ok(/至少要有表头/.test(m1), '空表报错');
let m2 = '';
try { P.parse([['x'], ['d1']]); } catch (e) { m2 = e.message; }
ok(/至少要两列/.test(m2), '列数不足时报错');

/* ---- 7. CSV ---- */
const csv = P.toCsv(d).split('\n');
ok(csv[0].indexOf('x,A1,') === 0 && csv[0].indexOf('total') > 0, 'CSV 表头');
ok(csv.length === 1 + 5 + 1, '1 表头 + 5 时间点 + 1 合计行 = 7 行，实际 ' + csv.length);
ok(/^day01,20,40,80,130,66,44,10,15,66,44,515$/.test(csv[1]), 'day01 行数值与合计');
ok(/^total,498,679,942,/.test(csv[6]) && /,6255$/.test(csv[6]), '末行是各分类合计与总合计 6255');

console.log('rvr core check: ' + pass + ' 项通过' + (fail ? '，' + fail + ' 项失败' : ''));
if (fail) process.exit(1);
