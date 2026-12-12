/* 三元图（可编辑）工具卡冒烟：图库有卡 → 点开挂载 → 示例出图 → 三页签五分组。
 *
 * 运行：node webapp/tests/ternary_smoke.js http://127.0.0.1:8021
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
  const card = charts.find ? charts.find((c) => c.id === 'ternary_tool') : null;
  check('目录含 ternary_tool 卡', !!card);
  check('工具卡 tool=ternary', !!card && card.tool === 'ternary', card && card.tool);

  await win.eval(`location.hash = '#/figure/ternary_tool'`);
  await sleep(300);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 3000);
  check('工具页挂载并出图', mounted);

  const svg = doc.querySelector('#tk-plot svg');
  const svgTxt = svg ? svg.outerHTML : '';
  const circles = svg ? svg.querySelectorAll('circle').length : 0;
  /* 示例 27 行 → 3 行因成分=0 被跳过 → 24 个数据点，另加图例圆 6 个 */
  check('数据点 ≥ 24 个（27 行减 3 行零成分）', circles >= 24, circles + ' 个 circle');
  check('三角形边框存在', !!svg && svg.querySelectorAll('polygon').length >= 1);
  check('20% 三方向网格（12 条线）', !!svg && svg.querySelectorAll('line').length >= 12,
    svg ? svg.querySelectorAll('line').length + ' 条' : 'no svg');
  check('顶点名 XX/YY/ZZ 在图', ['XX', 'YY', 'ZZ'].every((t) => svgTxt.includes(t)));
  check('刻度百分比在图', svgTxt.includes('>20<') || svgTxt.includes('>80<'));
  check('分组图例含 A/B/C', ['>A<', '>B<', '>C<'].every((t) => svgTxt.includes(t)));

  const bodyText = doc.body.textContent || '';
  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText.includes(s)));
  check('图形设置五分组',
    ['文本样式', '标题设置', '图形设置', '图形颜色', '图形大小'].every((s) => bodyText.includes(s)));
  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  check('状态栏报点数与跳过行', /三角形内点数|落在三角形内/.test(bodyText));
  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const passed = out.filter(Boolean).length;
  console.log(`\n${passed}/${out.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(passed === out.length ? 0 : 1);
})();
