/* 临床统计页冒烟：研究步骤、方法条、搜索、深链接、数据区（单个内置示例 + 上传区）。
 *
 * 运行：JSDOM_PATH=… node webapp/tests/stats_smoke.js http://127.0.0.1:8000
 */
'use strict';
const { loadPage, waitFor } = require('./_page');

const BASE = process.argv[2] || 'http://127.0.0.1:8000';
const text = (el) => (el && el.textContent || '').replace(/\s+/g, ' ').trim();

(async () => {
  const { doc, errors, sleep, win } = await loadPage(BASE, '#/stats');
  const out = [];
  const check = (n, ok, d) => {
    out.push(ok);
    console.log((ok ? '  ok   ' : '  FAIL ') + n + (d ? '  → ' + d : ''));
  };

  const ready = await waitFor(doc, '.sx-step', sleep, 80);
  check('统计页按研究步骤渲染', ready);
  if (!ready) { win.close(); process.exit(1); }

  // App 是 const 声明，不挂在 window 上，只能在本页上下文里取
  const caps = win.eval('App.catalog.caps.filter((c) => c.line === "stats")');
  const steps = [...doc.querySelectorAll('.sx-step')];
  const counts = steps.map((s) => +text(s.querySelector('.sx-c')));
  check('步骤数 = 10', steps.length === 10, steps.length + ' 步');
  check('方法总数与目录一致（没有丢进「其他」）',
    counts.reduce((a, b) => a + b, 0) === caps.length, counts.join('+') + ' vs ' + caps.length);
  check('每步都写了用途', steps.every((s) => text(s.querySelector('.sx-t small')).length > 3));
  check('当前步骤高亮一个', doc.querySelectorAll('.sx-step.on').length === 1,
    text(doc.querySelector('.sx-step.on b')));

  // ---- 方法条 ----
  const chips = () => [...doc.querySelectorAll('.sx-m')];
  check('方法条列出当前步骤的全部方法',
    chips().length === counts[0], chips().length + ' 个');
  check('选中的方法唯一', doc.querySelectorAll('.sx-m.on').length === 1);

  // ---- 需要数据的方法：单个内置示例 + 上传区 ----
  const t1 = caps.find((c) => c.name === 'table1');
  win.location.hash = '#/stats/' + encodeURIComponent(t1.entry);
  await sleep(1800);
  check('切到基线表后落在「描述与基线表」这一步',
    text(doc.querySelector('.sx-step.on b')) === '描述与基线表', text(doc.querySelector('.sx-step.on b')));
  check('R 方法带 R 标记', !!doc.querySelector('.sx-m .sx-r'), doc.querySelectorAll('.sx-m .sx-r').length + ' 个');
  await waitFor(doc, '#r-dataset', sleep, 80);
  check('有内置示例卡', !!doc.getElementById('r-ex'));
  check('没有几百张表的下拉', !doc.getElementById('r-demo'));
  check('有上传区', !!doc.getElementById('r-drop'));
  check('示例已载入并显示行列', /已载入/.test(text(doc.getElementById('r-dataset'))),
    text(doc.getElementById('r-dataset')).slice(0, 60));
  check('示例卡默认选中', doc.getElementById('r-ex').classList.contains('on'));
  check('表单已挂载', !!doc.getElementById('r-run'));
  // 第 1 步是样本量计算，不需要数据：不该出现数据区
  check('不需要数据的方法没有数据区',
    win.eval(`!App.catalog.caps.find((c) => c.name === 'samplesize').needs_data`));

  // ---- 切步骤 ----
  steps[5].click();
  await sleep(1200);
  check('点第 6 步跳到该步第一个方法',
    /^#\/stats\//.test(win.location.hash) && text(doc.querySelector('.sx-step.on b')) === text(steps[5].querySelector('b')),
    win.location.hash + ' · ' + text(doc.querySelector('.sx-step.on b')));
  check('右栏标题跟着换', text(doc.querySelector('#sx-head h2')) === text(steps[5].querySelector('b')),
    text(doc.querySelector('#sx-head h2')));
  check('方法条换成该步的方法', chips().length === counts[5], chips().length + ' vs ' + counts[5]);
  check('底部给出下一步', /接着做/.test(text(doc.querySelector('.sx-next'))), text(doc.querySelector('.sx-next')));

  // ---- 搜索（跨步骤）----
  const q = doc.getElementById('sx-q');
  q.value = 'psm';
  q.dispatchEvent(new win.Event('input', { bubbles: true }));
  await sleep(200);
  const hits = chips().map(text);
  check('搜索跨步骤命中 PSM', hits.length >= 5 && hits.every((t) => /PSM/i.test(t)),
    hits.join(' / '));
  check('搜索结果标出所属步骤', hits.some((t) => /混杂控制/.test(t)), hits[0]);
  q.value = '没有这个叫法';
  q.dispatchEvent(new win.Event('input', { bubbles: true }));
  check('无匹配时给出换词提示', /没有匹配/.test(text(doc.getElementById('sx-ms'))));
  q.value = '';
  q.dispatchEvent(new win.Event('input', { bubbles: true }));
  check('清空搜索回到当前步骤', chips().length === counts[5], chips().length + ' 个');

  // ---- 深链接：旧书签 #/stats/<entry> 落到对应步骤 ----
  const meta = caps.find((c) => c.name === 'meta');
  win.location.hash = '#/stats/' + encodeURIComponent(meta.entry);
  await sleep(1500);
  check('深链接落到 Meta 分析这一步',
    text(doc.querySelector('.sx-step.on b')) === 'Meta 分析', text(doc.querySelector('.sx-step.on b')));
  check('深链接选中对应方法', text(doc.querySelector('.sx-m.on')).includes('Meta'), text(doc.querySelector('.sx-m.on')));
  check('最后一步的下一步是去作图',
    /数据作图/.test(text(doc.querySelector('.sx-next'))), text(doc.querySelector('.sx-next')));

  // ---- 两份数据的方法：第二份也有示例卡 ----
  const merge = caps.find((c) => c.name === 'merge');
  win.location.hash = '#/stats/' + encodeURIComponent(merge.entry);
  await sleep(1500);
  check('合并类方法给第二份数据', !!doc.getElementById('r-ex2') && !!doc.getElementById('r-drop2'));
  check('第二份示例已载入', /合并表示例B/.test(text(doc.getElementById('r-dataset2'))),
    text(doc.getElementById('r-dataset2')));

  const errs = errors.filter((e) => !/scrollTo|Not implemented/.test(e));
  check('无 JS 运行时错误', errs.length === 0, errs.slice(0, 2).join(' | '));

  const bad = out.filter((x) => !x).length;
  console.log('\n' + (out.length - bad) + '/' + out.length + ' 通过');
  win.close();
  process.exit(bad ? 1 : 0);
})().catch((e) => { console.error('FATAL', (e && e.stack) || e); process.exit(1); });
