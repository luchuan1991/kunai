/* 三维散点图·色阶与尺寸 冒烟：图库有卡 → 挂载出图 → 点数/分档/投影/轴/图例/设置/导出。
 *
 * 运行：node webapp/tests/scat3dc_smoke.js http://127.0.0.1:8039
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
  const card = charts.find ? charts.find((c) => c.id === 'scatter_3d_map') : null;
  check('目录含 scatter_3d_map 卡', !!card);
  check('工具卡 tool=scat3dc', !!card && card.tool === 'scat3dc', card && card.tool);
  check('归入基础分析', !!card && card.cat === 'basic', card && card.cat);

  await win.eval(`location.hash = '#/figure/scatter_3d_map'`);
  await sleep(300);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 6000);
  check('工具页挂载并出图', mounted);

  const svg = doc.querySelector('#tk-plot svg');
  const txt = svg ? svg.outerHTML : '';
  const circles = () => Array.from(doc.querySelectorAll('#tk-plot svg circle'));
  const lines = () => Array.from(doc.querySelectorAll('#tk-plot svg line'));
  const texts = () => Array.from(doc.querySelectorAll('#tk-plot svg text'));
  const countFill = (hex) => circles().filter((c) => (c.getAttribute('fill') || '').toLowerCase() === hex).length;

  check('气泡 406 颗', circles().length === 406 + 3 * 406, circles().length + ' 个圆（含三面投影）');
  const want = { '#0761dd': 25, '#815d9b': 137, '#fa5858': 174, '#de3232': 59, '#c10b0b': 11 };
  const got = Object.keys(want).map((h) => countFill(h));
  check('五档分档点数与原卡片一致（25/137/174/59/11）',
    Object.keys(want).every((h) => countFill(h) === want[h]), got.join('/'));
  check('三面投影各 406 个点',
    countFill('#ff0000') === 406 && countFill('#00e000') === 406 && countFill('#0000ff') === 406,
    [countFill('#ff0000'), countFill('#00e000'), countFill('#0000ff')].join('/'));
  check('投影点半径 1.9',
    circles().filter((c) => c.getAttribute('fill') === '#ff0000')
      .every((c) => c.getAttribute('r') === '1.90'));

  /* 气泡半径：尺寸 8 → 11.5，尺寸 4 → 5.33（线性归一） */
  const rs = circles().filter((c) => c.getAttribute('stroke')).map((c) => +c.getAttribute('r'));
  const uniq = Array.from(new Set(rs.map((v) => v.toFixed(2)))).sort((a, b) => a - b);
  check('气泡半径按尺寸列分档（3.8~11.5）',
    uniq.length >= 4 && Math.max.apply(null, rs) > 11 && Math.min.apply(null, rs) < 4.6, uniq.join('/'));
  check('气泡有浅灰描边', circles().some((c) => c.getAttribute('stroke') === '#ccd2dc'));

  /* 轴：千分位 + 三轴标题 + 刻度 */
  check('Z 轴写千分位（6,000）', txt.includes('>6,000</text>'));
  check('Z 轴刻度到 0', txt.includes('>0</text>'));
  check('X 轴刻度含 250', txt.includes('>250</text>'));
  check('Y 轴刻度含 50', txt.includes('>50</text>'));
  check('三根轴标题 X/Y/Z',
    ['>X</text>', '>Y</text>', '>Z</text>'].every((k) => txt.includes(k)));
  check('三面网格线在（白色半透明）',
    lines().filter((l) => (l.getAttribute('stroke') || '').toLowerCase() === '#ffffff').length >= 15,
    lines().filter((l) => l.getAttribute('stroke') === '#ffffff').length + ' 条');

  /* 图例：五段、5 位小数、高档在上 */
  check('图例五段齐全',
    ['21.44000 - 24.80000', '18.08000 - 21.44000', '14.72000 - 18.08000',
      '11.36000 - 14.72000', '8.00000 - 11.36000'].every((k) => txt.includes('>' + k + '</text>')));
  check('图例色块 5 个',
    Array.from(doc.querySelectorAll('#tk-plot svg rect')).filter((r) => r.getAttribute('rx')).length >= 5);

  check('无 NaN / undefined', !/NaN|undefined/.test(txt));
  check('六组设置齐全', ['图形颜色', '阴影设置', '标题设置', '坐标轴设置', '图例设置', '图形大小']
    .every((s) => bodyText().includes(s)));
  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText().includes(s)));
  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  const chips = (doc.querySelector('#tk-chips') || {}).textContent || '';
  check('状态条报点数/分档/气泡', chips.includes('406') && chips.includes('5 档') && chips.includes('3~8'), chips.trim());
  const status = (doc.querySelector('#tk-status') || {}).textContent || '';
  check('状态行报三轴范围', status.includes('X 0–250') && status.includes('Z 0–6000'), status.trim().slice(0, 100));

  /* 关掉投影：圆数掉到 406 */
  const sh = doc.querySelector('[data-bind="style.shadowOn"]');
  if (sh) {
    sh.checked = false;
    sh.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(250);
    check('关投影后只剩气泡 406 颗', circles().length === 406, circles().length + ' 个');
    sh.checked = true;
    sh.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(200);
  } else {
    check('关投影后只剩气泡 406 颗', false, '找不到 style.shadowOn 控件');
  }

  /* 换第 1 档颜色 */
  const c0 = doc.querySelector('[data-bind="style.colors.0"]');
  if (c0) {
    c0.value = '#123456';
    c0.dispatchEvent(new win.Event('input', { bubbles: true }));
    await sleep(220);
    check('改第 1 档颜色立即重画', countFill('#123456') === 25, countFill('#123456') + ' 颗');
    c0.value = '#0761dd';
    c0.dispatchEvent(new win.Event('input', { bubbles: true }));
    await sleep(180);
  } else {
    check('改第 1 档颜色立即重画', false, '找不到 style.colors.0 控件');
  }

  /* 手填 Z 上限 */
  const zMax = doc.querySelector('[data-bind="style.zMax"]');
  if (zMax) {
    zMax.value = '8000';
    zMax.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(220);
    check('手填 Z 上限 8000 后轴生效',
      doc.querySelector('#tk-plot svg').outerHTML.includes('>8,000</text>'));
    zMax.value = '';
    zMax.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(180);
  } else {
    check('手填 Z 上限 8000 后轴生效', false, '找不到 style.zMax 控件');
  }

  /* 关图例 */
  const lg = doc.querySelector('[data-bind="style.legendOn"]');
  if (lg) {
    lg.checked = false;
    lg.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(200);
    check('关图例后区间文字消失',
      !doc.querySelector('#tk-plot svg').outerHTML.includes('21.44000 - 24.80000'));
    lg.checked = true;
    lg.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(180);
  } else {
    check('关图例后区间文字消失', false, '找不到 style.legendOn 控件');
  }

  /* 切遮挡顺序 */
  const sm = doc.querySelector('[data-bind="style.sortMode"]');
  if (sm) {
    sm.value = 'depth';
    sm.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(200);
    check('切按远近后气泡数不变', circles().length === 406 * 4, circles().length + ' 个');
    sm.value = 'row';
    sm.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(180);
  } else {
    check('切按远近后气泡数不变', false, '找不到 style.sortMode 控件');
  }

  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const passed = out.filter(Boolean).length;
  console.log(`\n${passed}/${out.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(passed === out.length ? 0 : 1);
})();
