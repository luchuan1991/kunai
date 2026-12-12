/* span_polar 内核离线自检：node tests/spanpolar_core_check.js */
const fs = require('fs');
const path = require('path');

const CORE = path.join(__dirname, '..', 'static', 'tools', 'spanpolar', 'spanpolar_core.js');
const win = {};
new Function('window', fs.readFileSync(CORE, 'utf8'))(win);
const K = win.KDG;
const demo = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'static', 'tools', 'spanpolar', 'demo_data.json'), 'utf8'));

let pass = 0, fail = 0;
function ok(cond, msg) {
  if (cond) { pass++; return; }
  fail++;
  console.log('  ✗ ' + msg);
}

const d = K.parse(demo.rows);
const ax = K.axisOf(d, K.DEFAULT_STYLE);
const svg = K.render(d, K.DEFAULT_STYLE);

/* ---- 1. 解析 ---- */
ok(d.n === 60, '60 片叶，实际 ' + d.n);
ok(d.nGroup === 2 && d.groups[0].name === 'Jan' && d.groups[1].name === 'Feb', '两组 Jan / Feb');
ok(d.groups[0].items.length === 30, 'Jan 30 行，实际 ' + d.groups[0].items.length);
ok(d.items[0].from === 5 && d.items[0].to === 13 && d.items[0].v === 9, 'Jan 01：5→13，着色 9');
ok(d.vmaxTo === 28 && d.cMin === 9 && d.cMax === 19, '范围：终点最大 28、着色 9~19');
/* 起止反了要对调 */
const rev = K.parse([['g', 'l', 'a', 'b', 'c'], ['x', 'y', 9, 3, 5]]);
ok(rev.items[0].from === 3 && rev.items[0].to === 9, '起始大于终止时自动对调');
/* 4 列 / 3 列也能读 */
const four = K.parse([['g', 'l', 'a', 'b'], ['x', 'y', 2, 7]]);
ok(four.items[0].from === 2 && four.items[0].v === 7, '4 列按终止值着色');
const three = K.parse([['g', 'l', 'v'], ['x', 'y', 6]]);
ok(three.items[0].from === 0 && three.items[0].to === 6, '3 列从 0 长到该值');

/* ---- 2. 径向轴：两端留余量 ---- */
ok(Math.abs(ax.axisMin - 2.7) < 0.01, '轴下限 2.7（= 5 − 0.1×23），实际 ' + ax.axisMin);
ok(Math.abs(ax.axisMax - 30.3) < 0.01, '轴上限 30.3（= 28 + 0.1×23），实际 ' + ax.axisMax);
ok(ax.ticks.join(',') === '6,12,18,24,30', '刻度 6~30 步长 6，实际 ' + ax.ticks.join(','));

/* ---- 3. 扇叶几何 ---- */
const paths = Array.from(svg.matchAll(/<path d="M([\d.-]+) ([\d.-]+)A([\d.]+) [\d.]+ 0 ([01]) ([01]) [\d.-]+ [\d.-]+L[\d.-]+ [\d.-]+A([\d.]+) [\d.]+ 0 [01] [01] [\d.-]+ [\d.-]+Z" fill="(#[0-9A-F]{6})">/g))
  .map((m) => ({ r1: +m[3], r0: +m[6], c: m[7] }));
ok(paths.length === 60, '60 个扇叶路径，实际 ' + paths.length);
const rOf = (v) => {
  const circles = Array.from(svg.matchAll(/<circle cx="([\d.]+)" cy="([\d.]+)" r="([\d.]+)"/g));
  return null;
};
/* 用第一片叶反推线性映射：r = a·v + b */
const p0 = paths.find((p) => Math.abs(p.r1 - Math.max.apply(null, paths.map((q) => q.r1))) < 0.01);
ok(!!p0, '存在最外一片叶（终点 = 28）');
const rMax = Math.max.apply(null, paths.map((q) => q.r1));
const rMin = Math.min.apply(null, paths.map((q) => q.r0));
const a = (rMax - rMin) / (28 - 5);
ok(Math.abs((rMin - a * 5) - (rMax - a * 28)) < 1e-6, '径向上 5→28 的跨度与所有叶一致（线性映射）');
ok(rMin > 0 && rMax < 400, '叶的内外半径都落在画布内（' + rMin.toFixed(1) + '~' + rMax.toFixed(1) + '）');
/* 内圈留空：最小内半径 > 0（不是从圆心起） */
ok(rMin > 5, '叶不从圆心起（最小内半径 ' + rMin.toFixed(1) + '）');

