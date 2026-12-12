/* 玉块图内核自检（离线跑，不需要起服务）
 *   node tests/jadearc_core_check.js
 */
const fs = require('fs');
const path = require('path');

const win = {};
new Function('window', fs.readFileSync(path.join(__dirname, '../static/tools/jadearc/jadearc_core.js'), 'utf8'))(win);
const JAR = win.JAR;

let pass = 0, fail = 0;
function ok(cond, msg) {
  if (cond) { pass++; } else { fail++; console.log('  ✗ ' + msg); }
}

const demo = JSON.parse(fs.readFileSync(path.join(__dirname, '../static/tools/jadearc/demo_data.json'), 'utf8'));
const d = JAR.parse(demo.rows);
const svg = JAR.render(d, JAR.DEFAULT_STYLE);

/* ---------------- 1. 解析 ---------------- */
ok(d.n === 6, '6 条弧，实际 ' + d.n);
ok(d.total === 279, '合计 279，实际 ' + d.total);
ok(d.vmax === 76, '最大值 76，实际 ' + d.vmax);
ok(d.skipped === 0, '没有跳过行，实际 ' + d.skipped);
ok(d.items.map((i) => i.name).join('') === 'ABCDEF', '类别顺序');
ok(Math.abs(d.items[0].pct - 27.24) < 0.01, 'A 占 27.24%，实际 ' + d.items[0].pct.toFixed(2));
ok(Math.abs(d.items[5].pct - 8.24) < 0.01, 'F 占 8.24%，实际 ' + d.items[5].pct.toFixed(2));

/* ---------------- 2. 扫角口径 ---------------- */
const lay = JAR.layout(d, JAR.DEFAULT_STYLE);
const sweep = lay.map((x) => x.sweep);
ok(Math.abs(sweep[0] - 256) < 0.6, 'A 扫 256°（最大值 × 256/76），实际 ' + sweep[0].toFixed(1));
ok(Math.abs(sweep[5] - 77.5) < 1, 'F 扫 77.5°，实际 ' + sweep[5].toFixed(1));
/* 与截图实测 256 / 198.6 / 178.4 / 134.3 / 93 / 76 逐条对齐 */
const measured = [256.0, 198.6, 178.4, 134.3, 93.0, 76.0];
ok(sweep.every((s, i) => Math.abs(s - measured[i]) < 2.5),
  '六条扫角与截图实测逐条对齐，实际 ' + sweep.map((s) => s.toFixed(1)).join('/'));
/* 是「按数值线性」而不是「占合计」：A 若按占比只有 98° */
ok(sweep[0] > 200, 'A 的弧长不是按占比（27.2%×360=98°）');
const share = JAR.layout(d, Object.assign({}, JAR.DEFAULT_STYLE, { sweepMode: 'share' })).map((x) => x.sweep);
ok(Math.abs(share[0] - 98.06) < 0.1, '切成占比口径后 A 是 98.06°，实际 ' + share[0].toFixed(2));
ok(Math.abs(share.reduce((a, b) => a + b, 0) - 360) < 0.01, '占比口径六条合计正好 360°');

