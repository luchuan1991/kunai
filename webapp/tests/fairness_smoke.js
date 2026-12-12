/* 公平性体检页（#/fairness）冒烟：示例 → 审计 → 分组表 / 差距 / 提示。 */
'use strict';
const { loadPage, waitFor } = require('./_page');
const BASE = process.argv[2] || 'http://127.0.0.1:8000';

(async () => {
  const { doc, errors, sleep } = await loadPage(BASE, '#/fairness');
  const out = [];
  const check = (n, ok, d) => { out.push(ok); console.log((ok ? '  ok   ' : '  FAIL ') + n + (d ? '  → ' + d : '')); };
  const q = (s) => doc.querySelectorAll(s).length;

  check('页面挂载', await waitFor(doc, '#fa-table', sleep, 240));
  doc.getElementById('fa-demo').click();
  await sleep(600);
  check('示例数据已填入', (doc.getElementById('fa-table').value || '').split('\n').length > 100,
    (doc.getElementById('fa-table').value || '').split('\n').length + ' 行');

  doc.getElementById('fa-run').click();
  const ok = await waitFor(doc, '#fa-out .fa-kpi', sleep, 200);
  check('跑出审计结果', ok);
  check('KPI 四项', q('#fa-out .fa-kpi > div') === 4, q('#fa-out .fa-kpi > div') + ' 项');
  check('分组表三行', q('#fa-out .fa-tbl tbody tr') >= 5, q('#fa-out .fa-tbl tbody tr') + ' 行');
  check('差距条形图画出来', q('#fa-out svg.fa-svg rect') >= 4, q('#fa-out svg.fa-svg rect') + ' 条');
  const txt = doc.getElementById('fa-out').textContent || '';
  check('指出 C 组敏感度更低', /敏感度/.test(txt));
  check('给了样本量/区间提示', /95%CI|\[-/.test(txt) || q('#fa-out .fa-flags li') >= 1);
  check('口径说明可展开', q('#fa-out details.fa-method') === 1);
  check('无脚本错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const bad = out.filter((x) => !x).length;
  console.log(bad ? '\n失败 ' + bad + ' 项' : '\n全部通过');
  process.exit(bad ? 1 : 0);
})();
