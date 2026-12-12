/* 连线柱状图 冒烟：图库有卡 → 挂载出图 → 双色柱/折线/顶点/轴/图例 → 设置联动 → 导出。
 *
 * 运行：node webapp/tests/lbar_smoke.js http://127.0.0.1:8041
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
  const card = charts.find ? charts.find((c) => c.id === 'linked_bar') : null;
  check('目录含 linked_bar 卡', !!card);
  check('工具卡 tool=lbar', !!card && card.tool === 'lbar', card && card.tool);
  check('归入基础分析', !!card && card.cat === 'basic', card && card.cat);

  await win.eval(`location.hash = '#/figure/linked_bar'`);
  await sleep(300);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 6000);
  check('工具页挂载并出图', mounted);

  const svg = () => doc.querySelector('#tk-plot svg');
  const txt = () => (svg() ? svg().outerHTML : '');
  const rects = () => Array.from(doc.querySelectorAll('#tk-plot svg rect'));
  const circles = () => Array.from(doc.querySelectorAll('#tk-plot svg circle'));
  const texts = () => Array.from(doc.querySelectorAll('#tk-plot svg text'));
  const countFill = (hex) => rects().filter((r) => (r.getAttribute('fill') || '').toLowerCase() === hex).length;

  /* 20 根柱 × 2 段（主色 + 次色） */
  check('柱身主色段 20 根（#df4af4）', countFill('#df4af4') === 20, countFill('#df4af4') + ' 根');
  check('柱身次色段 20 根（#9b73eb）', countFill('#9b73eb') === 20, countFill('#9b73eb') + ' 根');
  const dotGrp = Array.from(doc.querySelectorAll('#tk-plot svg g'))
    .filter((g) => (g.getAttribute('fill') || '').toLowerCase() === '#e9c27e');
  check('顶点 20 颗', dotGrp.length === 1 && dotGrp[0].querySelectorAll('circle').length === 20,
    dotGrp.length ? dotGrp[0].querySelectorAll('circle').length + ' 颗' : '没有顶点组');
  check('折线是平滑曲线（有 C 命令）', /<path[^>]*d="M[^"]*C/.test(txt()));
  check('折线用青绿色（#01c4af）',
    Array.from(doc.querySelectorAll('#tk-plot svg path'))
      .some((p) => (p.getAttribute('stroke') || '').toLowerCase() === '#01c4af'));

  /* 轴：0~55 步长 5 → 12 个刻度 */
  check('Y 轴顶刻度 55', txt().includes('>55</text>'));
  check('Y 轴底刻度 0', txt().includes('>0</text>'));
  check('Y 轴 12 个刻度数字', texts().filter((t) => /^\d+$/.test(t.textContent)).length === 12,
    texts().filter((t) => /^\d+$/.test(t.textContent)).length + ' 个');
  check('X 类目 A~T 齐全',
    ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'I', 'J', 'K', 'L', 'M', 'N', 'O', 'P', 'Q', 'R', 'S', 'T']
      .every((k) => texts().some((t) => t.textContent === k)));

  /* 图例：Value1 圆点 + Value2 线+点 */
  check('图例写 Value1 / Value2',
    texts().some((t) => t.textContent === 'Value1') && texts().some((t) => t.textContent === 'Value2'));
  check('图例第一行是实心圆（主色）',
    circles().some((c) => (c.getAttribute('fill') || '').toLowerCase() === '#df4af4'));
  check('图例第二行有线段 + 金点',
    Array.from(doc.querySelectorAll('#tk-plot svg line'))
      .some((l) => (l.getAttribute('stroke') || '').toLowerCase() === '#01c4af'));

  check('无 NaN / undefined', !/NaN|undefined/.test(txt()));
  check('七组设置齐全', ['图表设置', '点的设置', '连线设置', '标题设置', '坐标轴设置', '图例设置', '图形颜色']
    .every((s) => bodyText().includes(s)));
  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText().includes(s)));
  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));

  const chips = (doc.querySelector('#tk-chips') || {}).textContent || '';
  check('状态条报柱数与两列范围',
    chips.includes('20') && chips.includes('Value1') && chips.includes('Value2'), chips.trim());
  const status = (doc.querySelector('#tk-status') || {}).textContent || '';
  check('状态行报 Y 轴范围', status.includes('0–55') && status.includes('步长 5'), status.trim().slice(0, 90));

  /* 关顶点：只剩图例里的 2 个圆 */
  const dot = doc.querySelector('[data-bind="style.dotOn"]');
  if (dot) {
    dot.checked = false;
    dot.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(250);
    check('关顶点后圆只剩图例 2 个', circles().length === 2, circles().length + ' 个');
    dot.checked = true;
    dot.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(200);
  } else {
    check('关顶点后圆只剩图例 2 个', false, '找不到 style.dotOn 控件');
  }

  /* 柱身不分段：次色段消失 */
  const inner = doc.querySelector('[data-bind="style.barInner"]');
  if (inner) {
    inner.value = 'none';
    inner.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(250);
    check('柱身不分段后次色段消失', countFill('#9b73eb') === 0, countFill('#9b73eb') + ' 根');
    inner.value = 'b';
    inner.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(200);
  } else {
    check('柱身不分段后次色段消失', false, '找不到 style.barInner 控件');
  }

  /* 线型切直线：path 里不该有 C */
  const lm = doc.querySelector('[data-bind="style.lineMode"]');
  if (lm) {
    lm.value = 'straight';
    lm.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(250);
    const pd = Array.from(doc.querySelectorAll('#tk-plot svg path'))
      .map((p) => p.getAttribute('d') || '').join(' ');
    check('切直线后折线没有 C 命令', pd.length > 0 && pd.indexOf('C') < 0);
    lm.value = 'smooth';
    lm.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(200);
  } else {
    check('切直线后折线没有 C 命令', false, '找不到 style.lineMode 控件');
  }

  /* 改柱主色 */
  const c1 = doc.querySelector('[data-bind="style.bar1"]');
  if (c1) {
    c1.value = '#123456';
    c1.dispatchEvent(new win.Event('input', { bubbles: true }));
    await sleep(220);
    check('改柱主色立即重画（20 根）', countFill('#123456') === 20, countFill('#123456') + ' 根');
    c1.value = '#df4af4';
    c1.dispatchEvent(new win.Event('input', { bubbles: true }));
    await sleep(180);
  } else {
    check('改柱主色立即重画（20 根）', false, '找不到 style.bar1 控件');
  }

  /* 手填 Y 上限 */
  const yMax = doc.querySelector('[data-bind="style.yMax"]');
  if (yMax) {
    yMax.value = '60';
    yMax.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(220);
    check('手填 Y 上限 60 后轴生效', txt().includes('>60</text>'));
    yMax.value = '';
    yMax.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(180);
  } else {
    check('手填 Y 上限 60 后轴生效', false, '找不到 style.yMax 控件');
  }

  /* 关图例 */
  const lg = doc.querySelector('[data-bind="style.legendOn"]');
  if (lg) {
    lg.checked = false;
    lg.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(200);
    check('关图例后 Value1 文字消失', !txt().includes('>Value1</text>'));
    lg.checked = true;
    lg.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(180);
  } else {
    check('关图例后 Value1 文字消失', false, '找不到 style.legendOn 控件');
  }

  check('控制台无报错', errors.length === 0, errors.slice(0, 2).join(' | '));

  const bad = out.filter((x) => !x).length;
  console.log('\n' + (out.length - bad) + '/' + out.length + ' 通过');
  win.close();
  process.exit(bad ? 1 : 0);
})();
