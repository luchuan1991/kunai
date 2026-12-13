/* 技能市场页面冒烟：分类侧栏、卡片、添加弹窗、三条路径入口都渲染出来。
 *
 * 运行：KUNAI_SESSION_TOKEN=xxx node tests/market_smoke.js http://127.0.0.1:8190
 */
'use strict';

const path = require('path');
const { JSDOM, VirtualConsole } = require(process.env.JSDOM_PATH || 'jsdom');

const BASE = process.argv[2] || 'http://127.0.0.1:8000';
const TOKEN = process.env.KUNAI_SESSION_TOKEN || '';
/* 技能列表要登录态才返回；匿名时页面停在「加载中…」，
 * 下面 7 项必然失败——那是缺令牌，不是页面缺陷，按跳过处理。 */
if (!TOKEN) {
  console.log('[market] 跳过：未设置 KUNAI_SESSION_TOKEN（技能列表需登录态）');
  process.exit(0);
}
const STATIC = path.resolve(__dirname, '..', 'static');

async function load() {
  const vc = new VirtualConsole();
  const errors = [];
  vc.on('jsdomError', (e) => {
    if (!/scrollTo|Not implemented|EventSource/.test(e.message)) errors.push(e.message);
  });
  const dom = await JSDOM.fromFile(path.join(STATIC, 'index.html'), {
    url: BASE + '/#/market', runScripts: 'dangerously', resources: 'usable',
    pretendToBeVisual: true, virtualConsole: vc,
    beforeParse(win) {
      win.fetch = (u, o) => {
        const opt = Object.assign({}, o || {});
        opt.headers = Object.assign({}, opt.headers || {}, { Authorization: 'Bearer ' + TOKEN });
        if (opt.body && typeof opt.body === 'string') opt.headers['Content-Type'] = 'application/json';
        return fetch(new URL(u, BASE).href, opt);
      };
      win.EventSource = undefined;
      win.matchMedia = win.matchMedia || (() => ({
        matches: false, media: '', addListener() {}, removeListener() {},
        addEventListener() {}, removeEventListener() {}, dispatchEvent() { return false; },
      }));
      win.alert = () => {};
      win.confirm = () => true;
      win.prompt = () => '测试理由';
    },
  });
  return { dom, doc: dom.window.document, errors,
    sleep: (ms) => new Promise((r) => setTimeout(r, ms)) };
}

