/* 科研流程骨架：侧栏分组、流程条、概览阶段、面包屑、首屏流程图都从这一份 STAGES 生成。
 *
 * 为什么单独一份
 * --------------
 * 之前侧栏写在 index.html、概览阶段写在 pages.js、面包屑散在每个页面里，
 * 改一处漏两处：概览有「方法推荐」侧栏没有；面包屑根节点有的叫「概览」有的叫「首页」。
 * 现在只维护这里，其余地方读它。
 *
 * 阶段色取病理染色（苏木精紫 / 普鲁士蓝 / 甲基绿 / 伊红 / 姜黄），
 * 只有带编号的五个阶段是「流程」；开始 / 扩展 / 账号不进流程条。
 */
'use strict';

/* 双色图标：[淡色块层, 线稿层]，24 网格。淡色块是表意主体，线稿负责细节。 */
const WF_ICONS = {
  studio: ['<circle cx="12" cy="12" r="8"/>',
    '<path d="M12 4.5l1.9 4.6 4.6 1.9-4.6 1.9L12 17.5l-1.9-4.6L5.5 11l4.6-1.9z"/>'
    + '<path d="M18.6 15.8l.6 1.4 1.4.6-1.4.6-.6 1.4-.6-1.4-1.4-.6 1.4-.6z"/>'],
  overview: ['<path d="M4 6.5l5-2 6 2 5-2v13l-5 2-6-2-5 2z"/>',
    '<path d="M4 6.5l5-2 6 2 5-2v13l-5 2-6-2-5 2z"/><path d="M9 4.5v13"/><path d="M15 6.5v13"/>'],
  projects: ['<rect x="5" y="5" width="14" height="16" rx="2"/>',
    '<rect x="5" y="5" width="14" height="16" rx="2"/><path d="M9 3.5h6v3H9z"/>'
    + '<path d="M8.5 11h7"/><path d="M8.5 14.5h7"/><path d="M8.5 18h4"/>'],
  feed: ['<rect x="4" y="7" width="12" height="13.5" rx="1.6"/>',
    '<rect x="4" y="7" width="12" height="13.5" rx="1.6"/>'
    + '<path d="M8 4h10.4A1.6 1.6 0 0 1 20 5.6V17"/>'
    + '<path d="M7 11h6"/><path d="M7 14h6"/><path d="M7 17h3.5"/>'],
  papers: ['<path d="M6 3.5h8l4 4v13H6z"/>',
    '<path d="M6 3.5h8l4 4v13H6z"/><path d="M14 3.5v4h4"/>'
    + '<path d="M9.3 14.6a2.9 2.9 0 1 0 .8-2.6"/><path d="M9.5 10.4v1.9h1.9"/>'],
  search: ['<circle cx="10.5" cy="10.5" r="6.2"/>',
    '<circle cx="10.5" cy="10.5" r="6"/><path d="M15 15l5 5"/><path d="M8 9h5"/><path d="M8 12h3.5"/>'],
  datasets: ['<ellipse cx="12" cy="6.5" rx="7" ry="2.8"/>',
    '<ellipse cx="12" cy="6.5" rx="7" ry="2.8"/>'
    + '<path d="M5 6.5v11c0 1.5 3.1 2.8 7 2.8s7-1.3 7-2.8v-11"/>'
    + '<path d="M5 12c0 1.5 3.1 2.8 7 2.8s7-1.3 7-2.8"/>'],
  planner: ['<circle cx="6" cy="12" r="3.2"/>',
    '<circle cx="6" cy="12" r="2.4"/><path d="M8.4 12h3"/><path d="M11.4 12c2.2 0 2.4-5 5-5h1"/>'
    + '<path d="M11.4 12c2.2 0 2.4 5 5 5h1"/><circle cx="19" cy="7" r="1.5"/><circle cx="19" cy="17" r="1.5"/>'],
  stats: ['<path d="M7 12h3v7.5H7zM14 7.5h3v12h-3z"/>',
    '<path d="M4 4.5v15h16"/><path d="M7 19.5V12h3v7.5"/><path d="M14 19.5v-12h3v12"/>'],
  tools: ['<rect x="3.5" y="8.5" width="17" height="11" rx="2"/>',
    '<rect x="3.5" y="8.5" width="17" height="11" rx="2"/><path d="M9 8.5V6h6v2.5"/>'
    + '<path d="M3.5 13.5h17"/><path d="M11 12.5v2h2v-2"/>'],
  figures: ['<rect x="4" y="4.5" width="16" height="15" rx="2"/>',
    '<rect x="4" y="4.5" width="16" height="15" rx="2"/><path d="M7 16l3.6-4 3 2.4L17.5 9"/>'
    + '<circle cx="7" cy="16" r=".9"/><circle cx="10.6" cy="12" r=".9"/>'
    + '<circle cx="13.6" cy="14.4" r=".9"/><circle cx="17.5" cy="9" r=".9"/>'],
  figlab: ['<path d="M12 3.5l7.5 4.3v8.4L12 20.5l-7.5-4.3V7.8z"/>',
    '<path d="M12 3.5l7.5 4.3v8.4L12 20.5l-7.5-4.3V7.8z"/><path d="M4.5 7.8L12 12l7.5-4.2"/>'
    + '<path d="M12 12v8.5"/>'],
  jobs: ['<circle cx="12" cy="12" r="8"/>',
    '<circle cx="12" cy="12" r="8"/><path d="M12 7.5V12l3.2 2"/><path d="M4 12H2.5"/><path d="M21.5 12H20"/>'],
  market: ['<path d="M4.5 9.5h15l-1.2 10H5.7z"/>',
    '<path d="M4.5 9.5h15l-1.2 10H5.7z"/><path d="M8.5 9.5V7a3.5 3.5 0 0 1 7 0v2.5"/>'
    + '<path d="M9.5 14.5l2 2 3.5-3.6"/>'],
  lab: ['<path d="M9.5 10.5L5 18.6A1.6 1.6 0 0 0 6.4 21h11.2a1.6 1.6 0 0 0 1.4-2.4l-4.5-8.1z"/>',
    '<path d="M9.5 3.5h5"/><path d="M10 3.5v7L5 18.6A1.6 1.6 0 0 0 6.4 21h11.2a1.6 1.6 0 0 0 1.4-2.4L14 10.5v-7"/>'
    + '<path d="M7.4 15.5h9.2"/>'],
  opentools: ['<path d="M8 4.5h8v5H8z"/>',
    '<rect x="8" y="4.5" width="8" height="5" rx="1.2"/><rect x="3" y="14.5" width="7" height="5" rx="1.2"/>'
    + '<rect x="14" y="14.5" width="7" height="5" rx="1.2"/><path d="M12 9.5v2.5"/><path d="M6.5 14.5V12h11v2.5"/>'],
  account: ['<circle cx="12" cy="8.5" r="3.8"/>',
    '<circle cx="12" cy="8.5" r="3.6"/><path d="M4.8 20c.9-3.6 3.8-5.6 7.2-5.6s6.3 2 7.2 5.6"/>'],
  admin: ['<path d="M12 3.5l7 2.6v5.6c0 4.2-2.9 7.6-7 8.8-4.1-1.2-7-4.6-7-8.8V6.1z"/>',
    '<path d="M12 3.5l7 2.6v5.6c0 4.2-2.9 7.6-7 8.8-4.1-1.2-7-4.6-7-8.8V6.1z"/><path d="M9 12l2 2 4-4"/>'],
  chat: ['<path d="M4.5 5.5h15v10h-8l-4.5 3.5v-3.5H4.5z"/>',
    '<path d="M4.5 5.5h15v10h-8l-4.5 3.5v-3.5H4.5z"/><path d="M8.5 10.5h.01"/><path d="M12 10.5h.01"/>'
    + '<path d="M15.5 10.5h.01"/>'],
  run: ['<path d="M7 5l12 7-12 7z"/>', '<path d="M7 5l12 7-12 7z"/>'],
  gear: ['<circle cx="12" cy="12" r="3.2"/>',
    '<circle cx="12" cy="12" r="3"/><path d="M12 3.5v2.5M12 18v2.5M3.5 12H6M18 12h2.5'
    + 'M6 6l1.8 1.8M16.2 16.2L18 18M6 18l1.8-1.8M16.2 7.8L18 6"/>'],
};

