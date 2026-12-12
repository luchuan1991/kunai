/* 棒棒糖图·排序冒烟：图库有卡 → 点开挂载 → 示例出图 → 排序/端点/轴线/设置/导出。
 *
 * 运行：node webapp/tests/lolh_smoke.js http://127.0.0.1:8035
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
  const card = charts.find ? charts.find((c) => c.id === 'lollipop_rank') : null;
  check('目录含 lollipop_rank 卡', !!card);
  check('工具卡 tool=lolh', !!card && card.tool === 'lolh', card && card.tool);
  check('归入基础分析', !!card && card.cat === 'basic', card && card.cat);

  await win.eval(`location.hash = '#/figure/lollipop_rank'`);
  await sleep(300);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 5000);
  check('工具页挂载并出图', mounted);

  const svg = doc.querySelector('#tk-plot svg');
  const txt = svg ? svg.outerHTML : '';
  const cnt = (tag) => (svg ? svg.querySelectorAll(tag).length : 0);
  check('20 个端点（示例 20 个变量）', cnt('circle') === 20, cnt('circle') + ' 个');
  check('端点红填充 + 浅绿描边',
    (svg ? Array.from(svg.querySelectorAll('circle')) : [])
      .every((c) => c.getAttribute('fill') === '#ff0040' && c.getAttribute('stroke') === '#6bf96b'));
  const stems = (svg ? Array.from(svg.querySelectorAll('line')) : [])
    .filter((l) => l.getAttribute('stroke') === '#9577ee');
  check('20 根浅紫横棒', stems.length === 20, stems.length + ' 根');
  /* 每根棒都是水平的（y1 === y2） */
  check('横棒都是水平的', stems.every((l) => l.getAttribute('y1') === l.getAttribute('y2')));
  const grid = (svg ? Array.from(svg.querySelectorAll('line')) : [])
    .filter((l) => l.getAttribute('stroke') === '#e9e9e9');
  check('竖网格 8 条（0~140 步长 20）', grid.length === 8, grid.length + ' 条');
  const spines = (svg ? Array.from(svg.querySelectorAll('line')) : [])
    .filter((l) => l.getAttribute('stroke') === '#4f4f4f');
  check('只有左竖脊 + 下横轴两条', spines.length === 2, spines.length + ' 条');
  check('无 NaN / undefined', !/NaN|undefined/.test(txt));
  check('刻度含 0 与 140', txt.includes('>0</text>') && txt.includes('>140</text>'));

  /* 排序：升序时最上一行是最小值 F=11，最下一行是 G=125.3684 */
  const labels = (svg ? Array.from(svg.querySelectorAll('text')) : [])
    .filter((t) => t.getAttribute('text-anchor') === 'end');   /* 类别名右对齐，刻度是 middle */
  check('最上一行 F（最小值）', labels.length && labels[0].textContent === 'F', labels[0] && labels[0].textContent);
  check('最下一行 G（最大值）', labels.length && labels[labels.length - 1].textContent === 'G',
    labels[labels.length - 1] && labels[labels.length - 1].textContent);

  check('五组设置齐全', ['图表设置', '端点设置', '线条设置', '标题设置', '坐标轴设置']
    .every((s) => bodyText().includes(s)));
  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText().includes(s)));
  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  const chips = (doc.querySelector('#tk-chips') || {}).textContent || '';
  check('状态条报变量数与范围', chips.includes('变量 20') && chips.includes('范围 11~125'), chips.trim());
  const status = (doc.querySelector('#tk-status') || {}).textContent || '';
  check('状态行报排序与轴范围',
    status.includes('数值升序') && status.includes('F 11') && status.includes('G 125.37'), status.trim().slice(0, 90));

  /* 改成降序，最上一行应变成 G */
  const ordSel = doc.querySelector('[data-bind="style.order"]');
  if (ordSel) {
    ordSel.value = 'desc';
    ordSel.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(250);
    const ls = Array.from(doc.querySelectorAll('#tk-plot svg text'))
      .filter((t) => t.getAttribute('text-anchor') === 'end');
    const first = ls.length ? ls[0] : null;
    check('切降序后最上一行变 G', !!first && first.textContent === 'G', first && first.textContent);
  } else {
    check('切降序后最上一行变 G', false, '找不到 style.order 控件');
  }

  /* 改端点大小应当立刻重画 */
  const dotInput = doc.querySelector('[data-bind="style.dotR"]');
  if (dotInput) {
    dotInput.value = '4';
    dotInput.dispatchEvent(new win.Event('input', { bubbles: true }));
    await sleep(200);
    const r1 = doc.querySelector('#tk-plot svg circle');
    check('调端点大小后重画（r≈4）', r1 && Math.abs(parseFloat(r1.getAttribute('r')) - 4) < 0.05,
      r1 && 'r=' + r1.getAttribute('r'));
  } else {
    check('调端点大小后重画（r≈4）', false, '找不到 style.dotR 控件');
  }

  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const passed = out.filter(Boolean).length;
  console.log(`\n${passed}/${out.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(passed === out.length ? 0 : 1);
})();
