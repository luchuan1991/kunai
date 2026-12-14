/* jsdom 页面加载的公共入口。
 *
 * 为什么要重试
 * ------------
 * index.html 现在有十几个 script，jsdom 的 resources 加载是并发发起的。连跑几次测试后
 * uvicorn 的单 worker 偶尔会把一批请求拒掉，表现为「所有资源 Could not load」，
 * 页面停在空壳，断言全红 —— 但刷新一下就好了。这是测试环境的问题，不是页面的问题，
 * 所以这里统一重试两次，并把最后一次的错误带回去给调用方打印。
 */
const path = require('path');
const { JSDOM, VirtualConsole } = require(process.env.JSDOM_PATH || 'jsdom');

const STATIC = path.resolve(__dirname, '..', 'static');

async function loadPage(BASE, hash, opts) {
  const tries = (opts && opts.tries) || 3;
  let last = null;
  for (let attempt = 1; attempt <= tries; attempt++) {
    const errors = [];
    const vc = new VirtualConsole();
    vc.on('jsdomError', (e) => {
      if (!/scrollTo|Not implemented/.test(e.message)) errors.push(e.message);
    });
    const dom = await JSDOM.fromFile(path.join(STATIC, 'index.html'), {
      url: BASE + '/' + (hash || ''),
      runScripts: 'dangerously',
      resources: 'usable',
      pretendToBeVisual: true,
      virtualConsole: vc,
      beforeParse(win) {
        // KUNAI_SMOKE_TOKEN：管理员会话令牌，给需要管理员身份的检查用（如外链编辑与删除）
        const token = process.env.KUNAI_SMOKE_TOKEN;
        win.fetch = (u, o) => {
          if (!token) return fetch(new URL(u, BASE).href, o);
          const headers = new Headers((o && o.headers) || {});
          headers.set('Authorization', 'Bearer ' + token);
          return fetch(new URL(u, BASE).href, { ...(o || {}), headers });
        };
        // jsdom 不实现 matchMedia，而侧边栏高亮会用它判断窄屏；补一个恒 false 的桩，
        // 否则切换到带 data-line 的页面时路由会抛 TypeError。
        if (!win.matchMedia) {
          win.matchMedia = () => ({ matches: false, media: '', addListener() {}, removeListener() {},
            addEventListener() {}, removeEventListener() {}, dispatchEvent() { return false; } });
        }
      },
    });
    const win = dom.window;
    const doc = win.document;
    const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
    const broken = errors.some((x) => /Could not load/.test(x));
    last = { dom, win, doc, errors, sleep, attempt };
    if (!broken) return last;
    try { win.close(); } catch (e) { /* 忽略 */ }
    if (attempt < tries) await sleep(1500);
  }
  return last;
}

/** 等某个选择器出现（页面渲染是异步的）。 */
async function waitFor(doc, selector, sleep, limit) {
  const n = limit || 120;
  for (let i = 0; i < n; i++) {
    if (doc.querySelector(selector)) return true;
    await sleep(250);
  }
  return false;
}

module.exports = { loadPage, waitFor, STATIC };
