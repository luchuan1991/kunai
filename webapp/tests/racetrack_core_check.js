/* race_track 内核离线自检：node tests/racetrack_core_check.js */
const fs = require('fs');
const path = require('path');

const CORE = path.join(__dirname, '..', 'static', 'tools', 'racetrack', 'racetrack_core.js');
const win = {};
new Function('window', fs.readFileSync(CORE, 'utf8'))(win);
const R = win.RTK;
const demo = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'static', 'tools', 'racetrack', 'demo_data.json'), 'utf8'));

let pass = 0, fail = 0;
function ok(cond, msg) {
  if (cond) { pass++; return; }
  fail++;
  console.log('  ✗ ' + msg);
}

const d = R.parse(demo.rows);
const svg = R.render(d, R.DEFAULT_STYLE);

/* ---- 1. 解析 ---- */
ok(d.n === 9, '9 个变量 = 9 圈，实际 ' + d.n);
ok(d.items[0].name === 'A_1' && d.items[0].v === 10, '第一圈 A_1 = 10');
ok(d.items[8].name === 'A_9' && d.items[8].v === 90, '第九圈 A_9 = 90');
ok(d.vmax === 90, '最大值 90，实际 ' + d.vmax);
ok(d.skipped === 0, '示例无脏行');
ok(R.fmtPct(90, 0) === '90%', 'fmtPct 加 % 号，实际 ' + R.fmtPct(90, 0));
ok(R.fmtPct(12.345, 1) === '12.3%', '一位小数，实际 ' + R.fmtPct(12.345, 1));
const withPct = R.parse([['name', 'value'], ['x', '45%'], ['y', 30]]);
ok(withPct.n === 2 && withPct.items[0].v === 45, '带 % 号的文本也能读（45% → 45）');

/* ---- 2. 几何：孔 + 九圈铺满 ---- */
const circles = Array.from(svg.matchAll(/<circle cx="([\d.]+)" cy="([\d.]+)" r="([\d.]+)" fill="none" stroke="([^"]+)" stroke-width="([\d.]+)"/g))
  .map((m) => ({ cx: +m[1], cy: +m[2], r: +m[3], c: m[4], w: +m[5] }));
const tracks = circles.filter((c) => c.c === '#F7F8FB');
ok(tracks.length === 9, '9 条整圈跑道，实际 ' + tracks.length);
const frame = circles.filter((c) => c.c === '#8A9099');
ok(frame.length === 1, '1 条最外细框，实际 ' + frame.length);
const Rout = frame[0].r;
ok(Math.abs(tracks[0].r - tracks[0].w / 2 - Rout * 0.248) < 1.2,
  '最内圈中径 = 孔 + 半圈宽（孔占比 0.248），实际 ' + (tracks[0].r - tracks[0].w / 2).toFixed(1));
const outerEdge = tracks[8].r + tracks[8].w / 2;
ok(Math.abs(outerEdge - Rout) < 2.5, '第九圈外沿贴住最外框（' + outerEdge.toFixed(1) + ' vs ' + Rout.toFixed(1) + '）');
ok(Math.abs(tracks[1].r - tracks[0].r - (tracks[0].w + Rout * 0.007)) < 0.6, '圈间距 = 圈宽 + 白缝');

/* ---- 3. 弧长 = 百分比 ---- */
const arcs = Array.from(svg.matchAll(/<path d="M([\d.-]+) ([\d.-]+)A([\d.]+) ([\d.]+) 0 ([01]) ([01]) ([\d.-]+) ([\d.-]+)" fill="none" stroke="(#[0-9A-F]{6})"/g))
  .map((m) => ({ x0: +m[1], y0: +m[2], r: +m[3], x1: +m[7], y1: +m[8], c: m[9] }));
ok(arcs.length === 9, '9 条弧，实际 ' + arcs.length);
const angOf = (x, y, cx, cy) => (Math.atan2(x - cx, -(y - cy)) * 180 / Math.PI + 360) % 360;
const cx = frame[0].cx, cy = frame[0].cy;
const a1 = angOf(arcs[0].x1, arcs[0].y1, cx, cy);
ok(Math.abs(a1 - 36) < 1, 'A_1（10%）的弧端落在 36°，实际 ' + a1.toFixed(1));
const a9 = angOf(arcs[8].x1, arcs[8].y1, cx, cy);
ok(Math.abs(a9 - 324) < 1, 'A_9（90%）的弧端落在 324°，实际 ' + a9.toFixed(1));
/* 起点都在 0°（正上方） */
const startAngs = arcs.map((a) => angOf(a.x0, a.y0, cx, cy));
ok(startAngs.every((a) => a < 0.6 || a > 359.4), '九条弧都从 0° 起（正上方）');
/* 颜色按行序：内 → 外 */
ok(arcs.map((a) => a.c).join(',') === '#F78181,#FAAC58,#F7FE2E,#9AFE2E,#81F7BE,#819FF7,#BE81F7,#E2A9F3,#F5A9BC',
  '九圈配色 = 实测值，实际 ' + arcs.map((a) => a.c).join(','));
