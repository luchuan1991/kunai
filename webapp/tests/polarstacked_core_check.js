/* polar_stacked 内核离线自检：node tests/polarstacked_core_check.js */
const fs = require('fs');
const path = require('path');

const CORE = path.join(__dirname, '..', 'static', 'tools', 'polarstacked', 'polarstacked_core.js');
const win = {};
new Function('window', fs.readFileSync(CORE, 'utf8'))(win);
const P = win.PSD;
const demo = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'static', 'tools', 'polarstacked', 'demo_data.json'), 'utf8'));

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
ok(d.nCat === 12, '12 个类别，实际 ' + d.nCat);
ok(d.nSeries === 6, '6 个系列，实际 ' + d.nSeries);
ok(d.cols.join(',') === 'A,B,C,D,E,F', '系列名取自表头 A~F，实际 ' + d.cols.join(','));
ok(d.maxTotal === 1844, '最大合计 1844（D03），实际 ' + d.maxTotal);
ok(d.skipped === 0, '示例无脏行，实际跳过 ' + d.skipped);
const d03 = d.cats.filter((c) => c.name === 'D03')[0];
ok(d03 && d03.total === 1844, 'D03 合计 1844');
ok(d03.segs.map((s) => s.v).join(',') === '194,367,543,451,222,67', 'D03 六段值逐个对上，实际 ' + d03.segs.map((s) => s.v).join(','));

/* ---- 2. 轴 ---- */
ok(ax.axisMax === 1844, '轴顶 = 最大合计 1844，实际 ' + ax.axisMax);
ok(ax.step === 300, '步长 300，实际 ' + ax.step);
ok(ax.ticks.join(',') === '0,300,600,900,1200,1500,1800', '7 道刻度 0…1,800，实际 ' + ax.ticks.join(','));
ok(P.fmtNum(1200) === '1,200', '千分位 1,200，实际 ' + P.fmtNum(1200));

