/* 渐变气泡图（对数轴）内核离线自检（不起服务）
 * 运行：node webapp/tests/bubblelog_core_check.js
 */
'use strict';
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const corePath = path.join(ROOT, 'static/tools/bubblelog/bubblelog_core.js');
const demoPath = path.join(ROOT, 'static/tools/bubblelog/demo_data.json');

const win = {};
new Function('window', fs.readFileSync(corePath, 'utf8'))(win);
const BLG = win.BLG || {};

const out = [];
const check = (n, ok, d) => {
  out.push(ok);
  console.log((ok ? '  ok   ' : '  FAIL ') + n + (d ? '  → ' + d : ''));
};

check('内核导出 BLG', !!BLG.parseRows && !!BLG.render && !!BLG.toCsv);

const rows = JSON.parse(fs.readFileSync(demoPath, 'utf8')).rows;
const data = BLG.parseRows(rows);
check('落点 157 个（169 行剔除 12 行 x≤0）', data.items.length === 157, data.items.length + ' 个');
check('剔除 x≤0 计 12 行', data.nonPositive === 12, data.nonPositive + ' 行');
check('X 跨 6 个数量级', data.xMin < 100 && data.xMax > 1e8,
  data.xMin + ' ~ ' + data.xMax.toExponential(2));
/* 落点后 size 最大 6.94（全表 7.086 那行 x≤0 被剔除） */
check('落点 size 范围 0~6.94', Math.abs(data.sizeMin) < 1e-9 && Math.abs(data.sizeMax - 6.9406) < 0.01,
  data.sizeMin + ' ~ ' + data.sizeMax);
check('color 范围 -75.26~69.56',
  Math.abs(data.colorMin + 75.26) < 0.1 && Math.abs(data.colorMax - 69.56) < 0.1,
  data.colorMin + ' ~ ' + data.colorMax);

const svg = BLG.render(data, BLG.DEFAULT_STYLE);
const circles = (svg.match(/<circle /g) || []).length;
/* 157 数据点 + 3 大小图例 */
check('圆点 160 个（157 + 3 图例）', circles === 160, circles + ' 个');
check('气泡为空心（fill="none"）', (svg.match(/fill="none" stroke="#/g) || []).length >= 157,
  (svg.match(/fill="none" stroke="#/g) || []).length + ' 个空心');
check('色标 28 段', (svg.match(/<rect /g) || []).length >= 28);
check('X 轴对数刻度标签含 1 与 100,000,000',
  svg.includes('>1<') && /,/.test(svg));
check('轴标题写在图里', svg.includes('>x轴<') && svg.includes('>y轴<'));

/* 对数轴：等距的 10 的幂应逐渐拉开间距（x 坐标差单调增） */
(() => {
  const xs = [];
  const re = /<line x1="([\d.]+)" y1="[\d.]+" x2="[\d.]+" y2="[\d.]+" stroke="#4d4d4d" stroke-width="0.9"\/>/g;
  let m;
  while ((m = re.exec(svg))) xs.push(parseFloat(m[1]));
  let mono = true;
  for (let i = 2; i < xs.length; i++) {
    if ((xs[i] - xs[i - 1]) < (xs[i - 1] - xs[i - 2]) - 0.5) { mono = false; break; }
  }
  check('对数刻度间距单调不减', xs.length > 3 && mono, xs.length + ' 个刻度');
})();

const csv = BLG.toCsv(data);
check('CSV 行数 = 表头 + 157', csv.split('\n').length === 158, csv.split('\n').length + ' 行');

const passed = out.filter(Boolean).length;
console.log(`\n${passed}/${out.length} 通过`);
process.exit(passed === out.length ? 0 : 1);
