/* 成比例面积图内核离线自检
 * 用法：node webapp/tests/proparea_core_check.js
 *
 * 重点验三件事：
 *   ① 尺寸口径（半径线性 vs 面积正比）—— 这是这张图的读图前提，错一位就全错；
 *   ② 圆形/矩形切换后几何是否一致；
 *   ③ 脏数据（负值、非数值、空名、0）不炸且有计数。
 */
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const win = {};
new Function('window', fs.readFileSync(path.join(ROOT, 'static/tools/proparea/proparea_core.js'), 'utf8'))(win);
const PPA = win.PPA;

const demo = JSON.parse(fs.readFileSync(path.join(ROOT, 'static/tools/proparea/demo_data.json'), 'utf8'));
const data = PPA.parse(demo.rows);
const t0 = Date.now();
const svg = PPA.render(data, PPA.DEFAULT_STYLE);
const ms = Date.now() - t0;

let pass = 0, fail = 0;
function check(name, cond, detail) {
  if (cond) { pass++; console.log('  ✓ ' + name + (detail ? ' — ' + detail : '')); }
  else { fail++; console.log('  ✗ ' + name + (detail ? ' — ' + detail : '')); }
}
const count = (re, s) => ((s || svg).match(re) || []).length;

/* 取所有数据圆（有 cx/cy/r 且带填充色） */
function circles(s) {
  return [...(s || svg).matchAll(/<circle cx="([\d.]+)" cy="([\d.]+)" r="([\d.]+)" fill="(#[0-9A-Fa-f]{6})"/g)]
    .map((m) => ({ x: +m[1], y: +m[2], r: +m[3], fill: m[4] }));
}
function texts(s) {
  return [...(s || svg).matchAll(/<text x="([\d.]+)" y="([\d.]+)"[^>]*>([^<]*)<\/text>/g)]
    .map((m) => ({ x: +m[1], y: +m[2], t: m[3] }));
}

console.log('【解析】');
check('平台两行转置格式被识别', data.layout === 'transposed', data.layout);
check('5 个图形 geneA~geneE', data.n === 5 && data.items.map((i) => i.name).join(',') === 'geneA,geneB,geneC,geneD,geneE',
  data.items.map((i) => i.name).join(','));
check('数值 10/4/9/16/25', data.items.map((i) => i.value).join(',') === '10,4,9,16,25',
  data.items.map((i) => i.value).join(','));
check('最大 25 最小 4', data.vmax === 25 && data.vmin === 4, data.vmin + '~' + data.vmax);
check('无跳过项', data.skipped === 0, String(data.skipped));

console.log('\n【尺寸口径：半径线性（原图）】');
const cs = circles();
const rA = data.items[0].r, rB = data.items[1].r, rE = data.items[4].r;
check('圆的数量 = 5', cs.length === 5, cs.length + ' 个');
check('r_E / r_A = 2.500（= 25/10，与截图 40/16 同值）', Math.abs(rE / rA - 2.5) < 1e-6,
  (rE / rA).toFixed(4));
check('r 与数值严格成正比（过原点）', data.items.every((it) => Math.abs(it.r / it.value - rA / 10) < 1e-6),
  'r/v = ' + (rA / 10).toFixed(4));
check('geneB（4）最小', data.items.every((it) => it.r >= rB - 1e-9) && rB < rA, 'r_B=' + rB.toFixed(2));
check('半径为像素内的正整数尺度', rE > 10 && rE < 200, rE.toFixed(2));

console.log('\n【面积正比模式】');
const areaSvg = PPA.render(data, Object.assign({}, PPA.DEFAULT_STYLE, { scaleMode: 'area' }));
const areaData = PPA.parse(demo.rows);
PPA.render(areaData, Object.assign({}, PPA.DEFAULT_STYLE, { scaleMode: 'area' }));
check('切到 area 后 r_E / r_A = √2.5 = 1.5811',
  Math.abs(areaData.items[4].r / areaData.items[0].r - Math.sqrt(2.5)) < 1e-6,
  (areaData.items[4].r / areaData.items[0].r).toFixed(4));
check('area 模式下面积之比 = 数值之比',
  Math.abs(Math.pow(areaData.items[4].r, 2) / Math.pow(areaData.items[0].r, 2) - 2.5) < 1e-6,
  (Math.pow(areaData.items[4].r, 2) / Math.pow(areaData.items[0].r, 2)).toFixed(3));
