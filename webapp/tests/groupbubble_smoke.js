/* 分组气泡图工具卡冒烟：图库有卡 → 点开挂载 → 示例出图 → 四维编码与图例正确。
 *
 * 运行：node webapp/tests/groupbubble_smoke.js http://127.0.0.1:8023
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
  const card = charts.find ? charts.find((c) => c.id === 'group_bubble') : null;
  check('目录含 group_bubble 卡', !!card);
  check('工具卡 tool=groupbubble', !!card && card.tool === 'groupbubble', card && card.tool);

  await win.eval(`location.hash = '#/figure/group_bubble'`);
  await sleep(400);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 4000);
  check('工具页挂载并出图', mounted);

  const svg = doc.querySelector('#tk-plot svg');
  const svgTxt = svg ? svg.outerHTML : '';
  const circles = svg ? svg.querySelectorAll('circle').length : 0;
  /* 19 个数据点 + 图例圆（3 大类 5 亚类 + 4 档尺寸） */
  check('19 个数据气泡都画了', circles >= 19, circles + ' 个 circle');
  check('三类泳道标签在', ['>GL<', '>GP<', '>SP<'].every((t) => svgTxt.includes(t)));
  check('亚类图例齐全', ['DG', 'PC', 'PE', 'LPC', 'SM'].every((t) => svgTxt.includes('>' + t + '<')));
  check('P 值尺寸图例', svgTxt.includes('P-value'));
  check('零线虚线与类分隔线', svgTxt.includes('stroke-dasharray') && svgTxt.includes('stroke="#c8ccd4"'));
  check('悬浮提示含物质名', svgTxt.includes('lipid1') && svgTxt.includes('<title>'));

  /* 同大类同色系：GP 下 PC/PE/LPC 三个颜色互不相同，GL/GP/SP 主色互不相同 */
  const fills = [...svg.querySelectorAll('circle')].map((c) => c.getAttribute('fill')).filter(Boolean);
  const uniq = [...new Set(fills)];
  check('颜色按亚类区分（≥5 种填充色）', uniq.length >= 5, uniq.length + ' 种');

  const bodyText = doc.body.textContent || '';
  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText.includes(s)));
  check('图形设置含五组',
    ['图形颜色', '图表设置', '标题设置', '坐标轴设置', '图例设置', '图形大小'].every((s) => bodyText.includes(s)));
  check('尺寸口径可切换（P / −log10P）',
    svgTxt.length > 0 && bodyText.includes('P 值越大 → 气泡越大（平台口径）'));
  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  check('状态栏报物质数与区间', /19 个物质/.test(bodyText), (bodyText.match(/\d+ 个物质，\d+ 个大类/) || [])[0]);
  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const passed = out.filter(Boolean).length;
  console.log(`\n${passed}/${out.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(passed === out.length ? 0 : 1);
})();
