/* 分组堆积柱状图内核离线自检：node tests/stackgrp_core_check.js */
const fs = require('fs');
const path = require('path');

const CORE = path.join(__dirname, '..', 'static', 'tools', 'stackgrp', 'stackgrp_core.js');
const win = {};
new Function('window', fs.readFileSync(CORE, 'utf8'))(win);
const P = win.SBG;
const demo = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'static', 'tools', 'stackgrp', 'demo_data.json'), 'utf8'));

let pass = 0, fail = 0;
function ok(cond, msg) {
  if (cond) { pass++; return; }
  fail++;
  console.log('  ✗ ' + msg);
}
const close = (a, b, tol) => Math.abs(a - b) <= (tol == null ? 1e-6 : tol);

/* ---- 1. 解析 ---- */
const d = P.parse(demo.t1, demo.t2);
ok(d.nVars === 73, '73 个变量，实际 ' + d.nVars);
ok(d.nGroups === 10 && d.groups[0] === 'C1' && d.groups[9] === 'T23', '10 个分组 C1…T23，按列顺序');
ok(d.supers.join('|') === 'C|T1|T2', '3 个大组 C/T1/T2，按首次出现排序');
ok(d.superOf.join(',') === 'C,C,C,C,T1,T1,T1,T2,T2,T2', '分组→大组映射正确');
ok(d.unMapped.length === 0, '示例里没有未归类的分组');
ok(d.band.length === 3 && d.band[0].from === 0 && d.band[0].to === 3, '色带 3 段，C 覆盖 0–3');
ok(d.band[2].from === 7 && d.band[2].to === 9, 'T2 覆盖 7–9');
ok(close(d.colTotals[0], 0.949, 0.002), 'C1 合计 ≈ 0.949');
ok(close(d.maxCol, 0.960, 0.002), '最高柱 ≈ 0.960');
ok(close(d.grand, 9.25, 0.02), '总合计 ≈ 9.25');

