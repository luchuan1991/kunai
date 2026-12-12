/* 双 X 轴折线图工具卡冒烟：图库有卡 → 点开挂载 → 示例出图 → 三页签五分组。
 *
 * 运行：node webapp/tests/dualx_smoke.js http://127.0.0.1:8018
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
  const card = charts.find ? charts.find((c) => c.id === 'dual_x_line') : null;
  check('目录含 dual_x_line 卡', !!card);
  check('工具卡 tool=dualx', !!card && card.tool === 'dualx', card && card.tool);

  await win.eval(`location.hash = '#/figure/dual_x_line'`);
  await sleep(300);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 3000);
  check('工具页挂载并出图', mounted);

  const svg = doc.querySelector('#tk-plot svg');
  const paths = svg ? svg.querySelectorAll('path').length : 0;
  check('两条填充 + 两条折线', paths === 4, paths + ' 条 path');
  const circles = svg ? svg.querySelectorAll('circle').length : 0;
  check('两组共 39 个散点', circles === 39, circles + ' 个');
  const svgTxt = svg ? svg.outerHTML : '';
  check('底轴刻度到 30 与顶轴到 10', svgTxt.includes('>30</text>') && svgTxt.includes('>10</text>'));
  check('Y 轴刻度到 300', svgTxt.includes('>300</text>'));
  check('上系列填充色 #3ec98e', svgTxt.includes('#3ec98e'));
  check('下系列填充色 #f5a04a', svgTxt.includes('#f5a04a'));

  const bodyText = doc.body.textContent || '';
  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText.includes(s)));
  check('图形设置五分组',
    ['图形颜色', '图表设置', '标题设置', '坐标轴设置', '图形大小'].every((s) => bodyText.includes(s)));
  check('六个颜色控件', doc.querySelectorAll('[data-dx-col]').length === 6,
    doc.querySelectorAll('[data-dx-col]').length + ' 个');
  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const passed = out.filter(Boolean).length;
  console.log(`\n${passed}/${out.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(passed === out.length ? 0 : 1);
})();
