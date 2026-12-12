/* 3维折线图工具卡冒烟：图库里有卡 → 点开挂载 → 示例数据出图 → 三页签齐全。
 *
 * 为什么测：这张卡是 line_3d（tool 前端渲染），入口靠 chart_catalog 的 tool="line3d"
 * 与 Pages.tool_line3d 对接。少任何一环，图库里要么没卡，要么点开空白。
 *
 * 运行：node webapp/tests/line3d_smoke.js http://127.0.0.1:8000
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

  // 图库目录来自 API，先确认后端真的下发了这张卡
  const meta = await win.eval(`fetch('/api/charts/catalog').then((r) => r.json())`);
  const charts = (meta && (meta.charts || meta.catalog || meta.items)) || [];
  const card = charts.find ? charts.find((c) => c.id === 'line_3d') : null;
  check('目录含 line_3d 卡', !!card);
  check('工具卡 tool=line3d', !!card && card.tool === 'line3d', card && card.tool);

  // 打开工具卡页面（图库卡片分流到 Pages.tool_line3d）
  await win.eval(`location.hash = '#/figure/line_3d'`);
  await sleep(300);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 3000);
  check('工具页挂载并出图', mounted);

  const svg = doc.querySelector('#tk-plot svg');
  check('SVG 有折线段', !!svg && (svg.querySelectorAll('line').length > 100),
    svg ? svg.querySelectorAll('line').length + ' 段' : 'no svg');
  check('SVG 有色带', !!svg && /色带|stroke="#8d97a8"|#8d97a8/.test(svg.outerHTML));

  const tabs = [...doc.querySelectorAll('.tk-tab, [data-tab], .wsec-tab')].map((e) => e.textContent || '');
  const bodyText = doc.body.textContent || '';
  check('三页签齐全（上传数据 / 图形设置 / 说明）',
    bodyText.includes('上传数据') && bodyText.includes('图形设置') && bodyText.includes('说明'));
  check('图形设置五分组',
    ['标题设置', '坐标轴设置', '图例设置', '图形颜色', '图形大小'].every((s) => bodyText.includes(s)));
  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const passed = out.filter(Boolean).length;
  console.log(`\n${passed}/${out.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(passed === out.length ? 0 : 1);
})();
