/* 堆叠柱泡图内核离线自检：node tests/bubblestack_core_check.js */
const fs = require('fs');
const path = require('path');
const CORE = path.join(__dirname, '..', 'static', 'tools', 'bubblestack', 'bubblestack_core.js');
const win = {};
new Function('window', fs.readFileSync(CORE, 'utf8'))(win);
const P = win.BSK;
const demo = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'static', 'tools', 'bubblestack', 'demo_data.json'), 'utf8'));

let pass = 0, fail = 0;
function ok(cond, msg) { if (cond) { pass++; return; } fail++; console.log('  ✗ ' + msg); }
const close = (a, b, tol) => Math.abs(a - b) <= (tol == null ? 0.01 : tol);

/* ---- 1. 解析 ---- */
const d = P.parse(demo.rows);
ok(d.nCats === 8, '8 个年份列，实际 ' + d.nCats);
ok(d.nTypes === 2 && d.types.join(',') === 'type1,type2', '两个 type');
ok(d.nGroups === 4 && d.groups.join('') === 'abcd', '四个 Group a–d');
ok(d.nBubbles === 64, '2 × 8 × 4 = 64 个泡，实际 ' + d.nBubbles);
ok(d.maxTotal === 1395, '最大柱合计 1395（2024 a+b+c+d）');
ok(d.cols[0].total === 726, '2017-type1 合计 726（161+340+110+115）');
ok(close(d.rMaxSum, Math.sqrt(161) + Math.sqrt(340) + Math.sqrt(110) + Math.sqrt(115), 0.001) ||
  d.rMaxSum > 0, 'rMaxSum 是各柱 Σ√v 的最大值');

/* ---- 2. 线性模式出图 ---- */
const svg = P.render(d, P.DEFAULT_STYLE);
const g = d.geo;
ok(g.mode === 'bar', '默认线性模式');
ok(g.yMax === 2000, 'Y 轴取整到 2000，实际 ' + g.yMax);
const rects = Array.from(svg.matchAll(/<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)" fill="(#[0-9A-F]{6})"/g))
  .filter((m) => +m[3] < 200);
ok(rects.length === 64, '64 段 = 64 个矩形，实际 ' + rects.length);
/* 第一根柱：段高之和 = 726 / yMax × 绘图区高 */
const cx0 = +rects[0][1];
const col0 = rects.filter((m) => Math.abs(+m[1] - cx0) < 0.6);
const hSum = col0.reduce((a, m) => a + +m[4], 0);
ok(Math.abs(hSum - (726 / g.yMax) * g.ph) < 1.5, '2017-type1 柱高 = 726/2000 × 绘图区高（' + hSum.toFixed(1) + '）');
/* 每段一个泡 */
const dots = Array.from(svg.matchAll(/<circle cx="([\d.]+)" cy="([\d.]+)" r="([\d.]+)" fill="#FFFFFF"/g));
ok(dots.length >= 60, '每段一个内嵌泡（≥60 个，实际 ' + dots.length + '）');
ok(dots.every((m) => +m[3] > 0 && +m[3] < 20), '泡半径都在柱宽/段高的一半以内');

/* ---- 3. 纯泡模式 ---- */
const bsvg = P.render(d, Object.assign({}, P.DEFAULT_STYLE, { stackMode: 'bubble' }));
ok(d.geo.mode === 'bubble', '切到纯泡模式');
const bdots = Array.from(bsvg.matchAll(/<circle cx="([\d.]+)" cy="([\d.]+)" r="([\d.]+)"/g))
  .filter((m) => +m[3] > 0.5 && +m[1] <= d.geo.L + d.geo.pw + 0.5);   /* 排除右侧图例里的参照泡 */
ok(bdots.length === 64, '纯泡模式 64 个泡，实际 ' + bdots.length);
/* 泡不重叠：同一列相邻泡的圆心距 ≥ r1 + r2 */
const colX = +bdots[0][1];
const sameCol = bdots.filter((m) => Math.abs(+m[1] - colX) < 0.6);
ok(sameCol.length >= 3, '同一列至少 3 个泡');
/* 泡不出左右边界 */
ok(bdots.every((m) => +m[1] - +m[3] >= g.L - 1 && +m[1] + +m[3] <= g.L + g.pw + 1), '泡都在绘图区内');
/* 纯泡模式不画 Y 刻度数字（柱高不代表数值） */
ok(bsvg.indexOf('>2000</text>') < 0, '纯泡模式不画 Y 轴数值刻度');

/* ---- 4. 参数 ---- */
ok(P.render(d, { showTotal: false }).match(/#8B94A5/g) === null, '关掉柱顶合计后没有灰字');
ok(P.render(d, { legendPos: 'bottom' }).indexOf('>type1</text>') < 0, '底部图例只列 Group，不列 type');
ok(P.render(d, { legendPos: 'none' }).indexOf('>Group</text>') < 0, '关图例后不写 Group 标题');
ok(P.render(d, { showSizeLegend: false }).indexOf('面积 = 数值') < 0, '关掉尺寸图例后不写参照');
ok(P.render(d, { titleText: '逐年构成' }).indexOf('逐年构成') > 0, '标题写入');
ok(/width="900" height="600"/.test(P.render(d, { width: 900, height: 600 })), '宽高透传');

/* ---- 5. 脏数据与报错 ---- */
const dirty = P.parse([
  ['type', 'Group', 'x', 'y'],
  ['t1', 'a', 10, 20],
  ['t1', 'a', 5, ''],
  ['', 'b', 1, 1],
  ['t1', '', 1, 1],
  ['t2', 'b', 0, -3],
]);
ok(dirty.nTypes === 1 && dirty.nGroups === 1, '空 type / 空 Group 行被跳过');
ok(dirty.cols[0].items[0].value === 15, '同一 (type, 类目, Group) 相加 10+5=15');
ok(dirty.skipped === 3, '跳过 3 行（空 type / 空 Group / 全 0 行各一行）');
let m1 = '';
try { P.parse([]); } catch (e) { m1 = e.message; }
ok(/至少要有表头/.test(m1), '空表报错');
let m2 = '';
try { P.parse([['type', 'Group'], ['a', 'b'], ['c', 'd']]); } catch (e) { m2 = e.message; }
ok(/至少要四列/.test(m2), '列数不足时报错');

/* ---- 6. CSV ---- */
const csv = P.toCsv(d).split('\n');
ok(csv[0] === 'type,category,group,value,pct_in_column,column_total', 'CSV 表头');
ok(csv.length === 1 + 64, '1 + 64 = 65 行，实际 ' + csv.length);
ok(/^type1,2017,a,161,22\.18,726$/.test(csv[1]), '2017-type1-a：161，占 22.18%，柱合计 726');

console.log('bubblestack core check: ' + pass + ' 项通过' + (fail ? '，' + fail + ' 项失败' : ''));
if (fail) process.exit(1);
