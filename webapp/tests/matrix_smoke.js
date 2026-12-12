/* 矩阵折线图工具卡冒烟：图库有卡 → 点开挂载 → 示例出图 → 三页签与分组。
 *
 * 运行：node webapp/tests/matrix_smoke.js http://127.0.0.1:8019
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
  const card = charts.find ? charts.find((c) => c.id === 'matrix_line') : null;
  check('目录含 matrix_line 卡', !!card);
  check('工具卡 tool=matrix', !!card && card.tool === 'matrix', card && card.tool);

  await win.eval(`location.hash = '#/figure/matrix_line'`);
  await sleep(300);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 3000);
  check('工具页挂载并出图', mounted);

  const svg = doc.querySelector('#tk-plot svg');
  const txt = svg ? svg.outerHTML : '';
  const cnt = (tag) => (svg ? svg.querySelectorAll(tag).length : 0);
  check('4 个小图 = 8 条折线', cnt('path') === 8, cnt('path') + ' 条');
  check('四个分组标题', ['Apoc1','Apoa2','Apoc3','Ldlr'].every((s) => txt.includes(s)));
  check('X 三档 3/4/6 mo.', ['3 mo.','4 mo.','6 mo.'].every((s) => txt.includes(s)));
  check('变量图例 WD/Rev', txt.includes('WD') && txt.includes('Rev'));
  check('参数设置页签', bodyText().includes('参数设置'));
  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText().includes(s)));
  check('图形设置分组', ['文本样式','图形设置','XY轴设置','图形颜色','图例设置','图形大小'].every((s) => bodyText().includes(s)));
  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const passed = out.filter(Boolean).length;
  console.log(`\n${passed}/${out.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(passed === out.length ? 0 : 1);
})();