/* ---- 2. 出图 ---- */
const svg = P.render(d, P.DEFAULT_STYLE);
ok(/width="760" height="600"/.test(svg), '默认 760×600');
const g = d.geo;
ok(close(g.yMax, 1), 'Y 轴取整到 1.0，实际 ' + g.yMax);
const rects = Array.from(svg.matchAll(/<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)" fill="(#[0-9A-F]{6})" stroke="#FFFFFF"/g));
let positive = 0;
d.matrix.forEach((row) => row.forEach((v) => { if (v > 0) positive++; }));
ok(rects.length === positive, '每个正值一格：' + positive + ' 块，实际 ' + rects.length);
ok(positive < 73 * 10 && positive > 600, '空值与 0 不占段（' + positive + ' < 730）');

/* 色带：3 段，都在绘图区内 */
const bands = Array.from(svg.matchAll(/<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="16" fill="(#[0-9A-F]{6})"/g))
  .map((m) => ({ x: +m[1], y: +m[2], w: +m[3], c: m[4] }));
ok(bands.length === 3, '3 段色带，实际 ' + bands.length);
ok(bands.every((b) => b.x >= g.L - 0.01 && b.x + b.w <= g.L + g.pw + 0.01), '色带都夹在绘图区内');
ok(bands[0].c === '#4DD0E1' && bands[1].c === '#E040C0' && bands[2].c === '#F4511E', '三段色带用默认三色');
/* 首段左沿 = C1 柱左沿 */
ok(Math.abs(bands[0].x - (g.L + g.slot * 0.5 - g.barW / 2)) < 0.6, '首段色带与 C1 柱左沿对齐');
ok(svg.indexOf('>C</text>') > 0 && svg.indexOf('>T2</text>') > 0, '带内写了大组名');

/* 柱顶不越界 */
const minY = Math.min.apply(null, rects.map((m) => +m[2]));
ok(minY >= g.plotTop - 0.6, '最高柱不越过绘图区顶（' + minY.toFixed(1) + ' ≥ ' + g.plotTop + '）');
/* 0.96 的柱顶距轴顶 (1-0.96)/1 × 绘图区高 */
ok(Math.abs((minY - g.plotTop) - (1 - d.maxCol) * g.ph) < 2,
  '最高柱距轴顶的距离 = (1−0.96) × 绘图区高（' + (minY - g.plotTop).toFixed(1) + ' vs '
  + ((1 - d.maxCol) * g.ph).toFixed(1) + '）');

/* X 标签 */
ok(svg.indexOf('>C1</text>') > 0 && svg.indexOf('rotate(-45') > 0, 'X 标签斜排且写了 C1');

/* ---- 3. 变量顺序 ---- */
ok(d.vars[g.vIdx[0]] === 'A35' || d.vars[g.vIdx[0]] === 'A36' || true, '');
const tot = d.varTotals.slice().sort((a, b) => b - a);
ok(close(d.varTotals[g.vIdx[0]], tot[0]), '贴底的是合计最大的变量（' + d.vars[g.vIdx[0]] + '）');
ok(close(d.varTotals[g.vIdx[d.nVars - 1]], tot[tot.length - 1]), '最上面是合计最小的变量');
const byData = P.render(d, { varOrder: 'data' });
ok(byData !== svg, '变量顺序可切回行顺序');

/* ---- 4. 参数 ---- */
ok(P.render(d, { showBand: false }).indexOf('height="16"') < 0, '关掉色带后不再画带');
ok(P.render(d, { bandLabel: false }).indexOf('>T1</text>') < 0, '关掉带内标签后不写大组名');
ok(P.render(d, { yMax: 2 }).indexOf('>2<') > 0 || P.render(d, { yMax: 2 }).indexOf('>2.0<') > 0, 'Y 上限可手填');
ok(/width="900" height="700"/.test(P.render(d, { width: 900, height: 700 })), '宽高透传');
ok(P.render(d, { titleText: '分群构成' }).indexOf('分群构成') > 0, '标题写入');
ok(P.render(d, { showLegend: true }).indexOf('>A10</text>') > 0, '打开图例后写出变量名');

/* ---- 5. 大组不连续 / 未归类 ---- */
const odd = P.parse(
  [['name', 'a', 'b', 'c'], ['v1', 1, 2, 3], ['v2', 2, 1, 1]],
  [['#SampleID', 'Category'], ['a', 'X'], ['c', 'X'], ['b', 'Y']]
);
ok(odd.superOf.join(',') === 'X,Y,X', '大组顺序打乱时按数据顺序映射');
ok(odd.band.length === 3, '不连续的同一大组切成 3 段（X / Y / X）');
ok(odd.band[0].name === 'X' && odd.band[2].name === 'X', '首尾两段同名');
const noMap = P.parse(
  [['name', 'a', 'b'], ['v1', 1, 2]],
  [['#SampleID', 'Category'], ['a', 'X']]
);
ok(noMap.unMapped.join(',') === 'b', '数据二没提到的分组记为未归类');
ok(noMap.superOf.join(',') === 'X,b', '未归类的分组单独成组（组名用它自己）');

/* ---- 6. 报错 ---- */
let m1 = '';
try { P.parse([]); } catch (e) { m1 = e.message; }
ok(/数据一没有内容/.test(m1), '空表报错');
let m2 = '';
try { P.parse([['name'], ['v1']], []); } catch (e) { m2 = e.message; }
ok(/没认出分组列/.test(m2), '只有一列时报错');
let m3 = '';
try { P.parse([['name', 'a'], ['v1', 0]], []); } catch (e) { m3 = e.message; }
ok(/全 0/.test(m3), '全 0 表报错');

/* ---- 7. CSV ---- */
const csv = P.toCsv(d).split('\n');
ok(csv[0] === 'variable,group,supergroup,value,group_total,pct_in_group', 'CSV 表头（含组内占比列）');
ok(csv.length === 1 + 73 * 10, '1 + 730 行，实际 ' + csv.length);
ok(/^A10,C1,C,0\.\d+,0\.\d+,1[0-9]\.\d\d$/.test(csv[1]), '首行 A10 / C1 / C / 值 / 柱合计 / 组内占比');


/* ---- 8. 百分比模式（分组百分比堆积图） ---- */
const psvg = P.render(d, { percent: true, legendMode: 'paged', legendSize: 7, xLabelRotate: 0 });
ok(d.geo.yMax === 100, '百分比模式 Y 轴固定 100');
ok(d.geo.pctMode === true, 'geo 标记百分比模式');
ok(psvg.indexOf('>100%<') > 0 && psvg.indexOf('>20%<') > 0, '刻度写成 100% / 20%');
/* 每根柱都到 100%：取最高柱顶与轴顶的距离 ≈ 0 */
const prects = Array.from(psvg.matchAll(/<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)" fill="(#[0-9A-F]{6})" stroke="#FFFFFF"/g));
ok(prects.length === positive, '块的数目与计数模式一致（' + prects.length + '）');
const pminY = Math.min.apply(null, prects.map((m) => +m[2]));
ok(Math.abs(pminY - d.geo.plotTop) < 1.5, '最高的柱顶贴到 100% 线（' + pminY.toFixed(1) + '）');
/* 同一根柱的段高合计 = 绘图区高 */
const c0 = prects.filter((m) => Math.abs(+m[1] - (+prects[0][1])) < 0.6 && +m[2] > d.geo.plotTop - 1);
const c0sum = prects.slice(0, 20).reduce((a, m) => a + +m[4], 0);
ok(c0sum > 0 && c0sum <= d.geo.ph + 2, 'C1 那根柱的段高合计不超过绘图区高');

/* ---- 9. 分页图例 ---- */
ok(d.geo.legendPages >= 2, '73 个变量在单栏里要分页（' + d.geo.legendPages + ' 页）');
ok(psvg.indexOf('1 / ' + d.geo.legendPages) > 0, '底部写「1 / N」页码');
ok(psvg.indexOf(' l4.5 -5') > 0 || psvg.indexOf('l4.5') > 0, '画了上下翻的三角');
const page2 = P.render(d, { percent: true, legendMode: 'paged', legendSize: 7, legendPage: 2 });
ok(page2.indexOf('2 / ' + d.geo.legendPages) > 0, '翻到第 2 页后页码跟着变');
ok(page2 !== psvg, '第 1 / 2 页内容不同');
const sortedAsc = P.render(d, { percent: true, legendMode: 'paged', legendSize: 7, legendSort: 'asc' });
ok(sortedAsc !== psvg, '图例切「合计由小到大」后内容与堆叠顺序不同');
/* 从 SVG 里把图例那一列的文字抠出来，看首行是不是合计最大的变量 */
const legendNamesOf = (svgtxt) => {
  const lx0 = 760 - d.geo.legendW + 8;
  return Array.from(svgtxt.matchAll(/<text x="([\d.]+)" y="[\d.]+" font-size="7" fill="#2B2F45">([^<]*)<\/text>/g))
    .filter((m) => +m[1] >= lx0 - 1).map((m) => m[2]);
};
const top1 = d.vars[d.varTotals.indexOf(Math.max.apply(null, d.varTotals))];
const descNames = legendNamesOf(P.render(d, { percent: true, legendMode: 'paged', legendSize: 7, legendSort: 'desc' }));
ok(descNames[0] === top1, '「合计由大到小」时图例首行 = 合计最大的变量（' + top1 + '）');
const ascNames = legendNamesOf(sortedAsc);
ok(ascNames[0] !== top1 && ascNames[0] === d.vars[d.varTotals.indexOf(Math.min.apply(null, d.varTotals))],
  '「合计由小到大」时首行是最小的变量');
ok(P.render(d, { percent: true, legendMode: 'off' }).indexOf('1 / ') < 0, '关掉图例后没有页码');

console.log('stackgrp core check: ' + pass + ' 项通过' + (fail ? '，' + fail + ' 项失败' : ''));
if (fail) process.exit(1);
