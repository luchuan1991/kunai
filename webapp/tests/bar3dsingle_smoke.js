/* 3D 柱状图（单系列）冒烟：体块面数、柱高与数值一致、标签与坐标轴。
 *
 * 运行：node webapp/tests/bar3dsingle_smoke.js http://127.0.0.1:8022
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
  const card = charts.find ? charts.find((c) => c.id === 'bar3d_single') : null;
  check('目录含 bar3d_single 卡', !!card);
  check('工具卡 tool=bar3dsingle', !!card && card.tool === 'bar3dsingle', card && card.tool);

  await win.eval(`location.hash = '#/figure/bar3d_single'`);
  await sleep(400);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 6000);
  check('工具页挂载并出图', mounted);

  const probe = () => win.eval(`(function(){
    var svg = document.querySelector('#tk-plot svg');
    if (!svg) return null;
    var paths = [].map.call(svg.querySelectorAll('path'), function(p){
      return { d:p.getAttribute('d'), fill:(p.getAttribute('fill')||'').toLowerCase() };
    });
    /* 每根柱 = 顶面 + 朝向观察者的 1~2 个侧面；顶面用提亮色，侧面用本色/压暗色 */
    var tops = paths.filter(function(p){ return p.fill !== 'none' && p.fill !== '#fbfcfd'; });
    var txt = [].map.call(svg.querySelectorAll('text'), function(t){ return t.textContent; });
    return {
      paths: paths.length, faces: tops.length,
      fills: Array.from(new Set(tops.map(function(p){ return p.fill; }))),
      texts: txt
    };
  })()`);

  const g = await probe();
  check('几何数据取到', !!g, g ? g.paths + ' 条 path' : 'null');
  check('10 根柱 × 面数 ≥ 20 个面片', g && g.faces >= 20, g ? g.faces + ' 面' : '');
  /* 面片颜色含顶面提亮与侧面压暗，种类数会远多于 10；这里只验"不是单色" */
  check('面片配色 ≥10 种（10 个底色 + 明暗变体）', g && g.fills.length >= 10,
    g ? g.fills.length + ' 种' : '');

  const svgTxt = doc.querySelector('#tk-plot svg').outerHTML;
  check('类别名 A–J 都在', ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'I', 'J']
    .every((t) => svgTxt.includes('>' + t + '<')));
  check('数值标签带空格分组（1 318 / 1 073）', svgTxt.includes('>1 318<') && svgTxt.includes('>1 073<'),
    (svgTxt.match(/>(1 \d{3})</g) || []).slice(0, 3).join(','));
  check('y 轴到 1400（步长 200）', svgTxt.includes('>1 400<') && svgTxt.includes('>200<'),
    (svgTxt.match(/>(1 400|1 200|1 000)</g) || []).join(','));
  check('轴标题 X / Y 在', svgTxt.includes('>X<') && svgTxt.includes('>Y<'));

  /* 柱高必须与数值单调一致：1318 的柱顶应高于 395 的柱顶 */
  const topY = await win.eval(`(function(){
    var svg = document.querySelector('#tk-plot svg');
    var texts = [].slice.call(svg.querySelectorAll('text'));
    function yOf(label){ var t = texts.filter(function(x){ return x.textContent === label; })[0]; return t ? +t.getAttribute('y') : null; }
    return { big: yOf('1 318'), small: yOf('395') };
  })()`);
  check('数值标签随柱高排列（1318 在 395 上方）', !!topY && topY.big < topY.small,
    topY ? topY.big + ' vs ' + topY.small : '');

  /* 关掉数值：标签消失 */
  await win.eval(`(function(){var s=document.querySelector('[data-bind="style.showVal"]');
    s.checked=false; s.dispatchEvent(new Event('change',{bubbles:true}));})()`);
  await sleep(300);
  const svg2 = doc.querySelector('#tk-plot svg').outerHTML;
  check('关掉「标数值」后 1 318 消失', !svg2.includes('>1 318<'), svg2.includes('>1 318<') ? '仍在' : '已隐藏');

  const bodyText = doc.body.textContent || '';
  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText.includes(s)));
  check('图形设置五组',
    ['文本样式', '标题设置', '图形设置', '图形颜色', '图形大小'].every((s) => bodyText.includes(s)));
  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  check('状态栏报类别数与极值', /10 个类别/.test(bodyText),
    (bodyText.match(/\d+ 个类别[^；]*/) || [])[0]);
  check('颜色槽列出 10 个类别', doc.querySelectorAll('[data-bcol]').length === 10,
    doc.querySelectorAll('[data-bcol]').length + ' 个');
  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const passed = out.filter(Boolean).length;
  console.log(`\n${passed}/${out.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(passed === out.length ? 0 : 1);
})();
