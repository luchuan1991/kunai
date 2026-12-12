/* 极坐标分组堆叠柱状图内核离线自检：node tests/polarstack_core_check.js */
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const core = fs.readFileSync(path.join(ROOT, 'static/tools/polarstack/polarstack_core.js'), 'utf8');
const win = {};
new Function('window', core)(win);
const PGS = win.PGS;
if (!PGS) throw new Error('内核没挂到 window.PGS 上');

let pass = 0;
function ok(cond, msg) {
  if (!cond) { console.error('FAIL ' + msg); process.exitCode = 1; return; }
  pass++;
}

const demo = JSON.parse(fs.readFileSync(path.join(ROOT, 'static/tools/polarstack/demo_data.json'), 'utf8'));
const d = PGS.parse(demo.rows);

/* ---- 1. 解析 ---- */
ok(d.cats.length === 12, '12 个类别，实际 ' + d.cats.length);
ok(d.samples.length === 6, '6 个样本列，实际 ' + d.samples.length);
ok(d.samples.join(',') === 'sample1,sample2,sample3,sample4,sample5,sample6', '样本列名');
ok(d.groups.join(',') === 'A,B,C,D', '分组顺序 A,B,C,D');
ok(d.maxTotal === 1844, '最大合计 1844（D03），实际 ' + d.maxTotal);
ok(d.skipped === 0, '没有跳过');
ok(d.cats[0].name === 'A03' && d.cats[0].sum === 964, '第一行 A03 合计 964，实际 ' + d.cats[0].sum);

/* ---- 2. 轴：0~2100 / 步长 300（与截图刻度逐格一致） ---- */
const ax = PGS.axisOf(d, PGS.DEFAULT_STYLE);
ok(ax.axisMax === 2100, '轴顶 2100，实际 ' + ax.axisMax);
ok(ax.step === 300, '步长 300，实际 ' + ax.step);
ok(ax.ticks.join(',') === '0,300,600,900,1200,1500,1800,2100', '刻度：' + ax.ticks.join(','));