/* 五个流程阶段 + 三个非流程分组。tone 对应 CSS 变量 --wf-<tone>。 */
const WF_STAGES = [
  { key: 'start', n: 0, cn: '开始', hint: '把研究问题交给工作台', tone: 'ink', flow: false,
    items: [
      { ico: 'studio', name: '科研工作台', href: '#/studio', route: ['studio', ''], line: 'studio',
        desc: '描述一个研究问题，自动拆解步骤并留下每一步的命令与产物', primary: true },
      { ico: 'overview', name: '概览', href: '#/overview', route: ['overview'],
        desc: '五个阶段的入口地图' },
    ] },
  { key: 'topic', n: 1, cn: '定题与文献', hint: '先确认问题值得做、有数据可用', tone: 'hema', flow: true,
    out: '研究方案、参考文献、候选数据集',
    items: [
      // 「方法推荐」已并入研究方案（页签「按数据推荐方法」），planner 路由归到这里
      { ico: 'projects', name: '研究方案', href: '#/projects', route: ['projects', 'project', 'planner'],
        desc: '按研究类型选模板，或按数据类型推荐方法；建方案后跑参数队列到论文' },
      { ico: 'feed', name: '论文推荐', href: '#/feed', route: ['feed'], line: 'feed', cnt: '每日',
        desc: '按关键词每日推送，可一键转入复现' },
      { ico: 'papers', name: '论文复现', href: '#/papers', route: ['papers'], line: 'papers', cnt: '经典',
        desc: '经典论文配对应流水线，对照原文核验' },
    ] },
  { key: 'data', n: 2, cn: '数据准备', hint: '找数据、选方法、做划分', tone: 'prus', flow: true,
    out: '清洗后的数据表、训练/验证划分',
    items: [
      // 数据集 = 公开数据集（含平台预装的外部公开库）+ 本地数据库（中药/病案/方剂，
      // 以及本机自有资产），三个检索页也归在这里
      { ico: 'datasets', name: '数据集', href: '#/datasets', line: 'datasets',
        route: ['datasets', 'database', 'cases', 'formula-db'],
        cnt: '目录', desc: '公开数据集与本地数据库，标注获取方式与许可' },
    ] },
  { key: 'analysis', n: 3, cn: '统计与建模', hint: '方法与数据匹配，出主表与模型', tone: 'meth', flow: true,
    out: '三线表、模型指标、运行记录',
    items: [
      // 科研工具已并入技能市场（侧栏「扩展」组）。单项分析页仍归第 3 阶段：
      // 侧栏不给它们独立入口，但流程条与面包屑要知道它们在「统计与建模」。
      { ico: 'stats', name: '临床统计', href: '#/stats', line: 'stats',
        route: ['stats', 'run', 'line', 'ml', 'ppi', 'enrich', 'absorbed', 'docking', 'drug-target',
          'admet', 'disease-target', 'heritage', 'consilia', 'scrna', 'pbpk',
          'formula', 'target-calc', 'virtual-ko', 'net', 'omics', 'causal',
          'rad-mech', 'cfd', 'md-bind', 'mr', 'sample-size', 'uncertainty', 'fairness',
          'syndrome', 'tcm', 'hd', 'gaps', 'code', 'cleanup'],
        cnt: '', cntKey: 'stats', desc: '基线表、检验、回归、生存、预测模型' },
    ] },
  { key: 'figure', n: 4, cn: '作图', hint: '把结果变成可投稿的图', tone: 'eosin', flow: true,
    out: '300 dpi 图件、矢量示意图',
    items: [
      { ico: 'figures', name: '数据作图', href: '#/figures', line: 'figures',
        route: ['figures', 'figure', 'microbiome', 'tumor', 'sc', 'tr', 'om', 'table', 'figspec'],
        cnt: '', cntKey: 'figures', desc: '出版级模板，图带代码与数据' },
      { ico: 'figlab', name: '插图排版', href: '#/figlab', route: ['figlab'], line: 'figlab',
        cnt: '示意图', desc: '机制图、流程图、实验设计图，矢量导出' },
    ] },
  { key: 'archive', n: 5, cn: '产出与归档', hint: '每一步留痕，返修不用从头跑', tone: 'curc', flow: true,
    out: '可复现包、运行记录、初稿',
    items: [
      { ico: 'jobs', name: '运行记录', href: '#/jobs', route: ['jobs', 'gap'],
        desc: '所有任务与工具调用，带输入、输出、耗时' },
    ] },
  { key: 'ext', n: 0, cn: '扩展', hint: '', tone: 'slate', flow: false,
    items: [
      // 实验室、科研工具页都已并入技能市场：#/lab、#/tools 归到这一项下，侧栏不再单独列
      { ico: 'market', name: '技能市场', href: '#/market', route: ['market', 'lab', 'tools'], line: 'market',
        cntId: 'nav-mk-cnt', desc: '技能、分析工具、批处理、在线平台、软件环境与预训练模型' },
      { ico: 'opentools', name: '创作中心', href: '#/opentools', route: ['opentools'],
        line: 'opentools', cnt: '', desc: '浏览官方应用、提交创作与跟进审核' },
      // 自己的 AutoDL 实例（SSH）：登记后任务可直接在它上面跑，不占平台 GPU 额度
      { ico: 'serving', name: 'GPU 节点', href: '#/gpu', route: ['gpu', 'compute'], line: 'gpu',
        cnt: '', desc: '登记自己的 AutoDL 实例 SSH，任务可直接在它上面跑' },
    ] },
  { key: 'me', n: 0, cn: '账号', hint: '', tone: 'slate', flow: false,
    items: [
      { ico: 'account', name: '账号与工单', href: '#/my', route: ['my', 'account'], line: 'my',
        desc: '个人资料、邀请、工单' },
      { ico: 'admin', name: '管理后台', href: '#/admin', route: ['admin', 'tickets-admin'], line: 'admin',
        cnt: 'Admin', adminOnly: true, desc: '' },
    ] },
];
/** 双色图标。未知名字退回 icons.js 的单色图标，不抛错。 */
function wfIcon(name, size) {
  const s = size || 18;
  const p = WF_ICONS[name];
  if (!p) return typeof ic === 'function' ? ic(name, s) : '';
  return '<svg class="wf-ic" viewBox="0 0 24 24" width="' + s + '" height="' + s
    + '" aria-hidden="true" focusable="false">'
    + '<g class="wf-ic-fill">' + p[0] + '</g>'
    + '<g class="wf-ic-line" fill="none" stroke="currentColor" stroke-width="1.6"'
    + ' stroke-linecap="round" stroke-linejoin="round">' + p[1] + '</g></svg>';
}

