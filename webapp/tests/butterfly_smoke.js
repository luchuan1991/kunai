/* 蝶形并列柱状图冒烟：左右方向、两把刻度、组内条数、组序与图例。
 *
 * 运行：node webapp/tests/butterfly_smoke.js http://127.0.0.1:8022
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
  const card = charts.find ? charts.find((c) => c.id === 'butterfly_bar') : null;
  check('目录含 butterfly_bar 卡', !!card);
  check('工具卡 tool=butterfly', !!card && card.tool === 'butterfly', card && card.tool);

  await win.eval(`location.hash = '#/figure/butterfly_bar'`);
  await sleep(400);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 6000);
  check('工具页挂载并出图', mounted);

  const probe = () => win.eval(`(function(){
    var svg = document.querySelector('#tk-plot svg');
    if (!svg) return null;
    var zero = null;
    [].forEach.call(svg.querySelectorAll('line'), function(l){
      if ((l.getAttribute('stroke')||'').toLowerCase() === '#22252b') zero = +l.getAttribute('x1');
    });
    var bars = [].map.call(svg.querySelectorAll('rect'), function(r){
      return { x:+r.getAttribute('x'), y:+r.getAttribute('y'),
               w:+r.getAttribute('width'), h:+r.getAttribute('height'),
               fill:(r.getAttribute('fill')||'').toLowerCase() };
    }).filter(function(b){ return b.h > 10 && b.w > 0 && b.fill && b.fill !== 'none' && b.fill !== '#ffffff'; });
    var left = bars.filter(function(b){ return b.x + b.w <= zero + 1.5; });
    var right = bars.filter(function(b){ return b.x >= zero - 1.5; });
    var wheat = null;
    [].forEach.call(svg.querySelectorAll('text'), function(t){
      if (t.textContent === 'Wheat straw') wheat = +t.getAttribute('y');
    });
    return {
      wheatY: wheat,
      zero: zero, n: bars.length, left: left.length, right: right.length,
      maxLeft: Math.max.apply(null, left.map(function(b){ return b.w; })),
      maxRight: Math.max.apply(null, right.map(function(b){ return b.w; })),
      fills: Array.from(new Set(bars.map(function(b){ return b.fill; })))
    };
  })()`);

  const g = await probe();
  check('几何数据取到', !!g, g ? g.n + ' 根条形，零线 x=' + (g && g.zero) : 'null');
  check('28 根条形（4 组 ×（5 左 + 2 右））', g && g.n === 28, g ? g.n + ' 根' : '');
  check('左 20 / 右 8', g && g.left === 20 && g.right === 8, g ? g.left + ' / ' + g.right : '');
  check('左条全部止于零线、右条全部起于零线',
    !!g && g.left + g.right === g.n, g ? '左 ' + g.left + ' + 右 ' + g.right : '');

  /* 两把尺：左最大 39.26/40、右最大 79.55/80，像素长度应几乎相同（数值差 2 倍） */
  const ratio = g ? g.maxLeft / g.maxRight : 0;
  check('左右各一把尺（最长条长度接近，数值差 2 倍）', Math.abs(ratio - 1) < 0.04,
    g ? ratio.toFixed(3) + '（左 ' + g.maxLeft.toFixed(0) + ' vs 右 ' + g.maxRight.toFixed(0) + '）' : '');

  const svgTxt = doc.querySelector('#tk-plot svg').outerHTML;
  check('四组组名都在（Wheat straw … Biogas residue）',
    ['Wheat straw', 'Maize straw', 'Pig manure', 'Biogas residue'].every((t) => svgTxt.includes(t)));
  check('左轴刻度 40/30/20/10', ['>40<', '>30<', '>20<', '>10<'].every((t) => svgTxt.includes(t)));
  check('右轴刻度 60 / 80 在', svgTxt.includes('>60<') && svgTxt.includes('>80<'));
  check('中线两侧各有一个 0', (svgTxt.match(/>0</g) || []).length >= 2,
    (svgTxt.match(/>0</g) || []).length + ' 个');
  check('3 条组间虚线', (svgTxt.match(/stroke-dasharray="4 3"/g) || []).length === 3,
    (svgTxt.match(/stroke-dasharray="4 3"/g) || []).length + ' 条');
  check('七个指标名都进了图例',
    ['>C<', '>N<', '>Hemicelluloses<', '>Cellulose<', '>Lignin<', '>H<', '>K<'].every((t) => svgTxt.includes(t)));
  check('悬浮提示带组名与指标', /<title>Wheat straw · K = 79\.55<\/title>/.test(svgTxt),
    (svgTxt.match(/<title>Wheat straw · K[^<]*<\/title>/) || [])[0]);
  check('配色取自方案（C 灰 / K 墨绿）',
    !!g && g.fills.indexOf('#5b595a') >= 0 && g.fills.indexOf('#2f5c61') >= 0, g ? g.fills.join(',') : '');

  /* 组序：默认倒序时 Wheat straw 在最上面；切原表顺序后它应移到最下面 */
  const beforeY = g ? g.wheatY : 0;
  await win.eval(`(function(){var s=document.querySelector('[data-bind="style.groupOrder"]');
    s.value='data'; s.dispatchEvent(new Event('change',{bubbles:true}));})()`);
  await sleep(300);
  const g2 = await probe();
  check('切原表顺序后 Wheat straw 移到最下面',
    !!g2 && g2.wheatY > beforeY + 40, g2 ? 'y ' + beforeY + ' → ' + g2.wheatY : '');

  /* 标数值 */
  await win.eval(`(function(){var s=document.querySelector('[data-bind="style.showValues"]');
    s.checked=true; s.dispatchEvent(new Event('change',{bubbles:true}));})()`);
  await sleep(300);
  const svg2 = doc.querySelector('#tk-plot svg').outerHTML;
  check('标数值后出现 79.55 / 39.26', svg2.includes('>79.55<') && svg2.includes('>39.26<'),
    (svg2.match(/>(79\.55|39\.26)</g) || []).join(','));

  const bodyText = doc.body.textContent || '';
  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText.includes(s)));
  check('图形设置五分组',
    ['文本样式', '标题设置', '图形设置', '图形颜色', '图形大小'].every((s) => bodyText.includes(s)));
  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  check('状态栏点明两把尺不同', /两把尺不同|别跨中线/.test(bodyText),
    (bodyText.match(/左[右]?侧刻度[^；]*/) || [])[0]);
  check('颜色槽列出 7 个指标', doc.querySelectorAll('[data-gcol]').length === 7,
    doc.querySelectorAll('[data-gcol]').length + ' 个');
  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const passed = out.filter(Boolean).length;
  console.log(`\n${passed}/${out.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(passed === out.length ? 0 : 1);
})();
