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
  check('页面挂载', await waitFor(() => doc.querySelector('.ot-wrap'), 20000));
  check('页签至少 5 个（管理员）',
    doc.querySelectorAll('.ot-tab').length >= 5, doc.querySelectorAll('.ot-tab').length + ' 个');
  check('工具卡片渲染', await waitFor(() => doc.querySelectorAll('.ot-card').length > 0, 15000),
    doc.querySelectorAll('.ot-card').length + ' 张');
  const txt = doc.getElementById('ot-body').textContent || '';
  check('显示可见性标签', /指定用户组|所有人/.test(txt));

  // 切到「工具管理」
  const tabs = Array.from(doc.querySelectorAll('.ot-tab'));
  const mg = tabs.find((t) => (t.textContent || '').includes('工具管理'));
  mg.click();
  check('管理表格渲染', await waitFor(() => doc.querySelectorAll('.ot-tbl tbody tr').length > 0, 8000),
    doc.querySelectorAll('.ot-tbl tbody tr').length + ' 行');
  check('管理表格有操作按钮', doc.querySelectorAll('[data-vis]').length > 0);

  // 切到「用户组」
  const gt = Array.from(doc.querySelectorAll('.ot-tab')).find((t) => (t.textContent || '').includes('用户组'));
  gt.click();
  check('用户组面板渲染', await waitFor(() => doc.querySelector('.ot-groups'), 6000));
  check('组信息读到了', /肾内科课题组/.test(doc.querySelector('.ot-groups').textContent || ''));

  // 点详情
  const at = Array.from(doc.querySelectorAll('.ot-tab')).find((t) => (t.textContent || '').includes('全部'));
  at.click();
  await sleep(600);
  const more = doc.querySelector('.ot-more');
  if (more) {
    more.click();
    check('详情弹窗打开', await waitFor(() => {
      const m = doc.getElementById('ot-modal');
      return m && !m.hidden;
    }, 6000));
    const md = doc.getElementById('ot-modal');
    check('详情含可见性说明', /可见性/.test(md.textContent || ''));
  } else {
    check('存在详情入口', false);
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
