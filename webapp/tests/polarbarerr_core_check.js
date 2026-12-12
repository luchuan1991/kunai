/* 极坐标误差柱状图（多组）内核离线自检：node tests/polarbarerr_core_check.js */
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const core = fs.readFileSync(path.join(ROOT, 'static/tools/polarbarerr/polarbarerr_core.js'), 'utf8');
const win = {};
new Function('window', core)(win);
const PRB = win.PRB;
if (!PRB) throw new Error('内核没挂到 window.PRB 上');

let pass = 0;
function ok(cond, msg) {
  if (!cond) { console.error('FAIL ' + msg); process.exitCode = 1; return; }
  pass++;
}

const demo = JSON.parse(fs.readFileSync(path.join(ROOT, 'static/tools/polarbarerr/demo_data.json'), 'utf8'));
const d = PRB.parse(demo.rows);

/* ---- 1. 聚合：同格多行 → 均值 / sd / se ---- */
ok(d.groups.join(',') === 'A,B,C,D', '四组 A~D，实际 ' + d.groups.join(','));
ok(d.leaves.length === 18, '18 个格子（A4+B5+C5+D4），实际 ' + d.leaves.length);
const a1 = d.leaves.find((l) => l.g === 'A' && l.name === 'A1');
ok(a1.n === 5, 'A1 有 5 条重复观测');
ok(Math.abs(a1.mean - 6.54) < 1e-9, 'A1 均值 6.54，实际 ' + a1.mean);
ok(Math.abs(a1.sd - 2.6206869328479527) < 1e-9, 'A1 标准差 2.6207，实际 ' + a1.sd);
ok(Math.abs(a1.se - a1.sd / Math.sqrt(5)) < 1e-12, 'se = sd/√n');
ok(d.axisMax === 25 && d.step === 5, '轴顶 25 / 步长 5，实际 ' + d.axisMax + '/' + d.step);
ok(d.valueName === 'value', '数值列名 value');
ok(d.skipped === 0, '没有跳过');

