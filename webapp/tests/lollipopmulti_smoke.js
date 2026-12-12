/* 分组棒棒糖图工具卡冒烟：图库有卡 → 点开挂载 → 示例出图 → 三页签五分组。
 *
 * 运行：node webapp/tests/lollipopmulti_smoke.js http://127.0.0.1:8023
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
  const card = charts.find ? charts.find((c) => c.id === 'lollipop_group') : null;
  check('目录含 lollipop_group 卡', !!card);
  check('工具卡 tool=lollipopmulti', !!card && card.tool === 'lollipopmulti', card && card.tool);

  await win.eval(`location.hash = '#/figure/lollipop_group'`);
  await sleep(300);
  const mounted = await waitFor(doc, '#tk-plot svg', sleep, 3000);
  check('工具页挂载并出图', mounted);

  const svg = doc.querySelector('#tk-plot svg');
  const svgTxt = svg ? svg.outerHTML : '';
  const lines = svg ? svg.querySelectorAll('line').length : 0;
  const paths = svg ? svg.querySelectorAll('path').length : 0;
  /* 20 个类别 × 3 个 Type = 60 个饼扇区 path */
  check('饼扇区 60 个（20 类 × 3 组）', paths === 60, paths + ' 个 path');
  /* 20 根竖线 + 网格/轴线 */
  check('竖线 ≥ 20 根', lines >= 20, lines + ' 条 line');
  check('扇形是 A 弧命令', / A[\d.]+ [\d.]+ 0 [01] 1 /.test(svgTxt));
  check('X 标签含 P18 与 P3', svgTxt.includes('>P18<') && svgTxt.includes('>P3<'));
  check('图例含三个 Type',
    ['>变量1<', '>变量2<', '>变量3<'].every((t) => svgTxt.includes(t)));
  check('X 标签旋转（rotate）', /transform="rotate\(-45/.test(svgTxt));
  check('Y 轴刻度从 0 起', svgTxt.includes('>0<'));

  const bodyText = doc.body.textContent || '';
  check('三页签齐全', ['上传数据', '图形设置', '说明'].every((s) => bodyText.includes(s)));
  check('图形设置五分组',
    ['文本样式', '标题设置', '图形设置', '图形颜色', '图形大小'].every((s) => bodyText.includes(s)));
  check('导出四格式按钮',
    ['svg', 'png', 'pdf', 'tiff'].every((k) => !!doc.querySelector('[data-exp="' + k + '"]')));
  check('状态栏报类别与 Type 数', /个类别、3 个 Type/.test(bodyText));
  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const passed = out.filter(Boolean).length;
  console.log(`\n${passed}/${out.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(passed === out.length ? 0 : 1);
})();
