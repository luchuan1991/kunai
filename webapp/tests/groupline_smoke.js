/* 分组折线图工具卡冒烟：图库有卡 → 点开挂载 → 示例出图 → 三页签与五分组齐全。
 *
 * 运行：node webapp/tests/groupline_smoke.js http://127.0.0.1:8012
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
  const card = charts.find ? charts.find((c) => c.id === 'group_line') : null;
  check('目录含 group_line 卡', !!card);
  check('工具卡 tool=groupline', !!card && card.tool === 'groupline', card && card.tool);

  await win.eval(`location.hash = '#/figure/group_line'`);
  await sleep(300);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 3000);
  check('工具页挂载并出图', mounted);

  const svg = doc.querySelector('#tk-plot svg');
  check('SVG 有三条折线', !!svg && (svg.querySelectorAll('path').length === 3),
    svg ? svg.querySelectorAll('path').length + ' 条' : 'no svg');
  const svgTxt = svg ? svg.outerHTML : '';
  check('线型含实线/虚线/点线', /stroke-dasharray/.test(svgTxt));
  check('图例含 T1/T2/T3', ['T1', 'T2', 'T3'].every((t) => svgTxt.includes(t)));
  check('顶部 X 轴标题 Temperature/C', svgTxt.includes('Temperature/C'));
  check('左侧 Y 轴标题 Depth/m', svgTxt.includes('Depth/m'));

  const bodyText = doc.body.textContent || '';
  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText.includes(s)));
  check('图形设置五分组',
    ['文本样式', '标题设置', '图形设置', '图形颜色', '图形大小'].every((s) => bodyText.includes(s)));
  check('随机变色与透明度控件', !!doc.querySelector('#gl-random') && !!doc.querySelector('#gl-opacity'));
  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const passed = out.filter(Boolean).length;
  console.log(`\n${passed}/${out.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(passed === out.length ? 0 : 1);
})();
