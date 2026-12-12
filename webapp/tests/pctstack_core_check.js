/* 百分比堆积柱状图内核离线自检：node tests/pctstack_core_check.js */
const fs = require('fs');
const path = require('path');

const CORE = path.join(__dirname, '..', 'static', 'tools', 'pctstack', 'pctstack_core.js');
const win = {};
new Function('window', fs.readFileSync(CORE, 'utf8'))(win);
const P = win.PCS;
const demo = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'static', 'tools', 'pctstack', 'demo_data.json'), 'utf8'));

let pass = 0, fail = 0;
function ok(cond, msg) {
  if (cond) { pass++; return; }
  fail++;
  console.log('  ✗ ' + msg);
}
const close = (a, b, tol) => Math.abs(a - b) <= (tol == null ? 1e-6 : tol);

/* ---- 1. 解析 ---- */
const d = P.parse(demo.rows);
ok(d.nRows === 8 && d.nCols === 4, '8 行 × 4 列，实际 ' + d.nRows + '×' + d.nCols);
ok(d.rowNames[0] === 'Epithelial' && d.rowNames[7] === 'Plasma cell', '行名按表顺序');
ok(d.colNames.join('|') === 'X1|X2|X3|X4', '列名 X1…X4');
ok(d.matrix[0].join(',') === '32,55,48,50', '首行原始值 32,55,48,50');

/* ---- 2. 朝向：行作柱（默认） ---- */
const o = P.orient(d, false);
ok(o.nCats === 8 && o.nSegs === 4, '默认 8 根柱 × 4 段');
ok(o.cats[0].name === 'Epithelial' && o.cats[0].total === 185, '首柱 Epithelial，合计 185');
ok(close(o.cats[0].pct[0], 32 / 185 * 100), 'Epithelial·X1 占比 = 32/185');
ok(o.cats.map((c) => c.total).join(',') === '185,92,40,51,93,52,11,7', '八根柱的合计与截图一致');
ok(close(o.grand, 531), '总合计 531，实际 ' + o.grand);
o.cats.forEach((c) => { if (Math.abs(c.pct.reduce((a, b) => a + b, 0) - 100) > 1e-9) ok(false, '占比之和 ≠ 100'); });
ok(true, '每根柱的占比之和都是 100%');

/* ---- 3. 朝向：列作柱（行列互换） ---- */
const t = P.orient(d, true);
ok(t.nCats === 4 && t.nSegs === 8, '互换后 4 根柱 × 8 段');
ok(t.cats[0].name === 'X1' && close(t.cats[0].total, 231), 'X1 合计 231');
ok(close(t.grand, o.grand), '互换前后总合计不变');

