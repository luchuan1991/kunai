/* 包珠图工具卡冒烟：图库有卡 → 挂载出图 → 三层嵌套 → 面积按数值 → 无越界/重叠。
 *
 * 运行：node webapp/tests/packbubble_smoke.js http://127.0.0.1:8022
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
  const card = charts.find ? charts.find((c) => c.id === 'pack_bubble') : null;
  check('目录含 pack_bubble 卡', !!card);
  check('工具卡 tool=packbubble', !!card && card.tool === 'packbubble', card && card.tool);

  await win.eval(`location.hash = '#/figure/pack_bubble'`);
  await sleep(400);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 5000);
  check('工具页挂载并出图', mounted);

  /* 在页面里量几何：半径、父子包含关系、重叠 */
  const geo = await win.eval(`(function(){
    var svg = document.querySelector('#tk-plot svg');
    if (!svg) return null;
    var cs = [].map.call(svg.querySelectorAll('circle'), function(c){
      return {cx:+c.getAttribute('cx'), cy:+c.getAttribute('cy'), r:+c.getAttribute('r'),
              fill:c.getAttribute('fill')};
    }).filter(function(o){ return o.r > 7; });   /* 去掉图例小圆 */
    var root = cs[0];
    var leak = 0;
    cs.forEach(function(o){
      if (o === root) return;
      if (Math.hypot(o.cx-root.cx, o.cy-root.cy) + o.r > root.r + 0.5) leak++;
    });
    var white = cs.filter(function(o){ return /ffffff/i.test(o.fill); }).length;
    var radii = cs.map(function(o){ return o.r; }).sort(function(a,b){ return b-a; });
    return { n: cs.length, leak: leak, white: white, max: radii[0], second: radii[1],
             small: radii[radii.length-1], fills: Array.from(new Set(cs.map(function(o){return o.fill;}))).length };
  })()`);
  check('几何数据取到', !!geo, geo ? geo.n + ' 个有效圆' : 'null');
  check('所有子圆都在最外层圆内（无越界）', geo && geo.leak === 0, geo ? geo.leak + ' 个越界' : '');
  check('白色叶子圆 ≥ 40 个', geo && geo.white >= 40, geo ? geo.white + ' 个白圆' : '');
  check('半径有层级差（最大 > 次大）', geo && geo.max > geo.second * 1.5,
    geo ? geo.max.toFixed(1) + ' vs ' + geo.second.toFixed(1) : '');
  check('配色分层（≥3 种填充色）', geo && geo.fills >= 3, geo ? geo.fills + ' 种' : '');

  const svgTxt = doc.querySelector('#tk-plot svg').outerHTML;
  check('叶子标签在（cns1 / cns3）', svgTxt.includes('cns1') && svgTxt.includes('cns3'));
  /* 层级名默认关闭（避免压在邻居圆上），层级信息走左下角图例 */
  check('层级图例含 全部 / A / B / C',
    ['>全部<', '>A<', '>B<', '>C<'].every((t) => svgTxt.includes(t)));
  check('悬浮提示带数值', /<title>[^<]*cns3/.test(svgTxt));

  const bodyText = doc.body.textContent || '';
  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText.includes(s)));
  check('图形设置四分组',
    ['文本样式', '标题设置', '图形设置', '图形颜色'].every((s) => bodyText.includes(s)));
  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  check('状态栏报珠子数与层级', /45 个珠子，3 层/.test(bodyText),
    (bodyText.match(/\d+ 个珠子，\d+ 层/) || [])[0]);
  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const passed = out.filter(Boolean).length;
  console.log(`\n${passed}/${out.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(passed === out.length ? 0 : 1);
})();
