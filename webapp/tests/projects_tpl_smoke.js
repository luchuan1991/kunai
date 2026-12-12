/* 研究方案页（#/projects）模板区冒烟：九套模板、四类筛选、卡片要素齐全。
 *
 * 运行：node webapp/tests/projects_tpl_smoke.js http://127.0.0.1:8000
 * 真正落盘（方案说明.md）由 tests/test_solution_templates.py 盯着。
 */
'use strict';
const { loadPage, waitFor } = require('./_page');

const BASE = process.argv[2] || 'http://127.0.0.1:8000';
const PROJECT_IMG_TPL = 4;      // 影像与大模型：诊断 / 问诊 / 影像机制 / 机制验证

(async () => {
  const { doc, errors, sleep } = await loadPage(BASE, '#/projects');
  const out = [];
  const check = (n, ok, d) => {
    out.push(ok);
    console.log((ok ? '  ok   ' : '  FAIL ') + n + (d ? '  → ' + d : ''));
  };
  const q = (s) => doc.querySelectorAll(s).length;

  check('模板区渲染', await waitFor(doc, '#pt-list .pt-card', sleep, 240));
  const nCard = q('#pt-list .pt-card');
  check('模板齐全（≥ 9 套）', nCard >= 9, nCard + ' 张');
  check('分类页签齐全（≥ 4 类）', q('#pt-tabs button[data-cat]') >= 4, q('#pt-tabs button[data-cat]') + ' 个');
  check('每张卡都有阶段清单', q('#pt-list .pt-steps li') >= 45, q('#pt-list .pt-steps li') + ' 步');
  check('参数口径以徽标给出', q('#pt-list .pt-chip') >= 30, q('#pt-list .pt-chip') + ' 条');
  check('工具链接可点', q('#pt-list .pt-tools a') >= 12, q('#pt-list .pt-tools a') + ' 个');
  check('每张卡都标注出处', q('#pt-list .pt-src') === nCard, q('#pt-list .pt-src') + ' / ' + nCard);

  doc.querySelector('#pt-tabs button[data-cat="biomech"]').click();
  await sleep(200);
  check('筛「三维重建与生物力学」得 3 张', q('#pt-list .pt-card') === 3, q('#pt-list .pt-card') + ' 张');
  doc.querySelector('#pt-tabs button[data-cat="imaging"]').click();
  await sleep(200);
  const nImg = PROJECT_IMG_TPL;
  check('筛「影像与大模型」得 ' + nImg + ' 张', q('#pt-list .pt-card') === nImg, q('#pt-list .pt-card') + ' 张');
  doc.querySelector('#pt-tabs button[data-cat="all"]').click();
  await sleep(200);
  check('切回全部恢复全量', q('#pt-list .pt-card') === nCard, q('#pt-list .pt-card') + ' 张');
  check('方案表仍在下方', !!doc.querySelector('#proj-body'));

  check('无脚本错误', errors.length === 0, errors.slice(0, 2).join(' | '));
  const bad = out.filter((x) => !x).length;
  console.log(bad ? '\n失败 ' + bad + ' 项' : '\n全部通过');
  process.exit(bad ? 1 : 0);
})();
