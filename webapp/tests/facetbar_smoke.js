/* 分组分面条形图 冒烟：目录 → 挂载出图 → 面板/标题/图例/网格 → 轴算法 → 交互。
 *
 * 运行：node webapp/tests/facetbar_smoke.js http://127.0.0.1:80xx
 */
'use strict';
const { loadPage, waitFor } = require('./_page');

const BASE = process.argv[2] || 'http://127.0.0.1:8000';

(async () => {
  const { doc, win, sleep } = await loadPage(BASE, '#/figures');
  const out = [];
  const check = (n, ok, d) => {
    out.push(!!ok);
    console.log((ok ? '  ok   ' : '  FAIL ') + n + (d !== undefined && d !== '' ? '  → ' + d : ''));
  };

  const meta = await win.eval(`fetch('/api/charts/catalog').then((r) => r.json())`);
  const charts = (meta && (meta.charts || meta.catalog || meta.items)) || [];
  const card = charts.find ? charts.find((c) => c.id === 'facet_bar') : null;
  check('目录含 facet_bar 卡', !!card);
  check('工具卡 tool=facetbar', !!card && card.tool === 'facetbar', card && card.tool);
  check('归入基础分析', !!card && card.cat === 'basic', card && card.cat);
  check('缩略图键 thumb=facetbar', !!card && card.thumb === 'facetbar', card && card.thumb);

  await win.eval(`location.hash = '#/figure/facet_bar'`);
  await sleep(400);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 14000);
  check('工具页挂载并出图', mounted);
  if (!mounted) { console.log('\n0/' + out.length + ' 通过'); win.close(); process.exit(1); }

  await sleep(700);
  const svg = () => doc.querySelector('#tk-plot svg');
  const rects = () => Array.from(svg().querySelectorAll('rect'));
  const texts = () => Array.from(svg().querySelectorAll('text'));
  const txt = () => texts().map((t) => t.textContent);
  const lines = () => Array.from(svg().querySelectorAll('line'));
  const bars = () => rects().filter((r) => r.getAttribute('data-row'));

  /* ---- 三个页签 ---- */
  const tabs = Array.from(doc.querySelectorAll('.tk-tab')).map((t) => t.textContent.trim());
  check('三个页签文案', tabs.join('|') === '上传数据|图形设置|说明', tabs.join('|'));

  /* ---- 条 ---- */
  const b = bars();
  check('条数量 = 112（示例数据非空格子）', b.length === 112, b.length + ' 根');

  /* ---- 面板外框 15 个 ---- */
  const frames = rects().filter((r) => +r.getAttribute('width') === 61 && r.getAttribute('fill') === 'none');
  check('15 个面板外框', frames.length === 15, frames.length + ' 个');

  /* ---- 标题条 15 条灰底 ---- */
  const strips = rects().filter((r) => r.getAttribute('fill') === '#cdcdcd');
  check('15 条灰底标题条', strips.length === 15, strips.length + ' 条');

  /* ---- 面板标题 ---- */
  const T = txt();
  const facetTitles = T.filter((t) => /^(IFN|IL-|GM-CSF|TNF)/.test(t));
  check('面板标题 15 个', facetTitles.length === 15, facetTitles.length + ' 个');
  check('含 IFN-α1', T.indexOf('IFN-α1') >= 0);
  check('含 IFN-κ（不是 α）', T.indexOf('IFN-κ') >= 0);
  check('含 GM-CSF', T.indexOf('GM-CSF') >= 0);
  check('含 TNF-α', T.indexOf('TNF-α') >= 0);

  /* ---- y 轴 1..22 ---- */
  check('y 轴有 1 和 22', T.indexOf('1') >= 0 && T.indexOf('22') >= 0);
  check('y 轴 22 个数字', T.filter((t) => /^\d{1,2}$/.test(t)).length >= 22);

  /* ---- 图例 8 组、顺序 ---- */
  const leg = T.filter((t) => /^(B cell|CD4\+ T cell|CD8\+ T cell|Treg|NK cell|pDC|MigDC|Multiple)$/.test(t));
  check('图例 8 项', leg.length === 8, leg.length + ' 项');
  check('图例顺序', leg.join('|') === 'B cell|CD4+ T cell|CD8+ T cell|Treg|NK cell|pDC|MigDC|Multiple',
    leg.join('|'));

  /* ---- 颜色按行（组）分配 ---- */
  const byRow = {};
  bars().forEach((r) => { byRow[r.getAttribute('data-row')] = r.getAttribute('fill'); });
  check('第 1 行是 B cell 橙 #ff876e', byRow['1'] === '#ff876e', byRow['1']);
  check('第 2 行是 CD4 绿 #63d4a5', byRow['2'] === '#63d4a5', byRow['2']);
  check('第 5 行是 NK 深红 #c94c4c', byRow['5'] === '#c94c4c', byRow['5']);
  check('第 8 行是 Multiple 黑 #303030', byRow['8'] === '#303030', byRow['8']);

  /* 同一行在不同面板里同色（抽第 5 行三根） */
  const r5 = bars().filter((r) => r.getAttribute('data-row') === '5').map((r) => r.getAttribute('fill'));
  check('第 5 行跨面板同色', r5.length > 1 && r5.every((c) => c === r5[0]), r5.join(','));

  /* ---- 竖排刻度 ---- */
  const rotated = texts().filter((t) => (t.getAttribute('transform') || '').indexOf('rotate(90)') >= 0);
  check('刻度标签占多数是竖排', rotated.length > 30, rotated.length + ' 个');

  /* ---- 各面板上限不同（auto 模式） ---- */
  const tickOf = (v) => rotated.filter((t) => t.textContent === String(v)).length;
  check('出现 900 刻度（IL-18 面板）', tickOf(900) === 1, tickOf(900) + ' 个');
  check('出现 150 刻度（IL-7 面板）', tickOf(150) >= 1, tickOf(150) + ' 个');
  check('300 刻度出现在 7 个面板（IFN-α1 / IL-18 / IL-2 / IL-4 / IL-15 / IL-3 / GM-CSF）',
    tickOf(300) === 7, tickOf(300) + ' 个');
  check('400 刻度出现在 4 个面板（IL-2 / IL-4 / IL-15 / IL-3）', tickOf(400) === 4, tickOf(400) + ' 个');

  /* ---- 网格：横 330 条 / 竖若干 ---- */
  const strokeOf = (el) => {
    let n = el;
    while (n && n.getAttribute) {
      const v = n.getAttribute('stroke');
      if (v) return v.toLowerCase();
      n = n.parentNode;
    }
    return '';
  };
  const grid = lines().filter((l) => strokeOf(l) === '#e6eaf3');
  const horiz = grid.filter((l) => l.getAttribute('y1') === l.getAttribute('y2'));
  const vert = grid.filter((l) => l.getAttribute('x1') === l.getAttribute('x2'));
  check('横网格 15×22 = 330 条', horiz.length === 330, horiz.length + ' 条');
  check('竖网格 > 30 条', vert.length > 30, vert.length + ' 条');

  /* ---- y 轴短刻度 ---- */
  const ymarks = lines().filter((l) => strokeOf(l) === '#bfc1c4');
  check('y 轴 22 道短刻度', ymarks.length === 22, ymarks.length + ' 道');

  /* ---- 图例色块 8 个、带透明 ---- */
  const sw = rects().filter((r) => r.getAttribute('fill-opacity') && +r.getAttribute('width') === 11);
  check('图例色块 8 个', sw.length === 8, sw.length + ' 个');
  check('色块透明度 0.85', sw.length > 0 && +sw[0].getAttribute('fill-opacity') === 0.85,
    sw.length > 0 && sw[0].getAttribute('fill-opacity'));

  /* ---- 交互 1：所有面板统一上限 ---- */
  const selMode = doc.querySelector('select[data-bind="style.axisMode"]');
  check('找到「刻度范围」下拉', !!selMode);
  if (selMode) {
    const inpMax = doc.querySelector('input[data-bind="style.axisMax"]');
    if (inpMax) {
      inpMax.value = '500';
      inpMax.dispatchEvent(new win.Event('change', { bubbles: true }));
    }
    selMode.value = 'single';
    selMode.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(900);
    const t400 = texts().filter((t) => t.textContent === '400').length;
    check('统一上限 500 后 15 个面板都到 400 刻度', t400 === 15, t400 + ' 个');
    selMode.value = 'auto';
    selMode.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(800);
    check('切回自动后 400 刻度回到 4 个', texts().filter((t) => t.textContent === '400').length === 4,
      texts().filter((t) => t.textContent === '400').length + ' 个');
  }

  /* ---- 交互 2：关图例 ---- */
  const swLeg = doc.querySelector('input[data-bind="style.legendOn"]');
  if (swLeg) {
    swLeg.checked = false;
    swLeg.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(800);
    check('关图例后色块消失', rects().filter((r) =>
      r.getAttribute('fill-opacity') && +r.getAttribute('width') === 11).length === 0);
    swLeg.checked = true;
    swLeg.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(700);
  }

  /* ---- 交互 3：行高变化 → 画布变高 ---- */
  const rng = doc.querySelector('input[data-bind="style.rowH"]');
  if (rng) {
    const h0 = +svg().getAttribute('height');
    rng.value = '20';
    rng.dispatchEvent(new win.Event('input', { bubbles: true }));
    rng.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(800);
    const h1 = +svg().getAttribute('height');
    check('行高 14.95→20 后画布变高', h1 > h0 + 80, h0 + ' → ' + h1);
    rng.value = '14.95';
    rng.dispatchEvent(new win.Event('input', { bubbles: true }));
    rng.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(700);
  }

  /* ---- 图库缩略图 ---- */
  await win.eval(`location.hash = '#/figures'`);
  await sleep(1100);
  const cardEl = doc.querySelector('.figcard[data-open="facet_bar"]');
  check('图库里有 facet_bar 卡片', !!cardEl);
  const th = cardEl && cardEl.querySelector('svg.thumb');
  check('缩略图 aria-label', !!th && (th.getAttribute('aria-label') || '') === '分组分面条形图',
    th && th.getAttribute('aria-label'));
  const thFrames = th ? Array.from(th.querySelectorAll('rect')).filter((r) =>
    r.getAttribute('fill') === '#fff' && r.getAttribute('stroke')) : [];
  check('缩略图 6 个面板框', thFrames.length === 6, thFrames.length + ' 个');

  const bad = out.filter((x) => !x).length;
  console.log('\n' + (out.length - bad) + '/' + out.length + ' 通过');
  win.close();
  process.exit(bad ? 1 : 0);
})().catch((e) => { console.error('FATAL', (e && e.stack) || e); process.exit(1); });
