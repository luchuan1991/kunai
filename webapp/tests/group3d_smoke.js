/* 分组3D折线图工具卡冒烟：图库有卡 → 点开挂载 → 示例出图 → 三页签四分组。
 *
 * 运行：node webapp/tests/group3d_smoke.js http://127.0.0.1:8015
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
  const card = charts.find ? charts.find((c) => c.id === 'group3d') : null;
  check('目录含 group3d 卡', !!card);
  check('工具卡 tool=group3d', !!card && card.tool === 'group3d', card && card.tool);

  await win.eval(`location.hash = '#/figure/group3d'`);
  await sleep(300);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 3000);
  check('工具页挂载并出图', mounted);

  const svg = doc.querySelector('#tk-plot svg');
  check('SVG 有 3 条折线', !!svg && (svg.querySelectorAll('path').length === 3),
    svg ? svg.querySelectorAll('path').length + ' 条' : 'no svg');
  const svgTxt = svg ? svg.outerHTML : '';
  check('Z 轴标组名 line1~line3', ['line1', 'line2', 'line3'].every((t) => svgTxt.includes(t)));
  check('图例含三组', (svgTxt.match(/line[123]<\/text>/g) || []).length >= 3);

  const bodyText = doc.body.textContent || '';
  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText.includes(s)));
  check('图形设置四分组',
    ['图表设置', '标题设置', '坐标轴设置', '图形颜色'].every((s) => bodyText.includes(s)));
  check('每条折线颜色控件', (doc.querySelectorAll('[data-g3-color]').length === 3),
    doc.querySelectorAll('[data-g3-color]').length + ' 个');
  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const passed = out.filter(Boolean).length;
  console.log(`\n${passed}/${out.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(passed === out.length ? 0 : 1);
})();
