/* 环状+柱状比例图内核离线自检：node tests/ringratio_core_check.js */
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const core = fs.readFileSync(path.join(ROOT, 'static/tools/ringratio/ringratio_core.js'), 'utf8');
const win = {};
new Function('window', core)(win);
const RING = win.RING;
if (!RING) throw new Error('内核没挂到 window.RING 上');

let pass = 0;
function ok(cond, msg) {
  if (!cond) { console.error('FAIL ' + msg); process.exitCode = 1; return; }
  pass++;
}

const demo = JSON.parse(fs.readFileSync(path.join(ROOT, 'static/tools/ringratio/demo_data.json'), 'utf8'));
const d = RING.parse(demo.rows);

/* ---- 1. 解析 ---- */
ok(d.nGroups === 3, '三组');
ok(d.nItems === 15, '15 项，实际 ' + d.nItems);
ok(d.total === 48, '合计 48，实际 ' + d.total);
ok(d.skipped === 0, '没有跳过的行');
ok(d.groups.map((g) => g.name).join(',') === 'groupA,groupB,groupC', '组序按首次出现');
ok(d.groups.map((g) => g.items.length).join(',') === '7,4,4', '各组项数 7/4/4');
ok(d.groups.map((g) => g.sum).join(',') === '28,10,10', '各组小计 28/10/10');
ok(d.groups.map((g) => g.max).join(',') === '7,4,4', '各组最大 7/4/4');
ok(d.groups.map((g) => g.axMax).join(',') === '7,4,4', '轴顶 7/4/4');

/* ---- 2. 占比与原图逐段一致 ---- */
const pctA = d.groups[0].items.map((i) => i.pct.toFixed(2)).join(' ');
ok(pctA === '3.57 7.14 10.71 14.29 17.86 21.43 25.00', 'A 组占比：' + pctA);
const pctB = d.groups[1].items.map((i) => i.pct.toFixed(2)).join(' ');
ok(pctB === '10.00 20.00 30.00 40.00', 'B 组占比：' + pctB);
d.groups.forEach((g) => {
  const s = g.items.reduce((a, it) => a + it.pct, 0);
  ok(Math.abs(s - 100) < 1e-9, g.name + ' 占比合计 100%');
});

/* ---- 3. 深浅排名：值最大最深 ---- */
const it = d.groups[0].items;
ok(it[6].rank === 0 && it[0].rank === 6, 'A 组 7 最深(rank0)、1 最浅(rank6)');
ok(RING.mixWhite('#AA8A6E', 0) === '#AA8A6E', 'rank0 = 基色本身');
/* 平台最浅那档实测 (213,197,183) = #D5C5B7 —— 与 i/(2(k−1)) 混白模型逐通道一致 */
ok(RING.mixWhite('#AA8A6E', 0.5) === '#D5C5B7', '最浅档 #D5C5B7，实际 ' + RING.mixWhite('#AA8A6E', 0.5));