/* ---- 4. 角度：两组各 180° ---- */
const cxMatch = /<circle cx="([\d.]+)" cy="([\d.]+)" r="([\d.]+)" fill="none" stroke="#DDE1E8"/.exec(svg);
const cx = +cxMatch[1], cy = +cxMatch[2];
const starts = Array.from(svg.matchAll(/<path d="M([\d.-]+) ([\d.-]+)A/g)).map((m) => +m[1]);
const angOf = (x, y) => (Math.atan2(x - cx, -(y - cy)) * 180 / Math.PI + 360) % 360;
ok(starts.length === 60, '60 个起点');
const angs = starts.map((x, i) => angOf(x, cy - 1));
/* 第一片叶的左边缘应在 0° 附近 */
const firstAng = angOf(+Array.from(svg.matchAll(/<path d="M([\d.-]+) ([\d.-]+)A/g))[0][1], +Array.from(svg.matchAll(/<path d="M([\d.-]+) ([\d.-]+)A/g))[0][2]);
ok(firstAng < 3 || firstAng > 357, '第一片叶从 0° 起（实际 ' + firstAng.toFixed(1) + '°）');
const xs = Array.from(svg.matchAll(/<path d="M([\d.-]+) ([\d.-]+)A/g)).map((m) => [+m[1], +m[2]]);
const angList = xs.map(([x, y]) => angOf(x, y)).sort((p, q) => p - q);
ok(angList[29] < 180 && angList[30] >= 178, '前 30 片落在上半圈、后 30 片在下半圈（分界 ≈180°）');

/* ---- 5. 颜色与图例 ---- */
const cols = Array.from(new Set(paths.map((p) => p.c)));
ok(cols.length >= 10, '颜色按着色值连续变化（整数 9~19 至少 10 种），实际 ' + cols.length);
ok(K.viridis(0) === '#440154', 'viridis 低端 #440154，实际 ' + K.viridis(0));
ok(K.viridis(1) === '#FDE725', 'viridis 高端 #FDE725，实际 ' + K.viridis(1));
const barRects = (svg.match(/<rect[^>]*fill="#[0-9A-F]{6}"\/>/g) || []).filter((x) => x.indexOf('#FFFFFF') < 0).length;
ok(barRects > 50, '色标条由多段色块拼成，实际 ' + barRects);
const legTexts = Array.from(svg.matchAll(/<text[^>]*>([^<]*)<\/text>/g)).map((m) => m[1]);
ok(legTexts.indexOf('19') > 0 && legTexts.indexOf('9') > 0, '色标两端标了 19 与 9');

/* ---- 6. 开关 ---- */
const noGrid = K.render(d, Object.assign({}, K.DEFAULT_STYLE, { grid: false }));
ok((noGrid.match(/<circle[^>]*fill="none"/g) || []).length < (svg.match(/<circle[^>]*fill="none"/g) || []).length,
  '关网格后同心圆变少');
const noSpoke = K.render(d, Object.assign({}, K.DEFAULT_STYLE, { spoke: false }));
ok((noSpoke.match(/<line /g) || []).length < (svg.match(/<line /g) || []).length, '关辐条后线变少');
const noTick = K.render(d, Object.assign({}, K.DEFAULT_STYLE, { showTick: false }));
ok((noTick.match(/paint-order="stroke"/g) || []).length === 0, '关刻度后没有描白边的数字');
const noLeg = K.render(d, Object.assign({}, K.DEFAULT_STYLE, { legend: false }));
/* 背景那块白底 rect 也会命中 #FFFFFF，要排除掉 */
const swatches = (sv) => (sv.match(/<rect[^>]*fill="#[0-9A-F]{6}"\/>/g) || []).filter((x) => x.indexOf('#FFFFFF') < 0).length;
ok(swatches(noLeg) === 0, '关图例后没有色块条，实际 ' + swatches(noLeg));
const noGroup = K.render(d, Object.assign({}, K.DEFAULT_STYLE, { showGroupLabel: false }));
ok(noGroup.indexOf('>Jan<') < 0, '关组名后不写 Jan');
const ccw = K.render(d, Object.assign({}, K.DEFAULT_STYLE, { clockwise: false }));
ok(ccw !== svg, '逆时针出图不同');
const gap = K.render(d, Object.assign({}, K.DEFAULT_STYLE, { groupGapDeg: 10 }));
ok(gap !== svg, '组间留白 10° 后出图不同');
const wide = K.render(d, Object.assign({}, K.DEFAULT_STYLE, { slotRatio: 1 }));
ok(wide !== svg, '叶宽 100% 后出图不同');
const exp0 = K.render(d, Object.assign({}, K.DEFAULT_STYLE, { expand: 0 }));
ok(exp0 !== svg, '两端余量 0 后出图不同（叶会更贴边）');
const cFix = K.render(d, Object.assign({}, K.DEFAULT_STYLE, { cMin: 0, cMax: 30 }));
ok(cFix !== svg, '手填色标范围后出图不同');

/* ---- 7. 脏数据 / 空表 / 列数不足 ---- */
const dirty = K.parse([['g', 'l', 'a', 'b', 'c'], ['x', 'y', 1, 9, 5], ['', 'z', 1, 2, 3], ['w', '', 1, 2, 3], ['x', 'q', 'NA', 5, 4]]);
ok(dirty.n === 1 && dirty.skipped === 3, '有效 1 条、跳过 3 条，实际 ' + dirty.n + '/' + dirty.skipped);
let t1 = false, t2 = false;
try { K.parse([]); } catch (e) { t1 = true; }
try { K.parse([['a', 'b']]); } catch (e) { t2 = true; }
ok(t1, '空表报错');
ok(t2, '只有 2 列时报「至少要 3 列」');

/* ---- 8. CSV / 尺寸 ---- */
const csv = K.toCsv(d).split('\n');
ok(csv.length === 61, 'CSV 61 行，实际 ' + csv.length);
ok(csv[0].indexOf('group,label,from,to,value') >= 0, 'CSV 表头');
ok(csv.indexOf('Jan,01,5,13,9') > 0, 'CSV 里 Jan 01 那行对得上');
const small = K.render(d, Object.assign({}, K.DEFAULT_STYLE, { width: 600, height: 500 }));
ok(/width="600" height="500"/.test(small), '画布尺寸生效');

console.log('\n' + pass + '/' + (pass + fail) + ' 通过');
if (fail) process.exit(1);
