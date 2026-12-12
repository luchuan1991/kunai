/* 平行坐标图（可编辑）工具卡冒烟：图库有卡 → 点开挂载 → 示例出图 → 三页签五分组。
 *
 * 运行：node webapp/tests/parallel_smoke.js http://127.0.0.1:8013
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
  const card = charts.find ? charts.find((c) => c.id === 'parallel_tool') : null;
  check('目录含 parallel_tool 卡', !!card);
  check('工具卡 tool=parallel', !!card && card.tool === 'parallel', card && card.tool);

  await win.eval(`location.hash = '#/figure/parallel_tool'`);
  await sleep(300);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 3000);
  check('工具页挂载并出图', mounted);

  const svg = doc.querySelector('#tk-plot svg');
  check('SVG 有 173 条折线', !!svg && (svg.querySelectorAll('path').length === 173),
    svg ? svg.querySelectorAll('path').length + ' 条' : 'no svg');
  const svgTxt = svg ? svg.outerHTML : '';
  check('图例含三组', ['Adelie', 'Gentoo', 'Chinstrap'].every((t) => svgTxt.includes(t)));
  check('维度名在图', ['bill_length_mm', 'flipper_length_mm', 'body_mass_g'].every((t) => svgTxt.includes(t)));
  check('半透明叠加', /stroke-opacity="0\./.test(svgTxt));

  const bodyText = doc.body.textContent || '';
  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText.includes(s)));
  check('图形设置五分组',
    ['文本样式', '标题设置', '图形设置', '图形颜色', '图形大小'].every((s) => bodyText.includes(s)));
  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const passed = out.filter(Boolean).length;
  console.log(`\n${passed}/${out.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(passed === out.length ? 0 : 1);
})();
