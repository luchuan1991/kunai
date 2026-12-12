/* 圆形树图工具卡冒烟：图库有卡 → 出图 → 4 组 41 叶 → 叶不越界/不重叠 → 标签与配色分层。
 *
 * 运行：node webapp/tests/circletree_smoke.js http://127.0.0.1:8022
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
  const card = charts.find ? charts.find((c) => c.id === 'circle_tree') : null;
  check('目录含 circle_tree 卡', !!card);
  check('工具卡 tool=circletree', !!card && card.tool === 'circletree', card && card.tool);

  await win.eval(`location.hash = '#/figure/circle_tree'`);
  await sleep(400);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 5000);
  check('工具页挂载并出图', mounted);

  const geo = await win.eval(`(function(){
    var svg = document.querySelector('#tk-plot svg');
    if (!svg) return null;
    var cs = [].map.call(svg.querySelectorAll('circle'), function(c){
      return {cx:+c.getAttribute('cx'), cy:+c.getAttribute('cy'), r:+c.getAttribute('r'),
              fill:c.getAttribute('fill'), stroke:c.getAttribute('stroke')};
    });
    /* 叶圆带描边，父圆与图例点不带 */
    var leaves = cs.filter(function(o){ return !!o.stroke; });
    var parents = cs.filter(function(o){ return !o.stroke && o.r > 20; });
    var leak = 0, overlap = 0;
    leaves.forEach(function(l){
      var p = parents.filter(function(pa){
        return Math.hypot(pa.cx-l.cx, pa.cy-l.cy) + l.r <= pa.r + 0.6;
      })[0];
      if (!p) leak++;
    });
    for (var i=0;i<leaves.length;i++) for (var j=i+1;j<leaves.length;j++){
      var a=leaves[i], b=leaves[j];
      if (Math.hypot(a.cx-b.cx, a.cy-b.cy) < a.r + b.r - 0.6) overlap++;
    }
    var colors = Array.from(new Set(leaves.map(function(o){return o.fill;})));
    return {leaves: leaves.length, parents: parents.length, leak: leak, overlap: overlap,
            colors: colors.length};
  })()`);
  check('几何数据取到', !!geo, geo ? geo.leaves + ' 叶 / ' + geo.parents + ' 父' : 'null');
  check('41 个叶圆都在', geo && geo.leaves === 41, geo ? geo.leaves + ' 个' : '');
  check('4 个分组父圆', geo && geo.parents === 4, geo ? geo.parents + ' 个' : '');
  check('叶圆全部落在某个父圆内', geo && geo.leak === 0, geo ? geo.leak + ' 个漏在外' : '');
  check('叶圆之间不重叠', geo && geo.overlap === 0, geo ? geo.overlap + ' 对重叠' : '');
  check('四组四种叶色', geo && geo.colors === 4, geo ? geo.colors + ' 种' : '');

  const svgTxt = doc.querySelector('#tk-plot svg').outerHTML;
  check('叶标签在（A1 / B10 / D7）',
    svgTxt.includes('>A1<') && svgTxt.includes('>B10<') && svgTxt.includes('>D7<'));
  check('父圆提示带组合计', /<title>A：11 项，合计 8896<\/title>/.test(svgTxt),
    (svgTxt.match(/<title>A：[^<]*<\/title>/) || [])[0]);
  check('图例含四组名', ['>A<', '>B<', '>C<', '>D<'].every((t) => svgTxt.includes(t)));

  const bodyText = doc.body.textContent || '';
  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText.includes(s)));
  check('图形设置五分组',
    ['图表设置', '标题设置', '标签设置', '图例设置', '图形颜色'].every((s) => bodyText.includes(s)));
  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  check('状态栏报明细数与合计', /41 条明细，4 个分组/.test(bodyText) && /A=8896/.test(bodyText),
    (bodyText.match(/\d+ 条明细，\d+ 个分组/) || [])[0]);
  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const passed = out.filter(Boolean).length;
  console.log(`\n${passed}/${out.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(passed === out.length ? 0 : 1);
})();
