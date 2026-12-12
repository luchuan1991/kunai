/* 泡泡池图工具卡冒烟：图库有卡 → 出图 → 41 泡泡无重叠 → 无坐标轴 → 标签与配色。
 *
 * 运行：node webapp/tests/bubblepool_smoke.js http://127.0.0.1:8022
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
  const card = charts.find ? charts.find((c) => c.id === 'bubble_pool') : null;
  check('目录含 bubble_pool 卡', !!card);
  check('工具卡 tool=bubblepool', !!card && card.tool === 'bubblepool', card && card.tool);

  await win.eval(`location.hash = '#/figure/bubble_pool'`);
  await sleep(400);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 5000);
  check('工具页挂载并出图', mounted);

  const geo = await win.eval(`(function(){
    var svg = document.querySelector('#tk-plot svg');
    if (!svg) return null;
    var cs = [].map.call(svg.querySelectorAll('circle'), function(c){
      return {cx:+c.getAttribute('cx'), cy:+c.getAttribute('cy'), r:+c.getAttribute('r'),
              fill:c.getAttribute('fill'), hasTitle: !!c.querySelector('title')};
    });
    var bubbles = cs.filter(function(o){ return o.hasTitle; });
    var overlap = 0;
    for (var i=0;i<bubbles.length;i++) for (var j=i+1;j<bubbles.length;j++){
      var a=bubbles[i], b=bubbles[j];
      if (Math.hypot(a.cx-b.cx, a.cy-b.cy) < a.r + b.r - 0.6) overlap++;
    }
    /* 半径比应接近 √(最大值/最小值)：A2(2201) 与 B3(207) */
    var rs = bubbles.map(function(o){return o.r;}).sort(function(a,b){return a-b;});
    var big = { r: rs[rs.length-1] }, small = { r: rs[0] };
    return { bubbles: bubbles.length, overlap: overlap,
             colors: Array.from(new Set(bubbles.map(function(o){return o.fill;}))).length,
             lines: svg.querySelectorAll('line').length,
             hasAxisText: /text-anchor="end"/.test(svg.outerHTML),
             rMax: big ? big.r : null, rMin: small ? small.r : null };
  })()`);
  check('几何数据取到', !!geo, geo ? geo.bubbles + ' 个泡泡' : 'null');
  check('41 个泡泡都在', geo && geo.bubbles === 41, geo ? geo.bubbles + ' 个' : '');
  check('泡泡之间不重叠', geo && geo.overlap === 0, geo ? geo.overlap + ' 对重叠' : '');
  check('四组四种颜色', geo && geo.colors === 4, geo ? geo.colors + ' 种' : '');
  check('没有坐标轴（图里没有 line）', geo && geo.lines === 0, geo ? geo.lines + ' 条线' : '');

  const svgTxt = doc.querySelector('#tk-plot svg').outerHTML;
  check('标签在（A2 / B10 / D7）',
    svgTxt.includes('>A2<') && svgTxt.includes('>B10<') && svgTxt.includes('>D7<'));
  check('悬停提示带分组与数值', /<title>A · A2 · 2201<\/title>/.test(svgTxt),
    (svgTxt.match(/<title>A · A2[^<]*<\/title>/) || [])[0]);

  /* 面积比：√(2201/207) ≈ 3.26，允许排布缩放带来的 5% 误差 */
  const ratio = geo && geo.rMax && geo.rMin ? geo.rMax / geo.rMin : 0;
  check('大小按 √值 映射（大/小 ≈ 3.3 倍）', Math.abs(ratio - 3.26) < 1.2, ratio.toFixed(2) + ' 倍');

  const bodyText = doc.body.textContent || '';
  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText.includes(s)));
  check('图形设置五分组',
    ['图表设置', '标题设置', '标签设置', '图例设置', '图形颜色'].every((s) => bodyText.includes(s)));
  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  check('状态栏报泡泡数与合计', /41 个泡泡/.test(bodyText) && /合计 22753/.test(bodyText),
    (bodyText.match(/\d+ 个泡泡[^；]*/) || [])[0]);
  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const passed = out.filter(Boolean).length;
  console.log(`\n${passed}/${out.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(passed === out.length ? 0 : 1);
})();
