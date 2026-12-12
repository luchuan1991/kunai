/* 子母环饼图内核离线自检：node tests/pieofpie_core_check.js */
const fs = require('fs');
const path = require('path');

const CORE = path.join(__dirname, '..', 'static', 'tools', 'pieofpie', 'pieofpie_core.js');
const win = {};
new Function('window', fs.readFileSync(CORE, 'utf8'))(win);
const P = win.POF;
const demo = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'static', 'tools', 'pieofpie', 'demo_data.json'), 'utf8'));

let pass = 0, fail = 0;
function ok(cond, msg) {
  if (cond) { pass++; return; }
  fail++;
  console.log('  ✗ ' + msg);
}

const d = P.parse(demo.pie, demo.bar);
const svg = P.render(d, P.DEFAULT_STYLE);

/* ---- 1. 解析：两张表各归各的 ---- */
ok(d.nPie === 4 && d.pie.map((x) => x.name).join(',') === 'A,B,C,D', '饼图 4 组 A/B/C/D');
ok(d.nSub === 5 && d.subs.map((x) => x.name).join(',') === 'A1,A2,A3,A4,A5', '5 个亚组 A1…A5');
ok(d.main.name === 'A' && d.main.value === 40, '首行 A＝40 是要再分组的那一组');
ok(d.others.length === 3 && d.others.map((x) => x.name).join(',') === 'B,C,D', '其余三组是 B/C/D');
ok(d.pieTotal === 100, '数据一合计 100，实际 ' + d.pieTotal);
ok(Math.abs(d.subTotal - 1) < 1e-12, '数据二合计 1，实际 ' + d.subTotal);
ok(d.pie.map((x) => x.pct.toFixed(0)).join('/') === '40/15/20/25', '饼块占比 40/15/20/25');
ok(d.subs.map((x) => x.pct.toFixed(0)).join('/') === '15/25/30/10/20', '亚组占比 15/25/30/10/20（不是截图里的全 0%）');
ok(d.consistent === false && Math.abs(d.ratio - 0.025) < 1e-9, '1 与 40 量纲不同 → 标记不一致，ratio 0.025');

/* ---- 2. 画布与几何 ---- */
ok(/width="820" height="430"/.test(svg), '默认 820×430');
ok(!!d.geo && d.geo.s > 0, '回填了缩放比 s');
const s = d.geo.s, ox = d.geo.ox, cy = d.geo.cy;
const px = (x) => ox + x * s;
const py = (y) => cy - y * s;

/* 首行扇区以 0° 为中心、±72° —— 上下两个端点应当关于横轴对称 */
const wedges = Array.from(svg.matchAll(/<path d="M([\d.]+) ([\d.]+) L([\d.]+) ([\d.]+) A[\d.]+ [\d.]+ 0 (\d) 1 ([\d.]+) ([\d.]+) Z" fill="(#[0-9A-F]{6})"/g));
ok(wedges.length === 4, '4 块饼扇区，实际 ' + wedges.length);
const A = wedges[0];
ok(Math.abs(+A[6] - px(Math.cos(-72 * Math.PI / 180))) < 1.0, 'A 扇区下端点落在 −72°');
ok(Math.abs(+A[7] - py(Math.sin(-72 * Math.PI / 180))) < 1.0, 'A 扇区下端点 y 也对');
ok(Math.abs(+A[3] - px(Math.cos(72 * Math.PI / 180))) < 1.0 && +A[4] < cy, 'A 扇区上端点在 72°（中心上方）');
ok(A[8] === '#D8A566', 'A 用原图棕色 #D8A566，实际 ' + A[8]);
ok(Math.abs(+A[2] - cy) < 0.02, '饼心 y = cy');

/* 其余三块接在 A 的下边界上，且顺时针依次排 */
const chain = wedges.slice(1).map((w) => [+w[3], +w[4]]);
ok(Math.abs(chain[0][0] - px(Math.cos(-72 * Math.PI / 180))) < 1.0, 'B 从 A 的下端点接出去');
ok(chain[0][1] > cy && +wedges[2][7] < cy, 'C 从左下绕到左上（终点越过中线）');
ok(Math.abs(+wedges[3][6] - px(Math.cos(72 * Math.PI / 180))) < 1.0
  && Math.abs(+wedges[3][7] - py(Math.sin(72 * Math.PI / 180))) < 1.0,
  'D 收回到 A 的上端点，正好一圈');

