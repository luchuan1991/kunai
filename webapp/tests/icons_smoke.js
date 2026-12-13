/* 图标检查：确认页面里不再有「字符当图标」，尤其是中医客观化那一项。
 * 运行：JSDOM_PATH=... node webapp/tests/icons_smoke.js http://127.0.0.1:8000
 */
const { loadPage, waitFor } = require('./_page');

const BASE = process.argv[2] || 'http://127.0.0.1:8000';
const text = (el) => (el && el.textContent || '').replace(/\s+/g, ' ').trim();

(async () => {
  // 首页已换成 studio 外壳，能力线卡片挪到概览页（#/overview）
  const { win, doc, errors, sleep } = await loadPage(BASE, '#/overview');
  await waitFor(doc, '.line-card', sleep);

  const results = [];
  const check = (n, ok, d) => results.push({ n, ok, d });

  // 1. 侧栏：按流程分组的 .nav-sec 里，每项一个 svg（不再要求是 nav-scroll 的直接子节点）
  const staticNav = [...doc.querySelectorAll('.sidebar .nav-scroll .nav-item')];
  const noSvg = staticNav.filter((a) => !a.querySelector('.ico svg'));
  // 导航项数会随功能增加而变，这里只要求「每项都有 SVG」，不锁死条数
  check('侧栏每项都有 SVG 图标', staticNav.length >= 10 && noSvg.length === 0,
    `共 ${staticNav.length} 项，缺图标 ${noSvg.length}`);

  // 2. 能力线卡片（概览页）：图标都是 svg。原来的 #nav-lines 已并入侧栏分组
  const lines = [...doc.querySelectorAll('.line-group .line-card')];
  const lineNoSvg = lines.filter((a) => !a.querySelector('b svg'));
  check('能力线全部走 SVG', lines.length >= 6 && lineNoSvg.length === 0,
    `${lines.length} 条，缺 ${lineNoSvg.length}`);

  // 3. 中医客观化：图标里不能出现「中」字，也不能退化成圆点
  const tcm = lines.find((a) => text(a).includes('中医客观化'));
  if (!tcm) {
    check('找到中医客观化卡片', false, '缺失');
  } else {
    const svg = tcm.querySelector('b svg');
    const icoHtml = svg ? svg.outerHTML : '';
    check('中医客观化用 SVG 图标', !!svg, '');
    check('图标里没有「中」字', !!svg && !/中/.test(icoHtml), '');
    // 脉波图标的特征：路径里有多段折线（L 命令 ≥ 4 次）
    // 脉波图标是一条多段折线；兜底图标是一个圆点（r=2.6）。数坐标点比数字母可靠，
    // SVG 允许省略重复的 lineto 命令字母。
    const nums = svg ? (svg.innerHTML.match(/-?\d+(\.\d+)?/g) || []).length : 0;
    check('用的是脉波折线而非兜底圆点',
      !!svg && nums >= 10 && !/r="2.6"/.test(svg.innerHTML),
      `坐标数 ${nums}`);
  }

  // 4. 首页快捷卡片已随 studio 改版下线，图标覆盖由上面第 2 项承担

  // 5. 能力线页标题
  win.location.hash = '#/line/tcm';
  await sleep(700);
  const h1 = doc.querySelector('#title');
  check('能力线标题带 SVG 图标', !!h1.querySelector('.h1-ico svg'), '');
  check('标题文字不带字符图标前缀', text(h1) === '中医客观化', text(h1));

  // 6. 技能市场「批处理工具」分区（原科研工具页的影像工具）每张卡都有分类图标
  win.location.hash = '#/market?sec=batch';
  await sleep(1200);
  await waitFor(doc, '.tool-card', sleep);
  const tcards = [...doc.querySelectorAll('.tool-card')];
  const tNoSvg = tcards.filter((c) => !c.querySelector('.tc-ico svg'));
  check('工具卡都有分类图标', tcards.length >= 40 && tNoSvg.length === 0,
    `${tcards.length} 张，缺 ${tNoSvg.length}`);

  // 7. 各个分类图标互不相同（避免全掉到兜底圆点）
  const sig = new Set(tcards.map((c) => {
    const s = c.querySelector('.tc-ico svg');
    return s ? s.innerHTML.slice(0, 40) : '';
  }));
  check('分类图标不重复（≥5 种）', sig.size >= 5, `${sig.size} 种`);

  console.log('');
  for (const r of results) console.log(`  ${r.ok ? '✓' : '✗'} ${r.n}${r.d ? '  — ' + r.d : ''}`);
  console.log('\nJS 错误：', errors.length ? errors.join(' | ') : '无');
  const bad = results.filter((r) => !r.ok).length;
  console.log(`${results.length - bad}/${results.length} 通过`);
  process.exit(bad || errors.length ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(2); });
