/* 玫瑰气泡图工具卡冒烟：图库有卡 → 点开挂载 → 示例出图 → 扇区/圈层/互转列表正确。
 *
 * 运行：node webapp/tests/rosebubble_smoke.js http://127.0.0.1:8022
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
  const card = charts.find ? charts.find((c) => c.id === 'rose_bubble') : null;
  check('目录含 rose_bubble 卡', !!card);
  check('工具卡 tool=rosebubble', !!card && card.tool === 'rosebubble', card && card.tool);

  await win.eval(`location.hash = '#/figure/rose_bubble'`);
  await sleep(400);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 4000);
  check('工具页挂载并出图', mounted);

  const svg = doc.querySelector('#tk-plot svg');
  const svgTxt = svg ? svg.outerHTML : '';
  const circles = svg ? svg.querySelectorAll('circle').length : 0;
  const paths = svg ? svg.querySelectorAll('path').length : 0;

  /* 20 行 × 6 列：3 列气泡 + 3 列花瓣；再加圈网格 7 个、中心孔 1 个、图例 6 个圆 */
  /* 默认 3 列花瓣 × 20 扇区 = 60 条 path（底带关闭，不再画整圈垫底） */
  check('花瓣 3 列 × 20 扇区', paths === 60, paths + ' 条 path');
  check('气泡圆数量合理', circles >= 60, circles + ' 个 circle');
  check('图例含 6 个列名', ['ordinary', 'normal', 'good', 'fine', 'tiptop', 'special']
    .every((t) => svgTxt.includes('>' + t) || svgTxt.includes(t + '  ')), '图例文本');
  check('气泡分制图例标记', svgTxt.includes('●') && svgTxt.includes('▮'));
  check('扇区标签含 日本 / 巴基斯坦 / 美国',
    ['日本', '巴基斯坦', '美国'].every((t) => svgTxt.includes(t)));
  check('数值写进图里（87 / 77）', svgTxt.includes('>87<') && svgTxt.includes('>77<'));
  check('继承 <title> 悬浮提示', svgTxt.includes('<title>'));

  const bodyText = doc.body.textContent || '';
  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText.includes(s)));
  check('图形设置五分组',
    ['图形颜色', '图表设置', '标题设置', '坐标轴设置', '图形大小'].every((s) => bodyText.includes(s)));
  check('散点/柱状两栏都在', !!doc.querySelector('#rb-list-bubble') && !!doc.querySelector('#rb-list-bar'));
  const nb = doc.querySelector('#rb-nb'), nr = doc.querySelector('#rb-nr');
  check('默认 3 + 3 拆分', nb && nr && nb.textContent === '3' && nr.textContent === '3',
    (nb && nb.textContent) + ' / ' + (nr && nr.textContent));

  /* 把第一列（ordinary）搬到柱状图，花瓣数应 +1 */
  await win.eval(`(function(){var el=document.querySelector('#rb-list-bubble .rb-item');`
    + `if(el) el.dispatchEvent(new MouseEvent('click',{bubbles:true}));`
    + `document.querySelector('#rb-to-bar').click();})()`);
  await sleep(250);
  const nb2 = doc.querySelector('#rb-nb'), nr2 = doc.querySelector('#rb-nr');
  check('→ 箭头把列搬到柱状图', nb2 && nr2 && nb2.textContent === '2' && nr2.textContent === '4',
    (nb2 && nb2.textContent) + ' / ' + (nr2 && nr2.textContent));

  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  check('状态栏报扇区与圈层', /20 个扇区 × 6 圈/.test(bodyText), (bodyText.match(/\d+ 个扇区 × \d+ 圈/) || [])[0]);
  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const passed = out.filter(Boolean).length;
  console.log(`\n${passed}/${out.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(passed === out.length ? 0 : 1);
})();
