/* 李克特图内核离线自检：node tests/likert_core_check.js */
const fs = require('fs');
const path = require('path');
const CORE = path.join(__dirname, '..', 'static', 'tools', 'likert', 'likert_core.js');
const win = {};
new Function('window', fs.readFileSync(CORE, 'utf8'))(win);
const P = win.LKR;
const demo = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'static', 'tools', 'likert', 'demo_data.json'), 'utf8'));

let pass = 0, fail = 0;
function ok(cond, msg) { if (cond) { pass++; return; } fail++; console.log('  ✗ ' + msg); }
const close = (a, b, tol) => Math.abs(a - b) <= (tol == null ? 1e-6 : tol);

/* ---- 1. 解析（原始作答表 → 交叉表） ---- */
const d = P.parse(demo.rows);
ok(d.cols.length === 9, '9 个年份列，实际 ' + d.cols.length);
ok(d.levels.join('') === 'ABCD', '选项按字母排 A/B/C/D');
ok(d.cols[0].name === '2015' && d.cols[0].total === 258, '2015 列 258 人作答');
ok(d.cols[0].counts.A === 108 && d.cols[0].counts.D === 31, '2015 的 A=108、D=31');

/* ---- 2. 左右切分 ---- */
const sp = P.split(d.levels, 2);
ok(sp.left.join('') === 'CD' && sp.right.join('') === 'AB', '4 档取 2：左 C/D、右 A/B');
ok(sp.rightDraw.join('') === 'BA', '右侧由内向外画 B→A（最强的 A 在最外）');
const sp1 = P.split(d.levels, 1);
ok(sp1.left.join('') === 'D' && sp1.right.join('') === 'ABC', '左侧档数=1 时只有 D 在左');

/* ---- 3. 出图 ---- */
const svg = P.render(d, P.DEFAULT_STYLE);
const g = d.geo;
ok(g.leftLevels.join('') === 'CD' && g.rightDraw.join('') === 'BA', 'geo 记录左右分组');
const rects = Array.from(svg.matchAll(/<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)" fill="(#[0-9A-F]{6})" stroke="#FFFFFF"/g));
ok(rects.length > 0, '有段块');
/* 每列的左右宽度之和 = 半宽 */
const firstRow = rects.filter((m) => Math.abs(+m[2] - (+rects[0][2])) < 0.6);
const wl = firstRow.filter((m) => +m[1] < g.x0).reduce((a, m) => a + +m[3], 0);
const wr = firstRow.filter((m) => +m[1] >= g.x0 - 0.01).reduce((a, m) => a + +m[3], 0);
/* 每侧以「半宽 = 100%」为满格，左右都满格时两段加起来正好等于半宽 */
ok(Math.abs(wl + wr - g.half) < 1.5, '2015 这一行左右宽度之和 = 半宽（' + (wl + wr).toFixed(1) + ' vs ' + g.half.toFixed(1) + '）');
ok(wl > 0 && wr > 0, '两侧都有段');

/* 两端合计 = 100 */
const totals = Array.from(svg.matchAll(/>(\d+\.\d\d)%<\/text>/g)).map((m) => +m[1]);
const pairs = [];
for (let i = 0; i + 1 < totals.length; i += 2) pairs.push(totals[i] + totals[i + 1]);
ok(pairs.length >= 9 && pairs.every((x) => Math.abs(x - 100) < 0.05), '每行左右合计 = 100%（' + pairs.length + ' 对）');

/* 颜色：左外最暗、右外最红 */
ok(d.geo.rightDraw[1] === 'A', '右侧最外是 A');

/* ---- 4. 参数 ---- */
ok(P.render(d, { leftCount: 1 }) !== svg, '左侧档数可调');
ok(P.render(d, { showSideTotal: false }).indexOf('63.57%') < 0, '关掉两端合计后不写');
ok(P.render(d, { showPctInside: false }).indexOf('>12.0%<') < 0, '关掉段内百分比后不写');
ok(P.render(d, { titleText: '满意度' }).indexOf('满意度') > 0, '标题写入');
ok(/width="900" height="600"/.test(P.render(d, { width: 900, height: 600 })), '宽高透传');

/* ---- 5. 空值 ---- */
const dirty = P.parse([['Q1', 'Q2'], ['A', 'B'], ['A', ''], ['', 'B'], ['C', 'C']]);
ok(dirty.cols[0].total === 3 && dirty.cols[1].total === 3, '空格不计入分母');
ok(dirty.skipped === 2, '空格计数 2 个（两个列各 1 个）');

/* ---- 6. 报错 ---- */
let m1 = '';
try { P.parse([]); } catch (e) { m1 = e.message; }
ok(/没有数据/.test(m1), '空表报错');
let m2 = '';
try { P.parse([['Q1'], ['']]); } catch (e) { m2 = e.message; }
ok(/没有选项值|没有有效作答/.test(m2), '没有作答时报错');

/* ---- 7. CSV ---- */
const csv = P.toCsv(d, P.DEFAULT_STYLE).split('\n');
ok(csv[0] === 'item,A,B,C,D,n,left_pct,right_pct', 'CSV 表头');
ok(csv.length === 10, '1 表头 + 9 年 = 10 行，实际 ' + csv.length);
ok(/^2015,108,56,63,31,258,36\.4\d,\d+\.\d\d$/.test(csv[1]), '2015 行：A108 B56 C63 D31 n258');

console.log('likert core check: ' + pass + ' 项通过' + (fail ? '，' + fail + ' 项失败' : ''));
if (fail) process.exit(1);
