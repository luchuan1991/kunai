/* 首页能力线分组检查：五组、19 条线不丢、路径条可用。 */
const { loadPage, waitFor } = require('./_page');

const BASE = process.argv[2] || 'http://127.0.0.1:8000';
const text = (el) => (el && el.textContent || '').replace(/\s+/g, ' ').trim();

(async () => {
  // 首页（#/）现在是科研工作台，概览挪到 #/overview；能力线分组在概览页里。
  const { win, doc, errors, sleep } = await loadPage(BASE, '#/overview');
  await waitFor(doc, '.line-group', sleep);
  await sleep(400);
  const total = win.eval('typeof App !== "undefined" && App.catalog ? App.catalog.lines.length : 0');

  const results = [];
  const check = (n, ok, d) => results.push({ n, ok, d });

  const groups = [...doc.querySelectorAll('.line-group')];
  const heads = groups.map((g) => text(g.querySelector('.line-group-h b')));
  check('能力线分成 5 组', groups.length === 5, heads.join(' / '));
  check('组名是论文推进顺序',
    heads.join('|') === '① 数据与特征准备|② 建模与预测|③ 机制、因果与解释|④ 统计与成稿|⑤ 平台设施',
    heads.join('|'));

  const notes = groups.filter((g) => g.querySelector('.line-group-note'));
  check('每组都有定位语', notes.length === 5, `${notes.length}/5`);

  const cards = [...doc.querySelectorAll('.line-group .line-card')];
  check('19 条线一张不丢', total > 0 && cards.length === total,
    `卡片 ${cards.length} / 目录 ${total} 条`);

  const hrefs = new Set(cards.map((a) => a.getAttribute('href')));
  check('卡片链接无重复', hrefs.size === cards.length, `${hrefs.size} 个唯一链接`);

  const groupOf = (kw) => {
    const c = cards.find((a) => text(a).includes(kw));
    if (!c) return null;
    return text(c.closest('.line-group').querySelector('.line-group-h b'));
  };
  check('影像组学在「数据与特征」', (groupOf('影像组学') || '').includes('数据与特征'), groupOf('影像组学'));
  check('机器学习在「建模与预测」', (groupOf('机器学习') || '').includes('建模与预测'), groupOf('机器学习'));
  check('因果推断在「机制、因果」', (groupOf('因果推断') || '').includes('机制因果')
    || (groupOf('因果推断') || '').includes('机制、因果'), groupOf('因果推断'));
  // 卡片上写的是「N 个命令」，不是「N 条」；原来的断言按某个已下线的线名（出版图表）写的，
  // 该线在目录里没有 cap 被过滤掉了，所以改断言「方案编排」——它是稳定存在的成稿类线路。
  check('方案编排在「统计与成稿」', (groupOf('方案编排') || '').includes('统计与成稿'), groupOf('方案编排'));
  // 「缺口复现」不再单独成行：13 个实验已按方法并入各自领域线路，
  // 所以这里断言的是「它消失了」，而不是它还在某组里。
  check('不再有单独的「缺口复现」卡片', groupOf('缺口复现') === null, String(groupOf('缺口复现')));
  const lineCount = (kw) => {
    const c = cards.find((a) => text(a).includes(kw));
    const m = c ? text(c).match(/(\d+)\s*个命令/) : null;
    return m ? parseInt(m[1], 10) : 0;
  };
  check('13 条已并入领域线路（深度学习 ≥ 15）', lineCount('深度学习') >= 15,
    '深度学习 ' + lineCount('深度学习') + ' 个命令');

  const pathbar = [...doc.querySelectorAll('.pathbar [data-jump]')];
  check('路径条 4 段', pathbar.length === 4, pathbar.map(text).join(' → '));
  const before = win.location.hash;
  if (pathbar[0]) { pathbar[0].click(); await sleep(200); }
  check('点击路径条不改路由', win.location.hash === before, win.location.hash);

  console.log('');
  for (const r of results) console.log(`  ${r.ok ? '✓' : '✗'} ${r.n}${r.d ? '  — ' + r.d : ''}`);
  console.log('\nJS 错误：', errors.length ? errors.join(' | ') : '无');
  const bad = results.filter((r) => !r.ok).length;
  console.log(`${results.length - bad}/${results.length} 通过`);
  process.exit(bad || errors.length ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(2); });
