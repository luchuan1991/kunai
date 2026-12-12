/* 半环柱状图内核自检（离线跑，不需要起服务）
 *   node tests/halfring_core_check.js
 */
const fs = require('fs');
const path = require('path');

const win = {};
new Function('window', fs.readFileSync(path.join(__dirname, '../static/tools/halfring/halfring_core.js'), 'utf8'))(win);
const HRB = win.HRB;

let pass = 0, fail = 0;
function ok(cond, msg) {
  if (cond) { pass++; } else { fail++; console.log('  ✗ ' + msg); }
}

const demo = JSON.parse(fs.readFileSync(path.join(__dirname, '../static/tools/halfring/demo_data.json'), 'utf8'));
const d = HRB.parse(demo.rows);
const svg = HRB.render(d, HRB.DEFAULT_STYLE);

/* ---------------- 1. 解析与排序 ---------------- */
ok(d.n === 9, '9 个类别，实际 ' + d.n);
ok(d.vmax === 1000 && d.total === 5400, '最大 1000、合计 5400，实际 ' + d.vmax + '/' + d.total);
ok(d.skipped === 0, '没有跳过行');
const sorted = HRB.sortItems(d, HRB.DEFAULT_STYLE);
ok(sorted[0].name === '肺癌' && sorted[8].name === '宫颈癌', '降序：肺癌在前、宫颈癌在后');

/* ---------------- 2. 轴 ---------------- */
const ax = HRB.axisOf(d, HRB.DEFAULT_STYLE);
ok(ax.axisMax === 1200, '轴顶 1,200，实际 ' + ax.axisMax);
ok(ax.step === 300, '步长 300（不是 200），实际 ' + ax.step);
ok(ax.ticks.join(',') === '0,300,600,900,1200', '刻度序列，实际 ' + ax.ticks.join(','));

/* ---------------- 3. 图形结构 ---------------- */
const bars = Array.from(svg.matchAll(/<path d="(M[^"]+)" fill="#FE2EC8"[^>]*><title>([^<]*)</g));
ok(bars.length === 9, '9 根柱，实际 ' + bars.length);
function radii(p) { return Array.from(p.matchAll(/A([\d.]+) ([\d.]+) 0/g)).map((m) => +m[1]); }
const r0s = bars.map((m) => radii(m[1])[1]);
ok(Math.max.apply(null, r0s) - Math.min.apply(null, r0s) < 0.01, '9 根柱同一内孔，实测 ' + r0s[0].toFixed(1));

/* 柱长与数值成比例（同一线性轴） */
function lenOf(name) {
  const m = bars.find((x) => x[2].indexOf(name + '：') === 0);
  const r = radii(m[1]);
  return r[0] - r[1];
}
ok(Math.abs(lenOf('肺癌') / lenOf('宫颈癌') - 1000 / 200) < 0.05,
  '1000 与 200 的柱长比 = 5，实际 ' + (lenOf('肺癌') / lenOf('宫颈癌')).toFixed(2));

/* 最长柱接近外弧、最短柱很短 */
const maxTip = Math.max.apply(null, bars.map((m) => radii(m[1])[0]));
const minTip = Math.min.apply(null, bars.map((m) => radii(m[1])[0]));
ok(maxTip / r0s[0] > 3.5, '最长柱远大于内孔（' + (maxTip / r0s[0]).toFixed(2) + ' 倍）');
ok((minTip - r0s[0]) < (maxTip - r0s[0]) * 0.35, '最短柱的柱长明显更短（'
  + (minTip - r0s[0]).toFixed(1) + ' vs ' + (maxTip - r0s[0]).toFixed(1) + '）');

/* 角度：第一格在最左（270° 附近），最后一格在最右（90° 附近） */
function startAngle(p) {
  const m = /^M([\d.]+) ([\d.]+)/.exec(p);
  return (Math.atan2(+m[1] - 430, -(+m[2] - 440)) * 180 / Math.PI + 360) % 360;
}
const aFirst = startAngle(bars[0][1]);
const aLast = startAngle(bars[8][1]);
ok(aFirst > 250 && aFirst < 280, '第一根柱在左侧（270° 附近），实际 ' + aFirst.toFixed(1));
ok(aLast > 80 && aLast < 110, '最后一根柱在右侧（90° 附近），实际 ' + aLast.toFixed(1));

/* 虚线分隔：n+1 条 */
ok((svg.match(/stroke-dasharray/g) || []).length === 10, '10 条分隔虚线（9 格 + 1），实际 '
  + (svg.match(/stroke-dasharray/g) || []).length);

