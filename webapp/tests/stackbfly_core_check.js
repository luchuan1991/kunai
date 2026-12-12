/* 堆叠蝴蝶图内核离线自检：node tests/stackbfly_core_check.js */
const fs = require('fs');
const path = require('path');

const CORE = path.join(__dirname, '..', 'static', 'tools', 'stackbfly', 'stackbfly_core.js');
const win = {};
new Function('window', fs.readFileSync(CORE, 'utf8'))(win);
const P = win.SBF;
const demo = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'static', 'tools', 'stackbfly', 'demo_data.json'), 'utf8'));

let pass = 0, fail = 0;
function ok(cond, msg) {
  if (cond) { pass++; return; }
  fail++;
  console.log('  ✗ ' + msg);
}
const close = (a, b, tol) => Math.abs(a - b) <= (tol == null ? 1e-6 : tol);

/* ---- 1. 解析 ---- */
const d = P.parse(demo.rows);
ok(d.sides.join('|') === 'type1|type2', '左右两侧按首次出现：type1 / type2');
ok(d.mirror === false, '两种 type → 不是镜像');
ok(d.nGroups === 4 && d.groups.join('') === 'abcd', '4 个 Group，按表内顺序 a/b/c/d');
ok(d.nRows === 8 && d.rowNames[0] === '2017' && d.rowNames[7] === '2024', '8 个年份列，列名取整数年');
ok(!/\D/.test(d.rowNames.join('')), '列名没留 2017.0 这种小数尾巴');

/* 每行合计 = a+b+c+d */
const r2024 = d.rows[7];
ok(r2024.left.map((s) => s.value).join(',') === '355,615,145,280', '2024 四段取自对应列');
ok(close(r2024.leftSum, 1395), '2024 左合计 1395');
ok(close(r2024.rightSum, 1395), '2024 右合计 1395（示例两 type 同值）');
ok(close(d.rows[0].leftSum, 726), '2017 合计 726');
ok(close(d.maxValue, 1395), '单侧最大 1395');

/* ---- 2. 刻度 ---- */
ok(P.niceMax(1395 * 1.02, 5) === 1500, '1395 → 取整到 1500（与平台原图一致）');
const svg = P.render(d, P.DEFAULT_STYLE);
ok(d.geo.xMax === 1500, '渲染后 xMax=1500');
ok(close(d.geo.step, 300), '每格 300');

