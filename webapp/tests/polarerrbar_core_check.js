/* 极坐标误差柱状图内核离线自检：node tests/polarerrbar_core_check.js */
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const core = fs.readFileSync(path.join(ROOT, 'static/tools/polarerrbar/polarerrbar_core.js'), 'utf8');
const win = {};
new Function('window', core)(win);
const PEB = win.PEB;
if (!PEB) throw new Error('内核没挂到 window.PEB 上');

let pass = 0;
function ok(cond, msg) {
  if (!cond) { console.error('FAIL ' + msg); process.exitCode = 1; return; }
  pass++;
}

const demo = JSON.parse(fs.readFileSync(path.join(ROOT, 'static/tools/polarerrbar/demo_data.json'), 'utf8'));
const d = PEB.parse(demo.rows);

/* ---- 1. 解析：表头写反也要认对 ---- */
ok(d.cats.join(',') === 'S1,S2,S3,S4,S5,S6,S7,S8,S9,S10', '圆周类别是 S1~S10，实际 ' + d.cats.join(','));
ok(d.series.join(',') === 'A,B,C,D', '分组是 A~D，实际 ' + d.series.join(','));
ok(d.leaves.length === 40, '40 条记录，实际 ' + d.leaves.length);
ok(d.hasSd && d.hasLetter, '识别到 sd 与字母两列');
ok(d.axisMax === 11, '轴顶 11（⌈9.97+0.63⌉），实际 ' + d.axisMax);
ok(d.skipped === 0, '没有跳过');
const first = d.leaves[0];
ok(first.cat === 'S1' && first.ser === 'A' && Math.abs(first.mean - 5.775247742) < 1e-9
  && Math.abs(first.sd - 0.1630274) < 1e-9 && first.letter === 'a', '第一条 S1/A 的均值/sd/字母');

/* ---- 2. 渲染骨架 ---- */
const svg = PEB.render(d, PEB.DEFAULT_STYLE);
ok(svg.indexOf('<svg') === 0 && svg.indexOf('</svg>') > 0, '出完整 svg');
const bars = Array.from(svg.matchAll(/<path d="([^"]+)" fill="(#[0-9A-F]{6})"[^>]*><title>([^<]*)<\/title>/g));
ok(bars.length === 40, '40 根柱，实际 ' + bars.length);

/* ---- 3. 柱子从外圈往里长：半径随均值变小 ---- */
function radii(p) { return Array.from(p.matchAll(/A([\d.]+) [\d.]+ 0/g)).map((x) => +x[1]); }
const getBar = (cat, ser) => bars.find((m) => m[3].indexOf(cat + ' · ' + ser + '：') === 0);
const a1 = getBar('S1', 'A');   /* 5.775 */
const c1 = getBar('S1', 'C');   /* 8.516 */
const d1 = getBar('S1', 'D');   /* 0.787 */
const inner = (m) => Math.min.apply(null, radii(m[1]));
ok(inner(c1) < inner(a1) && inner(a1) < inner(d1), '值越大内沿越靠圆心：C(8.5) < A(5.8) < D(0.8)');
const outer = (m) => Math.max.apply(null, radii(m[1]));
ok(Math.abs(outer(a1) - outer(d1)) < 0.01, '所有柱的外沿都在同一个圆上（r=0 处）');

/* ---- 4. 误差棒：每根柱一对 ±sd 线段 + 两个横帽 ---- */
const errLines = (svg.match(/stroke="#222222" stroke-width="1.6"/g) || []).length;
ok(errLines >= 40 * 3, '误差棒线段数 ≥ 120（每根柱 1 竖 + 2 帽），实际 ' + errLines);

/* ---- 5. 轴刻度：0/2/4/6/8/10/11 ---- */
const texts = Array.from(svg.matchAll(/<text[^>]*>([^<]*)<\/text>/g)).map((m) => m[1]);
const numTxt = texts.filter((t) => /^\d+(\.\d+)?$/.test(t));
ok(numTxt.slice(0, 7).join(',') === '0,2,4,6,8,10,11', '轴刻度 0/2/4/6/8/10/11，实际 ' + numTxt.slice(0, 7).join(','));
ok(d.ticks.join(',') === '0,2,4,6,8,10,11', 'ticks 数组一致');

/* ---- 6. 字母与扇区名 ---- */
ok(texts.filter((t) => /^[a-d]$/.test(t)).length === 40, '40 个显著性字母');
ok(['S1', 'S5', 'S10'].every((t) => texts.indexOf(t) >= 0), '扇区名都在');
ok(texts.indexOf('A') >= 0 && texts.indexOf('D') >= 0, '图例 A~D 在');

/* ---- 7. 四组配色（实测色） ---- */
['#8B1BCF', '#F48F5B', '#6F90F5', '#BC9851'].forEach((c) => {
  ok(svg.indexOf('fill="' + c + '"') > 0, '原图色 ' + c + ' 在');
});

/* ---- 8. 关掉倒置 ---- */
const up = PEB.render(PEB.parse(demo.rows), Object.assign({}, PEB.DEFAULT_STYLE, { invert: false }));
const upA = /<path d="([^"]+)" fill="#8B1BCF"[^>]*><title>S1 · A/.exec(up);
ok(upA && Math.min.apply(null, radii(upA[1])) < 1, '关掉倒置后柱子从圆心起（内沿≈0）');

