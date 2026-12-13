/* 科研智能体工作台（#/studio）冒烟测试。
 *
 * 运行（两种口径都要能跑，因为默认强制登录）：
 *   KUNAI_SESSION_TOKEN=<登录后的 token> node webapp/tests/studio_smoke.js http://127.0.0.1:8000
 *   # 或者起服务时设 KUNAI_REQUIRE_LOGIN=0，不带 token 直接跑
 *
 * 后端侧的数字口径由 tests/test_agent_api.py 盯着；这里只管「页面真的渲染出来了」。
 */
'use strict';
const { loadPage, waitFor } = require('./_page');

const BASE = process.argv[2] || 'http://127.0.0.1:8000';
const TOKEN = process.env.KUNAI_SESSION_TOKEN || '';

/* 带登录态加载：把 token 放进每个请求头。jsdom 不共享浏览器 cookie jar，
 * 用 Authorization 头最稳（后端两种都认）。 */
async function loadAuthed() {
  const path = require('path');
  const { JSDOM, VirtualConsole } = require(process.env.JSDOM_PATH || 'jsdom');
  const STATIC = path.resolve(__dirname, '..', 'static');
  const vc = new VirtualConsole();
  const errors = [];
  vc.on('jsdomError', (e) => {
    if (!/scrollTo|Not implemented/.test(e.message)) errors.push(e.message);
  });
  const dom = await JSDOM.fromFile(path.join(STATIC, 'index.html'), {
    url: BASE + '/#/studio', runScripts: 'dangerously', resources: 'usable',
    pretendToBeVisual: true, virtualConsole: vc,
    beforeParse(win) {
      win.fetch = (u, o) => {
        const opt = Object.assign({}, o || {});
        if (TOKEN) opt.headers = Object.assign({}, opt.headers || {}, { Authorization: 'Bearer ' + TOKEN });
        return fetch(new URL(u, BASE).href, opt);
      };
      if (!win.matchMedia) {
        win.matchMedia = () => ({ matches: false, media: '', addListener() {}, removeListener() {},
          addEventListener() {}, removeEventListener() {}, dispatchEvent() { return false; } });
      }
    },
  });
  return { dom, doc: dom.window.document, errors,
    sleep: (ms) => new Promise((r) => setTimeout(r, ms)) };
}

(async () => {
  console.log('[studio] ' + BASE + (TOKEN ? '（带登录态）' : '（匿名）'));
  const { doc, errors, sleep } = TOKEN
    ? await loadAuthed()
    : await loadPage(BASE, '#/studio');
  const out = [];
  const check = (n, ok, d) => {
    out.push(ok);
    console.log((ok ? '  ok   ' : '  FAIL ') + n + (d ? '  → ' + d : ''));
  };
  const q = (s) => doc.querySelectorAll(s).length;

  check('工作台挂载', await waitFor(doc, '#st-prompt', sleep, 240));
  check('侧栏任务列表容器就位', !!doc.getElementById('st-tasks'));
  // 侧栏底部现在显示本机设备与算力（local·CPU / GPU…），不再写「沙箱」
  const meTxt = (doc.getElementById('st-me') || {}).textContent || '';
  check('环境信息已显示', /CPU|GPU|NPU|local/i.test(meTxt), meTxt.trim().slice(0, 40));

  // ---- 「技能市场」按钮：原来的实验室抽屉已下线，改为直接跳技能市场 ----
  doc.getElementById('st-lab').click();
  await sleep(700);
  check('点「技能市场」跳到市场页', (doc.defaultView.location.hash || '').indexOf('#/market') === 0,
    doc.defaultView.location.hash);
  doc.defaultView.location.hash = '#/studio';
  await sleep(1200);

  // ---- 任务抽屉：窄屏时任务列表收进左侧抽屉 ----
  const dr = doc.getElementById('st-drawer');
  if (dr) {
    dr.click();
    await sleep(400);
    check('任务抽屉可打开', doc.getElementById('st-mask').hidden === false);
    doc.getElementById('st-mask').click();
    await sleep(300);
    check('点遮罩可关闭抽屉', doc.getElementById('st-mask').hidden === true);
  } else {
    check('任务抽屉按钮存在', false);
  }

  // ---- 发起任务 → 轨迹 → 产物 ----
  const ta = doc.getElementById('st-prompt');
  ta.value = '请做统计分析并画一张图';
  doc.getElementById('st-go').click();
  const stepsAppeared = await waitFor(doc, '#st-steps .st-step', sleep, 260);
  check('任务创建后出现执行轨迹', stepsAppeared, q('#st-steps .st-step') + ' 步');

  const doneish = await (async () => {
    for (let i = 0; i < 60; i++) {
      const arts = q('#st-arts .st-art');
      if (arts > 0) return true;
      await sleep(1000);
    }
    return false;
  })();
  check('产物卡片出现', doneish, q('#st-arts .st-art') + ' 个');
  check('状态标签不是排队中', !/排队中/.test((doc.getElementById('st-state') || {}).textContent || ''));

  // 点步骤看审计面板
  const step = doc.querySelector('#st-steps .st-step');
  if (step) {
    step.click();
    const audit = await waitFor(doc, '#st-audit-wrap .st-audit', sleep, 60);
    check('步骤审计面板可展开', audit);
    check('审计含输入哈希', /输入哈希/.test((doc.getElementById('st-audit-wrap') || {}).textContent || ''));
  }

  const bad = (errors || []).filter((e) => !/scrollTo|Not implemented/.test(e));
  check('无 JS 报错', bad.length === 0, bad.slice(0, 2).join(' | '));

  const ok = out.filter(Boolean).length;
  console.log(`[studio] ${ok}/${out.length} 通过`);
  process.exit(ok === out.length ? 0 : 1);
})().catch((e) => {
  console.error('  FAIL 冒烟脚本异常：', e && e.message);
  process.exit(1);
});
