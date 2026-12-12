/* 蜂群图冒烟：图库有卡 → 点开挂载 → 示例出图 → 点数/配色/轴/排布/设置/导出。
 *
 * 运行：node webapp/tests/swarm_smoke.js http://127.0.0.1:8037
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
  const card = charts.find ? charts.find((c) => c.id === 'swarm_layout') : null;
  check('目录含 swarm_layout 卡', !!card);
  check('工具卡 tool=swarm', !!card && card.tool === 'swarm', card && card.tool);
  check('归入基础分析', !!card && card.cat === 'basic', card && card.cat);

  await win.eval(`location.hash = '#/figure/swarm_layout'`);
  await sleep(300);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 5000);
  check('工具页挂载并出图', mounted);

  const svg = doc.querySelector('#tk-plot svg');
  const txt = svg ? svg.outerHTML : '';
  const circles = svg ? Array.from(svg.querySelectorAll('circle')) : [];
  const lines = svg ? Array.from(svg.querySelectorAll('line')) : [];
  const texts = svg ? Array.from(svg.querySelectorAll('text')) : [];

  check('250 个点（5 组 × 50）', circles.length === 250, circles.length + ' 个');
  check('点半透明 0.8', circles.every((c) => c.getAttribute('fill-opacity') === '0.8'));
  const palette = ['#d6a376', '#9d2cb1', '#7a83d8', '#efc1c6', '#91bcb7'];
  check('五组各用原卡片配色',
    palette.every((hex) => circles.filter((c) => c.getAttribute('fill') === hex).length === 50),
    palette.map((h) => circles.filter((c) => c.getAttribute('fill') === h).length).join('/'));
  check('无描边（原卡片纯实心点）', circles.every((c) => !c.getAttribute('stroke') || c.getAttribute('stroke') === 'none'));

  /* 轴：只有左竖脊 + 下横轴两条 + 7 条 y 刻度 + 5 条 x 刻度 */
  const spine = lines.filter((l) => l.getAttribute('stroke') === '#a3a5ab');
  check('左竖脊 + 下横轴两条主线',
    spine.filter((l) => l.getAttribute('x1') === l.getAttribute('x2')
      || l.getAttribute('y1') === l.getAttribute('y2')).length >= 2);
  check('无网格线（默认关）', !lines.some((l) => l.getAttribute('stroke') === '#ededed'));
  check('Y 刻度含 4 与 10', txt.includes('>4</text>') && txt.includes('>10</text>'));
  check('X 轴五组组名', ['Group A', 'Group B', 'Group C', 'Group D', 'Group E']
    .every((g) => txt.includes('>' + g + '<text') || txt.includes('>' + g + '</text>')));
  check('无 NaN / undefined', !/NaN|undefined/.test(txt));

  /* 排布：同一组里点必须互不重叠（圆心距 >= 点距的 0.7） */
  const r = parseFloat(circles[0].getAttribute('r'));
  let overlap = 0;
  const byFill = {};
  circles.forEach((c) => {
    const k = c.getAttribute('fill');
    (byFill[k] = byFill[k] || []).push([+c.getAttribute('cx'), +c.getAttribute('cy')]);
  });
  Object.keys(byFill).forEach((k) => {
    const arr = byFill[k];
    for (let i = 0; i < arr.length; i++) {
      for (let j = i + 1; j < arr.length; j++) {
        const d = Math.hypot(arr[i][0] - arr[j][0], arr[i][1] - arr[j][1]);
        if (d < r * 1.2) overlap++;
      }
    }
  });
  check('组内点基本不重叠（圆心距 ≥ 1.2r）', overlap === 0, overlap + ' 对过近');

  /* 簇宽不超过分带：相邻两组最近点的水平距离 >= 一个点径 */
  const centers = palette.map((hex) => {
    const xs = byFill[hex].map((p) => p[0]);
    return { min: Math.min.apply(null, xs), max: Math.max.apply(null, xs) };
  });
  let gapOK = true;
  for (let i = 1; i < centers.length; i++) {
    if (centers[i].min - centers[i - 1].max < r * 2 * 0.9) gapOK = false;
  }
  check('相邻两簇不粘连', gapOK,
    centers.map((c) => Math.round(c.min) + '~' + Math.round(c.max)).join(' '));

  check('六组设置齐全', ['图形颜色', '图表设置', '标题设置', '坐标轴设置', '图例设置', '图形大小']
    .every((s) => bodyText().includes(s)));
  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText().includes(s)));
  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  const chips = (doc.querySelector('#tk-chips') || {}).textContent || '';
  check('状态条报组数/点数/排布', chips.includes('组 5') && chips.includes('点 250') && chips.includes('swarm'), chips.trim());
  const status = (doc.querySelector('#tk-status') || {}).textContent || '';
  check('状态行报轴范围与步长',
    status.includes('Y 轴 4–10') && status.includes('步长 1'), status.trim().slice(0, 90));

  /* 换排布方式：square 点数不变，且点被吸到行上（同一 y 更集中） */
  const modeSel = doc.querySelector('[data-bind="style.mode"]');
  if (modeSel) {
    modeSel.value = 'square';
    modeSel.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(250);
    const cs2 = Array.from(doc.querySelectorAll('#tk-plot svg circle'));
    const ys = new Set(cs2.map((c) => c.getAttribute('cy')));
    check('切 square 后重画且行数变少', cs2.length === 250 && ys.size <= 40, cs2.length + ' 点 / ' + ys.size + ' 行');
    const st2 = (doc.querySelector('#tk-status') || {}).textContent || '';
    check('状态行跟着报 square', st2.includes('square'), st2.trim().slice(0, 40));
    modeSel.value = 'swarm';
    modeSel.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(200);
  } else {
    check('切 square 后重画且行数变少', false, '找不到 style.mode 控件');
  }

  /* 改点大小立即重画 */
  const dotInput = doc.querySelector('[data-bind="style.dotR"]');
  if (dotInput) {
    dotInput.value = '3';
    dotInput.dispatchEvent(new win.Event('input', { bubbles: true }));
    await sleep(200);
    const c1 = doc.querySelector('#tk-plot svg circle');
    check('调散点大小后重画（r≈3）', c1 && Math.abs(parseFloat(c1.getAttribute('r')) - 3) < 0.05,
      c1 && 'r=' + c1.getAttribute('r'));
  } else {
    check('调散点大小后重画（r≈3）', false, '找不到 style.dotR 控件');
  }

  /* 改 Y 轴范围应立即生效 */
  const yMax = doc.querySelector('[data-bind="style.yMax"]');
  if (yMax) {
    yMax.value = '12';
    yMax.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(200);
    const t2 = doc.querySelector('#tk-plot svg').outerHTML;
    check('手填 Y 最大值 12 后轴生效', t2.includes('>12</text>'));
  } else {
    check('手填 Y 最大值 12 后轴生效', false, '找不到 style.yMax 控件');
  }

  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const passed = out.filter(Boolean).length;
  console.log(`\n${passed}/${out.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(passed === out.length ? 0 : 1);
})();
