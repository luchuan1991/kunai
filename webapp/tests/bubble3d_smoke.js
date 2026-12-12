/* 3D 气泡图工具卡冒烟：图库有卡 → 挂载出图 → 球体/渐变/坐标盒 → 拖拽与缩放改视角。
 *
 * 运行：node webapp/tests/bubble3d_smoke.js http://127.0.0.1:8022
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
  const card = charts.find ? charts.find((c) => c.id === 'bubble_3d') : null;
  check('目录含 bubble_3d 卡', !!card);
  check('工具卡 tool=bubble3d', !!card && card.tool === 'bubble3d', card && card.tool);

  await win.eval(`location.hash = '#/figure/bubble_3d'`);
  await sleep(400);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 5000);
  check('工具页挂载并出图', mounted);

  const svg = doc.querySelector('#tk-plot svg');
  const svgTxt = svg ? svg.outerHTML : '';
  /* 图例圆也用同一套渐变，按"带 value 的 title"来数才是真球 */
  const spheres = svg ? [].filter.call(svg.querySelectorAll('circle[fill^="url(#dbg"]'), (c) => {
    const t = c.querySelector('title');
    return t && /value=/.test(t.textContent);
  }).length : 0;
  check('299 个球体都画了', spheres === 299, spheres + ' 个');
  check('按分组生成渐变（≥3 套）', (svgTxt.match(/<radialGradient/g) || []).length >= 3,
    (svgTxt.match(/<radialGradient/g) || []).length + ' 套');
  check('坐标盒 12 条棱 + 虚线网格',
    svgTxt.includes('stroke-dasharray="2 3"') && (svgTxt.match(/<line/g) || []).length > 40,
    (svgTxt.match(/<line/g) || []).length + ' 条线');
  check('图例含 A / B / C', ['>A<', '>B<', '>C<'].every((t) => svgTxt.includes(t)));
  check('轴标题在（x / y / z）', ['>x<', '>y<', '>z<'].every((t) => svgTxt.includes(t)));
  check('悬浮提示带坐标', /<title>A · x=/.test(svgTxt));

  /* 半径与数值单调：value=8 的球应大于 value=3 的球 */
  const radii = await win.eval(`(function(){
    var svg=document.querySelector('#tk-plot svg');
    var cs=[].map.call(svg.querySelectorAll('circle[fill^="url(#dbg"]'),function(c){
      var t=c.querySelector('title'); var m=/value=([\\d.]+)/.exec(t?t.textContent:'');
      return {r:+c.getAttribute('r'), v:m?+m[1]:null};
    });
    var big=cs.filter(function(o){return o.v===8;}).map(function(o){return o.r;});
    var small=cs.filter(function(o){return o.v===3;}).map(function(o){return o.r;});
    return {big: big.length? big[0]:null, small: small.length? small[0]:null};
  })()`);
  check('球大小随 value 变化（8 > 3）', radii && radii.big > radii.small,
    radii ? radii.big + ' vs ' + radii.small : 'null');

  /* 拖拽改视角：派发 mousedown → mousemove → mouseup */
  const before = await win.eval(`(function(){
    var s=document.querySelector('[data-bind="style.azim"]'); return s? s.value : null; })()`);
  await win.eval(`(function(){
    var host=document.querySelector('#tk-plot');
    host.dispatchEvent(new MouseEvent('mousedown',{bubbles:true,button:0,clientX:300,clientY:300}));
    window.dispatchEvent(new MouseEvent('mousemove',{bubbles:true,clientX:380,clientY:300}));
  })()`);
  await sleep(200);
  const after = await win.eval(`(function(){
    var s=document.querySelector('[data-bind="style.azim"]'); return s? s.value : null; })()`);
  await win.eval(`window.dispatchEvent(new MouseEvent('mouseup',{bubbles:true}))`);
  check('拖拽改变了水平视角', before !== after, before + ' → ' + after);

  const bodyText = doc.body.textContent || '';
  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText.includes(s)));
  check('图形设置四分组',
    ['文本样式', '标题设置', '图形设置', '图形颜色'].every((s) => bodyText.includes(s)));
  check('图形设置含「XY轴设置 / 图形设置」两个小节',
    bodyText.includes('XY 轴设置') && bodyText.includes('图形样式'), '小节标题');
  check('图形样式下拉有球面/平面/方块',
    (function () {
      const sel = doc.querySelector('[data-bind="style.shape"]');
      return !!sel && sel.options.length === 3;
    })(), '选项数');
  check('分组配色槽 A/B/C 都在',
    ['data-gcol="A"', 'data-gcol="B"', 'data-gcol="C"'].every((t) => !!doc.querySelector('[data-gcol]'))
    && doc.querySelectorAll('[data-gcol]').length === 3,
    doc.querySelectorAll('[data-gcol]').length + ' 个色槽');
  check('随机变色按钮在', !!doc.querySelector('#b3-random'));
  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  check('状态栏报点数与分组', /299 个点，3 个分组/.test(bodyText),
    (bodyText.match(/\d+ 个点，\d+ 个分组/) || [])[0]);
  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const passed = out.filter(Boolean).length;
  console.log(`\n${passed}/${out.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(passed === out.length ? 0 : 1);
})();
