/* 血液透析知识库 DOM 冒烟：在 jsdom 里真实渲染四个页签。
 *
 * 后端契约测试证明「接口返回对」，这里证明「页面把对的返回渲染成了能用的界面」：
 * 图谱画出来没有、问答的出处列没列、选题点开有没有大纲与初稿、入库表单拦不拦 PHI。
 *
 * 运行：node webapp/tests/hd_smoke.js http://127.0.0.1:8000
 */
const { loadPage, waitFor } = require('./_page');

const BASE = process.argv[2] || 'http://127.0.0.1:8000';
const text = (el) => (el && el.textContent || '').replace(/\s+/g, ' ').trim();

(async () => {
  const { doc, errors, sleep, win } = await loadPage(BASE, '#/hd');

  const results = [];
  const check = (name, ok, detail) => results.push({ name, ok, detail: detail || '' });

  // ---- 1. 首屏 ----
  const okHero = await waitFor(doc, '.tcm-hero', sleep);
  const hero = doc.querySelector('.tcm-hero');
  check('首屏渲染', okHero && !!hero);
  check('标题写明领域', text(hero).includes('血液透析'), text(hero).slice(0, 40));
  check('显示库规模', /实体/.test(text(hero)) && /关系/.test(text(hero)), text(hero).slice(0, 90));

  const tabs = [...doc.querySelectorAll('#hd-tabs .tcm-seg')].map(text);
  check('四个页签齐全', tabs.length === 4, tabs.join('/'));
  check('页签顺序符合使用顺序',
    ['知识图谱', '证据问答', '选题与初稿', '入库与维护'].every((t, i) => tabs[i] === t), tabs.join('/'));

  // ---- 2. 图谱页 ----
  await waitFor(doc, '#hd-canvas svg', sleep);
  const circles = doc.querySelectorAll('#hd-canvas .hd-node');
  check('图谱节点已绘制', circles.length > 5, String(circles.length));
  check('图谱连线已绘制', doc.querySelectorAll('#hd-canvas line').length > 5,
    String(doc.querySelectorAll('#hd-canvas line').length));
  check('连线带关系提示', !!doc.querySelector('#hd-canvas line title'));

  circles[0].dispatchEvent(new win.Event('click', { bubbles: true }));
  await sleep(120);
  const info = doc.querySelector('#hd-nodeinfo .hd-info');
  check('点节点弹出详情', !!info && text(info).length > 10, text(info).slice(0, 50));
  check('详情含类型标签', !!info && !!info.querySelector('.chip'));

  // 搜索框展开某个实体
  const seed = doc.querySelector('#hd-seed');
  if (seed) {
    seed.value = '内瘘狭窄';
    doc.querySelector('#hd-go').click();
    await sleep(700);
    check('按实体重绘子图', doc.querySelectorAll('#hd-canvas .hd-node').length > 3,
      String(doc.querySelectorAll('#hd-canvas .hd-node').length));
  }

  // ---- 3. 证据问答 ----
  const askTab = [...doc.querySelectorAll('#hd-tabs [data-tab]')].find((b) => b.dataset.tab === 'ask');
  askTab.click();
  await waitFor(doc, '#hd-q', sleep);
  const llmBox = doc.querySelector('#hd-use-llm');
  if (llmBox) { llmBox.checked = false; }          // 冒烟不依赖外部模型
  doc.querySelector('#hd-q').value = '内瘘狭窄怎么治疗？';
  doc.querySelector('#hd-ask-go').click();
  await waitFor(doc, '#hd-ans .hd-ans', sleep, 60);
  const ans = doc.querySelector('#hd-ans .hd-ans');
  const ansTxt = text(ans);
  check('问答返回内容', !!ans && ansTxt.length > 20, ansTxt.slice(0, 60));
  check('标注答案模式', /证据原文|大模型 \+ 证据|无证据/.test(ansTxt));
  check('列出证据出处编号', /\[S\d\]/.test(ansTxt));
  check('出处标出是否已核对', /待核对|已核对/.test(ansTxt));
  check('给出证据三元组表', !!ans.querySelector('details .tbl'));
  check('附免责声明', ansTxt.includes('投稿引用前') || ansTxt.includes('不替代临床判断'));

  // 库外问题必须明说"没查到"
  doc.querySelector('#hd-q').value = '量子纠缠对股票的影响';
  doc.querySelector('#hd-ask-go').click();
  await sleep(1200);
  const none = text(doc.querySelector('#hd-ans'));
  check('库外问题直说没查到', /没有匹配|无证据/.test(none), none.slice(0, 60));

  // ---- 4. 选题与初稿 ----
  [...doc.querySelectorAll('#hd-tabs [data-tab]')].find((b) => b.dataset.tab === 'paper').click();
  await waitFor(doc, '.hd-topic', sleep, 60);
  const topics = doc.querySelectorAll('.hd-topic');
  check('选题卡片已渲染', topics.length >= 2, String(topics.length));
  check('选题带可行性/新颖度', text(topics[0]).includes('可行性') && text(topics[0]).includes('新颖度'),
    text(topics[0]).slice(0, 60));

  topics[0].dispatchEvent(new win.Event('click', { bubbles: true }));
  await sleep(400);
  const detail = doc.querySelector('#hd-paper-body .card') || doc.querySelector('#hd-paper-body');
  const dTxt = text(detail);
  check('点开选题给出设计', dTxt.includes('设计'), dTxt.slice(0, 60));
  check('给出需要的数据', dTxt.includes('需要的数据'));
  check('给出动笔前必须补的缺口', dTxt.includes('动笔前必须补'));

  doc.querySelector('#hd-do-outline').click();
  await sleep(900);
  const secs = doc.querySelectorAll('#hd-outline .hd-sec');
  check('生成结构大纲', secs.length >= 5, String(secs.length));
  check('大纲含 Methods 与 Discussion',
    text(doc.querySelector('#hd-outline')).includes('Methods')
    && text(doc.querySelector('#hd-outline')).includes('Discussion'));

  doc.querySelector('#hd-do-draft').click();
  await waitFor(doc, '#hd-draft .hd-pre', sleep, 60);
  const draft = text(doc.querySelector('#hd-draft .hd-pre'));
  check('生成投稿初稿', draft.length > 200, String(draft.length));
  check('初稿只有占位没有结果数值', draft.includes('【待填') && !/P\s*=\s*0?\.\d/.test(draft));
  check('初稿带引用位', /〔S\d〕/.test(draft));
  check('有复制与下载按钮',
    !!doc.querySelector('#hd-copy') && !!doc.querySelector('#hd-dl'));

  // ---- 5. 入库与维护（含核对状态卡） ----
  [...doc.querySelectorAll('#hd-tabs [data-tab]')].find((b) => b.dataset.tab === 'ingest').click();
  await sleep(300);
  const form = (doc.querySelector('#hd-s-id') || {}).closest
    ? doc.querySelector('#hd-s-id').closest('.hd-form') : null;
  check('入库表单已渲染', !!form);
  check('要求来源编号与标题',
    !!doc.querySelector('#hd-s-id') && !!doc.querySelector('#hd-s-title'));
  check('可选证据等级', !!doc.querySelector('#hd-s-level'));
  check('说明写入位置', text(doc.querySelector('#hd-body')).includes('hd_user.json'));
  check('有重载与导出入口',
    !!doc.querySelector('#hd-do-reload') && !!doc.querySelector('#hd-do-cypher'));

  // 核对状态卡：三个数必须分开显示，且明写「来源已核推不出关系已核」
  const vcard = doc.querySelector('#hd-body .card');
  const vTxt = text(vcard);
  check('核对状态卡在入库页顶部', /核对状态/.test(vTxt), vTxt.slice(0, 60));
  check('书目 / 来源 / 关系三个数分开显示',
    /书目已核/.test(vTxt) && /来源引文已核/.test(vTxt) && /关系已核/.test(vTxt));
  check('关系数带分母', /关系已核\s*\d+\s*\/\s*\d+/.test(vTxt),
    (vTxt.match(/关系已核\s*\d+\s*\/\s*\d+/) || [''])[0]);
  check('明写来源已核推不出关系已核', /不能/.test(vTxt) && /盖章/.test(vTxt));
  check('来源已核不超过来源总数', (() => {
    const m = vTxt.match(/来源引文已核\s*(\d+)\s*\/\s*(\d+)/);
    return m ? Number(m[1]) <= Number(m[2]) : false;
  })(), (vTxt.match(/来源引文已核\s*\d+\s*\/\s*\d+/) || [''])[0]);

  // 出处与等级不符：指南下面挂队列/机制结论，核也核不出来，必须单独警示
  check('单列「出处与等级不符」', /出处与等级不符\s*\d+\s*条/.test(vTxt),
    (vTxt.match(/出处与等级不符\s*\d+\s*条/) || [''])[0]);
  check('说明「先改出处，别急着核」', /先改出处/.test(vTxt) && /出处写错/.test(vTxt));
  check('给出三类处置建议', /建议处置：/.test(vTxt) && /补原始研究/.test(vTxt), vTxt.slice(0, 200));
  // 候选 chip 只在「还要补文献且已有候选」时出现；补过来源的边从待办消失后就不该有。
  // 所以这里不强制要求 chip 存在，只要求出现时不串行（有则是「候选 N 篇」）。
  check('候选 chip 格式正确（若出现）', !/候选/.test(vTxt) || /候选\s*\d+\s*篇/.test(vTxt),
    (vTxt.match(/候选[^·]{0,8}/) || ['未出现'])[0]);
  const mmTbl = doc.querySelectorAll('#hd-body .card table');
  check('存疑表带「处置」列', Array.from(mmTbl).some((t) => /处置/.test(text(t.querySelector('thead')))),
    String(mmTbl.length));
  check('待核清单标明已排除存疑边', /已排除出处存疑的边/.test(vTxt));

  const ck = [...doc.querySelectorAll('[data-ck]')];
  check('给「核这条」快捷入口', ck.length > 0 && ck.length <= 8, String(ck.length));
  if (ck.length) {
    ck[0].click();
    await sleep(120);
    const h = doc.querySelector('#hd-v-head');
    const r = doc.querySelector('#hd-v-rel');
    const t = doc.querySelector('#hd-v-tail');
    check('点「核这条」把三元组回填进表单',
      !!h && h.value === ck[0].dataset.h && r.value === ck[0].dataset.r
      && t.value === ck[0].dataset.t, h ? [h.value, r.value, t.value].join(' | ') : '无输入框');
  }
  check('逐条核对表单字段齐全（引文 + 定位）',
    !!doc.querySelector('#hd-v-quote') && !!doc.querySelector('#hd-v-loc')
    && !!doc.querySelector('#hd-v-do'));
  const sheetBtn = doc.querySelector('#hd-v-sheet');
  check('可导出离线核对清单', !!sheetBtn && /导出核对清单/.test(text(sheetBtn)),
    sheetBtn ? text(sheetBtn) : '无按钮');

  // ---- 6. 无 JS 运行时错误 ----
  const hard = errors.filter((e) => !/scrollTo|Not implemented|Could not load/.test(e));
  check('无 JS 运行时错误', hard.length === 0, hard.slice(0, 2).join(' | '));

  for (const r of results) {
    console.log(`${r.ok ? 'PASS' : 'FAIL'}  ${r.name}${r.detail ? '  · ' + r.detail : ''}`);
  }
  const failed = results.filter((r) => !r.ok);
  console.log(`\n${results.length - failed.length}/${results.length} 通过`);
  try { win.close(); } catch (e) { /* 忽略 */ }
  process.exit(failed.length ? 1 : 0);
})();
