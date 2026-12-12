/* 多元素柱状图冒烟：高度/宽度双编码、颜色分类、标签两行、映射可切。
 *
 * 运行：node webapp/tests/multibar_smoke.js http://127.0.0.1:8022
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
  const card = charts.find ? charts.find((c) => c.id === 'multi_bar') : null;
  check('目录含 multi_bar 卡', !!card);
  check('工具卡 tool=multibar', !!card && card.tool === 'multibar', card && card.tool);

  await win.eval(`location.hash = '#/figure/multi_bar'`);
  await sleep(400);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 5000);
  check('工具页挂载并出图', mounted);

  const geo = await win.eval(`(function(){
    var svg = document.querySelector('#tk-plot svg');
    if (!svg) return null;
    var bars = [].map.call(svg.querySelectorAll('rect'), function(r){
      return {x:+r.getAttribute('x'), y:+r.getAttribute('y'),
              w:+r.getAttribute('width'), h:+r.getAttribute('height'),
              fill:r.getAttribute('fill')};
    }).filter(function(b){ return b.h > 2 && b.w > 2 && !/^#ffffff$/i.test(b.fill || ''); });
    var colors = Array.from(new Set(bars.map(function(b){ return b.fill; })));
    /* 检查互相重叠：按 x 排序，相邻柱中心间距应 ≥ 两半宽之和 */
    bars.sort(function(a,b){ return a.x - b.x; });
    var overlap = 0;
    for (var i = 1; i < bars.length; i++) {
      if (bars[i].x < bars[i-1].x + bars[i-1].w - 0.6) overlap++;
    }
    return { n: bars.length, colors: colors.length, overlap: overlap,
             widest: Math.max.apply(null, bars.map(function(b){ return b.w; })),
             tallest: Math.max.apply(null, bars.map(function(b){ return b.h; })),
             shortest: Math.min.apply(null, bars.map(function(b){ return b.h; })) };
  })()`);
  check('几何数据取到', !!geo, geo ? geo.n + ' 根柱子' : 'null');
  check('10 根柱子都在', geo && geo.n === 10, geo ? geo.n : '');
  check('每根柱子不同颜色（10 种）', geo && geo.colors === 10, geo ? geo.colors + ' 种' : '');
  check('柱子互不重叠', geo && geo.overlap === 0, geo ? geo.overlap + ' 处重叠' : '');
  check('高度有明显差异（最高 > 最短 × 2）', geo && geo.tallest > geo.shortest * 2,
    geo ? geo.tallest.toFixed(0) + ' vs ' + geo.shortest.toFixed(0) : '');
  check('宽度有明显差异（最宽 > 40px）', geo && geo.widest > 40, geo ? geo.widest.toFixed(1) + 'px' : '');

  const svgTxt = doc.querySelector('#tk-plot svg').outerHTML;
  check('柱顶两行标签在（value1 / value2）',
    svgTxt.includes('value1: 40') && svgTxt.includes('value2: 335 504'));
  check('上千数值按三位分组', svgTxt.includes('335 504') && svgTxt.includes('3 144 050'));
  check('十个变量名都在（A…J）',
    ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'I', 'J'].every((t) => svgTxt.includes('>' + t + '<')));
  check('悬浮提示带两个观测值', /<title>A · value1=40 · value2=335 504<\/title>/.test(svgTxt),
    (svgTxt.match(/<title>A ·[^<]*<\/title>/) || [])[0]);

  const bodyText = doc.body.textContent || '';
  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText.includes(s)));
  check('图形设置五分组',
    ['图表设置', '标题设置', '坐标轴设置', '标签设置', '图形颜色'].every((s) => bodyText.includes(s)));
  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  check('状态栏报两列范围', /10 个变量/.test(bodyText) && /17–74/.test(bodyText) && /215615–3144050/.test(bodyText.replace(/\s/g, '')),
    (bodyText.match(/\d+ 个变量；柱高[^；]*/) || [])[0]);

  /* 切到线性映射：最宽柱仍是同一根，但窄柱会更窄 */
  const beforeW = await win.eval(`(function(){
    var bars=[].map.call(document.querySelectorAll('#tk-plot svg rect'),function(r){return +r.getAttribute('width');});
    bars.sort(function(a,b){return a-b;}); return bars[0];
  })()`);
  await win.eval(`(function(){var s=document.querySelector('[data-bind="style.wMode"]');
    s.value='linear'; s.dispatchEvent(new Event('change',{bubbles:true}));})()`);
  await sleep(300);
  const afterW = await win.eval(`(function(){
    var bars=[].map.call(document.querySelectorAll('#tk-plot svg rect'),function(r){return +r.getAttribute('width');});
    bars.sort(function(a,b){return a-b;}); return bars[0];
  })()`);
  check('切线性映射后最窄柱变窄', afterW < beforeW, beforeW.toFixed(1) + ' → ' + afterW.toFixed(1));

  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const passed = out.filter(Boolean).length;
  console.log(`\n${passed}/${out.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(passed === out.length ? 0 : 1);
})();
