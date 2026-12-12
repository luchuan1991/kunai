/* 极坐标误差柱状图（悬垂式）内核离线自检：node tests/polarhangbar_core_check.js */
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const core = fs.readFileSync(path.join(ROOT, 'static/tools/polarhangbar/polarhangbar_core.js'), 'utf8');
const win = {};
new Function('window', core)(win);
const PHB = win.PHB;
if (!PHB) throw new Error('内核没挂到 window.PHB 上');

let pass = 0;
function ok(cond, msg) {
  if (!cond) { console.error('FAIL ' + msg); process.exitCode = 1; return; }
  pass++;
}

const demo = JSON.parse(fs.readFileSync(path.join(ROOT, 'static/tools/polarhangbar/demo_data.json'), 'utf8'));
const rows = demo.rows;
const d = PHB.parse(rows);

/* ---- 1. 宽表解析与聚合 ---- */
ok(d.groups.join(',') === '香蕉,苹果,梨子,橙子', '四组按出现顺序，实际 ' + d.groups.join(','));
ok(d.nItem === 19, '19 个物质，实际 ' + d.nItem);
ok(d.items[0] === '北京' && d.items[18] === '烟台', '物质顺序照表头，实际 ' + d.items[0] + '…' + d.items[18]);
ok(d.leaves.length === 76, '4×19 = 76 个格子，实际 ' + d.leaves.length);
ok(d.nSingle === 19, '橙子 19 格各只有 1 个观测，实际 ' + d.nSingle);
ok(d.skipped === 0, '没有跳过行');
ok(d.groupName === 'type', '分组列名取表头首格 type，实际 ' + d.groupName);

const nj = d.leaves.find((l) => l.g === '香蕉' && l.name === '南京');
ok(nj.n === 6, '香蕉·南京 6 条重复观测');
ok(Math.abs(nj.mean - 418.5) < 1e-9, '均值 418.5，实际 ' + nj.mean);
ok(Math.abs(nj.sd - 308.03100493294505) < 1e-6, 'sd 308.0310，实际 ' + nj.sd);
ok(Math.abs(nj.se - nj.sd / Math.sqrt(6)) < 1e-12, 'se = sd/√6');
ok(Math.abs(nj.ci - 1.96 * nj.se) < 1e-12, '95%CI = 1.96·se');

const orange = d.leaves.filter((l) => l.g === '橙子');
ok(orange.length === 19 && orange.every((l) => l.n === 1), '橙子 19 格都是单观测');
ok(orange.every((l) => PHB.errOf(l, 'sd') === 0 && PHB.errOf(l, 'se') === 0
  && PHB.errOf(l, 'ci') === 0), '单观测格子三种口径误差都是 0 → 不画误差棒');

/* ---- 2. 轴顶：最大 香蕉·南京 418.5+308.03 = 726.5 → 750 / 步长 150 ---- */
ok(d.axisMax === 750 && d.step === 150, '轴顶 750 / 步长 150，实际 ' + d.axisMax + '/' + d.step);
ok(PHB.axisOf(1844).axisMax === 2000 && PHB.axisOf(1844).nTick === 5,
  '1844 轴顶应落到 2000（5 圈），实际 ' + PHB.axisOf(1844).axisMax);
ok(PHB.axisOf(706).axisMax === 750, '706 应落到 750');

/* ---- 3. 渲染骨架 ---- */
const svg = PHB.render(d, PHB.DEFAULT_STYLE);
ok(svg.indexOf('<svg') === 0 && svg.indexOf('</svg>') > 0, '出完整 svg');
const bars = Array.from(svg.matchAll(/<path d="([^"]+)" fill="#[0-9A-F]{6}" stroke="none"><title>([^<]*)<\/title>/g));
ok(bars.length === 76, '76 根柱，实际 ' + bars.length);
const tips = {};
bars.forEach((m) => {
  const r = m[1].match(/A([\d.]+) [\d.]+ 0 [01] 1/);
  if (r) tips[m[2].split('：')[0]] = +r[1];
});
ok(Object.keys(tips).length === 76, '76 根柱都取到了柱尖半径，实际 ' + Object.keys(tips).length);

/* ---- 4. 值越大柱尖越靠圆心 ---- */
const big = d.leaves.slice().sort((a, b) => b.mean - a.mean)[0];
const small = d.leaves.slice().sort((a, b) => a.mean - b.mean)[0];
const keyBig = big.g + ' · ' + big.name;
const keySmall = small.g + ' · ' + small.name;
ok(tips[keyBig] < tips[keySmall], '均值大的柱尖半径更小（' + keyBig + ' ' + tips[keyBig]
  + ' < ' + keySmall + ' ' + tips[keySmall] + '）');