/** 当前路由头 → { stage, item }。找不到返回 null（例如未知页面）。 */
function wfLocate(head) {
  const h = head || '';
  for (const st of WF_STAGES) {
    for (const it of st.items) {
      if ((it.route || []).includes(h)) return { stage: st, item: it };
    }
  }
  return null;
}

const WF_FLOW = () => WF_STAGES.filter((s) => s.flow);

/** 生成侧栏导航。保留 .nav-sec / .nav-title / .nav-item 类名与原有 id，
 *  测试、markNav、计数回填（nav-fig-count / nav-mk-cnt / nav-admin）都依赖它们。 */
function wfPaintNav() {
  const host = document.getElementById('nav-scroll');
  if (!host) return;
  host.innerHTML = WF_STAGES.map((st) => ''
    + '<div class="nav-sec" data-tone="' + st.tone + '">'
    + '<div class="nav-title">'
    + (st.flow ? '<span class="nav-step">' + st.n + '</span>' : '')
    + esc(st.cn) + '</div>'
    + st.items.map((it) => {
      const id = it.adminOnly ? ' id="nav-admin" hidden' : '';
      /* 右侧备注（每日 / 目录 / 106 法 / 358 张 / 社区 / AI）已去掉：侧栏只留「图标 + 名称」。
       * 计数回填的调用方（app.js 的 loadBoot、notify_bell.js）都判了空，节点不在就静默跳过。 */
      return '<a class="nav-item' + (it.primary ? ' primary' : '') + '"' + id
        + ' href="' + it.href + '"' + (it.line ? ' data-line="' + it.line + '"' : '')
        + ' data-tone="' + st.tone + '">'
        + '<span class="ico">' + wfIcon(it.ico, 18) + '</span>' + esc(it.name) + '</a>';
    }).join('')
    + '</div>').join('');
}

