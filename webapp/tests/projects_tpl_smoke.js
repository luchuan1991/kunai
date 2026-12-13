/* 研究方案页（#/projects）模板库冒烟：类型筛选、模板列表、详情三栏齐全。
 *
 * 运行：node webapp/tests/projects_tpl_smoke.js http://127.0.0.1:8000
 * 需要 jsdom：JSDOM_PATH=<node_modules/jsdom 路径> node ...
 * 真正落盘（方案说明.md）由 tests/test_solution_templates.py 盯着。
 */
'use strict';
const { loadPage, waitFor } = require('./_page');

const BASE = process.argv[2] || 'http://127.0.0.1:8000';
const PROJECT_IMG_TPL = 3;      // 医学影像与组学：诊断 / 影像机制 / 机制验证（问诊评估已归「AI 评估与治理」）
const PROJECT_BIO_TPL = 4;      // 生物力学与仿真：有限元 / CFD / 内固定 / 数字化口腔

(async () => {
  const { doc, errors, sleep } = await loadPage(BASE, '#/projects');
  const out = [];
  const check = (n, ok, d) => {
    out.push(ok);
    console.log((ok ? '  ok   ' : '  FAIL ') + n + (d ? '  → ' + d : ''));
  };
  const q = (s) => doc.querySelectorAll(s).length;
  // 版式：左「类型」栏 + 中「模板列表」+ 右「详情」。一次只展开一个模板，
  // 所以阶段/参数/工具都只在详情报文里出现，不在列表项里重复。
  const TPL = '#pt-list .rp-tpl';

  check('模板库渲染', await waitFor(doc, TPL, sleep, 240));
  const nTpl = q(TPL);
  check('模板齐全（≥ 9 套）', nTpl >= 9, nTpl + ' 个');
  check('类型栏齐全（≥ 4 类）', q('#pt-tabs button[data-cat]') >= 4, q('#pt-tabs button[data-cat]') + ' 个');
  check('默认选中第一个模板', q('#pt-list .rp-tpl.on') === 1, q('#pt-list .rp-tpl.on') + ' 个选中');
  check('详情给出该模板的阶段清单', q('.rp-d-steps li') >= 4, q('.rp-d-steps li') + ' 步');
  check('参数口径以徽标给出', q('.rp-d-params span') >= 3, q('.rp-d-params span') + ' 条');
  check('工具链接可点', q('.rp-d-tools a') >= 1 && /^#\//.test(doc.querySelector('.rp-d-tools a').getAttribute('href')),
    q('.rp-d-tools a') + ' 个');
  check('标注出处', !!doc.querySelector('.rp-d-src'), (doc.querySelector('.rp-d-src') || {}).textContent || '');
  check('有「用这个模板建方案」按钮', !!doc.querySelector('#rp-create'), '');
  check('建好后的四步有说明', q('.rp-d-next span') === 4, q('.rp-d-next span') + ' 步');

  // 换一个模板：详情要跟着换（标题与阶段都变）
  const before = (doc.querySelector('.rp-d-t') || {}).textContent;
  const second = doc.querySelectorAll(TPL)[1];
  if (second) second.click();
  await sleep(150);
  const after = (doc.querySelector('.rp-d-t') || {}).textContent;
  check('点列表项切换详情', !!after && after !== before, before + ' → ' + after);

  doc.querySelector('#pt-tabs button[data-cat="biomech"]').click();
  await sleep(200);
  check('筛「生物力学与仿真」得 ' + PROJECT_BIO_TPL + ' 个', q(TPL) === PROJECT_BIO_TPL, q(TPL) + ' 个');
  doc.querySelector('#pt-tabs button[data-cat="imaging"]').click();
  await sleep(200);
  check('筛「医学影像与组学」得 ' + PROJECT_IMG_TPL + ' 个', q(TPL) === PROJECT_IMG_TPL, q(TPL) + ' 个');
  doc.querySelector('#pt-tabs button[data-cat="all"]').click();
  await sleep(200);
  check('切回全部恢复全量', q(TPL) === nTpl, q(TPL) + ' 个');
  check('我的方案有表体', !!doc.querySelector('#proj-body'));

  check('无脚本错误', errors.length === 0, errors.slice(0, 2).join(' | '));
  const bad = out.filter((x) => !x).length;
  console.log(bad ? '\n失败 ' + bad + ' 项' : '\n全部通过');
  process.exit(bad ? 1 : 0);
})();