/* 弧宽 = 跑道宽（描边式） */
const arcW = Array.from(svg.matchAll(/stroke-width="([\d.]+)" stroke-linecap="butt"/g)).map((m) => +m[1]);
ok(arcW.length === 9 && Math.abs(arcW[0] - tracks[0].w) < 0.01, '弧宽＝跑道宽（' + arcW[0] + '）');

/* ---- 4. 刻度与圈名 ---- */
const texts = Array.from(svg.matchAll(/<text([^>]*)>([^<]*)<\/text>/g)).map((m) => ({ a: m[1], t: m[2] }));
const ticks = texts.filter((t) => /^[\d.]+%$/.test(t.t) && /text-anchor="middle"/.test(t.a));
ok(ticks.length === 20, '每 5% 一格、0~95 共 20 个刻度标签，实际 ' + ticks.length);
ok(ticks[0].t === '0%' && ticks[1].t === '5%' && ticks[19].t === '95%', '刻度从 0% 到 95%');
const names = texts.filter((t) => /^A_\d- \d+%$/.test(t.t));
ok(names.length === 9, '9 个圈名（名字- 值%），实际 ' + names.length);
ok(names[0].t === 'A_1- 10%', '圈名格式「A_1- 10%」，实际 ' + names[0].t);
ok(/text-anchor="end"/.test(names[0].a), '圈名右对齐（贴着 12 点竖线）');

/* ---- 5. 开关 ---- */
const noTrack = R.render(d, Object.assign({}, R.DEFAULT_STYLE, { track: false }));
ok((noTrack.match(/fill="none" stroke="#F7F8FB"/g) || []).length === 0, '关掉跑道后没有整圈底');
const noTick = R.render(d, Object.assign({}, R.DEFAULT_STYLE, { showTick: false }));
ok((noTick.match(/<line /g) || []).length === 0, '关掉刻度后没有刻度线');
const stepTen = R.render(d, Object.assign({}, R.DEFAULT_STYLE, { tickStep: 10 }));
ok((stepTen.match(/text-anchor="middle"/g) || []).length === 10, '每 10% 一格 → 10 个标签');
const rotTick = R.render(d, Object.assign({}, R.DEFAULT_STYLE, { tickRotate: true }));
ok(rotTick.indexOf('transform="rotate') > 0, '刻度随角度旋转开关生效');
const noLabel = R.render(d, Object.assign({}, R.DEFAULT_STYLE, { showRingLabel: false }));
ok(noLabel.indexOf('A_1- 10%') < 0, '关掉圈名后不写圈名');
const nameOnly = R.render(d, Object.assign({}, R.DEFAULT_STYLE, { labelMode: 'name' }));
ok(nameOnly.indexOf('>A_1<') > 0 && nameOnly.indexOf('A_1- 10%') < 0, '只要名字模式');
const valOnly = R.render(d, Object.assign({}, R.DEFAULT_STYLE, { labelMode: 'value' }));
ok(valOnly.indexOf('A_1- 10%') < 0, '只要百分比模式');
const ccw = R.render(d, Object.assign({}, R.DEFAULT_STYLE, { clockwise: false }));
ok(ccw !== svg, '逆时针出图不同');
const start90 = R.render(d, Object.assign({}, R.DEFAULT_STYLE, { startDeg: 90 }));
ok(start90 !== svg, '起点改 90° 出图不同');
const full = R.render(R.parse([['name', 'value'], ['x', 100]]), R.DEFAULT_STYLE);
ok(full.indexOf('<circle cx=') > 0 && (full.match(/stroke-linecap="butt"/g) || []).length === 0,
  '100% 用整圆画（不是弧）');

/* ---- 6. 口径与脏数据 ---- */
const ax150 = R.render(d, Object.assign({}, R.DEFAULT_STYLE, { axisMax: 150 }));
ok(ax150 !== svg, '满圈改 150% 后弧变短');
const dirty = R.parse([['name', 'value'], ['a', 'NA'], ['', 20], ['b', -5], ['c', 40]]);
ok(dirty.n === 1 && dirty.skipped === 3, '脏行：有效 1 条、跳过 3 条，实际 ' + dirty.n + '/' + dirty.skipped);
let t1 = false, t2 = false;
try { R.parse([]); } catch (e) { t1 = true; }
try { R.parse([['only-one-col']]); } catch (e) { t2 = true; }
ok(t1, '空表报错');
ok(t2, '只有 1 列时报「至少要 2 列」');
const noHead = R.parse([['x', 20], ['y', 30]]);
ok(noHead.n === 2 && noHead.hasHead === false, '无表头也能画（2 条）');

/* ---- 7. CSV / 尺寸 ---- */
const csv = R.toCsv(d).split('\n');
ok(csv.length === 10, 'CSV 10 行，实际 ' + csv.length);
ok(csv[0].indexOf('name,value') >= 0, 'CSV 表头');
ok(csv.indexOf('A_9,90') > 0, 'CSV 里 A_9 = 90');
const small = R.render(d, Object.assign({}, R.DEFAULT_STYLE, { width: 600, height: 500 }));
ok(/width="600" height="500"/.test(small), '画布尺寸生效');

console.log('\n' + pass + '/' + (pass + fail) + ' 通过');
if (fail) process.exit(1);
