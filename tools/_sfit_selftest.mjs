/* 多组散点拟合曲线：内核自测（node 直跑）
 * 用 scipy 的已知值对表：pearson / spearman / kendall 的 r 与 p、t 分布分位数、BIC 选阶。
 */
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';

const root = path.resolve(import.meta.dirname, '..');
const require = createRequire(import.meta.url);
require(path.join(root, 'webapp/static/tools/scatterfit/scatterfit_core.js'));
const S = globalThis.SFIT;

let pass = 0, fail = 0;
function check(name, ok, extra) {
  if (ok) { pass++; console.log('  ok   ' + name + (extra ? '  [' + extra + ']' : '')); }
  else { fail++; console.log('  FAIL ' + name + (extra ? '  [' + extra + ']' : '')); }
}
const near = (a, b, tol) => Math.abs(a - b) <= (tol == null ? 1e-4 : tol);

console.log('=== 1. t 分布分位数（双尾）');
check('t=2.262, df=9 → p=0.05', near(S.tTwoSided(2.262, 9), 0.05, 6e-4), S.tTwoSided(2.262, 9).toFixed(5));
check('t=3.250, df=9 → p=0.01', near(S.tTwoSided(3.25, 9), 0.01, 3e-4), S.tTwoSided(3.25, 9).toFixed(5));
check('t=1.96, df=1e6 → p=0.05', near(S.tTwoSided(1.96, 1e6), 0.05, 2e-4), S.tTwoSided(1.96, 1e6).toFixed(5));

console.log('\n=== 2. 三种相关系数与 scipy 逐位对照（用户表 Condition1/2/3）');
const demo = JSON.parse(fs.readFileSync(path.join(root, 'webapp/static/tools/scatterfit/demo_data.json'), 'utf8'));
const data = S.parse(demo.rows);
check('识别 3 组', data.nGroups === 3, data.groups.map((g) => g.name + '(' + g.n + ')').join(','));
check('总样本 210', data.n === 210, String(data.n));
check('长表格式', data.longFormat === true);

const ref = {
  Condition1: { n: 75, r: 0.1235, p: 2.91e-1, rho: 0.1406, ps: 2.29e-1, tau: 0.0955, pk: 2.25e-1 },
  Condition2: { n: 69, r: -0.0113, p: 9.27e-1, rho: -0.0016, ps: 9.90e-1, tau: -0.0026, pk: 9.75e-1 },
  Condition3: { n: 66, r: 0.0390, p: 7.56e-1, rho: 0.0121, ps: 9.23e-1, tau: 0.0201, pk: 8.12e-1 },
};

for (const g of data.groups) {
  const q = ref[g.name];
  if (!q) { check('未知分组 ' + g.name, false); continue; }
  const pr = S.pearson(Array.from(g.x), Array.from(g.y));
  const sp = S.spearman(Array.from(g.x), Array.from(g.y));
  const kd = S.kendall(Array.from(g.x), Array.from(g.y));
  check(g.name + ' n=' + q.n, g.n === q.n, String(g.n));
  check(g.name + ' pearson r=' + q.r, near(pr.r, q.r, 2e-4), pr.r.toFixed(6));
  check(g.name + ' pearson p=' + q.p.toExponential(2), Math.abs(pr.p - q.p) / q.p < 0.01, pr.p.toExponential(3));
  check(g.name + ' spearman ρ=' + q.rho, near(sp.r, q.rho, 3e-4), sp.r.toFixed(6));
  check(g.name + ' spearman p≈' + q.ps.toExponential(1), Math.abs(sp.p - q.ps) / q.ps < 0.02, sp.p.toExponential(3));
  check(g.name + ' kendall τ=' + q.tau, near(kd.r, q.tau, 3e-4), kd.r.toFixed(6));
}

console.log('\n=== 3. 多项式拟合与 BIC 选阶');
/* 造一组真·二次曲线：BIC 应该选 2，而不是 1 或 5 */
const n = 60;
const xs = [], ys = [];
for (let i = 0; i < n; i++) {
  const xv = -3 + (6 * i) / (n - 1);
  xs.push(xv);
  ys.push(0.8 * xv * xv - 1.2 * xv + 2 + (Math.sin(i * 12.9898) * 0.15));
}
const f2 = S.bestFit(xs, ys, 5);
check('二次数据选到 2 阶', f2.deg === 2, 'deg=' + f2.deg + '，R²=' + f2.r2.toFixed(4));
check('二次数据 R² > 0.99', f2.r2 > 0.99, f2.r2.toFixed(5));

/* 真·直线：不能被强行弯成高阶 */
const yl = xs.map((v) => 2.5 * v - 1);
const f1 = S.bestFit(xs, yl, 5);
check('直线数据选到 1 阶', f1.deg === 1, 'deg=' + f1.deg);

