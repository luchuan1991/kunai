/* polar_stacked_bar 内核离线自检：node tests/polastack_core_check.js */
const fs = require('fs');
const path = require('path');

const CORE = path.join(__dirname, '..', 'static', 'tools', 'polastack', 'polastack_core.js');
const win = {};
new Function('window', fs.readFileSync(CORE, 'utf8'))(win);
const P = win.PST;
const demo = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'static', 'tools', 'polastack', 'demo_data.json'), 'utf8'));

let pass = 0, fail = 0;
function ok(cond, msg) {
  if (cond) { pass++; return; }
  fail++;
  console.log('  ✗ ' + msg);
}

const d = P.parse(demo.rows);
const ax = P.axisOf(d, P.DEFAULT_STYLE);
const svg = P.render(d, P.DEFAULT_STYLE);

/* ---- 1. 解析（行是系列、列是类别） ---- */
ok(d.nSeries === 3 && d.series.join(',') === 'A,B,C', '3 个分组 A/B/C，实际 ' + d.series.join(','));
ok(d.nCat === 7 && d.cats[0] === 'Mon' && d.cats[6] === 'Sun', '7 个类别 Mon…Sun');
ok(d.seriesTotal.join(',') === '19,19,18', '分组合计 19/19/18（行的和，不是列的和），实际 ' + d.seriesTotal.join(','));
ok(d.grand === 56, '全体合计 56，实际 ' + d.grand);
ok((d.seriesTotal[0] / d.grand * 100).toFixed(2) === '33.93', 'A 占 33.93%（与截图标注一致）');
ok((d.seriesTotal[2] / d.grand * 100).toFixed(2) === '32.14', 'C 占 32.14%（与截图标注一致）');
ok(d.bars[2].total === 12 && d.bars[2].name === 'Wed', 'Wed 那一列合计 12，实际 ' + d.bars[2].total);
ok(d.maxTotal === 12, '最高一列 12，实际 ' + d.maxTotal);
ok(d.bars[1].segs.map((s) => s.v).join(',') === '2,4,2', 'Tue 的三段 = 2,4,2');

/* ---- 2. 轴 ---- */
ok(ax.axisMax === 12 && ax.step === 2, '轴顶 12 / 步长 2，实际 ' + ax.axisMax + '/' + ax.step);
ok(ax.ticks.join(',') === '0,2,4,6,8,10,12', '七道刻度，实际 ' + ax.ticks.join(','));