/* ---- 3. 渲染骨架 ---- */
const svg = PGS.render(d, PGS.DEFAULT_STYLE);
ok(svg.indexOf('<svg') === 0 && svg.indexOf('</svg>') > 0, '出完整 svg');
const stackPaths = Array.from(svg.matchAll(/<path d="([^"]+)" fill="(#[0-9A-F]{6})"[^>]*>\s*<title>([^<]*)<\/title>/g));
ok(stackPaths.length === 84, '12 类别 × 6 样本 + 12 段色带 = 84 块，实际 ' + stackPaths.length);
/* 柱的 title 形如「A03 · sample1：66」，色带的是「A03 · A」，靠「：数值」区分 */
const barTitles = stackPaths.filter((m) => /：\d+$/.test(m[3]));
ok(barTitles.length === 72, '堆叠柱 72 段，实际 ' + barTitles.length);

/* ---- 4. 堆叠顺序：sample1 在里、sample6 在外 ---- */
function radii(p) { return Array.from(p.matchAll(/A([\d.]+) [\d.]+ 0/g)).map((x) => +x[1]); }
const firstCat = stackPaths.filter((m) => /^A03 · sample/.test(m[3]));
ok(firstCat.length === 6, 'A03 有 6 段');
const bySample = {};
firstCat.forEach((m) => {
  const r = radii(m[1]);
  bySample[/· (\w+)：/.exec(m[3])[1]] = Math.min(r[0], r[1]);
});
const order = Object.keys(bySample).sort((a, b) => bySample[a] - bySample[b]);
ok(order.join(',') === 'sample1,sample2,sample3,sample4,sample5,sample6', '由内到外：' + order.join(','));
ok(bySample.sample1 < bySample.sample6, 'sample1 半径更小');

/* ---- 5. 柱高 = 合计 / 轴顶 ---- */
const d03 = stackPaths.filter((m) => /^D03 · sample/.test(m[3]));
const outer = Math.max.apply(null, d03.map((m) => Math.max.apply(null, radii(m[1]))));
const ring0 = Math.min.apply(null, stackPaths.filter((m) => /·/.test(m[3]) && !/：/.test(m[3])).map((m) => Math.min.apply(null, radii(m[1]))));
const ring1 = Math.max.apply(null, stackPaths.map((m) => Math.max.apply(null, radii(m[1]))));
/* 柱顶半径 = 孔 + (合计/轴顶) × (柱区外沿 − 孔) = 0.26 + 0.878 × 0.646 ≈ 0.827 R */
ok(Math.abs(outer / ring1 - 0.827) < 0.01, 'D03 柱顶 ≈0.827 R（1844/2100 铺满 0.26→0.906），实际 ' + (outer / ring1).toFixed(3));
ok(ring0 / ring1 > 0.9 && ring0 / ring1 < 0.92, '环带内径 0.906 倍外径，实际 ' + (ring0 / ring1).toFixed(3));

/* ---- 6. 虚线网格 ---- */
const grid = (svg.match(/stroke-dasharray="3 3"/g) || []).length;
ok(grid === 7, '7 条虚线同心圆（跳过 0），实际 ' + grid);
const noGrid = PGS.render(d, Object.assign({}, PGS.DEFAULT_STYLE, { grid: false }));
ok((noGrid.match(/stroke-dasharray/g) || []).length === 0, '关掉网格后没有虚线');

/* ---- 7. 轴与刻度文字 ---- */
const texts = Array.from(svg.matchAll(/<text[^>]*>([^<]*)<\/text>/g)).map((m) => m[1]);
const axisTxt = texts.slice(0, 8);
ok(axisTxt.join(',') === '0,300,600,900,1,200,1,500,1,800,2,100', '轴刻度文字带千分位：' + axisTxt.join(','));
ok(texts.slice(8, 20).join(',') === 'A03,A02,A01,B01,B02,B03,C01,C02,C03,D01,D02,D03', '12 个类别名在环外');
ok(texts.indexOf('group') >= 0 && texts.indexOf('sample') >= 0, '图例两组标题');
ok(['A', 'B', 'C', 'D'].every((g) => texts.indexOf(g) >= 0), '图例含四个分组');
ok(texts.filter((t) => /^sample\d$/.test(t)).length === 6, '图例含 6 个样本名');

/* ---- 8. 起点角度可改 ---- */
const d2 = PGS.parse(demo.rows);
const svg2 = PGS.render(d2, Object.assign({}, PGS.DEFAULT_STYLE, { startDeg: 0 }));
const first2 = /<path d="M([\d.]+) ([\d.]+)/.exec(svg2);
const first1 = /<path d="M([\d.]+) ([\d.]+)/.exec(svg);
ok(first1 && first2 && (first1[1] !== first2[1] || first1[2] !== first2[2]), '改起点角度后几何真的变了');

/* ---- 9. 分组色带按分组取色 ---- */
ok(svg.indexOf('#05678C') > 0 && svg.indexOf('#8C4A04') > 0 && svg.indexOf('#08298E') > 0
  && svg.indexOf('#00B4AE') > 0, '四个分组色都在');

/* ---- 10. 手填步长 ---- */
const d3 = PGS.parse(demo.rows);
const svg3 = PGS.render(d3, Object.assign({}, PGS.DEFAULT_STYLE, { axisStep: 500 }));
ok(d3.axisMax === 2500 && d3.axisStep === 500, '手填 500 → 轴顶 2500，实际 ' + d3.axisMax);
ok(svg3.length > 0, '手填步长也能出图');

/* ---- 11. 脏数据与兜底 ---- */
const dirty = PGS.parse([['Sample', 'group', 'a', 'b'], ['X', 'g1', 0, 0], ['Y', 'g1', 3, 0], ['', 'g1', 1, 1], ['Z', '', 5, 5]]);
ok(dirty.cats.length === 2 && dirty.skipped === 2, '全 0 行与空类别跳过：' + dirty.cats.length + '/' + dirty.skipped);
ok(dirty.cats[1].group === '未分组', '空分组回落「未分组」');
ok(PGS.parse([]).empty, '空表标记 empty');
ok(PGS.render(PGS.parse([]), PGS.DEFAULT_STYLE).indexOf('没有可画的数据') > 0, '空表出提示');

/* ---- 12. 无表头也能认 ---- */
const noHead = PGS.parse([['A1', 'A', 1, 2, 3], ['B1', 'B', 4, 5, 6]]);
ok(noHead.cats.length === 2 && noHead.samples.length === 3, '无表头按列位置解析');

/* ---- 13. CSV ---- */
const csv = PGS.toCsv(d).split('\n');
ok(csv.length === 13 && csv[0] === '类别,分组,sample1,sample2,sample3,sample4,sample5,sample6', 'CSV 13 行含表头');
ok(csv[1].split(',')[0] === 'A03', 'CSV 第一行数据是 A03');

console.log('polarstack core check: ' + pass + ' 项通过');
