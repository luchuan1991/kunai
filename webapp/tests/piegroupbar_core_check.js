/* 饼状分组柱状图内核离线自检：node tests/piegroupbar_core_check.js */
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const core = fs.readFileSync(path.join(ROOT, 'static/tools/piegroupbar/piegroupbar_core.js'), 'utf8');
const win = {};
new Function('window', core)(win);
const PGB = win.PGB;
if (!PGB) throw new Error('内核没挂到 window.PGB 上');

let pass = 0;
function ok(cond, msg) {
  if (!cond) { console.error('FAIL ' + msg); process.exitCode = 1; return; }
  pass++;
}

const demo = JSON.parse(fs.readFileSync(path.join(ROOT, 'static/tools/piegroupbar/demo_data.json'), 'utf8'));
const d = PGB.parse(demo.rows);

/* ---- 1. 解析 ---- */
ok(d.levels.length === 5, '5 个层级，实际 ' + d.levels.length);
ok(d.levels.map((l) => l.values.length).join(',') === '2,2,2,2,4', '各层取值数 2/2/2/2/4');
ok(d.levels[0].name === 'Booster regimen' && d.valueName === 'Death', '层级名与数值列名');
ok(d.nLeaf === 64, '64 条记录，实际 ' + d.nLeaf);
ok(Math.abs(d.vmin - 10.23158952) < 1e-6 && Math.abs(d.vmax - 90.62436849) < 1e-6, '值域 10.23~90.62');
ok(d.skipped === 0, '没有跳过');

/* ---- 2. 环的聚合 ---- */
const tree = PGB.buildTree(d);
ok(tree.span === 5.625, '每格 5.625°，实际 ' + tree.span);
ok(tree.layers.map((l) => l.length).join(',') === '2,4,8,16,64', '逐层节点数 2/4/8/16/64');
ok(Math.abs(tree.layers[0][0].a1 - tree.layers[0][0].a0 - 180) < 1e-9, '第一层每格 180°');
ok(Math.abs(tree.layers[1][0].a1 - tree.layers[1][0].a0 - 90) < 1e-9, '第二层每格 90°');
ok(tree.layers[4][3].label === '2', '第五层第 4 格写 2（Rt=2）');

