/* 门户页（/portal.html）冒烟：匿名可看、机构合作可扫码、登录遮罩可用。
 *
 * 运行：node webapp/tests/portal_smoke.js http://127.0.0.1:8000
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
  // 门户页已改版：标题换成「从研究问题，到可复核的结果」，
  // 原来的 #features / #plan-cards 区块并入 #offer / #platform / #access。
  check('首屏标题', /从研究问题/.test(doc.querySelector('h1').textContent || ''),
    (doc.querySelector('h1').textContent || '').trim());
  // 指标区由脚本按后端计数填充；匿名时数字可能是占位符，
  // 所以这里验「四张指标卡都在」，而不是验具体数字。
  const metricIds = ['m-fig', 'm-stat', 'm-tool', 'm-skill'];
  const missingM = metricIds.filter((id) => !doc.getElementById(id));
  check('能力指标四张', missingM.length === 0, missingM.join(',') || '4 张');
  const wfTxt = ((doc.getElementById('workflow') || {}).textContent || '');
  check('工作流三段', ['描述任务', '平台执行', '收取交付物'].every((k) => wfTxt.includes(k)),
    wfTxt.replace(/\s+/g, ' ').slice(0, 60));
  check('登录遮罩默认隐藏', doc.getElementById('modal').hidden === true);

  const qr = doc.querySelector('#enterprise-zoom img');
  const contact = doc.getElementById('enterprise-wx');
  const policy = await fetch(BASE + '/api/account/signup-policy').then((r) => r.json());
  const wechat = Boolean(policy.wechat_signup);
  const wxForm = doc.getElementById('wechat-login');
  await waitFor(() => doc.getElementById('btn-login').onclick && wxForm.hidden === !wechat);
  check('导航和页脚均可直达机构合作',
    ['header', 'footer'].every((area) => doc.querySelector(area + ' a[href="#enterprise"]')));
  check('机构合作与登录弹窗使用同一个管理员微信',
    contact && contact.textContent.trim() && doc.getElementById('modal').textContent.includes(contact.textContent.trim())
    && qr && qr.src === doc.querySelector('#enterprise-dialog img').src
    && doc.querySelector('#modal img[src="' + qr.getAttribute('src') + '"]') !== null);
  const response = await fetch(qr.src);
  check('未登录可加载微信二维码', response.ok && response.headers.get('content-type') === 'image/png');

  const accTxt = ((doc.getElementById('access') || {}).textContent || '');
  const accessSteps = wechat ? ['微信扫码注册', '确认登录'] : ['联系管理员开通', '登录门户'];
  check('接入四步齐全',
    [...accessSteps, '选择板块', '导出成果'].every((k) => accTxt.includes(k)),
    accTxt.replace(/\s+/g, ' ').slice(0, 80));

  // portal.js 要等 /api/account/me 回来才给按钮挂 onclick，先等它挂上再点
  const loginBtn = doc.getElementById('btn-login');
  for (let i = 0; i < 30 && !loginBtn.onclick; i++) await sleep(150);
  loginBtn.click();
  const opened = await waitFor(() => doc.getElementById('modal').hidden === false, 3000);
  check('点登录弹出遮罩', opened);
  check('默认落在登录页签', doc.getElementById('form-login').hidden === false);

  check('微信注册入口与网站配置一致',
    wxForm.hidden === !wechat && wxForm.method === 'post'
    && wxForm.getAttribute('action') === '/api/account/wechat/start');
  check('微信授权与账号帮助二维码区分显示',
    doc.querySelector('.ab-contact img').hidden === wechat);

  check('无 JS 报错', errors.length === 0, errors.slice(0, 2).join(' | '));
  const ok = out.filter(Boolean).length;
  console.log(`[portal] ${ok}/${out.length} 通过`);
  try { dom.window.close(); } catch (e) { /* 忽略 */ }
  process.exit(ok === out.length ? 0 : 1);
})().catch((e) => {
  console.error('  FAIL 冒烟脚本异常：', e && e.stack);
  process.exit(1);
});
