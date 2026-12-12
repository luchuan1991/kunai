/* 3D 散点图冒烟：图库有卡 → 点开挂载 → 示例出图 → 三块面板/网格/33 点 + 三组设置。
 *
 * 运行：node webapp/tests/scat3d_smoke.js http://127.0.0.1:8033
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
  const card = charts.find ? charts.find((c) => c.id === 'scatter_3d_rot') : null;
  check('目录含 scatter_3d_rot 卡', !!card);
  check('工具卡 tool=scat3d', !!card && card.tool === 'scat3d', card && card.tool);
  check('归入基础分析', !!card && card.cat === 'basic', card && card.cat);

  await win.eval(`location.hash = '#/figure/scatter_3d_rot'`);
  await sleep(300);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 4000);
  check('工具页挂载并出图', mounted);

  const svg = doc.querySelector('#tk-plot svg');
  const txt = svg ? svg.outerHTML : '';
  const cnt = (tag) => (svg ? svg.querySelectorAll(tag).length : 0);
  check('33 个数据点（无图例）', cnt('circle') === 33, cnt('circle') + ' 个');
  check('三块面板（左墙/后墙/地板）', cnt('polygon') === 3, cnt('polygon') + ' 块');
  const body = svg ? svg.querySelector('rect') : null;
  check('白底整幅矩形', !!body && body.getAttribute('fill') === '#ffffff');
  const whiteLines = (svg ? Array.from(svg.querySelectorAll('line')) : [])
    .filter((l) => l.getAttribute('stroke') === '#ffffff');
  check('白色网格线铺满三面', whiteLines.length >= 50, whiteLines.length + ' 条');
  const noNaN = !/NaN|undefined/.test(txt);
  check('无 NaN / undefined', noNaN);
  /* 三根轴刻度：Z 0~9、X 0~8、Y 0~9，至少头部与尾部在 */
  check('Z 轴刻度 0 与 9', txt.includes('>0</text>') && txt.includes('>9</text>'));
  check('X 轴刻度 8 在', txt.includes('>8</text>'));
  check('点按行循环取色（≥5 种）',
    new Set((svg ? Array.from(svg.querySelectorAll('circle')) : [])
      .map((c) => c.getAttribute('fill'))).size >= 5);

  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText().includes(s)));
  check('三组设置齐全', ['图表设置', '标题设置', '坐标轴设置'].every((s) => bodyText().includes(s)));
  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  const chips = (doc.querySelector('#tk-chips') || {}).textContent || '';
  check('状态条报点数与三轴范围',
    chips.includes('点 33') && chips.includes('X 0~8') && chips.includes('Z 0~9'), chips.trim());
  const status = (doc.querySelector('#tk-status') || {}).textContent || '';
  check('状态行报视角', status.includes('方位角') && status.includes('俯仰'), status.trim().slice(0, 90));

  /* 改一个参数应当立刻重画：把点半径调到 8，圆点 r 应跟着变 */
  const dotInput = doc.querySelector('[data-bind="style.dotR"]');
  if (dotInput) {
    dotInput.value = '8';
    dotInput.dispatchEvent(new win.Event('input', { bubbles: true }));
    await sleep(200);
    const r1 = (doc.querySelector('#tk-plot svg circle') || {}).getAttribute
      ? doc.querySelector('#tk-plot svg circle').getAttribute('r') : '';
    check('调点大小后重画（r≈8）', Math.abs(parseFloat(r1) - 8) < 0.05, 'r=' + r1);
  } else {
    check('调点大小后重画（r≈8）', false, '找不到 style.dotR 控件');
  }

  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const passed = out.filter(Boolean).length;
  console.log(`\n${passed}/${out.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(passed === out.length ? 0 : 1);
})();