ok(tips[keyBig] > 0, '柱尖半径是正数');

/* ---- 5. 误差棒口径切换：柱子不动，误差棒长度变 ---- */
const sdSvg = PHB.render(d, Object.assign({}, PHB.DEFAULT_STYLE, { errType: 'sd' }));
const seSvg = PHB.render(d, Object.assign({}, PHB.DEFAULT_STYLE, { errType: 'se' }));
const ciSvg = PHB.render(d, Object.assign({}, PHB.DEFAULT_STYLE, { errType: 'ci' }));
ok(sdSvg !== seSvg && seSvg !== ciSvg, '三种口径画出来的误差棒不一样');
const nDash = (s) => (s.match(/stroke="#111111" stroke-width="1.15" stroke-dasharray="3 2.2"/g) || []).length;
/* 橙子 19 格 n=1 + 梨子长春/郑州两格两个重复值相同（sd=0）→ 76−19−2 = 55 根 */
ok(nDash(sdSvg) === 55, '55 根误差棒，实际 ' + nDash(sdSvg));
ok(nDash(PHB.render(d, Object.assign({}, PHB.DEFAULT_STYLE, { errType: 'sd', errWidth: 0 }))) === 0,
  '误差棒线宽 0 就不画');

/* ---- 6. 刻度 / 物质名 / 图例 / 中心 ---- */
const texts = Array.from(svg.matchAll(/<text[^>]*>([^<]*)<\/text>/g)).map((m) => m[1]);
const nums = texts.filter((t) => /^\d+$/.test(t));
ok(nums.slice(-6).join(',') === '0,150,300,450,600,750',
  '径向轴刻度 0/150/300/450/600/750（画在柱之后，所以是最后 6 个数字），实际 ' + nums.slice(-6).join(','));
ok(d.items.every((nm) => texts.indexOf(nm) >= 0), '19 个物质名都在圆外');
ok(['香蕉', '苹果', '梨子', '橙子'].every((g) => texts.indexOf(g) >= 0), '图例四个分组都在');
ok(nums.filter((t) => t === '750').length === 1, '轴顶 750 只写一次');
const noLeg = PHB.render(d, Object.assign({}, PHB.DEFAULT_STYLE, { legend: false }));
ok(!['香蕉', '苹果', '梨子', '橙子'].some((g) => Array.from(
  noLeg.matchAll(/<text[^>]*>([^<]*)<\/text>/g)).map((m) => m[1]).indexOf(g) >= 0), '关掉图例就不写分组名');

/* ---- 7. 中心文字 / 标题 / 尺寸 ---- */
const t2 = PHB.render(d, Object.assign({}, PHB.DEFAULT_STYLE, { centerText: 'n=76', titleText: '城市水果' }));
ok(t2.indexOf('>n=76<') > 0, '中心文字能写');
ok(t2.indexOf('>城市水果<') > 0, '标题能写');
const big2 = PHB.render(d, Object.assign({}, PHB.DEFAULT_STYLE, { width: 900, height: 900 }));
ok(big2.indexOf('width="900" height="900"') > 0, '画布尺寸可调');

/* ---- 8. 脏表：缺值 / 空分组 / 全角空格 ---- */
const dirty = [['type', 'A', 'B'], ['甲', 1, ''], ['', 2, 3], ['甲', 3, 4], ['乙', null, 5]];
const dd = PHB.parse(dirty);
ok(dd.groups.join(',') === '甲,乙', '空分组行跳过，实际 ' + dd.groups.join(','));
ok(dd.skipped === 1, '跳过 1 行空分组，实际 ' + dd.skipped);
ok(dd.leaves.length === 3, '甲A / 甲B / 乙B 三格，实际 ' + dd.leaves.length);
ok(Math.abs(dd.leaves.find((l) => l.g === '甲' && l.name === 'A').mean - 2) < 1e-9, '甲A 均值 (1+3)/2=2');

/* ---- 9. 空表 ---- */
ok(PHB.parse([]).empty === true, '空表返回 empty');
ok(PHB.render(PHB.parse([]), PHB.DEFAULT_STYLE).indexOf('没有可画的数据') > 0, '空表有提示文案');

/* ---- 10. CSV ---- */
const csv = PHB.toCsv(d).split('\n');
ok(csv[0] === 'group,name,n,mean,sd,se,ci95', 'CSV 表头');
ok(csv.length === 77, 'CSV 表头 + 76 行，实际 ' + csv.length);

console.log('polarhangbar core check: ' + pass + ' 项通过');
