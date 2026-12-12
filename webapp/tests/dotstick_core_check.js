/* 分组点棒图内核离线自检（不起服务，直接加载 core + demo 验证 SVG 输出）
 * 运行：node webapp/tests/dotstick_core_check.js
 */
'use strict';
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const corePath = path.join(ROOT, 'static/tools/dotstick/dotstick_core.js');
const demoPath = path.join(ROOT, 'static/tools/dotstick/demo_data.json');

const win = {};
new Function('window', fs.readFileSync(corePath, 'utf8'))(win);
const GDS = win.GDS || {};

const out = [];
const check = (n, ok, d) => {
  out.push(ok);
  console.log((ok ? '  ok   ' : '  FAIL ') + n + (d ? '  → ' + d : ''));
};

check('内核导出 GDS', !!GDS.parseRows && !!GDS.render && !!GDS.toCsv);

const rows = JSON.parse(fs.readFileSync(demoPath, 'utf8')).rows;
const data = GDS.parseRows(rows);
check('解析到 57 条通路', data.items.length === 57, data.items.length + ' 条');
check('解析到 9 个分类', data.cats.length === 9, data.cats.length + ' 类');
check('无跳过行', data.skipped === 0, data.skipped + ' 行被跳');
check('DA 范围 -0.25~1.25',
  Math.abs(data.daMin + 0.25) < 1e-9 && Math.abs(data.daMax - 1.25) < 1e-9,
  data.daMin + ' ~ ' + data.daMax);
check('log2 范围 0.6~4',
  Math.abs(data.log2Min - 0.6) < 1e-9 && Math.abs(data.log2Max - 4) < 1e-9,
  data.log2Min + ' ~ ' + data.log2Max);

const svg = GDS.render(data, GDS.DEFAULT_STYLE);
const circles = (svg.match(/<circle /g) || []).length;
const lines = (svg.match(/<line /g) || []).length;
check('圆点 69 个（57+9+3）', circles === 69, circles + ' 个');
check('棒线 ≥ 57 根', lines >= 57, lines + ' 条');
check('零线虚线', /stroke-dasharray="3 3"/.test(svg));
check('通路名在右侧文字中', svg.includes('Glycolysis/Gluconeogenesis'));
check('分类图例标题', svg.includes('Pathway Category'));
check('大小图例含 log2', /log2\(Annotated metabolites\)/.test(svg));
check('X 轴标题 DA Score', svg.includes('>DA Score<'));
check('9 个分类图例文字齐全',
  data.cats.every((c) => svg.includes(c)), '');

/* 边界：负值棒线往左，正值往右 */
const neg = data.items.filter((d) => d.da < 0).length;
check('存在负值通路（棒线向左）', neg > 0, neg + ' 条负值');

const csv = GDS.toCsv(data);
check('CSV 行数 = 表头 + 57', csv.split('\n').length === 58, csv.split('\n').length + ' 行');

const passed = out.filter(Boolean).length;
console.log(`\n${passed}/${out.length} 通过`);
process.exit(passed === out.length ? 0 : 1);