check('area 模式标记进 data', areaData.scaleMode === 'area', areaData.scaleMode);

console.log('\n【排布与标签】');
check('5 个圆心 y 完全相同（同一水平线）', new Set(cs.map((c) => c.y.toFixed(2))).size === 1,
  cs.map((c) => c.y.toFixed(1)).join(','));
const gaps = cs.slice(1).map((c, i) => c.x - cs[i].x);
check('圆心等距（最大最小间距一致）',
  Math.max(...gaps) - Math.min(...gaps) < 1e-6, gaps.map((g) => g.toFixed(1)).join(','));
const txs = texts();
check('5 条名称标签', txs.length === 5, txs.length + ' 条');
check('标签内容 geneA…geneE', txs.map((t) => t.t).join(',') === 'geneA,geneB,geneC,geneD,geneE',
  txs.map((t) => t.t).join(','));
check('标签横向对齐各圆心',
  txs.every((t, i) => Math.abs(t.x - cs[i].x) < 0.51), '逐项对齐');
const topY = Math.min(...cs.map((c) => c.y - c.r));
check('标签基线在最大圆上沿之上', txs[0].y < topY, 'labelY=' + txs[0].y.toFixed(1) + ' top=' + topY.toFixed(1));
check('标签与最大圆间距 ≈ labelGap（10±6）',
  Math.abs((topY - txs[0].y) - PPA.DEFAULT_STYLE.labelGap) < 6,
  (topY - txs[0].y).toFixed(1) + ' px');

