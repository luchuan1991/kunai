/* 双面面积图内核离线自检：node tests/dualarea_core_check.js */
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const core = fs.readFileSync(path.join(ROOT, 'static/tools/dualarea/dualarea_core.js'), 'utf8');
const win = {};
new Function('window', core)(win);
const DLA = win.DLA;
if (!DLA) throw new Error('内核没挂到 window.DLA 上');

let pass = 0;
function ok(cond, msg) {
  if (!cond) { console.error('FAIL ' + msg); process.exitCode = 1; return; }
  pass++;
}

const demo = JSON.parse(fs.readFileSync(path.join(ROOT, 'static/tools/dualarea/demo_data.json'), 'utf8'));
const d = DLA.parse(demo.rows);

/* ---- 1. 解析 ---- */
ok(d.nGroups === 2, '两组');
ok(d.nPts === 40, '40 个观测点，实数 ' + d.nPts);
ok(Math.abs(d.xmin - 0.1435) < 1e-12, 'x 最小 0.1435');
ok(Math.abs(d.xmax - 0.1608) < 1e-12, 'x 最大 0.1608');
ok(Math.abs(d.ymax - 242.521842) < 1e-6, 'y 峰值 242.521842');
ok(d.skipped === 0, '没有跳过的行');
ok(d.series[0].name === 'A' && d.series[1].name === 'B', '分组顺序按首次出现');

/* ---- 2. 量程与原图逐位对齐 ---- */
const svg = DLA.render(d, DLA.DEFAULT_STYLE);
ok(Math.abs(d.xlo - 0.1425) < 1e-9, '横轴下界 0.1425，实际 ' + d.xlo);
ok(Math.abs(d.xhi - 0.1625) < 1e-9, '横轴上界 0.1625，实际 ' + d.xhi);
ok(Math.abs(d.center - 0.1525) < 1e-9, '中轴 0.1525，实际 ' + d.center);
ok(d.yMax === 300, '纵轴顶 300，实际 ' + d.yMax);
ok(d.yStep === 50, '纵轴步长 50');
ok(Math.abs(d.xStep - 0.0025) < 1e-12, '横轴步长 0.0025');

/* ---- 3. 分边 ---- */
ok(d.series[0].side === 'L', 'A 组在中轴左侧');
ok(d.series[1].side === 'R', 'B 组在中轴右侧');

/* ---- 4. 文本：横轴贴边那两个刻度不标 ---- */
const texts = Array.from(svg.matchAll(/<text[^>]*>([^<]*)<\/text>/g)).map((m) => m[1]);
const xs = texts.filter((t) => /^0\.1\d+$/.test(t));
ok(xs.join(',') === '0.145,0.1475,0.15,0.1525,0.155,0.1575,0.16', '横轴 7 个刻度且首末不标：' + xs.join(','));
ok(texts.filter((t) => t === '300').length === 2, '纵轴 300 左右各一次');
ok(texts.filter((t) => t === '0').length === 2, '纵轴 0 左右各一次');
ok(texts.indexOf('X') >= 0 && texts.indexOf('Y') >= 0, '轴标题 X / Y');
ok(texts[texts.length - 2] === 'A' && texts[texts.length - 1] === 'B', '图例 A / B 在最后');

/* ---- 5. 面积路径：两组各一条填充 + 一条描边 ---- */
const paths = Array.from(svg.matchAll(/<path[^>]*d="([^"]+)"[^>]*>/g)).map((m) => m[0]);
const areaPaths = paths.filter((p) => /fill="#03A7A8"|fill="#FC5857"/.test(p));
ok(areaPaths.length === 2, '两块填充面积，实际 ' + areaPaths.length);
ok(/fill-opacity="0.2"/.test(svg), '填充不透明度 0.2');
const strokePaths = paths.filter((p) => /fill="none" stroke="#03A7A8"|fill="none" stroke="#FC5857"/.test(p));
ok(strokePaths.length === 2, '两条阶梯描边，实际 ' + strokePaths.length);

