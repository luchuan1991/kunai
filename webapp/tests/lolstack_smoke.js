/* 分组棒棒糖图·阶梯冒烟：图库有卡 → 点开挂载 → 示例出图 → 阶梯结构/五分组。
 *
 * 运行：node webapp/tests/lolstack_smoke.js http://127.0.0.1:8029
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
  const card = charts.find ? charts.find((c) => c.id === 'lollipop_stack') : null;
  check('目录含 lollipop_stack 卡', !!card);
  check('工具卡 tool=lolstack', !!card && card.tool === 'lolstack', card && card.tool);
  check('归入基础分析', !!card && card.cat === 'basic', card && card.cat);

  await win.eval(`location.hash = '#/figure/lollipop_stack'`);
  await sleep(300);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 4000);
  check('工具页挂载并出图', mounted);

  const svg = doc.querySelector('#tk-plot svg');
  const txt = svg ? svg.outerHTML : '';
  const cnt = (tag) => (svg ? svg.querySelectorAll(tag).length : 0);
  check('20 个数据点 + 4 个图例点', cnt('circle') === 24, cnt('circle') + ' 个');
  check('20 段阶梯', (txt.match(/stroke-linecap="butt"/g) || []).length === 20,
    (txt.match(/stroke-linecap="butt"/g) || []).length + ' 段');
  check('四组色都在', ['#5793f3', '#d24a62', '#665bb9', '#000000'].every((c) => txt.includes(c)));
  check('Y 刻度 0/10/…/60',
    ['>0</text>', '>10</text>', '>20</text>', '>30</text>', '>40</text>', '>50</text>', '>60</text>']
      .every((s) => txt.includes(s)));
  check('X 类别 9/13/17/22/28',
    ['>9</text>', '>13</text>', '>17</text>', '>22</text>', '>28</text>'].every((s) => txt.includes(s)));
  check('轴标题 X轴 / Y轴', txt.includes('>X轴</text>') && txt.includes('>Y轴</text>'));
  check('图例四个组名', ['>AA</text>', '>BB</text>', '>CC</text>', '>DD</text>'].every((s) => txt.includes(s)));
  check('无 NaN / undefined', !/NaN|undefined/.test(txt));
  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText().includes(s)));
  check('五个分组齐全', ['文本样式', '标题设置', '图形设置', '图形颜色', '图形大小']
    .every((s) => bodyText().includes(s)));
  check('逐组配色色块（4 个）', doc.querySelectorAll('[data-g]').length === 4,
    doc.querySelectorAll('[data-g]').length + ' 个');
  check('恢复默认配色按钮', !!doc.querySelector('#ls-reset'));
  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  const chips = (doc.querySelector('#tk-chips') || {}).textContent || '';
  check('状态条报分组与阶梯次序', chips.includes('分组 4') && chips.includes('最大 60'), chips.trim());
  const status = (doc.querySelector('#tk-status') || {}).textContent || '';
  check('状态行报阶梯顺序', status.includes('AA → BB'), status.trim().slice(0, 60));
  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const passed = out.filter(Boolean).length;
  console.log(`\n${passed}/${out.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(passed === out.length ? 0 : 1);
})();
