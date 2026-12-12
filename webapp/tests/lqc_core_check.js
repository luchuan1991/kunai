/* 力圈内核离线自检：解析、双向堆叠、MinMax 合计、标签与导出 */
const fs = require('fs');
const path = require('path');
const CORE = path.join(__dirname, '..', 'static', 'tools', 'lqc', 'lqc_core.js');
const win = {};
new Function('window', fs.readFileSync(CORE, 'utf8'))(win);
const P = win.LQC;
const demo = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'static', 'tools', 'lqc', 'demo_data.json'), 'utf8'));

let pass = 0, fail = 0;
function ok(cond, msg) { if (cond) { pass++; return; } fail++; console.log('  ✗ ' + msg); }
const close = (a, b, tol) => Math.abs(a - b) <= (tol == null ? 0.005 : tol);

/* ---- 解析 ---- */
const d = P.parse(demo.table);
ok(d.nSeries === 2, '两列数值 → 两条横条，实际 ' + d.nSeries);
ok(d.nNames === 7, 'A–G 七个类别，实际 ' + d.nNames);
ok(d.series[0].name === 'value1' && d.series[1].name === 'value2', '行名取表头');
ok(close(d.series[0].negSum, -19), 'value1 负合计 -19（平台左端 MinMax: -19），实际 ' + d.series[0].negSum);
ok(close(d.series[0].posSum, 18), 'value1 正合计 18，实际 ' + d.series[0].posSum);
ok(close(d.series[1].negSum, 0), 'value2 没有负值');
ok(close(d.series[1].posSum, 46), 'value2 正合计 46，实际 ' + d.series[1].posSum);
ok(d.series[0].nNeg === 5 && d.series[0].nPos === 2, 'value1 五负两正');
ok(d.xMin === -19 && d.xMax === 46, '横轴范围 -19 → 46');

/* ---- 堆叠：按原行序从 0 基线向外接 ---- */
const st0 = P.stackOf(d.series[0], 'row');
ok(st0.length === 7, 'value1 共 7 段');
const cSeg = st0.filter((s) => s.name === 'C')[0];
ok(close(cSeg.a, -9) && close(cSeg.b, 0), 'C(-9) 紧贴 0 基线向左，段位 [-9, 0]');
const gSeg = st0.filter((s) => s.name === 'G')[0];
ok(close(gSeg.a, -19) && close(gSeg.b, -18), 'G(-1) 在最外侧，段位 [-19, -18]');
const aSeg = st0.filter((s) => s.name === 'A')[0];
ok(close(aSeg.a, 0) && close(aSeg.b, 15), 'A(15) 从 0 向右');
const bSeg = st0.filter((s) => s.name === 'B')[0];
ok(close(bSeg.a, 15) && close(bSeg.b, 18), 'B(3) 接在 A 之后');
/* 负侧相邻段首尾相接，不留缝也不重叠 */
const negs = st0.filter((s) => s.v < 0).sort((x, y) => x.a - y.a);
let chain = true;
for (let i = 1; i < negs.length; i++) if (!close(negs[i].a, negs[i - 1].b)) chain = false;
ok(chain, '负侧各段首尾相接');
ok(close(negs[0].a, -19), '负侧起点就是负合计');

/* ---- 排序开关 ---- */
const sorted = P.stackOf(d.series[0], 'value');
ok(close(sorted[0].a, -9) && close(sorted[0].b, 0), '按值排序后最负的一段贴基线');
ok(sorted[sorted.length - 1].name === 'A', '最大正值排在最后');

