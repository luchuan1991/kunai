/* jade_stack 内核离线自检：node tests/jadestack_core_check.js */
const fs = require('fs');
const path = require('path');

const CORE = path.join(__dirname, '..', 'static', 'tools', 'jadestack', 'jadestack_core.js');
const win = {};
new Function('window', fs.readFileSync(CORE, 'utf8'))(win);
const J = win.JSK;
const demo = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'static', 'tools', 'jadestack', 'demo_data.json'), 'utf8'));

let pass = 0, fail = 0;
function ok(cond, msg) {
  if (cond) { pass++; return; }
  fail++;
  console.log('  ✗ ' + msg);
}

const d = J.parse(demo.rows);
const ax = J.axisOf(d, J.DEFAULT_STYLE);
const svg = J.render(d, J.DEFAULT_STYLE);

/* ---- 1. 解析 ---- */
ok(d.n === 5, '5 个环，实际 ' + d.n);
ok(d.nSeries === 6, '6 个系列，实际 ' + d.nSeries);
ok(d.cols.join(',') === 'A,B,C,D,E,F', '系列名取自表头，实际 ' + d.cols.join(','));
ok(d.maxTotal === 1998, '最大合计 1998（two），实际 ' + d.maxTotal);
ok(d.rings[0].name === 'one' && d.rings[4].name === 'five', '环序按行序：one 在最内、five 在最外');
ok(d.rings[1].segs.map((s) => s.v).join(',') === '446,360,249,175,453,315', 'two 那行六段值对得上');
ok(d.skipped === 0, '示例无脏行');

/* ---- 2. 轴：最长环只占 90% ---- */
ok(ax.axisMax === 2250, '轴顶 2250（1998÷0.9=2220 向上取到 250 的倍数），实际 ' + ax.axisMax);
ok(ax.step === 250, '步长 250，实际 ' + ax.step);
ok(ax.ticks.length === 10, '10 道刻度（0…2,250），实际 ' + ax.ticks.length);
ok(J.niceStep(2220) === 250, 'niceStep(2220) 取 250');
ok(Math.abs(d.maxTotal / ax.axisMax - 0.888) < 0.005, '最长环占满圈 88.8%（原图 90%）');
ok(J.fmtNum(1250, 250) === '1,250', '千分位 1,250，实际 ' + J.fmtNum(1250, 250));

/* ---- 3. 几何：五环铺满 ---- */
const circles = Array.from(svg.matchAll(/<circle cx="([\d.]+)" cy="([\d.]+)" r="([\d.]+)" fill="none"/g))
  .map((m) => ({ cx: +m[1], cy: +m[2], r: +m[3] }));
const dashCircles = circles.filter((c) => /stroke-dasharray/.test(svg.split('r="' + c.r + '"')[1] || ''));
ok(circles.length >= 5, '至少 5 个网格圆（环缝 + 外框），实际 ' + circles.length);
const R = Math.max.apply(null, circles.map((c) => c.r));
const cx = circles[0].cx, cy = circles[0].cy;
const paths = Array.from(svg.matchAll(/<path d="M([\d.-]+) ([\d.-]+)A([\d.]+) [\d.]+ 0 ([01]) ([01]) ([\d.-]+) ([\d.-]+)" fill="none" stroke="(#[0-9A-F]{6})" stroke-width="([\d.]+)"/g))
  .map((m) => ({ r: +m[3], w: +m[9], c: m[8], x1: +m[6], y1: +m[7] }));
ok(paths.length === 30, '5 环 × 6 段 = 30 条弧，实际 ' + paths.length);
const radiiSet = Array.from(new Set(paths.map((p) => Math.round(p.r * 10) / 10))).sort((a, b) => a - b);
ok(radiiSet.length === 5, '五条不同的环半径，实际 ' + radiiSet.length);
const outerMid = radiiSet[4], innerMid = radiiSet[0];
ok(Math.abs(outerMid + paths[0].w / 2 - R) < 3, '最外环的外沿贴住外框（' + (outerMid + paths[0].w / 2).toFixed(1) + ' vs ' + R.toFixed(1) + '）');
ok(Math.abs(innerMid - paths[0].w / 2 - R * 0.02) < 3, '最内环的内沿接近孔边（孔 0.02R）');

