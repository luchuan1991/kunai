/* 动态折线图工具卡冒烟：图库有卡 → 点开挂载 → 示例出图 → 三页签五分组。
 *
 * 运行：node webapp/tests/dynamic_smoke.js http://127.0.0.1:8016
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
  const card = charts.find ? charts.find((c) => c.id === 'dynamic_line') : null;
  check('目录含 dynamic_line 卡', !!card);
  check('工具卡 tool=dynamic', !!card && card.tool === 'dynamic', card && card.tool);

  await win.eval(`location.hash = '#/figure/dynamic_line'`);
  await sleep(300);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 3000);
  check('工具页挂载并出图', mounted);

  const svg = doc.querySelector('#tk-plot svg');
  check('SVG 有 5 条折线', !!svg && (svg.querySelectorAll('path').length === 5),
    svg ? svg.querySelectorAll('path').length + ' 条' : 'no svg');
  const svgTxt = svg ? svg.outerHTML : '';
  check('末端标签「组名: 终值」', svgTxt.includes('AA: 210') && svgTxt.includes('EE: 240'));
  check('X 轴年份 2001~2014', svgTxt.includes('2001') && svgTxt.includes('2014'));
  check('水平网格', /stroke="#e8ebf0"/.test(svgTxt));

  const bodyText = doc.body.textContent || '';
  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText.includes(s)));
  check('图形设置五分组',
    ['文本样式', '标题设置', '图形设置', '图形颜色', '图形大小'].every((s) => bodyText.includes(s)));
  check('每组颜色控件', (doc.querySelectorAll('[data-dy-color]').length === 5),
    doc.querySelectorAll('[data-dy-color]').length + ' 个');
  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const passed = out.filter(Boolean).length;
  console.log(`\n${passed}/${out.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(passed === out.length ? 0 : 1);
})();
