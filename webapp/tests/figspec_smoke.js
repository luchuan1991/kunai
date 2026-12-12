/* 投稿图表体检页（#/figspec）冒烟：期刊规格 → 字号缩水判定 → 配色可辨性。
 *
 * 运行：node webapp/tests/figspec_smoke.js http://127.0.0.1:8000
 * 图片体检（上传）由 tests/test_fig_spec.py 里的 audit 用例覆盖。
 */
'use strict';
const { loadPage, waitFor } = require('./_page');

const BASE = process.argv[2] || 'http://127.0.0.1:8000';

(async () => {
  const { doc, errors, sleep } = await loadPage(BASE, '#/figspec');
  const out = [];
  const check = (n, ok, d) => {
    out.push(ok);
    console.log((ok ? '  ok   ' : '  FAIL ') + n + (d ? '  → ' + d : ''));
  };
  const q = (s) => doc.querySelectorAll(s).length;

  check('页面挂载', await waitFor(doc, '#fs-journal option', sleep, 240));
  check('期刊下拉八个选项', q('#fs-journal option') === 8, q('#fs-journal option') + ' 个');

  doc.getElementById('fs-demo').click();
  await sleep(500);
  check('示例填进画布参数', doc.getElementById('fs-canvas').value === '3000',
    doc.getElementById('fs-canvas').value);

  doc.getElementById('fs-run').click();
  const ok = await waitFor(doc, '#fs-out .fs-kpi', sleep, 160);
  check('算出规格 KPI', ok);
  check('KPI 四项', q('#fs-out .fs-kpi > div') === 4, q('#fs-out .fs-kpi > div') + ' 项');
  const txt = doc.getElementById('fs-out').textContent || '';
  check('判出字号缩水', /4\.2 pt|缩水/.test(txt));
  check('结论条为不合格', q('#fs-out .fs-verdict.bad') === 1,
    (doc.querySelector('#fs-out .fs-verdict') || {}).textContent);
  check('逐项检查列表有内容', q('#fs-out .fs-checks li') >= 4, q('#fs-out .fs-checks li') + ' 条');

  /* 配色：Nature 8 色 */
  doc.querySelector('[data-pal="nature8"]').click();
  const pOk = await waitFor(doc, '#fs-pout .fs-kpi', sleep, 160);
  check('配色检查跑出 KPI', pOk);
  check('四行色板（原始 + 三种色盲）', q('#fs-pout .fs-pal > div') === 4, q('#fs-pout .fs-pal > div') + ' 行');
  check('每行 8 个色块', q('#fs-pout .fs-pal > div:first-child .fs-sw span') === 8,
    q('#fs-pout .fs-pal > div:first-child .fs-sw span') + ' 个');
  check('列出最易混的色对', q('#fs-pout .fs-tbl tbody tr') >= 3, q('#fs-pout .fs-tbl tbody tr') + ' 行');

  /* 红/绿反面例子：色盲后必须判不合格 */
  doc.querySelector('[data-pal="redgreen"]').click();
  await sleep(900);
  const rtxt = doc.getElementById('fs-pout').textContent || '';
  check('红绿对在色盲下被判不合格', /色盲读者分不开|分不开/.test(rtxt) || q('#fs-pout .fs-checks li.bad') >= 1);
  /* 与 precheck 的分工：本页不该再出现文件上传，且要指回投稿交付线 */
  check('没有重复的图片上传控件', q('#fs-file') === 0 && q('#fs-pick') === 0);
  check('指回投稿交付线的 precheck',
    /投稿素材体检/.test(doc.body.textContent || '')
    && !!doc.querySelector('a[href="#/line/serving"]'));
  check('无脚本错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const bad = out.filter((x) => !x).length;
  console.log(bad ? '\n失败 ' + bad + ' 项' : '\n全部通过');
  process.exit(bad ? 1 : 0);
})();
