/* 日历饼图内核离线自检：node tests/calpie_core_check.js */
const fs = require('fs');
const path = require('path');
const ROOT = path.resolve(__dirname, '..');
const win = {};
new Function('window', fs.readFileSync(path.join(ROOT, 'static/tools/calpie/calpie_core.js'), 'utf8'))(win);
const C = win.CLP;
let pass = 0;
function ok(c, m) { if (!c) { console.error('FAIL ' + m); process.exitCode = 1; return; } pass++; }

const demo = JSON.parse(fs.readFileSync(path.join(ROOT, 'static/tools/calpie/demo_data.json'), 'utf8'));
const d = C.parse(demo.rows);
ok(d.days.length === 31, '31 天，实际 ' + d.days.length);
ok(d.parts.join(',') === 'Work,Entertainment,Sleep', '三个项目');
ok(d.month === '2024-01', '月份 2024-01，实际 ' + d.month);
ok(d.days[0].sum === 24 && d.days[1].sum === 24, '首日合计 24 小时');

const svg = C.render(d, C.DEFAULT_STYLE);
ok(svg.indexOf('<svg') === 0 && svg.indexOf('</svg>') > 0, '出完整 svg');
ok(d.firstW === 1, '2024-01-01 是周一（firstW=1），实际 ' + d.firstW);
const pies = (svg.match(/<path d="M[\d.]+ [\d.]+L/g) || []).length;
ok(pies > 60, '扇区数量够多，实际 ' + pies);
ok((svg.match(/<text[^>]*>(Sun|Mon|Tue|Wed|Thu|Fri|Sat)<\/text>/g) || []).length === 7, '7 个星期表头');
ok(svg.indexOf('>2024-01<') > 0, '月份标题在');
ok((svg.match(/>01</g) || []).length >= 1, '日号补零（01）');
ok(['#6C8FE0', '#C0399F', '#F5A63C'].every((c) => svg.indexOf(c) > 0), '三色都在');

ok(C.parse([]).empty === true, '空表返回 empty');
ok(C.render(C.parse([]), C.DEFAULT_STYLE).indexOf('没有可画的数据') > 0, '空表有提示');
const dirty = C.parse([['d', 'A', 'B'], ['2024-01-01', 1, 2], ['x', 3, 4], ['2024-01-02', 5, 6]]);
ok(dirty.days.length === 2 && dirty.skipped === 1, '坏日期跳过');
ok(C.toCsv(d).split('\n').length === 32, 'CSV 表头 + 31 行');
ok(C.toCsv(d).split('\n')[1].startsWith('2024-01-01'), 'CSV 首行是 2024-01-01');
const t2 = C.render(d, Object.assign({}, C.DEFAULT_STYLE, { titleText: '作息日历' }));
ok(t2.indexOf('>作息日历<') > 0, '标题能写');
ok(C.render(d, Object.assign({}, C.DEFAULT_STYLE, { width: 900, height: 760 })).indexOf('width="900" height="760"') > 0, '画布尺寸可调');

console.log('calpie core check: ' + pass + ' 项通过');
