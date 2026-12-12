/* 基础条形图冒烟：排序正确、柱长与数值成正比、标签与颜色到位。
 *
 * 运行：node webapp/tests/basicbar_smoke.js http://127.0.0.1:8022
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
  const card = charts.find ? charts.find((c) => c.id === 'bar_basic') : null;
  check('目录含 bar_basic 卡', !!card);
  check('工具卡 tool=basicbar', !!card && card.tool === 'basicbar', card && card.tool);

  await win.eval(`location.hash = '#/figure/bar_basic'`);
  await sleep(400);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 5000);
  check('工具页挂载并出图', mounted);

  const probe = () => win.eval(`(function(){
    var svg = document.querySelector('#tk-plot svg');
    if (!svg) return null;
    var bars = [].map.call(svg.querySelectorAll('rect'), function(r){
      return {x:+r.getAttribute('x'), h:+r.getAttribute('height'), fill:r.getAttribute('fill')};
    }).filter(function(b){ return b.h > 1 && !/^#ffffff$/i.test(b.fill || ''); });
    bars.sort(function(a,b){ return a.x - b.x; });
    return { n: bars.length,
             heights: bars.map(function(b){ return Math.round(b.h * 10) / 10; }),
             colors: Array.from(new Set(bars.map(function(b){ return b.fill; }))).length };
  })()`);

  const g = await probe();
  check('几何数据取到', !!g, g ? g.n + ' 根柱子' : 'null');
  check('23 根柱子（含同名多行）', g && g.n === 23, g ? g.n + ' 根' : '');
  check('多彩配色（≥10 种）', g && g.colors >= 10, g ? g.colors + ' 种' : '');
  const asc = g && g.heights.every((h, i) => i === 0 || h >= g.heights[i - 1] - 0.6);
  check('升序排列（柱高不减）', !!asc,
    g ? g.heights.slice(0, 6).join(',') + ' … ' + g.heights.slice(-3).join(',') : '');

  const svgTxt = doc.querySelector('#tk-plot svg').outerHTML;
  check('柱顶数值在（24 / 47）', svgTxt.includes('>24<') && svgTxt.includes('>47<'));
  check('变量名在（KIF2C / CDC20）', svgTxt.includes('KIF2C') && svgTxt.includes('CDC20'));
  check('变量名按角度旋转', /transform="rotate\(-45/.test(svgTxt));
  check('悬浮提示带数值', /<title>KIF2C = 24<\/title>/.test(svgTxt),
    (svgTxt.match(/<title>KIF2C[^<]*<\/title>/) || [])[0]);

  /* 切降序：最左边应变成最大值 47 */
  await win.eval(`(function(){var s=document.querySelector('[data-bind="style.order"]');
    s.value='desc'; s.dispatchEvent(new Event('change',{bubbles:true}));})()`);
  await sleep(300);
  const g2 = await probe();
  check('切降序后首柱最高', g2 && g2.heights[0] >= g2.heights[g2.heights.length - 1],
    g2 ? g2.heights[0] + ' vs ' + g2.heights[g2.heights.length - 1] : '');

  /* 柱长与数值成正比：24 与 47 的高度比应接近 24/47 */
  const ratioOk = g && Math.abs((g.heights[0] + 1) / (g.heights[22] + 1) - 24 / 47) < 0.06;
  check('柱长与数值成正比（24:47）', !!ratioOk,
    g ? ((g.heights[0] / g.heights[22]).toFixed(3) + ' vs ' + (24 / 47).toFixed(3)) : '');

  const bodyText = doc.body.textContent || '';
  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText.includes(s)));
  check('图形设置六分组',
    ['图表设置', '标题设置', '坐标轴设置', '标签设置', '图形颜色', '图形大小']
      .every((s) => bodyText.includes(s)));
  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  check('状态栏报变量数与范围', /23 个变量/.test(bodyText) && /24–47/.test(bodyText),
    (bodyText.match(/\d+ 个变量[^；]*/) || [])[0]);
  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const passed = out.filter(Boolean).length;
  console.log(`\n${passed}/${out.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(passed === out.length ? 0 : 1);
})();
