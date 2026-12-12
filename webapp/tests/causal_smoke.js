/* 因果效应估计页（#/causal）冒烟：示例数据 → 列映射 → 估计 → 结果三块。
 *
 * 运行：node webapp/tests/causal_smoke.js http://127.0.0.1:8000
 * 数值口径由 tests/test_causal_effect.py 盯着。
 */
'use strict';
const { loadPage, waitFor } = require('./_page');

const BASE = process.argv[2] || 'http://127.0.0.1:8000';

(async () => {
  const { doc, errors, sleep } = await loadPage(BASE, '#/causal');
  const out = [];
  const check = (n, ok, d) => {
    out.push(ok);
    console.log((ok ? '  ok   ' : '  FAIL ') + n + (d ? '  → ' + d : ''));
  };
  const q = (s) => doc.querySelectorAll(s).length;

  check('页面挂载', await waitFor(doc, '#ce-csv', sleep, 240));
  doc.getElementById('ce-demo').click();
  const mapped = await waitFor(doc, '#ce-map .ce-chip', sleep, 120);
  check('列映射渲染出协变量候选', mapped, q('#ce-map .ce-chip') + ' 个');
  check('处理/结局下拉已就位', !!doc.getElementById('ce-treat') && !!doc.getElementById('ce-outc'));

  /* 载入示例后应自动勾上三个协变量 */
  await sleep(300);
  const on = q('#ce-map .ce-chip.on');
  check('示例协变量自动选中 3 个', on === 3, on + ' 个');

  doc.getElementById('ce-run').click();
  const got = await waitFor(doc, '#ce-out [data-task="causal"]', sleep, 160);
  check('跑出估计结果', got);
  check('KPI 四格', q('#ce-out .ce-kpi > div') === 4, q('#ce-out .ce-kpi > div') + ' 格');
  const rows = q('#ce-out .ce-tbl tbody tr');
  check('方法表 5 行', rows >= 5, rows + ' 行');
  check('Love plot 与 PS 图都画了', q('#ce-out svg.ce-svg') >= 2, q('#ce-out svg.ce-svg') + ' 张');
  const text = doc.getElementById('ce-out').textContent || '';
  check('给出了 E-value 与平衡结论', /E-value/.test(text) && /平衡/.test(text));
  check('方法依据可展开', q('#ce-out details.ce-method') === 1);
  check('无脚本错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const bad = out.filter((x) => !x).length;
  console.log(bad ? '\n失败 ' + bad + ' 项' : '\n全部通过');
  process.exit(bad ? 1 : 0);
})();
