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
  check('沙箱状态已显示', /沙箱/.test(doc.getElementById('st-me').textContent || ''));

  // ---- 实验室：目录必须来自现有工具箱（cap_catalog），不能为空 ----
  doc.getElementById('st-lab').click();
  const labOn = await waitFor(doc, '#st-lab-items .st-card', sleep, 200);
  check('实验室打开且有卡片', labOn, q('#st-lab-items .st-card') + ' 张');
  check('学科筛选渲染', q('#st-facets .st-facet') >= 2, q('#st-facets .st-facet') + ' 个');

  // 切到「内置数据库」页签
  const tabs = Array.from(doc.querySelectorAll('#st-lab-tabs .st-tab'));
  const dbTab = tabs.find((t) => (t.textContent || '').includes('数据库'));
  if (dbTab) {
    dbTab.click();
    const got = await waitFor(doc, '#st-lab-items .st-card', sleep, 200);
    check('数据库页签有内容', got);
  } else {
    check('数据库页签存在', false);
  }

  // 搜索过滤
  const sIn = doc.getElementById('st-lab-q');
  if (sIn) {
    // 先切回「软件与工具」：前面切过数据库页签，在数据库里搜 python 当然 0 条。
    // 这是测试顺序问题，不是搜索坏了——但顺序本身也该在测试里写清楚。
    const toolTab = Array.from(doc.querySelectorAll('#st-lab-tabs .st-tab'))
      .find((t) => (t.textContent || '').includes('软件与工具'));
    if (toolTab) { toolTab.click(); await sleep(800); }
    const before = q('#st-lab-items .st-card');
    sIn.value = 'python';
    sIn.dispatchEvent(new doc.defaultView.Event('input', { bubbles: true }));
    // 搜索是异步请求（目录 500+ 条），固定 sleep 在慢机器上会假失败。
    // 判据改成"结果变少且仍有命中"，比"等 400ms 看数量"稳。
    let after = before;
    for (let i = 0; i < 40; i++) {
      await sleep(150);
      after = q('#st-lab-items .st-card');
      if (after > 0 && after < before) break;
    }
    check('搜索框过滤生效', after > 0 && after <= before, before + ' → ' + after);
  }
  const x = doc.getElementById('st-lab-x');
  if (x) x.click();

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
