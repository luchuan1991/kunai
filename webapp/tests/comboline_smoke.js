/* 复合连线柱状图冒烟：柱数、折线点、双轴刻度与图例。
 *
 * 运行：node webapp/tests/comboline_smoke.js http://127.0.0.1:8022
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
  const card = charts.find ? charts.find((c) => c.id === 'combo_line') : null;
  check('目录含 combo_line 卡', !!card);
  check('工具卡 tool=comboline', !!card && card.tool === 'comboline', card && card.tool);

  await win.eval(`location.hash = '#/figure/combo_line'`);
  await sleep(400);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 6000);
  check('工具页挂载并出图', mounted);

  const probe = () => win.eval(`(function(){
    var svg = document.querySelector('#tk-plot svg');
    if (!svg) return null;
    var bars = [].filter.call(svg.querySelectorAll('rect'), function(r){
      var h = +r.getAttribute('height'), w = +r.getAttribute('width');
      /* h > 12 排除图例色块（18×9）与白底；柱子都远高于这个阈值 */
      return h > 12 && w > 2 && (r.getAttribute('fill')||'').indexOf('#') === 0 && w < 40;
    });
    var marks = [].filter.call(svg.querySelectorAll('circle'), function(c){
      return !!c.querySelector('title');
    });
    var paths = [].filter.call(svg.querySelectorAll('path'), function(p){
      return (p.getAttribute('fill')||'') === 'none';
    });
    return { bars: bars.length, marks: marks.length, lines: paths.length,
      fills: Array.from(new Set(bars.map(function(b){ return b.getAttribute('fill'); }))) };
  })()`);

  const g = await probe();
  check('几何数据取到', !!g, g ? g.bars + ' 柱 / ' + g.lines + ' 线 / ' + g.marks + ' 点' : 'null');
  check('30 根柱（5 X × 6 组）', g && g.bars === 30, g ? g.bars + ' 根' : '');
  check('3 条折线 / 15 个数据点', g && g.lines === 3 && g.marks === 15,
    g ? g.lines + ' 线 / ' + g.marks + ' 点' : '');
  check('六种柱色', g && g.fills.length === 6, g ? g.fills.join(',') : '');

  const svgTxt = doc.querySelector('#tk-plot svg').outerHTML;
  check('左轴刻度 0–180（步长 30）',
    ['>0<', '>30<', '>90<', '>180<'].every((t) => svgTxt.includes(t)),
    (svgTxt.match(/>(0|30|60|90|120|150|180)</g) || []).join(','));
  check('右轴 0%–18%（步长 3%）',
    ['>0%<', '>6%<', '>12%<', '>18%<'].every((t) => svgTxt.includes(t)));
  check('折线点提示带百分比（Line1 · 12 = 18%）',
    /<title>Line1 · 12 = 18%<\/title>/.test(svgTxt),
    (svgTxt.match(/<title>Line1 · 12[^<]*<\/title>/) || [])[0]);
  check('三轴标题都在（Bar Value / Line Value / X Label）',
    svgTxt.includes('Bar Value') && svgTxt.includes('Line Value') && svgTxt.includes('X Label'));
  check('图例含 6 柱 + 3 线',
    ['>a<', '>b<', '>c<', '>d<', '>e<', '>f<', '>Line1<', '>Line2<', '>Line3<'].every((t) => svgTxt.includes(t)));

  const bodyText = doc.body.textContent || '';
  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText.includes(s)));
  check('图形设置五组',
    ['文本样式', '标题设置', '图形设置', '图形颜色', '图形大小'].every((s) => bodyText.includes(s)));
  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  check('状态栏写明左轴量柱、右轴量百分比', /左轴量柱/.test(bodyText),
    (bodyText.match(/5 个 X[^；]*/) || [])[0]);
  check('颜色槽 6 柱 + 3 线', doc.querySelectorAll('[data-bcol]').length === 6
    && doc.querySelectorAll('[data-lcol]').length === 3,
    doc.querySelectorAll('[data-bcol]').length + ' / ' + doc.querySelectorAll('[data-lcol]').length);

  /* 最后再清掉折线表：应退化为纯柱状图，且不报错（放在颜色槽检查之后，否则线色槽已消失） */
  await win.eval(`(function(){var ta=document.querySelector('#cl-lines'); ta.value='X\\tLine1\\n';
    document.querySelector('#cl-run').click();})()`);
  await sleep(400);
  const g2 = await probe();
  check('折线表清空后仍能出柱（容错）', !!g2 && g2.bars === 30, g2 ? g2.bars + ' 根' : 'null');
  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const passed = out.filter(Boolean).length;
  console.log(`\n${passed}/${out.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(passed === out.length ? 0 : 1);
})();
