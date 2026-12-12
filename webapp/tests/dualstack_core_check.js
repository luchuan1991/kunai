/* 双形态堆积柱状图内核离线自检：node tests/dualstack_core_check.js */
const fs = require('fs');
const path = require('path');

const CORE = path.join(__dirname, '..', 'static', 'tools', 'dualstack', 'dualstack_core.js');
const win = {};
new Function('window', fs.readFileSync(CORE, 'utf8'))(win);
const P = win.DST;
const demo = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'static', 'tools', 'dualstack', 'demo_data.json'), 'utf8'));

let pass = 0, fail = 0;
function ok(cond, msg) {
  if (cond) { pass++; return; }
  fail++;
  console.log('  ✗ ' + msg);
}
const close = (a, b, tol) => Math.abs(a - b) <= (tol == null ? 1e-6 : tol);

/* ---- 1. 解析 ---- */
const d = P.parse(demo.rows);
ok(d.nCats === 20, '20 个样本，实际 ' + d.nCats);
ok(d.nSegs === 15, '15 个成分，实际 ' + d.nSegs);
ok(d.segs[0] === 'group1' && d.segs[14] === 'group15', '成分名按列顺序 group1…group15');
ok(d.cats[0].name === 'BRH1481', '首行样本名 BRH1481');
ok(close(d.cats[0].total, 150), 'BRH1481 合计 150，实际 ' + d.cats[0].total);
ok(close(d.maxTotal, 218), '最大合计 218（BRH1488），实际 ' + d.maxTotal);
ok(close(d.grand, 3495), '全表合计 3495，实际 ' + d.grand);

/* 每组占比之和 = 100 */
let pctOk = true;
d.cats.forEach((c) => { if (Math.abs(c.pct.reduce((a, b) => a + b, 0) - 100) > 1e-9) pctOk = false; });
ok(pctOk, '每个样本的占比之和都等于 100%');
ok(Math.abs(d.cats[0].pct[0] - 20 / 150 * 100) < 1e-9, 'BRH1481 · group1 占比 = 20/150');
ok(Math.abs(d.cats[0].pct[2] - 6 / 150 * 100) < 1e-9, 'BRH1481 · group3 占比 = 6/150');

/* ---- 2. 刻度 ---- */
ok(P.niceMax(218 * 1.03, 5) === 250, '最大合计 218 → 上联取整 250');

/* ---- 3. 出图 ---- */
const svg = P.render(d, P.DEFAULT_STYLE);
ok(/width="900" height="760"/.test(svg), '默认 900×760');
const g = d.geo;
ok(close(g.yTopMax, 250), '上联轴顶 250');
ok(g.p2Bot > g.p2Top && g.p1Bot > g.p1Top, '两块面板都在画布内');
ok(Math.abs((g.p1Bot - g.p1Top) - (g.p2Bot - g.p2Top)) < 0.5, '上下两联等高');

/* 柱块数：20 类别 × 15 成分 × 2 联 */
const rects = Array.from(svg.matchAll(/<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)" fill="(#[0-9A-F]{6})" stroke="#FFFFFF"/g));
ok(rects.length === 20 * 15 * 2, '20×15×2 = 600 块，实际 ' + rects.length);

/* 上联最高柱顶不越界、下联每列都顶到 100% */
const topPanel = rects.filter((m) => +m[2] >= g.p1Top - 1 && +m[2] + +m[4] <= g.p1Bot + 1);
ok(topPanel.length > 0, '上联有块');
const botPanel = rects.filter((m) => +m[2] + +m[4] > g.p2Top + 10);
ok(botPanel.length > 0, '下联有块');
const minY = Math.min.apply(null, botPanel.map((m) => +m[2]));
ok(Math.abs(minY - g.p2Top) < 2.5, '下联最顶那块贴到 100% 线（' + minY.toFixed(1) + ' vs ' + g.p2Top.toFixed(1) + '）');

/* 段顺序：占比之和最大的成分贴底 */
const sorted = d.segs.map((s, i) => ({ s, v: d.segTotals[i] })).sort((a, b) => b.v - a.v);
ok(d.segs[d.geo.sIdx[0]] === sorted[0].s,
  '贴底的是占比之和最大的成分（' + sorted[0].s + '），实际 ' + d.segs[d.geo.sIdx[0]]);
ok(d.segs[d.geo.sIdx[14]] === sorted[14].s, '最上面那块是占比之和最小的成分');

/* ---- 4. 排序参数 ---- */
const byData = P.render(d, { segOrder: 'data' });
ok(byData.length > 0 && byData !== svg, '成分顺序可切回列顺序');
const byTotal = P.render(d, { rowOrder: 'total-desc' });
ok(byTotal !== svg, '柱可按合计重排');
ok(P.render(d, { rowOrder: 'total-asc' }).length > 0, '柱升序也能出图');

/* ---- 5. 其它参数 ---- */
ok(P.render(d, { showPctOnTop: true }).indexOf('>218<') > 0, '柱顶可写合计');
ok(/width="1000" height="800"/.test(P.render(d, { width: 1000, height: 800 })), '宽高透传');
ok(P.render(d, { topTickStep: 100 }).indexOf('>300<') > 0, '上联步长手动指定（218→300）');
ok(P.render(d, { showTitle: true, titleText: '菌群构成' }).indexOf('菌群构成') > 0, '标题可开关且写入');
ok(P.render(d, { xLabelRotate: 0 }).indexOf('rotate(') < 0, 'X 标签角度设 0 时竖排旋转消失');
ok(P.render(d, { showLegend: false }).indexOf('group15</text>') < 0, '关图例后不再写成分名');

/* ---- 6. 脏数据与报错 ---- */
const dirty = P.parse([
  ['ID', 'a', 'b'],
  ['s1', 3, 1],
  ['s2', '', 0],
  ['s3', 'x', 2],
]);
ok(dirty.nCats === 2 && dirty.skipped === 1, '全 0 行跳过、文本值当 0，剩 2 行');
let m1 = '';
try { P.parse([]); } catch (e) { m1 = e.message; }
ok(/没有数据/.test(m1), '空表报错');
let m2 = '';
try { P.parse([['ID'], ['s1']]); } catch (e) { m2 = e.message; }
ok(/没认出成分列/.test(m2), '只有一列时报「没认出成分列」');
let m3 = '';
try { P.parse([['ID', 'a', 'b'], ['s1', 0, 0]]); } catch (e) { m3 = e.message; }
ok(/全 0/.test(m3), '全 0 表报错');

/* ---- 7. CSV ---- */
const csv = P.toCsv(d).split('\n');
ok(csv[0] === 'category,total,group1,group2,group3,group4,group5,group6,group7,group8,group9,group10,group11,group12,group13,group14,group15',
  'CSV 表头含 15 个成分列');
ok(csv.length === 21, '1 表头 + 20 行 = 21 行，实际 ' + csv.length);
ok(/^BRH1481,150\.0000,20,11,6/.test(csv[1]), '首行 BRH1481,150,20,11,6…');

console.log('dualstack core check: ' + pass + ' 项通过' + (fail ? '，' + fail + ' 项失败' : ''));
if (fail) process.exit(1);
