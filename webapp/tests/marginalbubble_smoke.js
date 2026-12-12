/* 边际统计气泡图冒烟：矩阵 + 上/右两条边际柱 → 数值、顺序、几何一致性。
 *
 * 运行：node webapp/tests/marginalbubble_smoke.js http://127.0.0.1:8022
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
  const card = charts.find ? charts.find((c) => c.id === 'marginal_bubble') : null;
  check('目录含 marginal_bubble 卡', !!card);
  check('工具卡 tool=marginalbubble', !!card && card.tool === 'marginalbubble', card && card.tool);

  await win.eval(`location.hash = '#/figure/marginal_bubble'`);
  await sleep(400);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 5000);
  check('工具页挂载并出图', mounted);

  const geo = await win.eval(`(function(){
    var svg = document.querySelector('#tk-plot svg');
    if (!svg) return null;
    var rects = [].map.call(svg.querySelectorAll('rect'), function(r){
      return {x:+r.getAttribute('x'), y:+r.getAttribute('y'),
              w:+r.getAttribute('width'), h:+r.getAttribute('height'),
              fill:r.getAttribute('fill')};
    });
    /* 顶部柱：高度 > 20 且 宽度 < 140；右侧柱：宽度 > 60 */
    /* 用填充色分辨：行柱是绿色，图例也只多一个小方块，按宽度排除 */
    var right = rects.filter(function(r){ return /^#4cc46b$/i.test(r.fill) && r.w > 40; });
    var top = rects.filter(function(r){ return r.h > 12 && r.w < 160 && r.y < 150
      && !/^#4cc46b$/i.test(r.fill); });
    /* 图例圆没有 title，按 title 数才是真气泡 */
    var bubbles = [].filter.call(svg.querySelectorAll('circle'), function(c){
      return !!c.querySelector('title');
    }).length;
    /* 行标签顺序：按 y 从小到大取出文本 */
    var labels = [].map.call(svg.querySelectorAll('text'), function(t){
      return {y:+t.getAttribute('y'), x:+t.getAttribute('x'), s:t.textContent};
    }).filter(function(t){ return /^sample\\d$/.test(t.s); }).sort(function(a,b){ return a.y-b.y; })
      .map(function(t){ return t.s; });
    return { topBars: top.length, rightBars: right.length, bubbles: bubbles, rowLabels: labels };
  })()`);
  check('几何数据取到', !!geo, geo ? geo.topBars + ' 顶柱 / ' + geo.rightBars + ' 右柱' : 'null');
  check('顶部 6 根列合计柱', geo && geo.topBars === 6, geo ? geo.topBars + ' 根' : '');
  check('右侧 5 根行合计柱', geo && geo.rightBars === 5, geo ? geo.rightBars + ' 根' : '');
  check('30 个气泡（5×6）', geo && geo.bubbles === 30, geo ? geo.bubbles + ' 个' : '');
  check('行序自上而下 sample1…sample5',
    geo && /^sample1,sample2,sample3,sample4,sample5$/.test((geo.rowLabels || []).join(',')),
    (geo && geo.rowLabels || []).join(','));

  const svgTxt = doc.querySelector('#tk-plot svg').outerHTML;
  check('列名标签都在', ['A_1', 'A_2', 'A_3', 'B_1', 'B_2', 'B_3'].every((t) => svgTxt.includes('>' + t + '<')));
  check('顶柱数值标签在（169 / 168）', />169</.test(svgTxt) && />168</.test(svgTxt));
  check('行合计数值在（174 / 192）', />174</.test(svgTxt) && />192</.test(svgTxt));
  check('悬浮提示带行列与数值', /<title>sample1 · A_1 · 11<\/title>/.test(svgTxt),
    (svgTxt.match(/<title>sample1 · A_1[^<]*<\/title>/) || [])[0]);
  check('图例含 A / B / 行合计', ['>A<', '>B<', '>行合计<'].every((t) => svgTxt.includes(t)));

  const bodyText = doc.body.textContent || '';
  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText.includes(s)));
  check('图形设置七分组',
    ['图表设置', '标题设置', 'X轴设置', 'Y轴设置', '柱形轴设置', '图例设置', '图形大小']
      .every((s) => bodyText.includes(s)));
  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  check('状态栏报行列与合计', /5 行 × 6 列/.test(bodyText) && /列合计 96 \/ 169/.test(bodyText),
    (bodyText.match(/\d+ 行 × \d+ 列[^；]*/) || [])[0]);
  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const passed = out.filter(Boolean).length;
  console.log(`\n${passed}/${out.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(passed === out.length ? 0 : 1);
})();
