/* 簇状柱形图冒烟：母柱=子柱求和、母柱包住子柱、坐标轴与设置面板。
 *
 * 运行：node webapp/tests/clusterbar_smoke.js http://127.0.0.1:8022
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
  const card = charts.find ? charts.find((c) => c.id === 'cluster_bar') : null;
  check('目录含 cluster_bar 卡', !!card);
  check('工具卡 tool=clusterbar', !!card && card.tool === 'clusterbar', card && card.tool);

  await win.eval(`location.hash = '#/figure/cluster_bar'`);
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
    }).filter(function(b){
      /* 图例色块是 10×10 的方块，不能算进柱形 */
      return b.h > 2 && b.w > 2 && b.fill !== '#ffffff' && !(Math.abs(b.w - 10) < 0.5 && Math.abs(b.h - 10) < 0.5);
    });
    var mothers = rects.filter(function(b){ return b.fill === '#b4b4b4'; });
    var kids = rects.filter(function(b){ return b.fill !== '#b4b4b4'; });
    /* 每根母柱的顶端，必须不高于它范围内所有子柱的顶端 */
    var bad = 0;
    mothers.forEach(function(m){
      kids.forEach(function(k){
        var inside = k.x >= m.x - 1 && k.x + k.w <= m.x + m.w + 1;
        if (inside && k.y < m.y - 0.6) bad++;
      });
    });
    return { n: rects.length, mothers: mothers.length, kids: kids.length, bad: bad,
             motherW: mothers.length ? mothers[0].w : 0,
             kidW: kids.length ? kids[0].w : 0,
             tops: mothers.map(function(m){ return Math.round(m.y); }),
             fills: Array.from(new Set(kids.map(function(b){ return b.fill; }))) };
  })()`);

  const g = await probe();
  check('几何数据取到', !!g, g ? g.n + ' 个柱形（母 ' + g.mothers + ' / 子 ' + g.kids + '）' : 'null');
  check('4 根母柱 + 16 根子柱', g && g.mothers === 4 && g.kids === 16,
    g ? g.mothers + ' / ' + g.kids : '');
  check('子柱全部落在母柱宽度内且不高于母柱顶', g && g.bad === 0, g ? '越界 ' + g.bad + ' 处' : '');
  check('母柱比子柱宽（灰柱装彩柱）', g && g.motherW > g.kidW * 3,
    g ? '母 ' + g.motherW.toFixed(0) + ' vs 子 ' + g.kidW.toFixed(0) : '');
  check('子柱 4 种颜色', g && g.fills.length === 4, g ? g.fills.join(',') : '');
  check('母柱依次变矮（Jan→Apr）',
    !!g && g.tops.every((v, i) => i === 0 || v >= g.tops[i - 1] - 1),
    g ? g.tops.join(' / ') : '');

  const svgTxt = doc.querySelector('#tk-plot svg').outerHTML;
  check('合计标签 172.1938 在', svgTxt.includes('>172.1938<'),
    (svgTxt.match(/>17[0-9]\.[0-9]+</) || [])[0]);
  check('四个母类名都在', ['>Jan<', '>Feb<', '>Mar<', '>Apr<'].every((t) => svgTxt.includes(t)));
  check('y 轴刻度 0 / 210', svgTxt.includes('>0<') && svgTxt.includes('>210<'),
    (svgTxt.match(/>(0|30|210)</g) || []).join(','));
  check('图例含 A–D 与 Total value',
    ['>A<', '>B<', '>C<', '>D<', 'Total value'].every((t) => svgTxt.includes(t)));
  check('悬浮提示带母类 · 子柱 = 值', /<title>Jan · A = 35\.9911<\/title>/.test(svgTxt),
    (svgTxt.match(/<title>Jan · A[^<]*<\/title>/) || [])[0]);

  /* 关掉母柱：只剩 16 根子柱 */
  await win.eval(`(function(){var s=document.querySelector('[data-bind="style.showMother"]');
    s.checked=false; s.dispatchEvent(new Event('change',{bubbles:true}));})()`);
  await sleep(300);
  const g2 = await probe();
  check('关掉母柱后只剩 16 根子柱', g2 && g2.mothers === 0 && g2.kids === 16,
    g2 ? g2.mothers + ' / ' + g2.kids : '');

  const bodyText = doc.body.textContent || '';
  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText.includes(s)));
  check('图形设置六分组',
    ['图形颜色', '标题设置', '标签设置', '坐标轴设置', '图例设置', '图形大小']
      .every((s) => bodyText.includes(s)));
  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  check('状态栏写明母柱=子柱求和', /母柱 = 子柱求和/.test(bodyText),
    (bodyText.match(/4 个母类[^；]*/) || [])[0]);
  check('颜色槽列出 4 个子柱', doc.querySelectorAll('[data-gcol]').length === 4,
    doc.querySelectorAll('[data-gcol]').length + ' 个');
  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const passed = out.filter(Boolean).length;
  console.log(`\n${passed}/${out.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(passed === out.length ? 0 : 1);
})();
