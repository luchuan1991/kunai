/* 科研工具入口冒烟：中医药与透析知识库「拆成工具」之后，还找得到吗。
 *
 * 这一步为什么必须测
 * ------------------
 * 侧栏已经把「中医药工作台」「透析知识库」两个一级入口删掉了，功能全部改由
 * 科研工作台的工具面板与资源抽屉承载。也就是说：**抽屉渲染不出来 =
 * 这两块功能从界面上消失了**。删入口的时候最怕的就是「以为挪过去了」。
 *
 * 检查三件事：
 *   1. 侧栏真的没有它们了（否则「融入」只是加了一层重复入口）
 *   2. 抽屉与工具面板真的把它们列出来了，且每张卡都指向存在的路由
 *   3. 「待建」的条目单独分区、写明缺什么——不拿说明文字冒充工具
 *
 * 运行：node webapp/tests/tools_smoke.js http://127.0.0.1:8000
 */
const { loadPage, waitFor } = require('./_page');

const BASE = process.argv[2] || 'http://127.0.0.1:8000';
const text = (el) => (el && el.textContent || '').replace(/\s+/g, ' ').trim();

(async () => {
  const results = [];
  const check = (name, ok, detail) => results.push({ name, ok, detail: detail || '' });

  const { doc, errors, sleep, win } = await loadPage(BASE, '#/');
  await waitFor(doc, '.wb-hero', sleep);

  // ---- 1. 侧栏真的没有它们 ----
  const side = text(doc.querySelector('aside.sidebar'));
  check('侧栏不再有「中医药工作台」', !side.includes('中医药工作台'), side.slice(0, 80));
  check('侧栏不再有「透析知识库」', !side.includes('透析知识库'));
  const lines = [...doc.querySelectorAll('#nav-lines a[data-line]')].map((a) => a.dataset.line);
  check('能力线里没有 tcm', !lines.includes('tcm'), lines.join('/'));

  // ---- 2. 抽屉是唯一入口，必须能开 ----
  const railBtn = doc.querySelector('[data-d="tcm"]');
  check('资源栏有中医药入口', !!railBtn);
  if (railBtn) { railBtn.click(); await sleep(600); }

  const drawer = doc.querySelector('#wbx-drawer');
  check('抽屉打开', !!drawer);
  check('抽屉标题标明中医药与专科',
    text(doc.querySelector('#wbx-dtitle')).includes('中医药'), text(doc.querySelector('#wbx-dtitle')));

  // 用后端自己的计数核对卡片数：写死 22 会在拆工具/加场景后变成假绿
  const meta = await win.eval(`fetch('/api/tcm/tools').then((r) => r.json())
    .then((d) => ({ runnable: d.counts.runnable, pending: d.counts.pending }))`);
  const cards = [...doc.querySelectorAll('#wbx-drawer .wbx-card')];
  check('卡片数 = 可启动 + 待建 + 知识库卡',
    cards.length === (meta.runnable + meta.pending + 1),
    `${cards.length} vs ${meta.runnable}+${meta.pending}+1`);

  const drawerText = text(drawer);
  check('标出可启动工具数', drawerText.includes('可启动工具 · ' + meta.runnable), '');
  check('待建单独分区', drawerText.includes('待建 · ' + meta.pending), '');
  check('按能力域分组（药物研发 / 诊疗）',
    drawerText.includes('药物研发') && drawerText.includes('诊疗'));
  check('状态标签用「可用 / 部分可用」而不是只给名字',
    drawerText.includes('可用') && drawerText.includes('部分可用'));

  // ---- 3. 关键工具与知识库卡 ----
  const syd = [...doc.querySelectorAll('#wbx-drawer a[href="#/syndrome"]')];
  check('证候测量作为独立工具出现', syd.length === 1);
  const kb = cards.find((c) => text(c).includes('透析通路知识库'));
  check('知识库卡出现', !!kb);
  check('知识库卡带规模与核对进度',
    !!kb && /条关系/.test(text(kb)) && /逐条已核/.test(text(kb)),
    kb ? text(kb).slice(0, 90) : '');
  check('知识库卡提示核对未完成',
    !!kb && /只能算候选/.test(text(kb)));

  // 每个「打开」都必须走站内 hash 路由。死链本身由 pytest 里的
  // 「entry 必须命中前端路由表」把关（那边能读 app.js，比在这里硬猜可靠）。
  const hrefs = [...doc.querySelectorAll('#wbx-drawer a[data-go]')].map((a) => a.getAttribute('href'));
  check('「打开」都是站内路由', hrefs.length >= meta.runnable && hrefs.every((h) => h.startsWith('#/')),
    hrefs.filter((h) => !h.startsWith('#/')).join(','));

  // 关闭抽屉：不清掉会挡住后续点击
  const x = doc.querySelector('#wbx-dclose');
  if (x) x.click();
  await sleep(200);
  check('抽屉可关闭', !doc.querySelector('#wbx-drawer'));

  // ---- 4. 工具面板（顶栏「工具选择」）也带中医药分组 ----
  // 面板只在有消息时可见（空会话时 .chattop 被隐藏），所以先造一条消息
  await win.eval(`(function () {
    Chat.msgs = [{ role: 'user', content: '测试' }];
    chatRender();
  })()`);
  await sleep(300);
  const toolsBtn = doc.querySelector('#c-tools');
  check('工具选择按钮可见', !!toolsBtn);
  if (toolsBtn) { toolsBtn.click(); await sleep(700); }

  const panel = doc.querySelector('.ctools');
  check('工具面板打开', !!panel);
  const pText = text(panel);
  check('面板分三组（通用 / 中医药·专科 / 中医药工具）',
    pText.includes('通用') && pText.includes('中医药 · 专科') && pText.includes('中医药工具'));
  check('证候测量与知识库都在专科组',
    pText.includes('证候测量') && pText.includes('透析通路知识库'));
  // 算力与选型在通用组：它是平台能力，不是某个学科的工具
  check('工具面板含「算力与选型」', pText.includes('算力与选型'));
  const allBtn = doc.querySelector('#ct-tcm-all');
  check('有「全部 N 个工具」入口', !!allBtn, allBtn ? text(allBtn) : '');
  check('全量入口写清待建数量',
    !!allBtn && /待建/.test(text(allBtn)), allBtn ? text(allBtn) : '');

  if (allBtn) {
    allBtn.click();
    await sleep(500);
    check('点全量能打开抽屉', !!doc.querySelector('#wbx-drawer'));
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