/* ---- 4. 渲染骨架 ---- */
const svg = RING.render(d, RING.DEFAULT_STYLE);
ok(svg.indexOf('<svg') === 0 && svg.indexOf('</svg>') > 0, '出完整 svg');
const paths = Array.from(svg.matchAll(/<path d="([^"]+)"[^>]*fill="(#[0-9A-F]{6})"[^>]*>/g));
ok(paths.length === 30, '15 根柱 + 15 段环 = 30 块，实际 ' + paths.length);
const titles = (svg.match(/<title>/g) || []).length;
ok(titles === 30, '每块都带悬浮提示，实际 ' + titles);

/* ---- 5. 柱长按本组最大值归一：各组最高那根顶到同一个外圈 ---- */
function radii(p) {
  const m = Array.from(p.matchAll(/A([\d.]+) ([\d.]+) 0/g)).map((x) => +x[1]);
  return m;                       /* [外半径, 内半径] */
}
const bars = [], segs = [];
paths.forEach((m) => {
  const r = radii(m[1]);
  if (r.length < 2) return;
  if (r[1] < 200) bars.push(r); else segs.push(r);
});
ok(bars.length === 15, '15 根柱（内径=中心孔），实际 ' + bars.length);
ok(segs.length === 15, '15 段环（内径=环带内径），实际 ' + segs.length);
const barTop = Math.max.apply(null, bars.map((r) => r[0]));
const atTop = bars.filter((r) => Math.abs(r[0] - barTop) < 0.5).length;
ok(atTop === 3, '每组各有一根顶到柱区外圈（共 3 根），实际 ' + atTop);
const rout = Math.max.apply(null, segs.map((r) => r[0]));
ok(Math.abs(barTop / rout - 0.845) < 0.005, '柱区外圈 = 0.845 倍外径，实际 ' + (barTop / rout).toFixed(3));

/* ---- 6. 轴：每组一根 + 刻度 1..n-1 ---- */
const axisLines = Array.from(svg.matchAll(/<line x1="([\d.]+)" y1="([\d.]+)" x2="([\d.]+)" y2="([\d.]+)" stroke="#3B3B3B"/g));
ok(axisLines.length > 0, '有径向轴线');
const axisTexts = Array.from(svg.matchAll(/<text[^>]*fill="#3B3B3B"[^>]*>(\d+)<\/text>/g)).map((m) => +m[1]);
const sortedA = axisTexts.slice().sort((a, b) => a - b).join(',');
ok(sortedA === '1,1,1,2,2,2,3,3,3,4,5,6', '刻度数字 1..6 + 两组 1..3，实际 ' + sortedA);

/* ---- 7. 百分比文字 ---- */
const pctTexts = Array.from(svg.matchAll(/<text[^>]*fill="#333333"[^>]*>([\d.]+)<\/text>/g)).map((m) => m[1]);
ok(pctTexts.length === 15, '15 个百分比标签，实际 ' + pctTexts.length);
ok(pctTexts.indexOf('3.57') >= 0 && pctTexts.indexOf('25') >= 0 && pctTexts.indexOf('40') >= 0, '关键百分比在（3.57 / 25 / 40）');

/* ---- 8. 组名 ---- */
ok(svg.indexOf('>groupA<') > 0 && svg.indexOf('>groupB<') > 0 && svg.indexOf('>groupC<') > 0, '三个组名都在');

/* ---- 9. 关闭开关 ---- */
const noPct = RING.render(RING.parse(demo.rows), Object.assign({}, RING.DEFAULT_STYLE, { showPct: false }));
ok(noPct.indexOf('fill="#333333"') < 0, '关掉百分比后不再输出百分比文字');
const noName = RING.render(RING.parse(demo.rows), Object.assign({}, RING.DEFAULT_STYLE, { showGroupName: false }));
ok(noName.indexOf('>groupA<') < 0, '关掉组名后不再输出组名');
const noAxis = RING.render(RING.parse(demo.rows), Object.assign({}, RING.DEFAULT_STYLE, { showAxis: false }));
ok(noAxis.indexOf('stroke="#3B3B3B"') < 0, '关掉坐标轴后不再输出轴线');

/* ---- 10. 组内排序 ---- */
const asc = RING.parse(demo.rows);
const svgAsc = RING.render(asc, Object.assign({}, RING.DEFAULT_STYLE, { sortIn: 'desc' }));
const firstPct = /fill="#AA8A6E"[^>]*><title>[^<]*：([\d.]+)%/.exec(svgAsc.replace(/<path d="[^"]+" /g, '<path '));
ok(!!firstPct && +firstPct[1] === 25, '按大到小排后，最深的 25% 段排在最前');

/* ---- 11. 并列值同色 ---- */
const tie = RING.parse([['name', 'group', 'value'], ['X', 'g', 2], ['Y', 'g', 2], ['Z', 'g', 5]]);
ok(tie.groups[0].items[0].rank === tie.groups[0].items[1].rank, '并列的两项排名相同');
ok(tie.groups[0].items[0].k === 2, '去重后只有 2 档');

/* ---- 12. 脏数据与兜底 ---- */
const dirty = RING.parse([['name', 'group', 'value'], ['A', 'g1', 0], ['B', 'g1', -3], ['C', 'g1', 2], ['D', '', 5], ['E', 'g1', 'x']]);
ok(dirty.skipped === 4 && dirty.nItems === 1, '值 ≤0 / 空组 / 非数值都跳过：' + dirty.skipped + '/' + dirty.nItems);
ok(RING.parse([]).empty, '空表标记 empty');
ok(RING.render(RING.parse([]), RING.DEFAULT_STYLE).indexOf('没有可画的数据') > 0, '空表出提示');

/* ---- 13. 无表头也能认（名称,分组,值） ---- */
const noHead = RING.parse([['A', 'g1', 3], ['B', 'g1', 5], ['C', 'g2', 2]]);
ok(noHead.nGroups === 2 && noHead.nItems === 3, '无表头按三列位置解析');

/* ---- 14. CSV ---- */
const csv = RING.toCsv(d).split('\n');
ok(csv.length === 16 && csv[0] === 'name,group,value,pct_in_group', 'CSV 16 行含表头，实际 ' + csv.length);

/* ---- 15. 单组单项目不炸 ---- */
const one = RING.parse([['name', 'group', 'value'], ['A', 'g', 5]]);
const svgOne = RING.render(one, RING.DEFAULT_STYLE);
ok(svgOne.indexOf('<path') > 0 && svgOne.indexOf('100') > 0, '单项时占比 100% 且能出图');

console.log('ringratio core check: ' + pass + ' 项通过');