/* ---- 3. 出图 ---- */
ok(/width="900" height="560"/.test(svg), '默认 900×560');
const rects = Array.from(svg.matchAll(/<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)" fill="(#[0-9A-F]{6})" stroke="#FFFFFF"/g));
ok(rects.length === 8 * 4 * 2, '8 行 × 4 段 × 2 侧 = 64 块，实际 ' + rects.length);

/* 绘制顺序：行按数据顺序 push、按行顺序落位；每行先左后右、每侧从零线往外 */
const g = d.geo;
ok(Math.abs(+rects[0][1] + +rects[0][3] - g.cxL) < 0.6, '左条第一段紧贴零线（x+宽 = 零线）');
ok(Math.abs(+rects[4][1] - g.cxR) < 0.6, '右条第一段从零线起（x = 右零线）');
ok(+rects[0][1] < g.cxL - 0.5 && +rects[4][1] >= g.cxR - 0.6, '左侧块在左、右侧块在右');

/* 第一行（2017，画在最下面）左条总长 = 726 × unit */
const leftW = rects.slice(0, 4).reduce((a, m) => a + +m[3], 0);
ok(Math.abs(leftW - 726 * g.unit) < 1.5, '2017 左条总长 = 726 × unit，实际 ' + leftW.toFixed(1));
const rightW = rects.slice(4, 8).reduce((a, m) => a + +m[3], 0);
ok(Math.abs(leftW - rightW) < 0.5, '左右等长（示例数据镜像）');
/* 最后一行（2024）更长 */
const w2024 = rects.slice(56, 60).reduce((a, m) => a + +m[3], 0);
ok(w2024 > leftW + 100, '2024 的条明显比 2017 长（' + w2024.toFixed(0) + ' vs ' + leftW.toFixed(0) + '）');

/* 行顺序：末列在最上 */
ok(+rects[56][2] < +rects[0][2], '2024 在 2017 上面');

/* 顶部镜像刻度：左右交替各 6 个标签 */
const labels = Array.from(svg.matchAll(/<text x="([\d.]+)" y="[\d.]+" font-size="10"[^>]*>([\d,]+)<\/text>/g));
ok(labels.length === 12, '6 个值 × 2 侧 = 12 个刻度标签，实际 ' + labels.length);
const byX = labels.slice().sort((a, b) => +a[1] - +b[1]);
const leftLab = byX.filter((m) => +m[1] <= g.cxL + 0.01).map((m) => m[2]);
const rightLab = byX.filter((m) => +m[1] >= g.cxR - 0.01).map((m) => m[2]);
ok(leftLab.join('|') === '1,500|1,200|900|600|300|0', '左侧从 1,500 递减到 0，实际 ' + leftLab.join('|'));
ok(rightLab.join('|') === '0|300|600|900|1,200|1,500', '右侧从 0 递增到 1,500，实际 ' + rightLab.join('|'));

/* 中间行标签 */
ok(svg.indexOf('>2024</text>') > 0 && svg.indexOf('>2017</text>') > 0, '中间一列写年份');

/* ---- 4. 单 type 镜像 ---- */
const mir = P.parse([
  ['type', 'Group', 2020, 2021],
  ['only', 'x', 10, 20],
  ['only', 'y', 30, 40],
]);
ok(mir.mirror === true && mir.sides[0] === mir.sides[1], '单 type → 两侧同一份');
const mirSvg = P.render(mir, {});
ok(mirSvg.indexOf('<svg') === 0, '单 type 也能出图');

/* ---- 5. 参数 ---- */
ok(P.render(d, { rowOrder: 'data' }).length > 0, '行顺序可切正序');
const normal = P.render(d, { rowOrder: 'data' });
const nr = Array.from(normal.matchAll(/<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)" fill="(#[0-9A-F]{6})" stroke="#FFFFFF"/g));
ok(+nr[0][2] < +nr[56][2], '正序时 2017 在最上、2024 在最下');
ok(P.render(d, { stackFromCenter: 'data' }).length > 0, '段顺序可切');
ok(P.render(d, { xMax: 2000 }).indexOf('>2,000<') > 0, '手动单侧最大值生效');
ok(P.render(d, { showValue: true }).indexOf('355') > 0, '段内可写数值');
ok(P.render(d, { showAxis: false }).indexOf('<text x=') >= 0, '关掉轴也能出图');
ok(/width="1000" height="700"/.test(P.render(d, { width: 1000, height: 700 })), '宽高透传');
ok(P.render(d, { titleText: '年度构成' }).indexOf('年度构成') > 0, '标题写入');

/* ---- 6. 报错 ---- */
let m1 = '';
try { P.parse([]); } catch (e) { m1 = e.message; }
ok(/没有数据/.test(m1), '空数据报错');
let m2 = '';
try { P.parse([['type', 'Group'], ['a', 'x']]); } catch (e) { m2 = e.message; }
ok(/第 3 列起/.test(m2), '缺列时报「第 3 列起…」：「' + m2 + '」');
let m3 = '';
try {
  P.parse([['type', 'Group', 1], ['t1', 'x', 1], ['t2', 'x', 1], ['t3', 'x', 1]]);
} catch (e) { m3 = e.message; }
ok(/最多两种/.test(m3), '三种 type 报错：「' + m3 + '」');

/* ---- 7. CSV ---- */
const csv = P.toCsv(d).split('\n');
ok(csv[0] === 'row,side,group,value', 'CSV 表头');
ok(csv.length === 1 + 8 * 4 * 2, '8 行 × 4 段 × 2 侧 = 64 条 + 表头');
ok(/^2017,type1,a,161$/.test(csv[1]), '首条是表内第一行 2017/type1/a/161');

console.log('stackbfly core check: ' + pass + ' 项通过' + (fail ? '，' + fail + ' 项失败' : ''));
if (fail) process.exit(1);
