/* MM-PBSA 解读页（#/md-bind）冒烟：示例 → 计算 → 分项 / 收敛 / Kd。
 *
 * 运行：node webapp/tests/md_bind_smoke.js http://127.0.0.1:8000
 */
'use strict';
const { loadPage, waitFor } = require('./_page');

const BASE = process.argv[2] || 'http://127.0.0.1:8000';

(async () => {
  const { doc, errors, sleep } = await loadPage(BASE, '#/md-bind');
  const out = [];
  const check = (n, ok, d) => {
    out.push(ok);
    console.log((ok ? '  ok   ' : '  FAIL ') + n + (d ? '  → ' + d : ''));
  };
  const q = (s) => doc.querySelectorAll(s).length;

  check('页面挂载', await waitFor(doc, '#mb-csv', sleep, 240));
  doc.getElementById('mb-demo').click();
  await sleep(500);
  check('示例填进文本框', (doc.getElementById('mb-csv').value || '').split('\n').length > 100,
    (doc.getElementById('mb-csv').value || '').split('\n').length + ' 行');

  doc.getElementById('mb-run').click();
  const ok = await waitFor(doc, '#mb-out .mb-kpi', sleep, 160);
  check('算出 KPI', ok);
  check('KPI 四项', q('#mb-out .mb-kpi > div') === 4, q('#mb-out .mb-kpi > div') + ' 项');
  check('分项表五行', q('#mb-out .mb-tbl tbody tr') >= 5, q('#mb-out .mb-tbl tbody tr') + ' 行');
  check('画出累计均值曲线', q('#mb-out svg.mb-svg') === 1);
  check('标出用的是哪种不确定度', /重复模拟之间的 SEM|分块平均 SEM|逐帧 SEM/.test(
    doc.getElementById('mb-out').textContent || ''));
  check('给出 Kd 与 pKd', /nM|µM|pM/.test(doc.getElementById('mb-out').textContent || ''));
  check('方法依据可展开', q('#mb-out details.mb-method') === 1);
  check('无脚本错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const bad = out.filter((x) => !x).length;
  console.log(bad ? '\n失败 ' + bad + ' 项' : '\n全部通过');
  process.exit(bad ? 1 : 0);
})();
