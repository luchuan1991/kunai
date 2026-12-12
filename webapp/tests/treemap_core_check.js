/* 矩形树图内核离线自检
 * 用法：node webapp/tests/treemap_core_check.js
 *
 * 重点验：
 *   ① 面积是否严格正比于数值（这是这张图的唯一尺度，错一点就全错）；
 *   ② 矩形是否互不重叠、不越界（树图最容易出这种错）；
 *   ③ 标签占比口径（占本组 vs 占总体）。
 */
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const win = {};
new Function('window', fs.readFileSync(path.join(ROOT, 'static/tools/treemap/treemap_core.js'), 'utf8'))(win);
const TRM = win.TRM;

const demo = JSON.parse(fs.readFileSync(path.join(ROOT, 'static/tools/treemap/demo_data.json'), 'utf8'));
const data = TRM.parse(demo.rows);
const t0 = Date.now();
const svg = TRM.render(data, TRM.DEFAULT_STYLE);
const ms = Date.now() - t0;

let pass = 0, fail = 0;
function check(name, cond, detail) {
  if (cond) { pass++; console.log('  ✓ ' + name + (detail ? ' — ' + detail : '')); }
  else { fail++; console.log('  ✗ ' + name + (detail ? ' — ' + detail : '')); }
}
const count = (re, s) => ((s || svg).match(re) || []).length;
function rects(s) {
  return [...(s || svg).matchAll(/<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)" fill="(#[0-9A-Fa-f]{6})"/g)]
    .map((m) => ({ x: +m[1], y: +m[2], w: +m[3], h: +m[4], fill: m[5] }));
}
function texts(s) {
  return [...(s || svg).matchAll(/<text[^>]*>([^<]*)<\/text>/g)].map((m) => m[1]);
}

console.log('【解析】');
check('4 个分组', data.nGroup === 4 && data.groups.map((g) => g.name).join('') === 'ABCD',
  data.groups.map((g) => g.name).join(','));
check('15 个子项', data.nItem === 15, String(data.nItem));
check('合计 16', data.total === 16, String(data.total));
check('各组合计 A7 / B3 / C3 / D3',
  data.groups.map((g) => g.total).join(',') === '7,3,3,3', data.groups.map((g) => g.total).join(','));
check('组内按数值降序（A 组 a2=2 排第一）',
  data.groups[0].items[0].name === 'a2' && data.groups[0].items[0].value === 2,
  data.groups[0].items.map((i) => i.name + '=' + i.value).join(','));
check('无跳过行', data.skipped === 0);

console.log('\n【一级：分组面积正比】');
const rs = rects().slice(1);   /* 去掉背景 */
const gRect = data.rects;
check('4 个分组矩形', gRect.length === 4, gRect.length + ' 个');
const areaTot = gRect.reduce((s, r) => s + r.w * r.h, 0);
gRect.forEach((r, i) => {
  const share = (r.w * r.h) / areaTot;
  const want = data.groups[i].total / data.total;
  check('组 ' + r.name + ' 面积占比 = ' + (want * 100).toFixed(2) + '%',
    Math.abs(share - want) < 0.002, (share * 100).toFixed(2) + '%');
});
check('A 组宽 ≈ 画布宽 × 7/16（43.75%）',
  Math.abs(gRect[0].w / (gRect[0].w + gRect[1].w) - 7 / 16) < 0.02,
  (gRect[0].w / (gRect[0].w + gRect[1].w) * 100).toFixed(1) + '%');

console.log('\n【矩形不重叠、不越界】');
/* 只取子块（同色、面积小）与分组块，两两比较 */
const all = rs.filter((r) => r.w > 0.5 && r.h > 0.5);
/* 只比同级：分组块互相、子块互相。子块本来就在父块内部，跟父块比一定"重叠" */
const isGroup = (r) => gRect.some((g) => Math.abs(g.x - r.x) < 0.01 && Math.abs(g.y - r.y) < 0.01);
const pairsOverlap = (arr) => {
  let n = 0;
  for (let i = 0; i < arr.length; i++) {
    for (let j = i + 1; j < arr.length; j++) {
      const a = arr[i], b = arr[j];
      const ox = Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x);
      const oy = Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y);
      if (ox > 0.5 && oy > 0.5) n++;
    }
  }
  return n;
};
check('分组块互不重叠', pairsOverlap(all.filter(isGroup)) === 0,
  pairsOverlap(all.filter(isGroup)) + ' 对');
check('子块互不重叠', pairsOverlap(all.filter((r) => !isGroup(r))) === 0,
  pairsOverlap(all.filter((r) => !isGroup(r))) + ' 对');
check('全部落在画布内',
  all.every((r) => r.x >= -0.01 && r.y >= -0.01 && r.x + r.w <= 900.01 && r.y + r.h <= 520.01),
  '共 ' + all.length + ' 个矩形');
/* 子块面积之和 = 分组面积（没有漏掉也没多出来） */
const childArea = all.filter((r) => !gRect.some((g) => Math.abs(g.x - r.x) < 0.01 && Math.abs(g.y - r.y) < 0.01))
  .reduce((s, r) => s + r.w * r.h, 0);