/** 页面顶部的流程条：五个阶段，当前高亮，已过的阶段变实色，右侧给「下一步」。 */
function wfFlowBar(head) {
  const loc = wfLocate(head);
  if (!loc || !loc.stage.flow) return '';
  const flow = WF_FLOW();
  const idx = flow.indexOf(loc.stage);
  const next = flow[idx + 1];
  const prev = flow[idx - 1];
  return '<nav class="wf-bar" aria-label="科研流程" data-tone="' + loc.stage.tone + '">'
    + '<ol class="wf-steps">' + flow.map((st, i) => {
      const cls = i < idx ? 'past' : i === idx ? 'now' : 'next';
      return '<li class="wf-step ' + cls + '" data-tone="' + st.tone + '">'
        + '<a href="' + st.items[0].href + '"' + (i === idx ? ' aria-current="step"' : '') + '>'
        + '<span class="wf-n">' + st.n + '</span><span class="wf-t">' + esc(st.cn) + '</span></a></li>';
    }).join('') + '</ol>'
    + '<div class="wf-move">'
    + (prev ? '<a class="wf-prev" href="' + prev.items[0].href + '" title="上一步：' + esc(prev.cn)
      + '">‹ ' + esc(prev.items[0].name) + '</a>' : '')
    + (next ? '<a class="wf-next" href="' + next.items[0].href + '">下一步：'
      + esc(next.items[0].name) + ' ›</a>' : '<a class="wf-next" href="#/studio">回到工作台 ›</a>')
    + '</div></nav>';
}

