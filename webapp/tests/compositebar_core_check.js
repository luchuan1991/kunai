/* 复合柱状图内核自检（离线跑，不需要起服务）
 *   node tests/compositebar_core_check.js
 */
const fs = require('fs');
const path = require('path');

const win = {};
new Function('window', fs.readFileSync(path.join(__dirname, '../static/tools/compositebar/compositebar_core.js'), 'utf8'))(win);
const CMP = win.CMP;

let pass = 0, fail = 0;
function ok(cond, msg) {
  if (cond) { pass++; } else { fail++; console.log('  ✗ ' + msg); }
}

const demo = JSON.parse(fs.readFileSync(path.join(__dirname, '../static/tools/compositebar/demo_data.json'), 'utf8'));
const d = CMP.parse(demo.rows);
const svg = CMP.render(d, CMP.DEFAULT_STYLE);

/* ---------------- 1. 解析 ---------------- */
ok(d.nGroup === 3, '3 个分组，实际 ' + d.nGroup);
ok(d.nCell === 30, '30 个「分组+器官」格，实际 ' + d.nCell);
ok(d.nObs === 120, '120 条观测，实际 ' + d.nObs);
ok(d.skipped === 0, '没有跳过行，实际 ' + d.skipped);
ok(d.groups.map((g) => g.name).join(',') === '1W,4W,8W', '组名与顺序，实际 ' + d.groups.map((g) => g.name).join(','));
ok(d.groups.every((g) => g.items.length === 10), '每组 10 个器官');

const g1 = d.groups[0], brain = g1.items[0];
ok(brain.name === 'brain' && brain.n === 4, '1W_brain 有 4 次重复');
ok(Math.abs(brain.mean - 8203) < 1e-9, '1W_brain 均值 8203，实际 ' + brain.mean);
ok(Math.abs(brain.sd - 885.6181) < 1e-3, '1W_brain sd 885.618，实际 ' + brain.sd.toFixed(4));
ok(Math.abs(brain.se - brain.sd / 2) < 1e-9, 'se = sd/√4');
ok(Math.abs(g1.mean - 6256.15) < 1e-9, '1W 整组均值 6256.15，实际 ' + g1.mean);
ok(Math.abs(g1.sd - 2277.9643) < 1e-3, '1W 整组 sd 2277.964，实际 ' + g1.sd.toFixed(4));
ok(Math.abs(d.groups[2].mean - 6347.85) < 1e-9, '8W 整组均值 6347.85，实际 ' + d.groups[2].mean);
ok(d.vmax === 8585, '花瓣最大均值 8585（4W_muscle），实际 ' + d.vmax);
ok(d.vmaxObs === 9863, '最大观测值 9863，实际 ' + d.vmaxObs);

/* ---------------- 2. 两套轴 ---------------- */
const ra = CMP.ringAxis(d, CMP.DEFAULT_STYLE);
ok(ra.axisMax === 9000, '外圈轴顶 9000（8585 向上取到 500 的整数倍），实际 ' + ra.axisMax);
const ca = CMP.centerAxis(d, CMP.DEFAULT_STYLE);
ok(ca.axisMax === 10000, '中心轴顶 10,000（9863 向上取整到刻度），实际 ' + ca.axisMax);
ok(ca.step === 2000 && ca.ticks.length === 6, '中心刻度 2,000 × 6 道，实际 ' + ca.step + ' / ' + ca.ticks.length);
ok(ca.ticks.join(',') === '0,2000,4000,6000,8000,10000', '刻度序列，实际 ' + ca.ticks.join(','));

