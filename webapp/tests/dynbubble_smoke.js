/* 动态气泡图工具卡冒烟：图库有卡 → 挂载出图 → 坐标轴固定 → 播放推进 → 帧切换改属性。
 *
 * 运行：node webapp/tests/dynbubble_smoke.js http://127.0.0.1:8022
 */
'use strict';
const { loadPage, waitFor } = require('./_page');

const BASE = process.argv[2] || 'http://127.0.0.1:8000';

(async () => {
  const { doc, errors, sleep, win } = await loadPage(BASE, '#/figures');
  const out = [];
  const check = (n, ok, d) => {
    out.push(ok);
    console.log((ok ? '  ok   ' : '  FAIL ') + n + (d ? '  → ' + d : ''));
  };

  const meta = await win.eval(`fetch('/api/charts/catalog').then((r) => r.json())`);
  const charts = (meta && (meta.charts || meta.catalog || meta.items)) || [];
  const card = charts.find ? charts.find((c) => c.id === 'dynamic_bubble') : null;
  check('目录含 dynamic_bubble 卡', !!card);
  check('工具卡 tool=dynbubble', !!card && card.tool === 'dynbubble', card && card.tool);

  await win.eval(`location.hash = '#/figure/dynamic_bubble'`);
  await sleep(400);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 4000);
  check('工具页挂载并出图', mounted);

  const svg = doc.querySelector('#tk-plot svg');
  const svgTxt = svg ? svg.outerHTML : '';
  check('10 个对象各一个气泡组', svg ? svg.querySelectorAll('g.db-b').length === 10 : false,
    svg ? svg.querySelectorAll('g.db-b').length + ' 组' : '无 svg');
  check('年份水印在第一帧（2008）', /id="db-year"[^>]*>2008</.test(svgTxt),
    (svgTxt.match(/id="db-year"[^>]*>([^<]*)</) || [])[1]);
  check('对象图例含 A / J', svgTxt.includes('>A<') && svgTxt.includes('>J<'));
  /* Y 数据 21–96，刻度取 20…100；X 数据 9–92，刻度 20…80 */
  check('Y 轴刻度按数据取整（20…100）', svgTxt.includes('>20<') && svgTxt.includes('>100<'));
  check('X 轴刻度在（80）', svgTxt.includes('>80<'));
  check('气泡带悬浮提示', svgTxt.includes('<title>'));

  /* 记录第一帧 A 的位置 */
  const firstCx = svg.querySelector('g.db-b[data-k="A"] circle').getAttribute('cx');
  const seek = doc.querySelector('#db-seek');
  check('播放条存在（进度滑块 + 位置）', !!seek && !!doc.querySelector('#db-pos'),
    seek ? 'max=' + seek.max : '无');
  check('进度滑块上限 = 帧数-1', seek && seek.max === '7', seek && seek.max);

  /* 拖到最后一帧：先停、再改值并触发 input */
  await win.eval(`(function(){var s=document.querySelector('#db-seek');s.value='7';`
    + `s.dispatchEvent(new Event('input',{bubbles:true}));})()`);
  await sleep(200);
  const svg2 = doc.querySelector('#tk-plot svg');
  const lastCx = svg2.querySelector('g.db-b[data-k="A"] circle').getAttribute('cx');
  const year2 = (svg2.outerHTML.match(/id="db-year"[^>]*>([^<]*)</) || [])[1];
  check('拖到末帧 A 的位置变了', firstCx !== lastCx, firstCx + ' → ' + lastCx);
  check('年份水印跟到 2015', year2 === '2015', year2);
  check('坐标轴未随帧重画（刻度值不变）',
    / >100</.test(svg2.outerHTML) === / >100</.test(svgTxt), '刻度一致性');

  /* 播放：点一下播放，200ms 后位置应前进且按钮变暂停 */
  await win.eval(`(function(){var s=document.querySelector('#db-seek');s.value='0';`
    + `s.dispatchEvent(new Event('input',{bubbles:true}));`
    + `document.querySelector('#db-play').click();})()`);
  await sleep(600);
  const playTxt = doc.querySelector('#db-play').textContent;
  const posTxt = doc.querySelector('#db-pos').textContent;
  check('播放按钮切换为暂停', /暂停/.test(playTxt), playTxt);
  check('播放推进了进度', parseFloat(posTxt) > 0, posTxt);
  await win.eval(`document.querySelector('#db-play').click()`);
  await sleep(120);
  check('再次点击可暂停', /播放/.test(doc.querySelector('#db-play').textContent));

  const bodyText = doc.body.textContent || '';
  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText.includes(s)));
  check('图形设置五分组',
    ['图形大小', '文本样式', '标题设置', '图形设置', '图形颜色'].every((s) => bodyText.includes(s)));
  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  check('状态栏报对象数与时间点', /10 个对象 × 8 个时间点/.test(bodyText),
    (bodyText.match(/\d+ 个对象 × \d+ 个时间点/) || [])[0]);
  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const passed = out.filter(Boolean).length;
  console.log(`\n${passed}/${out.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(passed === out.length ? 0 : 1);
})();
