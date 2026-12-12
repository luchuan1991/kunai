/* 带平滑线散点图工具卡冒烟：图库有卡 → 点开挂载 → 示例出图 → 三页签七分组。
 *
 * 运行：node webapp/tests/smoothscatter_smoke.js http://127.0.0.1:8022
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
  const card = charts.find ? charts.find((c) => c.id === 'smooth_scatter') : null;
  check('目录含 smooth_scatter 卡', !!card);
  check('工具卡 tool=smoothscatter', !!card && card.tool === 'smoothscatter', card && card.tool);

  await win.eval(`location.hash = '#/figure/smooth_scatter'`);
  await sleep(300);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 3000);
  check('工具页挂载并出图', mounted);

  const svg = doc.querySelector('#tk-plot svg');
  const svgTxt = svg ? svg.outerHTML : '';
  const paths = svg ? svg.querySelectorAll('path').length : 0;
  const circles = svg ? svg.querySelectorAll('circle').length : 0;
  check('三条平滑曲线（每组一条）', paths === 3, paths + ' 条 path');
  /* 12 个数据点 + 3 个图例圆 */
  check('数据点 12 + 图例 3', circles === 15, circles + ' 个 circle');
  check('曲线是三次贝塞尔（C 命令）', / d="M[^"]*C/.test(svgTxt));
  check('点标签含 X2Y22 / X0.5Y5', svgTxt.includes('X2Y22') && svgTxt.includes('X0.5Y5'));
  check('图例含 A/B/C', ['>A<', '>B<', '>C<'].every((t) => svgTxt.includes(t)));
  check('坐标轴刻度有 0 与 25', svgTxt.includes('>0<') && />(20|25)</.test(svgTxt));

  const bodyText = doc.body.textContent || '';
  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText.includes(s)));
  check('图形设置七分组',
    ['图形颜色', '图表设置', '标题设置', '坐标轴设置', '标签设置', '图例设置', '图形大小']
      .every((s) => bodyText.includes(s)));
  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  check('状态栏报组数与点数', /组共 12 个点/.test(bodyText));
  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const passed = out.filter(Boolean).length;
  console.log(`\n${passed}/${out.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(passed === out.length ? 0 : 1);
})();
