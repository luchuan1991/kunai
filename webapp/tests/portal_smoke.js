/* 门户页（/portal.html）冒烟：匿名可看、登录遮罩可用、方案卡来自后端。
 *
 * 运行：node webapp/tests/portal_smoke.js http://127.0.0.1:8000
 * 注意：这里**不真的注册**，只验证表单能提交并给出错误（避免污染账号库）；
 * 注册/登录的正向路径由 tests/test_agent_api.py 用临时库验证。
 */
'use strict';
const path = require('path');
const { JSDOM, VirtualConsole } = require(process.env.JSDOM_PATH || 'jsdom');

const BASE = process.argv[2] || 'http://127.0.0.1:8000';
const STATIC = path.resolve(__dirname, '..', 'static');

(async () => {
  const vc = new VirtualConsole();
  const errors = [];
  vc.on('jsdomError', (e) => { if (!/scrollTo|Not implemented/.test(e.message)) errors.push(e.message); });
  const dom = await JSDOM.fromFile(path.join(STATIC, 'portal.html'), {
    url: BASE + '/portal.html',
    runScripts: 'dangerously',
    resources: 'usable',
    pretendToBeVisual: true,
    virtualConsole: vc,
    beforeParse(win) {
      win.fetch = (u, o) => fetch(new URL(u, BASE).href, o);
    },
  });
  const doc = dom.window.document;
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const out = [];
  const check = (n, ok, d) => {
    out.push(ok);
    console.log((ok ? '  ok   ' : '  FAIL ') + n + (d ? '  → ' + d : ''));
  };
  const waitFor = async (fn, ms) => {
    const end = Date.now() + (ms || 3000);
    while (Date.now() < end) { if (fn()) return true; await sleep(120); }
    return false;
  };

  console.log('[portal] ' + BASE);
  check('首屏标题', /交一个研究问题/.test(doc.querySelector('h1').textContent || ''));
  check('能力卡 6 张', doc.querySelectorAll('#features .cards article').length === 6);
  check('工作流三段', doc.querySelectorAll('#workflow .flowstep').length === 3);
  check('登录遮罩默认隐藏', doc.getElementById('modal').hidden === true);

  const plans = await waitFor(() => doc.querySelectorAll('#plan-cards .plan').length > 0, 4000);
  check('方案卡来自后端', plans, doc.querySelectorAll('#plan-cards .plan').length + ' 张');
  check('方案卡有算力行', /算力/.test(doc.getElementById('plan-cards').textContent || ''));

  doc.getElementById('btn-login').click();
  await sleep(80);
  check('点登录弹出遮罩', doc.getElementById('modal').hidden === false);
  check('默认落在登录页签', doc.getElementById('form-login').hidden === false);

  doc.querySelector('.tab[data-tab=register]').click();
  await sleep(60);
  check('可切到注册', doc.getElementById('form-register').hidden === false);

  // 提交一个非法手机号：必须给出后端错误文案，而不是静默成功
  const reg = doc.getElementById('form-register');
  reg.querySelector('input[name=phone]').value = '13800000001';
  reg.querySelector('input[name=password]').value = '123';
  reg.dispatchEvent(new dom.window.Event('submit', { bubbles: true, cancelable: true }));
  const gotErr = await waitFor(() => /口令|手机号|已注册/.test(doc.getElementById('form-err').textContent || ''), 4000);
  check('注册校验错误可见', gotErr, doc.getElementById('form-err').textContent);

  check('无 JS 报错', errors.length === 0, errors.slice(0, 2).join(' | '));
  const ok = out.filter(Boolean).length;
  console.log(`[portal] ${ok}/${out.length} 通过`);
  try { dom.window.close(); } catch (e) { /* 忽略 */ }
  process.exit(ok === out.length ? 0 : 1);
})().catch((e) => {
  console.error('  FAIL 冒烟脚本异常：', e && e.stack);
  process.exit(1);
});
