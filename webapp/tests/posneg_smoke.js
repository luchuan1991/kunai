/* 正负柱状图（内嵌） 冒烟：目录 → 挂载出图 → 上下两段 + 灰块 → 轴算法 → 交互。
 *
 * 运行：node webapp/tests/posneg_smoke.js http://127.0.0.1:80xx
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
  const card = charts.find ? charts.find((c) => c.id === 'pos_neg_bar') : null;
  check('目录含 pos_neg_bar 卡', !!card);
  check('工具卡 tool=posneg', !!card && card.tool === 'posneg', card && card.tool);
  check('归入基础分析', !!card && card.cat === 'basic', card && card.cat);
  check('缩略图键 thumb=posneg', !!card && card.thumb === 'posneg', card && card.thumb);

  await win.eval(`location.hash = '#/figure/pos_neg_bar'`);
  await sleep(400);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 14000);
  check('工具页挂载并出图', mounted);
  if (!mounted) { console.log('\n0/' + out.length + ' 通过'); win.close(); process.exit(1); }

  await sleep(900);
  const svg = () => doc.querySelector('#tk-plot svg');
  const rects = () => Array.from(svg().querySelectorAll('rect'));
  const texts = () => Array.from(svg().querySelectorAll('text'));
  const txt = () => texts().map((t) => t.textContent);
  const lines = () => Array.from(svg().querySelectorAll('line'));
  const byFill = (c) => rects().filter((r) => (r.getAttribute('fill') || '').toLowerCase() === c);
  const strokeOf = (el) => {
    let n = el;
    while (n && n.getAttribute) {
      const v = n.getAttribute('stroke');
      if (v) return v.toLowerCase();
      n = n.parentNode;
    }
    return '';
  };

  /* ---- 三个页签 ---- */
  const tabs = Array.from(doc.querySelectorAll('.tk-tab')).map((t) => t.textContent.trim());
  check('三个页签文案', tabs.join('|') === '上传数据|图形设置|说明', tabs.join('|'));

  /* ---- 三段柱：7 个类目 → 7 蓝 + 7 红 + 6 灰（2021 的 -9 也在内，共 7 灰） ---- */
  check('7 根正段（#576d84）', byFill('#576d84').length === 7, byFill('#576d84').length + ' 根');
  check('7 根负段（#b03633）', byFill('#b03633').length === 7, byFill('#b03633').length + ' 根');
  check('7 块内嵌（含 2021 的 -9）', byFill('#bbbbbb').length === 7, byFill('#bbbbbb').length + ' 块');

  /* ---- 数值标签：收入在上、支出带负号在下、灰块里带符号 ---- */
  const t = txt();
  check('柱顶写出 10 / 26 / 48', t.indexOf('10') >= 0 && t.indexOf('26') >= 0 && t.indexOf('48') >= 0,
    t.filter((x) => /^\d+$/.test(x)).join(','));
  check('柱底写出 -18 / -35', t.indexOf('-18') >= 0 && t.indexOf('-35') >= 0,
    t.filter((x) => /^-\d+$/.test(x)).join(','));
  check('灰块里 2021 是 -9（不是 7）', t.indexOf('-9') >= 0, t.filter((x) => x === '-9').length + ' 个 -9');
  check('灰块里 2023 是 13', t.indexOf('13') >= 0);
  check('7 个年份都在横轴', ['2017', '2018', '2019', '2020', '2021', '2022', '2023'].every((y) => t.indexOf(y) >= 0));

  /* ---- 轴 ---- */
  check('纵轴 60/-40 刻度齐', ['60', '40', '20', '0', '-20', '-40'].every((v) => t.indexOf(v) >= 0),
    t.filter((x) => /^-?\d+$/.test(x)).join(','));
  const zero = lines().filter((l) => strokeOf(l) === '#adaeb0');
  check('零线 1 条', zero.length === 1, zero.length + ' 条');
  const xAxis = lines().filter((l) => strokeOf(l) === '#6e6f74'
    && l.getAttribute('y1') === l.getAttribute('y2'));
  check('底部横轴 1 条', xAxis.length === 1, xAxis.length + ' 条');
  const yAxis = lines().filter((l) => strokeOf(l) === '#6e6f74'
    && l.getAttribute('x1') === l.getAttribute('x2'));
  check('纵轴 1 条', yAxis.length === 1, yAxis.length + ' 条');

  /* ---- 几何：灰块高 = |利润| × 单位、居中 ---- */
  const blues = byFill('#576d84').map((r) => +r.getAttribute('height'));
  const greys = byFill('#bbbbbb');
  const barsUp = Math.round(blues.reduce((a, b) => a + b, 0) / blues.length);
  check('正段高度随数值增长', blues[0] < blues[6], blues.map((v) => v.toFixed(1)).join(' < '));
  const g2023 = greys[6];
  check('2023 灰块高 ≈ 13×4.29', Math.abs(+g2023.getAttribute('height') - 55.8) <= 2,
    (+g2023.getAttribute('height')).toFixed(1) + 'px');
  const g2021 = greys[4];
  check('2021 灰块在下半段（y 在零线之下）', +g2021.getAttribute('y') > 270,
    'y=' + g2021.getAttribute('y'));

  /* ---- 设置项：关掉内嵌 / 柱位归零 ---- */
  const sw = Array.from(doc.querySelectorAll('[data-bind="style.netOn"]'))[0];
  if (sw) {
    sw.checked = false;
    sw.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(600);
    check('关掉内嵌后灰块消失', byFill('#bbbbbb').length === 0, byFill('#bbbbbb').length + ' 块');
    sw.checked = true;
    sw.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(600);
    check('再开回来 7 块', byFill('#bbbbbb').length === 7);
  } else {
    check('找得到「内嵌灰块」开关', false);
  }

  const sh = Array.from(doc.querySelectorAll('[data-bind="style.barShift"]'))[0];
  if (sh) {
    const x0 = +byFill('#576d84')[0].getAttribute('x');
    sh.value = '0';
    sh.dispatchEvent(new win.Event('input', { bubbles: true }));
    sh.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(600);
    const x1 = +byFill('#576d84')[0].getAttribute('x');
    check('柱位偏移归零后右移 ~7px', x1 > x0 + 5, x0.toFixed(1) + ' → ' + x1.toFixed(1));
    sh.value = '-7.3';
    sh.dispatchEvent(new win.Event('input', { bubbles: true }));
    sh.dispatchEvent(new win.Event('change', { bubbles: true }));
    await sleep(600);
  } else {
    check('找得到「柱位偏移」', false);
  }

  /* ---- 图库缩略图 ---- */
  await win.eval(`location.hash = '#/figures'`);
  await sleep(1200);
  const cardEl = doc.querySelector('.figcard[data-open="pos_neg_bar"]');
  check('图库里有 pos_neg_bar 卡片', !!cardEl);
  const th = cardEl && cardEl.querySelector('svg.thumb');
  check('缩略图 aria-label', !!th && (th.getAttribute('aria-label') || '') === '正负柱状图（内嵌）',
    th && th.getAttribute('aria-label'));
  const thGrey = th ? Array.from(th.querySelectorAll('rect')).filter((r) => r.getAttribute('fill') === '#bbbbbb') : [];
  check('缩略图 5 块内嵌', thGrey.length === 5, thGrey.length + ' 块');

  const bad = out.filter((x) => !x).length;
  console.log('\n' + (out.length - bad) + '/' + out.length + ' 通过');
  win.close();
  process.exit(bad ? 1 : 0);
})().catch((e) => { console.error('FATAL', (e && e.stack) || e); process.exit(1); });
