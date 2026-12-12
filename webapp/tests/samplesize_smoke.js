/* 样本量与把握度页（#/sample-size）冒烟：四类设计、求 n 与反算 power 两条路。
 *
 * 运行：node webapp/tests/samplesize_smoke.js http://127.0.0.1:8000
 */
'use strict';
const { loadPage, waitFor } = require('./_page');

const BASE = process.argv[2] || 'http://127.0.0.1:8000';

(async () => {
  const { doc, errors, sleep } = await loadPage(BASE, '#/sample-size');
  const out = [];
  const check = (n, ok, d) => {
    out.push(ok);
    console.log((ok ? '  ok   ' : '  FAIL ') + n + (d ? '  → ' + d : ''));
  };
  const q = (s) => doc.querySelectorAll(s).length;

  check('页面挂载', await waitFor(doc, '#smp-tabs button[data-d]', sleep, 240));
  check('四个设计页签', q('#smp-tabs button[data-d]') === 4, q('#smp-tabs button[data-d]') + ' 个');
  check('默认两均数字段', !!doc.getElementById('smp-delta') && !!doc.getElementById('smp-sd'));

  doc.getElementById('smp-demo').click();
  await sleep(400);
  doc.getElementById('smp-run').click();
  const ok = await waitFor(doc, '#smp-out .smp-kpi', sleep, 160);
  check('算出样本量', ok);
  check('KPI 四项', q('#smp-out .smp-kpi > div') === 4, q('#smp-out .smp-kpi > div') + ' 项');
  check('每组 91 例', /91/.test((doc.querySelector('#smp-out .smp-kpi b') || {}).textContent || ''),
    (doc.querySelector('#smp-out .smp-kpi b') || {}).textContent);
  check('画出把握度曲线', q('#smp-out svg.smp-svg path') >= 1);

  /* 反算：30 例/组时把握度应当不足 80% */
  doc.getElementById('smp-n1').value = '30';
  doc.getElementById('smp-rev').click();
  await waitFor(doc, '#smp-out .smp-kpi', sleep, 160);
  await sleep(300);
  const txt = doc.getElementById('smp-out').textContent || '';
  check('反算给出把握度', /把握度/.test(txt) && /3[0-9]\.[0-9]%|4[0-9]\.[0-9]%/.test(txt),
    (doc.getElementById('smp-st').textContent || ''));

  /* 换 Cox：要出现事件数提示 */
  doc.querySelector('#smp-tabs button[data-d="cox"]').click();
  await sleep(300);
  check('切到 Cox 出现 HR 字段', !!doc.getElementById('smp-hr'));
  doc.getElementById('smp-demo').click();
  await sleep(400);
  doc.getElementById('smp-run').click();
  await waitFor(doc, '#smp-out .smp-warn', sleep, 160);
  check('提示需要多少终点事件', /终点事件/.test(doc.getElementById('smp-out').textContent || ''));
  check('方法依据可展开', q('#smp-out details.smp-method') === 1);
  check('无脚本错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const bad = out.filter((x) => !x).length;
  console.log(bad ? '\n失败 ' + bad + ' 项' : '\n全部通过');
  process.exit(bad ? 1 : 0);
})();
