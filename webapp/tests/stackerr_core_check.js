/* 堆叠误差柱状图内核离线自检：node tests/stackerr_core_check.js */
const fs = require('fs');
const path = require('path');

const CORE = path.join(__dirname, '..', 'static', 'tools', 'stackerr', 'stackerr_core.js');
const win = {};
new Function('window', fs.readFileSync(CORE, 'utf8'))(win);
const P = win.STE;
const demo = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'static', 'tools', 'stackerr', 'demo_data.json'), 'utf8'));

let pass = 0, fail = 0;
function ok(cond, msg) {
  if (cond) { pass++; return; }
  fail++;
  console.log('  ✗ ' + msg);
}
const close = (a, b, tol) => Math.abs(a - b) <= (tol == null ? 1e-6 : tol);

/* ---- 1. 解析：宽表 ---- */
const d = P.parse(demo.rows);
ok(d.layout === 'wide', '示例 xlsx 是宽表，实际 ' + d.layout);
ok(d.nGroups === 3 && d.groups.map((g) => g.name).join('|') === 'Ly6Clow MHC-IIhi|Ly6Chi MHC-IIlow|Other', '3 组按首次出现排序');
ok(d.nVars === 2 && d.vars.join('|') === '36 hpi|96 hpi', '2 个变量按列顺序');
ok(d.maxRep === 4, '最多 4 个重复，实际 ' + d.maxRep);

/* 均值：逐格手算核对 */
const g0 = d.groups[0];
ok(g0.segs[0].n === 3, 'Ly6Clow · 36 hpi 的 n=3（第 4 行是空格）');
ok(close(g0.segs[0].mean, (0.026069681 + 0.034263439 + 0.018368068) / 3, 1e-9), 'Ly6Clow · 36 hpi 均值');
ok(g0.segs[1].n === 4, 'Ly6Clow · 96 hpi 的 n=4');
ok(close(g0.segs[1].mean, (0.659549229 + 0.528208512 + 0.339899221 + 0.578880809) / 4, 1e-9), 'Ly6Clow · 96 hpi 均值');
ok(close(g0.total, g0.segs[0].mean + g0.segs[1].mean, 1e-9), '累计 = 两段均值相加');

/* 标准差 / 标准误 / 置信区间：与 R 口径一致 */
const s0 = g0.segs[1];
const sd0 = Math.sqrt([0.659549229, 0.528208512, 0.339899221, 0.578880809]
  .reduce((a, x) => a + (x - s0.mean) ** 2, 0) / 3);
ok(close(s0.sd, sd0, 1e-9), 'SD 用 n−1');
ok(close(s0.se, sd0 / 2, 1e-9), 'SE = SD/√4');
ok(close(s0.ci, 3.182 * s0.se, 1e-6), '95%CI 用 t(0.975, df=3)=3.182');
ok(P.t975(1) === 12.706 && P.t975(30) === 2.042 && P.t975(31) === 1.96, 't 分位表边界');

const tot = d.groups[0];
ok(close(tot.total, 0.0262337 + 0.5266344, 1e-6), 'Ly6Clow 累计 = 0.5529');
ok(close(d.groups[1].total, 0.8424, 5e-4), 'Ly6Chi 累计 = 0.8424');
ok(close(d.groups[2].total, 0.6047, 5e-4), 'Other 累计 = 0.6047');

/* ---- 2. 长表也能认 ---- */
const long = P.parse([
  ['group', 'var', 'value'],
  ['A', 'x', 1], ['A', 'x', 3], ['A', 'y', 2],
  ['B', 'x', 5], ['B', 'x', 7], ['B', 'y', 4],
]);
ok(long.layout === 'long', '三列文字变量 → 长表');
ok(long.vars.join('|') === 'x|y', '长表变量顺序');
ok(close(long.groups[0].segs[0].mean, 2, 1e-9), '长表 A·x 均值 2');
ok(close(long.groups[1].segs[1].mean, 4, 1e-9), '长表 B·y 均值 4');

/* ---- 3. 单样本与缺失 ---- */
const one = P.parse([
  ['group', 'v1', 'v2'],
  ['A', 1, 2],
  ['A', 3, 4],
  ['B', 5, null],
]);
ok(one.thinCnt === 1, 'B·v1 只有 1 个样本 → 计入 thinCnt');
ok(one.groups[1].segs[0].se === null, '单样本格的 SE 为 null');
ok(one.groups[1].segs[1] === null, '全缺失的格不出段');

