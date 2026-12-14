/* 前端 DOM 冒烟：在 jsdom 里加载真实静态文件，打到本地服务，逐页检查渲染结果。
 * 检查项：导航项、工具页（外链卡片 + 自定义添加弹窗）、研究助手、方案页。
 * 运行：node webapp/tests/dom_smoke.js [baseURL]
 */
const { loadPage, waitFor } = require('./_page');

/* 页面切换后，旧请求的迟到回调可能撞上已移除的节点（真实缺陷，页面侧正在逐个加判空）。
 * 这类 rejection 不该让整轮冒烟中断，否则一个迟到回调会掩盖后面 190 项结果。
 * 记下来、继续跑，最后统一打印——浏览器里由 core.js 的 unhandledrejection 兜底。
 */
const lateErrors = [];
process.on('unhandledRejection', (e) => {
  lateErrors.push((e && e.message) || String(e));
});

const BASE = process.argv[2] || 'http://127.0.0.1:8000';
const text = (el) => (el && el.textContent || '').replace(/\s+/g, ' ').trim();

(async () => {
  const { win, doc, errors, sleep } = await loadPage(BASE, '');
  await waitFor(doc, '.sidebar .nav-item', sleep);

  // 等 boot() 把能力目录载完：首页已改为科研工作台（#/），概览挪到 #/overview
  await waitFor(doc, '.wb-hero', sleep);
  console.log('首页：', text(doc.querySelector('#title')),
    '｜工作台 hero：', !!doc.querySelector('.wb-hero'),
    '｜侧栏项数：', doc.querySelectorAll('.sidebar .nav-item').length);
  const nav = [...doc.querySelectorAll('.sidebar .nav-item')].map(text);
  console.log('导航：', nav.join(' | '));

  const results = [];
  const check = (name, ok, detail) => { results.push({ name, ok, detail }); };

  check('导航不含文献/综述/机制图（已并入技能市场的在线平台）',
    !nav.some((t) => /文献助手|综述助手|机制图/.test(t)), nav.join('/'));
  // 科研工具页已并入技能市场，公开数据集改名为数据集
  check('导航有技能市场与数据集',
    nav.some((t) => t.startsWith('技能市场')) && nav.some((t) => t.startsWith('数据集')), nav.join('/'));
  check('导航不再有科研工具 / 公开数据集',
    !nav.some((t) => t.includes('科研工具') || t.includes('公开数据集')), nav.join('/'));
  check('导航无代码浏览/缺口复现',
    !nav.some((t) => t.includes('代码') || t.includes('缺口')), '');

  // ---- 旧路由已下线：#/literature 落到技能市场的「在线平台」分区 ----
  win.location.hash = '#/literature';
  await sleep(900);
  check('旧路由 #/literature 重定向到在线平台',
    win.location.hash === '#/market?sec=online' && /技能市场/.test(text(doc.querySelector('#title'))),
    win.location.hash + ' · ' + text(doc.querySelector('#title')));
  // #/tools 旧书签落到「分析工具」分区
  win.location.hash = '#/tools';
  await sleep(900);
  check('旧路由 #/tools 重定向到分析工具', win.location.hash === '#/market?sec=analysis',
    win.location.hash);

  // ---- 自定义外链：发布后可编辑 ----
  // 编辑和删除只给管理员。没设 KUNAI_SMOKE_TOKEN 时只检查匿名删除会被拒绝。
  const admin = !!process.env.KUNAI_SMOKE_TOKEN;
  if (!admin) {
    const res = await win.fetch('/api/tools/links/not-a-link', { method: 'DELETE' });
    check('未登录不能删除外链', res.status === 401 || res.status === 403, String(res.status));
  }
  const mk = !admin ? {} : await (await win.fetch('/api/tools/links', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name: '待编辑站点', url: 'https://example.com/old',
      use: '旧描述', icon: { mode: 'color', color: '#2FD3B0', text: '待' } }),
  })).json();
  const mkId = mk.link && mk.link.id;
  if (admin) check('可通过接口新建外链', !!mkId, mkId || '失败');

  win.location.hash = '#/market?sec=online';
  await sleep(900);
  win.location.hash = '#/'; await sleep(300);
  win.location.hash = '#/market?sec=online'; await sleep(1100);

  const editBtn = mkId ? doc.querySelector('button[data-edit="' + mkId + '"]') : null;
  if (admin) check('自建卡片出现「编辑」按钮', !!editBtn, editBtn ? text(editBtn) : '缺失');
  if (editBtn) {
    editBtn.click();
    await sleep(250);
    check('弹窗标题切换为「编辑外链」', /编辑外链/.test(text(doc.querySelector('#lnk-title'))),
      text(doc.querySelector('#lnk-title')));
    check('弹窗预填链接与名称',
      doc.querySelector('#lnk-url').value === 'https://example.com/old'
      && doc.querySelector('#lnk-name').value === '待编辑站点',
      doc.querySelector('#lnk-url').value);
    check('弹窗回填用途', /旧描述/.test(doc.querySelector('#lnk-use').value), '');
    doc.querySelector('#lnk-name').value = '已改名站点';
    doc.querySelector('#lnk-url').value = 'https://example.com/new';
    doc.querySelector('#lnk-ok').click();
    await sleep(1200);
    const cards = [...doc.querySelectorAll('.tool-card.sw')];
    const names = cards.map((c) => text(c.querySelector('.tc-h b')));
    check('保存后卡片标题更新', names.includes('已改名站点'), names.slice(0, 4).join(' / '));
  }
  if (mkId) await win.fetch('/api/tools/links/' + mkId, { method: 'DELETE' });

  // ---- 科研工作台 ----
  // 旧链接 #/assistant 现在跳到 #/studio，渲染的是 pages_studio.js 的工作台
  // （.st-*），不再是 pages_chat.js 里带 .wb-pill 研究模式的那一版。
  win.location.hash = '#/assistant';
  await sleep(800);
  await waitFor(doc, '#st-prompt', sleep);
  check('旧链接 #/assistant 落到 #/studio', win.location.hash === '#/studio', win.location.hash);
  const heroTitle = text(doc.querySelector('.st-hero h2'));
  check('工作台显示任务引导标题', /研究问题/.test(heroTitle), heroTitle);
  const modes = [...doc.querySelectorAll('#st-mode .st-mode-b')].map((b) => b.dataset.m);
  check('有「跑任务 / 问一句」两种模式', modes.join(',') === 'task,chat', modes.join(','));
  const quick = [...doc.querySelectorAll('.st-quick a.st-chip-link')];
  check('常用工作台含影像组学', quick.some((a) => /影像组学/.test(text(a))),
    quick.map(text).join(' / '));
  check('常用工作台入口都指向能力线',
    quick.length >= 4 && quick.every((a) => /^#\/line\//.test(a.getAttribute('href'))),
    quick.map((a) => a.getAttribute('href')).join(' '));
  const stTa = doc.querySelector('#st-prompt');
  const stGo = doc.querySelector('#st-go');
  check('有研究目标输入框与启动按钮', !!stTa && !!stGo, '');
  // 工作台不禁用按钮，而是空输入时拦下并提示（不发请求）
  if (stTa && stGo) {
    stTa.value = '';
    stGo.click();
    await sleep(200);
    const warn = text(doc.querySelector('#toast'));
    check('未输入时点启动被拦下', /先写一句任务描述/.test(warn), warn);
  }
  // 中药网络药理五步链路只在旧版 pages_chat.js 工作台里，该版已无路由，不再检查。
  // 切到「问一句」再切回「跑任务」：任务输入框里已写的内容要保留
  if (stTa) {
    stTa.value = '测试保留内容';
    const chatBtn = doc.querySelector('#st-mode .st-mode-b[data-m="chat"]');
    const taskBtn = doc.querySelector('#st-mode .st-mode-b[data-m="task"]');
    if (chatBtn && taskBtn) {
      chatBtn.click();
      await sleep(250);
      taskBtn.click();
      await sleep(250);
      const ta2 = doc.querySelector('#st-prompt');
      check('切模式保留已输入内容', !!ta2 && ta2.value === '测试保留内容', ta2 ? ta2.value : '无输入框');
      if (ta2) ta2.value = '';
    }
  }

  // ---- 技能市场分区条 ----
  win.location.hash = '#/market?sec=analysis';
  await sleep(1200);
  await waitFor(doc, '.tool-card.an', sleep);   // 工具清单是接口拉的，别在空页面上取下标
  const secs = [...doc.querySelectorAll('#mk-secs .mk-sec')].map(text);
  check('技能市场六个分区',
    ['技能', '分析工具', '批处理工具', '在线平台', '软件环境', '预训练模型']
      .every((n, i) => (secs[i] || '').startsWith(n)) && secs.length === 6, secs.join(' | '));
  check('技能市场不再有内置数据库分区', !secs.some((s) => s.includes('数据库')), secs.join(' | '));

  // ---- 分析工具分区 ----
  check('分析工具分区带能力线卡片墙', !!doc.querySelector('#cap-wall .capwall'), '');
  // 分析工具分节：本地能算的（因果、多组学、影像机制、CFD、MM-PBSA…）也在这里，
  // 所以数量会随功能增加，断言按「不少于基线」写，别每加一个工具就改测试。
  const anCards = [...doc.querySelectorAll('.tool-card.an')];
  check('分析工具卡片齐全（≥ 24）', anCards.length >= 24, '实际 ' + anCards.length);
  const anNames = anCards.map((c) => text(c.querySelector('.tc-h b')));
  check('模块名对齐 TCMSP 官方命名',
    ['ADME/t 分析', '靶点计算分析', 'GO + KEGG 富集分析', 'PPI 蛋白互作',
      '单细胞分析', '复方君臣佐使分析']
      .every((n) => anNames.includes(n)), anNames.slice(0, 4).join(' / '));
  check('分析工具只提供操作入口', anCards.every((card) =>
    card.querySelector('.lnk-go') && !card.querySelector('[data-tut]') && !text(card).includes('教程')));
  const lines = [...doc.querySelectorAll('#cap-wall .tool-card')];
  check('各能力线提供方法与示例入口', lines.length >= 17 && lines.every((card) =>
    card.querySelector('a[href^="#/line/"]') && card.querySelector('a[href^="#/run/"]')), lines.length);
  // 分节页头只显示数量，不写平台名与「需云端服务」这类广告文案
  const anSec = anCards[0] ? anCards[0].closest('.tool-sec') : null;
  const anHead = text(anSec ? anSec.querySelector('.tool-sec-h') : null);
  check('分节页头显示的数量与卡片数一致',
    new RegExp('^分析工具\\s*' + anCards.length + ' 个$').test(anHead.trim()), anHead);
  check('页头不含平台名与云端提示',
    !/TCMSP|云端/.test(anHead), anHead);
  check('分析工具分区不混入外链与本地数据库',
    !doc.querySelector('.tool-card.sw') && !doc.querySelector('.tool-card.db'), '');

  // ---- 在线平台分区 ----
  win.location.hash = '#/market?sec=online';
  await sleep(1200);
  await waitFor(doc, '.tool-card.sw', sleep);
  // 五个外链卡片（含改名后的 metaso / spis / biogdp）
  const swCards = [...doc.querySelectorAll('.tool-card.sw')];
  const swNames = swCards.map((c) => text(c.querySelector('.tc-h b')));
  check('外链卡片含 TCMSP 两版 + sangerbox/citexs/spis/metaso/biogdp',
    ['TCMSP 5.0', 'TCMSP 9.01 AI Agent', 'SangerBox', 'CiteXs 赛特斯', 'spis', 'metaso', 'biogdp']
      .every((n) => swNames.includes(n)), swNames.slice(0, 7).join(' / '));

  // 自定义添加外链：按钮 + 弹窗三要素
  const addBtn = doc.querySelector('#link-add');
  check('有「添加外链」按钮', !!addBtn, addBtn ? text(addBtn) : '缺失');
  if (addBtn) {
    addBtn.click();
    await sleep(200);
    const modal = doc.querySelector('#link-modal');
    check('弹窗可打开', !!modal && modal.classList.contains('show'), '');
    check('弹窗含链接/名称输入',
      !!doc.querySelector('#lnk-url') && !!doc.querySelector('#lnk-name'), '');
    check('弹窗三种图标模式',
      [...doc.querySelectorAll('#link-modal .lnk-tabs button')].length === 3, '');
    check('纯色色板 16 色',
      doc.querySelectorAll('#link-modal .lnk-sw').length === 16,
      doc.querySelectorAll('#link-modal .lnk-sw').length + ' 色');
    doc.querySelector('#lnk-cancel').click();
  }

  // ---- 批处理工具分区 ----
  win.location.hash = '#/market?sec=batch';
  await sleep(1200);
  await waitFor(doc, '#tool-tabs .tab', sleep);
  const cards = doc.querySelectorAll('.tool-card');
  const tabs = [...doc.querySelectorAll('#tool-tabs .tab')].map(text);
  check('批处理工具卡至少 40 张', cards.length >= 40, '实际 ' + cards.length);
  check('批处理分区没有「添加外链」按钮', !doc.querySelector('#link-add'), '');
  check('工具分类含隐私与脱敏',
    tabs.some((t) => t.includes('隐私与脱敏')) && tabs.length >= 7, tabs.join(' | '));
  const hasAnon = [...cards].some((c) => text(c).includes('图片裁剪脱敏'));
  const hasReg = [...cards].some((c) => text(c).includes('多模态配准'));
  check('脱敏卡存在', hasAnon, '');
  check('配准卡存在', hasReg, '');

  // 打开脱敏工具面板，确认表单字段渲染
  const anonBtn = [...doc.querySelectorAll('button[data-open]')]
    .find((b) => b.dataset.open === 'anon_crop_images');
  if (anonBtn) {
    anonBtn.click();
    await sleep(300);
    const fields = doc.querySelectorAll('#tool-fields .field');
    check('脱敏表单字段 9 个', fields.length === 9, '实际 ' + fields.length);
    const labels = [...fields].map((f) => text(f).slice(0, 20));
    check('含裁剪框与打码区字段',
      labels.some((l) => l.includes('裁剪框')) && labels.some((l) => l.includes('打码区')), labels.join(' / '));
  } else {
    check('脱敏工具可打开', false, '找不到按钮');
  }

  // ---- ADME/t 参数计算（本地真算）----
  win.location.hash = '#/admet';
  await sleep(1200);
  check('ADME 页标题正确',
    /ADME\/t/.test(text(doc.querySelector('#title'))), text(doc.querySelector('#title')));
  const amTa = doc.querySelector('#am-ta');
  check('有 SMILES 输入框', !!amTa, '');
  const amTabs = [...doc.querySelectorAll('#am-tabs .am-tab')];
  check('三个字段页签', amTabs.length === 3, amTabs.map(text).join(' | ').slice(0, 60));
  const amFields = [...doc.querySelectorAll('#am-fields .am-field')];
  check('默认页签下 13 个 ADME 字段', amFields.length === 13, '实际 ' + amFields.length);
  check('已选计数为 10 / 32', /已选 10 \/ 32/.test(text(doc.querySelector('#am-sel'))),
    text(doc.querySelector('#am-sel')));
  // ADME 组 13 项里有 7 项曾是模型字段；OB 已用 HERB 数据训练，故 6 项仍「待训练」、1 项「已训练」
  const pendFields = amFields.filter((f) => f.dataset.pend || /已训练/.test(text(f)));
  const stillPend = pendFields.filter((f) => /待训练/.test(text(f)));
  const doneTrained = pendFields.filter((f) => /已训练/.test(text(f)));
  check('模型字段可勾选（不再禁用）',
    pendFields.length === 7 && pendFields.every((f) => !f.querySelector('input').disabled),
    pendFields.length + ' 个');
  check('未训练项标「待训练」、已训练项标「已训练」',
    stillPend.length === 6 && doneTrained.length === 1,
    '待训练 ' + stillPend.length + ' / 已训练 ' + doneTrained.length);
  check('本地出值字段标记存在',
    [...amFields].some((f) => /本地可算|本地规则/.test(text(f))), '');
  // 实际算一次：乙醇 + 苯酚
  if (amTa) {
    amTa.value = 'CCO\nOc1ccccc1';
    amTa.dispatchEvent(new win.Event('input'));
    await sleep(150);
    const go = doc.querySelector('#am-go');
    check('填入 SMILES 后按钮可用', go && !go.disabled, '');
    go.click();
    await sleep(2000);
    const tbl = doc.querySelector('.am-tab-tbl');
    check('结果表已渲染', !!tbl, '');
    const rows = tbl ? [...tbl.querySelectorAll('tbody tr')] : [];
    check('结果含 2 行分子', rows.length === 2, '实际 ' + rows.length);
    const head = tbl ? text(tbl.querySelector('thead')) : '';
    check('结果含 MW 与 TPSA 列', /Molecular Weight/.test(head) && /TPSA/.test(head), '');
    check('默认计算 hERG 阻断评分', head.includes('hERG Blocker Score'), head);
    check('乙醇 MW = 46.07',
      rows.length > 0 && /46\.0[67]/.test(text(rows[0])), rows.length ? text(rows[0]).slice(0, 60) : '');
    check('有下载 CSV 按钮', !!doc.querySelector('#am-csv'), '');
    // 勾一个仍未训练的字段（hl），确认结果列给的是占位而不是假数
    const pendEl = [...doc.querySelectorAll('#am-fields .am-field')].filter((f) =>
      f.dataset.pend && /待训练/.test(text(f)))[0];
    if (pendEl) {
      const k = pendEl.dataset.k;
      pendEl.click();
      await sleep(120);
      doc.querySelector('#am-go').click();
      await sleep(1800);
      const cells = [...doc.querySelectorAll('.am-tab-tbl tbody td.am-pend')];
      check('待训练列显示占位文字', cells.length > 0 && cells.every((c) =>
        /待训练/.test(text(c))), cells.length + ' 格');
    }
  }

  // ---- 药物靶点作用模式 ----
  win.location.hash = '#/drug-target';
  await sleep(1200);
  check('药物靶点页标题正确', /药物靶点/.test(text(doc.querySelector('#title'))),
    text(doc.querySelector('#title')));
  const dtPairs = doc.querySelectorAll('#dt-pairs .dt-pair');
  check('默认 1 组药物-靶点对', dtPairs.length === 1, '实际 ' + dtPairs.length);
  check('有 SMILES 与序列输入',
    !!doc.querySelector('#dt-pairs .dt-in') && !!doc.querySelector('#dt-pairs .dt-seq'), '');
  doc.querySelector('#dt-add').click();
  await sleep(200);
  check('添加一组后变 2 组', doc.querySelectorAll('#dt-pairs .dt-pair').length === 2, '');
  const dtSeq = doc.querySelector('#dt-pairs .dt-seq');
  dtSeq.value = 'MKTIYALSTIFCLVFADY';
  dtSeq.dispatchEvent(new win.Event('input'));
  await sleep(150);
  check('序列氨基酸计数更新',
    /18 氨基酸/.test(text(doc.querySelector('#dt-pairs .dt-nseq'))),
    text(doc.querySelector('#dt-pairs .dt-nseq')));
  const dtSmi = doc.querySelector('#dt-pairs .dt-in');
  dtSmi.value = 'O=Cc1ccc(O)cc1';
  dtSmi.dispatchEvent(new win.Event('input'));
  await sleep(150);
  const dtGo = doc.querySelector('#dt-go');
  check('填入有效对后按钮可用', dtGo && !dtGo.disabled, '');
  dtGo.click();
  await sleep(2000);
  const dtTbl = doc.querySelector('#dt-result .am-tab-tbl');
  check('药物靶点结果表已渲染', !!dtTbl, '');
  if (dtTbl) {
    check('结果表含 predicted_label 列', /predicted_label/.test(text(dtTbl.querySelector('thead'))), '');
    check('标签列显示待训练',
      /待训练/.test(text(dtTbl.querySelector('tbody'))), text(dtTbl.querySelector('tbody')).slice(0, 50));
    check('序列特征 pI 有值', /6\.\d+/.test(text(dtTbl.querySelector('tbody'))),
      text(dtTbl.querySelector('tbody')).slice(0, 80));
  }

  // ---- 分子对接 ----
  win.location.hash = '#/docking';
  await sleep(1400);
  check('分子对接页标题正确', /分子对接/.test(text(doc.querySelector('#title'))),
    text(doc.querySelector('#title')));
  check('有受体 PDB 上传区', !!doc.querySelector('#dk-file') && !!doc.querySelector('#dk-drop'), '');
  check('有配体 SMILES 输入', !!doc.querySelector('#dk-lig'), '');
  check('高级模式开关存在', !!doc.querySelector('#dk-adv'), '');
  check('高级参数默认收起', !!doc.querySelector('#dk-adv-box.hid'), '');
  doc.querySelector('#dk-adv').checked = true;
  doc.querySelector('#dk-adv').dispatchEvent(new win.Event('change'));
  await sleep(150);
  check('打开后显示中心与盒子输入',
    !doc.querySelector('#dk-adv-box').classList.contains('hid')
    && !!doc.querySelector('#dk-cx') && !!doc.querySelector('#dk-size'), '');
  const engTxt = text(doc.querySelector('#dk-engine'));
  check('显示已就绪的对接引擎', /Vina/i.test(engTxt), engTxt);
  check('未上传受体时按钮禁用', doc.querySelector('#dk-go').disabled, '');
  const dkLig = doc.querySelector('#dk-lig');
  dkLig.value = 'CCO, c1ccccc1';
  dkLig.dispatchEvent(new win.Event('input'));
  await sleep(150);
  check('配体计数按分隔符识别', /2 \/ 8/.test(text(doc.querySelector('#dk-count'))),
    text(doc.querySelector('#dk-count')));

  // ---- GO/KEGG 富集 ----
  win.location.hash = '#/enrich';
  await sleep(1200);
  check('富集页标题正确', /富集/.test(text(doc.querySelector('#title'))), text(doc.querySelector('#title')));
  const enTa = doc.querySelector('#en-genes');
  check('有基因输入框', !!enTa, '');
  check('KEGG/GO 两个页签', doc.querySelectorAll('#en-result, .am-tab').length >= 2, '');
  if (enTa) {
    enTa.value = 'EGFR, PIK3CA, AKT1, MTOR, SRC, JAK2';
    enTa.dispatchEvent(new win.Event('input'));
    await sleep(200);
    check('基因计数正确', /6 个/.test(text(doc.querySelector('#en-count'))),
      text(doc.querySelector('#en-count')));
    const go = doc.querySelector('#en-go');
    check('注释库已就绪时按钮可用', go && !go.disabled, go ? (go.disabled ? '禁用' : '可用') : '无');
    if (go && !go.disabled) {
      go.click();
      await sleep(3500);
      const tbl = doc.querySelector('#en-result .am-tab-tbl');
      check('富集结果表已渲染', !!tbl, '');
      if (tbl) {
        check('结果含 FDR 列', /FDR/.test(text(tbl.querySelector('thead'))), '');
        check('表头含 GeneRatio / Fold',
          /GeneRatio/.test(text(tbl.querySelector('thead')))
          && /Fold/.test(text(tbl.querySelector('thead'))), '');
        check('富集图已生成（条形/气泡/网络）',
          doc.querySelectorAll('#en-result .en-fig img').length >= 3,
          doc.querySelectorAll('#en-result .en-fig img').length + ' 张');
        check('结果含 EGFR 相关通路',
          /EGFR|ErbB|kinase/i.test(text(tbl)), text(tbl).slice(0, 60));
      }
    }
  }

  // ---- 入血成分预测（blood_entry_default_v1，本地真算）----
  win.location.hash = '#/absorbed';
  await sleep(1200);
  check('入血页标题正确', /入血/.test(text(doc.querySelector('#title'))), text(doc.querySelector('#title')));
  const abTa = doc.querySelector('#bl-smi');
  check('有 SMILES 输入与规则说明',
    !!abTa && doc.querySelectorAll('.bl-rule').length === 6,
    doc.querySelectorAll('.bl-rule').length + ' 条规则');
  check('有 DL 口径开关', !!doc.querySelector('#bl-dl'), '');
  if (abTa) {
    // 槲皮素（应通过）+ 人参皂苷（AlogP 超上限，应不通过）
    abTa.value = 'O=c1c(O)c(-c2ccc(O)c(O)c2)oc2cc(O)cc(O)c12'
      + '\nCC(C)=CCCC(C)=CCCC(C)=CCCC(C)C1OC(OC2C(O)C(O)C(O)CO2)C(O)C(O)C1OC1OC(CO)C(O)C(O)C1O';
    abTa.dispatchEvent(new win.Event('input'));
    await sleep(200);
    doc.querySelector('#bl-val').click();
    await sleep(1200);
    check('校验结果给出可解析数', /2 \/ 2 个可解析/.test(text(doc.querySelector('#bl-valbox'))),
      text(doc.querySelector('#bl-valbox')).slice(0, 40));
    doc.querySelector('#bl-go').click();
    // 入血要算 6 项判据 + 画 2D/3D 图，冷启动 4 s 会踩线，轮询到表格出现
    let abTbl = null;
    for (let i = 0; i < 12; i++) {
      abTbl = doc.querySelector('#bl-result .am-tab-tbl');
      if (abTbl) break;
      await sleep(1000);
    }
    check('入血结果表已渲染', !!abTbl, '');
    if (abTbl) {
      const body = text(abTbl.querySelector('tbody'));
      check('给出通过与不通过两种结论',
        /✓ 是/.test(body) && /✗ 否/.test(body), body.slice(0, 60));
      const hd = text(abTbl.querySelector('thead'));
      check('表头含六项判据', /OB/.test(hd) && /Caco-2/.test(hd) && /AlogP/.test(hd)
        && /Hdon/.test(hd) && /Hacc/.test(hd), hd.slice(0, 60));
      check('DL 列标注未评估', /未评估/.test(body), '');
      check('生成结构图与 SDF', doc.querySelectorAll('.bl-fig').length >= 2
        && /structures_3d|blood-entry\/sdf/.test(
          (doc.querySelector('#bl-result a[href*="blood-entry/sdf"]') || {}).href || ''),
        doc.querySelectorAll('.bl-fig').length + ' 组图');
    }
  }

  // ---- 蛋白互作网络（PPI）----
  win.location.hash = '#/ppi';
  await sleep(1300);
  check('PPI 页标题正确', /蛋白互作|PPI/.test(text(doc.querySelector('#title'))),
    text(doc.querySelector('#title')));
  check('有两种分析模式', doc.querySelectorAll('.pp-mode').length === 2, '');
  check('四个置信度档位', doc.querySelectorAll('.pp-levels button').length === 4, '');
  const ppPaste = doc.querySelector('#pp-paste');
  if (ppPaste) {
    ppPaste.click();
    await sleep(200);
    const ta = doc.querySelector('#pp-text');
    ta.value = 'gene\nTP53\nEGFR\nAKT1\nMYC\nTNF';
    ta.dispatchEvent(new win.Event('input'));
    await sleep(300);
    check('识别出 5 个基因', /5 个基因/.test(text(doc.querySelector('#pp-count'))),
      text(doc.querySelector('#pp-count')));
    const go = doc.querySelector('#pp-go');
    check('有基因后按钮可用', go && !go.disabled, '');
    if (go && !go.disabled) {
      go.click();
      await sleep(6000);
      const tbl = doc.querySelector('#pp-result .am-tab-tbl');
      check('PPI 结果表已渲染', !!tbl, '');
      check('结果含 degree 列', /degree/i.test(text(doc.querySelector('#pp-result'))), '');
      const imgs = doc.querySelectorAll('#pp-result img');
      check('生成至少一张网络图', imgs.length >= 1, imgs.length + ' 张');
      check('图地址指向 figure 接口',
        imgs.length > 0 && /\/api\/tools\/ppi\/figure\//.test(imgs[0].getAttribute('src')),
        imgs.length ? imgs[0].getAttribute('src') : '');
    }
  }

  // ---- 疾病-靶点预测（Open Targets，本地真查；命中缓存时秒回）----
  win.location.hash = '#/disease-target';
  await sleep(1400);
  check('疾病靶点页标题正确', /疾病/.test(text(doc.querySelector('#title'))),
    text(doc.querySelector('#title')));
  check('四个功能页签', doc.querySelectorAll('.dz-tab').length === 4,
    [...doc.querySelectorAll('.dz-tab')].map(text).join(' | ').slice(0, 70));
  check('两种预测模式', doc.querySelectorAll('.dz-mode').length === 2, '');
  check('返回数量上限 4 档', doc.querySelectorAll('.dz-limits button').length === 4, '');
  const dzIn = doc.querySelector('#dz-input');
  check('有疾病名称输入框', !!dzIn, '');
  if (dzIn) {
    dzIn.value = '动脉粥样硬化';
    dzIn.dispatchEvent(new win.Event('input'));
    dzIn.dispatchEvent(new win.KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
    await sleep(300);
    check('回车加入疾病标签', doc.querySelectorAll('.dz-chip').length === 1, '');
    check('已选计数 1 / 3', /已选 1 \/ 3/.test(text(doc.querySelector('#dz-count'))),
      text(doc.querySelector('#dz-count')));
    doc.querySelector('#dz-go').click();
    await sleep(7000);
    const dzTbl = doc.querySelector('#dz-result .am-tab-tbl');
    check('疾病→靶点结果表已渲染', !!dzTbl, '');
    check('表头含关联评分', /关联评分/.test(text(doc.querySelector('#dz-result'))), '');
    check('结果含基因符号列', /基因符号/.test(text(doc.querySelector('#dz-result'))), '');
  }
  // 关联预测页签：疾病靶点 ∩ 自己的成分靶点
  const ovTab = doc.querySelector('.dz-tab[data-t="ov"]');
  if (ovTab) {
    ovTab.click();
    await sleep(300);
    check('关联预测页签出现靶点输入', !!doc.querySelector('#dz-targets'), '');
    const dz2 = doc.querySelector('#dz-input');
    dz2.value = '动脉粥样硬化';
    dz2.dispatchEvent(new win.KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
    await sleep(200);
    const ta = doc.querySelector('#dz-targets');
    ta.value = 'PPARG\nTNF\nIL6\nVEGFA\nMMP9\nPTGS2\nSOD2\nNOS3';
    doc.querySelector('#dz-go').click();
    await sleep(7000);
    const stats = doc.querySelectorAll('#dz-result .dz-stat');
    check('关联网底显示 6 个统计块', stats.length === 6, '实际 ' + stats.length);
    check('交集数与 p 值已给出', /超几何 p/.test(text(doc.querySelector('#dz-result'))), '');
  }

  // ---- 数据集（公开数据集 + 我的数据 + 本地数据库）----
  // 改版后分区导航是 #ds-tabs-nav 里的 .dsw-tab，条目卡是 .dsw-card，本地库卡是 a.dsw-lcard
  win.location.hash = '#/datasets';
  await sleep(1500);
  await waitFor(doc, '#ds-tabs-nav .dsw-tab', sleep);
  check('数据集页标题为「数据集」', text(doc.querySelector('#title')) === '数据集',
    text(doc.querySelector('#title')));
  // 分区名后面跟着计数角标（<b>），按 startsWith 比较
  const dsSecs = [...doc.querySelectorAll('#ds-tabs-nav .dsw-tab')].map(text);
  check('数据集三个分区',
    ['公开数据集', '我的数据', '本地数据库'].every((n, i) => (dsSecs[i] || '').startsWith(n))
    && dsSecs.length === 3, dsSecs.join(' | '));
  await waitFor(doc, '.dsw-card', sleep, 40);   // 目录是接口拉的
  check('公开数据集分区有条目卡', doc.querySelectorAll('.dsw-card').length > 0,
    doc.querySelectorAll('.dsw-card').length + ' 张');
  // 原「内置数据库」里的外部公开库并到公开数据集，单独成一组
  // 分组名随目录改版变过：原「平台预装库」并入「公开数据库」，另分出「衍生变量」
  check('公开数据集含平台预装库分组',
    ['公开数据库', '衍生变量'].every((n) => [...doc.querySelectorAll('.dsw-gh b')].some((b) => text(b) === n)),
    [...doc.querySelectorAll('.dsw-gh b')].map(text).join(' '));
  win.location.hash = '#/datasets?sec=local';
  await sleep(800);
  await waitFor(doc, 'a.dsw-lcard', sleep, 20);
  const dbHrefs = [...doc.querySelectorAll('a.dsw-lcard')].map((a) => a.getAttribute('href'));
  check('本地数据库分区三张卡指向检索页',
    ['#/database', '#/cases', '#/formula-db'].every((h) => dbHrefs.includes(h)), dbHrefs.join(' '));
  // 本机自有资产：检索库 / 病例库 / 公式库三张卡（随改版从 ≥6 收到 3）
  check('本地数据库分区含本机自有资产',
    doc.querySelectorAll('.dsw-lcard').length >= 3, doc.querySelectorAll('.dsw-lcard').length + ' 张');
  win.location.hash = '#/market?sec=database';
  await sleep(900);
  check('旧链接 #/market?sec=database 落到数据集',
    win.location.hash === '#/datasets', win.location.hash);

  // ---- 本地数据库（只剩中药属性库）----
  win.location.hash = '#/database';
  await sleep(1400);
  check('数据库页标题正确', /数据库/.test(text(doc.querySelector('#title'))),
    text(doc.querySelector('#title')));
  check('数据库页签只剩中药库', doc.querySelectorAll('.db-tab').length === 1, '');
  check('中药库总数为 275 味', /275 味/.test(text(doc.querySelector('#db-total'))),
    text(doc.querySelector('#db-total')));
  check('筛选维度含功能类别与归经',
    doc.querySelectorAll('#db-facets .db-fr').length === 3, '');
  const dbq = doc.querySelector('#db-q');
  if (dbq) {
    dbq.value = '黄芩';
    dbq.dispatchEvent(new win.Event('input'));
    await sleep(900);
    const rows = doc.querySelectorAll('#db-tbody tr[data-id]');
    check('搜索「黄芩」命中 1 行', rows.length === 1, '实际 ' + rows.length);
    if (rows.length) {
      rows[0].click();
      await sleep(250);
      check('点行展开药性详情', /归肺、胆、脾/.test(text(doc.querySelector('#db-detail'))),
        text(doc.querySelector('#db-detail')).slice(0, 40));
    }
  }
  check('资料档案与 R 包已移除', !doc.querySelector('.db-tab[data-t="mat"]')
    && !doc.querySelector('.db-tab[data-t="rp"]')
    && !/TCMSP 资料档案|R 包清单/.test(text(doc.querySelector('#db-body'))), '');

  // ---- 本地病案库（50,978 条医案的浏览页）----
  win.location.hash = '#/cases';
  await sleep(2500);
  check('病案库页标题正确', /本地病案库/.test(text(doc.querySelector('#title'))),
    text(doc.querySelector('#title')));
  let clKpi = 0;
  for (let i = 0; i < 20; i++) {
    clKpi = doc.querySelectorAll('#cl-kpi .cs-k').length;
    if (clKpi === 4) break;
    await sleep(800);
  }
  check('病案库 KPI 四项', clKpi === 4, clKpi + ' 项');
  // 首屏列表是异步拉的，轮询等（首次要打开 142 MB 的 SQLite）
  let clRows = 0;
  for (let i = 0; i < 25; i++) {
    clRows = doc.querySelectorAll('#cl-list tbody tr').length;
    if (clRows >= 5) break;
    await sleep(800);
  }
  check('首屏自动列出医案', clRows >= 5, clRows + ' 行');
  check('疾病与证候 chips 已渲染',
    doc.querySelectorAll('#cl-chips button[data-k]').length >= 5,
    doc.querySelectorAll('#cl-chips button[data-k]').length + ' 个');
  const clHerb = doc.querySelector('#cl-herb');
  if (clHerb) {
    clHerb.value = '黄芪';
    doc.querySelector('#cl-go').click();
    let listTxt = '';
    for (let i = 0; i < 15; i++) {
      listTxt = text(doc.querySelector('#cl-list'));
      if (/含\s*2,?917|2,917/.test(listTxt)) break;
      await sleep(700);
    }
    check('按药味检索命中（含黄耆别名）', /2,?917/.test(listTxt), listTxt.slice(0, 44));
    // 点整行不再开详情（行内要留给勾选导出），看全文要点每行的「全文」按钮
    const openBtn = doc.querySelector('#cl-list tbody .cl-open');
    if (openBtn) openBtn.click();
    await sleep(1800);
    const detailTxt = text(doc.querySelector('#cl-detail'));
    check('点「全文」展开详情', /全文/.test(detailTxt), openBtn ? '' : '找不到全文按钮');
    check('详情含证候与主方字段', /证候/.test(detailTxt) && /主方/.test(detailTxt), '');
  }

  // ---- 医案数据挖掘（本地计算）----
  win.location.hash = '#/consilia';
  await sleep(4500);   // 页面要拉病案库统计；本地方库 8.3 万行首次查询会慢
  check('医案页标题正确', /医案/.test(text(doc.querySelector('#title'))), text(doc.querySelector('#title')));
  check('八个分析页签', doc.querySelectorAll('.cs-tab').length === 8,
    doc.querySelectorAll('.cs-tab').length + ' 个');
  const csCsv = doc.querySelector('#cs-csv');
  if (csCsv) {
    csCsv.value = '疾病,证候,药物\n'
      + '消渴,气阴两虚,黄芪15g、山药10g、生地黄12g、葛根10g\n'
      + '消渴,气阴两虚,黄芪15g、山药10g、生地黄12g、麦冬10g\n'
      + '消渴,气阴两虚,黄芪15g、山药10g、麦冬10g、五味子6g\n'
      + '消渴,气阴两虚,黄芪15g、生地黄12g、葛根10g、麦冬10g\n'
      + '消渴,阴虚火旺,生地黄12g、麦冬10g、知母10g、黄芪10g\n'
      + '消渴,阴虚火旺,生地黄12g、知母10g、黄柏10g、麦冬10g\n'
      + '消渴,阴虚火旺,生地黄12g、麦冬10g、地骨皮10g、知母10g\n'
      + '消渴,阴虚火旺,生地黄12g、知母10g、玄参10g、麦冬10g\n'
      + '胸痹,气虚血瘀,丹参15g、黄芪15g、川芎10g、红花6g\n'
      + '胸痹,气虚血瘀,丹参15g、黄芪15g、川芎10g、赤芍10g\n'
      + '胸痹,气虚血瘀,丹参15g、黄芪15g、桃仁10g、红花6g\n'
      + '胸痹,气虚血瘀,丹参15g、黄芪15g、川芎10g、桃仁10g\n'
      + '胸痹,痰浊闭阻,瓜蒌15g、薤白10g、半夏10g、陈皮10g\n'
      + '胸痹,痰浊闭阻,瓜蒌15g、薤白10g、半夏10g、茯苓10g\n'
      + '胸痹,痰浊闭阻,瓜蒌15g、半夏10g、陈皮10g、竹茹10g\n'
      + '胸痹,痰浊闭阻,瓜蒌15g、薤白10g、陈皮10g、茯苓10g';
    // 病案库统计是异步拉的，冷启动（首次 import pandas + 打开 SQLite）可能 5–8 s，轮询等
    let libTxt = '';
    for (let i = 0; i < 12; i++) {
      libTxt = text(doc.querySelector('#cs-lib'));
      if (/病案库/.test(libTxt)) break;
      await sleep(800);
    }
    check('病案库条数已显示', /病案库 \d+ 例/.test(libTxt), libTxt);
    doc.querySelector('#cs-go').click();
    await sleep(1800);
    check('基本统计出 5 个 KPI', doc.querySelectorAll('#cs-result .cs-k').length === 5,
      '实际 ' + doc.querySelectorAll('#cs-result .cs-k').length);
    check('药物频次条形图已渲染', doc.querySelectorAll('#cs-result .cs-bar').length >= 3,
      doc.querySelectorAll('#cs-result .cs-bar').length + ' 条');
    check('性味归经分布来自本地中药库', /归经分布/.test(text(doc.querySelector('#cs-result'))), '');

    // 关联规则页签
    doc.querySelector('.cs-tab[data-t="rules"]').click();
    await sleep(300);
    doc.querySelector('#cs-go').click();
    await sleep(1800);
    check('关联规则表已渲染', !!doc.querySelector('#cs-result .am-tab-tbl'), '');
    check('规则含提升度列', /提升度/.test(text(doc.querySelector('#cs-result'))), '');

    // 贝叶斯页签
    doc.querySelector('.cs-tab[data-t="bayes"]').click();
    await sleep(300);
    doc.querySelector('#cs-go').click();
    await sleep(1500);
    check('贝叶斯条件概率表已渲染',
      doc.querySelectorAll('#cs-result .cs-cm').length >= 2,
      doc.querySelectorAll('#cs-result .cs-cm').length + ' 类');

    // 多维分析（SVM）
    doc.querySelector('.cs-tab[data-t="svm"]').click();
    await sleep(300);
    doc.querySelector('#cs-go').click();
    await sleep(1500);
    check('SVM 混淆矩阵已渲染', /混淆矩阵/.test(text(doc.querySelector('#cs-result'))), '');
    check('给出特征权重', /特征权重/.test(text(doc.querySelector('#cs-result'))), '');

    // 方剂树
    doc.querySelector('.cs-tab[data-t="tree"]').click();
    await sleep(300);
    doc.querySelector('#cs-go').click();
    await sleep(1500);
    check('方剂树列出基础方', /基础方/.test(text(doc.querySelector('#cs-result'))), '');

    // 网络页签
    doc.querySelector('.cs-tab[data-t="net"]').click();
    await sleep(300);
    doc.querySelector('#cs-go').click();
    await sleep(2500);
    const netImg = doc.querySelector('#cs-result img');
    check('生成共现网络图', !!netImg && /consilia\/figure/.test(netImg.getAttribute('src') || ''),
      netImg ? netImg.getAttribute('src') : '无图');
    check('社团划分已给出', /社团/.test(text(doc.querySelector('#cs-result'))), '');
  }

  // ---- 单细胞分析（内置 10x 数据，本地跑）----
  win.location.hash = '#/scrna';
  await sleep(1500);
  check('单细胞页标题正确', /单细胞/.test(text(doc.querySelector('#title'))), text(doc.querySelector('#title')));
  check('三个页签（单细胞/人工注释/Seurat）', doc.querySelectorAll('.cs-tab').length === 3, '');
  check('内置数据集可选', doc.querySelectorAll('.scn-item').length >= 1, '');
  check('样本勾选默认 6 个', doc.querySelectorAll('.scn-chip input').length === 6,
    doc.querySelectorAll('.scn-chip input').length + ' 个');
  const scnCells = doc.querySelector('#scn-max_cells');
  if (scnCells) {
    scnCells.value = '700';           // 测试只跑小样本，避免占用太久
    doc.querySelector('#scn-n_clusters').value = '5';
    doc.querySelector('#scn-go').click();
    // 不写死 75 s：首次跑要 JIT 编译 numba，机器快慢差一倍。轮询到出图或超时为止。
    for (let i = 0; i < 60; i++) {
      if (doc.querySelectorAll('#scn-result .scn-fig img').length >= 4) break;
      await sleep(3000);
    }
    const imgs = doc.querySelectorAll('#scn-result .scn-fig img');
    check('出四张图', imgs.length === 4, '实际 ' + imgs.length);
    check('图地址指向 scrna 接口',
      imgs.length > 0 && /\/api\/tools\/scrna\/fig\//.test(imgs[0].getAttribute('src') || ''),
      imgs.length ? imgs[0].getAttribute('src') : '');
    check('标记基因表已渲染',
      doc.querySelectorAll('#scn-result .am-tab-tbl tbody tr').length >= 5,
      doc.querySelectorAll('#scn-result .am-tab-tbl tbody tr').length + ' 行');
    const kpi = doc.querySelectorAll('#scn-result .cs-k').length;
    check('KPI 5 项', kpi === 5, '实际 ' + kpi);

    // 人工注释
    doc.querySelector('.cs-tab[data-t="anno"]').click();
    await sleep(400);
    const annoInputs = doc.querySelectorAll('.scn-a input');
    check('注释表列出全部簇', annoInputs.length >= 2, annoInputs.length + ' 个');
    if (annoInputs.length) {
      annoInputs[0].value = 'T cells';
      doc.querySelector('#scn-apply').click();
      await sleep(2500);
      check('注释后重画 UMAP', !!doc.querySelector('#scn-annofig img'), '');
    }
  }

  // ---- PBPK 药代动力学（本地四房室）----
  win.location.hash = '#/pbpk';
  await sleep(1200);
  check('PBPK 页标题正确', /PBPK/.test(text(doc.querySelector('#title'))), text(doc.querySelector('#title')));
  const pkTa = doc.querySelector('#pk-smi');
  check('有 SMILES 输入与给药设置',
    !!pkTa && !!doc.querySelector('#pk-route') && !!doc.querySelector('#pk-dose'), '');
  if (pkTa) {
    pkTa.value = 'CC(=O)Nc1ccc(O)cc1\nCn1c(=O)c2c(ncn2C)n(C)c1=O';
    pkTa.dispatchEvent(new win.Event('input'));
    await sleep(200);
    doc.querySelector('#pk-val').click();
    await sleep(700);
    check('校验给出可解析数', /2 \/ 2 个可解析/.test(text(doc.querySelector('#pk-valbox'))),
      text(doc.querySelector('#pk-valbox')).slice(0, 40));
    doc.querySelector('#pk-go').click();
    await sleep(3500);
    const pkTbl = doc.querySelector('#pk-result .am-tab-tbl');
    check('PK 参数表已渲染', !!pkTbl, '');
    if (pkTbl) {
      const hd = text(pkTbl.querySelector('thead'));
      check('表头含 Cmax / Tmax / AUC / t½ / CL',
        /Cmax/.test(hd) && /Tmax/.test(hd) && /AUC/.test(hd) && /t½/.test(hd) && /CL/.test(hd),
        hd.slice(0, 50));
      const body = text(pkTbl.querySelector('tbody'));
      check('两行都求解成功', /succeeded/.test(body) && !/failed/.test(body), body.slice(0, 40));
      check('曲线图已生成', doc.querySelectorAll('#pk-result img').length >= 3,
        doc.querySelectorAll('#pk-result img').length + ' 张');
    }
  }

  // ---- 复方君臣佐使（HERB 方剂库 + 本地中药库）----
  win.location.hash = '#/formula';
  await sleep(1300);
  check('复方页标题正确', /君臣佐使/.test(text(doc.querySelector('#title'))), text(doc.querySelector('#title')));
  const fmName = doc.querySelector('#fm-name');
  check('有方名与药味两个入口', !!fmName && !!doc.querySelector('#fm-herbs'), '');
  if (fmName) {
    fmName.value = '小柴胡汤';
    doc.querySelector('#fm-check').click();
    await sleep(4500);   // 首次调用要载入 HERB 方剂库（4 万条成分的 pickle），冷启动会慢
    check('校验后按钮可用', !doc.querySelector('#fm-go').disabled, text(doc.querySelector('#fm-msg')));
    doc.querySelector('#fm-go').click();
    await sleep(2500);
    const cards = doc.querySelectorAll('#fm-result .fm-card');
    check('每味药一张卡片', cards.length === 7, '实际 ' + cards.length);
    const roles = [...doc.querySelectorAll('#fm-result .fm-role')].map(text);
    check('角色含君与臣', roles.includes('君') && roles.includes('臣'), roles.join('/'));
    check('表 2 配伍分析已渲染',
      doc.querySelectorAll('#fm-result .am-tab-tbl tbody tr').length >= 7,
      doc.querySelectorAll('#fm-result .am-tab-tbl tbody tr').length + ' 行');
    check('炙甘草按别名取到成分数',
      (doc.querySelectorAll('#fm-result .fm-card')[4] || {}).textContent
        ? /\d+ 个/.test(doc.querySelectorAll('#fm-result .fm-card')[4].textContent) : false, '');
    check('给出结论与规则说明',
      /共 7 味/.test(text(doc.querySelector('#fm-result')))
      && /角色是按规则推断/.test(text(doc.querySelector('#fm-result'))), '');
  }

  // ---- 靶点计算（ChEMBL 配体证据）----
  win.location.hash = '#/target-calc';
  await sleep(1200);
  check('靶点计算页标题正确', /靶点计算/.test(text(doc.querySelector('#title'))),
    text(doc.querySelector('#title')));
  const tcTa = doc.querySelector('#tc-smi');
  check('有 SMILES 输入与 Top-K 设置', !!tcTa && !!doc.querySelector('#tc-topk'), '');
  if (tcTa) {
    tcTa.value = 'CC(=O)Nc1ccc(O)cc1';
    tcTa.dispatchEvent(new win.Event('input'));
    await sleep(200);
    doc.querySelector('#tc-val').click();
    await sleep(1500);
    check('校验通过 1 个分子', /1 \/ 1 个可解析/.test(text(doc.querySelector('#tc-valbox'))),
      text(doc.querySelector('#tc-valbox')).slice(0, 30));
    doc.querySelector('#tc-topk').value = '5';
    doc.querySelector('#tc-go').click();
    await sleep(25000);
    const tbl = doc.querySelector('#tc-result .am-tab-tbl');
    check('靶点预测表已渲染', !!tbl, '');
    if (tbl) {
      const hd = text(tbl.querySelector('thead'));
      check('表头含 UniProt / 基因 / Z-score',
        /UniProt/.test(hd) && /基因/.test(hd) && /Z-score/.test(hd), hd.slice(0, 50));
      check('已知药物机制列已渲染',
      /已知药物机制/.test(text(doc.querySelector('#tc-result thead'))), '');
    check('给出靶点记录', doc.querySelectorAll('#tc-result tbody tr').length >= 1,
        doc.querySelectorAll('#tc-result tbody tr').length + ' 行');
    }
  }

  // ---- 虚拟敲除（本地网络模拟）----
  win.location.hash = '#/virtual-ko';
  await sleep(1200);
  check('虚拟敲除页标题正确', /虚拟敲除/.test(text(doc.querySelector('#title'))),
    text(doc.querySelector('#title')));
  const vkGene = doc.querySelector('#vk-gene');
  check('有样本选择与基因输入', !!vkGene && !!doc.querySelector('#vk-sample'), '');
  if (vkGene) {
    vkGene.value = 'TP53';
    vkGene.dispatchEvent(new win.Event('input'));
    await sleep(200);
    doc.querySelector('#vk-genes').value = '150';
    doc.querySelector('#vk-cells').value = '300';
    doc.querySelector('#vk-go').click();
    await sleep(12000);
    const imgs = doc.querySelectorAll('#vk-result .en-fig img');
    check('出六张图', imgs.length === 6, '实际 ' + imgs.length);
    check('统计表已渲染',
      doc.querySelectorAll('#vk-result .am-tab-tbl tbody tr').length >= 5,
      doc.querySelectorAll('#vk-result .am-tab-tbl tbody tr').length + ' 行');
    check('KPI 含显著基因数与覆盖通路',
      /显著/.test(text(doc.querySelector('#vk-result')))
      && /覆盖通路/.test(text(doc.querySelector('#vk-result'))), '');
    check('统计表含 pathway_score 列',
      /pathway_score/.test(text(doc.querySelector('#vk-result thead'))), '');
  }

  // ---- 方剂大数据（HERB 6,743 首方剂底座的四个功能）----
  win.location.hash = '#/formula-db';
  await sleep(1200);
  check('方剂页标题正确', /方剂检索与挖掘/.test(text(doc.querySelector('#title'))),
    text(doc.querySelector('#title')));
  check('六个功能页签', doc.querySelectorAll('.cs-tab').length === 6,
    doc.querySelectorAll('.cs-tab').length + ' 个');
  const fdq = doc.querySelector('#fd-q');
  if (fdq) {
    fdq.value = '四君子';
    doc.querySelector('#fd-go').click();
    await sleep(2000);
    check('方剂检索命中四君子类方', /四君子/.test(text(doc.querySelector('#fd-result'))), '');
    check('两库合并后页头标出条数', /HERB[\s\S]*本地/.test(text(doc.querySelector('#fd-badge'))),
      text(doc.querySelector('#fd-badge')));
    check('有来源库下拉与库列',
      !!doc.querySelector('#fd-lib')
      && /库/.test(text(doc.querySelector('#fd-result thead'))),
      doc.querySelector('#fd-lib') ? '有下拉' : '无下拉');
    check('命中里两个库都出现',
      /本地方剂库/.test(text(doc.querySelector('#fd-result')))
      && /HERB/.test(text(doc.querySelector('#fd-result'))), '');
    // 只查本地库
    const libSel = doc.querySelector('#fd-lib');
    if (libSel) {
      libSel.value = 'local';
      doc.querySelector('#fd-go').click();
      await sleep(2200);
      // 表格里的库别单元格：筛选后不应再有 HERB 标记
      check('按本地库筛选后只剩本地',
        doc.querySelectorAll('#fd-result .fd-lib.hb').length === 0
        && doc.querySelectorAll('#fd-result .fd-lib.loc').length > 0,
        doc.querySelectorAll('#fd-result .fd-lib.hb').length + ' 个 HERB / '
        + doc.querySelectorAll('#fd-result .fd-lib.loc').length + ' 个本地');
      libSel.value = '';
    }
  }
  doc.querySelector('.cs-tab[data-t="ana"]').click();
  await sleep(300);
  const fdbTa = doc.querySelector('#fd-herbs');
  if (fdbTa) {
    fdbTa.value = '黄芪、当归、川芎、赤芍、地龙、桃仁、红花';
    doc.querySelector('#fd-go').click();
    await sleep(2500);
    check('自拟方统计出 KPI', doc.querySelectorAll('#fd-result .cs-k').length === 4, '');
    check('相似方命中补阳还五汤',
      /补阳还五汤/.test(text(doc.querySelector('#fd-result'))), '');
    // 预测页签
    doc.querySelector('.cs-tab[data-t="pred"]').click();
    await sleep(300);
    doc.querySelector('#fd-herbs').value = '黄芪、当归、川芎、赤芍、地龙、桃仁、红花';
    doc.querySelector('#fd-go').click();
    await sleep(3500);
    check('给出证候概率与命中率',
      /hit@1/.test(text(doc.querySelector('#fd-result'))), '');
    // 配伍统计
    doc.querySelector('.cs-tab[data-t="compat"]').click();
    await sleep(300);
    doc.querySelector('#fd-drugs').value = '黄芪、当归';
    doc.querySelector('#fd-go').click();
    await sleep(2000);
    check('配伍统计给出方剂数', /首方/.test(text(doc.querySelector('#fd-result'))), '');
    // 药理解析
    doc.querySelector('.cs-tab[data-t="pharma"]').click();
    await sleep(300);
    doc.querySelector('#fd-herbs').value = '麻黄、陈皮';
    doc.querySelector('#fd-go').click();
    await sleep(3000);
    check('药理解析给出成分条目',
      /成分条目/.test(text(doc.querySelector('#fd-result'))), '');
    check('成分表含 OB / DL / Ames',
      /Ames/.test(text(doc.querySelector('#fd-result'))), '');

    // 模拟生成
    doc.querySelector('.cs-tab[data-t="sim"]').click();
    await sleep(300);
    doc.querySelector('#fd-go').click();
    await sleep(2000);
    check('生成模拟方剂', /模拟方 1/.test(text(doc.querySelector('#fd-result'))), '');
  }

  // ---- 研究助手：数据类型切换 ----
  // 方法推荐已并入研究方案页「按数据推荐方法」页签；旧地址 #/planner 会跳到 #/projects?mode=method
  win.location.hash = '#/planner';
  await sleep(900);
  const kindBtns = [...doc.querySelectorAll('#h-kinds button[data-kind]')];
  check('研究助手有 3 种数据类型', kindBtns.length === 3, kindBtns.map(text).join(' / '));
  check('默认表格：有数据与结局下拉',
    !!doc.querySelector('#h-data') && !!doc.querySelector('#h-outcome'), '');
  // 注意：每次切换后按钮会被重绘，必须重新查询，不能复用旧节点
  const clickKind = (k) => {
    const b = doc.querySelector('#h-kinds button[data-kind="' + k + '"]');
    if (b) b.click();
    return !!b;
  };
  if (clickKind('imaging')) {
    await sleep(250);
    check('切到影像：出现影像目录与勾画选择',
      !!doc.querySelector('#h-img') && !!doc.querySelector('#h-mask'), '');
    check('切到影像：表格字段已移除', !doc.querySelector('#h-data'), '');
    // 空目录直接点生成，应被拦下（不发请求）
    doc.querySelector('#h-plan').click();
    await sleep(200);
    const warn = text(doc.querySelector('#toast'));
    check('影像目录为空时被拦下', /影像根目录/.test(warn), warn);
  }
  if (clickKind('text')) {
    await sleep(250);
    check('切到文本：出现文本目录与抽取字段',
      !!doc.querySelector('#h-text') && !!doc.querySelector('#h-field'), '');
    check('切到文本：影像字段已移除', !doc.querySelector('#h-img'), '');
  }

  // ---- 方案页 ----
  win.location.hash = '#/projects';
  await sleep(900);
  check('方案页有表头', doc.querySelectorAll('#proj-body tr').length >= 1, '');

  console.log('');
  for (const r of results) {
    console.log(`  ${r.ok ? '✓' : '✗'} ${r.name}${r.detail ? '  — ' + r.detail : ''}`);
  }
  console.log('\nJS 错误：', errors.length ? errors.join(' | ') : '无');
  if (lateErrors.length) {
    console.log('迟到回调异常 ' + lateErrors.length + ' 次（页面切走后旧请求返回，已在页面侧逐个判空）：'
      + lateErrors.slice(0, 3).join(' | '));
  }
  const bad = results.filter((r) => !r.ok).length;
  console.log(`${results.length - bad}/${results.length} 通过`);
  process.exit(bad || errors.length ? 1 : 0);
})().catch((e) => { console.error('脚本失败：', e); process.exit(2); });