/* ---- 9. 手填步长 / 关误差棒 / 关字母 ---- */
const d2 = PEB.parse(demo.rows);
const svg2 = PEB.render(d2, Object.assign({}, PEB.DEFAULT_STYLE, { axisStep: 5 }));
ok(d2.ticks.join(',') === '0,5,10,11', '手填步长 5 → 0/5/10/11，实际 ' + d2.ticks.join(','));
const noErr = PEB.render(PEB.parse(demo.rows), Object.assign({}, PEB.DEFAULT_STYLE, { errWidth: 0 }));
ok(noErr.indexOf('stroke="#222222" stroke-width="0"') < 0, '关掉误差棒后不再画');

/* ---- 10. 没有 sd / 字母列也能画 ---- */
const plain = PEB.parse([['type', 'group', 'mean'], ['S1', 'A', 3], ['S1', 'B', 5], ['S2', 'A', 2], ['S2', 'B', 4]]);
ok(!plain.hasSd && !plain.hasLetter && plain.leaves.length === 4, '只给均值也能解析');
ok(PEB.render(plain, PEB.DEFAULT_STYLE).indexOf('<path') > 0, '只给均值也能出图');

/* ---- 11. 表头写反的两种排法都给同样的图 ---- */
const swapped = [['group', 'type', 'mean', 'std', 'sign']];
demo.rows.slice(1).forEach((r) => swapped.push([r[1], r[0], r[2], r[3], r[4]]));
const d3 = PEB.parse(swapped);
ok(d3.cats.join(',') === d.cats.join(',') && d3.series.join(',') === d.series.join(','), '两列对调后仍认成 S×A~D');

/* ---- 12. 脏数据与兜底 ---- */
const dirty = PEB.parse([['type', 'group', 'mean'], ['S1', 'A', 'NA'], ['S2', 'B', 3], ['S3', 'A', 4], ['', 'B', 5]]);
ok(dirty.cats.join(',') === 'S2,S3', '均值无效那条的类别不进图（只剩 S2/S3），实际 ' + dirty.cats.join(','));
ok(dirty.leaves.length === 2 && dirty.skipped === 2, '均值非数值/空类别跳过：' + dirty.leaves.length + '/' + dirty.skipped);
ok(PEB.parse([]).empty, '空表标记 empty');
ok(PEB.render(PEB.parse([]), PEB.DEFAULT_STYLE).indexOf('没有可画的数据') > 0, '空表出提示');

/* ---- 13. CSV ---- */
const csv = PEB.toCsv(d).split('\n');
ok(csv.length === 41 && csv[0] === 'category,series,mean,sd,letter', 'CSV 41 行含表头');

console.log('polarerrbar core check: ' + pass + ' 项通过');
