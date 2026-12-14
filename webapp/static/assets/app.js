/* 路由与启动：hash 路由，无构建、无依赖。 */
'use strict';

/* 嵌入模式：?embed=1 时隐藏侧栏与顶栏，供页内 iframe（组学 → 机器学习）复用同一套页面 */
if (new URLSearchParams(location.search).get('embed') === '1') {
  document.documentElement.classList.add('embed');
}

function parseHash() {
  const raw = location.hash.replace(/^#/, '') || '/';
  const [path, qs] = raw.split('?');
  const seg = path.split('/').filter(Boolean).map(decodeURIComponent);
  return { seg, query: new URLSearchParams(qs || '') };
}

/* 面向临床医生：只把「能直接用于看病/写文章」的能力线放进导航。
 * 出版图表、方案编排、本地服务、知识图谱、智能体这些是工程侧的东西，
 * 不占医生的侧栏；它们仍可通过能力线 URL 直达，只是不作为入口。
 *
 * 「中医药」曾是一条独立能力线，现已拆成一个个科研工具（能力域 22 个可启动入口
 * + 证候测量 + 透析通路知识库），统一从科研工作台的工具面板/资源抽屉进入。
 * 侧栏再挂一个「中医药工作台」，用户就得先记住它在哪，再在里面点三层才到具体工具。 */
const NAV_LINES = ['ml', 'dl', 'radiomics', 'omics', 'causal', 'llm'];

/* 「按数据类型」那组入口已从侧栏移除（能力改以卡片形式出现在科研工具页）。
 * buildNav 现在只负责**别的页面**需要的能力计数，不再往侧栏塞链接；
 * 侧栏容器 #nav-lines 也已删除，所以这里必须容错——否则 boot 时会
 * 因为 host 为 null 抛 TypeError，整个首屏白掉。 */
function buildNav() {
  const host = $('#nav-lines');
  if (!host) return;
  const lines = ((App.catalog && App.catalog.lines) || [])
    .filter((l) => NAV_LINES.includes(l.key));
  host.innerHTML = lines.map((l) => ''
    + '<a class="nav-item" href="#/line/' + l.key + '" data-line="' + l.key + '">'
    + '<span class="ico">' + ic(l.key) + '</span>' + esc(l.cn)
    + '<span class="cnt">' + l.count + '</span></a>').join('');
}

/* 科研工具页的卡片墙数据源：把 17 条能力线按「做什么用」重新分组。
 * 不按数据类型分组，是因为用户找工具时的第一反应是"我要做生存分析"
 * 而不是"我要用机器学习"；数据类型是实现的分类，不是任务的分类。 */
const TOOL_GROUPS = [
  { key: 'stat', name: '统计与建模', desc: '临床数据从描述到多因素建模',
    lines: ['stats', 'longitudinal', 'dynamic', 'causal', 'uncertainty'] },
  { key: 'ai', name: '机器学习与深度学习', desc: '预测模型、图像与序列建模',
    lines: ['ml', 'dl', 'llm', 'agent', 'kg'] },
  { key: 'img', name: '影像与组学', desc: '影像组学、多组学融合与光谱',
    lines: ['radiomics', 'omics', 'spectra'] },
  { key: 'dom', name: '专科与药物', desc: '中医药客观化、药物发现',
    lines: ['drug', 'tcm'] },
  { key: 'out', name: '方案与交付', desc: '方案编排、投稿交付',
    lines: ['solutions', 'serving'] },
];

function markNav(key) {
  const links = $$('.nav-item');
  const page = parseHash().seg[0];
  const el = links.find((link) => key && link.dataset.line === key)
    || links.find((link) => page && link.hash.split('/')[1] === page);
  for (const link of links) {
    link.classList.toggle('active', link === el);
    if (link === el) link.setAttribute('aria-current', 'page');
    else link.removeAttribute('aria-current');
  }
  // 窄屏导航条是横向滚动的：直接打开 #/tr 这类深链接时，选中项可能在屏幕外
  if (el && window.matchMedia('(max-width: 900px)').matches && el.scrollIntoView) {
    el.scrollIntoView({ block: 'nearest', inline: 'center' });
  }
}

/* 路由外壳：先渲染页面，再按流程骨架（workflow.js）补流程条与统一面包屑。
 * 放在外层而不是每个分支里写，是因为分支有 80 多个、各自 return，逐个补必漏。 */
let routeVersion = 0;
async function route() {
  const version = ++routeVersion;
  const hash = location.hash;
  try {
    await routeInner(version, hash);
  } catch (error) {
    if (version === routeVersion && hash === location.hash) routeFail(error);
    return;
  }
  if (version !== routeVersion || hash !== location.hash) return;
  if (!window.KWF) return;
  const { seg, query } = parseHash();
  const head = seg[0] === 'project' && query.get('manuscript') ? 'jobs' : seg[0] || '';
  const category = (head === 'line' && seg[1] === 'stats') ? 'stats' :
    ({market: 'skill', figure: 'figures', project: 'projects'})[head] || head;
  const apps = $('#creator-link');
  if (apps) {
    const module = ['projects', 'datasets', 'stats', 'figures', 'figlab', 'skill'].includes(category);
    apps.hidden = !(module || head === 'admin') || (head === 'figlab' && seg[1] === 'e');
    apps.href = head === 'admin' ? '#/opentools?tab=review' : '#/opentools?kind=' + category;
    apps.textContent = head === 'admin' ? '应用审核' : '官方应用与投稿';
  }
  KWF.mountBar(head);
  const loc = KWF.locate(head);
  if (loc && loc.stage.flow) {
    const t = ($('#title') && $('#title').textContent || '').trim();
    $('#crumb').innerHTML = KWF.crumb(head, t && t !== loc.item.name ? esc(t) : '');
  }
  // 工作台自己有标题栏，外壳标题与之重复：给 body 打标记，由 CSS 收起外壳顶栏的大标题
  document.body.classList.toggle('on-studio', head === '' || head === 'studio' || head === 'account');
}

let catalogPending;
function ensureCatalog() {
  if (App.catalog) return Promise.resolve(App.catalog);
  if (!catalogPending) {
    catalogPending = api('/api/caps/catalog').then(data => {
      App.catalog = data;
      buildNav();
      mountQuickEntry();
      return data;
    }).finally(() => { catalogPending = null; });
  }
  return catalogPending;
}

async function routeInner(version, hash) {
  const { seg, query } = parseHash();
  const name = seg[0] || '';
  const deps = [window.EnsureRoute && EnsureRoute(name)];
  if (name === 'market' && window.EnsureRoute) {
    const section = query.get('sec');
    if (['analysis', 'batch', 'online'].includes(section)) deps.push(EnsureRoute('market-tools'));
    if (section === 'tool') deps.push(EnsureRoute('market-software'));
  }
  if (['overview', 'stats', 'line', 'run', 'project'].includes(name)
      || (name === 'market' && query.get('sec') === 'tool')
      || (name === 'figures' && ['commands', 'abilities'].includes(seg[1]))) {
    deps.push(ensureCatalog());
  }
  if (name === 'overview') deps.push(App.environmentReady, loadJobs());
  if ((name === 'gap' || name === 'gaps') && !App.gaps) {
    deps.push(api('/api/gaps/catalog').then(data => { App.gaps = data; }));
  }
  await Promise.all(deps);
  if (version !== routeVersion || hash !== location.hash) return;
  const view = $('#view');
  document.getElementById('ot-modal')?.remove();
  if (App.runner) { App.runner.destroy(); App.runner = null; }
  window.scrollTo({ top: 0 });

  // 首页 = 科研工作台（已合并科研智能体）。
  // 旧行为是首页进"对话助手"，现在对话只是工作台里的一个模式：
  // 首页直接进工作台，用户第一眼看到的是"能交任务的地方"，而不是一个聊天框。
  if (seg.length === 0) { markNav('studio'); setTitle('科研工作台', '首页', 'studio'); Pages.studio(view); return; }

  const head = seg[0];
  if (seg[1] && ['microbiome', 'tumor', 'sc', 'tr', 'om', 'table'].includes(head)) {
    view.onclick = null;
    Pages[head + 'Item'](view, seg[1]);
    if (query.get('demo') === '1') {
      // 独立工具自己载入示例。矩阵工作台按数据、附表、分析的顺序运行。
      const work = view.querySelector('.figwork');
      if (work && seg[1] !== 'ml-flow') {
        work.querySelector('#mb-tree-demo, #mb-demo, #tb-demo, #sc-demo, #tr-demo, #om-demo')?.click();
        work.querySelector('#mb-env-demo')?.click();
        work.querySelector('#mb-run, #tb-run, #sc-run, #tr-run, #om-run')?.click();
      }
    }
    markNav('figures');
    return;
  }
  // 管理后台：用户资产 / 资源分配 / 收款退款 / 群发。后端 admin_guard 兜底权限，
  // 前端只控制入口可见性——藏链接不是权限控制，但把「点了才 403」换成「本来就不显示」
  // 对普通用户更友好。
  if (head === 'admin') {
    markNav('admin');
    setTitle('管理后台', '<a href="#/">科研工作台</a> / 管理后台', null);
    Pages.admin(view);
    return;
  }
  // 管理台 · 工单：单独一页而不是塞进 admin 的 tab 里——工单是左右分栏的
  // 阅读型界面，挤在 tab 内容区只有 900px 宽，对话栏会被压成一条缝。
  if (head === 'tickets-admin') { markNav('admin'); Pages.ticketsAdmin(view); return; }
  // 账号中心：通用 / 个人资料 / 邀请 / 工单。子页由 seg[1] 指定。
  // 刻意用 #/my 而不是 #/account——#/account 已被工作台里的账户弹窗占用
  // （见下面 "账户 / 实验室" 分支），复用会让老书签打开错误的页面。
  if (head === 'my') {
    markNav(null);
    setTitle('账号与工单', '<a href="#/my">账号与工单</a>', null);
    Pages.account(view, seg[1] || null);
    return;
  }
  if (head === 'overview') {
    // Pages.home 自己不设标题，不显式写会沿用上一页（从工作台过来会显示「科研工作台」）
    markNav(null);
    setTitle('概览', '<a href="#/">科研工作台</a> / 概览', null);
    Pages.home(view);
    return;
  }
  // 「出版图表」线已并入数据作图：这条判断必须在通用 line 分支之前，
  // 否则永远轮不到它（第一次就写成在后面，实测旧链接仍落在旧页面）。
  if (head === 'line' && seg[1] === 'viz') { location.replace('#/figures/commands'); return; }
  if (head === 'line' && seg[1]) {
    markNav(seg[1]);
    if (seg[1] === 'stats') { Pages.stats(view, null); return; }
    Pages.line(view, seg[1]);
    return;
  }
  if (head === 'stats') {
    markNav('stats');
    Pages.stats(view, seg[1] || null);
    return;
  }
  if (head === 'run' && seg[1]) { markNav(null); Pages.run(view, seg[1], query); return; }
  if (head === 'papers') { markNav('papers'); Pages.papers(view); return; }
  if (head === 'datasets') { markNav('datasets'); Pages.datasets(view, query.get('sec')); return; }
  if (head === 'figures') { markNav('figures'); Pages.figures(view, seg[1] || null); return; }
  // 血液透析知识库：图谱 / 证据问答 / 选题与初稿 / 入库
  if (head === 'hd') { markNav('hd'); Pages.hd(view); return; }
  // 插图排版：多画布 + 矢量示意图编辑器。#/figlab 列表，#/figlab/e/<id> 编辑
  if (head === 'figlab') { markNav('figlab'); Pages.figlab(view, seg[1] || null, seg[2] || null); return; }
  // 症状网络虚拟扰动：六类扰动（敲除/敲降/剂量/边/组合/序贯）的本地推演。#/net
  if (head === 'net') { markNav(null); Pages.netPerturb(view); return; }
  // 多组学智能融合：SNF/NMF 整合分型 + 早/中/晚融合预测。#/omics
  if (head === 'omics') { markNav(null); Pages.omicsFusion(view); return; }
  // 因果效应估计：未调整/回归/IPW/AIPW/PSM 五种估计 + 平衡与 E-value。#/causal
  if (head === 'causal') { markNav(null); Pages.causalEff(view); return; }
  // 影像组学 ↔ 生物机制：影像特征×基因关联 + 机制轴评分。#/rad-mech
  if (head === 'rad-mech') { markNav(null); Pages.radMech(view); return; }
  // CFD 数值校核：网格无关性、边界层 y+、POD/DMD 降阶。#/cfd
  if (head === 'cfd') { markNav(null); Pages.cfdNum(view); return; }
  // MM-PBSA 结合自由能：分项、不确定度、收敛、Kd。#/md-bind
  if (head === 'md-bind') { markNav(null); Pages.mdBind(view); return; }
  // 孟德尔随机化：五种估计 + 六项敏感性分析。#/mr
  if (head === 'mr') { markNav(null); Pages.mr(view); return; }
  // 样本量与把握度：四类设计、正反两个方向。#/sample-size
  if (head === 'sample-size') { markNav(null); Pages.sampleSize(view); return; }
  // 投稿图表体检：尺寸换算、字号缩水、配色可辨性、导出图实测。#/figspec
  if (head === 'figspec') { markNav(null); Pages.figSpec(view); return; }
  // LLM 不确定性与证据融合：DS 融合 / 自一致性 / 校准与共形。#/uncertainty
  if (head === 'uncertainty') { markNav(null); Pages.uncertainty(view); return; }
  // 模型公平性体检：亚组判别、漏诊、校准差异。#/fairness
  if (head === 'fairness') { markNav(null); Pages.fairness(view); return; }
  if (head === 'figure' && seg[1]) { markNav('figures'); Pages.figure(view, seg[1]); return; }
  if (head === 'ml') { markNav('mlwizard'); Pages.ml(view, seg[1] || null); return; }
  if (head === 'microbiome') {
    markNav('figures');
    Pages.microbiome(view);
    return;
  }
  if (head === 'tumor') {
    markNav('figures');
    Pages.tumor(view);
    return;
  }
  if (head === 'sc') {
    markNav('figures');
    Pages.sc(view);
    return;
  }
  if (head === 'tr') {
    markNav('figures');
    Pages.tr(view);
    return;
  }
  if (head === 'om') {
    markNav('figures');
    Pages.om(view);
    return;
  }
  if (head === 'table') {
    markNav('figures');
    Pages.table(view);
    return;
  }
  // 科研工作台：#/studio（任务→步骤→产物→实验室 + 对话模式）。
  // 这条必须在下面的重定向之前拦下，否则 #/studio 会被弹到 #/tools。
  // 技能市场：#/market
  if (head === 'market') {
    markNav('market');
    setTitle('技能市场', '<a href="#/">首页</a> / 技能市场', null);
    Pages.market(view);
    return;
  }
  // 实验室已并入技能市场：#/lab 旧书签落到市场的「软件与工具」分区，不 404。
  if (head === 'lab') { location.replace('#/market?sec=tool'); return; }
  // 论文推荐与推送：#/feed
  if (head === 'feed') {
    markNav('feed');
    setTitle('论文推荐', '<a href="#/">首页</a> / 论文推荐', null);
    Pages.feed(view);
    return;
  }
  // 工具开放平台：#/opentools 浏览 + 提交申请；管理员多出管理页签
  if (head === 'opentools') {
    markNav('opentools');
    setTitle('创作中心', '<a href="#/">首页</a> / 创作中心', null);
    Pages.opentools(view);
    return;
  }
  if (head === 'studio') {
    markNav('studio');
    setTitle('科研工作台', '<a href="#/">首页</a> / 科研工作台', null);
    Pages.studio(view);
    return;
  }
  // 旧链接 #/chat 与 #/assistant 落到工作台的对话模式（老书签不 404）
  if (head === 'chat' || head === 'assistant') {
    location.replace('#/studio'); return;
  }
  // 账户 / 实验室：独立页面（侧栏有入口，也可从工作台顶栏打开）
  if (head === 'account') {
    markNav('studio');
    setTitle('账户', '<a href="#/studio">科研工作台</a> / 账户', null);
    Pages.studio(view);
    setTimeout(() => { if (window.sOpenAccount) window.sOpenAccount(); }, 60);
    return;
  }
  // 文献助手 / 综述助手 / 机制图 已并入技能市场「在线平台」的外链卡片，旧链接重定向过去
  if (head === 'literature' || head === 'review') {
    location.replace('#/market?sec=online'); return;
  }
  if (head === 'ppi') { markNav(null); Pages.ppi(view); return; }
  if (head === 'enrich') { markNav(null); Pages.enrich(view); return; }
  if (head === 'absorbed') { markNav(null); Pages.absorbed(view); return; }
  if (head === 'docking') { markNav(null); Pages.docking(view); return; }
  if (head === 'drug-target') { markNav(null); Pages.dtmode(view); return; }
  if (head === 'admet') { markNav(null); Pages.admet(view); return; }
  if (head === 'disease-target') { markNav(null); Pages.disease(view); return; }
  if (head === 'database') { markNav(null); Pages.database(view); return; }
  // 中医术语库：中医传承辅助平台解密库（证候/治法/穴位/西病 + 化合物）
  if (head === 'heritage') { markNav(null); Pages.heritage(view); return; }
  if (head === 'consilia') { markNav(null); Pages.consilia(view); return; }
  if (head === 'scrna') { markNav(null); Pages.scrna(view); return; }
  if (head === 'pbpk') { markNav(null); Pages.pbpk(view); return; }
  if (head === 'formula') { markNav(null); Pages.formula(view); return; }
  if (head === 'target-calc') { markNav(null); Pages.targetcalc(view); return; }
  if (head === 'virtual-ko') { markNav(null); Pages.vko(view); return; }
  if (head === 'formula-db') { markNav('datasets'); Pages.formuladb(view); return; }
  if (head === 'cases') { markNav(null); Pages.caseslib(view); return; }
  // 科研工具页已并入技能市场：旧书签 #/tools 落到「分析工具」分区
  if (head === 'tools') { location.replace('#/market?sec=analysis'); return; }
  if (head === 'projects') { markNav(null); Pages.projects(view, query); return; }
  if (head === 'project' && seg[1]) {
    markNav(null); Pages.project(view, seg[1], query); return;
  }
  // 已合并：旧的 #/assistant 落到工作台（不再单独渲染 Pages.chat）
  if (head === 'assistant') { location.replace('#/studio'); return; }
  // 原「方法推荐」（规则推荐 → 一键运行）已并入研究方案页的「按数据推荐方法」页签。
  // 旧书签 #/planner?kind=imaging 带着参数跳过去，不 404。
  if (head === 'planner') {
    const q = new URLSearchParams(query);
    q.set('mode', 'method');
    location.replace('#/projects?' + q.toString());
    return;
  }
  // 代码浏览与缺口复现不再是导航入口：前者直接看文件夹，后者属于开发自检。
  // 保留路由以免旧链接 404，但页面上不露出。
  if (head === 'gaps') { markNav(null); Pages.gaps(view); return; }
  if (head === 'gap' && seg[1]) { markNav(null); Pages.gapRun(view, seg[1], query); return; }
  if (head === 'code') { markNav(null); Pages.code(view, query); return; }
  if (head === 'jobs') { markNav(null); Pages.jobs(view); return; }
  if (head === 'cleanup') {
    markNav(null);
    Pages.cleanup(view);
    return;
  }
  // 中医药已拆成科研工具（见 /api/tcm/tools）。这一页只保留能力地图与登记表，
  // 侧栏不再有入口，旧书签仍可用。
  if (head === 'compute') { markNav(null); Pages.compute(view); return; }
  // GPU 节点：用户/管理员登记自己的 AutoDL 实例 SSH（凭据加密存储）
  if (head === 'gpu') { markNav('gpu'); Pages.gpu(view); return; }
  if (head === 'tcm') { markNav(null); Pages.tcm(view); return; }
  // 证候测量：从「中医药工作台第五个页签」提为独立工具页，工具卡直接跳这里
  if (head === 'syndrome') {
    markNav(null);
    setTitle('证候测量', '<a href="#/">科研工作台</a> / 证候测量', null);
    view.innerHTML = '<div id="syd-host"></div>';
    if (Pages.syndromeMeasure) Pages.syndromeMeasure($('#syd-host'));
    else view.innerHTML = '<div class="empty">测量模块未加载</div>';
    return;
  }

  view.innerHTML = '<div class="empty">未知页面：' + esc(location.hash) + '</div>';
}

function mountQuickEntry() {
  // 顶栏原来固定一个「临床统计 · N 法」chip，与侧栏、工作台快捷入口重复三处。
  // 现在只回填侧栏计数（按目录实时算，不写死），顶栏不再放入口。
  const n = ((App.catalog && App.catalog.caps) || []).filter((c) => c.line === 'stats').length;
  const nav = document.querySelector('a.nav-item[href="#/stats"] .cnt');
  if (nav && n) nav.textContent = n + ' 法';
}

function paintEnv() {
  const e = App.env || {};
  // 设备名翻成人话；后端已保证探测失败时回 cpu，这里再兜一层，界面上永远不出现 unknown
  const DEV = { cpu: 'CPU', cuda: 'GPU（CUDA）', npu: 'NPU（昇腾）' };
  const dev = DEV[e.device] || (e.python ? 'CPU' : '检测中');
  $('#env-device').textContent = dev;
  $('#env-torch').textContent = e.torch || '未安装';
  const py = (e.python || '').split(/[\\/]/).pop();
  $('#env-py').textContent = py || '—';
  $('#env-py').title = e.python || '';
  // 折叠状态下的摘要：只写最关键的一项（设备），其余点开看
  const sum = $('#env-dev-sum');
  if (sum) {
    sum.textContent = dev + (e.torch ? ' · torch ' + e.torch : (e.python ? ' · 未装 torch' : ''));
    sum.title = e.device_note || '';
  }
  // 连接状态缩成「点 + 短词」，详情放悬停提示：长文本曾把顶栏撑满（torch 报错堆栈事件）
  const chip = $('#conn');
  if (e.python) {
    chip.className = 'chip ok conn-dot';
    chip.textContent = '已连接';
    chip.title = '设备 ' + (e.device || '?') + ' · torch ' + (e.torch || '未安装')
      + '\n解释器 ' + (e.python || '');
  } else {
    chip.className = 'chip err conn-dot';
    chip.textContent = '后端未连接';
    chip.title = '后端接口 /api/caps/env 无响应';
  }
}

/* 侧边栏折叠：窄屏、投屏、只看一张图的时候，238px 的导航很碍事。
 * 状态记在 localStorage，刷新不回到展开态。 */
function initSidebarToggle() {
  const KEY = 'kunai.sb.hidden';
  const isHidden = () => document.body.classList.contains('sb-hidden');
  const apply = (hidden) => {
    document.body.classList.toggle('sb-hidden', hidden);
    try { localStorage.setItem(KEY, hidden ? '1' : '0'); } catch (e) { /* 隐私模式 */ }
    const btn = $('#sb-toggle');
    if (btn) {
      btn.title = hidden ? '显示侧边栏（Ctrl+B）' : '隐藏侧边栏（Ctrl+B）';
      btn.classList.toggle('on', hidden);
      btn.setAttribute('aria-expanded', String(!hidden));
      btn.setAttribute('aria-label', hidden ? '展开侧栏' : '折叠侧栏');
    }
  };
  let hidden = false;
  try { hidden = localStorage.getItem(KEY) === '1'; } catch {}
  apply(hidden);
  $('#skip-content').onclick = () => $('#view').focus();
  const btn = $('#sb-toggle');
  if (btn) btn.onclick = () => apply(!isHidden());
  document.addEventListener('keydown', (e) => {
    if ((e.ctrlKey || e.metaKey) && (e.key === 'b' || e.key === 'B')) {
      e.preventDefault();
      apply(!isHidden());
    }
  });
}

/* 侧栏用户区：登录态只在服务端 cookie 里，这里只负责显示。
 * 未登录时保持「点此登录」的入口——本机单人使用也允许不登录，不强制。 */
let accountPending;
function fetchCurrentAccount() {
  if (!accountPending) {
    accountPending = api('/api/account/me').finally(() => { accountPending = null; });
  }
  return accountPending;
}

async function loadNavUser() {
  const name = $('#nav-user-name');
  const sub = $('#nav-user-sub');
  const av = $('#nav-avatar');
  const wrap = $('#nav-user');
  if (!name || !wrap) return;
  let me = null;
  try { me = await fetchCurrentAccount(); }
  catch (e) { me = null; }
  if (me && me.logged_in && me.user) {
    const u = me.user;
    // 昵称本身可能就叫「管理员」，再拼「· 管理员」会出现两次；角色只在副标题里写一次
    name.textContent = u.nickname || ('用户' + (u.phone_tail || ''));
    const adm = document.getElementById('nav-admin');
    if (adm) adm.hidden = (u.role !== 'admin');
    const role = u.role === 'admin' ? '管理员' : '';
    sub.textContent = (role && role !== u.nickname ? role + ' · ' : '')
      + '积分 ' + (u.compute || 0).toLocaleString('zh-CN');
    // 会员额度另取：/api/membership/me 只在已登录时有数据，失败时保留积分显示
    fetch('/api/membership/me', { credentials: 'same-origin' }).then((r) => r.json()).then((m) => {
      const b = m && m.balance;
      if (!b) return;
      const card = b.card_days_left > 0 ? '会员剩 ' + b.card_days_left + ' 天' : '';
      sub.textContent = (role && role !== u.nickname ? role + ' · ' : '')
        + (card ? card + ' · ' : '') + '额度 ' + (b.total || 0).toLocaleString('zh-CN');
    }).catch(() => { /* 保持积分显示 */ });
    paintNavAvatar(av, u.avatar || me.avatar, u.nickname);
    // 已登录：点头像弹「账户与设置」面板，而不是跳到 #/account。
    // #/account 那条路由虽然也能开弹窗，但它会先渲染整个工作台再叠弹窗，
    // 视觉上闪一下；而且用户只是想改个模型/看算力，不该被带走一个页面。
    wrap.removeAttribute('href');
    wrap.style.cursor = 'pointer';
    wrap.onclick = (e) => {
      e.preventDefault();
      if (window.sOpenAccount) window.sOpenAccount();
      else location.hash = '#/account';
    };
    wrap.title = '账户与设置';
  } else {
    name.textContent = '未登录';
    sub.textContent = '点此登录';
    av.textContent = '·';
    wrap.setAttribute('href', '/portal.html');
    wrap.onclick = null;
    wrap.title = '去门户登录';
  }
}

/* 侧栏头像：有图用图，图挂了或还没有图时退回昵称首字。账户面板换头像后会再调一次。 */
function paintNavAvatar(av, avatar, nickname) {
  if (!av) return;
  const letter = (nickname || '?').slice(0, 1).toUpperCase();
  // 后端 /api/account/me 给的是字符串 URL，/api/avatar/* 给的是 {url}；两种都认
  const src = typeof avatar === 'string' ? avatar : (avatar && avatar.url);
  if (!src) { av.textContent = letter; av.classList.remove('has-img'); return; }
  av.textContent = '';
  const img = document.createElement('img');
  img.src = src;
  img.alt = '';
  img.onerror = () => { av.textContent = letter; av.classList.remove('has-img'); };
  av.appendChild(img);
  av.classList.add('has-img');
}
window.paintNavAvatar = paintNavAvatar;

async function boot() {
  // 侧栏必须最先生成：下面的市场计数（#nav-mk-cnt）、管理员入口（#nav-admin）、
  // 图库计数（#nav-fig-count）都往侧栏节点里写值，节点不在就静默丢失。
  if (window.KWF) KWF.paintNav();
  wireModal();
  // 顶栏通知铃铛已按需求隐藏：不再挂载，也不再每 60 秒轮询 /api/notify/count。
  // 通知功能（后端 /api/notify* 与 notify_bell.js）保持完好，需要恢复时取消下面两行注释即可。
  // if (window.NotifyBell) {
  //   try {
  //     NotifyBell.mount(document.getElementById('nb-host'));
  //     NotifyBell.paintMarketCount();
  //   } catch (e) { /* 忽略 */ }
  // }
  // 技能市场计数原本搭在 NotifyBell 里，隐藏铃铛后会连它一起丢掉，这里单独补上。
  if (window.NotifyBell && NotifyBell.paintMarketCount) {
    try { NotifyBell.paintMarketCount(); } catch (e) { /* 忽略 */ }
  }
  initSidebarToggle();
  loadNavUser();
  window.addEventListener('hashchange', route);

  App.environmentReady = api('/api/caps/env').catch(() => ({})).then(data => {
    App.env = data;
    paintEnv();
  });
  // route() 是 async 的，不 catch 的话一次异常会让页面永久停在
  // index.html 里那句「载入中…」——没有任何提示，看着就像"页面坏了"。
  // 这里显式兜住：把错误画到 view 上，并把可用的页面入口列出来。
  try {
    App.ready = route();
    await App.ready;
  } catch (e) {
    routeFail(e);
  }
}

/** 路由渲染失败时的兜底界面：说清是哪一步失败，给出可点的入口。 */
function routeFail(e) {
  const view = document.getElementById('view');
  const msg = (e && (e.message || e.toString())) || '未知错误';
  if (view) {
    view.innerHTML = '<div class="card" style="padding:22px">'
      + '<h3 style="margin:0 0 8px;font-size:15px">这个页面没能载入</h3>'
      + '<p style="margin:0 0 14px;font-size:12.6px;color:#5b6676;line-height:1.8">'
      + '原因：' + esc(msg) + '<br>常见情况是某个页面脚本没加载完就被路由调用了，'
      + '刷新一次通常就好。</p>'
      + '<button class="btn primary" id="route-retry">重新载入</button> '
      + '<a class="btn ghost" href="#/">回科研工作台</a></div>';
    const b = document.getElementById('route-retry');
    if (b) b.onclick = () => location.reload();
  }
  if (window.console) console.error('[route]', e);
}

boot();
