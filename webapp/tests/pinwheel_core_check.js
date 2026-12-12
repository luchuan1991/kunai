/* 风车柱状图内核离线自检：node tests/pinwheel_core_check.js */
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const core = fs.readFileSync(path.join(ROOT, 'static/tools/pinwheel/pinwheel_core.js'), 'utf8');
const win = {};
new Function('window', core)(win);
const PIN = win.PIN;
if (!PIN) throw new Error('内核没挂到 window.PIN 上');

let pass = 0;
function ok(cond, msg) {
  if (!cond) { console.error('FAIL ' + msg); process.exitCode = 1; return; }
  pass++;
}

const demo = JSON.parse(fs.readFileSync(path.join(ROOT, 'static/tools/pinwheel/demo_data.json'), 'utf8'));
const d = PIN.parse(demo.rows);

/* ---- 1. 解析 ---- */
ok(d.groups.map((g) => g.name).join(',') === 'A,B,C,D', '四组 A~D，实际 ' + d.groups.map((g) => g.name).join(','));
ok(d.groups.map((g) => g.items.length).join(',') === '8,3,10,10', '各组叶片数 8/3/10/10');
ok(d.nGroup === 4 && d.vmax === 100, '四台风车，全表最大 100');
ok(d.groups[0].max === 80, 'A 组内最大 80');
ok(d.skipped === 0, '没有跳过');

/* ---- 2. 渲染骨架 ---- */
const svg = PIN.render(d, PIN.DEFAULT_STYLE);
ok(svg.indexOf('<svg') === 0 && svg.indexOf('</svg>') > 0, '出完整 svg');
const wedges = Array.from(svg.matchAll(/<path d="([^"]+)" fill="(#[0-9A-F]{6})"[^>]*><title>([^<]*)<\/title>/g));
ok(wedges.length === 31, '31 片扇叶，实际 ' + wedges.length);
ok((svg.match(/<circle/g) || []).length === 4, '四个中心孔');

/* ---- 3. 同一台风车里按本组最大值归一 ---- */
function outerR(p) { return Math.max.apply(null, Array.from(p.matchAll(/A([\d.]+) [\d.]+ 0/g)).map((x) => +x[1])); }
const aMax = wedges.filter((m) => /^A · /.test(m[3])).reduce((a, m) => Math.max(a, outerR(m[1])), 0);
const aMin = wedges.filter((m) => /^A · /.test(m[3])).reduce((a, m) => Math.min(a === 0 ? 1e9 : a, outerR(m[1])), 1e9);
ok(aMax > aMin, 'A 组内长短不一');
/* A 组最大 80 的那片应到 R，A 组里 20 的那片应到 1/4 处 */
const a80 = wedges.find((m) => /A · type 8：80/.test(m[3]));
const a20 = wedges.find((m) => /A · type 1：20/.test(m[3]));
/* 叶长要扣掉中心孔 r0 再比：R×0.12 是孔半径 */
const r0 = d.R * 0.12;
const len20 = outerR(a20[1]) - r0;
const len80 = outerR(a80[1]) - r0;
ok(Math.abs(len20 / len80 - 0.25) < 0.02, 'A 组 20/80 的叶长比约 1:4，实际 ' + (len20 / len80).toFixed(3));

/* ---- 4. 颜色按亚组序号循环 ---- */
const firstColors = wedges.filter((m) => /^A · /.test(m[3])).map((m) => m[2]);
ok(firstColors[0] === PIN.PALETTES.original.colors[0], 'A 组第一片用调色板首色');
ok(new Set(wedges.map((m) => m[2])).size >= 8, '至少用到 8 种颜色');

/* ---- 5. 叶尖文字与中心文字 ---- */
const texts = Array.from(svg.matchAll(/<text[^>]*>([^<]*)<\/text>/g)).map((m) => m[1]);
/* 叶尖标签都带 rotate，图例里那 8 个没有 */
const tipTexts = Array.from(svg.matchAll(/<text[^>]*transform="rotate\([^"]*\)">([^<]*)<\/text>/g)).map((m) => m[1]);
ok(tipTexts.filter((t) => /^type \d+$/.test(t)).length === 31, '31 个叶尖标签，实际 '
  + tipTexts.filter((t) => /^type \d+$/.test(t)).length);
ok(['A', 'B', 'C', 'D'].every((t) => texts.indexOf(t) >= 0), '四个中心组名');
ok(texts.indexOf('type 21') >= 0 && texts.indexOf('type 40') >= 0, 'C/D 组的亚组名也在');

/* ---- 6. 图例按第一组的亚组名 ---- */
ok(texts.filter((t) => /^type [1-8]$/.test(t)).length >= 8, '图例列了 A 组 8 个亚组');

/* ---- 7. 开关 ---- */
const noText = PIN.render(PIN.parse(demo.rows), Object.assign({}, PIN.DEFAULT_STYLE, { showBarText: false }));
ok((noText.match(/transform="rotate\([^"]*\)">type/g) || []).length === 0, '关掉叶尖文字后不再有旋转标签');
const noLeg = PIN.render(PIN.parse(demo.rows), Object.assign({}, PIN.DEFAULT_STYLE, { legend: false }));
ok(noLeg.length < svg.length, '关掉图例后更短');
const noCenter = PIN.render(PIN.parse(demo.rows), Object.assign({}, PIN.DEFAULT_STYLE, { centerTextSize: 0 }));
ok((noCenter.match(/>A<\/text>/g) || []).length === 1, '中心字号 0 时只剩图例标题那个 A');

/* ---- 8. 布局：≤3 组一行、4 组两列 ---- */
const three = PIN.parse([['g', 't', 'v'], ['A', 'x', 1], ['B', 'y', 2], ['C', 'z', 3]]);
ok(three.nGroup === 3, '三组');
const two = PIN.parse([['g', 't', 'v'], ['A', 'x', 1], ['B', 'y', 2]]);
ok(PIN.render(two, PIN.DEFAULT_STYLE).indexOf('<circle') > 0, '两组也能出图');

/* ---- 9. 脏数据与兜底 ---- */
const dirty = PIN.parse([['group', 'type', 'value'], ['A', 'x', 'NA'], ['A', 'y', 3], ['', 'z', 4]]);
ok(dirty.skipped === 2 && dirty.groups[0].items.length === 1, '脏行跳过：' + dirty.skipped + '/' + dirty.groups[0].items.length);
ok(PIN.parse([]).empty, '空表标记 empty');
ok(PIN.render(PIN.parse([]), PIN.DEFAULT_STYLE).indexOf('没有可画的数据') > 0, '空表出提示');

/* ---- 10. CSV ---- */
const csv = PIN.toCsv(d).split('\n');
ok(csv.length === 32 && csv[0] === 'group,type,value', 'CSV 32 行含表头，实际 ' + csv.length);

console.log('pinwheel core check: ' + pass + ' 项通过');
