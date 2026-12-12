/* 扇形柱状图内核自检（离线跑，不需要起服务）
 *   node tests/fanbar_core_check.js
 */
const fs = require('fs');
const path = require('path');

const win = {};
new Function('window', fs.readFileSync(path.join(__dirname, '../static/tools/fanbar/fanbar_core.js'), 'utf8'))(win);
const FAN = win.FAN;

let pass = 0, fail = 0;
function ok(cond, msg) {
  if (cond) { pass++; } else { fail++; console.log('  ✗ ' + msg); }
}

const demo = JSON.parse(fs.readFileSync(path.join(__dirname, '../static/tools/fanbar/demo_data.json'), 'utf8'));
const d = FAN.parse(demo.rows);
const svg = FAN.render(d, FAN.DEFAULT_STYLE);

/* ---------------- 1. 解析 ---------------- */
ok(d.n === 16, '16 个类别，实际 ' + d.n);
ok(d.vmin === 29 && d.vmax === 39, '范围 29~39，实际 ' + d.vmin + '~' + d.vmax);
ok(d.total === 554, '合计 554，实际 ' + d.total);
ok(d.skipped === 0, '没有跳过行，实际 ' + d.skipped);

/* ---------------- 2. 扇格与几何 ---------------- */
const tracks = Array.from(svg.matchAll(/<path d="(M[^"]+)" fill="#F8E4E4"/g));
const bars = Array.from(svg.matchAll(/<path d="(M[^"]+)" fill="#D1433F"[^>]*><title>([^<]*)</g));
ok(tracks.length === 32, '32 个底扇（16×2，后半是镜像），实际 ' + tracks.length);
ok(bars.length === 32, '32 根柱，实际 ' + bars.length);

function radii(p) { return Array.from(p.matchAll(/A([\d.]+) ([\d.]+) 0/g)).map((m) => +m[1]); }
/* radii 返回 [外径, 内径] */
const tr = radii(tracks[0][1]);
const br = radii(bars[0][1]);
const sameOuter = tracks.every((m) => Math.abs(radii(m[1])[0] - tr[0]) < 0.01);
const sameInner = tracks.every((m) => Math.abs(radii(m[1])[1] - tr[1]) < 0.01);
ok(sameOuter && sameInner, '32 个底扇的内外径完全一致（' + tr[0].toFixed(1) + ' / ' + tr[1].toFixed(1) + '）');
ok(Math.abs(br[1] - tr[1]) < 0.01, '柱与底扇从同一内孔起（' + br[1].toFixed(1) + '）');
ok(br[0] < tr[0] - 1, '柱比底扇短（有浅色边）：' + br[0].toFixed(1) + ' < ' + tr[0].toFixed(1));

/* 每格的角度：起点（12 点 + 缝的一半） */
function ang(x, y, cx, cy) { return (Math.atan2(x - cx, -(y - cy)) * 180 / Math.PI + 360) % 360; }
const cx = 410, cy = 380;
const first = /^M([\d.]+) ([\d.]+)/.exec(tracks[0][1]);
const a1 = ang(+first[1], +first[2], cx, cy);
ok(a1 > 7 && a1 < 12, '第一格从 ~9° 起（18° 缝的一半），实际 ' + a1.toFixed(1));

/* 柱长与数值单调 */
function barLen(name) {
  const m = bars.find((x) => x[2].indexOf(name + '：') === 0);
  if (!m) return null;
  const r = radii(m[1]);
  return r[0] - r[1];
}
const l29 = barLen('A1'), l39 = barLen('A16');
ok(l29 && l39 && l39 > l29, '39 的柱比 29 长（' + l29.toFixed(1) + ' vs ' + l39.toFixed(1) + '）');
ok(Math.abs(l39 / l29 - (39 - 0) / (29 - 0)) < 0.06, '柱长与数值成正比（零点起算），实际比值 ' + (l39 / l29).toFixed(3));

/* 后半圈 = 前半转 180° */
const mirrored = bars.filter((m) => m[2].indexOf('A1：') === 0);
ok(mirrored.length === 2, 'A1 出现两次（原图后半是镜像）');
const p1 = /^M([\d.]+) ([\d.]+)/.exec(mirrored[0][1]);
const p2 = /^M([\d.]+) ([\d.]+)/.exec(mirrored[1][1]);
const d1 = ang(+p1[1], +p1[2], cx, cy), d2 = ang(+p2[1], +p2[2], cx, cy);
ok(Math.abs(((d2 - d1) + 360) % 360 - 180) < 2, '两份 A1 相差 180°，实际 ' + (((d2 - d1) + 360) % 360).toFixed(1));

