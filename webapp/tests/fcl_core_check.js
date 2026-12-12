/* 复合连线堆叠柱内核离线自检：node tests/fcl_core_check.js */
const fs = require('fs');
const path = require('path');
const CORE = path.join(__dirname, '..', 'static', 'tools', 'fcl', 'fcl_core.js');
const win = {};
new Function('window', fs.readFileSync(CORE, 'utf8'))(win);
const P = win.FCL;
const demo = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'static', 'tools', 'fcl', 'demo_data.json'), 'utf8'));

let pass = 0, fail = 0;
function ok(cond, msg) { if (cond) { pass++; return; } fail++; console.log('  ✗ ' + msg); }
const close = (a, b, tol) => Math.abs(a - b) <= (tol == null ? 0.005 : tol);

/* ---- 1. 解析 ---- */
const d = P.parse(demo.rows);
ok(d.nFacets === 4 && d.facets.join('') === 'ABCD', '4 个分面 A–D');
ok(d.cats.join(',') === '3 mo.,4 mo.,6 mo.,8 mo.', '4 个 X 类目，顺序按出现');
ok(d.segs.join(',') === 'Apoc1,Ldlr1', '2 个段');
ok(d.nBars === 16, '4 × 4 = 16 根柱');
ok(d.nMissing === 0, '没有缺格（每个 X 都至少有一段有值）');
ok(close(d.maxTotal, 1.737), '最高柱合计 1.737（A-4mo）');
ok(close(d.grid[0][0].total, 1.083), 'A-3mo = 0.430 + 0.653 = 1.083');

/* ---- 2. 出图 ---- */
const svg = P.render(d, P.DEFAULT_STYLE);
const g = d.geo;
ok(g.yMax === 2, '纵轴取整到 2，实际 ' + g.yMax);
const rects = Array.from(svg.matchAll(/<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)" fill="(#[0-9A-F]{6})"/g))
  .filter((m) => +m[3] < 200);
ok(rects.length === 28, '12 根双段 + 4 根单段（Apoc1 缺 8 mo.）= 28 块，实际 ' + rects.length);
/* 每根柱自己顶到合计高度 */
const cx0 = +rects[0][1];
const col0 = rects.filter((m) => Math.abs(+m[1] - cx0) < 0.6);
const hSum = col0.reduce((a, m) => a + +m[4], 0);
ok(Math.abs(hSum - (1.083 / g.yMax) * g.ph) < 1.5, 'A-3mo 柱高 = 1.083/2 × 绘图区高（' + hSum.toFixed(1) + '）');
/* 折线：4 个分面各一条 */
ok((svg.match(/<polyline /g) || []).length === 4, '4 条折线，实际 ' + (svg.match(/<polyline /g) || []).length);
ok((svg.match(/<circle /g) || []).length >= 16, '至少 16 个数据点');
/* 折线顶点落在柱顶 */
const poly = svg.match(/<polyline points="([^"]+)"/);
const firstPt = poly[1].split(' ')[0].split(',').map(Number);
ok(Math.abs(firstPt[1] - (g.plotBot - (1.083 / g.yMax) * g.ph)) < 1.2, '折线首点落在 A-3mo 柱顶');

/* ---- 3. 参数 ---- */
ok(P.render(d, { lineMode: 'seg:Ldlr1' }) !== svg, '可改成只连某一段');
const segSvg = P.render(d, { lineMode: 'seg:Ldlr1' });
const sp = segSvg.match(/<polyline points="([^"]+)"/)[1].split(' ')[0].split(',').map(Number);
ok(sp[1] > firstPt[1], 'Ldlr1 的线点比合计低（0.653 < 1.083，y 更大）');
ok(P.render(d, { showPoints: false }).match(/<circle /g) === null, '关数据点后没有圆');
ok(P.render(d, { lineDash: '5 3' }).indexOf('stroke-dasharray="5 3"') > 0, '可画虚线');
ok(P.render(d, { showLegend: false }).indexOf('>Apoc1</text>') < 0, '关图例后不写段名');
ok(P.render(d, { facetTitle: false }).indexOf('font-weight="600">A</text>') < 0, '关分面标题后不写 A');
ok(/width="1000" height="600"/.test(P.render(d, { width: 1000, height: 600 })), '宽高透传');

/* ---- 4. 缺格：线要断开 ---- */
const gap = P.parse([
  ['f', 'x', 's', 'v'],
  ['A', 'x1', 's1', 1],
  ['A', 'x2', 's1', 2],
  ['B', 'x3', 's1', 3],      /* 先出现 x3，保证类目顺序是 x1…x4 */
  ['A', 'x4', 's1', 4],
  ['B', 'x1', 's1', 1],
]);
ok(gap.cats.join(',') === 'x1,x2,x3,x4', '类目按首次出现排序');
ok(gap.nMissing === 3, '缺 3 格（A-x3、B-x2、B-x4），实际 ' + gap.nMissing);
const gapSvg = P.render(gap, P.DEFAULT_STYLE);
const polys2 = gapSvg.match(/<polyline points="([^"]+)"/g) || [];
ok(polys2.length === 1, '缺格只在连续处连线：A 只有 x1–x2 成段（' + polys2.length + ' 条）');
ok(polys2[0].split(' ').length - 1 === 2, '那一段只有 2 个点');

/* ---- 5. 脏数据与报错 ---- */
const dirty = P.parse([
  ['f', 'x', 's', 'v'],
  ['A', 'x1', 's1', 1],
  ['A', 'x1', 's1', 2],
  ['', 'x1', 's1', 3],
  ['A', '', 's1', 4],
  ['A', 'x2', '', 5],
  ['A', 'x2', 's2', 'z'],
]);
ok(dirty.nFacets === 1 && dirty.nBars === 1, '空标签与非法数值都被跳过');
ok(close(dirty.grid[0][0].total, 3), '同一 (分面, X, 段) 相加 1+2=3');
ok(dirty.skipped === 4, '跳过 4 行');
let m1 = '';
try { P.parse([]); } catch (e) { m1 = e.message; }
ok(/至少要有表头/.test(m1), '空表报错');
let m2 = '';
try { P.parse([['f', 'x', 's'], ['a', 'b', 'c'], ['d', 'e', 'f']]); } catch (e) { m2 = e.message; }
ok(/至少要四列/.test(m2), '列数不足时报错');
let m3 = '';
try { P.parse([['f', 'x', 's', 'v'], ['a', 'b', 'c', 'z'], ['d', 'e', 'f', 'w']]); } catch (e) { m3 = e.message; }
ok(/没认出数值列/.test(m3), '没有数值列时报错');

/* ---- 6. CSV ---- */
const csv = P.toCsv(d).split('\n');
ok(csv[0] === 'facet,category,Apoc1,Ldlr1,total', 'CSV 表头');
ok(csv.length === 1 + 16, '1 + 16 格 = 17 行，实际 ' + csv.length);
ok(/^A,3 mo\.,0\.430027,0\.652981,1\.083008$/.test(csv[1]), 'A-3mo 行数值与合计');

console.log('fcl core check: ' + pass + ' 项通过' + (fail ? '，' + fail + ' 项失败' : ''));
if (fail) process.exit(1);
