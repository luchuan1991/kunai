/* 影像组学 ↔ 生物机制页（#/rad-mech）冒烟：示例数据 → 关联扫描 → 结果三块。
 *
 * 运行：node webapp/tests/rad_mech_smoke.js http://127.0.0.1:8000
 */
'use strict';
const { loadPage, waitFor } = require('./_page');

const BASE = process.argv[2] || 'http://127.0.0.1:8000';

(async () => {
  const { doc, errors, sleep } = await loadPage(BASE, '#/rad-mech');
  const out = [];
  const check = (n, ok, d) => {
    out.push(ok);
    console.log((ok ? '  ok   ' : '  FAIL ') + n + (d ? '  → ' + d : ''));
  };
  const q = (s) => doc.querySelectorAll(s).length;

  check('页面挂载', await waitFor(doc, '#rm-rad', sleep, 240));
  check('两份数据框就位', q('.rm-two .rm-ta') >= 2, q('.rm-two .rm-ta') + ' 个');

  doc.getElementById('rm-demo').click();
  const filled = await waitFor(doc, '#rm-out', sleep, 40);
  await sleep(600);
  check('示例数据填进去了', (doc.getElementById('rm-rad').value || '').length > 100,
    (doc.getElementById('rm-rad').value || '').split('\n').length + ' 行');

  doc.getElementById('rm-run').click();
  const got = await waitFor(doc, '#rm-out [data-task="radmech"]', sleep, 160);
  check('跑出关联结果', got);
  check('KPI 四格', q('#rm-out .rm-kpi > div') === 4, q('#rm-out .rm-kpi > div') + ' 格');
  check('关联表有行', q('#rm-out .rm-tbl tbody tr') >= 10, q('#rm-out .rm-tbl tbody tr') + ' 行');
  check('机制热图画出来了', q('#rm-out svg.rm-svg rect') >= 20, q('#rm-out svg.rm-svg rect') + ' 个色块');
  const text = doc.getElementById('rm-out').textContent || '';
  check('结论里点了机制轴', /细胞增殖|缺氧/.test(text));
  check('重复了「相关不是因果」的边界', /不是因果|只说明/.test(text));
  check('方法依据可展开', q('#rm-out details.rm-method') === 1);
  check('无脚本错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const bad = out.filter((x) => !x).length;
  console.log(bad ? '\n失败 ' + bad + ' 项' : '\n全部通过');
  process.exit(bad ? 1 : 0);
})();