/* ---- 3. 几何：路径与半径 ---- */
const paths = Array.from(svg.matchAll(/<path d="([^"]+)" fill="(#[0-9A-F]{6})" stroke="#FFFFFF"[^>]*><title>([^<]*)</g));
ok(paths.length === 72, '12 格 × 6 段 = 72 个扇块，实际 ' + paths.length);

const radii = (dd) => Array.from(dd.matchAll(/A([\d.]+) ([\d.]+) 0/g)).map((m) => +m[1]);
const spine = /cy="([\d.]+)" r="([\d.]+)" fill="none" stroke="#C9C9C9"[^>]*$/.exec(svg);
const circles = Array.from(svg.matchAll(/<circle cx="([\d.]+)" cy="([\d.]+)" r="([\d.]+)" fill="none"/g))
  .map((m) => ({ cx: +m[1], cy: +m[2], r: +m[3] }));
const Rmax = Math.max.apply(null, circles.map((c) => c.r));
const cx = circles[0].cx, cy = circles[0].cy;

const d03paths = paths.filter((m) => /^D03 · /.test(m[3]));
ok(d03paths.length === 6, 'D03 有 6 段，实际 ' + d03paths.length);
const lastSeg = d03paths[d03paths.length - 1];
const outer = radii(lastSeg[1])[0];
ok(Math.abs(outer - Rmax) < 0.6, '最高那根（D03）顶到最外圈 ' + Rmax.toFixed(1) + '，实际 ' + outer.toFixed(1));

/* 第一段内径 = 孔半径 */
const firstAll = paths.filter((m) => /^A03 · A：/.test(m[3]))[0];
const inR = radii(firstAll[1])[1];
const holeExpect = Rmax * 0.26;
ok(Math.abs(inR - holeExpect) < 1.2, '最内段从孔边起（孔半径 ' + holeExpect.toFixed(1) + '），实际 ' + inR.toFixed(1));

/* 分段累积：A03 = 66,124,256,302,165,51，检查第 3 段的起止半径 */
const a03 = [];
['A', 'B', 'C', 'D', 'E', 'F'].forEach((col) => {
  const m = paths.filter((p2) => p2[3].indexOf('A03 · ' + col + '：') === 0)[0];
  if (m) { const r = radii(m[1]); a03.push({ col, r0: r[1], r1: r[0] }); }
});
ok(a03.length === 6, 'A03 六段都画出来了，实际 ' + a03.length);
let contOK = true;
for (let i = 1; i < a03.length; i++) if (Math.abs(a03[i].r0 - a03[i - 1].r1) > 0.02) contOK = false;
ok(contOK, '六段首尾相接（由内往外累计）');
const scale = (Rmax - inR) / 1844;
const segLen = a03[2].r1 - a03[2].r0;
ok(Math.abs(segLen - 256 * scale) < 1.2, 'C 段（256）长度按比例 ' + (256 * scale).toFixed(1) + '，实际 ' + segLen.toFixed(1));

/* ---- 4. 刻度文字：落在孔边、竖排、右对齐 ---- */
const texts = Array.from(svg.matchAll(/<text([^>]*)>([^<]*)<\/text>/g)).map((m) => ({ a: m[1], t: m[2] }));
const tickTexts = texts.filter((t) => /text-anchor="end"/.test(t.a) && /stroke="#FFFFFF"/.test(t.a));
ok(tickTexts.length === 7, '7 个刻度文字（带白描边、右对齐），实际 ' + tickTexts.length);
ok(tickTexts.map((t) => t.t).join(',') === '0,300,600,900,1,200,1,500,1,800', '刻度文字 0…1,800，实际 ' + tickTexts.map((t) => t.t).join(','));
const zeroY = +/ y="([\d.]+)"/.exec(tickTexts[0].a)[1];
ok(Math.abs(zeroY - (cy - inR) - 4) < 8, '0 刻度就在孔边（y≈' + (cy - inR).toFixed(1) + '），实际 ' + zeroY.toFixed(1));

/* ---- 5. 类别名在接缝上 ---- */
const catTexts = texts.filter((t) => /^[ABCD]0\d$/.test(t.t));
ok(catTexts.length === 12, '12 个类别名，实际 ' + catTexts.length);
const firstCatX = +/ x="([\d.]+)"/.exec(catTexts[0].a)[1];
ok(Math.abs(firstCatX - cx) < 1, '第一个类别名压在 12 点那条缝上（x≈' + cx + '），实际 ' + firstCatX.toFixed(1));
const leaders = (svg.match(/<line x1=/g) || []).length;
ok(leaders === 12, '12 根标签引线，实际 ' + leaders);

/* ---- 6. 图例在孔里 ---- */
const swatches = Array.from(svg.matchAll(/<rect x="([\d.]+)" y="([\d.]+)" width="11" height="11" rx="1.6" fill="(#[0-9A-F]{6})"/g))
  .map((m) => ({ x: +m[1], y: +m[2], c: m[3] }));
ok(swatches.length === 6, '6 个图例色块，实际 ' + swatches.length);
ok(swatches.map((s2) => s2.c).join(',') === '#FC04FD,#DE98BA,#C24BD4,#E4322D,#C8D834,#AB7B85',
  '图例色逐块等于实测值，实际 ' + swatches.map((s2) => s2.c).join(','));
const inside = swatches.every((s2) => Math.hypot(s2.x + 5.5 - cx, s2.y + 5.5 - cy) < inR * 1.05);
ok(inside, '六个色块都落在中心孔里');
const legendNames = swatches.map((s2, i) => texts.filter((t) => /fill="#2A2F3A"/.test(t.a))[i]);
ok(texts.filter((t) => /fill="#2A2F3A"/.test(t.a)).length === 6, '图例文字 6 条（用表头 A~F）');

/* ---- 7. 开关 ---- */
const noGrid = P.render(d, Object.assign({}, P.DEFAULT_STYLE, { grid: false }));
ok((noGrid.match(/stroke="#C9C9C9"/g) || []).length === 1, '关掉同心圆后只剩最外圈');
const rightLeg = P.render(d, Object.assign({}, P.DEFAULT_STYLE, { legend: 'right', legendTitle: '系列' }));
ok(rightLeg.indexOf('>系列<') >= 0, '图例移到右侧时显示图例标题');
const rightSw = Array.from(rightLeg.matchAll(/<rect x="([\d.]+)" y="([\d.]+)" width="11" height="11"/g)).map((m) => +m[1]);
ok(rightSw.length === 6 && Math.min.apply(null, rightSw) > cx + inR, '右侧图例的色块都在孔外');
const noLeg = P.render(d, Object.assign({}, P.DEFAULT_STYLE, { legend: 'none' }));
ok(noLeg.indexOf('rx="1.6"') < 0, '不显示图例时没有色块');

const withVal = P.render(d, Object.assign({}, P.DEFAULT_STYLE, { showValue: true }));
ok(withVal.indexOf('>543<') >= 0, '段内写数值后出现 543（D03 的 C 段）');
ok(svg.indexOf('>543<') < 0, '默认不写段内数值');

const rot = P.render(d, Object.assign({}, P.DEFAULT_STYLE, { startDeg: 180 }));
ok(rot !== svg, '起点改 180° 后几何变了');
const ccw = P.render(d, Object.assign({}, P.DEFAULT_STYLE, { clockwise: false }));
ok(ccw !== svg, '逆时针出图不同');
const bigHole = P.render(d, Object.assign({}, P.DEFAULT_STYLE, { holeR: 0.4 }));
const bhR = Math.min.apply(null, radii(Array.from(bigHole.matchAll(/<path d="([^"]+)" fill="#FC04FD"/g))[0][1]));
ok(bhR > inR * 1.4, '孔占比调到 0.4 后内径变大（' + bhR.toFixed(1) + ' > ' + (inR * 1.4).toFixed(1) + '）');

/* ---- 8. 手填轴顶 / 步长 ---- */
const man = P.axisOf(d, Object.assign({}, P.DEFAULT_STYLE, { axisMax: 2500, axisStep: 500 }));
ok(man.axisMax === 2500 && man.ticks.join(',') === '0,500,1000,1500,2000,2500',
  '手填轴顶 2500 / 步长 500 → 6 道刻度，实际 ' + man.ticks.join(','));
const manualSvg = P.render(d, Object.assign({}, P.DEFAULT_STYLE, { axisMax: 2500 }));
const manOuter = radii(paths && manualSvg.match(/<path d="([^"]+)" fill="#FC04FD"/)[1]);
ok(manOuter[0] < Rmax, '轴顶拉大到 2500 后柱子变短（最大半径 ' + manOuter[0].toFixed(1) + ' < ' + Rmax.toFixed(1) + '）');

/* ---- 9. 脏数据 / 无表头 / 空表 ---- */
const dirty = P.parse([['Sample', 'A', 'B', 'C'],
  ['S1', 10, 20, 'NA'], ['', 1, 2, 3], ['S2', 'x', 'y', 'z'], ['S3', -5, 8, 2]]);
ok(dirty.nCat === 2, '空类别整行跳、全非数值跳过 → 剩 2 个类别，实际 ' + dirty.nCat);
ok(dirty.skipped === 2, '跳过 2 行，实际 ' + dirty.skipped);
ok(dirty.cats[1].segs[0].v === 0, '负值按 0 处理');
const noHead = P.parse([[ 'X1', 3, 4], ['X2', 5, 6]]);
ok(noHead.cols.join(',') === '系列1,系列2', '无表头时列名按系列序号叫 系列1/系列2，实际 ' + noHead.cols.join(','));
let threw = false;
try { P.parse([]); } catch (e) { threw = true; }
ok(threw, '空表会报错');
let threw2 = false;
try { P.parse([['x', 1], ['a', 2]]); } catch (e) { threw2 = true; }
ok(threw2, '只有 2 列时报「至少要 3 列」');
const dup = P.parse([['Sample', 'A', 'B'], ['S1', 1, 2], ['S1', 3, 4]]);
ok(dup.nCat === 1 && dup.cats[0].total === 10, '同名行合并（合计 10），实际 ' + (dup.cats[0] && dup.cats[0].total));

/* ---- 10. CSV ---- */
const csv = P.toCsv(d).split('\n');
ok(csv.length === 13, 'CSV 13 行（表头 + 12），实际 ' + csv.length);
ok(csv[0].indexOf('类别,A,B,C,D,E,F') >= 0, 'CSV 表头，实际 ' + csv[0]);
ok(csv.indexOf('D03,194,367,543,451,222,67') > 0, 'CSV 里 D03 那行数值对得上');

/* ---- 11. 尺寸与缩放 ---- */
const small = P.render(d, Object.assign({}, P.DEFAULT_STYLE, { width: 600, height: 480 }));
ok(/width="600" height="480"/.test(small), '画布尺寸参数生效');
const zoom = P.render(d, Object.assign({}, P.DEFAULT_STYLE, { plotScale: 0.8 }));
const zoomR = Math.max.apply(null, Array.from(zoom.matchAll(/r="([\d.]+)" fill="none"/g)).map((m) => +m[1]));
ok(zoomR < Rmax * 0.9, '缩放 0.8 后最外圈变小（' + zoomR.toFixed(1) + '）');

console.log('\n' + pass + '/' + (pass + fail) + ' 通过');
if (fail) process.exit(1);