/* ---- 6. 阶梯是 hv：同一 x 上先横后竖 ---- */
const dA = /<path d="(M[^"]*)" fill="#03A7A8"/.exec(svg)[1];
const dm = dA.match(/[ML][-\d.]+ [-\d.]+/g);
ok(dm.length === 2 + 2 * (20 - 1) + 1, 'A 组路径点数 = 起点 + 每点两段 + 收口，实际 ' + dm.length);
const seg = Array.from(dA.matchAll(/[ML]([-\d.]+) ([-\d.]+)/g)).map((m) => [+m[1], +m[2]]);
let hvOk = true;
for (let i = 2; i < seg.length - 1; i++) {   /* 最后一点是收口回基线，不参与 */
  const dv = Math.abs(seg[i][1] - seg[i - 1][1]) < 0.03;   /* 同一水平线 */
  const dh = Math.abs(seg[i][0] - seg[i - 1][0]) < 0.03;   /* 同一竖线 */
  if (i % 2 === 0 ? !dv : !dh) hvOk = false;
}
ok(hvOk, '阶梯是 hv：先水平后垂直，逐段核对');

/* ---- 7. 中轴分割线 + 角标 ---- */
const divider = /<line x1="([\d.]+)" y1="[\d.]+" x2="([\d.]+)" y2="[\d.]+" stroke="#2F3640"/.exec(svg);
ok(divider && divider[1] === divider[2], '中轴竖线垂直于 x=' + (divider && divider[1]));
ok(/stroke="#2F3640"[^>]*stroke-linecap="round"/.test(svg), '中轴顶部「‹」角标存在');

/* ---- 8. 两侧各自取刻度 ---- */
const d2 = DLA.parse(demo.rows);
DLA.render(d2, Object.assign({}, DLA.DEFAULT_STYLE, { ySplit: true }));
ok(d2.yMaxL === 300 && d2.yMaxR === 100, '分刻度后左 300 右 100，实际 ' + d2.yMaxL + '/' + d2.yMaxR);

/* ---- 9. 两列输入＝单组 ---- */
const one = DLA.parse([['x', 'y'], [1, 5], [2, 8], [3, 6]]);
ok(one.nGroups === 1 && one.nPts === 3 && one.series[0].name === 'A', '两列当单组 A');
const svg1 = DLA.render(one, DLA.DEFAULT_STYLE);
ok(svg1.indexOf('<svg') === 0 && svg1.indexOf('</svg>') > 0, '单组也能出完整 svg');

/* ---- 10. 同一 x 重复只留一个点（阶梯不回折） ---- */
const dup = DLA.parse([['g', 'x', 'y'], ['A', 1, 10], ['A', 1, 20], ['A', 2, 30]]);
ok(dup.series[0].x.length === 2, '重复 x 去重后 2 个点，实际 ' + dup.series[0].x.length);
ok(dup.series[0].y[0] === 10, '重复 x 保留第一条');

/* ---- 11. 脏行跳过 + 空表兜底 ---- */
const dirty = DLA.parse([['g', 'x', 'y'], ['A', 'x', 1], ['A', 2, 3], ['', 4, 5]]);
ok(dirty.skipped === 1 && dirty.nPts === 2, '非数值行跳过 1 行（空分组不算，回落到组1）：' + dirty.skipped + '/' + dirty.nPts);
const empty = DLA.parse([]);
ok(empty.empty, '空表标记 empty');
ok(DLA.render(empty, DLA.DEFAULT_STYLE).indexOf('没有可画的数据') > 0, '空表出提示文案');

/* ---- 12. 导出 CSV ---- */
const csv = DLA.toCsv(d).split('\n');
ok(csv.length === 41 && csv[0] === 'group,X,Y', 'CSV 41 行含表头，实际 ' + csv.length);

/* ---- 13. 手动指定中轴 + 关掉贴边隐藏 ---- */
const d3 = DLA.parse(demo.rows);
DLA.render(d3, Object.assign({}, DLA.DEFAULT_STYLE, { center: 0.154, dropEdgeX: false }));
ok(Math.abs(d3.center - 0.154) < 1e-12, '中轴可手动指定');
const svg3 = DLA.render(DLA.parse(demo.rows), Object.assign({}, DLA.DEFAULT_STYLE, { dropEdgeX: false }));
const t3 = Array.from(svg3.matchAll(/<text[^>]*>([^<]*)<\/text>/g)).map((m) => m[1]);
ok(t3.filter((t) => /^0\.1\d+$/.test(t)).length === 9, '关掉贴边隐藏后有 9 个横刻度');

console.log('dualarea core check: ' + pass + ' 项通过');
