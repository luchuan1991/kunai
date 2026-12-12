/* 动态柱状图内核离线自检：node tests/barrace_core_check.js */
const fs = require('fs');
const path = require('path');
const ROOT = path.resolve(__dirname, '..');
const win = {};
new Function('window', fs.readFileSync(path.join(ROOT, 'static/tools/barrace/barrace_core.js'), 'utf8'))(win);
const B = win.BAR;
let pass = 0;
function ok(c, m) { if (!c) { console.error('FAIL ' + m); process.exitCode = 1; return; } pass++; }

const demo = JSON.parse(fs.readFileSync(path.join(ROOT, 'static/tools/barrace/demo_data.json'), 'utf8'));
const d = B.parse(demo.rows);
ok(d.names.length === 19, '19 个国家，实际 ' + d.names.length);
ok(d.frames.length === 11, '11 帧，实际 ' + d.frames.length);
ok(d.frames[0] === '2000' && d.frames[10] === '2010', '帧名是年份，实际 ' + d.frames[0] + '~' + d.frames[10]);
ok(d.data[0].length === 11, '每行 11 个值');
ok(d.skipped === 0, '没有跳过');

const svg = B.render(d, Object.assign({}, B.DEFAULT_STYLE, { frame: 10 }));
ok(d.frameName === '2010', '默认最后一帧 2010，实际 ' + d.frameName);
ok(svg.indexOf('>2010<') > 0, '年份水印写在图上');
const bars = Array.from(svg.matchAll(/<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)" rx="[\d.]+" ry="[\d.]+" fill="(#[0-9A-F]{6})"><title>/g));
ok(bars.length === 19, '19 根条，实际 ' + bars.length);
const ws = bars.map((b) => +b[3]);
ok(ws.every((w) => w > 0), '每根都有长度');
ok(ws[0] >= ws[ws.length - 1], '默认从大到小（首条不短于末条）');

/* 排序：desc 时最大值在顶上 */
const asc = B.render(d, Object.assign({}, B.DEFAULT_STYLE, { frame: 10, sort: 'asc' }));
const ascBars = Array.from(asc.matchAll(/<rect x="[\d.]+" y="[\d.]+" width="([\d.]+)" height="[\d.]+" rx="[\d.]+" ry="[\d.]+" fill="#[0-9A-F]{6}"><title>/g)).map((m) => +m[1]);
ok(ascBars[0] <= ascBars[ascBars.length - 1], 'asc 时最小值在顶上');

/* 换帧：条长会变（国家名不变） */
const f0 = B.render(d, Object.assign({}, B.DEFAULT_STYLE, { frame: 0 }));
ok(f0 !== svg, '不同帧画出来不同');
ok(d.frameUsed === 0, 'frameUsed 跟着走');

/* 颜色跟名目：同一国家不同帧颜色一致 */
const idx = d.names.indexOf('China');
const colAt = (s) => {
  const m = s.match(new RegExp('<rect x="[\\d.]+" y="[\\d.]+" width="[\\d.]+" height="[\\d.]+" rx="[\\d.]+" ry="[\\d.]+" fill="(#[0-9A-F]{6})"><title>China'));
  return m ? m[1] : null;
};
ok(colAt(f0) === colAt(svg), 'China 在两帧里颜色相同（跟名目走）');

/* 开关 */
const noWm = B.render(d, Object.assign({}, B.DEFAULT_STYLE, { watermark: false }));
ok(noWm.indexOf('>2010<') < 0, '关水印后不写年份');
const withTicks = B.render(d, Object.assign({}, B.DEFAULT_STYLE, { xTicks: true }));
ok((withTicks.match(/<text/g) || []).length > (svg.match(/<text/g) || []).length, '开底部刻度多出文字');

ok(B.parse([]).empty === true, '空表返回 empty');
ok(B.render(B.parse([]), B.DEFAULT_STYLE).indexOf('没有可画的数据') > 0, '空表有提示');
const dirty = B.parse([['Group', 2000, 2001], ['甲', 1, 2], ['', 3, 4], ['乙', 5, 6]]);
ok(dirty.names.length === 2 && dirty.skipped === 1, '空名目跳过');
ok(B.toCsv(d).split('\n').length === 20, 'CSV 表头 + 19 行');
ok(B.toCsv(d).split('\n')[0] === 'name,2000,2001,2002,2003,2004,2005,2006,2007,2008,2009,2010', 'CSV 表头带年份');

console.log('barrace core check: ' + pass + ' 项通过');