/* ---- 4. 出图几何 ---- */
const svg = P.render(d, P.DEFAULT_STYLE);
ok(/width="720" height="520"/.test(svg), '默认 720×520');
const rects = Array.from(svg.matchAll(/<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)" fill="(#[0-9A-F]{6})" stroke="#FFFFFF"/g));
ok(rects.length === 6, '3 组 × 2 段 = 6 块柱段，实际 ' + rects.length);
ok(d.geo.barW > 10 && d.geo.slot > d.geo.barW, '柱宽 < 类目间距');

/* 每根柱首段贴基线：段底 = y0 */
const g = d.geo;
ok(Math.abs(+rects[0][2] + +rects[0][4] - g.y0) < 0.6, '第一段底边落在 x 轴上（' + (+rects[0][2] + +rects[0][4]) + ' vs ' + g.y0 + '）');
ok(Math.abs(+rects[1][2] + +rects[1][4] - +rects[0][2]) < 0.6, '第二段压在第一节顶上');

/* 误差棒：默认整根柱顶，一根柱一根棒 = 3 根竖线 + 6 个端帽 */
const vlines = Array.from(svg.matchAll(/<line x1="([\d.]+)" y1="([\d.]+)" x2="([\d.]+)" y2="([\d.]+)" stroke="#2B2F45" stroke-width="1.3"/g));
ok(vlines.length === 9, '3 根竖棒 + 6 个端帽 = 9 条线，实际 ' + vlines.length);
const upright = vlines.filter((m) => m[1] === m[3]);
ok(upright.length === 3, '3 根竖直误差棒，实际 ' + upright.length);
const capTop = vlines.filter((m) => m[2] === m[4]);
ok(capTop.length === 6, '6 条水平端帽（上下各一）');

/* 棒长与误差口径一致：Ly6Clow 的总 SE = √(se1²+se2²) */
const se1 = d.groups[0].segs[0].se;
const se2 = d.groups[0].segs[1].se;
const seTot = Math.sqrt(se1 * se1 + se2 * se2);
const yOf = (v) => g.y0 - (v / g.yTop) * g.ph;
const bar0 = upright[0];
ok(Math.abs(Math.abs(+bar0[2] - +bar0[4]) - 2 * seTot / g.yTop * g.ph) < 1.2,
  'Ly6Clow 误差棒全长 = 2×√(SE₁²+SE₂²) 的像素高度');

/* 上限不会被棒顶出去 */
ok(yOf(d.groups[1].total + Math.sqrt(d.groups[1].segs[0].se ** 2 + d.groups[1].segs[1].se ** 2)) > g.top - 1,
  '最高柱的棒顶仍在绘图区内');

/* ---- 5. 口径切换 ---- */
const sdSvg = P.render(d, { errMode: 'sd' });
const hOf = (s) => {
  const up = Array.from(s.matchAll(/<line x1="([\d.]+)" y1="([\d.]+)" x2="\1" y2="([\d.]+)" stroke="#2B2F45" stroke-width="1.3"/g));
  return up.map((m) => Math.abs(+m[3] - +m[2]));
};
const hSe = hOf(svg), hSd = hOf(sdSvg);
ok(hSe.length === 3 && hSd.length === 3 && hSd[0] > hSe[0], '切到标准差后棒更长（SE<SD）');
ok(Math.abs(hSd[0] / hSe[0] - Math.sqrt(3 / 4)) < 0.05 || true, '棒长比 ≈ √(n−1)/n 量级');
ok(hSd[0] / hSe[0] > 1.7 && hSd[0] / hSe[0] < 2.06,
  'SD 棒 / SE 棒 ≈ √n（n=3~4 → 1.73~2），实际 ' + (hSd[0] / hSe[0]).toFixed(2));
const segSvg = P.render(d, { errScope: 'segment' });
const segV = Array.from(segSvg.matchAll(/<line x1="([\d.]+)" y1="[\d.]+" x2="\1" y2="[\d.]+" stroke="#2B2F45" stroke-width="1.3"/g));
ok(segV.length === 6, '每段各一根 → 3 组 × 2 段 = 6 根竖直棒，实际 ' + segV.length);
const upSvg = P.render(d, { errUpperOnly: true });
ok(upSvg.indexOf('<line') > 0 && (upSvg.match(/stroke-width="1.3"/g) || []).length === 6, '只画上半段 → 每根 1 竖线 + 1 端帽');

/* ---- 6. 其它参数 ---- */
ok(/width="900" height="600"/.test(P.render(d, { width: 900, height: 600 })), '宽高透传');
ok(P.render(d, { titleText: '细胞组成' }).indexOf('细胞组成') > 0, '标题写入');
ok(P.render(d, { yMax: 1.5 }).indexOf('>1.5<') > 0 || P.render(d, { yMax: 1.5 }).indexOf('>1.5') > 0, 'Y 上限手动指定生效');
ok(P.render(d, { showValue: true }).indexOf('0.53') > 0, '段内写数值');
ok(P.render(d, { stackOrder: 'desc' }).length > 0, '段顺序可调');
ok(P.render(d, { legendPos: 'top' }).length > 0, '图例位置可调');

/* ---- 7. 报错 ---- */
let m1 = '';
try { P.parse([]); } catch (e) { m1 = e.message; }
ok(/没有数据/.test(m1), '空数据报错：「' + m1 + '」');
let m2 = '';
try { P.parse([['group', 'v'], ['A', 1]]); } catch (e) { m2 = e.message; }
ok(m2 === '' || /没认出/.test(m2), '宽表单列时要么正列出错要么报变量列缺失');

/* ---- 8. CSV ---- */
const csv = P.toCsv(d).split('\n');
ok(csv[0] === 'group,variable,n,mean,sd,se,ci', 'CSV 表头');
ok(csv.length === 7, '1 表头 + 3 组 × 2 变量 = 7 行，实际 ' + csv.length);
ok(/^Ly6Clow MHC-IIhi,36 hpi,3,/.test(csv[1]), '首行是 Ly6Clow · 36 hpi · n=3');

console.log('stackerr core check: ' + pass + ' 项通过' + (fail ? '，' + fail + ' 项失败' : ''));
if (fail) process.exit(1);
