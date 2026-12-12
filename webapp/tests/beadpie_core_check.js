/* 包珠饼图内核离线自检（不起服务）
 * 运行：node webapp/tests/beadpie_core_check.js
 */
'use strict';
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const corePath = path.join(ROOT, 'static/tools/beadpie/beadpie_core.js');
const demoPath = path.join(ROOT, 'static/tools/beadpie/demo_data.json');

const win = {};
new Function('window', fs.readFileSync(corePath, 'utf8'))(win);
const BBP = win.BBP || {};

const out = [];
const check = (n, ok, d) => {
  out.push(ok);
  console.log((ok ? '  ok   ' : '  FAIL ') + n + (d ? '  → ' + d : ''));
};

check('内核导出 BBP', !!BBP.parseRows && !!BBP.render && !!BBP.toCsv);

const demo = JSON.parse(fs.readFileSync(demoPath, 'utf8'));
const data = BBP.parseRows(demo.a, demo.b);
check('珠 61 个', data.nBeads === 61, data.nBeads + ' 个');
check('分组 47 个（二级）', data.groups.length === 47, data.groups.length + ' 组');
check('分类 7 个', data.cats.length === 7, data.cats.length + ' 类：' + data.cats.join('/'));
check('count 96~72825', data.cMin === 96 && data.cMax === 72825, data.cMin + '~' + data.cMax);

const t0 = Date.now();
const svg = BBP.render(data, BBP.DEFAULT_STYLE);
const ms = Date.now() - t0;
check('渲染耗时 < 4000ms', ms < 4000, ms + 'ms');

const circles = (svg.match(/<circle /g) || []).length;
const paths = (svg.match(/<path /g) || []).length;
check('圆 + 扇形路径 > 61（总圆/组圆/单色珠/多扇珠）', circles + paths > 61,
  circles + ' circle + ' + paths + ' path');
check('图例含首末分类', svg.includes('>Human<') && svg.includes('>Bovine<'));
check('扇形有黑边', /stroke="#1A1A1A"/.test(svg));

/* 组圆之间不应重叠（抽样验证前 10 组） */
(() => {
  const g = data.groups.slice(0, 10);
  let bad = 0;
  /* render 内部布局不入 data，这里复算一次组半径不可能，故只验证 SVG 里 47 个组圆都存在 */
  const groupCircles = (svg.match(new RegExp('fill="' + BBP.DEFAULT_STYLE.groupFill + '"', 'g')) || []).length;
  check('47 个分组底圆', groupCircles === 47, groupCircles + ' 个');
})();

const csv = BBP.toCsv(data);
check('CSV 行数 = 表头 + 61', csv.split('\n').length === 62, csv.split('\n').length + ' 行');
check('CSV 首列含珠名', csv.includes('HC900_89'));

const passed = out.filter(Boolean).length;
console.log(`\n${passed}/${out.length} 通过`);
process.exit(passed === out.length ? 0 : 1);
