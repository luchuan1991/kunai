/* 误差柱状图 冒烟：图库有卡 → 挂载出图 → 柱/误差棒/轴/网格 → 口径切换 → 设置联动。
 *
 * 运行：node webapp/tests/barerr_smoke.js http://127.0.0.1:80xx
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
  const card = charts.find ? charts.find((c) => c.id === 'error_bar') : null;
  check('目录含 error_bar 卡', !!card);
  check('工具卡 tool=barerr', !!card && card.tool === 'barerr', card && card.tool);
  check('归入基础分析', !!card && card.cat === 'basic', card && card.cat);

  await win.eval(`location.hash = '#/figure/error_bar'`);
  await sleep(350);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 8000);
  check('工具页挂载并出图', mounted);

  const svg = () => doc.querySelector('#tk-plot svg');
  const txt = () => (svg() ? svg().outerHTML : '');
  const rects = () => Array.from(doc.querySelectorAll('#tk-plot svg rect'));
  const lines = () => Array.from(doc.querySelectorAll('#tk-plot svg line'));
  const texts = () => Array.from(doc.querySelectorAll('#tk-plot svg text'));
  /* stroke 常写在分组 <g> 上（网格 / 误差棒 / 轴线各一组），要往上找继承值 */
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
  const vStems = () => byStroke('#7cc0f6').filter((l) => l.getAttribute('x1') === l.getAttribute('x2'));
  const hCaps = () => byStroke('#7cc0f6').filter((l) => l.getAttribute('y1') === l.getAttribute('y2'));
  const stemLen = () => Math.max.apply(null, vStems().map((l) => Math.abs(+l.getAttribute('y2') - +l.getAttribute('y1'))));

  /* 6 根柱 + 6 根误差棒（+12 个端帽） */
  check('柱 6 根（#add8fa）', countFill('#add8fa') === 6, countFill('#add8fa') + ' 根');
  check('误差棒竖线 6 根（#7cc0f6）', vStems().length === 6, vStems().length + ' 根');
  check('端帽 12 条', hCaps().length === 12, hCaps().length + ' 条');
  check('网格 6 条横线（#e3e8f2）', byStroke('#e3e8f2').length === 6, byStroke('#e3e8f2').length + ' 条');
  check('轴线只有 2 条（#b9bac0）', byStroke('#b9bac0').length === 2, byStroke('#b9bac0').length + ' 条');
  check('没有竖网格', byStroke('#e3e8f2').every((l) => l.getAttribute('y1') === l.getAttribute('y2')));

  /* 轴：0~5 步长 1 */
  const digits = texts().filter((t) => /^-?\d+(\.\d+)?$/.test(t.textContent));
  check('Y 轴 6 个刻度（0~5）', digits.length === 6, digits.map((t) => t.textContent).join(','));
  check('Y 轴顶刻度 5', texts().some((t) => t.textContent === '5'));
  check('X 组名 meta1~meta6 齐全',
    ['meta1', 'meta2', 'meta3', 'meta4', 'meta5', 'meta6'].every((k) => texts().some((t) => t.textContent === k)));
  check('轴标题 组 / 值', texts().some((t) => t.textContent === '组') && texts().some((t) => t.textContent === '值'));
  check('无 NaN / undefined', !/NaN|undefined/.test(txt()));

  check('四组设置齐全', ['图表设置', '标题设置', '坐标轴设置', '图形大小'].every((s) => bodyText().includes(s)));
  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText().includes(s)));
  check('导出四格式按钮', ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  const chips = (doc.querySelector('#tk-chips') || {}).textContent || '';
  check('状态条报组数与重复次数', chips.includes('6') && chips.includes('3 次重复'), chips.trim());
  const status = (doc.querySelector('#tk-status') || {}).textContent || '';
  check('状态行报 Y 轴与误差口径', status.includes('0–5') && status.includes('标准差'), status.slice(0, 90));

  const sdLen = stemLen();
  check('SD 口径下最高棒跨约 3 个刻度间距', sdLen > 100, sdLen.toFixed(1) + 'px');

  /* 切 SEM：棒应明显变短 */
  const sel = doc.querySelector('[data-bind="style.err"]');
  if (sel) {
    sel.value = 'se';
    sel.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(260);
    const seLen = stemLen();
    check('切 SEM 后误差棒变短', seLen < sdLen * 0.7, sdLen.toFixed(1) + ' → ' + seLen.toFixed(1));
    check('SEM 仍是 6 根竖线', vStems().length === 6, vStems().length + ' 根');

    sel.value = 'range';
    sel.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(260);
    const stems = vStems();
    const above = stems.filter((l) => +l.getAttribute('y1') < +l.getAttribute('y2'));
    check('切全距仍是 6 根竖线', stems.length === 6, stems.length + ' 根');
    check('全距口径上下不对称（上下端不同源）', above.length === 6);

    sel.value = 'none';
    sel.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(260);
    check('切不画后误差棒 0 条', byStroke('#7cc0f6').length === 0, byStroke('#7cc0f6').length + ' 条');
    sel.value = 'sd';
    sel.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(240);
    check('回到 SD 恢复 6 根竖线', vStems().length === 6, vStems().length + ' 根');
  } else {
    check('切 SEM 后误差棒变短', false, '找不到 style.err 控件');
  }

  /* 关端帽 */
  const cap = doc.querySelector('[data-bind="style.capOn"]');
  if (cap) {
    cap.checked = false;
    cap.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(240);
    check('关端帽后横线 0 条', hCaps().length === 0, hCaps().length + ' 条');
    check('竖线不受影响', vStems().length === 6, vStems().length + ' 根');
    cap.checked = true;
    cap.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(200);
    check('开回端帽恢复 12 条', hCaps().length === 12, hCaps().length + ' 条');
  } else {
    check('关端帽后横线 0 条', false, '找不到 style.capOn 控件');
  }

  /* 改柱色 */
  const c1 = doc.querySelector('[data-bind="style.barColor"]');
  if (c1) {
    c1.value = '#123456';
    c1.dispatchEvent(new win.Event('input', { bubbles: true }));
    await sleep(230);
    check('改柱色立即重画（6 根）', countFill('#123456') === 6, countFill('#123456') + ' 根');
    c1.value = '#add8fa';
    c1.dispatchEvent(new win.Event('input', { bubbles: true }));
    await sleep(180);
  } else {
    check('改柱色立即重画（6 根）', false, '找不到 style.barColor 控件');
  }

  /* 手填 Y 上限 */
  const yMax = doc.querySelector('[data-bind="style.yMax"]');
  if (yMax) {
    yMax.value = '8';
    yMax.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(230);
    check('手填 Y 上限 8 后轴生效', texts().some((t) => t.textContent === '8'));
    yMax.value = '';
    yMax.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(180);
  } else {
    check('手填 Y 上限 8 后轴生效', false, '找不到 style.yMax 控件');
  }

  /* 关网格 */
  const grid = doc.querySelector('[data-bind="style.gridOn"]');
  if (grid) {
    grid.checked = false;
    grid.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(220);
    check('关网格后横线消失', byStroke('#e3e8f2').length === 0, byStroke('#e3e8f2').length + ' 条');
    grid.checked = true;
    grid.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(180);
  } else {
    check('关网格后横线消失', false, '找不到 style.gridOn 控件');
  }

  check('控制台无报错', errors.length === 0, errors.slice(0, 2).join(' | '));

  const bad = out.filter((x) => !x).length;
  console.log('\n' + (out.length - bad) + '/' + out.length + ' 通过');
  win.close();
  process.exit(bad ? 1 : 0);
})();