/* ---- 2. 渲染骨架 ---- */
const svg = PRB.render(d, PRB.DEFAULT_STYLE);
ok(svg.indexOf('<svg') === 0 && svg.indexOf('</svg>') > 0, '出完整 svg');
const bars = Array.from(svg.matchAll(/<path d="([^"]+)" fill="(#[0-9A-F]{6})" stroke="#111111"/g));
ok(bars.length === 18, '18 根柱，实际 ' + bars.length);
/* 每组底纹 + 环带 = 4×2 块 */
ok((svg.match(/stroke="none"\/>/g) || []).length >= 8, '分组底纹与环带都在');

/* ---- 3. 柱长 ∝ 均值 ---- */
function outerR(p) { return Math.max.apply(null, Array.from(p.matchAll(/A([\d.]+) [\d.]+ 0/g)).map((x) => +x[1])); }
const byName = {};
Array.from(svg.matchAll(/<path d="([^"]+)" fill="#[0-9A-F]{6}" stroke="#111111"[^>]*><title>([^<]*)</g))
  .forEach((m) => { byName[m[2].split('：')[0]] = outerR(m[1]); });
const big = d.leaves.slice().sort((a, b) => b.mean - a.mean)[0];
const small = d.leaves.slice().sort((a, b) => a.mean - b.mean)[0];
ok(byName[big.g + ' · ' + big.name] > byName[small.g + ' · ' + small.name], '均值大的柱更长');

/* ---- 4. 误差棒：sd 与 se 长度不同 ---- */
const sdSvg = PRB.render(PRB.parse(demo.rows), Object.assign({}, PRB.DEFAULT_STYLE, { errType: 'sd' }));
const seSvg = PRB.render(PRB.parse(demo.rows), Object.assign({}, PRB.DEFAULT_STYLE, { errType: 'se' }));
ok(sdSvg !== seSvg, '两口径误差棒不一样长');
const lenOf = (s) => (s.match(/stroke="#111111" stroke-width="1.6"/g) || []).length;
ok(lenOf(sdSvg) === lenOf(seSvg), '画出来的线段条数相同（都是 18×3）');

/* ---- 5. 刻度 / 中心文字 / 名称 / 图例 ---- */
const texts = Array.from(svg.matchAll(/<text[^>]*>([^<]*)<\/text>/g)).map((m) => m[1]);
ok(texts.filter((t) => /^\d+$/.test(t)).slice(0, 6).join(',') === '0,5,10,15,20,25', '刻度 0/5/10/15/20/25');
ok(texts.indexOf('value') >= 0, '中心写 value');
ok(['A1', 'A4', 'B5', 'C5', 'D4'].every((t) => texts.indexOf(t) >= 0), '名称标签都在');
ok(['A', 'B', 'C', 'D'].every((t) => texts.indexOf(t) >= 0), '图例含四组');

/* ---- 6. 组色（实测） ---- */
['#3A4892', '#ED0000', '#008B45'].forEach((c) => {
  ok(svg.indexOf('fill="' + c + '"') > 0, '原图色 ' + c + ' 在');
});
ok(PRB.mixWhite('#ED0000', 0.8) === '#FBCCCC', '标准红混白 80% = #FBCCCC（与截图底纹一致）');

/* ---- 7. 开关 ---- */
const noGrid = PRB.render(PRB.parse(demo.rows), Object.assign({}, PRB.DEFAULT_STYLE, { grid: false }));
ok((noGrid.match(/stroke-dasharray/g) || []).length < (svg.match(/stroke-dasharray/g) || []).length, '关掉同心圆后虚线变少');
const noLeg = PRB.render(PRB.parse(demo.rows), Object.assign({}, PRB.DEFAULT_STYLE, { legend: false }));
ok(noLeg.indexOf('stroke="none"/>') > 0 && noLeg.length < svg.length, '关掉图例后 svg 更短');
const step2 = PRB.parse(demo.rows);
const s2 = PRB.render(step2, Object.assign({}, PRB.DEFAULT_STYLE, { tickStep: 10 }));
ok(step2.ticks.join(',') === '0,10,20', '手填步长 10 → 0/10/20，实际 ' + step2.ticks.join(','));

/* ---- 8. 单组单格也能画 ---- */
const one = PRB.parse([['group', 'name', 'value'], ['A', 'A1', 3]]);
ok(one.leaves.length === 1 && one.leaves[0].sd === 0, '单条观测 sd=0');
ok(PRB.render(one, PRB.DEFAULT_STYLE).indexOf('<path') > 0, '单格也能出图');

/* ---- 9. 已聚合数据（每组一行） ---- */
const agg = PRB.parse([['group', 'name', 'value'], ['A', 'A1', 5], ['A', 'A2', 7], ['B', 'B1', 9], ['B', 'B2', 3]]);
ok(agg.leaves.length === 4 && agg.nGroup === 2, '预聚合表按行当均值用');

/* ---- 10. 脏数据与兜底 ---- */
const dirty = PRB.parse([['group', 'name', 'value'], ['A', 'A1', 'NA'], ['A', 'A2', 4], ['', 'B1', 5]]);
ok(dirty.leaves.length === 1 && dirty.skipped === 2, '非数值/空分组跳过：' + dirty.leaves.length + '/' + dirty.skipped);
ok(PRB.parse([]).empty, '空表标记 empty');
ok(PRB.render(PRB.parse([]), PRB.DEFAULT_STYLE).indexOf('没有可画的数据') > 0, '空表出提示');

/* ---- 11. CSV ---- */
const csv = PRB.toCsv(d).split('\n');
ok(csv.length === 19 && csv[0] === 'group,name,n,mean,sd,se,err', 'CSV 19 行含表头，实际 ' + csv.length);

console.log('polarbarerr core check: ' + pass + ' 项通过');
