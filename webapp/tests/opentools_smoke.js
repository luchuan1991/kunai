/* 工具开放平台（#/opentools）冒烟：页签、卡片、管理员表格、用户组。
 *
 * 运行：KUNAI_SESSION_TOKEN=<token> node webapp/tests/opentools_smoke.js http://127.0.0.1:8000
 * 后端规则由 tests/test_tool_platform.py 盯着；这里只管"页面真的渲染出来了"。
 */
'use strict';
const path = require('path');
const { JSDOM, VirtualConsole } = require(process.env.JSDOM_PATH || 'jsdom');

const BASE = process.argv[2] || 'http://127.0.0.1:8000';
const TOKEN = process.env.KUNAI_SESSION_TOKEN || '';
const STATIC = path.resolve(__dirname, '..', 'static');

/* 管理员页面：没有令牌时后端只会返回未登录，页面挂载不上。
 * 这种情况按「跳过」处理并返回 0，而不是报失败——否则每次没带令牌跑全套都会红。 */
if (!TOKEN) {
  console.log('[opentools] 跳过：未设置 KUNAI_SESSION_TOKEN（管理员接口）');
  process.exit(0);
}

(async () => {
  const vc = new VirtualConsole();
  const errors = [];
  vc.on('jsdomError', (e) => {
    if (!/scrollTo|Not implemented|EventSource/.test(e.message)) errors.push(e.message);
  });
  const dom = await JSDOM.fromFile(path.join(STATIC, 'index.html'), {
    url: BASE + '/#/opentools', runScripts: 'dangerously', resources: 'usable',
    pretendToBeVisual: true, virtualConsole: vc,
    beforeParse(win) {
      win.fetch = (u, o) => {
        const opt = Object.assign({}, o || {});
        if (TOKEN) opt.headers = Object.assign({}, opt.headers || {}, { Authorization: 'Bearer ' + TOKEN });
        return fetch(new URL(u, BASE).href, opt);
      };
      if (!win.matchMedia) {
        win.matchMedia = () => ({ matches: false, addListener() {}, removeListener() {},
          addEventListener() {}, removeEventListener() {} });
      }
    },
  });
  const doc = dom.window.document;
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const waitFor = async (fn, ms) => {
    const end = Date.now() + (ms || 12000);
    while (Date.now() < end) { if (fn()) return true; await sleep(200); }
    return false;
  };
  const out = [];
  const check = (n, ok, d) => {
    out.push(ok);
    console.log((ok ? '  ok   ' : '  FAIL ') + n + (d ? '  → ' + d : ''));
  };

  console.log('[opentools] ' + BASE);
  /* 页面已换成 ot2 骨架（原来的 ot-* 类名整体改名）：
   * 根节点 .ot2、页签 .ot2-tab、卡片 .ot2-card、管理行 .ot2-tr。 */
  check('页面挂载', await waitFor(() => doc.querySelector('.ot2'), 20000));
  check('页签至少 5 个（管理员）',
    doc.querySelectorAll('.ot2-tab').length >= 5, doc.querySelectorAll('.ot2-tab').length + ' 个');
  await waitFor(() => doc.querySelectorAll('.ot2-card, .ot2-row').length > 0, 15000);
  const cardN = doc.querySelectorAll('.ot2-card').length;
  check('工具卡片渲染', cardN > 0, cardN + ' 张');
  const txt = doc.getElementById('ot-body').textContent || '';
  check('显示可见性标签', /指定用户组|所有人|可见/.test(txt));

  // 切到「工具管理」
  const tabs = Array.from(doc.querySelectorAll('.ot2-tab'));
  const mg = tabs.find((t) => (t.textContent || '').includes('工具管理'));
  if (mg) {
    mg.click();
    check('管理表格渲染', await waitFor(() => doc.querySelectorAll('.ot2-tr').length > 0, 8000),
      doc.querySelectorAll('.ot2-tr').length + ' 行');
    check('管理表格有操作按钮', doc.querySelectorAll('[data-vis]').length > 0);
  } else {
    check('有「工具管理」页签', false, tabs.map((t) => t.textContent).join('/'));
  }

  // 切到「用户组」
  const gt = Array.from(doc.querySelectorAll('.ot2-tab')).find((t) => (t.textContent || '').includes('用户组'));
  if (gt) {
    gt.click();
    const gotG = await waitFor(() => doc.querySelectorAll('.ot2-form, .ot2-members, .ot2-sec').length > 0
      && /用户组|成员/.test(doc.getElementById('ot-body').textContent || ''), 6000);
    check('用户组面板渲染', gotG);
  } else {
    check('有「用户组」页签', false);
  }

  // 点详情（卡片上的「更多」入口在部分视图里不存在，缺了按跳过处理）
  const at = Array.from(doc.querySelectorAll('.ot2-tab')).find((t) => (t.textContent || '').includes('全部'));
  if (at) { at.click(); await sleep(600); }
  const more = doc.querySelector('.ot2-more');
  if (more) {
    more.click();
    check('详情弹窗打开', await waitFor(() => {
      const m = doc.getElementById('ot-modal');
      return m && !m.hidden;
    }, 6000));
    const md = doc.getElementById('ot-modal');
    check('详情含可见性说明', /可见性/.test(md.textContent || ''));
  } else {
    check('存在详情入口（当前无卡片时跳过）', cardN === 0, '');
  }

  check('无 JS 报错', errors.length === 0, errors.slice(0, 2).join(' | '));
  const ok = out.filter(Boolean).length;
  console.log(`[opentools] ${ok}/${out.length} 通过`);
  try { dom.window.close(); } catch (e) { /* 忽略 */ }
  process.exit(ok === out.length ? 0 : 1);
})().catch((e) => {
  console.error('  FAIL 冒烟异常：', e && e.message);
  process.exit(1);
});
