/* 多组学智能融合页（#/omics）冒烟：示例数据 → 分型 → 融合预测 两条链路走通。
 *
 * 运行：node webapp/tests/omics_fusion_smoke.js http://127.0.0.1:8000
 */
'use strict';
const { loadPage, waitFor } = require('./_page');

const BASE = process.argv[2] || 'http://127.0.0.1:8000';

(async () => {
  const { doc, errors, sleep } = await loadPage(BASE, '#/omics');
  const out = [];
  const check = (n, ok, d) => {
    out.push(ok);
    console.log((ok ? '  ok   ' : '  FAIL ') + n + (d ? '  → ' + d : ''));
  };
  const q = (s) => doc.querySelectorAll(s).length;

  check('页面挂载', await waitFor(doc, '#of-slots .of-slot', sleep, 60));
  check('三个组学槽', q('#of-slots .of-slot') === 3, q('#of-slots .of-slot') + ' 个');
  check('两个任务页签', q('#of-tabs button[data-t]') === 2);

  /* 分型 */
  doc.getElementById('of-demo').click();
  await sleep(150);
  doc.getElementById('of-run').click();
  const clusterOk = await waitFor(doc, '#of-out .of-kpi', sleep, 120);
  check('示例数据跑出分型 KPI', clusterOk);
  check('KPI 四项齐全', q('#of-out .of-kpi > div') === 4, q('#of-out .of-kpi > div') + ' 项');
  check('画出谱嵌入散点', q('#of-out svg.of-svg circle') >= 100, q('#of-out svg.of-svg circle') + ' 个点');
  check('单组学对比表有 3 行 + 融合行', q('#of-out .of-tbl tbody tr') === 4,
    q('#of-out .of-tbl tbody tr') + ' 行');

  /* 预测 */
  doc.querySelector('#of-tabs button[data-t="predict"]').click();
  await sleep(200);
  check('切任务后旧结果已清空', q('#of-out .of-kpi') === 0);
  doc.getElementById('of-run').click();
  const predOk = await waitFor(doc, '#of-out [data-task="predict"]', sleep, 120);
  check('示例数据跑出融合预测', predOk);
  await sleep(300);
  const text = doc.getElementById('of-out').textContent || '';
  check('三条路线的 AUC 都写出来了', (text.match(/早期融合|中期融合|晚期融合/g) || []).length >= 3);
  check('缺失组学表三行', (text.match(/去掉/g) || []).length >= 3);
  check('方法依据可展开', q('#of-out details.of-method') === 1);
  check('无脚本错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const bad = out.filter((x) => !x).length;
  console.log(bad ? '\n失败 ' + bad + ' 项' : '\n全部通过');
  process.exit(bad ? 1 : 0);
})();
