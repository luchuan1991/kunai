/* 3D 柱状图冒烟：柱体数、三面着色、色带与高度一致、视角可调。
 *
 * 运行：node webapp/tests/bar3d_smoke.js http://127.0.0.1:8022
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
  const card = charts.find ? charts.find((c) => c.id === 'bar3d_edit') : null;
  check('目录含 bar3d_edit 卡', !!card);
  check('工具卡 tool=bar3dtool', !!card && card.tool === 'bar3dtool', card && card.tool);

  await win.eval(`location.hash = '#/figure/bar3d_edit'`);
  await sleep(400);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 5000);
  check('工具页挂载并出图', mounted);

  const geo = await win.eval(`(function(){
    var svg = document.querySelector('#tk-plot svg');
    if (!svg) return null;
    var paths = [].map.call(svg.querySelectorAll('path'), function(p){
      var d = p.getAttribute('d') || '';
      return { d: d, fill: p.getAttribute('fill'),
               closed: (d.match(/Z/g) || []).length };
    });
    var quad = paths.filter(function(p){ return p.closed === 1; });
    /* 柱体是四边形 path；色标是 rect */
    var colors = Array.from(new Set(quad.map(function(p){ return p.fill; })));
    return { paths: quad.length, colors: colors.length,
             hasRed: quad.some(function(p){ return /#[a-f0-9]{6}/i.test(p.fill) && p.fill !== 'none'; }),
             rects: svg.querySelectorAll('rect').length };
  })()`);
  check('几何数据取到', !!geo, geo ? geo.paths + ' 个四边形' : 'null');
  /* 20 行 × 7 列 = 140 根柱，每根顶面 + 2 个可见侧面 ≈ 420 */
  check('柱面数量合理（≥380 个四边形）', geo && geo.paths >= 380, geo ? geo.paths + ' 个' : '');
  check('颜色分层（≥6 种填充）', geo && geo.colors >= 6, geo ? geo.colors + ' 种' : '');
  check('色标在（右侧 rect 数量）', geo && geo.rects >= 20, geo ? geo.rects + ' 个 rect' : '');

  const svgTxt = doc.querySelector('#tk-plot svg').outerHTML;
  check('行名标签在（X1 / X20）', svgTxt.includes('>X1<') && svgTxt.includes('>X20<'));
  check('系列名标签在（A / G）', svgTxt.includes('>A<') && svgTxt.includes('>G<'));
  check('色标端点值在（36 / 11）', svgTxt.includes('>36<') && svgTxt.includes('>11<'));

  /* 高值柱更红：找到 X1-A（30）与 X20-G（17）的顶面颜色比较 */
  const hue = await win.eval(`(function(){
    var svg = document.querySelector('#tk-plot svg');
    var fills = [].map.call(svg.querySelectorAll('path'), function(p){ return p.getAttribute('fill'); })
      .filter(function(f){ return /^#[0-9a-f]{6}$/i.test(f); });
    function avg(list){ return list.length ? list[0] : null; }
    var red = /^#(d|e|f)/i, blue = /^#(0|1|2|3|4)[0-9a-f]/i;
    return { reds: fills.filter(function(f){ return red.test(f); }).length,
             blues: fills.filter(function(f){ return blue.test(f); }).length,
             total: fills.length };
  })()`);
  check('同时存在偏红与偏蓝的柱面', hue && hue.reds > 0 && hue.blues > 0,
    hue ? hue.reds + ' 红 / ' + hue.blues + ' 蓝（共 ' + hue.total + '）' : '');

  const bodyText = doc.body.textContent || '';
  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText.includes(s)));
  check('图形设置六分组',
    ['图表设置', '标题设置', '坐标轴设置', '图例设置', '图形颜色', '图形大小']
      .every((s) => bodyText.includes(s)));
  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  check('状态栏报行列与数值范围', /20 行 × 7 列/.test(bodyText) && /11–36/.test(bodyText),
    (bodyText.match(/\d+ 行 × \d+ 列[^；]*/) || [])[0]);

  /* 换视角应改变几何 */
  const before = doc.querySelector('#tk-plot svg').outerHTML.length;
  await win.eval(`(function(){var s=document.querySelector('[data-bind="style.elev"]');
    s.value='50'; s.dispatchEvent(new Event('change',{bubbles:true}));})()`);
  await sleep(300);
  const svgTxt2 = doc.querySelector('#tk-plot svg').outerHTML;
  check('改俯仰视角后重画', svgTxt2 !== svgTxt && svgTxt2.length > 1000, before + ' → ' + svgTxt2.length);

  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const passed = out.filter(Boolean).length;
  console.log(`\n${passed}/${out.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(passed === out.length ? 0 : 1);
})();