/* 连接带：一条 path，首点是 A 的上端点、末点前是环内弧顶点 */
const bandM = svg.match(/<path d="M([\d.]+) ([\d.]+) L/);
ok(!!bandM, '有连接带 path');
ok(Math.abs(+bandM[1] - px(Math.cos(72 * Math.PI / 180))) < 1.0, '连接带左端接在 A 的上端点');
const bandFill = svg.match(/fill="#E3DDF3"/);
ok(!!bandFill, '连接带用默认淡紫 #E3DDF3');

/* ---- 3. 环状图：5 段，自上而下 ---- */
const rings = Array.from(svg.matchAll(/<path d="M([\d.]+) ([\d.]+) A([\d.]+) ([\d.]+) 0 (\d) 1 ([\d.]+) ([\d.]+) L([\d.]+) ([\d.]+) A([\d.]+) ([\d.]+) 0 (\d) 0 ([\d.]+) ([\d.]+) Z" fill="(#[0-9A-F]{6})"/g));
ok(rings.length === 5, '5 段环，实际 ' + rings.length);
ok(Math.abs(+rings[0][3] - 0.86 * s) < 0.02, '环外径 = 0.86 R');
ok(Math.abs(+rings[0][10] - 0.42 * s) < 0.02, '环内径 = 0.42 R');
const rot = (a) => Math.atan2(cy - (+a[2]), (+a[1]) - px(2.0)) * 180 / Math.PI;
ok(rot(rings[0]) > 95 && rot(rings[0]) <= 106.01, 'A1 从 +106° 起（最上一段），实际 ' + rot(rings[0]).toFixed(1));
ok(rot(rings[4]) < -60, 'A5 在最下（角度 < −60°），实际 ' + rot(rings[4]).toFixed(1));
const spanOf = (i) => Math.abs(rot(rings[i]) - Math.atan2(cy - (+rings[i][9]), (+rings[i][8]) - px(2.0)) * 180 / Math.PI);
ok(spanOf(0) < spanOf(2), 'A1（15%）比 A3（30%）窄');
ok(Math.abs(spanOf(2) / spanOf(0) - 2) < 0.12, 'A3 : A1 段宽 ≈ 30 : 15 = 2');

/* ---- 4. 标签 ---- */
ok(svg.indexOf('A n=40, 40%') > 0, '饼上写「A n=40, 40%」');
ok(svg.indexOf('A1 n=0.15, 15%') > 0, '环上写「A1 n=0.15, 15%」');
ok(svg.indexOf(', 0%<') < 0, '没有截图那个把 0.15 格式化成 0% 的错');
ok((svg.match(/n=0\.15/g) || []).length === 1, '小数原样显示 0.15，不带多余 0');
const none = P.render(d, Object.assign({}, P.DEFAULT_STYLE, { labelMode: 'none' }));
ok(none.indexOf('n=') < 0, 'labelMode=none 时一个标签都不画');
const pieOnly = P.render(d, Object.assign({}, P.DEFAULT_STYLE, { labelMode: 'pie' }));
ok(pieOnly.indexOf('A1 n=') < 0 && pieOnly.indexOf('A n=40') > 0, 'labelMode=pie 只画饼标签');

/* ---- 5. 参数生效 ---- */
const rot30 = P.render(d, { rotate: 30 });
const A30 = rot30.match(/<path d="M[\d.]+ [\d.]+ L([\d.]+) ([\d.]+) A/);
const exp30 = [px(Math.cos(102 * Math.PI / 180)), py(Math.sin(102 * Math.PI / 180))];
ok(Math.abs(+A30[1] - exp30[0]) < 1.0 && Math.abs(+A30[2] - exp30[1]) < 1.0,
  'rotate=30 时首扇区上边界挪到 102°');
const wide = P.render(d, Object.assign({}, P.DEFAULT_STYLE, { width: 1000, height: 300 }));
ok(/width="1000" height="300"/.test(wide), '宽高参数透传');
const tall = P.render(d, Object.assign({}, P.DEFAULT_STYLE, { width: 600, height: 700 }));
ok(tall.indexOf('<svg') === 0, '竖版也能画（自动按高度缩放）');
const span = P.render(d, Object.assign({}, P.DEFAULT_STYLE, { span: 60 }));
ok(span.length > 0, '张开角可调');

/* ---- 6. 换成计数口径：两表量纲一致 ---- */
const cnt = P.parse(
  [['pie_name', 'pie_count'], ['A', 100], ['B', 30], ['C', 20]],
  [['bar_name', 'bar_count'], ['A1', 15], ['A2', 25], ['A3', 30], ['A4', 10], ['A5', 20]]
);
ok(cnt.consistent === true, '数据二 100 与首行 100 量纲一致 → consistent');
ok(cnt.subs.map((x) => x.pct.toFixed(0)).join('/') === '15/25/30/10/20', '计数口径下占比不变');

/* ---- 7. 脏数据与报错 ---- */
const dirty = P.parse(
  [['pie_name', 'pie_count'], ['A', 40], ['B', 'x'], ['', 5], ['C', -3], ['D', 10]],
  [['bar_name', 'bar_count'], ['A1', 0.5], ['', 0.2], ['A2', 0.5]]
);
ok(dirty.nPie === 2 && dirty.skippedPie === 3, '数据一脏行跳过 3 条（x / 空名 / 负值），实际 ' + dirty.skippedPie);
ok(dirty.nSub === 2 && dirty.skippedBar === 1, '数据二脏行跳过 1 条');
let msg1 = '';
try { P.parse([['pie_name', 'pie_count'], ['A', 40]], demo.bar); } catch (e) { msg1 = e.message; }
ok(/至少要有两组/.test(msg1), '单行数据一报错：「' + msg1 + '」');
let msg2 = '';
try { P.parse(demo.pie, [['bar_name'], ['A1', '']]); } catch (e) { msg2 = e.message; }
ok(/数据二没有一行可用/.test(msg2), '空数据二报错：「' + msg2 + '」');

/* ---- 8. CSV ---- */
const csv = P.toCsv(d).split('\n');
ok(csv[0] === 'label,raw_value,percent,layer', 'CSV 表头');
ok(csv.length === 10, 'CSV 1 表头 + 4 饼块 + 5 亚组 = 10 行，实际 ' + csv.length);
ok(csv[1] === 'A,40,40.00,pie', '首行 A,40,40.00,pie');
ok(/^A1,0\.15,15\.00,sub_of_A$/.test(csv[5]), 'A1 行标了 sub_of_A');

console.log('pieofpie core check: ' + pass + ' 项通过' + (fail ? '，' + fail + ' 项失败' : ''));
if (fail) process.exit(1);
