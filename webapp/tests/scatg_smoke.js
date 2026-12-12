/* 多组渐变散点图工具卡冒烟：图库有卡 → 点开挂载 → 示例出图 → 三页签与分组。
 *
 * 运行：node webapp/tests/scatg_smoke.js http://127.0.0.1:8019
 */
'use strict';
const { loadPage, waitFor } = require('./_page');

const BASE = process.argv[2] || 'http://127.0.0.1:8000';

(async () => {
  const { doc, errors, sleep, win } = await loadPage(BASE, '#/figures');
  const out = [];
  const check = (n, ok, d) => {
    out.push(ok);
    console.log((ok ? '  ok   ' : '  FAIL ') + n + (d ? '  → ' + d : ''));
  };
  const bodyText = () => doc.body.textContent || '';

  const meta = await win.eval(`fetch('/api/charts/catalog').then((r) => r.json())`);
  const charts = (meta && (meta.charts || meta.catalog || meta.items)) || [];
  const card = charts.find ? charts.find((c) => c.id === 'scatter_grad') : null;
  check('目录含 scatter_grad 卡', !!card);
  check('工具卡 tool=scatg', !!card && card.tool === 'scatg', card && card.tool);

  await win.eval(`location.hash = '#/figure/scatter_grad'`);
  await sleep(300);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 3000);
  check('工具页挂载并出图', mounted);

  const svg = doc.querySelector('#tk-plot svg');
  const txt = svg ? svg.outerHTML : '';
  const cnt = (tag) => (svg ? svg.querySelectorAll(tag).length : 0);
  const marks = cnt('circle') + cnt('path');
  check('1260 个散点（圆+三角）', marks >= 1260, marks + ' 个标记');
  check('14 个年龄段', ['1_4','65_69'].every((s) => txt.includes(s)));
  check('色标条渐变', txt.includes('sg-cbar'));
  check('形状图例 Both/Male/Female', ['Both','Male','Female'].every((s) => txt.includes(s)));
  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText().includes(s)));
  check('图形设置分组', ['图表设置','标题设置','坐标轴设置','图例设置','图形大小'].every((s) => bodyText().includes(s)));
  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const passed = out.filter(Boolean).length;
  console.log(`\n${passed}/${out.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(passed === out.length ? 0 : 1);
})();
