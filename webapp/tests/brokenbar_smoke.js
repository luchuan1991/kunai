/* 多组截断柱状图冒烟：分组柱、自动/强制断轴、断口两侧刻度为真值。
 *
 * 运行：node webapp/tests/brokenbar_smoke.js http://127.0.0.1:8022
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
  const card = charts.find ? charts.find((c) => c.id === 'broken_bar') : null;
  check('目录含 broken_bar 卡', !!card);
  check('工具卡 tool=brokenbar', !!card && card.tool === 'brokenbar', card && card.tool);

  await win.eval(`location.hash = '#/figure/broken_bar'`);
  await sleep(400);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 5000);
  check('工具页挂载并出图', mounted);

  const bars = () => win.eval(`(function(){
    var svg = document.querySelector('#tk-plot svg');
    if (!svg) return null;
    var rs = [].map.call(svg.querySelectorAll('rect'), function(r){
      return {x:+r.getAttribute('x'), y:+r.getAttribute('y'),
              w:+r.getAttribute('width'), h:+r.getAttribute('height'),
              fill:r.getAttribute('fill')};
    }).filter(function(b){ return b.w > 13 && b.h > 5 && !/^#ffffff$/i.test(b.fill || ''); });
    return { n: rs.length, colors: Array.from(new Set(rs.map(function(b){ return b.fill; }))).length,
             maxH: Math.max.apply(null, rs.map(function(b){ return b.h; })),
             tops: rs.map(function(b){ return b.y; }).sort(function(a,b){ return a-b; }) };
  })()`);

  const g0 = await bars();
  check('几何数据取到', !!g0, g0 ? g0.n + ' 根柱子' : 'null');
  check('20 根柱子（5 变量 × 4 分组）', g0 && g0.n === 20, g0 ? g0.n + ' 根' : '');
  check('四种分组颜色', g0 && g0.colors === 4, g0 ? g0.colors + ' 种' : '');

  const svgTxt = doc.querySelector('#tk-plot svg').outerHTML;
  check('变量名都在（Beclin-1 / p-ULK1）', svgTxt.includes('Beclin-1') && svgTxt.includes('p-ULK1'));
  check('分组图例在', ['Tg-B1', 'AMPK+/+'].every((t) => svgTxt.includes(t)));
  check('自动模式未断轴（状态栏说明）', /未截断|未触发/.test(doc.body.textContent),
    (doc.body.textContent.match(/当前未截断[^；]*/) || [''])[0].slice(0, 40));

  /* 切强制截断 900–1000：应出现断口（bars 分成两段） */
  await win.eval(`(function(){
    var m=document.querySelector('[data-bind="style.breakMode"]'); m.value='on';
    m.dispatchEvent(new Event('change',{bubbles:true}));
    var lo=document.querySelector('[data-bind="style.breakLo"]'); lo.value='900';
    lo.dispatchEvent(new Event('change',{bubbles:true}));
    var hi=document.querySelector('[data-bind="style.breakHi"]'); hi.value='1000';
    hi.dispatchEvent(new Event('change',{bubbles:true}));
  })()`);
  await sleep(400);
  const g1 = await bars();
  const svg2 = doc.querySelector('#tk-plot svg').outerHTML;
  check('强制截断后柱段变多（上方补画一段）', g1 && g1.n > g0.n, g0.n + ' → ' + (g1 ? g1.n : '?'));
  check('断口标记已画出（斜线数量）', (svg2.match(/stroke="#c9ced8" stroke-width="1.4"/g) || []).length >= 4,
    (svg2.match(/stroke="#c9ced8" stroke-width="1.4"/g) || []).length + ' 条斜线');
  /* 断轴后：下半段刻度止于 900 以下（800），上半段从 1000 起；断口区间里不应出现刻度 */
  check('断轴后刻度跨过断口（800 … 1 000）', svg2.includes('>800<') && svg2.includes('>1 000<'),
    (svg2.match(/>(\d[\d ]*)</g) || []).slice(0, 12).join(','));
  check('断口区间 900–1000 内没有刻度', !/>9[0-9]0</.test(svg2),
    (svg2.match(/>9\d\d</g) || ['无']).join(','));
  check('状态栏报断口区间', /900–1000/.test(doc.body.textContent),
    (doc.body.textContent.match(/纵轴在 [^，]*截断/) || [''])[0]);

  const bodyText = doc.body.textContent || '';
  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText.includes(s)));
  check('图形设置六分组',
    ['图表设置', '标题设置', '坐标轴设置', '图例设置', '图形颜色', '图形大小']
      .every((s) => bodyText.includes(s)));
  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  check('状态栏报分组与变量数', /4 个分组 × 5 个变量/.test(bodyText),
    (bodyText.match(/\d+ 个分组 × \d+ 个变量/) || [])[0]);
  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const passed = out.filter(Boolean).length;
  console.log(`\n${passed}/${out.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(passed === out.length ? 0 : 1);
})();
