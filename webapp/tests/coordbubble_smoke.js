/* 坐标气泡图工具卡冒烟：四页签 → 示例出图 → 标签避让 → 换列映射真的换轴。
 *
 * 运行：node webapp/tests/coordbubble_smoke.js http://127.0.0.1:8022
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
  const card = charts.find ? charts.find((c) => c.id === 'coord_bubble') : null;
  check('目录含 coord_bubble 卡', !!card);
  check('工具卡 tool=coordbubble', !!card && card.tool === 'coordbubble', card && card.tool);

  await win.eval(`location.hash = '#/figure/coord_bubble'`);
  await sleep(400);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 5000);
  check('工具页挂载并出图', mounted);

  const svg = doc.querySelector('#tk-plot svg');
  const svgTxt = svg ? svg.outerHTML : '';
  const circles = svg ? svg.querySelectorAll('circle').length : 0;
  /* 13 个气泡 + 3 个图例圆 */
  check('13 个气泡 + 3 个图例圆', circles === 16, circles + ' 个 circle');
  check('标签写成「名称(大小)」', svgTxt.includes('United States(152)') && svgTxt.includes('China(20)'));
  check('轴刻度带千分位', /50,000/.test(svgTxt) && /10,000/.test(svgTxt));
  check('轴标题取自列名', svgTxt.includes('总收入(亿元)') && svgTxt.includes('总支出(亿元)'));
  check('图例含三区域', ['America', 'Asia', 'Europe'].every((t) => svgTxt.includes('>' + t + '<')));
  check('气泡带悬浮提示', /<title>United States/.test(svgTxt));

  /* 标签避让：统计标签文本与"非自身气泡"的相交数，应该为 0（四方向都占满时才允许重叠） */
  const clash = await win.eval(`(function(){
    var svg=document.querySelector('#tk-plot svg');
    var cs=[].map.call(svg.querySelectorAll('circle'),function(c){
      return {cx:+c.getAttribute('cx'),cy:+c.getAttribute('cy'),r:+c.getAttribute('r'),
              legend:!/value|<title>/.test(c.innerHTML)};
    }).filter(function(o){return !o.legend || o.r>8;});
    cs=cs.filter(function(o){return o.r>8;});
    var tx=[].map.call(svg.querySelectorAll('text'),function(t){
      return {x:+t.getAttribute('x'), y:+t.getAttribute('y'), s:t.textContent, a:t.getAttribute('text-anchor')};
    }).filter(function(t){return /\\(\\d+\\)/.test(t.s);});
    var bad=0;
    tx.forEach(function(t){
      var w=t.s.length*9*0.55, h=9;
      var x0 = t.a==='middle'? t.x-w/2 : (t.a==='end'? t.x-w : t.x);
      var box={x0:x0,y0:t.y-h,x1:x0+w,y1:t.y+2};
      cs.forEach(function(o){
        var b={x0:o.cx-o.r,y0:o.cy-o.r,x1:o.cx+o.r,y1:o.cy+o.r};
        if(box.x0<b.x1 && box.x1>b.x0 && box.y0<b.y1 && box.y1>b.y0) bad++;
      });
    });
    return {labels: tx.length, bad: bad};
  })()`);
  check('13 个标签都画了', clash && clash.labels === 13, clash ? clash.labels + ' 个' : 'null');
  check('标签没有压在别的气泡上', clash && clash.bad === 0, clash ? clash.bad + ' 处压盖' : '');

  const bodyText = doc.body.textContent || '';
  check('四页签齐全（参数选择在最前）',
    ['参数选择', '上传数据', '图形设置', '说明'].every((s) => bodyText.includes(s)));
  const tabs = [...doc.querySelectorAll('.tk-tab')].map((b) => b.textContent.trim());
  check('页签顺序对', tabs[0] === '参数选择', tabs.join(' / '));
  check('图形设置六分组',
    ['标题设置', '坐标轴设置', '标签设置', '图例设置', '图形颜色', '图形大小']
      .every((s) => bodyText.includes(s)));
  check('五个角色下拉都在', doc.querySelectorAll('[data-role]').length === 5,
    doc.querySelectorAll('[data-role]').length + ' 个');
  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  check('状态栏报气泡数与分组', /13 个气泡/.test(bodyText) && /3 个分组/.test(bodyText),
    (bodyText.match(/\d+ 个气泡；X = [^；]+/) || [])[0]);

  /* 换映射：分组改「无」→ 图例消失、只剩单色 */
  await win.eval(`(function(){var s=document.querySelector('#cb-role-group');s.value='-1';`
    + `s.dispatchEvent(new Event('change',{bubbles:true}));})()`);
  await sleep(300);
  const svg2 = doc.querySelector('#tk-plot svg');
  const colors2 = await win.eval(`(function(){
    var cs=[].map.call(document.querySelectorAll('#tk-plot svg circle'),function(c){return c.getAttribute('fill');});
    return Array.from(new Set(cs)).length;
  })()`);
  check('分组选「无」后只剩单色', colors2 === 1, colors2 + ' 种填充色');
  check('分组选「无」后图例消失', !svg2.outerHTML.includes('>America<'));

  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const passed = out.filter(Boolean).length;
  console.log(`\n${passed}/${out.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(passed === out.length ? 0 : 1);
})();
