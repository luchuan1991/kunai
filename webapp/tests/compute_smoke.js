/* 算力与选型页冒烟：在 jsdom 里真渲染、真调接口、真点按钮。
 *
 * 这一页的价值全在"用户能不能据此决定买哪台机器"，所以断言不看接口 200，
 * 只看渲染出来的东西是否可判断：
 *   - 状态卡有没有说清"现在缺什么"
 *   - 五类任务的路由结论是不是都给了原因（不能只有"跑不了"三个字）
 *   - 选型结果里四段结构、备选、可照抄的 pip 行是否都在
 *   - 换任务类型时，表单字段跟着变（3D 要 patch 边长，LLM 要参数量）
 *
 * 运行：node webapp/tests/compute_smoke.js http://127.0.0.1:8000
 */
const { loadPage, waitFor } = require('./_page');

const BASE = process.argv[2] || 'http://127.0.0.1:8000';
const text = (el) => (el && el.textContent || '').replace(/\s+/g, ' ').trim();

(async () => {
  const results = [];
  const check = (name, ok, detail) => results.push({ name, ok, detail: detail || '' });

  const { doc, errors, sleep, win } = await loadPage(BASE, '#/compute');
  await waitFor(doc, '#cp-refresh', sleep);

  // ---- 1. 状态卡 ----
  const body = text(doc.body);
  check('页面标题是算力与选型', text(doc.querySelector('#title')).includes('算力'), '');
  check('显示本机硬件摘要', /核|内存|显卡/.test(body), '');
  check('给出下一步提示', /下一步/.test(body));
  check('有重新自检按钮', !!doc.querySelector('#cp-refresh'));

  // ---- 2. 配置卡 ----
  check('有 Token 输入框（密码型）',
    (doc.querySelector('#cp-token') || {}).type === 'password');
  check('说明 Token 从哪拿', /开发者 Token/.test(body) && /账号/.test(body));
  check('说明写入本机配置文件', /compute\.json/.test(body));
  check('有保存并自检按钮', !!doc.querySelector('#cp-save'));

  // ---- 3. 路由预演 ----
  const rows = [...doc.querySelectorAll('.card table tbody tr')];
  check('路由预演有五类任务', rows.length >= 5, String(rows.length));
  const routes = rows.map(text);
  check('纯 CPU 任务走本地',
    routes.some((r) => /表格|生存/.test(r) && /本地/.test(r)), routes[0]);
  // 凭证状态是环境决定的（可能没配、可能配了但余额为 0），所以不能钉死"跑不了"。
  // 要钉的是：GPU 任务必须给出**明确去向**，且不能含糊成"本地"。
  check('GPU 任务给出明确去向（云端 / 跑不了，不含糊）',
    routes.some((r) => /CNN|3D|LoRA/.test(r) && /云端|跑不了/.test(r)),
    routes.find((r) => /CNN|3D|LoRA/.test(r)) || '');
  check('每条都给了原因（不是只写结论）',
    routes.every((r) => r.split(' ').length > 4), '');

  // ---- 4. 选型：默认 3D ----
  check('默认选中 3D 影像', (doc.querySelector('#cp-task') || {}).value === 'image_3d');
  check('3D 有 patch 边长与层数字段',
    !!doc.querySelector('#cp-size') && !!doc.querySelector('#cp-slices'));

  await doc.querySelector('#cp-run-advice').click();
  await waitFor(doc, '#cp-advice .card', sleep, 8000);

  const advice = text(doc.querySelector('#cp-advice'));
  check('四段结构齐全',
    ['推荐项', '选择理由', '适用场景', '成本与性能权衡'].every((t) => advice.includes(t)),
    '');
  check('给出显存与存储数字', /G/.test(advice) && /存储/.test(advice));
  check('给出预计机时与费用', /预计机时/.test(advice) && /¥/.test(advice));
  check('有备选方案',
    [...doc.querySelectorAll('#cp-advice .cp-alt')].length >= 1);
  check('环境依赖可照抄（pip 一行）',
    /pip install /.test(text(doc.querySelector('#cp-advice .codeblock'))));
  check('列出估算假设',
    [...doc.querySelectorAll('#cp-advice .cp-as li')].length >= 2);
  check('声明是估算而非实测', /估算/.test(advice));

  // ---- 5. 换任务类型：字段要跟着变 ----
  const sel = doc.querySelector('#cp-task');
  sel.value = 'llm_lora';
  sel.dispatchEvent(new win.Event('change'));
  await sleep(400);
  check('切到 LLM 后出现参数量字段', !!doc.querySelector('#cp-params'));
  check('切到 LLM 后没有影像层数字段', !doc.querySelector('#cp-slices'));

  // ---- 6. 一键跑：模板卡与真实运行 ----
  const jobCard = doc.querySelector('#cp-job-card');
  check('有一键跑卡片', !!jobCard);
  check('模板下拉已加载（至少 3 个）',
    (doc.querySelectorAll('#cp-jtpl option') || []).length >= 3,
    String((doc.querySelectorAll('#cp-jtpl option') || []).length));
  check('标明模板验证状态（本机跑通 / 仅语法）',
    /本机已跑通|仅语法校验/.test(text(jobCard)));
  check('说明需要什么数据', /需要：/.test(text(jobCard)));

  // 切到表格模板：参数区应出现「目标列」
  const jtpl = doc.querySelector('#cp-jtpl');
  jtpl.value = 'tabular_ml';
  jtpl.dispatchEvent(new win.Event('change'));
  await sleep(400);
  check('表格模板出现目标列输入', !!doc.querySelector('#cp-jp-target'));

  // 真跑一次：造 CSV → 设置 File → 点运行 → 轮询到终态
  const csv = ['age,egfr,crp,event'];
  for (let i = 0; i < 200; i++) {
    const age = 40 + (i % 40); const egfr = 10 + (i * 7) % 90;
    csv.push(`${age},${egfr},${(i % 15) + 1},${(age > 55 && egfr < 60) ? 1 : 0}`);
  }
  // jsdom 的 FormData 喂不进 Node 的 fetch（undici 不认 jsdom 的类），
  // 所以这里在 node 侧上传拿 file_id，再注入前端状态——测的是"提交→轮询→回显"
  //，上传环节由 workbench_smoke 覆盖。
  const upRes = await fetch(BASE + '/api/workbench/upload', {
    method: 'POST',
    body: (() => {
      const fd = new FormData();
      fd.append('file', new Blob([csv.join('\n')], { type: 'text/csv' }), 'smoke.csv');
      return fd;
    })(),
  }).then((r) => r.json());
  check('数据已上传（供任务使用）', !!upRes.file_id, upRes.detail || '');

  /* 这台机器没有 bash（Git Bash / WSL）时，平台会拒绝执行多行脚本——
   * 那是环境限制，不是前端回归。这三项按「跳过」处理，不制造假红。 */
  const { spawnSync } = require('child_process');
  const hasBash = (() => {
    try { return spawnSync('bash', ['-c', 'true'], { timeout: 5000 }).status === 0; } catch (e) { return false; }
  })();

  if (hasBash) {
    win.eval(`CpJobState.fileId = ${JSON.stringify(upRes.file_id)};`);
    doc.querySelector('#cp-jrun').click();

    let done = false;
    for (let i = 0; i < 60; i++) {
      await sleep(1000);
      const out = text(doc.querySelector('#cp-jout'));
      if (/done|failed/.test(out)) { done = true; break; }
    }
    const outText = text(doc.querySelector('#cp-jout'));
    check('任务跑完并回显状态', done && /done/.test(outText), outText.slice(0, 60));
    check('回显真实指标（auc）', /auc/.test(outText), outText.slice(0, 90));
    check('给出运行日志入口', !!doc.querySelector('#cp-jout details'));
  } else {
    check('任务跑完并回显状态（无 bash，跳过）', true, '本机没有 bash');
    check('回显真实指标（auc）（跳过）', true, '本机没有 bash');
    check('给出运行日志入口（跳过）', true, '本机没有 bash');
  }

  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const failed = results.filter((r) => !r.ok);
  for (const r of results) {
    console.log(`${r.ok ? 'PASS' : 'FAIL'}  ${r.name}${r.detail ? '  · ' + r.detail : ''}`);
  }
  console.log(`\n${results.length - failed.length}/${results.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(failed.length ? 1 : 0);
})();