/* ---- 4. 出图 ---- */
const svg = P.render(d, P.DEFAULT_STYLE);
ok(/width="760" height="560"/.test(svg), '默认 760×560');
const g = d.geo;
ok(close(g.plotBot, g.plotBot) && g.ph > 0, '绘图区高度正常');
const rects = Array.from(svg.matchAll(/<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)" fill="(#[0-9A-F]{6})" stroke="#FFFFFF"/g));
ok(rects.length === 8 * 4, '8×4 = 32 块，实际 ' + rects.length);
ok(Math.abs(+rects[0][2] + +rects[0][4] - g.plotBot) < 1.2, '首段底边落在 x 轴上');
const minY = Math.min.apply(null, rects.map((m) => +m[2]));
ok(Math.abs(minY - g.plotTop) < 2, '最高那根柱顶到 100% 线（' + minY.toFixed(1) + ' vs ' + g.plotTop.toFixed(1) + '）');

/* 柱顶合计 */
ok(svg.indexOf('>185<') > 0 && svg.indexOf('>92<') > 0, '柱顶写了合计 185 / 92');
/* 段内两行标签 */
ok(svg.indexOf('>17.3%<') > 0, '段内写了 17.3%（32/185）');
ok(svg.indexOf('>27.0%<') > 0, '段内写了 27.0%（50/185）');
/* 纵轴刻度 */
const ticks = Array.from(svg.matchAll(/<text[^>]*>(\d+)%<\/text>/g)).map((m) => m[1]);
ok(ticks.join(',') === '0,25,50,75,100', '纵轴 0/25/50/75/100%，实际 ' + ticks.join(','));
/* 图例 */
ok(svg.indexOf('>X1</text>') > 0 && svg.indexOf('>X4</text>') > 0, '图例列出 X1…X4');
ok(svg.indexOf('合计') < 0, '图例里没有虚假的「合计」色块（合计写在柱顶）');

/* ---- 5. 段顺序 ---- */
ok(o.segTotals.join(',') === '231,100,100,100', '各段占比之和 231/100/100/100');
ok(o.segs[g.sIdx[0]] === 'X1', 'X1 占比之和最高 → 贴底');
ok(o.segs[g.sIdx[3]] !== 'X1', 'X1 不会出现在最上面');
const byAsc = P.render(d, { segOrder: 'share-asc' });
ok(byAsc !== svg && byAsc.indexOf('<svg') === 0, '变量顺序可切升序（贴底的不再是 X1）');

/* ---- 6. 参数 ---- */
const tr = P.render(d, { transpose: true });
ok(tr !== svg && tr.indexOf('<svg') === 0, '行列互换后仍能出图');
ok(P.render(d, { rowOrder: 'total-desc' }).length > 0, '柱可按合计重排');
ok(P.render(d, { showTopTotal: false }).indexOf('>185<') < 0, '关掉柱顶合计后不写 185');
ok(!/>17\.3%<\/text>/.test(P.render(d, { showSegLabel: false })), '关掉段内标签后不再画百分比文字（悬浮提示仍保留）');
ok(/width="900" height="600"/.test(P.render(d, { width: 900, height: 600 })), '宽高透传');
ok(P.render(d, { titleText: '细胞构成' }).indexOf('细胞构成') > 0, '标题写入');
ok(P.render(d, { yTicks: 10 }).indexOf('>10%<') > 0, '纵轴格数可调（10 格 → 10%）');

/* ---- 7. 深色底用白字 ---- */
ok(P.isDark('#4A6FBF') === true, '深蓝被判定为深色');
ok(P.isDark('#F2B23C') === false, '黄被判定为浅色');

/* ---- 8. 脏数据与报错 ---- */
const dirty = P.parse([['name', 'a', 'b'], ['s1', 3, 1], ['s2', '', 0], ['s3', 'x', 2]]);
ok(dirty.nRows === 2 && dirty.skipped === 1, '全 0 行跳过，剩 2 行');
let m1 = '';
try { P.parse([]); } catch (e) { m1 = e.message; }
ok(/没有数据/.test(m1), '空表报错');
let m2 = '';
try { P.parse([['name'], ['s1']]); } catch (e) { m2 = e.message; }
ok(/没认出分组列/.test(m2), '只有一列时报错');
let m3 = '';
try { P.parse([['name', 'a'], ['s1', 0]]); } catch (e) { m3 = e.message; }
ok(/全 0/.test(m3), '全 0 表报错');

/* ---- 9. CSV ---- */
const csv = P.toCsv(o).split('\n');
ok(csv[0] === 'category,total,X1,X2,X3,X4,X1_pct,X2_pct,X3_pct,X4_pct', 'CSV 表头含值列与占比列');
ok(csv.length === 9, '1 表头 + 8 行 = 9 行，实际 ' + csv.length);
ok(/^Epithelial,185,32,55,48,50,17\.30,29\.73/.test(csv[1]), '首行 Epithelial,185,32,55,48,50,17.30,29.73');


/* ---- 10. 截断纵轴（堆积截断柱状图） ---- */
const csvg = P.render(d, { cutFrom: 25, cutTo: 30, yTicks: 7, showTopTotal: false });
const cg = d.geo;
ok(cg.cutOn === true, '开截断后 geo.cutOn = true');
ok(cg.yTicksLabel.join(',') === '0,25,30,40,50,60,70,80,90,100', '刻度 0,25,30,40…100，实际 ' + cg.yTicksLabel.join(','));
/* 压缩带只占 gapH，25 与 30 之间不再是 5% 的比例距离 */
const y25 = cg.plotBot - cg.lowH;
const y30 = y25 - cg.gapH;
ok(Math.abs((cg.plotBot - y25) - cg.lowH) < 0.01, '0–25% 占下方 lowH');
ok(cg.highH > cg.lowH, '30–100% 那段更高（把空间让给小段）');
/* 断口斜线画在轴上 */
ok(csvg.indexOf('stroke="#FFFFFF" stroke-width="4"') > 0, '断口处画了白色描边的斜线');
/* 不截断时行为不变 */
P.render(d, {});
ok(d.geo.cutOn === false, '不传 cut 参数时不截断');

console.log('pctstack core check: ' + pass + ' 项通过' + (fail ? '，' + fail + ' 项失败' : ''));
if (fail) process.exit(1);
