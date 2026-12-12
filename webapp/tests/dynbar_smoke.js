/* 动态复合柱状图冒烟：帧切换、饼图合计、时间轴与固定纵轴。
 *
 * 运行：node webapp/tests/dynbar_smoke.js http://127.0.0.1:8022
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
  const card = charts.find ? charts.find((c) => c.id === 'dyn_bar') : null;
  check('目录含 dyn_bar 卡', !!card);
  check('工具卡 tool=dynbar', !!card && card.tool === 'dynbar', card && card.tool);

  await win.eval(`location.hash = '#/figure/dyn_bar'`);
  await sleep(400);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 6000);
  check('工具页挂载并出图', mounted);

  const probe = () => win.eval(`(function(){
    var svg = document.querySelector('#tk-plot svg');
    if (!svg) return null;
    var bars = [].map.call(svg.querySelectorAll('rect'), function(r){
      return { x:+r.getAttribute('x'), y:+r.getAttribute('y'), w:+r.getAttribute('width'),
               h:+r.getAttribute('height'), fill:(r.getAttribute('fill')||'').toLowerCase() };
    }).filter(function(b){
      /* 图例色块是 10×10，别算成柱子 */
      /* 排除：白色底、透明的时间轴热区、10×10 的图例色块 */
      return b.h > 1 && b.w > 1 && b.fill !== '#ffffff' && b.fill !== 'transparent'
        && !(Math.abs(b.w - 10) < 0.6 && Math.abs(b.h - 10) < 0.6);
    });
    var pie = [].filter.call(svg.querySelectorAll('path, circle'), function(p){
      var f = (p.getAttribute('fill')||'').toLowerCase();
      return ['#58b2ff','#02b84a','#ff7031'].indexOf(f) >= 0 && p.tagName.toLowerCase() === 'path'
        && (p.getAttribute('d')||'').indexOf('A') > 0;
    }).length;
    var years = [].map.call(svg.querySelectorAll('text'), function(t){ return t.textContent; })
      .filter(function(t){ return /^20\\d\\d$/.test(t); });
    return {
      nBar: bars.length, pie: pie, years: years,
      /* 只认刻度色 (#3a4252) 的数字：年份标签也是数字，但颜色不同 */
      ticks: [].filter.call(svg.querySelectorAll('text'), function(t){
        return (t.getAttribute('fill') || '').toLowerCase() === '#3a4252' && /^\\d+$/.test(t.textContent);
      }).map(function(t){ return t.textContent; }),
      hasPlay: !!svg.querySelector('[data-tl="play"]'),
      hasTrack: !!svg.querySelector('[data-tl="track"]'),
      hasNext: !!svg.querySelector('[data-tl="next"]'),
      dots: svg.querySelectorAll('[data-tl-idx]').length,
      firstTop: Math.min.apply(null, bars.map(function(b){ return b.y; }))
    };
  })()`);

  const g = await probe();
  check('几何数据取到', !!g, g ? g.nBar + ' 根柱' : 'null');
  check('30 根柱（10 组 × 3 系列）', g && g.nBar === 30, g ? g.nBar + ' 根' : '');
  check('饼图三块', g && g.pie === 3, g ? g.pie + ' 块' : '');
  check('时间轴：播放键 / 轨道 / 下一帧 / 7 个年份点',
    !!g && g.hasPlay && g.hasTrack && g.hasNext && g.dots === 7,
    g ? [g.hasPlay, g.hasTrack, g.hasNext, g.dots].join(',') : '');
  check('年份标签 2008…2020', g && g.years.length >= 7, g ? g.years.join(',') : '');

  const svgTxt = doc.querySelector('#tk-plot svg').outerHTML;
  check('图例含三个系列', ['>series1<', '>series2<', '>series3<'].every((t) => svgTxt.includes(t)));
  check('第一帧饼图标签 series3 493', svgTxt.includes('series3 493'),
    (svgTxt.match(/series3 \d+/) || [])[0]);

  /* 点两次「下一帧」→ 2012，饼图合计应变 370/468/515 */
  const nextBtn = await win.eval(`document.querySelector('[data-tl="next"]') ? 1 : 0`);
  check('「下一帧」按钮存在', nextBtn === 1);
  /* 每点一次都会整张重画，所以第二次要重新取节点 */
  await win.eval(`(function(){
    for (var k = 0; k < 2; k++) {
      var t = document.querySelector('[data-tl="next"]');
      if (t) t.dispatchEvent(new MouseEvent('mousedown', {bubbles:true}));
    }
  })()`);
  await sleep(300);
  const svg2 = doc.querySelector('#tk-plot svg').outerHTML;
  check('两次下一帧后到 2012（series1 370 / series2 468 / series3 515）',
    svg2.includes('series1 370') && svg2.includes('series2 468') && svg2.includes('series3 515'),
    (svg2.match(/series\d \d+/g) || []).join(' / '));

  /* 纵轴固定：换帧后最大刻度仍是同一个数 */
  const g2 = await probe();
  const top1 = g ? Math.max.apply(null, g.ticks.map(Number)) : 0;
  const top2 = g2 ? Math.max.apply(null, g2.ticks.map(Number)) : 0;
  check('纵轴全程固定（换帧刻度不变）', top1 === top2 && top1 > 0, top1 + ' vs ' + top2);

  const bodyText = doc.body.textContent || '';
  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText.includes(s)));
  check('图形设置五组',
    ['文本样式', '标题设置', '图形设置', '图形颜色', '图形大小'].every((s) => bodyText.includes(s)));
  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  check('状态栏写明纵轴固定', /纵轴固定/.test(bodyText),
    (bodyText.match(/7 个年份[^；]*/) || [])[0]);
  check('颜色槽 3 个系列', doc.querySelectorAll('[data-scol]').length === 3,
    doc.querySelectorAll('[data-scol]').length + ' 个');
  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const passed = out.filter(Boolean).length;
  console.log(`\n${passed}/${out.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(passed === out.length ? 0 : 1);
})();
