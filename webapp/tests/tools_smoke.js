/* 中医药与透析知识库的入口检查：侧栏不再单列这两块，但功能必须还能找到。
 *
 * 为什么还要测
 * ------------
 * 侧栏已经把「中医药工作台」「透析知识库」两个一级入口删掉了。
 * 最早的承载是科研工作台的资源抽屉与工具面板；抽屉也已下线，
 * 现在是「概览页的能力线卡片 + 两个独立页面（#/syndrome、#/hd）」。
 * 删入口最怕的就是「以为挪过去了」——这里就盯这一件事。
 *
 * 检查：
 *   1. 侧栏真的没有它们了（否则「融入」只是多一层重复入口）
 *   2. 概览页仍能找到中医客观化，且指向 #/line/tcm
 *   3. 证候测量、透析知识库两个页面都打得开
 *   4. 后端的中医药工具清单还在，且有可启动项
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
  await waitFor(doc, '.studio', sleep);

  // ---- 1. 侧栏真的没有它们 ----
  const side = text(doc.querySelector('aside.sidebar'));
  check('侧栏不再有「中医药工作台」', !side.includes('中医药工作台'), side.slice(0, 80));
  check('侧栏不再有「透析知识库」', !side.includes('透析知识库'));

  // ---- 2. 概览页的能力线卡片仍能进中医线 ----
  win.location.hash = '#/overview';
  await waitFor(doc, '.line-card', sleep);
  await sleep(400);
  const tcmCard = [...doc.querySelectorAll('.line-card')].find((a) => text(a).includes('中医客观化'));
  check('概览页能找到「中医客观化」', !!tcmCard, tcmCard ? tcmCard.getAttribute('href') : '缺失');
  check('中医客观化指向 #/line/tcm',
    !!tcmCard && tcmCard.getAttribute('href') === '#/line/tcm',
    tcmCard ? tcmCard.getAttribute('href') : '');

  // ---- 3. 两个独立页面 ----
  win.location.hash = '#/syndrome';
  await sleep(1400);
  check('证候测量页面可打开', text(doc.querySelector('#title')).includes('证候测量'),
    text(doc.querySelector('#title')));

  win.location.hash = '#/hd';
  await sleep(1600);
  check('透析知识库页面可打开', text(doc.querySelector('#title')).includes('透析知识库'),
    text(doc.querySelector('#title')));

  // ---- 4. 后端工具清单：条目还在，且至少有一个可启动 ----
  // 用后端自己的计数核对，不写死数字（拆工具/加场景后写死的数会变成假绿）
  const meta = await win.eval(`fetch('/api/tcm/tools').then((r) => r.json())
    .then((d) => ({ runnable: d.counts.runnable, total: (d.tools || []).length }))`);
  check('中医药工具清单仍有可启动项',
    !!meta && meta.runnable > 0, meta ? `${meta.runnable} 个可启动 / 共 ${meta.total}` : '接口不可用');

  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const failed = results.filter((r) => !r.ok);
  for (const r of results) {
    console.log(`${r.ok ? 'PASS' : 'FAIL'}  ${r.name}${r.detail ? '  · ' + r.detail : ''}`);
  }
  console.log(`\n${results.length - failed.length}/${results.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(failed.length ? 1 : 0);
})();
