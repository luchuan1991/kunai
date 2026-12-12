/* 分组比例柱状图冒烟：堆叠归一、面板、图例分组与设置面板。
 *
 * 运行：node webapp/tests/propstack_smoke.js http://127.0.0.1:8022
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
  const card = charts.find ? charts.find((c) => c.id === 'prop_stack') : null;
  check('目录含 prop_stack 卡', !!card);
  check('工具卡 tool=propstack', !!card && card.tool === 'propstack', card && card.tool);

  await win.eval(`location.hash = '#/figure/prop_stack'`);
  await sleep(400);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 6000);
  check('工具页挂载并出图', mounted);

  const probe = () => win.eval(`(function(){
    var svg = document.querySelector('#tk-plot svg');
    if (!svg) return null;
    var bars = [].map.call(svg.querySelectorAll('rect'), function(r){
      return { x:+r.getAttribute('x'), y:+r.getAttribute('y'),
               w:+r.getAttribute('width'), h:+r.getAttribute('height'),
               fill:(r.getAttribute('fill')||'').toLowerCase() };
    }).filter(function(b){ return b.h > 0 && b.w > 20 && b.fill !== '#ffffff'; });
    var byX = {};
    bars.forEach(function(b){ var k = b.x.toFixed(1); byX[k] = (byX[k]||0) + b.h; });
    return { n: bars.length, stacks: Object.keys(byX).map(function(k){ return byX[k]; }),
             colors: Array.from(new Set(bars.map(function(b){ return b.fill; }))) };
  })()`);

  const g = await probe();
  check('几何数据取到', !!g, g ? g.n + ' 段' : 'null');
  check('48 段（2 面板 × 2 柱 × 12 类型）', g && g.n === 48, g ? g.n + ' 段' : '');
  check('四根柱都堆到同一高度（100%）', !!g && g.stacks.length === 4
    && Math.abs(Math.max.apply(null, g.stacks) - Math.min.apply(null, g.stacks)) < 1.5,
    g ? g.stacks.map((v) => v.toFixed(1)).join(' / ') : '');
  check('12 种类型色', g && g.colors.length === 12, g ? g.colors.length + ' 种' : '');

  const svgTxt = doc.querySelector('#tk-plot svg').outerHTML;
  check('两个面板标题在', svgTxt.includes('>Duodenum<') && svgTxt.includes('>Colon<'));
  check('y 轴刻度 0 / 0.2 / 0.8 / 1',
    ['>0<', '>0.2<', '>0.8<', '>1<'].every((t) => svgTxt.includes(t)),
    (svgTxt.match(/>(0|0\.2|0\.8|1)</g) || []).join(','));
  check('四个门类名都在图例里',
    ['>Bacteroidetes<', '>Firmicutes<', '>Proteobacteria<', '>Other<'].every((t) => svgTxt.includes(t)));
  check('y 轴标题 Relative abundance', svgTxt.includes('Relative abundance'));
  check('悬浮提示带占比', /Duodenum · lgA\+ · A1 = 10%/.test(svgTxt),
    (svgTxt.match(/<title>Duodenum · lgA\+ · A1[^<]*<\/title>/) || [])[0]);

  /* 切「按原始值」：四根柱不再等高（Duodenum 300/420、Colon 300/420 各两根同高但两面板不同） */
  await win.eval(`(function(){var s=document.querySelector('[data-bind="style.norm"]');
    s.value='raw'; s.dispatchEvent(new Event('change',{bubbles:true}));})()`);
  await sleep(350);
  const g2 = await probe();
  check('按原始值后柱高不再全等于 100%',
    !!g2 && Math.abs(Math.max.apply(null, g2.stacks) - Math.min.apply(null, g2.stacks)) > 5,
    g2 ? g2.stacks.map((v) => v.toFixed(1)).join(' / ') : '');

  const bodyText = doc.body.textContent || '';
  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText.includes(s)));
  check('图形设置五组',
    ['文本样式', '标题设置', '图形设置', '图形颜色', '图形大小'].every((s) => bodyText.includes(s)));
  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  check('状态栏写明归一方式', /归一到 100%/.test(bodyText),
    (bodyText.match(/2 个分组[^；]*/) || [])[0]);
  check('颜色槽列出 12 个类型', doc.querySelectorAll('[data-tcol]').length === 12,
    doc.querySelectorAll('[data-tcol]').length + ' 个');
  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const passed = out.filter(Boolean).length;
  console.log(`\n${passed}/${out.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(passed === out.length ? 0 : 1);
})();