/* ---- 3. 渲染骨架 ---- */
const svg = PGB.render(d, PGB.DEFAULT_STYLE);
ok(svg.indexOf('<svg') === 0 && svg.indexOf('</svg>') > 0, '出完整 svg');
const paths = Array.from(svg.matchAll(/<path d="([^"]+)" fill="(#[0-9A-F]{6})"[^>]*><title>([^<]*)<\/title>/g));
ok(paths.length === 158, '94 段环 + 64 根柱 = 158 块，实际 ' + paths.length);
const bars = paths.slice(-64);
ok(bars.length === 64, '最后 64 块是柱子');

/* ---- 4. 层色逐层核对（实测值） ---- */
const lv = ['#F47169', '#FDB5AB', '#EE9F58', '#F7BE84', '#C6E0AF'];
let ringIdx = 0;
let colorOk = true;
tree.layers.forEach((nodes, d2) => {
  nodes.forEach(() => {
    if (paths[ringIdx][2] !== lv[d2]) colorOk = false;
    ringIdx++;
  });
});
ok(colorOk, '五层环色 #F47169/#FDB5AB/#EE9F58/#F7BE84/#C6E0AF');

/* ---- 5. 柱色按数值：最大 → 黄，最小 → 深墨绿 ---- */
const maxLeaf = d.leaves.reduce((a, b) => (b.value > a.value ? b : a));
const minLeaf = d.leaves.reduce((a, b) => (b.value < a.value ? b : a));
const maxIdx = d.leaves.indexOf(maxLeaf);
const minIdx = d.leaves.indexOf(minLeaf);
ok(bars[maxIdx][2] === '#F0E478', '最大值那根是黄 #F0E478，实际 ' + bars[maxIdx][2]);
ok(bars[minIdx][2] === '#1F8E76', '最小值那根是深墨绿 #1F8E76，实际 ' + bars[minIdx][2]);

/* ---- 6. 柱长 ∝ 数值 ---- */
function outerR(p) {
  const r = Array.from(p.matchAll(/A([\d.]+) [\d.]+ 0/g)).map((x) => +x[1]);
  return Math.max.apply(null, r);
}
const ringOuter = outerR(paths[ringIdx - 1][1]);          /* 最外层环的外沿 = 柱子的起点 */
const barTip = outerR(bars[maxIdx][1]);
ok(Math.abs(barTip / ringOuter - 1.36) < 0.01, '最长柱 = 1.36 倍环区外径（1 + 0.36），实际 '
  + (barTip / ringOuter).toFixed(3));

/* ---- 7. 图例：连续色标 + 5 个层级 ---- */
ok(/<linearGradient id="pgb_grad"/.test(svg), '渐变定义在');
const texts = Array.from(svg.matchAll(/<text[^>]*>([^<]*)<\/text>/g)).map((m) => m[1]);
ok(texts.indexOf('Death') >= 0 && texts.indexOf('90.62') >= 0 && texts.indexOf('10.23') >= 0, '色标按 Death 命名并给出上下限');
ok(['Booster regimen', 'Vaccinating elderly', 'Antiviral efficacy', 'Antiviral uptake', 'Rt']
  .every((t) => texts.indexOf(t) >= 0), '五个层级名都进了图例');

/* ---- 8. 逐层取色覆盖 ---- */
const over = PGB.render(PGB.parse(demo.rows), Object.assign({}, PGB.DEFAULT_STYLE, { levelColors: ['#111111', '#222222'] }));
ok(over.indexOf('#111111') > 0 && over.indexOf('#222222') > 0, '逐层取色生效');
ok(over.indexOf('#EE9F58') > 0, '没覆盖的层仍用方案色');

/* ---- 9. 起点角度可改 ---- */
const svg2 = PGB.render(PGB.parse(demo.rows), Object.assign({}, PGB.DEFAULT_STYLE, { startDeg: 45 }));
const m1 = /<path d="M([\d.]+) ([\d.]+)/.exec(svg);
const m2 = /<path d="M([\d.]+) ([\d.]+)/.exec(svg2);
ok(m1 && m2 && (m1[1] !== m2[1] || m1[2] !== m2[2]), '改起点后几何真的变了');

/* ---- 10. 关文字 ---- */
const noRing = PGB.render(PGB.parse(demo.rows), Object.assign({}, PGB.DEFAULT_STYLE, { showRingText: false }));
ok(noRing.indexOf('<title>Vaccinating elderly') > 0 && noRing.indexOf('>Yes<') < 0, '关掉层内文字后不再写 Yes');
/* 色标本身也写 90.62，所以按出现次数判：开 2 次（柱顶 + 色标），关 1 次（只剩色标） */
const noBar = PGB.render(PGB.parse(demo.rows), Object.assign({}, PGB.DEFAULT_STYLE, { showBarText: false }));
ok((svg.match(/>90\.62</g) || []).length === 2, '默认柱顶 + 色标各写一次 90.62');
ok((noBar.match(/>90\.62</g) || []).length === 1, '关掉柱顶数值后只剩色标那一次');

/* ---- 11. 层数可变（两层 + 单层） ---- */
const two = PGB.parse([['A', 'x', 1], ['A', 'y', 2], ['B', 'x', 3]]);
ok(two.levels.length === 2 && two.nLeaf === 3, '两层三行也能解析');
const one = PGB.parse([['A', 1], ['B', 2]]);
ok(one.levels.length === 1 && one.nLeaf === 2, '单层两行（只有一列层级）');

/* ---- 12. 脏数据与兜底 ---- */
const dirty = PGB.parse([['a', 'b', 'v'], ['x', 'y', 'NA'], ['x', 'y', 3], ['', '', 4]]);
ok(dirty.nLeaf === 2 && dirty.skipped === 1, '最后一列非数值跳过：' + dirty.nLeaf + '/' + dirty.skipped);
ok(PGB.parse([]).empty, '空表标记 empty');
ok(PGB.render(PGB.parse([]), PGB.DEFAULT_STYLE).indexOf('没有可画的数据') > 0, '空表出提示');

/* ---- 13. CSV ---- */
const csv = PGB.toCsv(d).split('\n');
ok(csv.length === 65 && csv[0] === 'Booster regimen,Vaccinating elderly,Antiviral efficacy,Antiviral uptake,Rt,Death', 'CSV 65 行含表头');

console.log('piegroupbar core check: ' + pass + ' 项通过');
