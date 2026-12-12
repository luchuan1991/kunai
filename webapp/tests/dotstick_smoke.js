/* 分组点棒图工具卡冒烟：图库有卡 → 点开挂载 → 示例出图 → 三页签六分组。
 *
 * 运行：node webapp/tests/dotstick_smoke.js http://127.0.0.1:8024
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
  const card = charts.find ? charts.find((c) => c.id === 'pathway_dotstick') : null;
  check('目录含 pathway_dotstick 卡', !!card);
  check('工具卡 tool=dotstick', !!card && card.tool === 'dotstick', card && card.tool);

  await win.eval(`location.hash = '#/figure/pathway_dotstick'`);
  await sleep(300);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 3000);
  check('工具页挂载并出图', mounted);

  const svg = doc.querySelector('#tk-plot svg');
  const svgTxt = svg ? svg.outerHTML : '';
  const circles = svg ? svg.querySelectorAll('circle').length : 0;
  const lines = svg ? svg.querySelectorAll('line').length : 0;
  /* 57 数据点 + 9 分类图例 + 3 大小图例 = 69 */
  check('圆点 69 个（57 点 + 9 分类 + 3 大小）', circles === 69, circles + ' 个 circle');
  /* 57 根棒 + 网格/刻度/轴线/零线 */
  check('棒线 ≥ 57 根', lines >= 57, lines + ' 条 line');
  check('零参考线是虚线', /stroke-dasharray="3 3"/.test(svgTxt));
  check('通路名在图（右侧）', svgTxt.includes('Glycolysis/Gluconeogenesis'));
  check('分类图例标题', svgTxt.includes('Pathway Category'));
  check('大小图例标题含 log2', /log2\(Annotated metabolites\)/.test(svgTxt));
  check('X 轴标题 DA Score', svgTxt.includes('>DA Score<'));

  const bodyText = doc.body.textContent || '';
  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText.includes(s)));
  check('图形设置六分组',
    ['图表设置', '标题设置', 'X轴设置', 'Y轴设置', '图例设置', '图形大小']
      .every((s) => bodyText.includes(s)));
  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  check('状态栏报通路与分类数', /条通路、9 个分类/.test(bodyText));
  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const passed = out.filter(Boolean).length;
  console.log(`\n${passed}/${out.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(passed === out.length ? 0 : 1);
})();
