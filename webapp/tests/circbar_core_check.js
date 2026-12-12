/* 环形柱状图内核离线自检：node tests/circbar_core_check.js */
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const core = fs.readFileSync(path.join(ROOT, 'static/tools/circbar/circbar_core.js'), 'utf8');
const win = {};
new Function('window', core)(win);
const CBA = win.CBA;
if (!CBA) throw new Error('内核没挂到 window.CBA 上');

let pass = 0;
function ok(cond, msg) {
  if (!cond) { console.error('FAIL ' + msg); process.exitCode = 1; return; }
  pass++;
}

const demo = JSON.parse(fs.readFileSync(path.join(ROOT, 'static/tools/circbar/demo_data.json'), 'utf8'));
const d = CBA.parse(demo.rows);

/* ---- 1. 解析 ---- */
ok(d.cats.length === 7, '7 个类别，实际 ' + d.cats.length);
ok(d.names.join(',') === 'Mon,Tue,Wed,Thu,Fri,Sat,Sun', '类别顺序：' + d.names.join(','));
ok(d.vmax === 5 && d.vmin === 1, '值域 1~5，实际 ' + d.vmin + '~' + d.vmax);
ok(d.skipped === 0, '没有跳过');
ok(!d.hasColor, '示例没有 color 列');

/* ---- 2. 轴：0~5 步长 1（与截图刻度一致） ---- */
const ax = CBA.axisOf(d, CBA.DEFAULT_STYLE);
ok(ax.axisMax === 5, '轴顶 5，实际 ' + ax.axisMax);
ok(ax.step === 1, '步长 1，实际 ' + ax.step);
ok(ax.ticks.join(',') === '0,1,2,3,4,5', '刻度：' + ax.ticks.join(','));

