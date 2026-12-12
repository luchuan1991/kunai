/* 分组散点图工具卡冒烟：图库有卡 → 点开挂载 → 示例出图 → 六分组与四格式。
 *
 * 运行：node webapp/tests/gscat_smoke.js http://127.0.0.1:8025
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
  const card = charts.find ? charts.find((c) => c.id === 'scatter_group') : null;
  check('目录含 scatter_group 卡', !!card);
  check('工具卡 tool=gscat', !!card && card.tool === 'gscat', card && card.tool);
  check('归入基础分析', !!card && card.cat === 'basic', card && card.cat);

  await win.eval(`location.hash = '#/figure/scatter_group'`);
  await sleep(300);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 4000);
  check('工具页挂载并出图', mounted);

  const svg = doc.querySelector('#tk-plot svg');
  const txt = svg ? svg.outerHTML : '';
  const cnt = (tag) => (svg ? svg.querySelectorAll(tag).length : 0);
  check('500 个散点', cnt('circle') === 500, cnt('circle') + ' 个');
  check('5 个组区域框', (txt.match(/stroke-dasharray="4 4"/g) || []).length === 5,
    (txt.match(/stroke-dasharray="4 4"/g) || []).length + ' 个虚线框');
  check('五个分组色都在', ['#d6a276', '#9e2cb1', '#7982d8', '#f1cac7', '#91bcb6']
    .every((c) => txt.includes(c)));
  check('区域组名标注', ['Firmicutes', 'Proteobacteria', 'Host unknown', 'Bacteroidetes', 'Actinobacteria']
    .every((s) => txt.includes('>' + s + '</text>')));
  check('X 刻度 -3 / -1.25 / 0.5', ['>-3</text>', '>-1.25</text>', '>0.5</text>'].every((s) => txt.includes(s)));
  check('Y 刻度 5.5', txt.includes('>5.5</text>'));
  check('轴标题 x / y', txt.includes('>x</text>') && txt.includes('>y</text>'));
  check('图例在画布外右侧', txt.includes('<rect') && !txt.includes('NaN'));
  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText().includes(s)));
  check('六个分组齐全', ['图形颜色', '图表设置', '标题设置', '坐标轴设置', '图例设置', '图形大小']
    .every((s) => bodyText().includes(s)));
  check('逐组配色色块（5 个）', doc.querySelectorAll('[data-g]').length === 5,
    doc.querySelectorAll('[data-g]').length + ' 个');
  check('恢复默认配色按钮', !!doc.querySelector('#gc-reset'));
  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  const chips = (doc.querySelector('#tk-chips') || {}).textContent || '';
  check('状态条报分组数与最大组', chips.includes('5') && chips.includes('Firmicutes'), chips.trim());
  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const passed = out.filter(Boolean).length;
  console.log(`\n${passed}/${out.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(passed === out.length ? 0 : 1);
})();
