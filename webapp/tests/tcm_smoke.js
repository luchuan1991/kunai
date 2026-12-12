/* 中医药能力总览 DOM 冒烟：在 jsdom 里真实渲染五个页签并逐项检查。
 *
 * 为什么单独一支
 * --------------
 * 后端有 pytest 契约测试，但那只证明"接口返回对"。页面能不能渲染、页签点了有没有反应、
 * 状态标签有没有渲染成对的颜色——这些只有真渲染才知道。
 * 这个页面承载的是"能力地图"，渲染坏了等于用户拿不到任何信息。
 *
 * 运行：
 *   node webapp/tests/tcm_smoke.js http://127.0.0.1:8000
 *   （需先起服务；jsdom 通过 JSDOM_PATH 或 node_modules 解析）
 */
const { loadPage, waitFor } = require('./_page');

const BASE = process.argv[2] || 'http://127.0.0.1:8000';
const text = (el) => (el && el.textContent || '').replace(/\s+/g, ' ').trim();

(async () => {
  const { doc, errors, sleep, win } = await loadPage(BASE, '#/tcm');

  const results = [];
  const check = (name, ok, detail) => {
    results.push({ name, ok, detail: detail || '' });
  };

  // ---- 1. 首屏：hero + 五个页签 ----
  const okHero = await waitFor(doc, '.tcm-hero', sleep);
  check('hero 渲染', okHero);
  // 这一页已不是「工作台」：侧栏入口撤了，具体工具拆到科研工作台的工具面板/抽屉，
  // 这里只留地图与登记表。标题若还叫「工作台」，用户会以为工具还藏在这。
  const h2 = text(doc.querySelector('.tcm-hero h2'));
  check('标题是「中医药能力总览」', h2.includes('能力总览') && !h2.includes('工作台'), h2);
  check('写明工具已拆到科研工作台',
    /科研工作台/.test(text(doc.querySelector('.tcm-hero'))), '');
  const tabs = [...doc.querySelectorAll('.tcm-hero .tcm-seg')].map(text);
  // 第五个页签「证候测量」是动手做的一页（见 pages_syndrome.js / syd_smoke.js）
  check('五个页签齐全', tabs.length === 5, tabs.join('/'));
  check('页签名称正确',
    ['能力域', '模型调用', '数据治理', '成果与论文', '证候测量'].every((t) => tabs.includes(t)),
    tabs.join('/'));

  // ---- 2. 能力域：八域分段 + 场景 chip + 数据矩阵 ----
  await waitFor(doc, '.tcm-subsegs .tcm-seg', sleep);
  const doms = [...doc.querySelectorAll('.tcm-subsegs .tcm-seg')].map(text);
  check('八个能力域', doms.length === 8, doms.join('/'));
  check('八域名称含特色诊断与名医数字人',
    doms.some((t) => t.includes('诊断')) && doms.some((t) => t.includes('名医')), doms.join('/'));

  const chips = doc.querySelectorAll('.tcm-chips .tcm-chip');
  check('场景 chip 已渲染', chips.length > 0, String(chips.length));
  check('场景 chip 带状态类',
    [...chips].every((c) => /st-(ready|partial|plan)/.test(c.className)));

  // 点一个「规划中」场景，检查详情给出"缺什么"
  const planChip = [...chips].find((c) => c.className.includes('st-plan'));
  if (planChip) {
    planChip.click();
    await sleep(150);
    const box = doc.querySelector('#tcm-scene');
    check('点规划中场景弹出详情', !!box && text(box).length > 0);
    check('详情说明缺什么', !!box && text(box).includes('缺'), text(box).slice(0, 80));
    check('详情标明状态', !!box && /规划中|部分可用|可用/.test(text(box)));
  }

  // 切到「特色诊断」域
  const dxSeg = [...doc.querySelectorAll('.tcm-subsegs .tcm-seg')].find((b) => text(b) === '特色诊断');
  if (dxSeg) {
    dxSeg.click();
    await sleep(200);
    const dxChips = [...doc.querySelectorAll('.tcm-chips .tcm-chip')].map(text);
    check('切域后场景随之变化',
      dxChips.some((t) => /舌诊|面诊|脉诊/.test(t)), dxChips.join('/'));
  }

  // 数据矩阵
  const matrixRows = doc.querySelectorAll('.tbl tbody tr');
  check('七类数据矩阵已渲染', matrixRows.length >= 7, String(matrixRows.length));

  // ---- 3. 模型调用 ----
  const tabsAll = () => [...doc.querySelectorAll('.tcm-hero .tcm-seg')];
  const clickTab = async (label) => {
    const b = tabsAll().find((x) => text(x) === label);
    if (b) { b.click(); await sleep(350); }
    return !!b;
  };

  await clickTab('模型调用');
  await waitFor(doc, '.tcm-stat-row', sleep);
  const stats = [...doc.querySelectorAll('.tcm-stat')].map(text);
  check('模型页四张数字卡', stats.length === 4, stats.join(' | '));
  check('数字卡含"模型槽位"', stats.some((t) => t.includes('模型槽位')), stats.join(' | '));

  const slotRows = doc.querySelectorAll('#tcm-body .tbl tbody tr');
  check('槽位清单已渲染', slotRows.length >= 30, String(slotRows.length));

  const kindChips = [...doc.querySelectorAll('.tcm-chip.kind')].map(text);
  check('模型类型过滤器存在', kindChips.length >= 5, kindChips.join('/'));

  // 点「深度学习」过滤
  const dl = [...doc.querySelectorAll('.tcm-chip.kind')].find((c) => text(c) === '深度学习');
  if (dl) {
    dl.click();
    await sleep(300);
    const rows2 = doc.querySelectorAll('#tcm-body .tbl tbody tr');
    check('类型过滤生效（行数减少）', rows2.length > 0 && rows2.length < slotRows.length,
      `${slotRows.length} -> ${rows2.length}`);
  }

  // ---- 4. 数据治理 ----
  await clickTab('数据治理');
  await waitFor(doc, '.tcm-gov-card', sleep);
  const govCards = doc.querySelectorAll('.tcm-gov-card');
  check('七类治理卡片', govCards.length === 7, String(govCards.length));
  const govText = text(doc.querySelector('#tcm-body'));
  check('含"四条治理原则"', govText.includes('四条治理原则'));
  check('含四道通用关卡', /伦理/.test(govText) && /知情/.test(govText) && /脱敏/.test(govText) && /留痕/.test(govText));
  check('含免责声明（不做自动脱敏）', govText.includes('不是自动化脱敏工具'));

  // ---- 5. 成果与论文 ----
  await clickTab('成果与论文');
  await waitFor(doc, '.tcm-track-card', sleep);
  const assetCards = doc.querySelectorAll('.tcm-asset-card');
  check('七类成果登记卡', assetCards.length === 7, String(assetCards.length));
  const trackCards = doc.querySelectorAll('.tcm-track-card');
  check('七条论文路线', trackCards.length === 7, String(trackCards.length));
  const outText = text(doc.querySelector('#tcm-body'));
  check('含 CARE 规范', outText.includes('CARE'));
  check('含 STRICTA', outText.includes('STRICTA'));
  check('含"不给影响因子"声明', outText.includes('不给影响因子'));

  // ---- 6. 无脚本错误 ----
  const hard = errors.filter((e) => !/scrollTo|Not implemented|Could not load/.test(e));
  check('无 JS 运行时错误', hard.length === 0, hard.slice(0, 3).join(' | '));

  // ---- 输出 ----
  const failed = results.filter((r) => !r.ok);
  for (const r of results) {
    console.log(`${r.ok ? 'PASS' : 'FAIL'}  ${r.name}${r.detail ? '  · ' + r.detail : ''}`);
  }
  console.log(`\n${results.length - failed.length}/${results.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(failed.length ? 1 : 0);
})();
