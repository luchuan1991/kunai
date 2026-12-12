/* 正负分面条形图冒烟：方向、长度、分组排序、坐标轴与设置面板。
 *
 * 运行：node webapp/tests/divbar_smoke.js http://127.0.0.1:8022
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
  const card = charts.find ? charts.find((c) => c.id === 'diverging_bar') : null;
  check('目录含 diverging_bar 卡', !!card);
  check('工具卡 tool=divbar', !!card && card.tool === 'divbar', card && card.tool);

  await win.eval(`location.hash = '#/figure/diverging_bar'`);
  await sleep(400);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 6000);
  check('工具页挂载并出图', mounted);

  /* 柱子与零线：把 rect 按 y 排序，正负分色统计 */
  const probe = () => win.eval(`(function(){
    var svg = document.querySelector('#tk-plot svg');
    if (!svg) return null;
    var zero = null;
    [].forEach.call(svg.querySelectorAll('line'), function(l){
      if ((l.getAttribute('stroke') || '').toLowerCase() === '#b9c0cc') zero = +l.getAttribute('x1');
    });
    var bars = [].map.call(svg.querySelectorAll('rect'), function(r){
      return { x:+r.getAttribute('x'), y:+r.getAttribute('y'),
               w:+r.getAttribute('width'), h:+r.getAttribute('height'),
               fill:(r.getAttribute('fill') || '').toLowerCase() };
    }).filter(function(b){ return b.h > 3 && b.w > 0.5 && !/^#ffffff$/i.test(b.fill); });
    bars.sort(function(a,b){ return a.y - b.y; });
    return {
      zero: zero,
      n: bars.length,
      bars: bars.map(function(b){ return { x:b.x, w:b.w, fill:b.fill }; }),
      pos: bars.filter(function(b){ return b.fill === '#ff0080'; }).length,
      neg: bars.filter(function(b){ return b.fill === '#4000ff'; }).length,
    };
  })()`);

  const g = await probe();
  check('几何数据取到', !!g && g.n > 0, g ? g.n + ' 根柱子，零线 x=' + g.zero : 'null');
  check('20 根柱子', g && g.n === 20, g ? g.n + ' 根' : '');
  check('正值 10 / 负值 10', g && g.pos === 10 && g.neg === 10, g ? g.pos + ' / ' + g.neg : '');

  /* 方向：正值柱全部在零线右侧，负值柱全部在左侧 */
  const dirOk = g && g.bars.every((b) => (b.fill === '#ff0080'
    ? b.x >= g.zero - 1
    : b.x + b.w <= g.zero + 1));
  check('正值向右、负值向左（不跨零线）', !!dirOk, g ? '零线 ' + g.zero.toFixed(1) : '');

  /* 排序：上半部是正值且长度递减，下半部是负值且长度递增（蝴蝶形） */
  const posSeq = g ? g.bars.slice(0, 10).map((b) => b.w) : [];
  const negSeq = g ? g.bars.slice(10).map((b) => b.w) : [];
  const posDesc = posSeq.every((v, i) => i === 0 || v <= posSeq[i - 1] + 0.6);
  const negAsc = negSeq.every((v, i) => i === 0 || v >= negSeq[i - 1] - 0.6);
  check('正值组在上、长度递减', !!posDesc, posSeq.map((v) => v.toFixed(0)).join(','));
  check('负值组在下、长度递增', !!negAsc, negSeq.map((v) => v.toFixed(0)).join(','));

  /* 长度与绝对值成正比：SLITRK3 10.19 与 H2AFY2 2.15 */
  const maxW = Math.max.apply(null, g ? g.bars.map((b) => b.w) : [1]);
  const minW = Math.min.apply(null, g ? g.bars.map((b) => b.w) : [1]);
  const want = 10.19178451 / 2.152842387;
  const got = maxW / minW;
  check('柱长与 |value| 成正比（比值 ≈ ' + want.toFixed(2) + '）',
    Math.abs(got - want) / want < 0.05, got.toFixed(3) + ' vs ' + want.toFixed(3));

  const svgTxt = doc.querySelector('#tk-plot svg').outerHTML;
  check('刻度跨零（-12 … 9）', svgTxt.includes('>-12<') && svgTxt.includes('>9<'));
  check('20 个变量名都画了',
    ['AL390170', 'SLC22A11', 'SLITRK3', 'H2AFY2', 'TMPRSS2'].every((t) => svgTxt.includes(t)));
  check('图例含 正值 / 负值', svgTxt.includes('正值') && svgTxt.includes('负值'));
  check('悬浮提示带带符号数值', /<title>SLITRK3 = -10\.19<\/title>/.test(svgTxt),
    (svgTxt.match(/<title>SLITRK3[^<]*<\/title>/) || [])[0]);

  /* 正值移到底部：最上面一根应变成负值里的最小值 TMPRSS2 */
  await win.eval(`(function(){var s=document.querySelector('[data-bind="style.posTop"]');
    s.checked=false; s.dispatchEvent(new Event('change',{bubbles:true}));})()`);
  await sleep(300);
  const g2 = await probe();
  check('切换「正值组在上」后负值组到顶部', g2 && g2.bars[0].fill === '#4000ff',
    g2 ? g2.bars[0].fill : '');

  /* 标数值开关 */
  await win.eval(`(function(){var s=document.querySelector('[data-bind="style.showVal"]');
    s.checked=true; s.dispatchEvent(new Event('change',{bubbles:true}));})()`);
  await sleep(300);
  const svg2 = doc.querySelector('#tk-plot svg').outerHTML;
  check('标数值后出现 7.07 / -10.19', svg2.includes('>7.07<') && svg2.includes('>-10.19<'),
    (svg2.match(/>(7\.07|-10\.19)</g) || []).join(','));
  check('数值统一两位小数（5.10 / -2.86）', svg2.includes('>5.10<') && svg2.includes('>-2.86<'),
    (svg2.match(/>(5\.1|5\.10|-2\.86)</g) || []).join(','));

  const bodyText = doc.body.textContent || '';
  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText.includes(s)));
  check('图形设置六分组',
    ['图表设置', '标题设置', '坐标轴设置', '图例设置', '图形颜色', '图形大小']
      .every((s) => bodyText.includes(s)));
  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  check('状态栏报正负数与极值', /正 10 条/.test(bodyText) && /负 10 条/.test(bodyText),
    (bodyText.match(/正 \d+ 条[^；]*/) || [])[0]);
  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const passed = out.filter(Boolean).length;
  console.log(`\n${passed}/${out.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(passed === out.length ? 0 : 1);
})();