console.log('\n【图形形状：圆形 / 矩形】');
const rectSvg = PPA.render(PPA.parse(demo.rows), Object.assign({}, PPA.DEFAULT_STYLE, { shape: 'rect' }));
const rd = PPA.parse(demo.rows);
PPA.render(rd, Object.assign({}, PPA.DEFAULT_STYLE, { shape: 'rect' }));
const rects = [...rectSvg.matchAll(/<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)" fill="(#[0-9A-Fa-f]{6})"/g)]
  .map((m) => ({ w: +m[3], h: +m[4], fill: m[5] }))
  .filter((r) => r.fill !== '#FFFFFF');   /* 背景矩形不是数据块 */
check('矩形模式出 5 个正方形', rects.length === 5 && rects.every((r) => Math.abs(r.w - r.h) < 1e-6),
  rects.length + ' 个');
check('矩形宽 = 2×半径（与圆形同一尺寸规则）',
  Math.abs(rects[4].w - 2 * rd.items[4].r) < 0.02,
  rects[4].w.toFixed(2) + ' vs ' + (2 * rd.items[4].r).toFixed(2));
check('矩形模式下不再有数据圆', count(/<circle cx="[\d.]+" cy="[\d.]+" r="[\d.]+" fill="#/g, rectSvg) === 0);
check('矩形模式标记进 data', rd.shape === 'rect', rd.shape);
const roundSvg = PPA.render(PPA.parse(demo.rows), Object.assign({}, PPA.DEFAULT_STYLE, { shape: 'rect', rectCorner: 8 }));
check('矩形圆角参数生效', roundSvg.includes('rx="'));

console.log('\n【配色】');
check('原图五色（蓝/黑/紫/品红/红）',
  cs.map((c) => c.fill).join(',') === '#2E2EFE,#000000,#7401DF,#FE2EF7,#DF0101',
  cs.map((c) => c.fill).join(','));
const singleSvg = PPA.render(PPA.parse(demo.rows), Object.assign({}, PPA.DEFAULT_STYLE, { colorMode: 'single', singleColor: '#123456' }));
check('统一色模式只有一个颜色',
  new Set([...singleSvg.matchAll(/<circle[^>]*fill="(#[0-9A-Fa-f]{6})"/g)].map((m) => m[1])).size === 1
  && singleSvg.includes('#123456'));
check('tab10 配色第 1 色 = #1F77B4',
  PPA.render(PPA.parse(demo.rows), Object.assign({}, PPA.DEFAULT_STYLE, { palette: 'tab10' })).includes('#1F77B4'));

console.log('\n【脏数据与容错】');
const dirty = PPA.parse([
  ['name', 'a', 'b', 'c', 'd'],
  ['value', 5, -3, 'NA', ''],
]);
check('负值 / 非数值 / 空值被跳过（3 个）', dirty.skipped === 3 && dirty.n === 1,
  'n=' + dirty.n + ' skipped=' + dirty.skipped);
check('跳过负值后 vmax 仍正确', dirty.vmax === 5, String(dirty.vmax));
const zero = PPA.parse([['name', 'x', 'y'], ['value', 0, 8]]);
const zeroSvg = PPA.render(zero, PPA.DEFAULT_STYLE);
const zc = circles(zeroSvg);
check('数值 0 不画图形（只剩 1 个圆）', zc.length === 1, zc.length + ' 个圆');
check('数值 0 的标签仍然在（不会凭空消失）',
  count(/<text /g, zeroSvg) === 2, count(/<text /g, zeroSvg) + ' 条标签');
const tiny = PPA.parse([['name', 'x', 'y'], ['value', 0.4, 8]]);
PPA.render(tiny, PPA.DEFAULT_STYLE);
check('极小非零值走最小半径兜底', tiny.items[0].r >= 1.3, tiny.items[0].r.toFixed(2));
const longFmt = PPA.parse([['name', 'value'], ['alpha', 3], ['beta', 12], ['gamma', 6]]);
check('长表 name,value 被识别', longFmt.layout === 'long' && longFmt.n === 3,
  longFmt.layout + '/' + longFmt.n);
const noHead = PPA.parse([['alpha', 3], ['beta', 12]]);
check('长表无表头也能读', noHead.layout === 'long' && noHead.n === 2, String(noHead.n));
const empty = PPA.parse([['name', 'value']]);
const emptySvg = PPA.render(empty, PPA.DEFAULT_STYLE);
check('空数据不抛错并给提示', emptySvg.includes('没有可画的数据') && empty.n === 0);

console.log('\n【参数联动】');
const big = PPA.parse(demo.rows);
PPA.render(big, Object.assign({}, PPA.DEFAULT_STYLE, { sizeScale: 2 }));
check('sizeScale=2 时半径翻倍', Math.abs(big.items[4].r - rE * 2) < 0.01, big.items[4].r.toFixed(2));
const noLab = PPA.render(PPA.parse(demo.rows), Object.assign({}, PPA.DEFAULT_STYLE, { label: false }));
check('关标签后没有文字', count(/<text /g, noLab) === 0);
const withTitle = PPA.render(PPA.parse(demo.rows), Object.assign({}, PPA.DEFAULT_STYLE, { titleText: '基因表达量' }));
check('标题写进 SVG', withTitle.includes('基因表达量'));
const nv = PPA.render(PPA.parse(demo.rows), Object.assign({}, PPA.DEFAULT_STYLE, { labelMode: 'nameValue' }));
check('nameValue 模式带数值', nv.includes('geneE (25)'));
const sized = PPA.render(PPA.parse(demo.rows), Object.assign({}, PPA.DEFAULT_STYLE, { width: 600, height: 300 }));
check('画布尺寸跟随参数', sized.startsWith('<svg xmlns="http://www.w3.org/2000/svg" width="600" height="300"'));
check('白底无 alpha 通道', svg.includes('fill="#FFFFFF"') && !svg.includes('opacity='));
check('无坐标轴/网格（原图如此）', count(/<line /g) === 0);

console.log('\n【导出】');
const csv = PPA.toCsv(data).split('\n');
check('CSV 6 行（表头 + 5 项）', csv.length === 6, csv.length + ' 行');
check('CSV 表头 name,value,radius,share', csv[0] === 'name,value,radius,share', csv[0]);
check('CSV 首项 geneA,10,…', csv[1].startsWith('geneA,10,'), csv[1]);
check('占比合计 = 1（10+4+9+16+25=64）',
  Math.abs(csv.slice(1).reduce((s, l) => s + +l.split(',')[3], 0) - 1) < 1e-3,
  csv.slice(1).map((l) => l.split(',')[3]).join('+'));

console.log('\n渲染用时 ' + ms + ' ms');
console.log('\n' + (fail === 0 ? '全部通过 ' : '有失败 ') + pass + '/' + (pass + fail));
process.exit(fail === 0 ? 0 : 1);
