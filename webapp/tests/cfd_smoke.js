/* CFD 数值校核页（#/cfd）冒烟：三个页签各走一遍「载入示例 → 计算 → 出结果」。
 *
 * 运行：node webapp/tests/cfd_smoke.js http://127.0.0.1:8000
 * 数值口径由 tests/test_cfd_num.py 盯着，这里只验结构。
 */
'use strict';
const { loadPage, waitFor } = require('./_page');

const BASE = process.argv[2] || 'http://127.0.0.1:8000';

(async () => {
  const { doc, errors, sleep } = await loadPage(BASE, '#/cfd');
  const out = [];
  const check = (n, ok, d) => {
    out.push(ok);
    console.log((ok ? '  ok   ' : '  FAIL ') + n + (d ? '  → ' + d : ''));
  };
  const q = (s) => doc.querySelectorAll(s).length;

  check('页面挂载', await waitFor(doc, '#cf-tabs button[data-m]', sleep, 240));
  check('三个页签', q('#cf-tabs button[data-m]') === 3, q('#cf-tabs button[data-m]') + ' 个');
  check('网格表默认三行', q('#cf-grids tbody tr') === 3, q('#cf-grids tbody tr') + ' 行');

  /* ① GCI */
  doc.getElementById('cf-demo').click();
  const filled = await waitFor(doc, '#cf-grids tbody input[data-k="value"]', sleep, 40);
  await sleep(400);
  check('示例填进网格表', filled
    && (doc.querySelector('#cf-grids tbody input[data-k="value"]') || {}).value, '');
  doc.getElementById('cf-run').click();
  const gciOk = await waitFor(doc, '#cf-out .cf-kpi', sleep, 160);
  check('GCI 算出 KPI', gciOk);
  check('GCI 四项 KPI', q('#cf-out .cf-kpi > div') === 4, q('#cf-out .cf-kpi > div') + ' 项');
  check('给出通过/未通过结论', q('#cf-out .cf-verdict') === 1,
    (doc.querySelector('#cf-out .cf-verdict') || {}).textContent);
  check('画出外推图', q('#cf-out svg.cf-svg') >= 1);
  check('逐对加密表两行', q('#cf-out .cf-tbl2 tbody tr') === 2, q('#cf-out .cf-tbl2 tbody tr') + ' 行');

  /* ② y+ */
  doc.querySelector('#cf-tabs button[data-m="yplus"]').click();
  await sleep(250);
  check('切到 y+ 后旧结果清空', q('#cf-out .cf-kpi') === 0);
  doc.getElementById('cf-demo').click();
  await sleep(500);
  doc.getElementById('cf-run').click();
  const yOk = await waitFor(doc, '#cf-out .cf-kpi', sleep, 120);
  check('y+ 算出 KPI', yOk);
  const ytxt = (doc.getElementById('cf-out').textContent || '');
  check('给出壁面处理建议', /解析到壁面|壁面函数|缓冲层|过渡区/.test(ytxt));
  check('提示了实际 y+ 的核验方法', /后处理|实际 y\+/.test(ytxt));

  /* ③ POD / DMD */
  doc.querySelector('#cf-tabs button[data-m="modal"]').click();
  await sleep(250);
  doc.getElementById('cf-demo').click();
  await sleep(700);
  check('示例把快照填进文本框', (doc.getElementById('cf-csv').value || '').length > 500);
  doc.getElementById('cf-run').click();
  const mOk = await waitFor(doc, '#cf-out .cf-kpi', sleep, 160);
  check('POD/DMD 算出 KPI', mOk);
  await sleep(300);
  check('POD 能量谱画了柱状', q('#cf-out svg.cf-svg rect') >= 8, q('#cf-out svg.cf-svg rect') + ' 根');
  check('DMD 模态表有行', q('#cf-out .cf-tbl2 tbody tr') >= 3, q('#cf-out .cf-tbl2 tbody tr') + ' 行');
  check('标出了主导频率', /主导频率/.test(doc.getElementById('cf-out').textContent || ''));
  check('无脚本错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const bad = out.filter((x) => !x).length;
  console.log(bad ? '\n失败 ' + bad + ' 项' : '\n全部通过');
  process.exit(bad ? 1 : 0);
})();