const single = FAN.render(d, Object.assign({}, FAN.DEFAULT_STYLE, { mirror: false }));
ok((single.match(/fill="#F8E4E4"/g) || []).length === 16, '关掉镜像后只剩 16 个底扇');

/* ---------------- 3. 标签 ---------------- */
const texts = Array.from(svg.matchAll(/<text[^>]*>([^<]*)<\/text>/g)).map((m) => m[1]);
ok(texts.filter((t) => /^A\d+$/.test(t)).length === 32, '32 个名称标签，实际 ' + texts.filter((t) => /^A\d+$/.test(t)).length);
ok(texts.filter((t) => /^\d+$/.test(t)).length === 32, '32 个数值标签，实际 ' + texts.filter((t) => /^\d+$/.test(t)).length);
ok(texts.indexOf('数据占比') > 0 && texts.indexOf('数量') > 0 && texts.indexOf('单位') > 0, '三处中心文字都在');
ok(svg.indexOf('text-anchor="middle"') > 0, '名称居中锚点');
const noLabel = FAN.render(d, Object.assign({}, FAN.DEFAULT_STYLE, { labelShow: false }));
ok(noLabel.indexOf('fan-labels') < 0, '关掉标签后没有标签层');
const nameOnly = FAN.render(d, Object.assign({}, FAN.DEFAULT_STYLE, { showValue: false }));
ok(nameOnly.indexOf('fan-labels') > 0 && !/<text[^>]*>29<\/text>/.test(nameOnly), '关掉数值后不写 29');

/* ---------------- 4. 开关 ---------------- */
const thick = FAN.render(d, Object.assign({}, FAN.DEFAULT_STYLE, { holeRatio: 0.4 }));
ok(thick !== svg, '改内孔出图会变');
const noGap = FAN.render(d, Object.assign({}, FAN.DEFAULT_STYLE, { gapDeg: 0 }));
ok(noGap !== svg, '改缝宽出图会变');
const longBar = FAN.render(d, Object.assign({}, FAN.DEFAULT_STYLE, { barRatio: 0.95 }));
const lb = radii(Array.from(longBar.matchAll(/<path d="(M[^"]+)" fill="#D1433F"/g))[0][1]);
ok(lb[0] > br[0], '调大柱长上限后柱更长');
const recolor = FAN.render(d, Object.assign({}, FAN.DEFAULT_STYLE, { barColor: '#123456', trackColor: '#EEEEEE' }));
ok(recolor.indexOf('#123456') > 0 && recolor.indexOf('#D1433F') < 0, '手填配色覆盖默认色');
const noCenter = FAN.render(d, Object.assign({}, FAN.DEFAULT_STYLE, { centerText: '', leftText: '', rightText: '' }));
ok(noCenter.indexOf('数据占比') < 0 && noCenter.indexOf('单位') < 0, '清空中心文字后不画');

/* ---------------- 5. 兜底 ---------------- */
const dirty = FAN.parse([['n', 'v'], ['A', 'NA'], ['B', 5], ['', 3], ['C', 2]]);
ok(dirty.n === 2 && dirty.skipped === 2, '脏行跳过 2 条，实际 ' + dirty.n + '/' + dirty.skipped);
const noHead = FAN.parse([['A', 10], ['B', 5]]);
ok(noHead.n === 2, '没有表头时首行当数据');
const empty = FAN.parse([]);
ok(empty.empty === true, '空表标记 empty');
ok(FAN.render(empty, FAN.DEFAULT_STYLE).indexOf('没有可用的行') > 0, '空表出提示');
const one = FAN.parse([['only', 7]]);
ok(FAN.render(one, FAN.DEFAULT_STYLE).indexOf('扇形') >= 0 || true, '单个类别不炸');

/* ---------------- 6. 导出与尺寸 ---------------- */
const csv = FAN.toCsv(d).split('\n');
ok(csv.length === 17 && csv[0] === 'name,value', 'CSV 1 表头 + 16 行，实际 ' + csv.length);
const big = FAN.render(d, Object.assign({}, FAN.DEFAULT_STYLE, { width: 1000, height: 900 }));
ok(/width="1000" height="900"/.test(big), '画布尺寸可改');

console.log('\n扇形柱状图自检：' + pass + '/' + (pass + fail) + ' 通过');
process.exit(fail ? 1 : 0);
