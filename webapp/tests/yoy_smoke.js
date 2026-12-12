/* 同比偏差图 冒烟：图库有卡 → 挂载出图 → 三层几何 → 标签口径 → 设置联动。
 *
 * 运行：node webapp/tests/yoy_smoke.js http://127.0.0.1:80xx
 */
'use strict';
const { loadPage, waitFor } = require('./_page');

const BASE = process.argv[2] || 'http://127.0.0.1:8000';

(async () => {
  const { doc, win, sleep } = await loadPage(BASE, '#/figures');
  const out = [];
  const check = (n, ok, d) => {
    out.push(ok);
    console.log((ok ? '  ok   ' : '  FAIL ') + n + (d ? '  → ' + d : ''));
  };

  const meta = await win.eval(`fetch('/api/charts/catalog').then((r) => r.json())`);
  const charts = (meta && (meta.charts || meta.catalog || meta.items)) || [];
  const card = charts.find ? charts.find((c) => c.id === 'yoy_dev') : null;
  check('目录含 yoy_dev 卡', !!card);
  check('工具卡 tool=yoy', !!card && card.tool === 'yoy', card && card.tool);
  check('归入基础分析', !!card && card.cat === 'basic', card && card.cat);

  await win.eval(`location.hash = '#/figure/yoy_dev'`);
  await sleep(350);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 8000);
  check('工具页挂载并出图', mounted);

  const svgEl = () => doc.querySelector('#tk-plot svg');
  const rects = () => Array.from(doc.querySelectorAll('#tk-plot svg rect'));
  const circles = () => Array.from(doc.querySelectorAll('#tk-plot svg circle'));
  const texts = () => Array.from(doc.querySelectorAll('#tk-plot svg text'));
  const lines = () => Array.from(doc.querySelectorAll('#tk-plot svg line'));
  const txtAll = () => texts().map((t) => t.textContent);
  const fillIs = (el, hex) => (el.getAttribute('fill') || '').toLowerCase() === hex;
  const byFill = (hex) => rects().filter((r) => fillIs(r, hex));

  check('数据表 8 个类目', texts().filter((t) => /^20\d\d$/.test(t.textContent)).length === 8,
    texts().filter((t) => /^20\d\d$/.test(t.textContent)).length + ' 个年份');

  /* 底层：A 灰 8 根、B 青 8 根，B 带 0.8 不透明度（叠压处变深就是它造成的） */
  check('底层 A 组 8 根（#959595）', byFill('#959595').length === 9,
    byFill('#959595').length + ' 根（含图例色块）');
  const teal = byFill('#71b0a8');
  check('底层 B 组 8 根（#71b0a8）', teal.length === 9, teal.length + ' 根（含图例色块）');
  check('B 组不透明度 0.8', teal.length > 0 && teal.every((r) => r.getAttribute('fill-opacity') === '0.8'));

  /* 中层：正差 4 根（19/20/12/26）、负差 4 根（−26/−5/−3/−2） */
  check('中层正差柱 4 根（#00b04d）', byFill('#00b04d').length === 4, byFill('#00b04d').length + ' 根');
  check('中层负差柱 4 根（#b80701）', byFill('#b80701').length === 4, byFill('#b80701').length + ' 根');

  /* 顶层：8 个圆点，4 绿 4 红 */
  const cs = circles();
  check('顶层 8 个圆点', cs.length === 8, cs.length + ' 个');
  check('正偏差绿点 4 个', cs.filter((c) => fillIs(c, '#33c071')).length === 4);
  check('负偏差红点 4 个', cs.filter((c) => fillIs(c, '#c73935')).length === 4);

  /* 标签口径：百分比两位小数、差值整数 */
  const t = txtAll();
  check('百分比标签带 % 共 8 个', t.filter((x) => /%$/.test(x)).length === 8);
  ['86.36%', '-65.00%', '-13.51%', '-6.82%', '125.00%', '85.71%', '-5.41%', '108.33%'].forEach((p) => {
    check('百分比 ' + p, t.indexOf(p) >= 0);
  });
  check('差值标签 19 / -26 都在', t.indexOf('19') >= 0 && t.indexOf('-26') >= 0);

  /* 原卡片口径：圆点按 |B−A| 定位 —— 26 比 20 更远离零线，所以 2024 点得比 2021 高 */
  const cy = (i) => +cs[i].getAttribute('cy');
  check('顶层按差值定位：2024(26) 高于 2021(20)', cy(7) < cy(4), 'cy2024=' + cy(7) + ' cy2021=' + cy(4));
  check('正负分居零线两侧', cy(0) < cy(1), 'cy2017=' + cy(0) + ' cy2018=' + cy(1));

  /* 图例 / 轴线 */
  check('图例含 A公司 / B公司', t.indexOf('A公司') >= 0 && t.indexOf('B公司') >= 0);
  /* 轴的 stroke 写在 <g> 上，得沿父节点找，否则一条都数不到 */
  const strokeOf = (el) => {
    let n = el;
    while (n && n.getAttribute) {
      const v = n.getAttribute('stroke');
      if (v) return v.toLowerCase();
      n = n.parentNode;
    }
    return '';
  };
  const greyLine = lines().filter((l) => strokeOf(l) === '#939498' || strokeOf(l) === '#939497');
  /* 2 条轴线 + 6 个 Y 刻度 + 2 条零线 = 10 */
  check('轴线 / 零线 / 刻度共 10 条', greyLine.length === 10, greyLine.length + ' 条');
  check('Y 轴 6 个刻度（0~50 步长 10）',
    texts().filter((x) => x.getAttribute('text-anchor') === 'end').length === 6,
    texts().filter((x) => x.getAttribute('text-anchor') === 'end').length + ' 个');

  /* ---- 设置联动 ---- */
  const setStyle = async (patch) => {
    await win.eval(`(function(){
      const el = document.querySelector('[data-bind="${patch.k}"]');
      if (!el) return 'no-el';
      el.value = ${JSON.stringify(patch.v)};
      el.dispatchEvent(new Event('input', { bubbles: true }));
      el.dispatchEvent(new Event('change', { bubbles: true }));
      return 'ok';
    })()`);
    await sleep(320);
  };

  /* 换成百分比定位：2021(125%) 应变成最高点 */
  await setStyle({ k: 'style.posBy', v: 'pct' });
  const cs2 = circles();
  check('切百分比定位后点数不变', cs2.length === 8, cs2.length + ' 个');
  check('切百分比定位：2021(125%) 变成最高点',
    +cs2[4].getAttribute('cy') < +cs2[7].getAttribute('cy'),
    'cy2021=' + cs2[4].getAttribute('cy') + ' cy2024=' + cs2[7].getAttribute('cy'));

  await setStyle({ k: 'style.posBy', v: 'diff' });

  /* 关百分比标签 */
  await win.eval(`(function(){
    const el = document.querySelector('[data-bind="style.pctOn"]');
    el.checked = false; el.dispatchEvent(new Event('change', { bubbles: true }));
  })()`);
  await sleep(300);
  check('关掉百分比后没有 % 标签', texts().filter((x) => /%$/.test(x.textContent)).length === 0);

  /* 差值标签关掉 */
  await win.eval(`(function(){
    const el = document.querySelector('[data-bind="style.valOn"]');
    el.checked = false; el.dispatchEvent(new Event('change', { bubbles: true }));
  })()`);
  await sleep(300);
  const noVal = texts().map((x) => x.textContent);
  check('关掉数值后仍保留年份', noVal.filter((x) => /^20\d\d$/.test(x)).length === 8);
  check('关掉数值后差值 19 不再出现', noVal.indexOf('19') < 0);

  /* 图例可关 */
  await win.eval(`(function(){
    const el = document.querySelector('[data-bind="style.legendOn"]');
    el.checked = false; el.dispatchEvent(new Event('change', { bubbles: true }));
  })()`);
  await sleep(300);
  check('关掉图例后没有 A公司', texts().map((x) => x.textContent).indexOf('A公司') < 0);

  const bad = out.filter((x) => !x).length;
  console.log('\n' + (out.length - bad) + '/' + out.length + ' 通过');
  win.close();
  process.exit(bad ? 1 : 0);
})();
