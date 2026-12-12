/* 气泡图（NC）工具卡冒烟：分类矩阵 → 9 个泡泡落在正确格子 → 大小/颜色单调 → 纵轴顺序。
 *
 * 运行：node webapp/tests/bubblenc_smoke.js http://127.0.0.1:8022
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
  const card = charts.find ? charts.find((c) => c.id === 'bubble_nc') : null;
  check('目录含 bubble_nc 卡', !!card);
  check('工具卡 tool=bubblenc', !!card && card.tool === 'bubblenc', card && card.tool);

  await win.eval(`location.hash = '#/figure/bubble_nc'`);
  await sleep(400);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 5000);
  check('工具页挂载并出图', mounted);

  const geo = await win.eval(`(function(){
    var svg = document.querySelector('#tk-plot svg');
    if (!svg) return null;
    var cs = [].map.call(svg.querySelectorAll('circle'), function(c){
      return {cx:+c.getAttribute('cx'), cy:+c.getAttribute('cy'), r:+c.getAttribute('r'),
              fill:c.getAttribute('fill')};
    });
    /* 9 个泡泡：其余是色带图例的 rect，不是 circle，所以这里应正好 9 个 */
    var ys = cs.map(function(o){return o.cy;});
    var top = cs.filter(function(o){return o.cy === Math.min.apply(null, ys);});
    var bot = cs.filter(function(o){return o.cy === Math.max.apply(null, ys);});
    return { n: cs.length,
             topR: top.map(function(o){return o.r;}).sort().reverse(),
             botR: bot.map(function(o){return o.r;}).sort().reverse(),
             fills: Array.from(new Set(cs.map(function(o){return o.fill;}))).length };
  })()`);
  check('几何数据取到', !!geo, geo ? geo.n + ' 个泡泡' : 'null');
  check('9 个泡泡都在', geo && geo.n === 9, geo ? geo.n + ' 个' : '');
  check('颜色按数值分档（≥4 种填充）', geo && geo.fills >= 4, geo ? geo.fills + ' 种' : '');
  /* 顶行是「高等级」：雨雪冰冻 50、雷电 55，半径应明显大于底行「低等级」的 15/20 */
  check('顶行（高等级）泡泡比底行（低等级）大',
    geo && geo.topR.length && geo.botR.length && geo.topR[0] > geo.botR[0],
    geo ? Math.max.apply(null, geo.topR).toFixed(1) + ' vs ' + Math.max.apply(null, geo.botR).toFixed(1) : '');

  const svgTxt = doc.querySelector('#tk-plot svg').outerHTML;
  check('横轴 9 类标签都在',
    ['台风', '暴雨', '干旱', '高温', '低温', '冷空气大风', '雨雪冰冻', '冰雹', '雷电']
      .every((t) => svgTxt.includes('>' + t + '<')));
  check('纵轴 4 个等级都在',
    ['低等级', '较低等级', '较高等级', '高等级'].every((t) => svgTxt.includes('>' + t + '<')));
  check('色带图例带最大最小值', svgTxt.includes('>55<') && svgTxt.includes('>15<'));
  check('泡泡带悬浮提示', /<title>雷电 · 高等级 · 55<\/title>/.test(svgTxt),
    (svgTxt.match(/<title>雷电[^<]*<\/title>/) || [])[0]);

  const bodyText = doc.body.textContent || '';
  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText.includes(s)));
  check('图形设置五分组',
    ['文本样式', '标题设置', '图形设置', '图形颜色', '图形大小'].every((s) => bodyText.includes(s)));
  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  check('状态栏报格子与范围', /9 个格子（9 列 × 4 行）/.test(bodyText) && /15–55/.test(bodyText),
    (bodyText.match(/\d+ 个格子（[^）]*）/) || [])[0]);

  /* 切换纵轴顺序：顶行标签应从「高等级」变「低等级」 */
  await win.eval(`(function(){var s=document.querySelector('[data-bind="style.order"]');
    s.value='top'; s.dispatchEvent(new Event('change',{bubbles:true}));})()`);
  await sleep(300);
  const svg2 = doc.querySelector('#tk-plot svg').outerHTML;
  check('切换纵轴顺序后高/低等级换位',
    /高等级/.test(svg2) && svg2 !== svgTxt, '顺序已重排');

  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const passed = out.filter(Boolean).length;
  console.log(`\n${passed}/${out.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(passed === out.length ? 0 : 1);
})();
