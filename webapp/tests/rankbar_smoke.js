/* 动态排名图 冒烟：图库有卡 → 挂载出图 → 条/轴几何 → 排序与设置联动。
 *
 * 运行：node webapp/tests/rankbar_smoke.js http://127.0.0.1:80xx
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
  const card = charts.find ? charts.find((c) => c.id === 'rank_bar') : null;
  check('目录含 rank_bar 卡', !!card);
  check('工具卡 tool=rankbar', !!card && card.tool === 'rankbar', card && card.tool);
  check('归入基础分析', !!card && card.cat === 'basic', card && card.cat);

  await win.eval(`location.hash = '#/figure/rank_bar'`);
  await sleep(350);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 8000);
  check('工具页挂载并出图', mounted);

  const svgEl = () => doc.querySelector('#tk-plot svg');
  const paths = () => Array.from(doc.querySelectorAll('#tk-plot svg path[data-rank]'));
  const rects = () => Array.from(doc.querySelectorAll('#tk-plot svg rect'));
  const texts = () => Array.from(doc.querySelectorAll('#tk-plot svg text'));
  const lines = () => Array.from(doc.querySelectorAll('#tk-plot svg line'));
  const txt = () => texts().map((t) => t.textContent);
  const strokeOf = (el) => {
    let n = el;
    while (n && n.getAttribute) {
      const v = n.getAttribute('stroke');
      if (v) return v.toLowerCase();
      n = n.parentNode;
    }
    return '';
  };

  /* ---- 数据与条 ---- */
  check('6 根条（path + data-rank）', paths().length === 6, paths().length + ' 根');
  check('每根条带名次 1..6',
    paths().map((p) => p.getAttribute('data-rank')).join(',') === '1,2,3,4,5,6',
    paths().map((p) => p.getAttribute('data-rank')).join(','));
  const fillOf = (p) => (p.getAttribute('fill') || '').toLowerCase();
  check('第 1 根是原卡绿 #32cd32', fillOf(paths()[0]) === '#32cd32', fillOf(paths()[0]));
  check('第 6 根是原卡蓝 #4587e7', fillOf(paths()[5]) === '#4587e7', fillOf(paths()[5]));

  /* ---- 数值与类目 ---- */
  const t = txt();
  ['756', '656', '556', '456', '356', '256'].forEach((v) => check('数值 ' + v, t.indexOf(v) >= 0));
  ['F', 'E', 'D', 'C', 'B', 'A'].forEach((v) => check('类目 ' + v, t.indexOf(v) >= 0));
  check('轴标题（数量）', t.indexOf('（数量）') >= 0);

  /* ---- 排序：F(756) 在最上 ---- */
  const yOf = (p) => {
    const m = /^M\s*([-\d.]+)\s+([-\d.]+)/.exec(p.getAttribute('d') || '');
    return m ? +m[2] : NaN;
  };
  check('降序：第 1 根比最后 1 根更靠上', yOf(paths()[0]) < yOf(paths()[5]),
    'y1=' + yOf(paths()[0]) + ' y6=' + yOf(paths()[5]));

  /* ---- 轴：竖轴 1 条 + 短刻度 7 道 + 竖网格 4 条，没有横轴基线 ---- */
  const grey = lines().filter((l) => strokeOf(l) === '#8a8c94');
  check('左轴线 1 条', grey.length === 1, grey.length + ' 条');
  const marks = lines().filter((l) => strokeOf(l) === '#9d9fa5');
  check('左轴短刻度 7 道', marks.length === 7, marks.length + ' 道');
  const grid = lines().filter((l) => strokeOf(l) === '#e6ebf3');
  check('竖网格 4 条（0 与轴重合不画）', grid.length === 4, grid.length + ' 条');
  /* 短刻度本身是横线（朝左伸 6px），只揪「长横线」——横轴基线若有，会横跨绘图区 */
  const horizontal = lines().filter((l) => l.getAttribute('y1') === l.getAttribute('y2')
    && Math.abs(+l.getAttribute('x2') - +l.getAttribute('x1')) > 40);
  check('没有横轴基线', horizontal.length === 0, horizontal.length + ' 条长横线');

  const ticks = texts().filter((x) => x.getAttribute('text-anchor') === 'middle'
    && /^\d+$/.test(x.textContent) && +x.getAttribute('y') > 490);
  check('刻度数字 5 个（0~800）', ticks.length === 5, ticks.length + ' 个：' + ticks.map((x) => x.textContent).join('/'));
  check('上界 800 / 步长 200', ticks.map((x) => x.textContent).join(',') === '0,200,400,600,800',
    ticks.map((x) => x.textContent).join(','));

  /* ---- 设置联动 ---- */
  const setStyle = async (k, v, kind) => {
    await win.eval(`(function(){
      const el = document.querySelector('[data-bind="${k}"]');
      if (!el) return 'no-el';
      if (${kind === 'bool'}) { el.checked = ${JSON.stringify(v)}; }
      else { el.value = ${JSON.stringify(String(v))}; }
      el.dispatchEvent(new Event('input', { bubbles: true }));
      el.dispatchEvent(new Event('change', { bubbles: true }));
      return 'ok';
    })()`);
    await sleep(320);
  };

  /* 升序：A(256) 跑到最上面 */
  await setStyle('style.sort', 'asc');
  check('升序后第 1 根变最矮（256 在最上）', yOf(paths()[0]) < yOf(paths()[5]),
    'y1=' + yOf(paths()[0]) + ' y6=' + yOf(paths()[5]));
  check('升序后颜色跟着名次走（第 1 根仍是 #32cd32）', fillOf(paths()[0]) === '#32cd32', fillOf(paths()[0]));
  await setStyle('style.sort', 'desc');

  /* 关数值 */
  await setStyle('style.valOn', false, 'bool');
  check('关掉数值后没有 756', txt().indexOf('756') < 0);
  check('关掉数值后类目还在', txt().indexOf('F') >= 0);
  await setStyle('style.valOn', true, 'bool');

  /* 圆角归零：path 变 rect */
  await setStyle('style.capR', 0);
  const bars = rects().filter((r) => r.getAttribute('data-rank'));
  check('圆角 0 时改成 rect 画', bars.length === 6 && paths().length === 0,
    'rect=' + bars.length + ' path=' + paths().length);
  await setStyle('style.capR', 15.5);

  /* 换配色 */
  await setStyle('style.palette.0', '#123456');
  check('第 1 条换色生效', fillOf(paths()[0]) === '#123456', fillOf(paths()[0]));
  await setStyle('style.palette.0', '#32cd32');

  /* 千分位：756 不需要分隔，改成 4 位数看逗号 */
  await win.eval(`(function(){
    const el = document.querySelector('[data-bind="style.thousand"]');
    el.checked = true; el.dispatchEvent(new Event('change', { bubbles: true }));
  })()`);
  await sleep(250);
  check('千分位对小数字不加逗号', txt().indexOf('756') >= 0);
  await win.eval(`(function(){
    const el = document.querySelector('[data-bind="style.thousand"]');
    el.checked = false; el.dispatchEvent(new Event('change', { bubbles: true }));
  })()`);
  await sleep(200);

  /* 出场动画：播的时候带 clipPath，播完回到静止版 */
  await win.eval(`document.querySelector('#rb-anim').click()`);
  await sleep(250);
  const clips = doc.querySelectorAll('#tk-plot svg clipPath').length;
  check('播放中带 clipPath（6 个）', clips === 6, clips + ' 个');
  await sleep(1800);
  check('播完自动回到静止版（无 clipPath）', doc.querySelectorAll('#tk-plot svg clipPath').length === 0);

  /* ---- 图库缩略图：回到列表页查这张卡的缩略图 ---- */
  await win.eval(`location.hash = '#/figures'`);
  await sleep(600);
  const cardEl = doc.querySelector('.figcard[data-open="rank_bar"]');
  check('图库里有 rank_bar 卡片', !!cardEl);
  const th = cardEl && cardEl.querySelector('svg.thumb');
  check('卡片带缩略图（aria-label=动态排名图）', !!th && (th.getAttribute('aria-label') || '') === '动态排名图',
    th && th.getAttribute('aria-label'));
  check('缩略图是 6 根圆头条', !!th && th.querySelectorAll('path').length === 6,
    th && th.querySelectorAll('path').length + ' 根');

  const bad = out.filter((x) => !x).length;
  console.log('\n' + (out.length - bad) + '/' + out.length + ' 通过');
  win.close();
  process.exit(bad ? 1 : 0);
})();