/* 5 次曲线：maxDeg=5 时应能选到 4~5 */
const y5 = xs.map((v) => 0.2 * v ** 4 - v ** 2 + 0.5 * v);
const f5 = S.bestFit(xs, y5, 5);
check('四次数据选到 4 阶以上', f5.deg >= 4, 'deg=' + f5.deg + '，R²=' + f5.r2.toFixed(4));

console.log('\n=== 4. 计算层');
const res = S.compute(data, { method: 'pearson', maxDeg: 5, fit: true });
check('compute 输出 3 组', res.groups.length === 3);
check('每组都有 101 个曲线点', res.groups.every((g) => g.curve && g.curve.length === 101));
check('曲线点落在该组 x 范围内',
  res.groups.every((g) => g.curve.every((p) => p[0] >= g.xmin - 1e-9 && p[0] <= g.xmax + 1e-9)));
const noFit = S.compute(data, { method: 'pearson', fit: false });
check('fit=false 时不产生曲线', noFit.groups.every((g) => g.curve === null));

console.log('\n=== 5. 解析容错');
const messy = [
  ['group', 'x', 'y', '', ''],
  ['A', '1', '2', null, null],
  ['A', '2', '4', null, null],
  ['A', '3', '6', null, null],
  ['B', 1, 3, null, null],
  ['B', 2, 5, null, null],
  ['B', 3, 7, null, null],
  ['B', 'NA', 9, null, null],
];
const m = S.parse(messy);
check('文本数字混排可解析', m.nGroups === 2 && m.n === 6, m.groups.map((g) => g.name + g.n).join(','));
check('NA 行被剔除并计数', m.dropped === 1, 'dropped=' + m.dropped);

/* 组名是数字（4/5/6）时不能误判成 X 列 */ {
  const numericLabels = [['group', 'x', 'y']];
  [['4', 1, 2], ['4', 2, 4], ['4', 3, 6], ['5', 1, 3], ['5', 2, 5], ['5', 3, 7],
    ['6', 1, 1], ['6', 2, 2], ['6', 3, 3.2]].forEach((r) => numericLabels.push(r));
  const nl = S.parse(numericLabels);
  check('数字组名仍按长表解析', nl.nGroups === 3 && nl.n === 9, nl.groups.map((g) => g.name + g.n).join(','));
}

const wide = [['x', 'y'], [1, 2], [2, 4], [3, 6.1], [4, 8]];
const w = S.parse(wide);
check('两列宽表兜底成单组', w.nGroups === 1 && w.groups[0].n === 4, w.groups[0].name);

let threw = '';
try { S.parse([['a'], ['b']]); } catch (e) { threw = e.message; }
check('列数不足会拦下', /至少需要|至少 2 列/.test(threw), threw);

console.log('\n=== 6. 渲染');
const svg = S.render(res, {});
const W = +svg.match(/width="(\d+)"/)[1], H = +svg.match(/height="(\d+)"/)[1];
check('画布尺寸有效', W >= 420 && H >= 320, W + 'x' + H);
check('每条曲线一条 path', (svg.match(/<path/g) || []).length === 3, String((svg.match(/<path/g) || []).length));
check('点数 = 210', (svg.match(/<circle/g) || []).length >= 210, String((svg.match(/<circle/g) || []).length));
const texts = [...svg.matchAll(/<text[^>]*>([^<]*)<\/text>/g)].map((t) => t[1]);
check('标注表头是 Pearson\'s correlation', texts.includes("Pearson's correlation"), texts[0]);
check('每组一行 R/p 标注', texts.filter((t) => /^R=/.test(t)).length === 3,
  texts.filter((t) => /^R=/.test(t)).join(' | '));
check('无越界文字', [...svg.matchAll(/<text x="(-?[\d.]+)" y="(-?[\d.]+)"/g)]
  .every((mm) => +mm[1] >= -2 && +mm[1] <= W + 2 && +mm[2] >= 0 && +mm[2] <= H + 2));

const svgS = S.render(S.compute(data, { method: 'spearman' }), {});
check('spearman 时表头跟着换', svgS.includes("Spearman&#39;s correlation") || svgS.includes("Spearman's correlation"));
check('spearman 用 ρ 作符号', svgS.includes('ρ='));

const csv = S.toCsv(res).trim().split('\n');
check('CSV 1 + 3 行', csv.length === 4, String(csv.length));
check('CSV 表头正确', csv[0].startsWith('group,n,method,r,p,poly_degree'), csv[0]);

console.log('\n通过 ' + pass + ' 项，失败 ' + fail + ' 项');
process.exit(fail ? 1 : 0);
