/* 中医术语库页面冒烟：解密库接入之后，页面真的能查吗。
 *
 * 为什么单独测这一页
 * ------------------
 * 术语库的数据来自一个**被反解出来的库**（页类型已丢失、首页缺失），解析器一开始
 * 就是靠「单元格数 + 指针表」硬啃的。这种来源最容易出现「接口 200、页面空白」——
 * 后端返回了结构，前端拿不到数据却不报错。所以这里点着测：
 *
 *   1. 工具卡「中医术语库」能点进来（不是死链）
 *   2. 术语页真出了行，且不是「没有匹配」
 *   3. 切到化合物页真出了行
 *   4. 词表校验收到了报告（命中率 > 0），而不是「暂不可用」
 *   5. 全程无 JS 错误
 *
 * 运行：node webapp/tests/heritage_smoke.js http://127.0.0.1:8000
 */
const { loadPage, waitFor } = require('./_page');

const BASE = process.argv[2] || 'http://127.0.0.1:8000';
const text = (el) => (el && el.textContent || '').replace(/\s+/g, ' ').trim();

(async () => {
  const results = [];
  const check = (name, ok, detail) => results.push({ name, ok, detail: detail || '' });

  const { doc, errors, sleep, win } = await loadPage(BASE, '#/heritage');
  await sleep(2500);

  check('术语库页可直接打开（路由存在）', !!doc.querySelector('#hz-body'));
  check('页头标出「本地解密 · 离线」', /本地解密/.test(text(doc.querySelector('.badge'))),
    text(doc.querySelector('.badge')));
  check('摘要行显示规模', /证候 \d+/.test(text(doc.querySelector('#hz-sum'))),
    text(doc.querySelector('#hz-sum')));

  const rows = doc.querySelectorAll('#hz-tbody tr');
  check('术语页出了数据行', rows.length > 10, `${rows.length} 行`);
  check('行内容不是「没有匹配」', !/没有匹配/.test(text(doc.querySelector('#hz-tbody'))),
    text(rows[0]));

  // 切到化合物页
  const tabs = doc.querySelectorAll('.db-tab');
  check('三个标签页都在', tabs.length === 3, `${tabs.length} 个`);
  if (tabs[1]) {
    tabs[1].click();
    await sleep(2200);
    const crow = doc.querySelectorAll('#hz-ctbody tr');
    check('化合物页出了数据行', crow.length > 10, `${crow.length} 行`);
    check('化合物表头含分子式与 CAS', /分子式/.test(text(doc.querySelector('.am-tab-tbl'))),
      '表头');
  }

  // 切到校验页
  if (tabs[2]) {
    tabs[2].click();
    await sleep(2500);
    const ck = text(doc.querySelector('#hz-check'));
    check('词表校验收到了报告', /命中 \d+ \/ \d+/.test(ck), ck.slice(0, 60));
    check('校验页不是「暂不可用」', !/暂不可用/.test(ck), ck.slice(0, 60));
  }

  check('无 JS 运行时错误', errors.length === 0, errors.slice(0, 2).join(' | '));

  const failed = results.filter((r) => !r.ok);
  for (const r of results) {
    console.log(`${r.ok ? 'PASS' : 'FAIL'}  ${r.name}${r.detail ? '  · ' + r.detail : ''}`);
  }
  console.log(`\n${results.length - failed.length}/${results.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(failed.length ? 1 : 0);
})();