const gArea = gRect.reduce((s, r) => s + r.w * r.h, 0);
check('子块面积之和 ≈ 分组面积（无遗漏/重复）',
  Math.abs(childArea / gArea - 1) < 0.12, (childArea / gArea * 100).toFixed(1) + '%');

console.log('\n【标签与占比口径】');
const tx = texts();
check('4 个分组标签（A: 7 …）',
  ['A: 7', 'B: 3', 'C: 3', 'D: 3'].every((v) => tx.includes(v)),
  ['A: 7', 'B: 3', 'C: 3', 'D: 3'].filter((v) => !tx.includes(v)).join('|') || '齐全');
check('子块标签带数值与占本组比例（a2: 2 (28.6%)）',
  tx.includes('a2: 2 (28.6%)'), tx.find((t) => t.startsWith('a2')) || '无');
check('a1 显示 14.3%（1/7）', tx.includes('a1: 1 (14.3%)'), tx.find((t) => t.startsWith('a1')) || '无');
check('b1 显示 33.3%（1/3，占本组）', tx.includes('b1: 1 (33.3%)'), tx.find((t) => t.startsWith('b1')) || '无');
const totalBase = TRM.render(TRM.parse(demo.rows), Object.assign({}, TRM.DEFAULT_STYLE, { pctBase: 'total' }));
check('切到占总体 → a2 变 12.5%、b1 变 6.3%（1/16=6.25%）',
  texts(totalBase).includes('a2: 2 (12.5%)') && texts(totalBase).includes('b1: 1 (6.3%)'),
  texts(totalBase).find((t) => t.startsWith('a2')));
const noLab = TRM.render(TRM.parse(demo.rows), Object.assign({}, TRM.DEFAULT_STYLE, { childLabel: false, groupLabel: false }));
check('关标签后没有文字', count(/<text /g, noLab) === 0, count(/<text /g, noLab) + ' 条');
const noPct = TRM.render(TRM.parse(demo.rows), Object.assign({}, TRM.DEFAULT_STYLE, { showPct: false }));
check('关占比后标签只剩「名称: 值」', texts(noPct).includes('a2: 2'), texts(noPct).find((t) => t.startsWith('a2')));

console.log('\n【颜色与边框】');
check('四组用原图配色（蓝/紫/深红/棕）',
  ['#126AF2', '#9100AF', '#672430', '#835F4E'].every((c) => svg.includes(c)));
check('子块与分组同色（组内不换色）',
  (() => {
    const inA = rs.filter((r) => Math.abs(r.x - gRect[0].x) < 0.01).map((r) => r.fill);
    return new Set(inA).size === 1 && inA[0] === '#126AF2';
  })());
check('白色分隔线宽 2', svg.includes('stroke="#FFFFFF" stroke-width="2"'));
const custom = TRM.render(TRM.parse(demo.rows), Object.assign({}, TRM.DEFAULT_STYLE, { colors: ['#111111'] }));
check('逐分组自定义色生效', custom.includes('#111111'));
const thin = TRM.render(TRM.parse(demo.rows), Object.assign({}, TRM.DEFAULT_STYLE, { borderWidth: 0 }));
check('分隔线宽 0 时不画描边', !thin.includes('stroke-width="0"'));

console.log('\n【容错与参数】');
const dirty = TRM.parse([
  ['group', 'name', 'value'],
  ['A', 'x', 3], ['A', 'y', 0], ['A', 'z', -2], ['A', 'w', 'NA'], ['', 'q', 1], ['B', 'p', 4],
]);
check('0 / 负值 / 非数值 / 空分组各跳过（共 4 行）',
  dirty.skipped === 4 && dirty.nItem === 2, 'nItem=' + dirty.nItem + ' skipped=' + dirty.skipped);
check('跳过非正值后合计仍正确（3+4=7）', dirty.total === 7, String(dirty.total));
const noHead = TRM.parse([['A', 'x', 2], ['B', 'y', 3]]);
check('无表头也能读', noHead.nGroup === 2 && noHead.total === 5, noHead.nGroup + '/' + noHead.total);
check('空数据不抛错并给提示', TRM.render(TRM.parse([]), TRM.DEFAULT_STYLE).includes('没有可画的数据'));
check('标题写进 SVG',
  TRM.render(TRM.parse(demo.rows), Object.assign({}, TRM.DEFAULT_STYLE, { titleText: '各组合成' })).includes('各组合成'));
const big = TRM.render(TRM.parse(demo.rows), Object.assign({}, TRM.DEFAULT_STYLE, { width: 600, height: 300 }));
check('画布尺寸跟随参数', big.startsWith('<svg xmlns="http://www.w3.org/2000/svg" width="600" height="300"'));
check('白底', svg.includes('fill="#FFFFFF"'));

console.log('\n【导出】');
const csv = TRM.toCsv(data).split('\n');
check('CSV 16 行（表头 + 15 子项）', csv.length === 16, csv.length + ' 行');
check('CSV 表头 group,name,value', csv[0] === 'group,name,value', csv[0]);
check('CSV 首行 A,a2,2（组内已降序）', csv[1] === 'A,a2,2', csv[1]);

console.log('\n渲染用时 ' + ms + ' ms');
console.log('\n' + (fail === 0 ? '全部通过 ' : '有失败 ') + pass + '/' + (pass + fail));
process.exit(fail === 0 ? 0 : 1);
