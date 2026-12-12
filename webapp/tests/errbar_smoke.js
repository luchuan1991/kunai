/* 误差折线图工具卡冒烟：图库有卡 → 点开挂载 → 示例出图 → 三页签与分组。
 *
 * 运行：node webapp/tests/errbar_smoke.js http://127.0.0.1:8019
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
  const card = charts.find ? charts.find((c) => c.id === 'error_line') : null;
  check('目录含 error_line 卡', !!card);
  check('工具卡 tool=errbar', !!card && card.tool === 'errbar', card && card.tool);

  await win.eval(`location.hash = '#/figure/error_line'`);
  await sleep(300);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 3000);
  check('工具页挂载并出图', mounted);

  const svg = doc.querySelector('#tk-plot svg');
  const txt = svg ? svg.outerHTML : '';
  const cnt = (tag) => (svg ? svg.querySelectorAll(tag).length : 0);
  check('2 条折线', cnt('path') === 2, cnt('path') + ' 条');
  check('6 个数据点 + 图例圆', cnt('circle') === 8, cnt('circle') + ' 个');
  check('X 三档 0.3/0.9/1.8', ['0.3','0.9','1.8'].every((s) => txt.includes('>' + s + '</text>')));
  check('误差棒口径标注', txt.includes('误差棒'));
  check('聚合结果表 6 行', (doc.querySelectorAll('#eb-table tbody tr').length) === 6,
    doc.querySelectorAll('#eb-table tbody tr').length + ' 行');
  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText().includes(s)));
  check('图形设置分组', ['文本样式','标题设置','图形设置','图形颜色','图形大小'].every((s) => bodyText().includes(s)));
  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const passed = out.filter(Boolean).length;
  console.log(`\n${passed}/${out.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(passed === out.length ? 0 : 1);
})();
