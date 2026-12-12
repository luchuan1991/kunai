/* 折线柱状复合图工具卡冒烟：图库有卡 → 点开挂载 → 示例出图 → 三页签七分组。
 *
 * 运行：node webapp/tests/combo_smoke.js http://127.0.0.1:8017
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

  const meta = await win.eval(`fetch('/api/charts/catalog').then((r) => r.json())`);
  const charts = (meta && (meta.charts || meta.catalog || meta.items)) || [];
  const card = charts.find ? charts.find((c) => c.id === 'stack_combo') : null;
  check('目录含 stack_combo 卡', !!card);
  check('工具卡 tool=combo', !!card && card.tool === 'combo', card && card.tool);

  await win.eval(`location.hash = '#/figure/stack_combo'`);
  await sleep(300);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 3000);
  check('工具页挂载并出图', mounted);

  const svg = doc.querySelector('#tk-plot svg');
  check('SVG 有 6 层堆叠面积', !!svg && (svg.querySelectorAll('path').length === 6),
    svg ? svg.querySelectorAll('path').length + ' 层' : 'no svg');
  const svgTxt = svg ? svg.outerHTML : '';
  check('百分比标 11/16/18/20/23', ['11%', '16%', '18%', '20%', '23%'].every((t) => svgTxt.includes(t)));
  check('X 轴月份 Jan~May', ['Jan', 'Feb', 'March', 'April', 'May'].every((t) => svgTxt.includes(t)));
  check('图例 A~F', ['>A</text>', '>F</text>'].every((t) => svgTxt.includes(t)));

  const bodyText = doc.body.textContent || '';
  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText.includes(s)));
  check('图形设置七分组',
    ['图形颜色', '标题设置', 'X轴设置', 'Y轴设置', '标签设置', '图例设置', '图形大小'].every((s) => bodyText.includes(s)));
  check('每组颜色控件', (doc.querySelectorAll('[data-cb-color]').length === 6),
    doc.querySelectorAll('[data-cb-color]').length + ' 个');
  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const passed = out.filter(Boolean).length;
  console.log(`\n${passed}/${out.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(passed === out.length ? 0 : 1);
})();