/* ---- 3. 柱与段 ---- */
const segs = Array.from(svg.matchAll(/<path d="([^"]+)" fill="(#[0-9A-F]{6})" stroke="#FFFFFF"[^>]*><title>([^<]*)</g));
ok(segs.length === 21, '7 列 × 3 段 = 21 个扇块，实际 ' + segs.length);
const radii = (dd) => Array.from(dd.matchAll(/A([\d.]+) ([\d.]+) 0/g)).map((m) => +m[1]);
const tueA = segs.filter((m) => /^Tue · A：2/.test(m[3]))[0];
ok(!!tueA, 'Tue 的 A 段标注为「Tue · A：2」');
const tueC = segs.filter((m) => /^Tue · C：2/.test(m[3]))[0];
const tueB = segs.filter((m) => /^Tue · B：4/.test(m[3]))[0];
ok(!!tueB && !!tueC, 'Tue 的 B/C 段都在');
const rA = radii(tueA[1]), rB = radii(tueB[1]), rC = radii(tueC[1]);
/* 从圆心起的段只有一条外弧（路径是 M 圆心 L … A … Z），内径按 0 算 */
const rAin = rA.length > 1 ? rA[1] : 0;
ok(Math.abs(rAin - 0) < 0.5, 'A 段从圆心起（内径 ' + rAin.toFixed(1) + '）');
ok(Math.abs(rA[0] - rB[1]) < 0.02, 'B 段接在 A 段外面（' + rA[0].toFixed(1) + ' vs ' + rB[1].toFixed(1) + '）');
ok(Math.abs(rB[0] - rC[1]) < 0.02, 'C 段接在 B 段外面');
/* 半径与数值成比例：Tue 总计 8 → 最外沿 = 8/12 × R */
const frame = Array.from(svg.matchAll(/<circle cx="([\d.]+)" cy="([\d.]+)" r="([\d.]+)" fill="none" stroke="#DCE0E6"/g))
  .map((m) => +m[3]);
const R = Math.max.apply(null, frame);
ok(Math.abs(rC[0] - R * 8 / 12) < 1.5, 'Tue 柱高 = 8/12 外框（' + (R * 8 / 12).toFixed(1) + ' vs ' + rC[0].toFixed(1) + '）');
ok(Math.abs(rC[0] - rB[0] - (2 / 12) * R) < 1.5, 'Tue 的 C 段长度 = 2/12 外框');

/* ---- 4. 外环 ---- */
/* 结尾是全角「）」，正则别写 ASCII 右括号 */
const ringPaths = Array.from(svg.matchAll(/<path d="([^"]+)" fill="(#[0-9A-F]{6})"><title>([A-C])：(\d+)（([\d.]+)%/g));
ok(ringPaths.length === 3, '外环 3 段，实际 ' + ringPaths.length);
ok(ringPaths.map((m) => m[4]).join(',') === '19,19,18', '外环标注 19/19/18，实际 ' + ringPaths.map((m) => m[4]).join(','));
ok(ringPaths.map((m) => m[5]).join(',') === '33.93,33.93,32.14', '外环百分比 33.93/33.93/32.14');
const ringR = radii(ringPaths[0][1]);
ok(ringR[0] / R > 1.25 && ringR[1] / R > 1.15, '外环落在 1.17~1.29R（' + (ringR[1] / R).toFixed(2) + '~' + (ringR[0] / R).toFixed(2) + '）');
/* 三段弧加起来 360° */
const angOf = (x, y, cx, cy) => (Math.atan2(x - cx, -(y - cy)) * 180 / Math.PI + 360) % 360;
const cx = +/<circle cx="([\d.]+)"/.exec(svg)[1];
const cy = +/<circle cx="[\d.]+" cy="([\d.]+)"/.exec(svg)[1];
const arcs = ringPaths.map((m) => {
  const pt = Array.from(m[1].matchAll(/[ML]([\d.-]+) ([\d.-]+)/g)).map((x) => [+x[1], +x[2]]);
  return angOf(pt[0][0], pt[0][1], cx, cy);
});
ok(arcs.length === 3 && Math.abs(arcs[0] - 0) < 1, '外环第一段从 0° 起（实际 ' + arcs[0].toFixed(1) + '°）');
ok(Math.abs(arcs[1] - 122.14) < 1.5, '第二段从 122.14° 起（19/56），实际 ' + arcs[1].toFixed(1));
ok(Math.abs(arcs[2] - 244.29) < 1.5, '第三段从 244.29° 起，实际 ' + arcs[2].toFixed(1));

/* ---- 5. 标签与图例 ---- */
const texts = Array.from(svg.matchAll(/<text([^>]*)>([^<]*)<\/text>/g)).map((m) => ({ a: m[1], t: m[2] }));
const ticks = texts.filter((t) => /paint-order="stroke"/.test(t.a));
ok(ticks.map((t) => t.t).join(',') === '0,2,4,6,8,10,12', '刻度文字 0…12，实际 ' + ticks.map((t) => t.t).join(','));
const catTexts = texts.filter((t) => /^(Mon|Tue|Wed|Thu|Fri|Sat|Sun)$/.test(t.t));
ok(catTexts.length === 7, '7 个星期标签，实际 ' + catTexts.length);
const rl = texts.filter((t) => /\(33\.93%\)|\(32\.14%\)/.test(t.t));
ok(rl.length === 3, '3 条外环标注（A/B/C），实际 ' + rl.length);
ok(rl[0].t === 'A : 19 (33.93%)', '标注格式「A : 19 (33.93%)」，实际 ' + rl[0].t);
const legTexts = texts.filter((t) => /^[ABC]$/.test(t.t));
ok(legTexts.length === 3, '图例 3 项，实际 ' + legTexts.length);

/* ---- 6. 颜色 ---- */
const cols = Array.from(new Set(segs.map((m) => m[2])));
ok(cols.length === 3 && cols.join(',') === '#C23531,#2F4554,#61A0A8',
  '三色 = 深红/藏青/青，实际 ' + cols.join(','));
ok(ringPaths.map((m) => m[2]).join(',') === '#C23531,#2F4554,#61A0A8', '外环与内层同色');

/* ---- 7. 开关 ---- */
const noRing = P.render(d, Object.assign({}, P.DEFAULT_STYLE, { ring: false }));
ok((noRing.match(/<path[^>]*><title>[ABC]：/g) || []).length === 0, '关掉外环后没有外环路径');
ok(noRing.indexOf('33.93%') < 0, '关掉外环后没有百分比标注');
const noRl = P.render(d, Object.assign({}, P.DEFAULT_STYLE, { ringLabel: false }));
ok((noRl.match(/<text[^>]*>A : 19/, 'g') || []).length === 0, '关掉外环标注后不再画那条文字');
ok(noRl.indexOf('33.93%') > 0, '（<title> 里仍带百分比，那是悬浮提示，不是标注）');
const noGrid = P.render(d, Object.assign({}, P.DEFAULT_STYLE, { grid: false }));
ok((noGrid.match(/<circle[^>]*fill="none"/g) || []).length === 1, '关网格后只剩外框');
const noTick = P.render(d, Object.assign({}, P.DEFAULT_STYLE, { showTick: false }));
ok((noTick.match(/paint-order="stroke"/g) || []).length === 0, '关刻度后没有数字');
const noLeg = P.render(d, Object.assign({}, P.DEFAULT_STYLE, { legend: false }));
ok((noLeg.match(/rx="1.5"/g) || []).length === 0, '关图例后没有色块');
const ccw = P.render(d, Object.assign({}, P.DEFAULT_STYLE, { clockwise: false }));
ok(ccw !== svg, '逆时针出图不同');
const wide = P.render(d, Object.assign({}, P.DEFAULT_STYLE, { barWidth: 0.6 }));
ok(wide !== svg, '柱宽 0.6 后出图不同');
const man = P.axisOf(d, Object.assign({}, P.DEFAULT_STYLE, { axisMax: 20, axisStep: 5 }));
ok(man.ticks.join(',') === '0,5,10,15,20', '手填 20/5 → 0,5,10,15,20，实际 ' + man.ticks.join(','));

/* ---- 8. 脏数据 / 无表头 / 空表 / 列数不足 ---- */
const dirty = P.parse([['g', 'x', 'y'], ['A', 1, 2], ['', 3, 4], ['B', 'NA', 'NA'], ['C', -1, 5]]);
ok(dirty.nSeries === 2 && dirty.skipped === 2, '有效 2 行、跳过 2 行，实际 ' + dirty.nSeries + '/' + dirty.skipped);
ok(dirty.bars[0].segs[1].v === 0, '负值按 0');
let t1 = false, t2 = false;
try { P.parse([]); } catch (e) { t1 = true; }
try { P.parse([['a', 1]]); } catch (e) { t2 = true; }
ok(t1, '空表报错');
ok(t2, '只有 2 列时报「至少要 3 列」');

/* ---- 9. CSV / 尺寸 ---- */
const csv = P.toCsv(d).split('\n');
ok(csv.length === 4, 'CSV 4 行，实际 ' + csv.length);
ok(csv[0].indexOf('group,Mon,Tue,Wed,Thu,Fri,Sat,Sun') >= 0, 'CSV 表头');
ok(csv.indexOf('B,2,4,6,1,3,2,1') > 0, 'CSV 里 B 那行对得上');
const small = P.render(d, Object.assign({}, P.DEFAULT_STYLE, { width: 600, height: 500 }));
ok(/width="600" height="500"/.test(small), '画布尺寸生效');

console.log('\n' + pass + '/' + (pass + fail) + ' 通过');
if (fail) process.exit(1);
