/* 基础瀑布图 冒烟：图库有卡 → 挂载出图 → 柱色/合计/连接线/网格 → 设置联动。
 *
 * 运行：node webapp/tests/wfall_smoke.js http://127.0.0.1:80xx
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
  const card = charts.find ? charts.find((c) => c.id === 'waterfall_basic') : null;
  check('目录含 waterfall_basic 卡', !!card);
  check('工具卡 tool=wfall', !!card && card.tool === 'wfall', card && card.tool);
  check('归入基础分析', !!card && card.cat === 'basic', card && card.cat);

  await win.eval(`location.hash = '#/figure/waterfall_basic'`);
  await sleep(350);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 8000);
  check('工具页挂载并出图', mounted);

  const svg = () => doc.querySelector('#tk-plot svg');
  const txt = () => (svg() ? svg().outerHTML : '');
  const rects = () => Array.from(doc.querySelectorAll('#tk-plot svg rect'));
  const lines = () => Array.from(doc.querySelectorAll('#tk-plot svg line'));
  const texts = () => Array.from(doc.querySelectorAll('#tk-plot svg text'));
  const strokeOf = (el) => {
    let n = el;
    while (n && n.getAttribute) {
      const v = n.getAttribute('stroke');
      if (v) return v.toLowerCase();
      n = n.parentNode;
    }
    return '';
  };
  const byStroke = (hex) => lines().filter((l) => strokeOf(l) === hex);
  const countFill = (hex) => rects().filter((r) => (r.getAttribute('fill') || '').toLowerCase() === hex).length;

  /* 12 步 + 1 合计柱：升 7 根紫、降 5 根蓝、合计 1 根灰 */
  check('上升柱 7 根（#544fc5）', countFill('#544fc5') === 7, countFill('#544fc5') + ' 根');
  check('下降柱 5 根（#2caffe）', countFill('#2caffe') === 5, countFill('#2caffe') + ' 根');
  check('合计柱 1 根（#8c8c8c）', countFill('#8c8c8c') === 1, countFill('#8c8c8c') + ' 根');

  /* 网格：横 15 条（0~1400 每 100）+ 竖 14 条（13 个类目的分界） */
  const grid = byStroke('#f0f0f0');
  const hGrid = grid.filter((l) => l.getAttribute('y1') === l.getAttribute('y2'));
  const vGrid = grid.filter((l) => l.getAttribute('x1') === l.getAttribute('x2'));
  check('横向网格 15 条', hGrid.length === 15, hGrid.length + ' 条');
  check('竖向网格 14 条', vGrid.length === 14, vGrid.length + ' 条');
  check('X 轴线 1 条（#d8e0f0）', byStroke('#d8e0f0').length === 1, byStroke('#d8e0f0').length + ' 条');
  check('没有 Y 轴线（#d8e0f0 只有 1 条且水平）',
    byStroke('#d8e0f0').every((l) => l.getAttribute('y1') === l.getAttribute('y2')));

  /* 连接线：13 根柱之间 12 段，都是虚线 */
  const link = byStroke('#e0e0e0');
  check('连接线 12 段', link.length === 12, link.length + ' 段');
  const dashOf = (el) => {
    let n = el;
    while (n && n.getAttribute) {
      const v = n.getAttribute('stroke-dasharray');
      if (v) return v;
      n = n.parentNode;
    }
    return '';
  };
  check('连接线是虚线', link.every((l) => dashOf(l) === '3 3'));

  /* 轴：0~1400 步长 100 */
  const digits = texts().filter((t) => t.getAttribute('text-anchor') === 'end');
  check('Y 轴 15 个刻度（0~1400）', digits.length === 15, digits.length + ' 个');
  check('Y 轴顶刻度 1400', texts().some((t) => t.textContent === '1400'));
  check('类目名 1~12 齐全',
    Array.from({ length: 12 }, (__, i) => String(i + 1)).every((k) => texts().some((t) => t.textContent === k)));
  check('合计柱名 Total', texts().some((t) => t.textContent === 'Total'));
  check('轴标题 month / Number',
    texts().some((t) => t.textContent === 'month') && texts().some((t) => t.textContent === 'Number'));
  check('标题 waterfall', texts().some((t) => t.textContent === 'waterfall' && t.getAttribute('font-weight') === '700'));

  /* 数值标签：12 步 + 合计 1070，合计用空格分位 */
  check('合计标签写成 1 070（空格分位）', texts().some((t) => t.textContent === '1 070'));
  check('下降标签带负号', texts().some((t) => t.textContent === '-150'));
  check('无 NaN / undefined', !/NaN|undefined/.test(txt()));

  check('五组设置齐全',
    ['图表设置', '标题设置', '坐标轴设置', '标签设置', '图形颜色'].every((s) => bodyText().includes(s)));
  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText().includes(s)));
  check('导出四格式按钮', ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  const chips = (doc.querySelector('#tk-chips') || {}).textContent || '';
  check('状态条报步数与合计', chips.includes('12') && chips.includes('1070'), chips.trim());
  const status = (doc.querySelector('#tk-status') || {}).textContent || '';
  check('状态行报轴范围', status.includes('0–1400'), status.slice(0, 80));

  /* 关合计柱 */
  const tot = doc.querySelector('[data-bind="style.totalOn"]');
  if (tot) {
    tot.checked = false;
    tot.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(260);
    check('关合计柱后灰柱消失', countFill('#8c8c8c') === 0, countFill('#8c8c8c') + ' 根');
    check('关合计柱后连接线 11 段', byStroke('#e0e0e0').length === 11, byStroke('#e0e0e0').length + ' 段');
    tot.checked = true;
    tot.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(220);
    check('开回合计柱恢复 1 根', countFill('#8c8c8c') === 1, countFill('#8c8c8c') + ' 根');
  } else {
    check('关合计柱后灰柱消失', false, '找不到 style.totalOn 控件');
  }

  /* 关连接线 */
  const lk = doc.querySelector('[data-bind="style.linkOn"]');
  if (lk) {
    lk.checked = false;
    lk.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(240);
    check('关连接线后虚线 0 段', byStroke('#e0e0e0').length === 0, byStroke('#e0e0e0').length + ' 段');
    lk.checked = true;
    lk.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(200);
  } else {
    check('关连接线后虚线 0 段', false, '找不到 style.linkOn 控件');
  }

  /* 改上升色 */
  const c1 = doc.querySelector('[data-bind="style.upColor"]');
  if (c1) {
    c1.value = '#123456';
    c1.dispatchEvent(new win.Event('input', { bubbles: true }));
    await sleep(230);
    check('改上升色立即重画（7 根）', countFill('#123456') === 7, countFill('#123456') + ' 根');
    c1.value = '#544fc5';
    c1.dispatchEvent(new win.Event('input', { bubbles: true }));
    await sleep(180);
  } else {
    check('改上升色立即重画（7 根）', false, '找不到 style.upColor 控件');
  }

  /* 手填 Y 上限 */
  const yMax = doc.querySelector('[data-bind="style.yMax"]');
  if (yMax) {
    yMax.value = '2000';
    yMax.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(240);
    check('手填 Y 上限 2000 后轴生效', texts().some((t) => t.textContent === '2000'));
    yMax.value = '';
    yMax.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(200);
  } else {
    check('手填 Y 上限 2000 后轴生效', false, '找不到 style.yMax 控件');
  }

  /* 关网格 */
  const gridOn = doc.querySelector('[data-bind="style.gridOn"]');
  if (gridOn) {
    gridOn.checked = false;
    gridOn.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(220);
    check('关网格后网格线消失', byStroke('#f0f0f0').length === 0, byStroke('#f0f0f0').length + ' 条');
    gridOn.checked = true;
    gridOn.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(180);
  } else {
    check('关网格后网格线消失', false, '找不到 style.gridOn 控件');
  }

  check('控制台无报错', errors.length === 0, errors.slice(0, 2).join(' | '));

  const bad = out.filter((x) => !x).length;
  console.log('\n' + (out.length - bad) + '/' + out.length + ' 通过');
  win.close();
  process.exit(bad ? 1 : 0);
})();
