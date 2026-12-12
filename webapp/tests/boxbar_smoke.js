/* 柱状箱线图冒烟：柱长=均值、箱体=Q1–Q3、须线包住箱体、分组上色与设置面板。
 *
 * 运行：node webapp/tests/boxbar_smoke.js http://127.0.0.1:8022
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
  const card = charts.find ? charts.find((c) => c.id === 'box_bar') : null;
  check('目录含 box_bar 卡', !!card);
  check('工具卡 tool=boxbar', !!card && card.tool === 'boxbar', card && card.tool);

  await win.eval(`location.hash = '#/figure/box_bar'`);
  await sleep(400);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 6000);
  check('工具页挂载并出图', mounted);

  const probe = () => win.eval(`(function(){
    var svg = document.querySelector('#tk-plot svg');
    if (!svg) return null;
    var rects = [].map.call(svg.querySelectorAll('rect'), function(r){
      return { x:+r.getAttribute('x'), y:+r.getAttribute('y'),
               w:+r.getAttribute('width'), h:+r.getAttribute('height'),
               fill:(r.getAttribute('fill')||'').toLowerCase() };
    }).filter(function(b){ return b.h > 4 && b.w > 1 && b.fill !== '#ffffff'; });
    var boxes = rects.filter(function(b){ return b.fill === '#371ea3'; });
    var bars = rects.filter(function(b){ return b.fill !== '#371ea3'; });
    bars.sort(function(a,b){ return a.y - b.y; });
    /* 箱体必须落在对应的柱身纵向范围内 */
    var outOfBand = 0;
    boxes.forEach(function(bx){
      var hit = bars.filter(function(b){ return Math.abs((b.y+b.h/2) - (bx.y+bx.h/2)) < b.h/2; });
      if (!hit.length) outOfBand++;
    });
    return {
      nBar: bars.length, nBox: boxes.length,
      barFills: Array.from(new Set(bars.map(function(b){ return b.fill; }))),
      barsTopDown: bars.map(function(b){ return Math.round(b.w); }),
      barH: bars.length ? Math.round(bars[0].h) : 0,
      boxH: boxes.length ? Math.round(boxes[0].h) : 0,
      outOfBand: outOfBand,
      circles: svg.querySelectorAll('circle').length
    };
  })()`);

  const g = await probe();
  check('几何数据取到', !!g, g ? g.nBar + ' 柱 / ' + g.nBox + ' 箱' : 'null');
  check('8 根柱 + 8 个箱体', g && g.nBar === 8 && g.nBox === 8, g ? g.nBar + ' / ' + g.nBox : '');
  check('箱体都比柱身矮（不盖满整根柱）', g && g.boxH < g.barH,
    g ? '箱 ' + g.boxH + ' vs 柱 ' + g.barH : '');
  check('箱体都落在各自柱身纵向范围内', g && g.outOfBand === 0, g ? '错位 ' + g.outOfBand + ' 处' : '');
  check('柱长按均值降序（var5 最长）', g && g.barsTopDown[0] >= g.barsTopDown[g.barsTopDown.length - 1],
    g ? g.barsTopDown.join(',') : '');
  check('三种分组色（A/B/C）', g && g.barFills.length === 3, g ? g.barFills.join(',') : '');

  const svgTxt = doc.querySelector('#tk-plot svg').outerHTML;
  check('8 个变量名都在',
    ['var1', 'var2', 'var3', 'var4', 'var5', 'var6', 'var7', 'var8'].every((t) => svgTxt.includes('>' + t + '<')));
  check('x 轴刻度 0–100（步长 20）',
    ['>0<', '>20<', '>40<', '>60<', '>80<', '>100<'].every((t) => svgTxt.includes(t)));
  check('图例含 A / B / C', ['>A<', '>B<', '>C<'].every((t) => svgTxt.includes(t)));
  check('悬浮提示带均值与 n', /<title>var5 · B · 均值 49\.71 · n=48<\/title>/.test(svgTxt),
    (svgTxt.match(/<title>var5[^<]*<\/title>/) || [])[0]);
  check('箱体提示带 Q1/中位/Q3', /Q1 25\.50/.test(svgTxt) && /Q3 74\.25/.test(svgTxt),
    (svgTxt.match(/<title>var5 · Q1[^<]*<\/title>/) || [])[0]);

  /* 切须线口径：本数据无离群点，须线不变，但状态栏文案要跟着改 */
  await win.eval(`(function(){var s=document.querySelector('[data-bind="style.whisker"]');
    s.value='minmax'; s.dispatchEvent(new Event('change',{bubbles:true}));})()`);
  await sleep(350);
  const body2 = doc.body.textContent || '';
  check('切极值后状态栏改口径', /极值 min–max/.test(body2),
    (body2.match(/须线[^；]*/) || [])[0]);
  const g2 = await probe();
  check('切极值后仍是 8 柱 8 箱', g2 && g2.nBar === 8 && g2.nBox === 8,
    g2 ? g2.nBar + ' / ' + g2.nBox : '');

  const bodyText = doc.body.textContent || '';
  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText.includes(s)));
  check('图形设置含平台五组 + 图表设置',
    ['图形颜色', '标题设置', '坐标轴设置', '图例设置', '图形大小', '图表设置']
      .every((s) => bodyText.includes(s)));
  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  check('状态栏写明柱长=均值', /柱长 = 均值/.test(bodyText),
    (bodyText.match(/8 组数据[^；]*/) || [])[0]);
  check('颜色槽列出 3 个分组', doc.querySelectorAll('[data-gcol]').length === 3,
    doc.querySelectorAll('[data-gcol]').length + ' 个');
  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const passed = out.filter(Boolean).length;
  console.log(`\n${passed}/${out.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(passed === out.length ? 0 : 1);
})();
