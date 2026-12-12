/* 甘特图内核离线自检：node tests/gantt_core_check.js */
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const core = fs.readFileSync(path.join(ROOT, 'static/tools/gantt/gantt_core.js'), 'utf8');
const win = {};
new Function('window', core)(win);
const GAN = win.GAN;
if (!GAN) throw new Error('内核没挂到 window.GAN 上');

let pass = 0;
function ok(cond, msg) {
  if (!cond) { console.error('FAIL ' + msg); process.exitCode = 1; return; }
  pass++;
}

const demo = JSON.parse(fs.readFileSync(path.join(ROOT, 'static/tools/gantt/demo_data.json'), 'utf8'));
const d = GAN.parse(demo.rows);

/* ---- 1. 三列解析 ---- */
ok(d.items.length === 16, '16 个项目，实际 ' + d.items.length);
ok(d.items[0].name === 'A' && d.items[15].name === 'P', '行序 A→P');
ok(d.items[0].start === 0 && d.items[0].end === 11, 'A 是 0→11');
ok(d.axisType === 'num', '数字轴');
ok(d.tMin === 0 && d.tMax === 82, '时间轴 0~82，实际 ' + d.tMin + '~' + d.tMax);
ok(d.skipped === 0, '没有跳过');

/* ---- 2. 倒着写起止也纠正过来 ---- */
const rev = GAN.parse([['type', 'start', 'end'], ['X', 30, 10], ['Y', 5, 5]]);
ok(rev.items[0].start === 10 && rev.items[0].end === 30, '开始>结束时自动对调');
ok(rev.items[1].start === 5 && rev.items[1].end === 5, '起止相同允许（零工期）');

/* ---- 3. 日期轴 ---- */
const dt = GAN.parse([['type', 'start', 'end'],
  ['任务1', '2026-01-05', '2026-01-12'], ['任务2', '2026/1/10', '2026.1.20'], ['任务3', '20260115', '20260118']]);
ok(dt.axisType === 'date', '识别成日期轴');
ok(dt.items.length === 3, '3 个日期项目');
ok(dt.items[0].end - dt.items[0].start === 7, '1 月 5 日到 12 日是 7 天，实际 ' + (dt.items[0].end - dt.items[0].start));
ok(dt.items[1].start - dt.items[0].start === 5, '1/10 − 1/5 = 5 天');
const dsvg = GAN.render(dt, GAN.DEFAULT_STYLE);
ok(/<text[^>]*>01-05<\/text>/.test(dsvg) || /<text[^>]*>01-1\d<\/text>/.test(dsvg), '日期刻度写成月-日');

/* ---- 4. 渲染骨架 ---- */
const svg = GAN.render(d, GAN.DEFAULT_STYLE);
ok(svg.indexOf('<svg') === 0 && svg.indexOf('</svg>') > 0, '出完整 svg');
const bars = Array.from(svg.matchAll(/<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)" rx="([\d.]+)" ry="[\d.]+" fill="(#[0-9A-F]{6})"/g));
ok(bars.length === 16, '16 根横条，实际 ' + bars.length);
const labels = Array.from(svg.matchAll(/<text[^>]*font-size="12"[^>]*>([^<]*)<\/text>/g)).map((m) => m[1]);
ok(labels.indexOf('11') >= 0 && labels.indexOf('33') >= 0, '条上写的是时长（11 / 33）');

/* ---- 5. 条长 ∝ 工期 ---- */
const wA = +bars[0][3];
const wC = +bars[2][3];
ok(Math.abs(wC / wA - 33 / 11) < 0.02, 'C/A 条长比 ≈ 33/11，实际 ' + (wC / wA).toFixed(3));
const wN = +bars[13][3];
ok(Math.abs(wN / wA - 16 / 11) < 0.02, 'N/A 条长比 ≈ 16/11');

/* ---- 6. 条的位置按开始时间对齐 ---- */
const xA = +bars[0][1];
const xC = +bars[2][1];
ok(xC > xA, 'C 比 A 晚开工，起点更靠右');
ok(Math.abs((xC - xA) / wA - 12 / 11) < 0.05, 'A→C 的起点差 ≈ 12 个时间单位');

/* ---- 7. 颜色 / 圆角 / 白描边 ---- */
const fills = bars.map((m) => m[6]);
ok(fills[0] === '#C7CC3C' && fills[2] === '#72C9E5' && fills[13] === '#2595A1', '前三/深青色对得上原图');
ok(+bars[0][5] > 0, '有圆角');
ok(svg.indexOf('paint-order="stroke"') > 0, '条上文字有白描边');

/* ---- 8. 开关 ---- */
const noLabel = GAN.render(d, Object.assign({}, GAN.DEFAULT_STYLE, { labelShow: false }));
ok((noLabel.match(/font-size="12"/g) || []).length === (noLabel.match(/text-anchor="end"/g) || []).length, '关标签后只剩项目名');
const dur = GAN.render(d, Object.assign({}, GAN.DEFAULT_STYLE, { labelMode: 'name' }));
ok(dur.indexOf('>A<') > 0, '标签切成项目名');
const grid = GAN.render(d, Object.assign({}, GAN.DEFAULT_STYLE, { gridY: true }));
ok((grid.match(/<line/g) || []).length > (svg.match(/<line/g) || []).length, '开 Y 网格线多出横线');
const t2 = GAN.render(d, Object.assign({}, GAN.DEFAULT_STYLE, { titleText: '项目排期', xTitle: '周', yTitle: '任务' }));
ok(t2.indexOf('>项目排期<') > 0 && t2.indexOf('>周<') > 0 && t2.indexOf('>任务<') > 0, '标题与轴标题都能改');

/* ---- 9. 刻度与轴 ---- */
ok(d.ticks.join(',') === '0,10,20,30,40,50,60,70,80', '刻度 0/10/…/80，实际 ' + d.ticks.join(','));
const tickTxt = Array.from(svg.matchAll(/<text[^>]*font-size="11"[^>]*>([^<]*)<\/text>/g)).map((m) => m[1]);
ok(tickTxt.slice(0, 9).join(',') === '0,10,20,30,40,50,60,70,80', '刻度文字对');

/* ---- 10. 脏表 / 空表 / CSV ---- */
const dirty = [['type', 'start', 'end'], ['甲', 1, 5], ['', 2, 6], ['乙', 'x', 9]];
const dd = GAN.parse(dirty);
ok(dd.items.length === 1 && dd.skipped === 2, '空名与坏起止各跳一行，实际 ' + dd.items.length + '/' + dd.skipped);
ok(GAN.parse([]).empty === true, '空表返回 empty');
ok(GAN.render(GAN.parse([]), GAN.DEFAULT_STYLE).indexOf('没有可画的数据') > 0, '空表有提示');
const csv = GAN.toCsv(d).split('\n');
ok(csv[0] === 'name,start,end,duration' && csv.length === 17, 'CSV 表头 + 16 行，实际 ' + csv.length);

console.log('gantt core check: ' + pass + ' 项通过');
