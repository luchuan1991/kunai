/* 分组棒棒糖图·排序冒烟：图库有卡 → 点开挂载 → 示例出图 → 棒棒/点/图例结构 + 五分组。
 *
 * 运行：node webapp/tests/lolgrp_smoke.js http://127.0.0.1:8031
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
  const card = charts.find ? charts.find((c) => c.id === 'lollipop_sorted') : null;
  check('目录含 lollipop_sorted 卡', !!card);
  check('工具卡 tool=lolgrp', !!card && card.tool === 'lolgrp', card && card.tool);
  check('归入基础分析', !!card && card.cat === 'basic', card && card.cat);

  await win.eval(`location.hash = '#/figure/lollipop_sorted'`);
  await sleep(300);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 4000);
  check('工具页挂载并出图', mounted);

  const svg = doc.querySelector('#tk-plot svg');
  const txt = svg ? svg.outerHTML : '';
  const cnt = (tag) => (svg ? svg.querySelectorAll(tag).length : 0);
  check('20 个数据点 + 3 个图例点', cnt('circle') === 23, cnt('circle') + ' 个');
  /* 19 根棒棒（I 的值正好是 0，只留点不画棒）+ 0 线不算 */
  const stems = (svg ? Array.from(svg.querySelectorAll('line')) : [])
    .filter((l) => l.getAttribute('stroke') === '#FF0000' || l.getAttribute('stroke') === '#008000'
      || l.getAttribute('stroke') === '#0000FF');
  check('19 根棒棒（零值不画）', stems.length === 19, stems.length + ' 根');
  check('三组色都在', ['#FF0000', '#008000', '#0000FF'].every((c) => txt.includes(c)));
  check('Y 刻度 25/20/…/-10',
    ['>25</text>', '>20</text>', '>15</text>', '>10</text>', '>5</text>', '>0</text>', '>-5</text>', '>-10</text>']
      .every((s) => txt.includes(s)));
  check('X 按数值升序 E→A', txt.includes('>E</text>') && txt.includes('>A</text>')
    && txt.indexOf('>E</text>') < txt.indexOf('>A</text>'));
  check('Y 轴标题 Population', txt.includes('>Population</text>'));
  check('面板四边全框', (txt.match(/fill="none" stroke="#2b2b2b"/g) || []).length === 1);
  check('图例三个组名', ['>type1</text>', '>type2</text>', '>type3</text>'].every((s) => txt.includes(s)));
  check('无 NaN / undefined', !/NaN|undefined/.test(txt));
  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText().includes(s)));
  check('五个分组齐全', ['文本样式', '标题设置', '图形设置', '图形颜色', '图形大小']
    .every((s) => bodyText().includes(s)));
  check('逐组配色色块（3 个）', doc.querySelectorAll('[data-g]').length === 3,
    doc.querySelectorAll('[data-g]').length + ' 个');
  check('恢复默认配色按钮', !!doc.querySelector('#lg-reset'));
  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  const chips = (doc.querySelector('#tk-chips') || {}).textContent || '';
  check('状态条报条目数与范围', chips.includes('条目 20') && chips.includes('范围 -9~20'), chips.trim());
  const status = (doc.querySelector('#tk-status') || {}).textContent || '';
  check('状态行报排序首末', status.includes('E -9') && status.includes('A 20'), status.trim().slice(0, 80));
  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const passed = out.filter(Boolean).length;
  console.log(`\n${passed}/${out.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(passed === out.length ? 0 : 1);
})();
