/* polar_group_bar 内核离线自检：node tests/polargroupbar_core_check.js */
const fs = require('fs');
const path = require('path');

const CORE = path.join(__dirname, '..', 'static', 'tools', 'polargroupbar', 'polargroupbar_core.js');
const win = {};
new Function('window', fs.readFileSync(CORE, 'utf8'))(win);
const P = win.PCG;
const demo = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'static', 'tools', 'polargroupbar', 'demo_data.json'), 'utf8'));

let pass = 0, fail = 0;
function ok(cond, msg) {
  if (cond) { pass++; return; }
  fail++;
  console.log('  ✗ ' + msg);
}

const d = P.parse(demo.rows);
const ax = P.axisOf(d, P.DEFAULT_STYLE);
const svg = P.render(d, P.DEFAULT_STYLE);

/* ---- 1. 解析 ---- */
ok(d.nGroup === 4, '4 个分组，实际 ' + d.nGroup);
ok(d.nItem === 24, '24 格，实际 ' + d.nItem);
ok(d.groups.map((g) => g.name).join(',') === 'A,B,C,D', '组序按首现 A,B,C,D，实际 ' + d.groups.map((g) => g.name).join(','));
ok(d.groups.every((g) => g.items.length === 6), '每组 6 项');
ok(d.vmax === 10.05, '最大值 10.05（A2），实际 ' + d.vmax);
ok(d.groups[2].items[2].name === 'C3' && d.groups[2].items[2].v === 8.57, 'C3 = 8.57（不是 3.57）');

/* ---- 2. 轴 ---- */
ok(ax.step === 2, '步长 2，实际 ' + ax.step);
ok(ax.axisMax === 12, '轴顶 12，实际 ' + ax.axisMax);
ok(ax.ticks.join(',') === '0,2,4,6,8,10,12', '七道刻度 0…12，实际 ' + ax.ticks.join(','));
ok(P.niceStep(10.05) === 2, 'niceStep(10.05) 必须是 2（1.5 会多出一道）');

/* ---- 3. 几何 ---- */
const circles = Array.from(svg.matchAll(/<circle cx="([\d.]+)" cy="([\d.]+)" r="([\d.]+)"/g))
  .map((m) => ({ cx: +m[1], cy: +m[2], r: +m[3] }));
const centerTxt = Array.from(svg.matchAll(/<text x="([\d.]+)" y="([\d.]+)" font-size="38"[^>]*>value<\/text>/g));
ok(centerTxt.length === 1, '中心标签 value 画了 1 个，实际 ' + centerTxt.length);
const ccx = +centerTxt[0][1], ccy = +centerTxt[0][2] - 38 * 0.35;

