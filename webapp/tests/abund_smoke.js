/* 丰度排序散点图工具卡冒烟：图库有卡 → 点开挂载 → 示例出图 → 五分组与四格式。
 *
 * 运行：node webapp/tests/abund_smoke.js http://127.0.0.1:8020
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
  const bodyText = () => doc.body.textContent || '';

  const meta = await win.eval(`fetch('/api/charts/catalog').then((r) => r.json())`);
  const charts = (meta && (meta.charts || meta.catalog || meta.items)) || [];
  const card = charts.find ? charts.find((c) => c.id === 'abund_rank') : null;
  check('目录含 abund_rank 卡', !!card);
  check('工具卡 tool=abund', !!card && card.tool === 'abund', card && card.tool);
  check('归入基础分析', !!card && card.cat === 'basic', card && card.cat);

  await win.eval(`location.hash = '#/figure/abund_rank'`);
  await sleep(300);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 4000);
  check('工具页挂载并出图', mounted);

  const svg = doc.querySelector('#tk-plot svg');
  const txt = svg ? svg.outerHTML : '';
  const cnt = (tag) => (svg ? svg.querySelectorAll(tag).length : 0);
  check('2319 个散点全画出来', cnt('circle') === 2319, cnt('circle') + ' 个');
  check('Y 轴每个数量级一个刻度 10^1~10^10', (txt.match(/>10</g) || []).length >= 10,
    (txt.match(/>10</g) || []).length + ' 个');
  check('X 轴排名刻度含 1000', txt.includes('>1000</text>'));
  check('轴标题 Rank / Abundance', txt.includes('>Rank</text>') && txt.includes('>Abundance</text>'));
  check('默认高亮三个基因', ['Gene30', 'Gene65', 'Gene102'].every((s) => txt.includes('>' + s + '</text>')));
  check('高亮色命中（红点）', txt.includes('#e11d2e'));
  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText().includes(s)));
  check('五个分组齐全', ['文本样式', '标题设置', '图形设置', '图形颜色', '图形大小']
    .every((s) => bodyText().includes(s)));
  check('显著性输入框存在', !!doc.querySelector('[data-bind="style.hi"]'));
  check('散点大小滑杆存在', !!doc.querySelector('[data-bind="style.ptSize"]'));
  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  const chips = (doc.querySelector('#tk-chips') || {}).textContent || '';
  check('状态条报项目数与高亮数', chips.includes('2319') && chips.includes('3'), chips.trim());
  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const passed = out.filter(Boolean).length;
  console.log(`\n${passed}/${out.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(passed === out.length ? 0 : 1);
})();
