/* 分组棒棒糖图·色带冒烟：图库有卡 → 点开挂载 → 示例出图 → 色带/棒棒/刻度/面板。
 *
 * 运行：node webapp/tests/lolband_smoke.js http://127.0.0.1:8027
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
  const bodyText = () => doc.body.textContent || '';

  const meta = await win.eval(`fetch('/api/charts/catalog').then((r) => r.json())`);
  const charts = (meta && (meta.charts || meta.catalog || meta.items)) || [];
  const card = charts.find ? charts.find((c) => c.id === 'lollipop_band') : null;
  check('目录含 lollipop_band 卡', !!card);
  check('工具卡 tool=lolband', !!card && card.tool === 'lolband', card && card.tool);
  check('归入基础分析', !!card && card.cat === 'basic', card && card.cat);

  await win.eval(`location.hash = '#/figure/lollipop_band'`);
  await sleep(300);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 4000);
  check('工具页挂载并出图', mounted);

  const svg = doc.querySelector('#tk-plot svg');
  const txt = svg ? svg.outerHTML : '';
  const cnt = (tag) => (svg ? svg.querySelectorAll(tag).length : 0);
  check('35 个圆点', cnt('circle') === 35, cnt('circle') + ' 个');
  check('35 根棒棒', (txt.match(/stroke-linecap="butt"/g) || []).length === 35,
    (txt.match(/stroke-linecap="butt"/g) || []).length + ' 根');
  check('35 段色带', (txt.match(/<rect[^>]*width="26\.0"/g) || []).length === 35,
    (txt.match(/<rect[^>]*width="26\.0"/g) || []).length + ' 段');
  check('五组色都在', ['#a0a0a0', '#8fbe4e', '#6da6c3', '#609b63', '#cd747a'].every((c) => txt.includes(c)));
  check('X 刻度 0/3/6/9/12/15/18',
    ['>0</text>', '>3</text>', '>6</text>', '>9</text>', '>12</text>', '>15</text>', '>18</text>']
      .every((s) => txt.includes(s)));
  check('轴标题 X轴', txt.includes('>X轴</text>'));
  check('条目名右对齐（text-anchor="end"）', (txt.match(/text-anchor="end"/g) || []).length >= 35);
  check('长条目名完整未截断', txt.includes('Tropane, piperidine and pyridine alkaloid biosynthesis'));
  check('色带带 tooltip 组名', txt.includes('<title>WB</title>'));
  check('无 NaN / undefined', !/NaN|undefined/.test(txt));
  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText().includes(s)));
  check('五个分组齐全', ['文本样式', '标题设置', '图形设置', '图形颜色', '图形大小']
    .every((s) => bodyText().includes(s)));
  check('逐组配色色块（5 个）', doc.querySelectorAll('[data-g]').length === 5,
    doc.querySelectorAll('[data-g]').length + ' 个');
  check('恢复默认配色按钮', !!doc.querySelector('#lb-reset'));
  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  const chips = (doc.querySelector('#tk-chips') || {}).textContent || '';
  check('状态条报分组数与最大组', chips.includes('分组 5') && chips.includes('最大组 SubC 10'), chips.trim());
  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const passed = out.filter(Boolean).length;
  console.log(`\n${passed}/${out.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(passed === out.length ? 0 : 1);
})();
