/* 症状网络虚拟扰动页（#/net）冒烟：网络 → 扰动 → 结果三段能走通。
 *
 * 运行：node webapp/tests/net_perturb_smoke.js http://127.0.0.1:8000
 * 只验结构与交互，数值口径由 tests/test_net_perturb.py 盯着。
 */
'use strict';
const { loadPage, waitFor } = require('./_page');

const BASE = process.argv[2] || 'http://127.0.0.1:8000';

(async () => {
  const { doc, errors, sleep } = await loadPage(BASE, '#/net');
  const out = [];
  const check = (n, ok, d) => {
    out.push(ok);
    console.log((ok ? '  ok   ' : '  FAIL ') + n + (d ? '  → ' + d : ''));
  };
  const q = (s) => doc.querySelectorAll(s).length;

  check('页面挂载', await waitFor(doc, '#np-nodes .np-chip', sleep, 60));
  check('示例网络 12 个症状', q('#np-nodes .np-chip') === 12, q('#np-nodes .np-chip') + ' 个');
  check('网络统计写明节点与边', /12 个症状/.test((doc.getElementById('np-netinfo') || {}).textContent || ''),
    (doc.getElementById('np-netinfo') || {}).textContent);
  check('六类扰动 tab 齐全', q('#np-modes button[data-m]') === 6, q('#np-modes button[data-m]') + ' 个');

  /* 虚拟敲除：点目标 → 运行 → 出结果 */
  doc.querySelector('#np-nodes .np-chip').click();
  await sleep(150);
  check('目标可选中', q('#np-nodes .np-chip.on') >= 1);
  doc.getElementById('np-run').click();
  const got = await waitFor(doc, '#np-out .np-kpi', sleep, 80);
  check('敲除跑出 KPI', got);
  check('KPI 四项齐全', q('#np-out .np-kpi > div') === 4, q('#np-out .np-kpi > div') + ' 项');
  check('节点变化表有行', q('#np-out .np-tbl tbody tr') >= 5, q('#np-out .np-tbl tbody tr') + ' 行');
  const pct = (doc.querySelector('#np-out .np-kpi b.np-down, #np-out .np-kpi b.np-up') || {}).textContent || '';
  check('敲除后总负荷下降', /-/.test(pct), pct);

  /* 剂量-反应 */
  doc.querySelector('#np-modes button[data-m="dose"]').click();
  await sleep(200);
  doc.querySelectorAll('#np-form .np-chip')[2].click();
  await sleep(150);
  check('剂量模式选中有目标', doc.querySelectorAll('#np-form .np-chip.on').length === 1);
  doc.getElementById('np-run').click();
  const svgOk = await waitFor(doc, '#np-out svg.np-svg', sleep, 80);
  check('剂量曲线画出 polyline', svgOk && q('#np-out svg.np-svg polyline') === 1,
    '状态=' + (doc.getElementById('np-st') || {}).textContent + ' / svg=' + q('#np-out svg'));
  check('曲线带最低点标注', /最低/.test((doc.querySelector('#np-out svg.np-svg') || {}).textContent || ''));

  /* 序贯优化 */
  doc.querySelector('#np-modes button[data-m="seq"]').click();
  await sleep(200);
  doc.getElementById('np-run').click();
  const seqOk = await waitFor(doc, '#np-out .np-sec-h', sleep, 80);
  await sleep(400);
  check('序贯给出干预顺序表', seqOk && /干预顺序/.test(doc.getElementById('np-out').textContent),
    q('#np-out .np-tbl') + ' 张表');

  check('方法依据可展开', q('#np-out details.np-method') === 1);
  check('无脚本错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const bad = out.filter((x) => !x).length;
  console.log(bad ? '\n失败 ' + bad + ' 项' : '\n全部通过');
  process.exit(bad ? 1 : 0);
})();