const paths = Array.from(svg.matchAll(/<path d="([^"]+)" fill="(#[0-9A-F]{6})"[^>]*>(?:<title>([^<]*)<\/title>)?/g));
const barPaths = paths.filter((m) => m[3]);
ok(barPaths.length === 24, '24 根柱，实际 ' + barPaths.length);
const radii = (dd) => Array.from(dd.matchAll(/A([\d.]+) ([\d.]+) 0/g)).map((m) => +m[1]);
const a2 = barPaths.filter((m) => /^A · A2：10\.05/.test(m[3]))[0];
ok(!!a2, 'A2 那根柱的 title 是「A · A2：10.05」');
const rA2 = radii(a2[1])[0];
const a4 = barPaths.filter((m) => /^A · A4：0\.85/.test(m[3]))[0];
const rA4 = radii(a4[1])[0];
/* 柱从孔边起，比“柱长”而不是比半径 */
const r0tmp = radii(a2[1])[1];
ok((rA2 - r0tmp) > (rA4 - r0tmp) * 5, '10.05 的柱长 ≈ 11 倍于 0.85（'
  + (rA2 - r0tmp).toFixed(1) + ' vs ' + (rA4 - r0tmp).toFixed(1) + '）');

/* 所有柱都从孔边起 */
const r0 = radii(a2[1])[1];
ok(Math.abs(r0 - radii(a4[1])[1]) < 0.02, '所有柱内径一致（都从孔边起）');
/* 柱端半径 = r0 + v/12*(轴区-孔) */
const bandOuter = Math.max.apply(null, paths.filter((m) => !m[3]).map((m) => radii(m[1])[0]));
const expectA2 = r0 + (10.05 / 12) * (bandOuter * 0.898 - r0);
ok(Math.abs(rA2 - expectA2) < 1.5, 'A2 柱端按线性轴算 ' + expectA2.toFixed(1) + '，实际 ' + rA2.toFixed(1));

/* 色带：4 段，从 0.917R 到 R */
/* 色带 / 底纹都是无 title 的 path，按半径区分：色带是 [0.917R, R]，底纹是 [rAxis, r0] */
const bandPaths = paths.filter((m) => !m[3] && radii(m[1])[1] > bandOuter * 0.9);
ok(bandPaths.length === 4, '4 段色带，实际 ' + bandPaths.length);
ok(bandPaths.map((m) => m[2]).join(',') === '#3A4892,#ED0000,#008B45,#631879',
  '色带色 = 实测值，实际 ' + bandPaths.map((m) => m[2]).join(','));

/* ---- 4. 底纹颜色：组色 20% 压白 ---- */
ok(P.mixWhite('#3A4892', 0.8).toUpperCase() === '#D8DAE9', 'A 组底纹 #D8DAE9，实际 ' + P.mixWhite('#3A4892', 0.8));
ok(svg.indexOf('#D8DAE9') > 0, '底纹用 20% 组色压白（不是反过来的 80% 组色）');

/* ---- 5. 起点与方向：A 组落在 180°~270° ---- */
const A1 = barPaths.filter((m) => /^A · A1：5\.1/.test(m[3]))[0];
const midOf = (dd) => {
  /* 用扇形的两条径向边反推中心角：取内径圆上的起点 */
  const m = /M([\d.-]+) ([\d.-]+)A/.exec(dd);
  const x = +m[1], y = +m[2];
  return (Math.atan2(x - ccx, -(y - ccy)) * 180 / Math.PI + 360) % 360;
};
const angA1 = midOf(A1[1]);
ok(angA1 > 175 && angA1 < 200, 'A1 的中心角落在正下方附近（' + angA1.toFixed(1) + '°）');
const D6 = barPaths.filter((m) => /^D · D6：0\.7/.test(m[3]))[0];
const angD6 = midOf(D6[1]);
ok(angD6 > 160 && angD6 < 180, 'D6 紧挨 A1 的前一格（' + angD6.toFixed(1) + '°），顺时针顺序 A→B→C→D');

/* ---- 6. 刻度文字与组名 ---- */
const texts = Array.from(svg.matchAll(/<text([^>]*)>([^<]*)<\/text>/g)).map((m) => ({ a: m[1], t: m[2] }));
const ticks = texts.filter((t) => /stroke="#FFFFFF"/.test(t.a) && /text-anchor="middle"/.test(t.a));
ok(ticks.map((t) => t.t).join(',') === '0,2,4,6,8,10,12', '刻度文字 0…12，实际 ' + ticks.map((t) => t.t).join(','));
const gletters = texts.filter((t) => /font-weight="700"/.test(t.a) && /^[ABCD]$/.test(t.t) && /fill="#23263A"/.test(t.a));
ok(gletters.length === 4, '色带里 4 个组名，实际 ' + gletters.length);
const cats = texts.filter((t) => /^[ABCD]\d$/.test(t.t));
ok(cats.length === 24, '24 个类别名，实际 ' + cats.length);

/* ---- 7. 开关 ---- */
const noGrid = P.render(d, Object.assign({}, P.DEFAULT_STYLE, { grid: false }));
ok((noGrid.match(/stroke-dasharray/g) || []).length < (svg.match(/stroke-dasharray/g) || []).length, '关掉同心圆后虚线变少');
const noSpoke = P.render(d, Object.assign({}, P.DEFAULT_STYLE, { spoke: false }));
ok((noSpoke.match(/<line /g) || []).length === 0, '关掉径向虚线后没有 line 元素');
const noGroup = P.render(d, Object.assign({}, P.DEFAULT_STYLE, { showGroup: false }));
ok(noGroup.indexOf('fill="#23263A"') < 0, '关掉组名后色带里没有字母');
const noCenter = P.render(d, Object.assign({}, P.DEFAULT_STYLE, { centerText: '' }));
ok(noCenter.indexOf('>value<') < 0, '中心标签留空后不写 value');
const ccw = P.render(d, Object.assign({}, P.DEFAULT_STYLE, { clockwise: false }));
ok(ccw !== svg, '逆时针出图不同');
const gap = P.render(d, Object.assign({}, P.DEFAULT_STYLE, { groupGap: 4 }));
ok(gap !== svg, '组间留白 4° 后出图不同');
const wideBar = P.render(d, Object.assign({}, P.DEFAULT_STYLE, { barWidth: 0.9 }));
const wideMid = midOf(barPaths.filter((m) => /^A · A1：5\.1/.test(m[3]))[0][1]);
ok(wideBar !== svg, '柱宽改 0.9 后出图不同');

/* ---- 8. 手填轴顶/步长 ---- */
const man = P.axisOf(d, Object.assign({}, P.DEFAULT_STYLE, { axisMax: 15, axisStep: 3 }));
ok(man.ticks.join(',') === '0,3,6,9,12,15', '手填 15/3 → 6 道，实际 ' + man.ticks.join(','));

/* ---- 9. 脏数据 / 无表头 / 空表 / 列数不足 ---- */
const dirty = P.parse([['group', 'name', 'value'], ['A', 'x', 5], ['A', 'y', 'NA'], ['', 'z', 3], ['B', '', 4], ['B', 'w', -2]]);
ok(dirty.nItem === 2 && dirty.skipped === 3, '有效 2 条、跳过 3 条，实际 ' + dirty.nItem + '/' + dirty.skipped);
ok(dirty.groups[1].items[0].v === 0, '负值按 0');
const noHead = P.parse([['A', 'x', 5], ['A', 'y', 3]]);
ok(noHead.nItem === 2 && noHead.nGroup === 1, '无表头也能画（2 条 1 组）');
let t1 = false, t2 = false;
try { P.parse([]); } catch (e) { t1 = true; }
try { P.parse([['a', 1]]); } catch (e) { t2 = true; }
ok(t1, '空表报错');
ok(t2, '只有 2 列时报「至少要 3 列」');

/* ---- 10. CSV / 尺寸 ---- */
const csv = P.toCsv(d).split('\n');
ok(csv.length === 25, 'CSV 25 行，实际 ' + csv.length);
ok(csv[0].indexOf('group,name,value') >= 0, 'CSV 表头');
ok(csv.indexOf('C,C3,8.57') > 0, 'CSV 里 C3 = 8.57');
const small = P.render(d, Object.assign({}, P.DEFAULT_STYLE, { width: 600, height: 500 }));
ok(/width="600" height="500"/.test(small), '画布尺寸生效');

console.log('\n' + pass + '/' + (pass + fail) + ' 通过');
if (fail) process.exit(1);
