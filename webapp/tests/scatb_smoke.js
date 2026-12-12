/* 基础散点图工具卡冒烟：图库有卡 → 点开挂载 → 示例出图 → 五分组与四格式。
 *
 * 运行：node webapp/tests/scatb_smoke.js http://127.0.0.1:8023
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
  const card = charts.find ? charts.find((c) => c.id === 'scatter_basic') : null;
  check('目录含 scatter_basic 卡', !!card);
  check('工具卡 tool=scatb', !!card && card.tool === 'scatb', card && card.tool);
  check('归入基础分析', !!card && card.cat === 'basic', card && card.cat);

  await win.eval(`location.hash = '#/figure/scatter_basic'`);
  await sleep(300);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 4000);
  check('工具页挂载并出图', mounted);

  const svg = doc.querySelector('#tk-plot svg');
  const txt = svg ? svg.outerHTML : '';
  const cnt = (tag) => (svg ? svg.querySelectorAll(tag).length : 0);
  check('22 个散点', cnt('circle') === 22, cnt('circle') + ' 个');
  check('散点色 #ff3366', txt.includes('#ff3366'));
  check('左轴箭头（path 三角）', txt.includes('<path d="M') && txt.includes(' Z"'));
  check('网格线存在', cnt('line') >= 15, cnt('line') + ' 条 line');
  check('Y 刻度 2~10', ['>2</text>', '>5</text>', '>10</text>'].every((s) => txt.includes(s)));
  check('X 刻度 0~15 步 3', ['>0</text>', '>3</text>', '>9</text>', '>15</text>'].every((s) => txt.includes(s)));
  check('轴标题 X Lable / value', txt.includes('>X Lable</text>') && txt.includes('>value</text>'));
  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText().includes(s)));
  check('五个分组齐全', ['文本样式', '标题设置', '图形设置', '图形颜色', '图形大小']
    .every((s) => bodyText().includes(s)));
  check('随机变色按钮存在', !!doc.querySelector('#sb-rand'));
  check('散点大小滑杆存在', !!doc.querySelector('[data-bind="style.ptSize"]'));
  check('轴范围模式可选', !!doc.querySelector('[data-bind="style.axMode"]'));
  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  const chips = (doc.querySelector('#tk-chips') || {}).textContent || '';
  check('状态条报 n 与 r', chips.includes('22') && chips.includes('r'), chips.trim());
  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const passed = out.filter(Boolean).length;
  console.log(`\n${passed}/${out.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(passed === out.length ? 0 : 1);
})();