/* ---- 4. 角度 = 值 / 轴顶 × 360 ---- */
const angOf = (x, y) => (Math.atan2(x - cx, -(y - cy)) * 180 / Math.PI + 360) % 360;
const two = paths.filter((p) => Math.abs(p.r - radiiSet[3]) < 0.15);   /* two 是第 4 圈（由内数第 4） */
const big = paths.filter((p) => Math.abs(p.r - radiiSet[4]) < 0.15);   /* five 在最外 */
const ends = paths.map((p) => angOf(p.x1, p.y1));
ok(Math.max.apply(null, ends) < 360, '所有弧端都不到 360°（留缺口）');
const outerEnd = Math.max.apply(null, ends);
ok(Math.abs(outerEnd - (1998 / 2250 * 360)) < 2.5, '最长环转到 ' + (1998 / 2250 * 360).toFixed(1) + '°，实际 ' + outerEnd.toFixed(1));
/* 同一列在不同环上的角度不同（因为各环的累计值不同），但每段自身的角度 = 值/轴顶*360 */
const firstSegs = paths.filter((p) => p.c === '#5470C6');
ok(firstSegs.length === 5, '每环都有一段 A（蓝色），共 5 段，实际 ' + firstSegs.length);
const a1 = firstSegs[0];
const span1 = angOf(a1.x1, a1.y1) - 0;   /* 起点在 0° */
ok(Math.abs(span1 - (210 / 2250 * 360)) < 2.0, '最内环 A 段（210）应占 ' + (210 / 2250 * 360).toFixed(1) + '°，实际 ' + span1.toFixed(1));
/* 段间白缝：每段都被 gap 收窄，所以末段角度 < 累计角 */
const lastOfInner = paths.filter((p) => Math.abs(p.r - radiiSet[0]) < 0.15);
ok(lastOfInner.length === 6, '最内环 6 段');
const innerEnds = lastOfInner.map((p) => angOf(p.x1, p.y1)).sort((a, b) => a - b);
ok(innerEnds[5] < 1276 / 2250 * 360, '最内环末段因留缝而略短于累计角（' + innerEnds[5].toFixed(1) + ' < ' + (1276 / 2250 * 360).toFixed(1) + '）');

/* ---- 5. 颜色与标签 ---- */
const got = Array.from(new Set(paths.map((p) => p.c))).sort().join(',');
const want = ['#5470C6', '#91CC75', '#FAC858', '#EE6666', '#73C0DE', '#3BA272'].sort().join(',');
ok(got === want, '六色 = ECharts 默认色板实测值，实际 ' + got);
const texts = Array.from(svg.matchAll(/<text([^>]*)>([^<]*)<\/text>/g)).map((m) => ({ a: m[1], t: m[2] }));
const ticks = texts.filter((t) => /^[\d,]+$/.test(t.t) && /text-anchor="middle"/.test(t.a));
ok(ticks.length === 9, '9 个刻度标签（轴顶那个与 0 重合、默认不标），实际 ' + ticks.length);
ok(ticks[0].t === '0' && ticks[1].t === '250', '刻度从 0 / 250 起');
const names = texts.filter((t) => /text-anchor="end"/.test(t.a));
ok(names.map((n) => n.t).join(',') === 'one,two,three,four,five', '五个环名且右对齐，实际 ' + names.map((n) => n.t).join(','));
const legendTexts = texts.filter((t) => /^[A-F]$/.test(t.t));
ok(legendTexts.length === 6, '图例 6 项，实际 ' + legendTexts.length);

