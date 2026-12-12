/* 不确定性与证据融合页（#/uncertainty）冒烟：三个页签各走一遍示例。 */
'use strict';
const { loadPage, waitFor } = require('./_page');
const BASE = process.argv[2] || 'http://127.0.0.1:8000';

(async () => {
  const { doc, errors, sleep } = await loadPage(BASE, '#/uncertainty');
  const out = [];
  const check = (n, ok, d) => { out.push(ok); console.log((ok ? '  ok   ' : '  FAIL ') + n + (d ? '  → ' + d : '')); };
  const q = (s) => doc.querySelectorAll(s).length;

  check('页面挂载', await waitFor(doc, '#un-tabs button[data-m]', sleep, 240));
  check('三个页签', q('#un-tabs button[data-m]') === 3);

  doc.getElementById('un-demo').click();
  await sleep(500);
  doc.getElementById('un-run').click();
  const ok = await waitFor(doc, '#un-out .un-kpi', sleep, 160);
  check('DS 融合出结果', ok);
  check('KPI 四项', q('#un-out .un-kpi > div') === 4, q('#un-out .un-kpi > div') + ' 项');
  const t1 = doc.getElementById('un-out').textContent || '';
  check('给出决策与冲突', /决策/.test(t1) && /冲突 K/.test(t1));
  check('列出 Bel/Pl/BetP', /BetP/.test(t1) && /0\.6/.test(t1));

  /* 自一致性 */
  doc.querySelector('#un-tabs button[data-m="consistency"]').click();
  await sleep(300);
  doc.getElementById('un-demo').click();
  await sleep(400);
  doc.getElementById('un-run').click();
  await waitFor(doc, '#un-out .un-kpi', sleep, 160);
  await sleep(200);
  const t2 = doc.getElementById('un-out').textContent || '';
  check('语义簇数为 3', /语义簇/.test(t2) && q('#un-out .un-tbl tbody tr') >= 3);
  check('给出自一致性比例', /自一致性/.test(t2));

  /* 校准 + 共形 */
  doc.querySelector('#un-tabs button[data-m="calibrate"]').click();
  await sleep(300);
  doc.getElementById('un-demo').click();
  await sleep(500);
  doc.getElementById('un-run').click();
  await waitFor(doc, '#un-out .un-kpi', sleep, 160);
  await sleep(300);
  check('可靠性曲线画了点', q('#un-out svg.un-svg circle') >= 3, q('#un-out svg.un-svg circle') + ' 个');
  const t3 = doc.getElementById('un-out').textContent || '';
  check('共形覆盖写出来了', /共形覆盖|实测覆盖率/.test(t3));
  check('分箱明细表有行', q('#un-out .un-tbl tbody tr') >= 8, q('#un-out .un-tbl tbody tr') + ' 行');
  check('无脚本错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const bad = out.filter((x) => !x).length;
  console.log(bad ? '\n失败 ' + bad + ' 项' : '\n全部通过');
  process.exit(bad ? 1 : 0);
})();