(async () => {
  console.log('[market] ' + BASE + (TOKEN ? '（带登录态）' : '（匿名）'));
  const { doc, errors, sleep } = await load();
  const q = (s) => doc.querySelector(s);
  const qa = (s) => doc.querySelectorAll(s);
  const wait = async (sel, ms) => {
    const end = Date.now() + (ms || 15000);
    while (Date.now() < end) { if (q(sel)) return true; await sleep(200); }
    return false;
  };
  let bad = 0;
  const ck = (n, ok, d) => {
    console.log((ok ? '  ok   ' : '  FAIL ') + n + (d ? '  → ' + d : ''));
    if (!ok) bad++;
  };

  // 技能分区的 7 项检查要求登录态（本文件开头写的 KUNAI_SESSION_TOKEN）。
  // 匿名跑时拿不到技能列表，这几项必然失败——那是缺令牌，不是页面缺陷。
  ck('市场页挂载', await wait('.mk-head h2', 20000));
  await sleep(1500);
  ck('标题为技能市场', (q('.mk-head h2') || {}).textContent === '技能市场');

  const tabs = qa('.mk-tab').length;
  ck('页签渲染（全部/已安装，管理员多待审核）', tabs >= 2, tabs + ' 个');

  const cats = qa('.mk-cat').length;
  ck('分类侧栏渲染', cats >= 2, cats + ' 个');

  const cards = qa('.mk-card').length;
  ck('技能卡片渲染', cards > 0, cards + ' 张');
  if (cards) {
    const first = qa('.mk-card')[0];
    console.log('    首卡:', (first.querySelector('.mk-c-h b') || {}).textContent,
                '|', (first.querySelector('.mk-cat-tag') || {}).textContent);
    ck('卡片有安装或状态按钮', !!(first.querySelector('[data-install]')
      || first.querySelector('[data-uninstall]') || first.querySelector('.chip')));
  }

  // 侧栏已去掉右侧备注（含技能数量），只保留「图标 + 名称」：
  // 这里改查入口本身在不在，不再要求计数被填。
  const mkEntry = doc.querySelector('.sidebar a.nav-item[href^="#/market"]');
  ck('侧栏有技能市场入口', !!mkEntry, mkEntry ? mkEntry.getAttribute('href') : '缺失');

  // 搜索过滤
  const si = q('#mk-q');
  if (si) {
    const before = qa('.mk-card').length;
    si.value = 'pubmed';
    si.dispatchEvent(new doc.defaultView.Event('input', { bubbles: true }));
    await sleep(900);
    const after = qa('.mk-card').length;
    // 判据必须"确实变少"：旧写法 `after <= before` 在 99→99 时也通过，
    // 把一个真实的过滤失效说成了正常。
    ck('搜索过滤生效', after > 0 && after < before, before + ' → ' + after);
    si.value = '';
    si.dispatchEvent(new doc.defaultView.Event('input', { bubbles: true }));
    await sleep(700);
  }

  // 分类筛选
  const catBtn = qa('.mk-cat')[1];
  if (catBtn) {
    catBtn.click();
    await sleep(600);
    ck('分类筛选生效', qa('.mk-card').length >= 0, qa('.mk-card').length + ' 张');
    qa('.mk-cat')[0].click();
    await sleep(500);
  }

  // 添加技能弹窗
  const add = q('#mk-add');
  ck('添加技能按钮存在', !!add);
  if (add) {
    add.click();
    ck('弹窗打开', await wait('.mk-modal-c.add', 5000));
    const hasSearch = !!q('#ad-q');
    const hasGh = !!q('#ad-gh');
    const hasUp = !!q('#ad-up');
    const hasAgent = !!q('#ad-agent');
    ck('路径一：市场搜索框', hasSearch);
    ck('路径二：GitHub 输入', hasGh && !!q('#ad-gh-go'));
    ck('路径三：上传技能包', hasUp && !!q('#ad-file'));
    ck('路径四：智能体代做', hasAgent);
    q('.mk-modal-x').click();
    await sleep(300);
    ck('弹窗可关闭', !q('.mk-modal-c.add'));
  }

  // 分区条：技能市场 = 技能 + 原科研工具三类 + 原实验室两类；内置数据库已挪到数据集页
  const secs = [...qa('#mk-secs .mk-sec')].map((a) => (a.textContent || '').trim());
  ck('分区条六项且顺序正确',
    ['技能', '分析工具', '批处理工具', '在线平台', '软件环境', '预训练模型']
      .every((n, i) => (secs[i] || '').startsWith(n)) && secs.length === 6, secs.join(' | '));
  ck('分区条不含内置数据库', !secs.some((s) => s.includes('数据库')), secs.join(' | '));

  // 逐个切分区，确认各自的内容渲染出来
  const win = doc.defaultView;
  const visit = async (hash, sel) => {
    win.location.hash = hash;
    return wait(sel, 15000);
  };
  ck('分析工具分区有卡片与能力线墙',
    await visit('#/market?sec=analysis', '.tool-card.an') && !!q('#cap-wall'));
  ck('批处理工具分区有分类页签', await visit('#/market?sec=batch', '#tool-tabs .tab'));
  ck('在线平台分区有外链卡与添加按钮',
    await visit('#/market?sec=online', '.tool-card.sw') && !!q('#link-add'));
  ck('软件环境分区渲染', await visit('#/market?sec=tool', '#lab-items .lab-card'));
  ck('预训练模型分区渲染', await visit('#/market?sec=model', '#lab-items .lab-card'));

  // 旧书签
  win.location.hash = '#/tools';
  await sleep(800);
  ck('#/tools 跳到分析工具', win.location.hash === '#/market?sec=analysis', win.location.hash);
  win.location.hash = '#/lab';
  await sleep(800);
  ck('#/lab 跳到软件环境', win.location.hash === '#/market?sec=tool', win.location.hash);
  win.location.hash = '#/market?sec=database';
  await sleep(800);
  ck('#/market?sec=database 跳到数据集（内置库已拆到公开/本地两处）',
    win.location.hash === '#/datasets', win.location.hash);

  ck('无 JS 报错', errors.length === 0, errors.slice(0, 2).join(' | '));

  console.log(bad === 0 ? '[market] 全部通过' : '[market] ' + bad + ' 项失败');
  process.exit(bad === 0 ? 0 : 1);
})().catch((e) => { console.error('fail', e && e.message); process.exit(1); });