/* ---------------- 3. 图形 ---------------- */
const arcs = Array.from(svg.matchAll(/<path d="(M[^"]+)" fill="none" stroke="(#[0-9A-F]{6})" stroke-width="([\d.]+)"[^>]*stroke-linecap="(\w+)"/g));
ok(arcs.length === 6, '6 条弧路径，实际 ' + arcs.length);
ok(arcs.every((m) => m[4] === 'round'), '默认圆头端帽');
ok(arcs.map((m) => m[2]).join(',') === '#E25659,#77B8B4,#58A24D,#F28F27,#EFCA46,#4E7AA9', 'Tableau 10 六色');

function radiusOf(p) { const m = /A([\d.]+) ([\d.]+) 0/.exec(p); return +m[1]; }
const rs = arcs.map((m) => radiusOf(m[1]));
ok(rs[0] > rs[5], '外圈半径大于内圈');
/* 节距一致：相邻环半径差 ≈ 环厚 + 白缝 */
const pitch = rs[0] - rs[1];
ok(Math.abs((rs[1] - rs[2]) - pitch) < 0.5 && Math.abs((rs[4] - rs[5]) - pitch) < 0.5, '六环节距一致，实测 ' + pitch.toFixed(1));
const thick = +arcs[0][3];
ok(Math.abs(thick / pitch - 0.094 / (0.094 + 0.052)) < 0.02, '环厚/节距 = 0.094/0.146，实际 ' + (thick / pitch).toFixed(3));

/* 每条弧都从同一个起点角（12 点）出发 */
function startAng(p) {
  const m = /^M([\d.]+) ([\d.]+)/.exec(p);
  const x = +m[1], y = +m[2];
  return { x: x, y: y };
}
const starts = arcs.map((m) => startAng(m[1]));
const spanX = Math.max.apply(null, starts.map((s) => s.x)) - Math.min.apply(null, starts.map((s) => s.x));
ok(spanX < 1, '六条弧的起点在同一竖线上（12 点），x 极差 ' + spanX.toFixed(2));

/* 起点在上方：y 都比圆心高 */
const holeY = starts[2].y;

/* 端帽补偿：路径本身比「扫角」短一截（圆头各补半个环厚） */
function endAng(p, cx, cy) {
  /* 路径是 M 起点 + A 弧，终点写在 A 的最后两个数里 */
  const m = /A[\d.]+ [\d.]+ 0 \d \d ([\d.]+) ([\d.]+)/.exec(p);
  const q = [+m[1], +m[2]];
  return (Math.atan2(q[0] - cx, -(q[1] - cy)) * 180 / Math.PI + 360) % 360;
}
/* 圆心：起点在 12 点，x 就是圆心 x；圆心 y = 起点 y + 半径 */
const cx = starts[0].x, cy = starts[0].y + rs[0];
const aA = endAng(arcs[0][1], cx, cy);
ok(aA > 245 && aA < 258, '最外弧的路径终点 ≈250°（256° 减掉一个端帽），实际 ' + aA.toFixed(1));

/* ---------------- 4. 标签 ---------------- */
const texts = Array.from(svg.matchAll(/<text[^>]*>([^<]*)<\/text>/g)).map((m) => m[1]);
ok(texts.length === 6, '6 个标签，实际 ' + texts.length);
ok(texts[0] === 'A (n=76,27.2%)', '第一个标签格式，实际 ' + texts[0]);
ok(texts[5] === 'F (n=23,8.2%)', '最后一个标签，实际 ' + texts[5]);
ok(svg.indexOf('text-anchor="end"') > 0, '标签右对齐');
/* 标签颜色跟随环色 */
ok(/fill="#E25659"[^>]*>A \(n=76/.test(svg), 'A 的标签用环色');

const noPct = JAR.render(d, Object.assign({}, JAR.DEFAULT_STYLE, { showPct: false }));
ok(Array.from(noPct.matchAll(/<text[^>]*>([^<]*)<\/text>/g)).map((m) => m[1])[0] === 'A (n=76)', '关掉百分比后的格式');
const noN = JAR.render(d, Object.assign({}, JAR.DEFAULT_STYLE, { showN: false }));
ok(Array.from(noN.matchAll(/<text[^>]*>([^<]*)<\/text>/g)).map((m) => m[1])[0] === 'A (27.2%)', '关掉 n 后的格式');
const nameOnly = JAR.render(d, Object.assign({}, JAR.DEFAULT_STYLE, { showN: false, showPct: false }));
ok(Array.from(nameOnly.matchAll(/<text[^>]*>([^<]*)<\/text>/g)).map((m) => m[1])[0] === 'A', '只留类别名');
const noLabel = JAR.render(d, Object.assign({}, JAR.DEFAULT_STYLE, { labelShow: false }));
ok(noLabel.indexOf('jar-labels') < 0, '关掉标签后没有标签层');

/* ---------------- 5. 开关 ---------------- */
const butt = JAR.render(d, Object.assign({}, JAR.DEFAULT_STYLE, { arcCap: 'butt' }));
ok(Array.from(butt.matchAll(/stroke-linecap="(\w+)"/g)).every((m) => m[1] === 'butt'), '切平头后全部 butt');
const ccw = JAR.render(d, Object.assign({}, JAR.DEFAULT_STYLE, { clockwise: false }));
ok(ccw !== svg, '逆时针出图不同');
const rot = JAR.render(d, Object.assign({}, JAR.DEFAULT_STYLE, { startDeg: 90 }));
const rs2 = Array.from(rot.matchAll(/<path d="M([\d.]+) ([\d.]+)/g)).map((m) => +m[1]);
ok(Math.abs((rs2[0] - starts[0].x) - rs[0]) < 2, '起点转到 90° 后 x 右移一个半径');
const thickBig = JAR.render(d, Object.assign({}, JAR.DEFAULT_STYLE, { ringThick: 0.15 }));
ok(thickBig !== svg, '改环厚出图会变');
const colorsCustom = JAR.render(d, Object.assign({}, JAR.DEFAULT_STYLE, { colors: ['#FF0000', '#00FF00', '#0000FF'] }));
ok(colorsCustom.indexOf('#FF0000') > 0 && colorsCustom.indexOf('#E25659') < 0, '手填配色覆盖默认色');

/* ---------------- 6. 兜底 ---------------- */
const dirty = JAR.parse([['c', 'v'], ['A', 'NA'], ['B', 5], ['', 3], ['C', 2]]);
ok(dirty.n === 2 && dirty.skipped === 2, '脏行跳过 2 条，实际 ' + dirty.n + '/' + dirty.skipped);
const noHead = JAR.parse([['A', 10], ['B', 5]]);
ok(noHead.n === 2, '没有表头时首行当数据');
const withHead = JAR.parse([['class', 'value'], ['A', 10]]);
ok(withHead.n === 1, '第 2 列是文字 → 认成表头');
const empty = JAR.parse([]);
ok(empty.empty === true, '空表标记 empty');
ok(JAR.render(empty, JAR.DEFAULT_STYLE).indexOf('没有可用的行') > 0, '空表出提示');
const zero = JAR.parse([['c', 'v'], ['A', 0], ['B', 0]]);
ok(zero.items[0].pct === 0, '合计为 0 时百分比不炸（NaN）');

/* ---------------- 7. 导出与尺寸 ---------------- */
const csv = JAR.toCsv(d).split('\n');
ok(csv.length === 7 && csv[0] === 'class,value,pct', 'CSV 1 表头 + 6 行，实际 ' + csv.length);
ok(csv[1].indexOf('A,76,27.2401') === 0, 'CSV 第一行，实际 ' + csv[1]);
const big = JAR.render(d, Object.assign({}, JAR.DEFAULT_STYLE, { width: 1000, height: 900 }));
ok(/width="1000" height="900"/.test(big), '画布尺寸可改');
ok(big !== svg, '尺寸变了出图也变');

console.log('\n玉块图自检：' + pass + '/' + (pass + fail) + ' 通过');
process.exit(fail ? 1 : 0);