/* ---- 3. 渲染骨架 ---- */
const svg = CBA.render(d, CBA.DEFAULT_STYLE);
ok(svg.indexOf('<svg') === 0 && svg.indexOf('</svg>') > 0, '出完整 svg');
const bars = Array.from(svg.matchAll(/<path d="([^"]+)" fill="(#[0-9A-F]{6})" stroke="#FFFFFF"[^>]*><title>([^<]*)<\/title>/g));
ok(bars.length === 7, '7 根柱，实际 ' + bars.length);

/* ---- 4. 柱长 = 值 / 轴顶 × R ---- */
const R = /<circle cx="[\d.]+" cy="[\d.]+" r="([\d.]+)" fill="none" stroke="#D5DAE4"/g;
const circles = Array.from(svg.matchAll(/<circle cx="[\d.]+" cy="[\d.]+" r="([\d.]+)" fill="none" stroke="#D5DAE4"/g))
  .map((m) => +m[1]);
const Rout = Math.max.apply(null, circles);
ok(circles.length === 6, '5 个同心圈 + 1 个外框，实际 ' + circles.length);
function outerR(p) {
  const r = Array.from(p.matchAll(/A([\d.]+) [\d.]+ 0/g)).map((x) => +x[1]);
  return Math.max.apply(null, r);
}
const sat = bars.find((m) => /^Sat/.test(m[3]));
const mon = bars.find((m) => /^Mon/.test(m[3]));
ok(Math.abs(outerR(sat[1]) / Rout - 1) < 0.005, 'Sat=5 顶到外圈，实际 ' + (outerR(sat[1]) / Rout).toFixed(3));
ok(Math.abs(outerR(mon[1]) / Rout - 0.2) < 0.005, 'Mon=1 到 1/5 处，实际 ' + (outerR(mon[1]) / Rout).toFixed(3));

/* ---- 5. 颜色：5 → 最深，1 → 最浅 ---- */
ok(sat[2] === '#E8554A', 'Sat 最深色 #E8554A，实际 ' + sat[2]);
ok(mon[2] === '#FBD2BC', 'Mon 最浅色 #FBD2BC，实际 ' + mon[2]);
ok(CBA.rampAt(CBA.RAMP, 0) === '#FBD2BC' && CBA.rampAt(CBA.RAMP, 1) === '#E8554A', '色带两端');

/* ---- 6. 压在柱上的白圈线：Sat(5) 有 4 段（1,2,3,4），Mon(1) 没有 ---- */
/* 白弧总数 = Σ 每根柱跨过的圈数：Sat5→4, Thu4→3, Wed3→2, Fri3→2, Tue2→1, Mon1→0, Sun1→0 = 12 */
const whiteArcs = (svg.match(/<path d="[^"]+" fill="#FFFFFF" stroke="none"\/>/g) || []).length;
ok(whiteArcs === 12, '压在柱上的白弧共 12 段，实际 ' + whiteArcs);

/* ---- 7. 文字 ---- */
const texts = Array.from(svg.matchAll(/<text[^>]*>([^<]*)<\/text>/g)).map((m) => m[1]);
ok(texts.slice(0, 6).join(',') === '0,1,2,3,4,5', '轴刻度文字：' + texts.slice(0, 6).join(','));
ok(['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].every((t) => texts.indexOf(t) >= 0), '七个类别名都在');
ok(texts.indexOf('legend') >= 0, '色标标题');
ok(texts.indexOf('5.00') >= 0 && texts.indexOf('1.00') >= 0 && texts.indexOf('3.00') >= 0, '色标三个刻度');
ok(/<linearGradient id="cba_grad"/.test(svg), '渐变定义在');

/* ---- 8. 同名多行 → 同格里并排（用用户那份 3 组 × 10 名） ---- */
const rows2 = [['name', 'col_high', 'color', 'group']];
['A', 'B', 'C'].forEach((g, gi) => {
  ['A', 'B', 'C', 'D', 'E'].forEach((nm, i) => rows2.push([nm, (i + 1) * 3 + gi, 0.1 * (i + 1), g]));
});
const d2 = CBA.parse(rows2);
ok(d2.cats.length === 5, '5 个类别（同名的并成一格），实际 ' + d2.cats.length);
ok(d2.cats[0].rows.length === 3, '第一格里有 3 根柱');
ok(d2.hasColor && Math.abs(d2.cmin - 0.1) < 1e-9 && Math.abs(d2.cmax - 0.5) < 1e-9, '色标取 color 列 0.1~0.5');
const svg2 = CBA.render(d2, CBA.DEFAULT_STYLE);
ok((svg2.match(/stroke="#FFFFFF"[^>]*><title>/g) || []).length === 15, '15 根柱都画了');

/* ---- 9. 按数值上色 vs 按 color 列 ---- */
const byVal = CBA.render(CBA.parse(rows2), Object.assign({}, CBA.DEFAULT_STYLE, { colorBy: 'value' }));
const byCol = CBA.render(CBA.parse(rows2), CBA.DEFAULT_STYLE);
ok(byVal !== byCol, '两种上色依据结果不同');

/* ---- 10. 关掉圈线 / 色标 ---- */
const noGrid = CBA.render(CBA.parse(demo.rows), Object.assign({}, CBA.DEFAULT_STYLE, { grid: false }));
/* 圈线关掉后只剩外框那一圈（引线也用同一个色，所以按 <circle> 数） */
ok((noGrid.match(/<circle[^>]*stroke="#D5DAE4"/g) || []).length === 1, '关掉圈线后只剩外框');
const noLeg = CBA.render(CBA.parse(demo.rows), Object.assign({}, CBA.DEFAULT_STYLE, { legend: false }));
ok(noLeg.indexOf('linearGradient') < 0, '关掉色标后没有渐变');

/* ---- 11. 中心孔 ---- */
const hole = CBA.render(CBA.parse(demo.rows), Object.assign({}, CBA.DEFAULT_STYLE, { innerR: 0.3 }));
ok(hole.indexOf('A') > 0, '开孔也能出图');

/* ---- 12. 脏数据与兜底 ---- */
const dirty = CBA.parse([['name', 'value'], ['A', 3], ['', 5], ['B', 'x'], ['C', 0]]);
ok(dirty.cats.length === 2 && dirty.skipped === 2, '空名/非数值跳过：' + dirty.cats.length + '/' + dirty.skipped);
ok(CBA.parse([]).empty, '空表标记 empty');
ok(CBA.render(CBA.parse([]), CBA.DEFAULT_STYLE).indexOf('没有可画的数据') > 0, '空表出提示');

/* ---- 13. 无表头 ---- */
const noHead = CBA.parse([['A', 3], ['B', 5]]);
ok(noHead.cats.length === 2 && noHead.vmax === 5, '无表头按列位置解析');

/* ---- 14. CSV ---- */
const csv = CBA.toCsv(d).split('\n');
ok(csv.length === 8 && csv[0] === 'name,value,color,group', 'CSV 8 行含表头，实际 ' + csv.length);

console.log('circbar core check: ' + pass + ' 项通过');