/** 把流程条插到 #view 顶部。页面重绘会清掉 #view，所以由 route() 在每次渲染后调用。 */
function wfMountBar(head) {
  const view = document.getElementById('view');
  if (!view) return;
  const old = document.getElementById('wf-bar-host');
  if (old) old.remove();
  const html = wfFlowBar(head);
  if (!html) return;
  const box = document.createElement('div');
  box.id = 'wf-bar-host';
  box.innerHTML = html;
  view.parentNode.insertBefore(box, view);
}

/** 统一面包屑：工作台 / 阶段 / 页面。页面自己传的 crumb 末段保留。 */
function wfCrumb(head, tail) {
  const loc = wfLocate(head);
  const root = '<a href="#/">科研工作台</a>';
  if (!loc || loc.item.href === '#/studio') return tail ? root + ' / ' + tail : root;
  const parts = [root];
  if (loc.stage.flow) parts.push('<span class="wf-crumb-st" data-tone="' + loc.stage.tone + '">'
    + loc.stage.n + ' · ' + esc(loc.stage.cn) + '</span>');
  if (tail) parts.push(tail);
  else parts.push(esc(loc.item.name));
  return parts.join(' / ');
}

/** 首屏流程图：工作台撰写区上方的五阶段链，带每阶段产物。只在这里有一次进场动效。 */
function wfHeroDiagram() {
  return '<div class="wf-hero" role="list" aria-label="kunai 会依次完成的五个阶段">'
    + WF_FLOW().map((st, i) => ''
      + '<a class="wf-hero-s" role="listitem" href="' + st.items[0].href + '" data-tone="' + st.tone
      + '" style="--i:' + i + '">'
      + '<span class="wf-hero-ico">' + wfIcon(st.items[0].ico, 22) + '</span>'
      + '<span class="wf-hero-n">' + st.n + '</span>'
      + '<b>' + esc(st.cn) + '</b><small>' + esc(st.out || '') + '</small></a>').join('')
    + '</div>';
}

/* 工作台上的流程脊：五个阶段竖排，每行带编号、阶段名与产物。
 * 首屏原先用横向五连图，窄屏会被裁、产物说明也只放得下一行；
 * 竖排既能放全产物，又能和工作台输入区并排成「左边写、右边看流程」的版式。 */
function wfStageRail() {
  return '<ol class="wf-rail" aria-label="kunai 会依次完成的五个阶段">'
    + WF_FLOW().map((st) => ''
      + '<li class="wf-rail-i" data-tone="' + st.tone + '">'
      + '<a class="wf-rail-a" href="' + st.items[0].href + '">'
      + '<span class="wf-rail-n">' + st.n + '</span>'
      + '<span class="wf-rail-t"><b>' + esc(st.cn) + '</b>'
      + '<small>' + esc(st.out || '') + '</small></span>'
      + '<span class="wf-rail-x" aria-hidden="true">›</span>'
      + '</a></li>').join('')
    + '</ol>';
}

/* 挂在 KWF 而不是 WF：tool_wgcna.js 的 WGCNA 引擎已占用全局 WF。 */
window.KWF = { STAGES: WF_STAGES, icon: wfIcon, locate: wfLocate, paintNav: wfPaintNav,
  flowBar: wfFlowBar, mountBar: wfMountBar, crumb: wfCrumb, hero: wfHeroDiagram,
  stageRail: wfStageRail };

/* 脚本在 body 末尾同步加载，DOM 已就绪：立刻画侧栏，
 * 这样 boot() 里 loadNavUser（#nav-admin）与 paintMarketCount（#nav-mk-cnt）都能找到节点。 */
if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', wfPaintNav);
else wfPaintNav();