/* ---- 6. 开关 ---- */
const noSpoke = J.render(d, Object.assign({}, J.DEFAULT_STYLE, { gridSpoke: false }));
ok((noSpoke.match(/<line /g) || []).length === 0, '关掉辐条后没有 line');
const noRing = J.render(d, Object.assign({}, J.DEFAULT_STYLE, { gridRing: false }));
const strokeCircles = (sv) => (Array.from(sv.matchAll(/<circle[^>]*fill="none"/g)) || []).length;
ok(strokeCircles(noRing) === 1, '关掉环缝虚线圆后只剩外框那一个，实际 ' + strokeCircles(noRing));
const noFrame = J.render(d, Object.assign({}, J.DEFAULT_STYLE, { frame: false, gridRing: false }));
ok(strokeCircles(noFrame) === 0, '全关后没有网格圆，实际 ' + strokeCircles(noFrame));
const noGap = J.render(d, Object.assign({}, J.DEFAULT_STYLE, { segGapDeg: 0 }));
ok(noGap !== svg, '去缝后出图不同');
const gapBig = J.render(d, Object.assign({}, J.DEFAULT_STYLE, { segGapDeg: 5 }));
ok(gapBig !== svg, '缝 5° 后出图不同');
const noLab = J.render(d, Object.assign({}, J.DEFAULT_STYLE, { showRingLabel: false }));
ok(noLab.indexOf('>one<') < 0, '关掉环名后不写 one');
const axLab = J.render(d, Object.assign({}, J.DEFAULT_STYLE, { labelAxisMax: true }));
ok((axLab.match(/text-anchor="middle"/g) || []).length === (svg.match(/text-anchor="middle"/g) || []).length + 1,
  '打开「标出轴顶刻度」后多一个标签');
const ccw = J.render(d, Object.assign({}, J.DEFAULT_STYLE, { clockwise: false }));
ok(ccw !== svg, '逆时针出图不同');
const full = J.render(d, Object.assign({}, J.DEFAULT_STYLE, { fillRatio: 1, axisMax: 1998 }));
ok(full !== svg, '占满圈 100% 时出图不同（最长环会闭合）');
const wide = J.render(d, Object.assign({}, J.DEFAULT_STYLE, { ringWRatio: 0.9 }));
ok(wide !== svg, '环宽比改 0.9 后出图不同');

/* ---- 7. 脏数据 / 无表头 / 空表 / 列数不足 ---- */
const dirty = J.parse([['Sample', 'A', 'B'], ['s1', 1, 2], ['s2', 'NA', 3], ['', 4, 5], ['s3', -1, -2]]);
ok(dirty.n === 2 && dirty.skipped === 2, '有效 2 环、跳过 2 行，实际 ' + dirty.n + '/' + dirty.skipped);
ok(dirty.rings[1].segs[0].v === 0, '负值按 0');
const noHead = J.parse([['x', 3, 4], ['y', 5, 6]]);
ok(noHead.n === 2 && noHead.cols.join(',') === '系列1,系列2', '无表头也能画，列名 系列1/系列2');
let t1 = false, t2 = false;
try { J.parse([]); } catch (e) { t1 = true; }
try { J.parse([['a', 1]]); } catch (e) { t2 = true; }
ok(t1, '空表报错');
ok(t2, '只有 2 列时报「至少要 3 列」');

/* ---- 8. CSV / 尺寸 ---- */
const csv = J.toCsv(d).split('\n');
ok(csv.length === 6, 'CSV 6 行，实际 ' + csv.length);
ok(csv[0].indexOf('样本,A,B,C,D,E,F') >= 0, 'CSV 表头，实际 ' + csv[0]);
ok(csv.indexOf('four,510,345,283,216,374,231') > 0, 'CSV 里 four 那行对得上');
const small = J.render(d, Object.assign({}, J.DEFAULT_STYLE, { width: 600, height: 500 }));
ok(/width="600" height="500"/.test(small), '画布尺寸生效');

console.log('\n' + pass + '/' + (pass + fail) + ' 通过');
if (fail) process.exit(1);
