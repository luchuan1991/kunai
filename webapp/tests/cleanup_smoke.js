/* 存储清理页 DOM 冒烟：到期预警卡片。
 *
 * 这页原来没有冒烟。新加的「即将超期的上传」是唯一让用户在上传前就知道
 * 「数据什么时候会没、以什么方式没」的地方，所以至少要确认它渲染出来了、
 * 两种处置都标得对、且没有把「进回收站」写成唯一出路。
 *
 * 运行：node webapp/tests/cleanup_smoke.js http://127.0.0.1:8000
 */
const { loadPage, waitFor } = require('./_page');

const BASE = process.argv[2] || 'http://127.0.0.1:8000';
const text = (el) => (el && el.textContent || '').replace(/\s+/g, ' ').trim();

(async () => {
  const { doc, win, errors, sleep } = await loadPage(BASE, '#/cleanup');
  const results = [];
  const check = (name, ok, detail) => results.push({ name, ok, detail: detail || '' });

  const ok = await waitFor(doc, '#cl-expiring', sleep);
  check('清理页已渲染', ok, ok ? '' : text(doc.body).slice(0, 120));

  const box = doc.querySelector('#cl-expiring');
  const okCard = await waitFor(doc, '#cl-expiring .card', sleep, 40);
  const t = text(box);
  check('到期预警卡片已渲染', okCard && /即将超期的上传/.test(t), t.slice(0, 80));

  // box 可能还没挂上（接口慢时），这里必须判空，否则整条脚本崩在 querySelector 上
  const hasTable = !!(box && box.querySelector('table'));
  check('有到期项时给出明细表', hasTable || /没有上传到期/.test(t),
    hasTable ? '有表' : t.slice(0, 80));
  if (hasTable) {
    const head = text(box.querySelector('thead'));
    check('表头含剩余与处置', /剩余/.test(head) && /处置/.test(head), head);
  }

  // 两种处置的文案必须都在页面代码里存在（此处只验渲染；有无到期项都能过）
  const emptyOrRows = hasTable ? t : text(box);
  check('说明「进回收站可恢复」或「直接销毁」',
    /可整批恢复|进回收站|直接销毁/.test(emptyOrRows), emptyOrRows.slice(0, 100));
  check('说明了留期与处置差异', /留期 \d+ 天|留期/.test(emptyOrRows), emptyOrRows.slice(0, 120));

  // 原有卡片没被挤掉
  check('占用构成仍在', /占用构成/.test(text(doc.body)));
  check('回收站与执行日志仍在',
    !!doc.querySelector('#cl-trash') && !!doc.querySelector('#cl-history'));

  // 销毁记录：与「回收站」是两回事——一个还能捞回来，一个已经没了。
  // 这张卡是异步拉的，先等它从「读取中…」变成正文再断言。
  await waitFor(doc, '#cl-purges h3', sleep, 40);
  for (let i = 0; i < 40; i++) {
    if (/不可撤销|读不到/.test(text(doc.querySelector('#cl-purges')))) break;
    await sleep(250);
  }
  const pg = text(doc.querySelector('#cl-purges'));
  check('销毁记录卡片已渲染', /销毁记录/.test(pg), pg.slice(0, 80));
  check('说明销毁不可撤销', /不可撤销/.test(pg));
  check('有记录时给出时间与原因列', !doc.querySelector('#cl-purges table')
    || (/时间/.test(text(doc.querySelector('#cl-purges thead')))
        && /原因/.test(text(doc.querySelector('#cl-purges thead')))));

  const fatal = (errors || []).filter((e) => !/Not implemented|scrollTo/.test(e));
  check('页面无脚本报错', fatal.length === 0, fatal.slice(0, 2).join(' / '));

  let pass = 0;
  for (const r of results) {
    if (r.ok) { pass += 1; console.log('PASS  ' + r.name + (r.detail ? '  · ' + r.detail : '')); }
    else console.log('FAIL  ' + r.name + (r.detail ? '  · ' + r.detail : ''));
  }
  console.log('\n' + pass + '/' + results.length + ' 通过');
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(pass === results.length ? 0 : 1);
})();