/* ---------------- 3. 花瓣 ---------------- */
const petals = Array.from(svg.matchAll(/<path d="(M[^"]+)" fill="(#[0-9A-F]{6})" stroke="#FFFFFF"[^>]*><title>([^<]*)</g));
ok(petals.length === 30, '30 片花瓣，实际 ' + petals.length);

function radii(p) { return Array.from(p.matchAll(/A([\d.]+) ([\d.]+) 0/g)).map((m) => +m[1]); }
function startPt(p) { const m = /^M([\d.]+) ([\d.]+)/.exec(p); return [+m[1], +m[2]]; }

const colCount = {};
petals.forEach((m) => { colCount[m[2]] = (colCount[m[2]] || 0) + 1; });
ok(colCount['#A9BCF5'] === 10 && colCount['#F5A9D0'] === 10 && colCount['#BEF781'] === 10,
  '三色各 10 片，实际 ' + JSON.stringify(colCount));

const r0s = petals.map((m) => radii(m[1])[1]);
ok(Math.max.apply(null, r0s) - Math.min.apply(null, r0s) < 0.01, '所有花瓣内径相同（都从孔边起）');

/* 瓣长与均值成正比（同一根极轴） */
function tipOf(name) {
  const m = petals.find((x) => new RegExp('：' + name + '（').test(x[3]));
  return m ? radii(m[1])[0] : null;
}
const tBrain = tipOf('8203');
const tStomach = tipOf('4584');
const r0 = radii(petals[0][1])[1];
ok(tBrain && tStomach, '两片样例花瓣都找到了');
ok(Math.abs((tBrain - r0) / (tStomach - r0) - 8203 / 4584) < 0.02,
  '瓣长（扣孔）与均值成正比：8203/4584 = ' + (8203 / 4584).toFixed(3)
  + '，实测 ' + ((tBrain - r0) / (tStomach - r0)).toFixed(3));

/* 起始/结束角：0° 起，三块各 100°，块间 20° */
const hole = /<circle cx="([\d.]+)" cy="([\d.]+)" r="([\d.]+)" fill="#FFFFFF" stroke="#333333"/.exec(svg);
const CX = +hole[1], CY = +hole[2], R0 = +hole[3];
ok(Math.abs(R0 - 159.7) < 3, '孔半径 ≈160，实际 ' + R0.toFixed(1));
function angOf(xy) { return (Math.atan2(xy[0] - CX, -(xy[1] - CY)) * 180 / Math.PI + 360) % 360; }
/* 花瓣路径点序：p0 外弧起(a0) → p1 外弧止(a1) → p2 内弧止(a1) → p3 内弧起(a0) */
function corners(p) {
  return Array.from(p.matchAll(/[ML]([\d.]+) ([\d.]+)/g)).map((m) => [+m[1], +m[2]]);
}
const c0 = corners(petals[0][1]);
ok(Math.abs(angOf(c0[0]) - 1.25) < 0.3, '第一片从 1.25° 起（0° 起点 + 半条白缝），实际 ' + angOf(c0[0]).toFixed(2));
const cLast = corners(petals[29][1]);
ok(Math.abs(angOf(cLast[1]) - 338.75) < 0.3, '最后一片到 338.75° 收（离 360° 留 20° 块缝 + 白缝），实际 ' + angOf(cLast[1]).toFixed(2));
const gapDeg = ((angOf(corners(petals[10][1])[0]) - angOf(corners(petals[9][1])[1])) + 360) % 360;
ok(Math.abs(gapDeg - 22.5) < 0.6, '1W 与 4W 之间空 22.5°（20° 块缝 + 两条半白缝），实际 ' + gapDeg.toFixed(1));

/* ---------------- 4. 散点 / 柱 / 误差棒 ---------------- */
/* 小白点是「白底 + 彩色描边」，孔边界那圈是白底 + 深灰边，靠 fill-opacity 区分 */
const dots = Array.from(svg.matchAll(/<circle cx="([\d.]+)" cy="([\d.]+)" r="([\d.]+)" fill="#FFFFFF" fill-opacity="/g));
ok(dots.length === 120, '120 个散点，实际 ' + dots.length);
const bars = Array.from(svg.matchAll(/<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)" fill="(#[0-9A-F]{6})" fill-opacity="([\d.]+)"/g));
ok(bars.length === 3, '3 根柱，实际 ' + bars.length);
ok(bars.map((m) => m[5]).join(',') === '#A9BCF5,#F5A9D0,#BEF781', '柱色与花瓣同色');
ok(Math.abs(+bars[0][6] - 0.8) < 1e-9, '柱填充 0.8');
/* 柱高与整组均值成正比 */
const h0 = +bars[0][4], h1 = +bars[1][4];
ok(Math.abs(h0 / h1 - 6256.15 / 6332.32) < 0.01, '柱高比 = 均值比，实际 ' + (h0 / h1).toFixed(4));
/* 每个散点落在自己那根柱的横向范围内 */
const bx0 = +bars[0][1], bw = +bars[0][3];   /* 1=x 2=y 3=宽 4=高 */
const inFirst = dots.filter((m) => +m[1] > bx0 - 6 && +m[1] < bx0 + bw + 6).length;
ok(inFirst === 40, '第一根柱内有 40 个点，实际 ' + inFirst);

const errs = Array.from(svg.matchAll(/<line x1="([\d.]+)" y1="([\d.]+)" x2="([\d.]+)" y2="([\d.]+)" stroke="#333333"/g))
  .map((m) => [+m[1], +m[2], +m[3], +m[4]]);
ok(errs.length === 9, '3 根柱各 3 条线（竖线 + 两端帽），实际 ' + errs.length);
const verts = errs.filter((e) => Math.abs(e[0] - e[2]) < 1e-6);
ok(verts.length === 3, '3 条竖线，实际 ' + verts.length);
/* 误差棒半长 = sd × (面板高 / 轴顶) */
const ph = 10000;   /* 占位，下面用柱底与轴顶反算 */
const yBottom = +bars[0][2] + +bars[0][4];
const kpx = (yBottom - (+bars[0][2])) / d.groups[0].mean;   /* px per unit */
const half0 = Math.abs(verts[0][1] - verts[0][3]) / 2;
ok(Math.abs(half0 - d.groups[0].sd * kpx) < 0.6, '1W 误差棒半长 = sd×比例（' + half0.toFixed(1) + ' vs ' + (d.groups[0].sd * kpx).toFixed(1) + '）');

/* ---------------- 5. 趋势箭头 ---------------- */
ok(/<g id="cmp-arrow">/.test(svg), '有箭头图层');
ok(svg.indexOf('#31B404') > 0, '上升用绿色 #31B404');
ok((svg.match(/#31B404/g) || []).length >= 2, '箭头杆 + 箭头头都用绿色');
const noArrow = CMP.render(d, Object.assign({}, CMP.DEFAULT_STYLE, { arrowShow: false }));
ok(noArrow.indexOf('cmp-arrow') < 0, '关掉箭头后没有该图层');

/* ---------------- 6. sd / se 切换 ---------------- */
const seSvg = CMP.render(d, Object.assign({}, CMP.DEFAULT_STYLE, { errType: 'se' }));
const verSe = Array.from(seSvg.matchAll(/<line x1="([\d.]+)" y1="([\d.]+)" x2="([\d.]+)" y2="([\d.]+)" stroke="#333333"/g))
  .map((m) => [+m[1], +m[2], +m[3], +m[4]]).filter((e) => Math.abs(e[0] - e[2]) < 1e-6);
const halfSe = Math.abs(verSe[0][1] - verSe[0][3]) / 2;
/* 每组 40 次观测 → se = sd/√40，所以 sd 的棒长是 se 的 √40 倍 */
ok(Math.abs(half0 / halfSe - Math.sqrt(40)) < 0.1, 'sd 的误差棒是 se 的 √40=6.32 倍，实际 ' + (half0 / halfSe).toFixed(2));

/* ---------------- 7. 开关与替换 ---------------- */
const noDots = CMP.render(d, Object.assign({}, CMP.DEFAULT_STYLE, { dotShow: false }));
ok((noDots.match(/fill="#FFFFFF" fill-opacity=/g) || []).length === 0, '关掉散点后没有白底圆点');
const noCenter = CMP.render(d, Object.assign({}, CMP.DEFAULT_STYLE, { centerShow: false }));
ok(noCenter.indexOf('cmp-center') < 0, '关掉中心图后不画中心面板');
ok(noCenter.indexOf('cmp-petals') > 0, '关掉中心图后花瓣还在');
const valOnly = CMP.render(d, Object.assign({}, CMP.DEFAULT_STYLE, { labelMode: 'value' }));
const vTxt = Array.from(valOnly.matchAll(/<text[^>]*>([^<]*)<\/text>/g)).map((m) => m[1]);
ok(vTxt.indexOf('1W_brain') < 0 && vTxt.indexOf('8203') >= 0, '只显示值时没有器官名、仍有 8203');
const noLabel = CMP.render(d, Object.assign({}, CMP.DEFAULT_STYLE, { labelMode: 'none' }));
ok(noLabel.indexOf('cmp-labels') < 0, '关掉文字后没有标签图层');

/* 改配色真的会换色 */
const redSvg = CMP.render(d, Object.assign({}, CMP.DEFAULT_STYLE, { colors: ['#FF0000', '#00FF00', '#0000FF'] }));
ok(redSvg.indexOf('#FF0000') > 0 && redSvg.indexOf('#A9BCF5') < 0, '手填配色覆盖默认色');

/* 手填轴顶 */
const axSvg = CMP.render(d, Object.assign({}, CMP.DEFAULT_STYLE, { centerAxisMax: 12000 }));
ok(Array.from(axSvg.matchAll(/<text[^>]*>([^<]*)<\/text>/g)).map((m) => m[1]).indexOf('12,000') >= 0,
  '手填中心轴顶 12,000 后刻度出现 12,000');
/* 外圈轴顶手填 12000：最长那片花瓣的 (r-r0) 会缩到原来的 9000/12000 */
const ringBig = CMP.render(d, Object.assign({}, CMP.DEFAULT_STYLE, { axisMax: 12000 }));
const tipBig = radii(/<path d="(M[^"]+)" fill="#F5A9D0"[^>]*><title>4W_muscle/.exec(ringBig)[1])[0];
const tipDef = radii(/<path d="(M[^"]+)" fill="#F5A9D0"[^>]*><title>4W_muscle/.exec(svg)[1])[0];
ok(Math.abs((tipBig - R0) / (tipDef - R0) - 9000 / 12000) < 0.01, '外圈轴顶手填 12,000 后瓣长按比例缩短');

/* ---------------- 8. 脏数据与兜底 ---------------- */
const dirty = CMP.parse([['g', 'o', 'v'], ['A', 'x', 'NA'], ['A', 'y', 5], ['', 'z', 3], ['B', 'x', 2], ['B', 'x', 4]]);
ok(dirty.nObs === 3 && dirty.skipped === 2, '脏行跳过 2 条、留 3 条，实际 ' + dirty.nObs + '/' + dirty.skipped);
ok(dirty.groups.length === 2 && dirty.groups[1].items[0].n === 2, '同名合并成 2 次观测');

const noHead = CMP.parse([['A', 'x', 1], ['A', 'y', 2]]);
ok(noHead.nGroup === 1 && noHead.groups[0].items.length === 2, '没有表头时首行当数据（不被吃掉）');
const withHead = CMP.parse([['time', 'organ', 'Nmber'], ['1W', 'brain', 10]]);
ok(withHead.nGroup === 1 && withHead.nObs === 1, '第 3 列是文字 → 认成表头');

const empty = CMP.parse([]);
ok(empty.empty === true, '空表标记 empty');
const emptySvg = CMP.render(empty, CMP.DEFAULT_STYLE);
ok(emptySvg.indexOf('没有可用的行') > 0, '空表出提示文案');

const twoCol = CMP.parse([['g', 'o'], ['A', 'x'], ['B', 'y']]);
ok(twoCol.empty === true && twoCol.skipped === 2, '两列表全跳过');

/* ---------------- 9. 导出与尺寸 ---------------- */
const csv = CMP.toCsv(d).split('\n');
ok(csv.length === 31 && csv[0] === 'group,item,n,mean,sd,se', 'CSV 1 表头 + 30 行，实际 ' + csv.length);
ok(csv[1].indexOf('1W,brain,4,8203,') === 0, 'CSV 第一行是 1W/brain，实际 ' + csv[1]);

const big = CMP.render(d, Object.assign({}, CMP.DEFAULT_STYLE, { width: 1000, height: 900 }));
ok(/width="1000" height="900"/.test(big), '画布尺寸可改');
ok(big !== svg, '尺寸变了出图也变');

console.log('\n复合柱状图自检：' + pass + '/' + (pass + fail) + ' 通过');
process.exit(fail ? 1 : 0);