/* ---- 出图 ---- */
const svg = P.render(d, P.DEFAULT_STYLE);
ok(svg.indexOf('<svg xmlns') === 0, '输出是 SVG');
ok(svg.indexOf('MinMax: -19') > 0, '左端写负合计 MinMax: -19');
ok(svg.indexOf('MinMax: 18') > 0, '右端写正合计 MinMax: 18');
ok(svg.indexOf('MinMax: 46') > 0, '第二条右端 MinMax: 46');
ok(svg.indexOf('C(-9)') > 0 && svg.indexOf('A(15)') > 0, '段标签写成「类别(值)」');
ok(svg.indexOf('rotate(-45') > 0, '段标签默认斜 45 度');
const rects = Array.from(svg.matchAll(/<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)"/g))
  .filter((m) => +m[4] > 12 && +m[4] < 200);      /* 去掉白底与图例小方块 */
ok(rects.length === 7 + 7, '两条各 7 段 = 14 块色块，实际 ' + rects.length);
ok(d.geo.zx > d.geo.L && d.geo.zx < d.geo.L + d.geo.pw, '0 基线落在绘图区内');
const zeroLine = svg.match(/<line x1="([\d.]+)" y1="[\d.]+" x2="([\d.]+)" y2="[\d.]+" stroke="#2B2F45" stroke-width="1.2"/);
ok(zeroLine && close(+zeroLine[1], d.geo.zx), '竖着的 0 基线画在 zx 处');

/* 段高一致：同一行所有矩形 y 相同 */
const y0 = rects[0][2], sameRow = rects.slice(0, 7).filter((m) => Math.abs(+m[2] - +y0) < 0.6);
ok(sameRow.length === 7, '同一行 7 段齐平');

/* 宽度与值成正比：C(-9) 宽 / 总值跨度 = 9 / 跨度 */
const span = d.geo.dmax - d.geo.dmin;   /* 端点留白后的实际值域 */
const negW = sameRow.filter((m) => +m[1] < d.geo.zx - 0.5).reduce((a, m) => a + +m[3], 0);
ok(Math.abs(negW - (19 / span) * d.geo.pw) < 1.5, '负侧总宽 = 19 / 跨度 × 绘图区宽（同一把尺）');
ok(sameRow.reduce((a, m) => a + +m[3], 0) < d.geo.pw + 2, '一条横线的总宽不超过绘图区');

/* ---- 关掉标签与端点 ---- */
const bare = P.render(d, { showSegLabel: false, showMinMax: false, showAxis: false, showLegend: false, showRowLabel: false });
ok(bare.indexOf('MinMax') < 0, '关掉端点后不再出现 MinMax');
ok(bare.indexOf('C(-9)') < 0, '关掉段标签后不再出现 C(-9)');
ok(bare.indexOf('<svg') === 0 && bare.indexOf('</svg>') > 0, '仍然出图');
ok(Array.from(bare.matchAll(/<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)"/g))
  .filter((m) => +m[4] > 12 && +m[4] < 200).length === 14, '色块数不变');

/* ---- 全正数据：不画负侧，也不崩 ---- */
const allPos = [['name', 'v'], ['a', 3], ['b', 5]];
const dp = P.parse(allPos);
ok(dp.xMin === 0, '全正数据横轴左端 0');
const svgP = P.render(dp, P.DEFAULT_STYLE);
ok(svgP.indexOf('MinMax: 8') > 0, '全正时只写右端 MinMax: 8');
ok(svgP.indexOf('MinMax: 0') < 0, '不写 0 的端点');

/* ---- 全负数据 ---- */
const allNeg = [['name', 'v'], ['a', -3], ['b', -5]];
const dn = P.parse(allNeg);
ok(dn.xMax === 0, '全负数据横轴右端 0');
ok(P.render(dn, P.DEFAULT_STYLE).indexOf('MinMax: -8') > 0, '全负时只写左端 -8');

/* ---- 边界 ---- */
let e1 = ''; try { P.parse([['name']]); } catch (err) { e1 = err.message; }
ok(/至少/.test(e1), '只有表头会报错：' + e1);
let e2 = ''; try { P.parse([['name', 'x'], ['a', 'b'], ['c', 'd']]); } catch (err) { e2 = err.message; }
ok(/数值列/.test(e2), '无数值列会报错：' + e2);
let e3 = ''; try { P.parse([['name', 'v'], ['a', 0], ['b', 0]]); } catch (err) { e3 = err.message; }
ok(/都是 0/.test(e3), '全 0 会报错：' + e3);
const dSkip = P.parse([['name', 'v'], ['', 5], ['a', 'x'], ['b', 2]]);
ok(dSkip.skipped === 2 && dSkip.nNames === 1, '空名与非数值行被跳过');

/* ---- 富集数据 ---- */
const dn2 = P.parse(demo.nes);
ok(dn2.nSeries === 2 && dn2.nNames === 12, 'NES 示例 12 条通路 × 2 组');
ok(close(dn2.series[0].negSum + dn2.series[0].posSum, demo.nes.slice(1).reduce((a, r) => a + r[1], 0)), '负合计 + 正合计 = 该列总和');

/* ---- CSV ---- */
const csv = P.toCsv(d);
const lines = csv.split('\n');
ok(lines[0] === 'category,value1,value2', 'CSV 表头，实际 ' + lines[0]);
ok(lines[1] === 'A,15,15', 'CSV 第一行数据');
ok(lines[7] === 'G,-1,1', 'CSV 最后一行数据');
ok(csv.indexOf('neg_sum,pos_sum') > 0 || csv.indexOf('series,neg_sum,pos_sum') > 0, 'CSV 带合计附表');
ok(P.toCsv(d).indexOf('-19') > 0, 'CSV 里写出负合计');

/* ---- 取色 ---- */
ok(P.isDark('#1E7BF0') === true && P.isDark('#FFFFFF') === false, '深浅判断');
ok(P.shade('#1E7BF0', 0.2) !== '#1E7BF0' && /^#[0-9a-f]{6}$/.test(P.shade('#1E7BF0', 0.2)), '明度调整输出合法色值');

console.log('\n力圈内核自检：' + pass + ' 通过 / ' + fail + ' 失败');
process.exit(fail ? 1 : 0);