/* ---------------- 4. 标签与刻度文字 ---------------- */
const texts = Array.from(svg.matchAll(/<text[^>]*>([^<]*)<\/text>/g)).map((m) => m[1]);
ok(texts.filter((t) => t === '肺癌').length === 1, '类别名各画一次');
ok(texts.indexOf('1,200') > 0 && texts.indexOf('900') > 0, '刻度文字带千分位');
ok(texts.indexOf('1000') > 0, '数值写在柱内');
const noVal = HRB.render(d, Object.assign({}, HRB.DEFAULT_STYLE, { valueShow: false }));
ok(noVal.indexOf('hrb-values') < 0, '关掉数值后没有数值层');
const noLab = HRB.render(d, Object.assign({}, HRB.DEFAULT_STYLE, { labelShow: false }));
ok(noLab.indexOf('hrb-labels') < 0, '关掉类别名后没有标签层');

/* ---------------- 5. 开关 ---------------- */
const noGuide = HRB.render(d, Object.assign({}, HRB.DEFAULT_STYLE, { showGuide: false }));
ok(noGuide.indexOf('stroke-dasharray') < 0, '关掉分隔虚线后没有 dash');
const noArc = HRB.render(d, Object.assign({}, HRB.DEFAULT_STYLE, { showArc: false }));
ok(noArc.indexOf('hrb-bars') > 0 && noArc !== svg, '关掉外弧后柱还在');
/* 示例本身就是降序，要拿一份乱序的去比才看得出排序开关 */
const shuffled = HRB.parse([['n', 'v'], ['小', 20], ['大', 90], ['中', 50]]);
const sDesc = HRB.render(shuffled, Object.assign({}, HRB.DEFAULT_STYLE, { sort: 'desc' }));
const sNone = HRB.render(shuffled, Object.assign({}, HRB.DEFAULT_STYLE, { sort: 'none' }));
ok(sDesc !== sNone, '切成原顺序后出图不同');
ok(HRB.sortItems(shuffled, { sort: 'desc' }).map(function (x) { return x.name; }).join('') === '大中小', '降序排成 大/中/小');
const bigHole = HRB.render(d, Object.assign({}, HRB.DEFAULT_STYLE, { holeRatio: 0.4 }));
ok(bigHole !== svg, '改内孔出图会变');
const recolor = HRB.render(d, Object.assign({}, HRB.DEFAULT_STYLE, { barColor: '#123456' }));
ok(recolor.indexOf('#123456') > 0 && recolor.indexOf('#FE2EC8') < 0, '手填柱色覆盖默认色');
const manual = HRB.render(d, Object.assign({}, HRB.DEFAULT_STYLE, { axisMax: 2000, axisStep: 500 }));
const mt = Array.from(manual.matchAll(/<text[^>]*>([^<]*)<\/text>/g)).map((m) => m[1]);
ok(mt.indexOf('2,000') > 0 && mt.indexOf('1,500') > 0, '手填轴顶 2,000 / 步长 500 生效');

/* ---------------- 6. 兜底 ---------------- */
const dirty = HRB.parse([['n', 'v'], ['A', 'NA'], ['B', 5], ['', 3], ['C', 2]]);
ok(dirty.n === 2 && dirty.skipped === 2, '脏行跳过 2 条，实际 ' + dirty.n + '/' + dirty.skipped);
const noHead = HRB.parse([['A', 10], ['B', 5]]);
ok(noHead.n === 2, '没有表头时首行当数据');
const empty = HRB.parse([]);
ok(empty.empty === true, '空表标记 empty');
ok(HRB.render(empty, HRB.DEFAULT_STYLE).indexOf('没有可用的行') > 0, '空表出提示');
const one = HRB.parse([['only', 42]]);
ok(HRB.render(one, HRB.DEFAULT_STYLE).indexOf('<svg') === 0, '单个类别不炸');

/* ---------------- 7. 导出 ---------------- */
const csv = HRB.toCsv(d, HRB.DEFAULT_STYLE).split('\n');
ok(csv.length === 10 && csv[0] === 'name,value', 'CSV 1 表头 + 9 行，实际 ' + csv.length);
ok(csv[1] === '肺癌,1000', 'CSV 第一条是肺癌 1000，实际 ' + csv[1]);

console.log('\n半环柱状图自检：' + pass + '/' + (pass + fail) + ' 通过');
process.exit(fail ? 1 : 0);
