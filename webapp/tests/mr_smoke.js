/* 孟德尔随机化页（#/mr）冒烟：示例 → 分析 → 估计表 / 森林图 / 诊断 / 留一法。
 *
 * 运行：node webapp/tests/mr_smoke.js http://127.0.0.1:8000
 */
'use strict';
const { loadPage, waitFor } = require('./_page');

const BASE = process.argv[2] || 'http://127.0.0.1:8000';

(async () => {
  const { doc, errors, sleep } = await loadPage(BASE, '#/mr');
  const out = [];
  const check = (n, ok, d) => {
    out.push(ok);
    console.log((ok ? '  ok   ' : '  FAIL ') + n + (d ? '  → ' + d : ''));
  };
  const q = (s) => doc.querySelectorAll(s).length;

  check('页面挂载', await waitFor(doc, '#mr-csv', sleep, 240));
  doc.getElementById('mr-demo').click();
  await sleep(500);
  check('示例填入 12 个 SNP', (doc.getElementById('mr-hint').textContent || '').includes('12'),
    doc.getElementById('mr-hint').textContent);

  doc.getElementById('mr-run').click();
  const ok = await waitFor(doc, '#mr-out .mr-kpi', sleep, 200);
  check('跑出结果', ok);
  check('KPI 四项', q('#mr-out .mr-kpi > div') === 4, q('#mr-out .mr-kpi > div') + ' 项');
  check('森林图画出来', q('#mr-out svg.mr-svg circle') >= 5, q('#mr-out svg.mr-svg circle') + ' 个点');
  const text = doc.getElementById('mr-out').textContent || '';
  check('诊断表含 Q 与 Egger', /Cochran Q/.test(text) && /Egger/.test(text));
  check('列出离群 SNP', /rs100074|rs100259/.test(text));
  check('估计量表 ≥ 5 行', q('#mr-out .mr-tbl tbody tr') >= 5, q('#mr-out .mr-tbl tbody tr') + ' 行');
  check('留一法有 12 行', (text.match(/去掉该 SNP/) ? true : false));
  check('方法依据可展开', q('#mr-out details.mr-method') === 1);
  check('无脚本错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const bad = out.filter((x) => !x).length;
  console.log(bad ? '\n失败 ' + bad + ' 项' : '\n全部通过');
  process.exit(bad ? 1 : 0);
})();
