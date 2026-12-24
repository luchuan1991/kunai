/* 科研工作台（对话式）：工作台着陆页 + 会话列表 + 快捷提示词 + 模型选择 + 流式输出。
 *
 * 与 #/planner（原「研究助手」）的分工
 * ----------------------------------
 * planner 是「填表 → 规则推荐 → 一键运行」，结论可审计、可复现；
 * 这里是「对话 → 改 → 追问」，产出是文字。写综述、润色英文、回审稿意见走这里，
 * 要跑统计/建模走 planner 或作图页。两者不合并：一个是方法选择器，一个是文稿工作台。
 *
 * 数据在哪
 * -------
 * 会话只存浏览器 localStorage（`kunai.chat.sessions`），服务端不写库、不落日志文件。
 * 病历摘要一旦进服务端日志，PHI 就散落在磁盘各处，这个代价不值得省。
 */
'use strict';

const CHAT_STORE_KEY = 'kunai.chat.sessions';
const CHAT_TABS = [
  { k: 'chat', cn: '对话', keys: null },
  { k: 'write', cn: '写作润色',
    keys: ['paper_writing', 'polish_en', 'polish_multi', 'condense_en', 'cover_letter', 'polish_zh', 'translate'] },
  { k: 'search', cn: '文献检索', keys: ['pubmed', 'paper_reading', 'clinical_research'] },
];
/* 站内工具面板。三组：
 *   通用   —— 每天要用的（作图 / 统计 / ML / 方法推荐）
 *   专科   —— 中医药与专科知识库里**最硬的几个**：证候测量、透析通路知识库
 *   中医药 —— 其余按域列前几条，全量在资源抽屉（22 张卡塞进 320px 的下拉没法用）
 *
 * 中医药原来是一条独立能力线（侧栏「中医药工作台」），要经过
 * 「侧栏 → 5 个页签 → 某一层场景卡」三层才点到具体工具。改成工具后一步到位。 */
const CHAT_TOOLS = [
  ['#/figures', '数据作图', '把结果画成投稿图（48 个模板）'],
  ['#/stats', '临床统计', '基线表、检验、回归、生存（84 法）'],
  ['#/ml', '机器学习', '四步向导 + 进阶分析'],
  ['#/projects?mode=method', '研究方案 · 方法推荐', '按数据类型推荐方法并一键运行'],
  ['#/compute', '算力与选型', '配 AutoDL、估显存与机时、给镜像与依赖组合'],
];
const CHAT_TOOLS_SPECIALTY = [
  ['#/syndrome', '证候测量（无金标）', '一致性 → 潜类别 Se/Sp → 错分校正 → 跨中心不变性'],
  ['#/hd', '透析通路知识库', '指南与共识的实体关系图谱，带书目/逐条核对进度'],
];
const CHAT_TCM_PREVIEW = 5;    // 面板里先给几条最常用的，其余进抽屉

const Chat = {
  cfg: null,
  tab: 'chat',
  prompt: '',          // 当前快捷提示词 key
  model: '',
  msgs: [],            // [{role, content, ts, prompt}]
  sessions: [],
  sid: '',
  busy: false,
  ctrl: null,
  attach: null,        // {name, chars, text}
  promptOpen: false,
  toolsOpen: false,
  tcmTools: null,      // /api/tcm/tools 的一次性缓存（工具面板与抽屉共用）
};

function chatLoad() {
  try {
    const v = JSON.parse(localStorage.getItem(CHAT_STORE_KEY) || '[]');
    Chat.sessions = Array.isArray(v) ? v : [];
  } catch (e) { Chat.sessions = []; }
  if (!Chat.sid) chatNewSession(false);
}

function chatSave() {
  if (!Chat.sid) return;
  if (!Chat.msgs.length) return;                 // 空会话不落盘，避免历史里堆「新对话」
  let cur = Chat.sessions.find((s) => s.id === Chat.sid);
  /* 第一次发消息时 sid 已生成，但 sessions 里还没有这条记录。
   * 原实现只更新已有对象，结果 localStorage 永远为空，左侧一直「暂无对话历史」。 */
  if (!cur) {
    cur = { id: Chat.sid, msgs: [], ts: Date.now(), title: '新对话' };
    Chat.sessions.push(cur);
  }
  cur.msgs = Chat.msgs.slice(-60);
  cur.ts = Date.now();
  const first = Chat.msgs.find((m) => m.role === 'user');
  cur.title = first ? first.content.replace(/\s+/g, ' ').slice(0, 24) : '新对话';
  Chat.sessions = Chat.sessions.filter((s) => s.msgs && s.msgs.length).slice(-40);
  try { localStorage.setItem(CHAT_STORE_KEY, JSON.stringify(Chat.sessions)); } catch (e) { /* 满了就算了 */ }
}

function chatNewSession(refresh) {
  chatSave();
  Chat.sid = 'c' + Date.now().toString(36);
  Chat.msgs = [];
  Chat.prompt = '';
  Chat.attach = null;
  Chat.images = [];
  if (refresh) chatRender();
}

function chatOpenSession(id) {
  chatSave();
  const s = Chat.sessions.find((x) => x.id === id);
  if (!s) return;
  Chat.sid = id;
  Chat.msgs = (s.msgs || []).slice();
  Chat.prompt = '';
  Chat.attach = null;
  chatRender();
}

/* ============================ 页面 ============================ */
Pages.chat = function (view) {
  // 工作台现在是首页，面包屑不该再写「概览 / 科研工作台」
  setTitle('科研工作台', '首页', 'assistant');
  view.onclick = null;
  chatLoad();

  view.innerHTML = ''
    + '<div class="chatwrap">'
    + '  <aside class="chatside">'
    + '    <div id="wbx-groups"></div>'
    + '    <button class="btn chatnew" id="c-new">＋ 新对话</button>'
    + '    <div class="chatlist" id="c-list"></div>'
    + '    <div id="wbx-rail"></div>'
    + '    <div class="chatuser" id="c-user"></div>'
    + '  </aside>'
    + '  <main class="chatmain">'
    + '    <header class="chattop">'
    + '      <div class="row" style="gap:6px" id="c-tabs"></div>'
    + '      <div class="row" style="gap:8px">'
    + '        <button class="btn sm ghost" id="c-tools">' + ic('tools', 14) + ' 工具选择</button>'
    + '        <button class="btn sm ghost" id="c-clear">清空本对话</button>'
    + '      </div>'
    + '    </header>'
    + '    <div class="chatscroll" id="c-scroll"></div>'
    + '    <footer class="chatcomposer">'
    + '      <div class="chatopts">'
    + '        <button class="opt" id="c-prompt-btn"><span class="opt-ico">' + ic('misc', 14) + '</span>'
    + '          <span id="c-prompt-label">选择快捷提示词</span><span class="caret">▾</span></button>'
    + '        <span class="opt-static" id="c-model-wrap"><span class="opt-ico">' + ic('ml', 14) + '</span>'
    + '          <select id="c-model" class="mselect"></select></span>'
    + '        <span class="spacer"></span>'
    + '        <span class="opt-static hint" id="c-endpoint"></span>'
    + '      </div>'
    + '      <div class="chatbox">'
    + '        <div class="chatthumbs" id="c-thumbs"></div>'
    + '        <textarea id="c-input" rows="1" placeholder="描述问题，或直接 Ctrl+V 粘贴截图…"></textarea>'
    + '        <div class="chatbox-acts">'
    + '          <label class="iconbtn plus" title="添加截图或文本附件（也可直接 Ctrl+V 粘贴截图）">'
    + '            <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor"'
    + '              stroke-width="2.1" stroke-linecap="round" aria-hidden="true">'
    + '              <path d="M12 5v14M5 12h14"></path></svg>'
    + '            <input type="file" id="c-file" accept="image/*,.txt,.md,.csv,.tsv,.json,.log" hidden></label>'
    + '          <button class="sendbtn" id="c-send" title="发送">↑</button>'
    + '        </div>'
    + '      </div>'
    + '      <div class="chatfoot" id="c-foot"></div>'
    + '    </footer>'
    + '  </main>'
    + '</div>';

  chatRender();
  chatBindDelegate(view);
  if (window.WbExt) { try { WbExt.mount(view); } catch (e) { console.warn('[wbx] mount', e); } }
  chatBindShots(view);
  chatLoadConfig().then(() => {
    // ?cfg=1 直接弹连接设置，方便远程指导同事填 Key（也用于自测）
    if (new URLSearchParams(location.search).get('cfg') === '1') chatShowConfig();
  });
};

/* 科研工作台：空会话时的着陆页。
 *
 * 五个模式不是装饰：每个模式带一句「任务前缀」，启动时拼在用户输入前面，
 * 决定了大模型的输出骨架（框架 / 机制 / 适应症 / 靶点 / 复方）。
 * 切换模式只换占位符与示例，已输入的内容保留 —— 用户常常写到一半才想清该用哪个模式。
 */
const WB_MODES = [
  { k: 'frame', cn: '研究框架生成', prompt: 'paper_writing',
    ph: '描述研究主题、复方或疾病机制问题，例如：围绕四妙勇安汤治疗血栓闭塞性脉管炎生成研究框架',
    prefix: '【研究框架生成】请把下面这个方向拆成可执行的研究框架：科学问题与可检验假设、技术路线、'
      + '关键实验（分组 / 样本量 / 结局指标）、预期产出、主要风险与备选方案。\n\n研究方向：',
    chips: ['四妙勇安汤治疗血栓闭塞性脉管炎的研究框架',
      '黄芪-丹参对干预心肌纤维化的研究框架',
      '基于网络药理学探讨桂枝汤治疗流感的作用机制'] },
  { k: 'mechanism', cn: '机制分析', prompt: 'clinical_research',
    ph: '描述研究目标，例如：分析黄芪治疗糖尿病肾病的潜在机制，并给出后续验证实验',
    prefix: '【机制分析】请分析下列干预与疾病之间的潜在机制：分子靶点、通路与网络、细胞类型、'
      + '现有动物与临床证据，并给出可落地的验证实验（体外 / 体内 / 临床样本）与判定标准。\n\n研究对象：',
    chips: ['分析枸杞和糖尿病直接的关系', '分析黄芪治疗糖尿病肾病的潜在机制',
      '丹参酮影响心肌纤维化的机制'] },
  { k: 'indication', cn: '新适应症发现', prompt: 'pubmed',
    ph: '描述候选药物与方向，例如：预测二甲双胍的新适应症',
    prefix: '【新适应症发现】请基于现有证据预测下列药物可能的新适应症：支持证据、作用机制、'
      + '已有临床或流行病学线索、反证与失败风险，以及最小可行的验证路径。\n\n候选药物：',
    chips: ['评估 sildenafil 用于肺高压的潜力', '阿司匹林的新适应症预判'] },
  { k: 'target', cn: '靶点发现', prompt: 'pubmed',
    ph: '描述疾病或表型，例如：非酒精性脂肪肝的候选靶点发现',
    prefix: '【靶点发现】请针对下列疾病 / 表型的候选靶点，按证据强度分层（已有临床证据 / 临床前证据 / '
      + '新预测），并说明可药性、安全性与验证方法。\n\n疾病或表型：',
    chips: ['非酒精性脂肪肝的候选靶点发现', 'EGFR 耐药肺癌的靶点发现', '阿尔茨海默病候选靶标验证'] },
  { k: 'np', cn: '中药网络药理', prompt: 'pubmed',
    ph: '一句话描述复方或疾病，例如：四妙勇安汤治疗血栓闭塞性脉管炎的入血成分与作用机制',
    prefix: '【中药网络药理】请按五步给出可执行方案，每步写明输入数据、关键参数与判定标准：\n'
      + '1) 入血成分筛选（OB / DL / Caco-2 / 水溶性等多参数，说明阈值）；\n'
      + '2) 成分-靶点预测（成分结构 → 靶点，说明数据库与置信度）；\n'
      + '3) PPI 网络与核心靶点（说明网络来源、degree / betweenness 阈值）；\n'
      + '4) GO 与 KEGG 富集（靶点集的通路富集，说明背景集与校正方法）；\n'
      + '5) 分子对接验证（核心成分 vs 核心靶点，说明受体结构与盒子设置）。\n'
      + '每步末尾标注该步能否离线完成。\n\n研究对象：',
    chips: ['四妙勇安汤治疗血栓闭塞性脉管炎的入血成分与作用机制',
      '黄芪-丹参干预心肌纤维化的网络药理与分子对接验证',
      '黄连解毒汤治疗脓毒症的活性成分筛选'] },
  { k: 'formula', cn: '复方优化', prompt: 'clinical_research',
    ph: '描述待优化组方，例如：优化六味地黄丸的配伍比例',
    prefix: '【复方优化】请针对下列复方给出配伍优化建议：君臣佐使关系、剂量区间、可替代药味、'
      + '减毒增效考虑，以及验证设计（拆方 / 析因 / 量效）。\n\n待优化组方：',
    chips: ['优化六味地黄丸的配伍比例', '四妙勇安汤的减毒配伍调整'] },
  {
    k: 'rad', cn: '影像组学', prompt: 'rad_mech',
    ph: '例如：用术前 CT 预测可切除非小细胞肺癌新辅助免疫化疗的 pCR，并解释影像特征对应的生物学过程',
    chips: ['用 CT 影像组学预测 pCR', '这个影像特征像哪条通路', '按 CLAIM 写 Methods'],
  },
  {
    k: 'causal', cn: '因果与 MR', prompt: 'causal_mr',
    ph: '例如：他汀使用与急性肾损伤的关系，先用倾向得分、再用两样本 MR 各验一遍',
    chips: ['他汀与 AKI 的因果效应', 'BMI 与痛风的 MR 分析', '按 STROBE-MR 写 Methods'],
  },
  {
    k: 'eval', cn: '模型上线评估', prompt: 'model_eval',
    ph: '例如：一个预测 AKI 的模型 AUC 0.88，怎么判断它能不能上线',
    chips: ['评估这个模型的校准与公平性', '转人工阈值怎么定', '按 TRIPOD+AI 写报告'],
  },
];
/* 模式是可选的。
 *
 * 原来默认选中「研究框架生成」，用户每句话都被套进框架模板，问一句「这个图怎么画」
 * 也会被要求写技术路线。现在默认不选：直接说话就走自由对话，想收敛输出骨架时再点。
 * 再点一次当前模式 = 取消，不用去找「清除」按钮。
 */
const WB = { mode: '', lastRec: null, pickedRec: '',
             paper: null, pickedPaper: '', trace: null, openGap: '',
             ms: null, msOpen: 'methods', bf: null, msFill: null,
             model: null, mcols: null, mform: null, guard: null, retention: null,
             /* 配图方案：figs 是后端判定结果，figJobs 是本轮出图任务的进度。
              * 用 figsKey 记住「哪份数据 × 哪条路线」，切回去不必重算。 */
             figs: null, figsKey: '', figJobs: {} };

/* 不选模式时的占位与示例：直接指向「从数据到论文」这条主线。 */
const WB_FREE = {
  ph: '说说你手上有什么、想做出什么：例如「我有 312 例血透患者的随访表，想做出能投稿的预后模型论文」',
  chips: [
    '我有随访数据，想做出能投稿的预后模型论文',
    '这批 CT 影像能做出什么文章',
    '帮我从现有结果里挑一个能投 Q2 的角度',
  ],
};

function workbenchHero() {
  const m = WB_MODES.find((x) => x.k === WB.mode) || null;
  const ph = m ? m.ph : WB_FREE.ph;
  const chips = m ? m.chips : WB_FREE.chips;
  return ''
    + '<div class="wb-hero">'
    + '  <h1>开始一项新研究</h1>'
    + '  <div class="wb-sub">' + (m
      ? '已选：' + esc(m.cn) + '（再点一次可取消）'
      : '直接描述就行，下面的模式是可选的') + '</div>'
    + '  <div class="wb-modes">' + WB_MODES.map((x) => '<button class="wb-pill'
      + (m && x.k === m.k ? ' on' : '') + '" data-wb="' + x.k + '">' + esc(x.cn) + '</button>').join('') + '</div>'
    + '  <div class="wb-box">'
    + '    <div class="wb-attach" id="wb-attach" hidden></div>'
    + '    <textarea class="wb-ta" id="wb-ta" maxlength="2000" placeholder="' + esc(ph) + '"></textarea>'
    + '    <div class="wb-foot">'
    + '      <div class="wb-tools">'
    + '        <label class="wb-ib" id="wb-file-btn" data-jstip="上传文件（PDF / Word / Excel / PPT / CSV / 文本）">'
    + '          <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    + '            <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="M17 8l-5-5-5 5"/><path d="M12 3v12"/></svg>'
    + '          <input type="file" id="wb-file" accept=".pdf,.docx,.xlsx,.xlsm,.pptx,.csv,.tsv,.txt,.md,.json,.xml,image/*" hidden>'
    + '        </label>'
    + '        <button class="wb-ib" id="wb-mic" type="button" data-jstip="语音输入">'
    + '          <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    + '            <rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0"/><path d="M12 18v3"/><path d="M8 21h8"/></svg>'
    + '        </button>'
    + '      </div>'
    + '      <div class="wb-foot-r"><span class="wb-count" id="wb-count">0 / 2000</span>'
    + '        <button class="wb-go" id="wb-go" disabled>启动研究</button></div>'
    + '    </div>'
    + '  </div>'
    + '  <div class="wb-chips">' + chips.map((c) => '<button class="wb-chip" data-chip="'
      + esc(c) + '">' + esc(c) + '</button>').join('') + '</div>'
    + '  <div id="wb-guard"></div>'
    + '  <div id="wb-paper"></div>'
    + '  <div id="wb-ms"></div>'
    + '  <div id="wb-model"></div>'
    + '  <div id="wb-bf"></div>'
    + '  <div id="wb-trace"></div>'
    + '  <div id="wb-rec"></div>'
    + '  <div id="wb-trail"></div>'
    + (m && CHAINS[m.k] ? CHAINS[m.k]() : '')
    + '</div>';
}

/* 中药网络药理的五步链路。
 *
 * 每一步都标「本机能不能跑」，能跑的给直达入口。
 * 第 2 步原来标「需导入数据」，是因为本机没有成分-靶点关系；
 * 现在 TCMSP 的药材-成分-靶点库已入库（499 味 / 13k 成分 / 8.4 万条成分-靶点），
 * 这一格改成可跑，入口给到靶点计算与方剂药理解析两条路。
 */
const NP_STEPS = [
  { n: 1, cn: '入血成分筛选', desc: '多参数门控，筛掉分子量过大或极性过强的成分',
    state: 'local', href: '#/absorbed', label: '去筛选' },
  { n: 2, cn: '成分-靶点预测', desc: 'SMILES 走 ChEMBL/OT 查表；复方药味走 TCMSP 成分-靶点库（499 味 / 8.4 万条），在「方剂检索与挖掘 → 药理解析」',
    state: 'local', href: '#/target-calc', label: '去预测' },
  { n: 3, cn: 'PPI 与核心靶点', desc: 'STRING 互作查询、degree 排序与网络出图',
    state: 'local', href: '#/ppi', label: '去建网' },
  { n: 4, cn: 'GO / KEGG 富集', desc: '靶点集的通路富集，超几何 + BH 校正',
    state: 'local', href: '#/enrich', label: '去富集' },
  { n: 5, cn: '分子对接验证', desc: '核心成分对核心靶点，AutoDock Vina 本地执行',
    state: 'local', href: '#/docking', label: '去对接' },
];

/* 影像组学这条链路：从原始 CT 到「影像特征代表什么生物学过程」。
 * 与网络药理那条一样，每一步都标清本机能不能跑，能跑的直接给入口。 */
const RAD_STEPS = [
  { cn: '自监督预训练（可选）', desc: '无标注图块先训编码器，样本量小时比从头训稳；已有预训练权重可跳过',
    state: 'local', href: '#/gap/g1', label: '去预训练' },
  { cn: '影像预处理与特征提取', desc: 'DICOM → 重采样 / ROI / 组学特征，批量跑保留子目录',
    state: 'local', href: '#/market?sec=batch', label: '去处理' },
  { n: 2, cn: '影像-机制关联', desc: '影像特征 × 基因表达（FDR）+ 机制轴评分',
    state: 'local', href: '#/rad-mech', label: '去关联' },
  { n: 3, cn: '通路与免疫解读', desc: '关联基因做 GO/KEGG 富集，把「一堆基因」变成「几条通路」',
    state: 'local', href: '#/enrich', label: '去富集' },
  { n: 4, cn: '多组学交叉验证', desc: 'SNF/NMF 分型或融合预测，看机制是否在另一组学里复现',
    state: 'local', href: '#/omics', label: '去验证' },
  { n: 5, cn: '出图与投稿', desc: '影像-机制热图、生存曲线、示意图与期刊规格导出',
    state: 'local', href: '#/figures', label: '去作图' },
];

/* 链路渲染：所有研究链路共用同一套卡片，避免每条链路各写一遍标签映射。 */
const CHAIN_TAG = { local: ['本机可跑', '#2E7D32'], data: ['需导入数据', '#B4882F'],
  ext: ['外部服务', '#64748b'], plan: ['设计 / 监测', '#5A6478'] };

/* 「投稿前图表体检」是每条链路的最后一公里，统一追加，不单独做成一个研究模式。 */
const FINAL_STEP = {
  cn: '投稿前图表体检',
  desc: '栏宽、字号缩水与配色可辨性；dpi 与命名走交付线的素材体检',
  state: 'local', href: '#/figspec', label: '去体检',
};

function withFinal(steps) {
  return steps.some((s) => s.href === '#/figspec') ? steps : steps.concat([FINAL_STEP]);
}

function renderChain(steps, headSub) {
  return '<div class="np-chain">'
    + '<div class="np-h">研究链路 <span>' + esc(headSub) + '</span></div>'
    + steps.map((s, i) => {
      const [tl, tc] = CHAIN_TAG[s.state] || CHAIN_TAG.ext;
      return '<div class="np-step np-' + s.state + '">'
        + '<span class="np-n">' + (i + 1) + '</span>'
        + '<div class="np-t"><b>' + esc(s.cn) + '</b><small>' + esc(s.desc) + '</small></div>'
        + '<span class="np-tag" style="color:' + tc + '">' + tl + '</span>'
        + (s.href
          ? '<a class="np-go" href="' + esc(s.href) + '"'
            + (/^http/.test(s.href) ? ' target="_blank" rel="noopener noreferrer"' : '')
            + '>' + esc(s.label) + '</a>'
          : '<span class="np-go dis">' + esc(s.label) + '</span>')
        + '</div>';
    }).join('') + '</div>';
}

/* 靶点发现：四条证据链，最后落到可药性与虚拟敲除 —— 这两件事平台能算，别停在「查到关联」。 */
const TARGET_STEPS = [
  { cn: '疾病-靶点证据', desc: '查已有的靶点-疾病关联，按遗传 / 表达 / 通路分层',
    state: 'local', href: '#/disease-target', label: '去查' },
  { cn: '药物→靶点作用模式', desc: '看现有药物怎么作用这个靶点（激动 / 拮抗 / 别构），有没有可借用的骨架',
    state: 'local', href: '#/drug-target', label: '去查' },
  { cn: '靶点可药性', desc: '序列与结构属性、可成药口袋、已知配体与选择性',
    state: 'local', href: '#/target-calc', label: '去算' },
  { cn: '虚拟敲除', desc: '在机制模型里敲掉该靶点，看下游表达与通路怎么变',
    state: 'local', href: '#/virtual-ko', label: '去扰动' },
  { cn: '通路富集', desc: '靶点集做 GO / KEGG，超几何检验 + BH 校正',
    state: 'local', href: '#/enrich', label: '去富集' },
  { cn: '出图与写作', desc: '火山图、气泡图、示意图与期刊规格导出',
    state: 'local', href: '#/figures', label: '去作图' },
];

/* 复方优化：配伍 → 入血 → 体内暴露。PBPK 这一步最容易被跳过，但剂量与给药间隔全靠它。 */
const FORMULA_STEPS = [
  { cn: '方剂药理与配伍', desc: '君臣佐使、药味-成分-靶点关系与配伍变化',
    state: 'local', href: '#/formula', label: '去解析' },
  { cn: '入血成分筛选', desc: 'OB / DL / Caco-2 多参数门控，记录被剔除的成分与原因',
    state: 'local', href: '#/absorbed', label: '去筛选' },
  { cn: '体内暴露 PBPK', desc: '从体外参数推到血药浓度曲线与给药间隔',
    state: 'local', href: '#/pbpk', label: '去建模' },
  { cn: '关键成分-靶点复核', desc: '对接之后用结合自由能分解看主导作用力',
    state: 'local', href: '#/md-bind', label: '去复核' },
  { cn: '出图与写作', desc: '成分-靶点-通路图与剂量曲线',
    state: 'local', href: '#/figures', label: '去作图' },
];

/* 因果与 MR：两条路的前提不同，不能混着写。观察性靠可交换性假设，MR 靠三个工具变量假设。 */
const CAUSAL_STEPS = [
  { cn: '写成目标试验', desc: '人群 / 策略 / 时间零点 / 结局 / estimand；画 DAG 分清混杂、中介与碰撞',
    state: 'local', href: '#/causal', label: '去设计' },
  { cn: '观察性估计', desc: '未调整 / 回归 / IPW / AIPW / PSM 并排，附平衡诊断与 E-value',
    state: 'local', href: '#/causal', label: '去估计' },
  { cn: '遗传工具变量', desc: '暴露与结局 GWAS、LD clump、F>10（R 侧做，平台只读结果）',
    state: 'ext', href: '#/mr', label: '去融合' },
  { cn: 'MR 主分析与敏感性', desc: 'IVW + Egger / 中位数 / 众数，Q、离群点、留一、Steiger 方向',
    state: 'local', href: '#/mr', label: '去检验' },
  { cn: '按清单报告', desc: 'STROBE / STROBE-MR 逐条核对，森林图与 Love plot 一并给',
    state: 'local', href: '#/figures', label: '去成图' },
];

/* 模型上线评估：判别、校准、公平、前瞻验证四道关；图省事只报 AUC 是最常见的返修原因。 */
const EVAL_STEPS = [
  { cn: '校准与不确定', desc: 'ECE / Brier / 可靠性曲线；多次采样的自一致性、共形预测集与覆盖率',
    state: 'local', href: '#/uncertainty', label: '去评估' },
  { cn: '亚组公平性', desc: 'TPR / FPR / PPV / 阳性率四口径差距 + bootstrap 区间与小组预警',
    state: 'local', href: '#/fairness', label: '去审计' },
  { cn: '图表与投稿合规', desc: '栏宽与字号缩水、配色色盲可辨性，避免因格式被退改',
    state: 'local', href: '#/figspec', label: '去体检' },
  { cn: '前瞻验证与转人工规则', desc: '样本量与序贯边界先算清；冲突 K、预测集大小、红旗症状三条触发规则',
    state: 'local', href: '#/gap/g13', label: '去设计' },
];

/* 研究框架：从一句想法到能立项的框架。样本量与「落成方案目录」是最常被追问的两格，
 * 所以它们各有一步，而不是笼统写「设计研究」。 */
const FRAME_STEPS = [
  { cn: '写成 PICO 与可证伪假设', desc: '人群 / 暴露或干预 / 对照 / 结局，外加时间窗；假设要能被当前数据推翻',
    state: 'plan', label: '先写清' },
  { cn: '样本量与把握度', desc: '按效应量算每组例数，或反算「手上有多少例能做到多大把握」',
    state: 'local', href: '#/sample-size', label: '去算' },
  { cn: '落成方案目录', desc: '选一套方案模板，生成方案说明.md：阶段、参数口径、交付物',
    state: 'local', href: '#/projects', label: '去建方案' },
  { cn: '统计与图表计划', desc: '主要分析、敏感性分析、要出的图表逐条列清（写进标书的技术路线）',
    state: 'local', href: '#/stats', label: '去排计划' },
  { cn: '写作与配图', desc: '按 IMRaD 起草，图按栏宽与字号出，避免返修',
    state: 'local', href: '#/figures', label: '去成稿' },
];

/* 机制分析：从「查到关联」走到「说得清是哪条通路、哪个结合位点」。
 * 顺序是按证据强度排的：通路一致性 → 组学复现 → 结构层面。 */
const MECH_STEPS = [
  { cn: '靶点与通路证据', desc: '疾病-靶点关联按遗传 / 表达 / 通路分层，先看证据等级',
    state: 'local', href: '#/disease-target', label: '去查' },
  { cn: '通路富集', desc: '靶点集做 GO / KEGG，超几何 + BH 校正，把「一堆基因」压成「几条通路」',
    state: 'local', href: '#/enrich', label: '去富集' },
  { cn: '组学层面复现', desc: '同一机制是否在另一层组学里也成立：分型或融合预测交叉验证',
    state: 'local', href: '#/omics', label: '去验证' },
  { cn: '结构层面验证', desc: '关键成分/配体对核心靶点做对接，看结合模式是否讲得通',
    state: 'local', href: '#/docking', label: '去对接' },
  { cn: '结合自由能复核', desc: '对接之后用 MM-PBSA 分解看主导作用力（氢键 / 疏水 / 静电）',
    state: 'local', href: '#/md-bind', label: '去复核' },
  { cn: '出图与写作', desc: '通路气泡图、对接构象图、机制示意图',
    state: 'local', href: '#/figures', label: '去作图' },
];

/* 新适应症发现：药物出发的老药新用，顺序与「靶点发现」正好相反 ——
 * 先问「这药作用在哪些靶点」，再问「目标疾病有哪些靶点」，交集才是候选。 */
const INDICATION_STEPS = [
  { cn: '药物 → 靶点全景', desc: '现有药物作用于哪些靶点（激动 / 拮抗 / 别构），有没有已知的脱靶效应',
    state: 'local', href: '#/drug-target', label: '去查' },
  { cn: '疾病 → 靶点映射', desc: '目标疾病的候选靶点，按证据强度分层',
    state: 'local', href: '#/disease-target', label: '去映射' },
  { cn: '交集与可药性', desc: '两边取交集，再看这些靶点是否可成药、有无选择性风险',
    state: 'local', href: '#/target-calc', label: '去算' },
  { cn: '通路一致性', desc: '交集靶点是否落在同一批通路上 —— 这决定机制故事讲不讲得通',
    state: 'local', href: '#/enrich', label: '去富集' },
  { cn: '安全性与暴露', desc: 'ADME/t 六项门控先过一遍；剂量与给药间隔用 PBPK 推',
    state: 'local', href: '#/admet', label: '去过 ADME' },
  { cn: '证据分级与验证路径', desc: '把「已有临床证据 / 临床前 / 纯预测」分开写，给出最小可行验证（回顾队列或小样本试验）',
    state: 'plan', label: '写验证路径' },
];

const CHAINS = {
  frame: () => renderChain(withFinal(FRAME_STEPS),
    '从一句想法到能立项的框架；样本量与方案目录各占一步，别停在「设计一个研究」'),
  mechanism: () => renderChain(withFinal(MECH_STEPS),
    '按证据强度排序：通路一致 → 组学复现 → 结构层面，最后才谈「机制成立」'),
  indication: () => renderChain(withFinal(INDICATION_STEPS),
    '从药物出发的老药新用：先问药作用在哪，再问病有哪些靶点，交集才是候选'),
  np: () => renderChain(withFinal(NP_STEPS),
    '五步均在本机执行；第 2 步支持成分 SMILES 与药味组成两条路'),
  rad: () => renderChain(withFinal(RAD_STEPS),
    '从原始 CT 到「这个影像特征代表哪条通路」，最后一步过图表体检'),
  target: () => renderChain(withFinal(TARGET_STEPS),
    '从疾病-靶点证据到可药性与虚拟敲除，整条链都在本机；对接与结合自由能复核放在复方链路里'),
  formula: () => renderChain(withFinal(FORMULA_STEPS),
    '配伍 → 入血 → 体内暴露；PBPK 这一步决定剂量怎么写'),
  causal: () => renderChain(withFinal(CAUSAL_STEPS),
    '观察性数据与遗传工具变量两条路，各自的前提不同，敏感性都要做'),
  eval: () => renderChain(EVAL_STEPS,
    '上线前四道关：校准、公平、合规、前瞻验证；只报 AUC 不足以支持上线'),
};

/* ==================== 数据 → 方案推荐 ====================
 *
 * 用户传上来的不是「一段文字」，是「一批能不能出文章的数据」。所以表格类附件
 * 先走一次确定性画像（/api/workbench/upload → /api/advisor/recommend），把
 * 「这批数据能做什么研究」摊开给用户挑，而不是让他凭空描述。
 *
 * 推荐只是建议，选中与否由用户决定；选中后链路会带进对话，后续每一步都能对上号。
 */
const KIND_TAG = {
  task: ['分析任务', '#2E7D32'],
  sol: ['方案', '#2F6FEB'],
  course: ['课程', '#64748b'],
  package: ['工具包', '#7c3aed'],
};
const KIND_DESC = {
  task: '按数据画像预填参数，可直接跑',
  sol: '平台内置的这条分析路线',
  course: '配套课程，先看再做',
  package: '依赖的算法包',
};

function wbRecSteps(rec) {
  return (rec.steps || []).map((s, i) => ({
    cn: s.label,
    desc: KIND_DESC[s.kind] || '',
    state: s.kind === 'task' ? 'local' : 'ext',
    href: '',
    label: (KIND_TAG[s.kind] || ['步骤'])[0],
    order: s.order || i + 1,
  }));
}

/* ==================== 自定义工作流 ====================
 *
 * 推荐的路线是「起点」，不是「标准答案」。每个科室的随访口径、变量命名、
 * 能出什么图都不一样，所以链路必须可改：删掉用不上的步骤、调顺序、换成
 * 自己常做的分析，存下来下次直接用。
 *
 * 存在 localStorage（`kunai.flows.custom`），换机器用「导出」带走。
 * 不写后端是有意的：工作流是个人习惯，不值得为它加一张表。
 */
const WF_KEY = 'kunai.flows.custom';
let WF_DRAFT = null;   // {type, label, steps:[{label, kind, desc}]}

function wfAll() {
  try {
    const raw = JSON.parse(localStorage.getItem(WF_KEY) || '[]');
    return Array.isArray(raw) ? raw : [];
  } catch (e) { return []; }
}

function wfPersist(list) {
  try {
    localStorage.setItem(WF_KEY, JSON.stringify(list));
    return true;
  } catch (e) {
    toast('浏览器存储已满，导出后清理一下再存', true);
    return false;
  }
}

function wfDraftFor(rec) {
  if (WF_DRAFT && WF_DRAFT.type === rec.type) return WF_DRAFT;
  const saved = wfAll().find((f) => f.type === rec.type);
  const src = (saved && saved.steps && saved.steps.length) ? saved.steps : (rec.steps || []);
  WF_DRAFT = {
    type: rec.type,
    label: rec.label || rec.type,
    steps: src.map((s) => ({
      label: s.label,
      kind: s.kind || 'task',
      desc: KIND_DESC[s.kind] || '',
    })),
  };
  return WF_DRAFT;
}

function wfChainHtml(rec) {
  const d = wfDraftFor(rec);
  const rows = d.steps.map((s, i) => {
    const tag = KIND_TAG[s.kind] || ['步骤', '#64748b'];
    return '<div class="np-step np-' + (s.kind === 'task' ? 'local' : 'ext') + '">'
      + '<span class="np-n">' + (i + 1) + '</span>'
      + '<div class="np-t"><b>' + esc(s.label) + '</b><small>' + esc(s.desc || '') + '</small></div>'
      + '<span class="np-tag" style="color:' + tag[1] + '">' + tag[0] + '</span>'
      + '<span class="wf-acts">'
      + '<button data-wfup="' + i + '" title="上移"' + (i === 0 ? ' disabled' : '') + '>↑</button>'
      + '<button data-wfdown="' + i + '" title="下移"'
      + (i === d.steps.length - 1 ? ' disabled' : '') + '>↓</button>'
      + '<button data-wfedit="' + i + '" title="改名称与说明">✎</button>'
      + '<button data-wfdel="' + i + '" title="删除这一步">×</button>'
      + '</span></div>';
  }).join('');

  const saved = wfAll().find((f) => f.type === rec.type);
  return '<div class="np-chain" id="wf-chain">'
    + '<div class="np-h">研究链路 <span>' + esc(d.label) + ' · ' + d.steps.length + ' 步'
    + (saved ? '（已套用「' + esc(saved.name) + '」）' : '（可增删改，改完保存）') + '</span></div>'
    + rows
    + '<div class="wg-actions">'
    + '<button class="btn sm ghost" id="wf-add">＋ 添加步骤</button>'
    + '<button class="btn sm" id="wf-save">保存为我的工作流</button>'
    + (saved ? '<button class="btn sm ghost" id="wf-reset">恢复推荐默认</button>' : '')
    + '</div></div>';
}

function wfBindChain(rec) {
  const d = WF_DRAFT;
  if (!d) return;
  const repaint = () => wbRenderRec();

  $$('#wf-chain [data-wfup]').forEach((b) => {
    b.onclick = () => {
      const i = parseInt(b.dataset.wfup, 10);
      if (i <= 0) return;
      const t = d.steps[i - 1]; d.steps[i - 1] = d.steps[i]; d.steps[i] = t;
      repaint();
    };
  });
  $$('#wf-chain [data-wfdown]').forEach((b) => {
    b.onclick = () => {
      const i = parseInt(b.dataset.wfdown, 10);
      if (i >= d.steps.length - 1) return;
      const t = d.steps[i + 1]; d.steps[i + 1] = d.steps[i]; d.steps[i] = t;
      repaint();
    };
  });
  $$('#wf-chain [data-wfdel]').forEach((b) => {
    b.onclick = () => {
      const i = parseInt(b.dataset.wfdel, 10);
      if (d.steps.length <= 1) { toast('至少要留一步', true); return; }
      d.steps.splice(i, 1);
      repaint();
    };
  });
  $$('#wf-chain [data-wfedit]').forEach((b) => {
    b.onclick = () => {
      const i = parseInt(b.dataset.wfedit, 10);
      const cur = d.steps[i];
      const label = prompt('这一步叫什么？（例如：Cox 多因素 + 列线图）', cur.label);
      if (label === null) return;
      const desc = prompt('补充说明（可留空）', cur.desc || '');
      if (desc === null) return;
      d.steps[i] = { label: label.trim() || cur.label, kind: cur.kind, desc: desc.trim() };
      repaint();
    };
  });

  const add = $('#wf-add');
  if (add) add.onclick = () => {
    const label = prompt('要加什么步骤？（例如：亚组分析、敏感性分析、投稿图表体检）');
    if (!label) return;
    d.steps.push({ label: label.trim(), kind: 'task', desc: '自定义步骤' });
    repaint();
  };

  const save = $('#wf-save');
  if (save) save.onclick = () => wfSaveDraft(rec);

  const reset = $('#wf-reset');
  if (reset) reset.onclick = () => {
    wfPersist(wfAll().filter((f) => f.type !== d.type));
    WF_DRAFT = null;
    toast('已恢复推荐默认');
    wbRenderRec();
  };
}

function wfSaveDraft(rec) {
  if (!WF_DRAFT) return;
  const name = prompt('给这套工作流起个名字（下次在「我的工作流」里直接点）',
    WF_DRAFT.label + ' · 我的版本');
  if (!name) return;
  const list = wfAll().filter((f) => f.type !== WF_DRAFT.type);
  list.push({
    id: 'wf_' + Date.now().toString(36),
    name: name.trim(),
    type: WF_DRAFT.type,
    steps: WF_DRAFT.steps,
    saved_at: new Date().toISOString(),
  });
  if (wfPersist(list)) {
    toast('已保存：' + name.trim());
    wfRenderList();
    wbRenderRec();
  }
}

/* 我的工作流：点一下把步骤带进输入框，与「用这个方案继续」同一条路 */
function wfRenderList() {
  const box = $('#wb-trail');
  if (!box) return;
  const list = wfAll();
  if (!list.length) { box.innerHTML = ''; return; }

  box.innerHTML = '<div class="wg-rec">'
    + '<div class="wg-rec-h"><b>我的工作流</b><span>' + list.length + ' 个 · 存在本机</span></div>'
    + '<div class="wg-cards">' + list.map((f) =>
      '<button class="wg-card" data-flow="' + esc(f.id) + '">'
      + '<b>' + esc(f.name) + '</b>'
      + '<small>' + esc((f.steps || []).slice(0, 3).map((s) => s.label).join(' → '))
      + ((f.steps || []).length > 3 ? ' …' : '') + '</small>'
      + '<div class="wg-meta"><i>' + (f.steps || []).length + ' 步</i>'
      + '<i>' + esc(String(f.saved_at || '').slice(0, 10)) + '</i></div></button>').join('')
    + '</div>'
    + '<div class="wg-actions">'
    + '<button class="btn sm ghost" id="wf-export">导出全部</button>'
    + '<button class="btn sm ghost" id="wf-import">导入</button>'
    + '</div></div>';

  $$('#wb-trail [data-flow]').forEach((b) => {
    b.onclick = () => {
      const f = wfAll().find((x) => x.id === b.dataset.flow);
      if (f) wfUseRec({ type: f.type, label: f.name, steps: f.steps });
    };
  });
  const ex = $('#wf-export');
  if (ex) ex.onclick = async () => {
    const text = JSON.stringify(wfAll(), null, 2);
    try {
      await navigator.clipboard.writeText(text);
      toast('已复制到剪贴板，粘到文件里即可备份');
    } catch (e) {
      prompt('复制下面这段保存好：', text);
    }
  };
  const im = $('#wf-import');
  if (im) im.onclick = () => {
    const text = prompt('粘贴之前导出的 JSON：');
    if (!text) return;
    try {
      const arr = JSON.parse(text);
      if (!Array.isArray(arr)) throw new Error('格式不对');
      const merged = wfAll().filter((f) => !arr.some((x) => x.type === f.type)).concat(arr);
      if (wfPersist(merged)) { toast('已导入 ' + arr.length + ' 个'); wfRenderList(); }
    } catch (e) {
      toast('导入失败：' + e.message, true);
    }
  };
}

function wbRenderRec(recOverride) {
  const box = $('#wb-rec');
  // 传入 override 时同时接管内部状态，才能让「点卡片再重画」走同一条路
  if (recOverride) WB.lastRec = recOverride;
  const rec = WB.lastRec;
  if (!box || !rec) return;

  const p = rec.profile || {};
  const meta = [
    (p.rows || 0) + ' 行',
    (p.n_cols || 0) + ' 列',
    (p.n_numeric || 0) + ' 个数值列',
  ];
  if (p.has_duration && p.has_event) meta.push('含随访时间与结局');
  else if (p.has_duration) meta.push('有时间列但没找到结局列');
  if (p.n_missing_cols) meta.push(p.n_missing_cols + ' 列有缺失');
  if (p.tiny_sample) meta.push('样本量偏小');
  else if (p.small_sample) meta.push('样本量 <100');

  let html = '<div class="wg-rec">'
    + '<div class="wg-rec-h"><b>这批数据能做什么</b><span>' + esc(meta.join(' · ')) + '</span></div>';

  if (!rec.recs.length) {
    html += '<div class="wg-gaps">没有达到可执行阈值的方案。通常是缺「结局列」或「分组列」——'
      + '在聊天里说明哪一列是结局，我再按你的口径重算一次</div>';
  } else {
    html += '<div class="wg-cards">' + rec.recs.map((r, i) => {
      const on = WB.pickedRec === r.type ? ' on' : '';
      const score = Math.round((r.confidence || 0) * 100);
      return '<button class="wg-card' + on + '" data-rec="' + esc(r.type) + '">'
        + '<b>' + esc(r.label || r.type) + '</b>'
        + '<small>' + esc((r.reasons || []).join('；') || '按数据画像匹配') + '</small>'
        + '<div class="wg-meta"><i class="hot">匹配 ' + score + '%</i>'
        + '<i>' + (r.steps || []).length + ' 步</i>'
        + (r.gaps && r.gaps.length ? '<i>' + r.gaps.length + ' 处缺口</i>' : '')
        + '</div></button>';
    }).join('') + '</div>';
  }

  // 选中后展开完整链路：这一步就是「调用了哪些任务 / 方案 / 工具」
  const picked = rec.recs.concat(rec.refs || []).find((r) => r.type === WB.pickedRec);
  if (picked) {
    html += '<div style="margin-top:14px">' + wfChainHtml(picked) + '</div>';
    if (picked.gaps && picked.gaps.length) {
      html += '<div class="wg-gaps">还缺：' + esc(picked.gaps.map(
        (g) => (g.label || g.code || String(g))).join('；')) + '</div>';
    }
    html += '<div class="wg-actions">'
      + '<button class="btn sm" id="wb-use">用这个方案继续</button>'
      + '<a class="btn sm ghost" href="#/stats">去临床统计自己挑方法</a>'
      + '</div>'
      + '<div class="wg-note">改过的链路点「保存为我的工作流」后会出现在首页，下次一键带出</div>';
  } else if (rec.recs.length) {
    html += '<div class="wg-note">点一张卡片，看这条路线具体会跑哪些分析、用到哪些工具</div>';
  }

  html += '</div>';
  box.innerHTML = html;

  box.querySelectorAll('[data-rec]').forEach((b) => {
    b.onclick = () => {
      WB.pickedRec = (WB.pickedRec === b.dataset.rec) ? '' : b.dataset.rec;
      wbRenderRec();
    };
  });
  const use = $('#wb-use');
  if (use) use.onclick = () => wbUseRec(picked);
  if (picked) wfBindChain(picked);
}

/* 把选中的方案写进输入框。不直接替用户发送：他可能还想补一句临床背景。 */
function wbUseRec(rec) {
  const ta = $('#wb-ta');
  if (!ta || !rec) return;
  const p = (WB.lastRec && WB.lastRec.profile) || {};
  const steps = (rec.steps || []).map((s, i) => (i + 1) + ') ' + s.label).join('；');
  const head = '我选择「' + (rec.label || rec.type) + '」这条路线。'
    + '数据概况：' + (p.rows || '?') + ' 行、' + (p.n_cols || '?') + ' 列'
    + (p.has_duration && p.has_event ? '，含随访时间与结局列' : '') + '。';
  ta.value = head + '请按这条链路逐步推进，每步说明输入、关键参数与判定标准，'
    + '并在每步之后告诉我这一步能出哪张图：' + steps;
  WB.mode = '';
  const inp = $('#wb-count');
  if (inp) inp.textContent = ta.value.length + ' / 2000';
  const go = $('#wb-go');
  if (go) go.disabled = false;
  ta.focus();
  // 防御式：部分精简运行时（老 WebView、无头环境）没有 scrollIntoView，
  // 不能因为它缺失就把已经写好的输入内容丢掉。
  if (typeof ta.scrollIntoView === 'function') {
    ta.scrollIntoView({ block: 'center', behavior: 'smooth' });
  }
}

/* 数据合规结果：上传时后端已按规则处理，这里逐条交代做了什么。
 *
 * 为什么必须在界面上说：一列被删掉却不告诉用户，下次分析时他会以为数据丢了。
 * 反过来，说了但不说清"为什么删"，他会以为平台在乱删。
 */
function wbRenderGuard(fileId) {
  const box = $('#wb-guard');
  if (!box) return;
  const g = WB.guard;
  if (!g || !g.ok) { box.innerHTML = ''; return; }

  /* 留存提示：上传那一刻就该知道「这份数据什么时候没、以什么方式没」。
   * 后端按残留等级给出结论（含未处理准标识的不进回收站），前端只负责显示，
   * 不自己推断——两处各推一套，迟早不一致。 */
  const rt = WB.retention || null;
  const rtLine = rt
    ? '<div class="gv-note">' + esc(rt.note || '')
      .replace(/\*\*(.+?)\*\*/g, '<b>$1</b>')
      + '　<span class="hint">想长期保留：在「存储清理」页的排除规则里登记路径。</span></div>'
    : '';

  if (g.level === 'clean') {
    // 「没检出」也要说一声：否则用户无从确认扫描跑过，也找不到处理记录入口
    box.innerHTML = '<div class="gv-card gv-ok gv-mini">'
      + '<div class="gv-h"><b>未检出直接标识</b><span>'
      + (g.stats ? g.stats.n_rows + ' 行 · ' + g.stats.n_cols + ' 列' : '') + '</span></div>'
      + rtLine
      + '<div class="gv-actions"><button class="btn sm ghost" id="gv-audit">处理记录</button></div>'
      + '</div>';
    const b0 = $('#gv-audit');
    if (b0) b0.onclick = () => wbShowAudit(fileId);
    return;
  }
  const tone = g.level === 'block' ? 'err' : (g.level === 'warn' ? 'warn' : 'ok');
  const applied = (g.applied || []).map((a) => '<li><b>' + esc(a.column) + '</b>：'
    + esc(a.what) + '</li>').join('');
  const pending = (g.findings || []).filter((f) => f.severity === 'warn'
    || f.severity === 'info').map((f) => '<li><span class="gv-tag ' + esc(f.severity)
    + '">' + esc(f.severity_label) + '</span><b>' + esc(f.column) + '</b>（'
    + esc(f.label) + '）：' + esc(f.why) + (f.fix_hint ? '<div class="gv-fix">建议：'
    + esc(f.fix_hint) + '</div>' : '') + '</li>').join('');

  box.innerHTML = '<div class="gv-card gv-' + tone + '">'
    + '<div class="gv-h"><b>' + esc(g.level_label) + '</b>'
    + '<span>' + (g.stats ? g.stats.block + ' 项必处理 / ' + g.stats.warn + ' 项需注意 / '
      + g.stats.n_rows + ' 行' : '') + '</span></div>'
    + (applied ? '<div class="gv-sub">已自动处理（文件已是处理后的版本）</div>'
      + '<ul class="gv-list">' + applied + '</ul>' : '')
    + (pending ? '<div class="gv-sub">仍需你确认</div><ul class="gv-list">' + pending + '</ul>' : '')
    + '<div class="gv-actions"><button class="btn sm ghost" id="gv-deid">'
    + '生成去标识副本（含精确日期 / 自由文本清洗）</button>'
    + '<button class="btn sm ghost" id="gv-audit">处理记录</button></div>'
    + '<div id="gv-audit-box"></div>'
    + rtLine
    + '<div class="gv-note">' + esc(g.note || '') + '</div>'
    + '</div>';

  const btn = $('#gv-deid');
  if (btn) btn.onclick = () => wbDeidentify(fileId);
  const ab = $('#gv-audit');
  if (ab) ab.onclick = () => wbShowAudit(fileId, '#gv-audit-box');
}

/* 处理记录：把「这份数据被处理过什么」摊开，并允许导出成补充材料。
 *
 * 这一块是为了回答一个具体问题：投稿时写 Methods 的「数据处理」段，
 * 或者审稿人问「你怎么保证没有个人信息进入分析」——需要有据可查，
 * 而不是凭记忆说"脱敏过了"。 */
async function wbShowAudit(fileId, target) {
  const sel = target || '#gv-audit-box';
  let box = $(sel);
  if (!box) {
    // clean 状态下没有内嵌容器，就地补一个
    const host = $('#wb-guard');
    if (!host) return;
    const div = document.createElement('div');
    div.id = 'gv-audit-box';
    host.appendChild(div);
    box = $('#gv-audit-box');
  }
  box.innerHTML = '<div class="hint">正在读取处理记录…</div>';
  try {
    const r = await fetch('/api/workbench/audit?file_id=' + encodeURIComponent(fileId));
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || '读取失败');
    if (!d.count) { box.innerHTML = '<div class="hint">该文件还没有审计记录。</div>'; return; }
    box.innerHTML = '<div class="au-wrap">'
      + '<div class="au-h"><b>' + d.count + ' 条处理记录</b>'
      + '<button class="btn sm ghost" id="gv-audit-dl">下载（可放进补充材料）</button></div>'
      + '<ol class="au-list">' + d.events.map((e) => '<li>'
        + '<div class="au-t">' + esc(e.ts || '') + '</div>'
        + '<div class="au-b"><b>' + esc(e.event_label || e.event) + '</b>'
        + esc(e.summary || '') + '</div></li>').join('') + '</ol>'
      + '</div>';
    const dl = $('#gv-audit-dl');
    if (dl) dl.onclick = () => wbDownloadAudit(fileId);
  } catch (e) {
    box.innerHTML = '<div class="hint">读取失败：' + esc(e.message) + '</div>';
  }
}

async function wbDownloadAudit(fileId) {
  try {
    const r = await fetch('/api/workbench/audit/export?file_id=' + encodeURIComponent(fileId));
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || '导出失败');
    wbDownload(d.markdown, d.filename || '数据处理记录.md');
  } catch (e) { toast('导出失败：' + e.message, true); }
}

async function wbDeidentify(fileId) {
  const btn = $('#gv-deid');
  if (btn) { btn.disabled = true; btn.textContent = '正在生成…'; }
  try {
    const r = await fetch('/api/workbench/deidentify', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ file_id: fileId, include_warn: true }),
    });
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || '生成失败');
    toast('已生成去标识副本（' + (d.applied || []).length + ' 项处理）');
    const box = $('#wb-guard');
    if (box) {
      box.innerHTML = '<div class="gv-card gv-ok"><div class="gv-h"><b>已生成去标识副本</b>'
        + '<span>新 file_id：' + esc(d.file_id) + '</span></div>'
        + '<ul class="gv-list">' + (d.applied || []).map((a) => '<li><b>' + esc(a.column)
          + '</b>：' + esc(a.what) + '</li>').join('') + '</ul>'
        + '<div class="gv-note">' + esc(d.note) + '</div></div>';
    }
  } catch (e) {
    toast('生成失败：' + e.message, true);
    if (btn) { btn.disabled = false; btn.textContent = '生成去标识副本（含精确日期 / 自由文本清洗）'; }
  }
}

async function wbRecommendFromFile(file) {
  const box = $('#wb-rec');
  if (box) {
    box.innerHTML = '<div class="wg-rec"><div class="wg-rec-h"><b>正在读数据画像…</b>'
      + '<span>' + esc(file.name) + '</span></div></div>';
  }
  try {
    const fd = new FormData();
    fd.append('file', file);
    const upRes = await fetch('/api/workbench/upload', { method: 'POST', body: fd });
    const up = await upRes.json();
    if (!upRes.ok || !up.file_id) throw new Error(up.detail || '上传失败');

    /* 数据合规：上传时后端已经**执行**过脱敏（删列 / 哈希），这里只负责说清楚。
     * 不告诉用户"哪一列没了"，他下次分析时会以为平台坏了。 */
    WB.guard = up.guard || null;
    WB.retention = up.retention || null;      // 留存策略：到期进回收站还是直接销毁
    wbRenderGuard(up.file_id);

    const rRes = await fetch('/api/advisor/recommend', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ file_id: up.file_id }),
    });
    const data = await rRes.json();
    if (!rRes.ok) throw new Error(data.detail || '推荐失败');

    WB.lastRec = {
      fileId: up.file_id,
      profile: data.profile || {},
      recs: data.recommendations || [],
      refs: data.references || [],
      gaps: data.gaps || [],
    };
    WB.pickedRec = '';
    wbRenderRec();

    /* 论文路线：与上面并行的第二条链路。分析路线回答「能跑什么」，
     * 论文路线回答「能出什么文章、要哪些图」——用户的目标是后者。 */
    try {
      const pRes = await fetch('/api/workbench/paper-plan', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ file_id: up.file_id }),
      });
      const pData = await pRes.json();
      if (pRes.ok) {
        WB.paper = {
          fileId: up.file_id,
          dataName: file.name,          // 原始文件名不入库，方案包要显示时由前端带回
          plans: pData.plans || [],
          summary: pData.summary || {},
        };
        WB.pickedPaper = (WB.paper.plans[0] || {}).id || '';
        WB.trace = null;
        wbRenderPaper();
        if (WB.pickedPaper) wbLoadTrace();
      }
    } catch (e) { /* 论文路线失败不影响分析推荐 */ }

    const n = WB.lastRec.recs.length;
    const pn = (WB.paper && WB.paper.plans) ? WB.paper.plans.length : 0;
    toast('已按数据给出 ' + n + ' 条分析路线' + (pn ? '、' + pn + ' 条论文路线' : ''));
  } catch (e) {
    if (box) {
      box.innerHTML = '<div class="wg-rec"><div class="wg-gaps">数据画像失败：'
        + esc(e.message) + '（CSV / Excel 才能做推荐，其他格式按文本读）</div></div>';
    }
  }
}

/* ---------- 论文路线：从「能跑什么分析」升级到「能出什么文章」 ----------
 *
 * advisor 给的是分析路线（Cox / logistic…）。用户的目标是发论文，所以这里再给一层：
 * 这批数据最可能出哪类文章、需要哪几张图、按什么规范写、还缺什么。
 * 选中后展开「思维链路」，把调用的分析、图表模板、技能逐条摊开——用户能据此发现
 * 「我没有外部验证队列」这种致命缺口，比推荐本身更有价值。
 */
function wbRenderPaper() {
  const box = $('#wb-paper');
  if (!box) return;
  const P = WB.paper;
  if (!P) { box.innerHTML = ''; return; }
  const s = P.summary || {};

  if (!P.plans.length) {
    box.innerHTML = '<div class="wg-rec"><div class="wg-rec-h"><b>论文路线</b>'
      + '<span>这批数据还不能直接出文章</span></div>'
      + '<div class="wg-gaps">' + esc(s.note || '没找到匹配的论文路线') + '</div></div>';
    return;
  }

  const cards = P.plans.map((p) => {
    const on = WB.pickedPaper === p.id ? ' on' : '';
    const gl = (p.guidelines || []).map((g) => '<i>' + esc(g) + '</i>').join('');
    return '<button class="wg-card' + on + '" data-paper="' + esc(p.id) + '">'
      + '<b>' + esc(p.label) + '</b>'
      + '<small>' + esc(p.design) + '</small>'
      + '<div class="wg-meta"><i class="hot">匹配 ' + p.fit_pct + '%</i>'
      + '<i>' + p.figure_count + ' 张图</i><i>' + p.step_count + ' 步</i>' + gl + '</div></button>';
  }).join('');

  let html = '<div class="wg-rec">'
    + '<div class="wg-rec-h"><b>能出什么论文</b><span>' + esc(s.note || '') + '</span></div>'
    + '<div class="wg-cards">' + cards + '</div>';

  const picked = P.plans.find((p) => p.id === WB.pickedPaper);
  if (picked) {
    const figs = (picked.figures || []).map((f) => '<span class="wg-fig" title="'
      + esc(f.why) + '">' + esc(f.chart) + '</span>').join('');
    const outs = (picked.outputs || []).map((o) => '<i>' + esc(o) + '</i>').join('');
    html += '<div class="wg-paper-detail">'
      + '<div class="wg-row"><b>设计</b><span>' + esc(picked.design) + '</span></div>'
      + '<div class="wg-row"><b>报告规范</b><span>'
      + (picked.guidelines || []).map((g) => '<span class="chip">' + esc(g) + '</span>').join(' ')
      + '</span></div>'
      + '<div class="wg-row"><b>目标期刊</b><span>'
      + (picked.journals || []).map((j) => '<span class="chip">' + esc(j) + '</span>').join(' ')
      + '</span></div>'
      + '<div class="wg-row"><b>必需图表</b><span class="wg-figs">' + figs + '</span></div>'
      + '<div id="wb-figs"></div>'
      + '<div class="wg-row"><b>产出物</b><span class="wg-figs">' + outs + '</span></div>'
      + renderGapList(picked)
      + '<div class="wg-actions">'
      + '<button class="btn sm" id="wb-paper-use">用这条路线出论文</button>'
      + '<button class="btn sm ghost" id="wb-model-btn">比选模型</button>'
      + '<button class="btn sm ghost" id="wb-ms-btn">生成稿件骨架</button>'
      + '<button class="btn sm ghost" id="wb-pack-btn">导出研究方案包</button>'
      + '<button class="btn sm ghost" id="wb-trace-btn">看思维链路</button>'
      + '<button class="btn sm ghost" id="wb-paper-close">收起</button>'
      + '</div></div>';
  } else if (P.plans.length) {
    html += '<div class="wg-note">点一张卡片，看这条路线要哪些图、缺什么条件、花了哪些资产</div>';
  }
  html += '</div>';
  box.innerHTML = html;

  box.querySelectorAll('[data-paper]').forEach((b) => {
    b.onclick = () => {
      WB.pickedPaper = (WB.pickedPaper === b.dataset.paper) ? '' : b.dataset.paper;
      WB.trace = null;
      WB.ms = null; WB.msFill = null;    // 换路线后旧骨架与填入结果都失效
      WB.model = null; WB.mcols = null;  // 比选结果同理
      WB.bf = null;
      WB.figs = null;                    // 配图判定与出图任务都绑在路线上
      WB.figsKey = '';
      WB.figJobs = {};
      wbRenderMs();
      wbRenderBf();
      wbRenderPaper();
      if (WB.pickedPaper) wbLoadTrace(); else wbRenderTrace();
    };
  });
  const use = $('#wb-paper-use');
  if (use) use.onclick = () => wbUsePaper(picked);
  const tb = $('#wb-trace-btn');
  if (tb) tb.onclick = () => { wbLoadTrace(); };
  const ms = $('#wb-ms-btn');
  if (ms) ms.onclick = () => { wbLoadMs(); };
  const mdl = $('#wb-model-btn');
  if (mdl) mdl.onclick = () => { wbOpenModel(); };
  const pk = $('#wb-pack-btn');
  if (pk) pk.onclick = () => { wbDownloadPack(); };
  const cl = $('#wb-paper-close');
  if (cl) cl.onclick = () => { WB.pickedPaper = ''; WB.trace = null; WB.openGap = ''; wbRenderPaper(); wbRenderTrace(); };
  wbBindGaps();
  wbRenderTrace();
  if (picked) wbLoadFigs(); else { WB.figs = null; WB.figsKey = ''; }
}

/* ---------------- 配图方案：这张图我的数据到底能不能出 ---------------- */
const FIG_ST = {
  auto: ['可直接出图', 'ok'],
  prefill: ['可带数据去作图', 'plan'],
  manual: ['需手工出图', 'warn'],
  blocked: ['缺条件', 'err'],
};

function wbFigKey() {
  return WB.paper ? (WB.paper.fileId + ':' + WB.pickedPaper) : '';
}

/* 每张图都要判断「能不能出」，判断本身很快（读列元数据），
 * 但没必要每次重渲染都问一遍，按 数据×路线 缓存。 */
async function wbLoadFigs() {
  const host = $('#wb-figs');
  if (!host || !WB.paper || !WB.pickedPaper) return;
  const key = wbFigKey();
  if (WB.figsKey === key && WB.figs) { wbRenderFigs(); return; }
  host.innerHTML = '<div class="wg-note">正在核对每张图需要哪些列…</div>';
  try {
    const r = await fetch('/api/workbench/figures', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ file_id: WB.paper.fileId, plan_id: WB.pickedPaper }),
    });
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || '配图方案读取失败');
    WB.figs = d; WB.figsKey = key; WB.figJobs = {};
  } catch (e) {
    host.innerHTML = '<div class="wg-gaps">配图方案暂不可用：' + esc(e.message) + '</div>';
    return;
  }
  wbRenderFigs();
}

function wbRenderFigs() {
  const host = $('#wb-figs');
  if (!host) return;
  const F = WB.figs;
  if (!F) { host.innerHTML = ''; return; }
  if (F.ok === false) {
    host.innerHTML = '<div class="wg-gaps">' + esc(F.reason || '这份数据没有匹配的路线') + '</div>';
    return;
  }
  const s = F.stats || {};
  const rows = (F.figures || []).map((f) => {
    const st = FIG_ST[f.status] || ['—', ''];
    let act = '';
    if (f.status === 'auto') {
      act = '<button class="btn sm" data-figrun="1">一键出图</button>';
    } else if (f.status === 'prefill') {
      act = '<button class="btn sm ghost" data-figopen="' + esc(f.chart) + '">带数据去作图</button>';
    } else if (f.status === 'manual') {
      act = '<a class="btn sm ghost" href="#/figure/' + esc(f.chart) + '">去作图页</a>';
    }
    // 已经出过图的条目，按钮换成产物入口，避免重复点出一堆一样的任务
    const done = WB.figJobs[f.family];
    if (done && done.status === 'done' && (done.figs || []).length) {
      act = '<span class="chip ok">已出 ' + done.figs.length + ' 张</span>';
    }
    return '<div class="fg-row">'
      + '<div class="fg-h"><b>' + esc(f.name) + '</b>'
      + '<span class="fg-st ' + st[1] + '">' + esc(f.status_label || st[0]) + '</span></div>'
      + (f.hint ? '<div class="fg-hint">' + esc(f.hint) + '</div>' : '')
      + (act ? '<div class="fg-act">' + act + '</div>' : '')
      + '</div>';
  }).join('');

  host.innerHTML = '<div class="wg-rec-h"><b>配图</b><span>'
    + (s.total || 0) + ' 张：可一键出 ' + (s.auto || 0) + ' · 可预填 ' + (s.prefill || 0)
    + ' · 需手工 ' + (s.manual || 0) + ' · 缺条件 ' + (s.blocked || 0) + '</span></div>'
    + '<div class="fg-list">' + rows + '</div>'
    + '<div class="fg-out" id="fg-out"></div>'
    + '<div class="fg-note">' + esc(F.disclaimer || '') + '</div>';

  host.querySelectorAll('[data-figrun]').forEach((b) => { b.onclick = () => wbRunFigs(); });
  host.querySelectorAll('[data-figopen]').forEach((b) => {
    b.onclick = () => wbHandoffFig(b.dataset.figopen);
  });
  wbRenderFigOut();
}

/* 出图进度与产物。任务在后台跑，这里只轮询，不阻塞界面。 */
function wbRenderFigOut() {
  const out = $('#fg-out');
  if (!out) return;
  const keys = Object.keys(WB.figJobs || {});
  if (!keys.length) { out.innerHTML = ''; return; }
  out.innerHTML = keys.map((k) => {
    const j = WB.figJobs[k];
    const head = '<div class="fg-jobh"><b>' + esc(j.title || k) + '</b>';
    if (j.status === 'done') {
      const figs = j.figs || [];
      if (!figs.length) return '<div class="fg-job">' + head + '<span class="chip warn">完成但无图</span></div></div>';
      const imgs = figs.map((f) => {
        const url = '/api/caps/jobs/' + encodeURIComponent(j.id)
          + '/file?rel=' + encodeURIComponent(f.rel);
        return '<figure class="fg-img"><img src="' + url + '" alt="' + esc(f.name) + '" loading="lazy">'
          + '<figcaption>' + esc(f.name)
          + ' · <a href="' + url + '&download=1" download>下载</a></figcaption></figure>';
      }).join('');
      return '<div class="fg-job">' + head + '<span class="chip ok">' + figs.length + ' 张</span></div>'
        + '<div class="fg-imgs">' + imgs + '</div></div>';
    }
    if (j.status === 'fail' || j.status === 'timeout') {
      return '<div class="fg-job">' + head + '<span class="chip bad">'
        + (j.status === 'timeout' ? '超时' : '失败') + '</span></div>'
        + '<div class="fg-hint">' + esc(j.error || '到「运行记录」看日志') + '</div></div>';
    }
    return '<div class="fg-job">' + head + '<span class="chip">出图中…</span></div></div>';
  }).join('');
}

async function wbRunFigs() {
  if (!WB.paper || !WB.pickedPaper) return;
  const btn = document.querySelector('[data-figrun]');
  if (btn) { btn.disabled = true; btn.textContent = '正在启动…'; }
  try {
    const r = await fetch('/api/workbench/figures/run', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ file_id: WB.paper.fileId, plan_id: WB.pickedPaper }),
    });
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || '启动失败');
    const jobs = d.jobs || [];
    if (!jobs.length) throw new Error('没有可出图的条目');
    WB.figJobs = {};
    jobs.forEach((j) => {
      WB.figJobs[j.family] = { id: j.job_id, title: j.title, charts: j.charts,
                               status: 'running', figs: [] };
    });
    wbRenderFigs();
    toast('已启动 ' + jobs.length + ' 个出图任务，通常 5–20 秒');
    jobs.forEach((j) => wbPollFig(j.family, j.job_id));
  } catch (e) {
    toast('出图失败：' + e.message, true);
    wbRenderFigs();
  }
}

async function wbPollFig(family, jobId) {
  for (let i = 0; i < 40; i += 1) {
    await new Promise((res) => setTimeout(res, 1500));
    let jb = null;
    try {
      const r = await fetch('/api/caps/jobs/' + encodeURIComponent(jobId));
      jb = (await r.json()).job || null;
    } catch (e) { jb = null; }
    if (!jb) continue;
    if (jb.status === 'succeeded' || jb.status === 'failed' || jb.status === 'error') {
      const k = WB.figJobs[family];
      if (!k) return;
      k.status = jb.status === 'succeeded' ? 'done' : 'fail';
      k.figs = ((jb.result || {}).figures) || [];
      k.error = jb.error || '';
      wbRenderFigOut();
      return;
    }
  }
  const k = WB.figJobs[family];
  if (k && k.status === 'running') { k.status = 'timeout'; wbRenderFigOut(); }
}

/* 预填交接：沿用数据作图页已有的 handoff 通道（站内 sessionStorage），
 * 多带一个 fills —— 那边按「示例数据」的同一套逻辑回填字段。 */
function wbHandoffFig(chart) {
  const f = (WB.figs && WB.figs.figures || []).find((x) => x.chart === chart);
  if (!f || !WB.figs) return;
  const payload = {
    cid: f.chart, ref: f.data, name: '论文配图 · ' + f.name,
    cols: WB.figs.columns || [], rows: WB.figs.rows || 0,
    fills: f.fills || {},
  };
  // 留一份在内存里：sessionStorage 会被目标页立刻消费掉，
  // 出问题时（字段没填上）只有这里还能看到当时到底交了些什么。
  WB.lastHandoff = payload;
  try {
    sessionStorage.setItem('kunai.handoff', JSON.stringify(payload));
  } catch (e) {
    toast('浏览器禁止站内交接，请在作图页手动选数据', true);
    return;
  }
  location.hash = '#/figure/' + encodeURIComponent(f.chart);
}

/* 思维链路：异步取，失败只提示不打断推荐展示 */
async function wbLoadTrace() {
  if (!WB.paper || !WB.pickedPaper) return;
  const box = $('#wb-trace');
  if (box) box.innerHTML = '<div class="wg-rec"><div class="wg-rec-h"><b>思维链路</b>'
    + '<span>正在整理调用的资产…</span></div></div>';
  try {
    const r = await fetch('/api/workbench/trace', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ file_id: WB.paper.fileId, plan_id: WB.pickedPaper }),
    });
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || '读取失败');
    WB.trace = d;
  } catch (e) {
    if (box) box.innerHTML = '<div class="wg-rec"><div class="wg-gaps">'
      + '思维链路读取失败：' + esc(e.message) + '</div></div>';
    return;
  }
  wbRenderTrace();
}

const TRACE_KIND = {
  profile: ['画像', '#0f766e'], score: ['打分', '#0f766e'],
  plan: ['路线', '#2F6FEB'], analysis: ['分析', '#2E7D32'],
  write: ['写作', '#6b7280'], figure: ['作图', '#b45309'],
  skill: ['技能', '#7c3aed'], doc: ['合规', '#64748b'],
};

/* ---------- 稿件骨架：把路线变成「填空」 ----------
 *
 * 走到这一步用户手上已经不是建议，而是可填写的结构：
 * 题目模板、摘要四段、方法分节、表格列定义、图注模板、检查表、常见拒稿点。
 * 关键设计：**所有数字位都是【待填】，不含任何数据或参考文献**。
 * 让模型编造数字和引用是当前医学写作最危险的问题，这里从结构上杜绝。 */
async function wbLoadMs() {
  const box = $('#wb-ms');
  if (!WB.paper || !WB.pickedPaper) return;
  if (box) box.innerHTML = '<div class="wg-rec"><div class="wg-rec-h"><b>稿件骨架</b>'
    + '<span>正在按报告规范组织…</span></div></div>';
  try {
    const r = await fetch('/api/workbench/manuscript', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ file_id: WB.paper.fileId, plan_id: WB.pickedPaper }),
    });
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || '生成失败');
    WB.ms = d;
  } catch (e) {
    if (box) box.innerHTML = '<div class="wg-rec"><div class="wg-gaps">稿件骨架生成失败：'
      + esc(e.message) + '</div></div>';
    return;
  }
  wbRenderMs();
}

const MS_SECS = [
  { k: 'title', label: '题目' },
  { k: 'abstract', label: '摘要（四段式）' },
  { k: 'methods', label: '方法' },
  { k: 'tables', label: '结果表模板' },
  { k: 'figures', label: '图注模板' },
  { k: 'discussion', label: '讨论' },
  { k: 'declarations', label: '声明' },
  { k: 'checklist', label: '投稿检查表' },
  { k: 'pitfalls', label: '常见拒稿点' },
];

/* 填入结果：说清「填了多少、哪些没填、为什么」。
 * 只报「已填入 N 项」而不说剩余与拒填原因，会让用户以为稿子能直接投。 */
function msFillHtml(F) {
  const st = F.stats || {};
  const warns = (F.warnings || []).map((w) => '<li>' + esc(w) + '</li>').join('');
  const unfilled = (F.unfilled || []).map((u) => '<li><b>' + esc(u.table) + '</b>：'
    + esc(u.why) + '</li>').join('');
  const skipped = (F.skipped || []).map((s) => '<li>' + esc(s.label) + '（'
    + esc(s.slot) + '）——' + esc(s.reason) + '</li>').join('');
  return '<div class="ms-fill">'
    + '<div class="ms-fill-h"><b>已按真实产物填入</b>'
    + '<span>' + (st.filled || 0) + ' 项数值 · ' + (st.tables_filled || 0) + '/'
    + (st.tables_total || 0) + ' 张表 · 来自 ' + (st.runs_used || 0) + ' 次分析</span></div>'
    + '<div class="tr-stats">'
    + '<i>' + (st.cells_filled || 0) + ' 个单元格</i>'
    + '<i>剩 ' + (st.remaining_placeholders || 0) + ' 处待填</i>'
    + (st.split_placeholders ? '<i class="warn">' + st.split_placeholders + ' 处需拆分数据</i>' : '')
    + (st.items_untrusted ? '<i class="warn">' + st.items_untrusted + ' 项校验未过</i>' : '')
    + (F.unused && F.unused.length ? '<i>' + F.unused.length + ' 项未安排</i>' : '')
    + '</div>'
    + (warns ? '<ul class="ms-fill-warn">' + warns + '</ul>' : '')
    + (unfilled ? '<div class="ms-fill-sub">没填的表与原因</div>'
      + '<ul class="ms-fill-list">' + unfilled + '</ul>' : '')
    + (skipped ? '<div class="ms-fill-sub">被拒填的数值（产物可能被改动）</div>'
      + '<ul class="ms-fill-list">' + skipped + '</ul>' : '')
    + '<div class="wg-actions">'
    + '<button class="btn sm" id="wb-msf-dl">下载填好的稿件</button>'
    + '<button class="btn sm ghost" id="wb-msf-copy">复制</button>'
    + '<button class="btn sm ghost" id="wb-msf-back">回到纯骨架</button>'
    + '</div>'
    + '</div>';
}

function wbBindMsFill() {
  const F = WB.msFill;
  if (!F) return;
  const dl = $('#wb-msf-dl');
  if (dl) dl.onclick = () => wbDownload(F.markdown, F.filename || '稿件_已填入.md');
  const cp = $('#wb-msf-copy');
  if (cp) cp.onclick = async () => {
    try {
      await navigator.clipboard.writeText(F.markdown);
      toast('已复制填好的稿件（含溯源标记与声明）');
    } catch (e) {
      prompt('复制下面这段 Markdown：', F.markdown);
    }
  };
  const bk = $('#wb-msf-back');
  if (bk) bk.onclick = () => { WB.msFill = null; wbRenderMs(); };
}

async function wbLoadMsFill() {
  if (!WB.paper || !WB.pickedPaper) return;
  const btn = $('#wb-ms-fill');
  if (btn) { btn.disabled = true; btn.textContent = '正在读取产物…'; }
  try {
    const r = await fetch('/api/workbench/manuscript/fill', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ file_id: WB.paper.fileId, plan_id: WB.pickedPaper }),
    });
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || '填入失败');
    WB.msFill = d;
    toast('已填入 ' + (d.stats.filled || 0) + ' 项数值；剩余 '
      + (d.stats.remaining_placeholders || 0) + ' 处待填');
  } catch (e) {
    toast('填入失败：' + e.message + '（该数据可能还没有跑过分析）', true);
    if (btn) { btn.disabled = false; btn.textContent = '填入真实数值'; }
    return;
  }
  wbRenderMs();
}

/* ---------- 模型比选：小网格 + 嵌套验证，效果不好给「换设计」 ----------
 *
 * 这一块最容易做错的地方是"自动挑一个最高分"。所以界面刻意分三段：
 * 先让你指定结局与特征（变量选择是方法学声明，系统不代选），
 * 再给全部候选的表现，最后才是判读——而且判读为「无信号」时
 * 不给推荐模型，只给重设计方向。
 */
function wbModelFormHtml() {
  const cols = (WB.mcols && WB.mcols.columns) || [];
  const f = WB.mform || { mode: 'binary', outcome: '', time: '', event: '', feats: [] };
  if (!cols.length) return '<div class="wg-rec"><div class="hd-empty">读不到列信息</div></div>';

  const opts = (sel) => cols.map((c) => '<option value="' + esc(c.name) + '"'
    + (sel === c.name ? ' selected' : '') + '>' + esc(c.name)
    + '（' + esc(c.dtype) + '）</option>').join('');
  const isSurv = f.mode === 'surv';
  const skip = new Set([f.outcome, f.time, f.event].filter(Boolean));
  const feat = cols.filter((c) => !skip.has(c.name)).map((c) => {
    const on = f.feats.includes(c.name);
    return '<label class="mdl-f"><input type="checkbox" data-feat="' + esc(c.name) + '"'
      + (on ? ' checked' : '') + '><span>' + esc(c.name) + '</span></label>';
  }).join('');

  return '<div class="wg-rec mdl-wrap">'
    + '<div class="wg-rec-h"><b>比选模型</b><span>小网格搜索 + 嵌套交叉验证；'
    + WB.mcols.rows + ' 行 / ' + cols.length + ' 列</span></div>'
    + '<div class="mdl-mode">'
    + '<button class="btn sm' + (isSurv ? ' ghost' : '') + '" id="mdl-m-binary">二分类结局</button>'
    + '<button class="btn sm' + (isSurv ? '' : ' ghost') + '" id="mdl-m-surv">生存（时间+事件）</button>'
    + '</div>'
    + (isSurv
      ? '<div class="mdl-row"><label>时间列<select id="mdl-time">' + opts(f.time) + '</select></label>'
        + '<label>事件列<select id="mdl-event">' + opts(f.event) + '</select></label></div>'
      : '<div class="mdl-row"><label>结局列<select id="mdl-outcome">' + opts(f.outcome) + '</select></label></div>')
    + '<div class="mdl-sub">预测变量（已排除结局/时间/事件列）'
    + '<button class="btn sm ghost" id="mdl-all">全选</button>'
    + '<button class="btn sm ghost" id="mdl-none">全不选</button></div>'
    + '<div class="mdl-feats">' + feat + '</div>'
    + '<div class="wg-actions"><button class="btn sm" id="mdl-run">开始比选</button>'
    + '<button class="btn sm ghost" id="mdl-close">收起</button></div>'
    + '<div class="ms-warn">变量选择要写进 Methods，所以由你指定。系统只负责比选与判读，'
    + '不替你决定「哪些列能进模型」。</div>'
    + '</div>';
}

async function wbOpenModel() {
  const box = $('#wb-model');
  if (!WB.paper || !WB.paper.fileId) { toast('先上传数据', true); return; }
  if (box) box.innerHTML = '<div class="wg-rec"><div class="hd-empty">正在读列信息…</div></div>';
  try {
    const [cRes, zRes] = await Promise.all([
      fetch('/api/workbench/columns?file_id=' + encodeURIComponent(WB.paper.fileId)),
      fetch('/api/workbench/model-zoo'),
    ]);
    WB.mcols = await cRes.json();
    WB.mzoo = await zRes.json();
    if (!cRes.ok) throw new Error(WB.mcols.detail || '读列失败');
  } catch (e) {
    if (box) box.innerHTML = '<div class="wg-rec"><div class="wg-gaps">' + esc(e.message) + '</div></div>';
    return;
  }
  const cols = (WB.mcols.columns || []).map((c) => c.name);
  // 默认：结局取最后一个二元列（临床表惯例），特征取其余全部
  const bin = (WB.mcols.columns || []).filter((c) => c.n_unique === 2).map((c) => c.name);
  WB.mform = { mode: 'binary', outcome: bin[bin.length - 1] || cols[cols.length - 1] || '',
               time: '', event: '', feats: [] };
  WB.mform.feats = cols.filter((c) => c !== WB.mform.outcome);
  wbRenderModel();
}

function wbRenderModel() {
  const box = $('#wb-model');
  if (!box) return;
  if (!WB.mcols) { box.innerHTML = ''; return; }
  box.innerHTML = WB.model ? wbModelResultHtml(WB.model) : wbModelFormHtml();
  wbBindModel();
}

const MDL_CODE = {
  usable: ['可用', '#1e7a3c', '#eefaf1'],
  marginal: ['信号偏弱', '#8a5a00', '#fffaf0'],
  no_signal: ['无可用判别能力', '#a03028', '#fdecea'],
};

function wbModelResultHtml(M) {
  if (!M.ok) {
    return '<div class="wg-rec mdl-wrap"><div class="wg-rec-h"><b>比选未能进行</b></div>'
      + '<div class="wg-gaps">' + esc(M.reason || '') + '</div>'
      + '<div class="wg-actions"><button class="btn sm ghost" id="mdl-back">改设置</button></div></div>';
  }
  const v = M.verdict;
  const tone = MDL_CODE[v.code] || ['—', '#334', '#f6f7f9'];
  const st = M.data;
  const isBin = M.mode === 'binary';
  const metric = isBin ? 'AUC' : 'C 指数';

  const head = '<div class="mdl-banner" style="background:' + tone[2] + ';color:' + tone[1] + '">'
    + '<b>' + esc(tone[0]) + '</b>'
    + (v.score != null ? '<span>' + esc(metric) + ' ' + v.score.toFixed(3)
      + (v.score_ci && v.score_ci[0] != null
        ? '（95% CI ' + v.score_ci[0].toFixed(3) + '–' + v.score_ci[1].toFixed(3) + '）' : '')
      + '</span>' : '')
    + '</div>'
    + (v.reasons || []).map((r) => '<div class="mdl-reason">' + esc(r) + '</div>').join('');

  const rows = (M.results || []).map((r) => {
    if (!r.ok) {
      return '<tr><td>' + esc(r.label) + '</td><td>' + esc(r.family)
        + '</td><td colspan="4" class="muted">失败：' + esc(r.reason || '') + '</td></tr>';
    }
    if (isBin) {
      const cal = r.calibration || {};
      return '<tr><td>' + esc(r.label) + '</td><td>' + esc(r.family) + '</td>'
        + '<td><b>' + r.auc.toFixed(3) + '</b></td>'
        + '<td>' + r.auc_ci[0].toFixed(3) + '–' + r.auc_ci[1].toFixed(3) + '</td>'
        + '<td>' + (cal.slope == null ? '—' : cal.slope) + '</td>'
        + '<td>' + r.brier.toFixed(3) + '</td>'
        + '<td>' + (r.overfit_gap == null ? '—' : r.overfit_gap) + '</td></tr>';
    }
    const bp = r.best_params || {};
    return '<tr><td>' + esc(r.label) + '</td><td>' + esc(r.family)
      + '</td><td><b>' + r.cindex.toFixed(3) + '</b></td>'
      + '<td>penalizer=' + esc(String(bp.penalizer)) + ' / l1=' + esc(String(bp.l1_ratio)) + '</td></tr>';
  }).join('');

  const table = '<div class="mdl-table"><table><thead><tr>'
    + (isBin
      ? '<th>模型</th><th>家族</th><th>外层 AUC</th><th>95% CI</th><th>校准斜率</th><th>Brier</th><th>过拟合差</th>'
      : '<th>模型</th><th>家族</th><th>外层 C 指数</th><th>每折超参（众数）</th>')
    + '</tr></thead><tbody>' + rows + '</tbody></table></div>';

  const rec = M.recommendation
    ? '<div class="mdl-rec"><div class="mdl-sub">建议主模型（需你确认）</div>'
      + '<div class="mdl-rec-h"><b>' + esc(M.recommendation.label) + '</b>'
      + '<span>' + esc(metric) + ' ' + M.recommendation.score.toFixed(3) + '</span></div>'
      + '<div class="mdl-rec-why">' + esc(M.recommendation.why) + '</div>'
      + (M.recommendation.cautions || []).map((c) => '<div class="mdl-caution">注意：' + esc(c) + '</div>').join('')
      + '</div>'
    : '<div class="mdl-rec mdl-none"><div class="mdl-sub">不建议给出主模型</div>'
      + '<div class="mdl-rec-why">外层表现未达门槛。此时挑一个最高分包装成模型，'
      + '会让读者以为存在可用的预测能力。</div></div>';

  const redesign = (M.redesign || []).map((d) => '<div class="mdl-fix">'
    + '<div class="mdl-fix-h"><span class="mdl-p">' + esc(d.priority) + '</span>'
    + esc(d.title) + '</div>'
    + '<div class="mdl-fix-b"><i>怎么做</i>' + esc(d.what) + '</div>'
    + '<div class="mdl-fix-b"><i>为什么</i>' + esc(d.why) + '</div>'
    + '<div class="mdl-fix-b"><i>代价</i>' + esc(d.cost) + '</div>'
    + (d.examples || []).map((e) => '<div class="mdl-fix-e">例：' + esc(e) + '</div>').join('')
    + '</div>').join('');

  return '<div class="wg-rec mdl-wrap">'
    + '<div class="wg-rec-h"><b>模型比选</b><span>' + st.n + ' 例 / ' + st.events + ' 个事件（'
    + (st.event_rate * 100).toFixed(1) + '%）/ ' + st.n_features + ' 个候选因子</span></div>'
    + head + table + rec
    + (redesign ? '<div class="mdl-sec">下一步：换设计，而不是换算法</div>' + redesign : '')
    + '<div class="mdl-decl"><div class="mdl-sub">方法学声明（按实际结果生成，需你核对）</div>'
    + '<div class="mdl-decl-b">' + esc(M.declaration) + '</div></div>'
    + '<div class="wg-actions">'
    + '<button class="btn sm" id="mdl-dl">下载比选报告</button>'
    + '<button class="btn sm ghost" id="mdl-back">改设置重跑</button>'
    + '<button class="btn sm ghost" id="mdl-close2">收起</button>'
    + '</div>'
    + '<div class="ms-warn">' + esc(M.disclaimer || '') + '</div>'
    + '</div>';
}

async function wbRunModel() {
  const f = WB.mform;
  if (!f) return;
  const feats = $$('#wb-model [data-feat]').filter((b) => b.checked).map((b) => b.dataset.feat);
  const isSurv = f.mode === 'surv';
  const outcome = isSurv ? null : ($('#mdl-outcome') || {}).value;
  const time = isSurv ? ($('#mdl-time') || {}).value : null;
  const event = isSurv ? ($('#mdl-event') || {}).value : null;
  if (!feats.length) { toast('至少选一个预测变量', true); return; }
  if (!isSurv && !outcome) { toast('请指定结局列', true); return; }
  if (isSurv && (!time || !event)) { toast('生存模式需要时间列与事件列', true); return; }
  if (isSurv && time === event) { toast('时间列与事件列不能是同一列', true); return; }

  const box = $('#wb-model');
  const btn = $('#mdl-run');
  if (btn) { btn.disabled = true; btn.textContent = '正在跑嵌套验证…'; }
  try {
    const r = await fetch('/api/workbench/model-select', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ file_id: WB.paper.fileId, features: feats,
        outcome, time, event }),
    });
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || '比选失败');
    WB.model = d;
  } catch (e) {
    if (box) box.innerHTML = '<div class="wg-rec"><div class="wg-gaps">比选失败：'
      + esc(e.message) + '</div></div>';
    return;
  }
  wbRenderModel();
  const v = WB.model.verdict;
  toast(v.code === 'no_signal'
    ? '这批变量没有可用判别力，请看「换设计」建议'
    : '比选完成：' + v.label + '（' + (v.score != null ? v.score.toFixed(3) : '—') + '）');
}

function wbBindModel() {
  const b1 = $('#mdl-m-binary');
  if (b1) b1.onclick = () => { WB.mform.mode = 'binary'; WB.model = null; wbRenderModel(); };
  const b2 = $('#mdl-m-surv');
  if (b2) b2.onclick = () => { WB.mform.mode = 'surv'; WB.model = null; wbRenderModel(); };
  const all = $('#mdl-all');
  if (all) all.onclick = () => { $$('#wb-model [data-feat]').forEach((b) => { b.checked = true; }); };
  const none = $('#mdl-none');
  if (none) none.onclick = () => { $$('#wb-model [data-feat]').forEach((b) => { b.checked = false; }); };
  const run = $('#mdl-run');
  if (run) run.onclick = () => { wbRunModel(); };
  const back = $('#mdl-back');
  if (back) back.onclick = () => { WB.model = null; wbRenderModel(); };
  const cl = $('#mdl-close') || $('#mdl-close2');
  if (cl) cl.onclick = () => { WB.model = null; WB.mcols = null; const bx = $('#wb-model'); if (bx) bx.innerHTML = ''; };
  const dl = $('#mdl-dl');
  if (dl) dl.onclick = () => {
    const day = new Date().toISOString().slice(0, 10).replace(/-/g, '');
    wbDownload(WB.model.markdown, '模型比选_' + day + '.md');
  };
}

function wbRenderMs() {
  const box = $('#wb-ms');
  if (!box) return;
  const M = WB.ms;
  if (!M) { box.innerHTML = ''; return; }
  const sc = M.scaffold;
  const st = M.stats || {};

  const body = MS_SECS.map((s) => {
    const open = WB.msOpen === s.k;
    let inner = '';
    if (s.k === 'title') {
      inner = '<div class="ms-title">' + esc(sc.title) + '</div>'
        + '<div class="ms-note">' + esc(sc.title_note) + '</div>';
    } else if (s.k === 'abstract') {
      inner = sc.abstract.map((a) => '<div class="ms-para"><b>' + esc(a.name) + '</b>'
        + esc(a.fill || a.guide || '') + '</div>').join('');
    } else if (s.k === 'methods') {
      inner = sc.methods.map((sec) => '<div class="ms-sec"><h5>' + esc(sec.name) + '</h5>'
        + sec.items.map((it) => '<div class="ms-item"><span>' + esc(it.label) + '</span>'
          + '<div>' + esc(it.fill) + '</div></div>').join('') + '</div>').join('');
    } else if (s.k === 'tables') {
      inner = sc.tables.map((t) => '<div class="ms-sec"><h5>' + esc(t.title) + '</h5>'
        + '<div class="tbl"><table><thead><tr>'
        + t.columns.map((c) => '<th>' + esc(c) + '</th>').join('')
        + '</tr></thead><tbody><tr>'
        + t.columns.map(() => '<td class="muted">【待填】</td>').join('')
        + '</tr></tbody></table></div>'
        + '<div class="ms-note">行内容：' + esc(t.rows_hint) + '</div></div>').join('');
    } else if (s.k === 'figures') {
      inner = sc.figures.map((f, i) => '<div class="ms-sec"><h5>图 ' + (i + 1) + ' · '
        + esc(f.name) + '</h5>'
        + '<div class="ms-caption">' + esc(f.caption) + '</div>'
        + (f.must_report.length
          ? '<div class="ms-must">必须报告：' + esc(f.must_report.join('、')) + '</div>' : '')
        + '</div>').join('');
    } else if (s.k === 'discussion') {
      inner = sc.discussion.map((d) => '<div class="ms-para"><b>' + esc(d.name) + '</b>'
        + esc(d.fill) + '</div>').join('');
    } else if (s.k === 'declarations') {
      inner = sc.declarations.map((d) => '<div class="ms-item"><span>' + esc(d.name) + '</span>'
        + '<div>' + esc(d.fill) + '</div></div>').join('');
    } else if (s.k === 'checklist') {
      inner = sc.checklist.map((g) => '<div class="ms-sec"><h5>' + esc(g.group) + '</h5>'
        + g.items.map((it) => '<label class="ms-check"><input type="checkbox">'
          + '<span>' + esc(it) + '</span></label>').join('') + '</div>').join('');
    } else if (s.k === 'pitfalls') {
      inner = '<ol class="ms-pitfall">'
        + sc.pitfalls.map((p) => '<li>' + esc(p) + '</li>').join('') + '</ol>';
    }
    return '<div class="ms-group' + (open ? ' open' : '') + '">'
      + '<button class="ms-head" data-ms="' + esc(s.k) + '">'
      + '<span>' + esc(s.label) + '</span>'
      + '<i>' + (open ? '收起' : '展开') + '</i></button>'
      + (open ? '<div class="ms-body">' + inner + '</div>' : '')
      + '</div>';
  }).join('');

  box.innerHTML = '<div class="wg-rec ms-wrap">'
    + '<div class="wg-rec-h"><b>稿件骨架</b><span>' + esc(sc.label) + ' · 按 '
    + esc(sc.guideline) + ' 组织</span></div>'
    + '<div class="tr-stats">'
    + '<i>' + (st.methods_sections || 0) + ' 个方法节</i>'
    + '<i>' + (st.tables || 0) + ' 张表模板</i>'
    + '<i>' + (st.figures || 0) + ' 张图注</i>'
    + '<i>' + (st.checklist_items || 0) + ' 项检查</i>'
    + '<i>' + (st.placeholders || 0) + ' 处待填</i>'
    + '</div>'
    + '<div class="ms-body-all">' + body + '</div>'
    + '<div class="wg-actions">'
    + '<button class="btn sm" id="wb-ms-copy">复制 Markdown</button>'
    + '<button class="btn sm" id="wb-ms-fill">填入真实数值</button>'
    + '<button class="btn sm ghost" id="wb-ms-dl">下载 .md</button>'
    + '<button class="btn sm ghost" id="wb-bf-btn">提取本次结果</button>'
    + '<button class="btn sm ghost" id="wb-ms-close">收起</button>'
    + '</div>'
    + (WB.msFill ? msFillHtml(WB.msFill) : '')
    + '<div class="ms-warn">' + esc(M.disclaimer || '') + '</div>'
    + '</div>';

  $$('#wb-ms [data-ms]').forEach((b) => {
    b.onclick = () => {
      WB.msOpen = (WB.msOpen === b.dataset.ms) ? '' : b.dataset.ms;
      wbRenderMs();
    };
  });
  const cp = $('#wb-ms-copy');
  const baseMd = (WB.msFill && WB.msFill.markdown) || sc.markdown;
  if (cp) cp.onclick = async () => {
    try {
      await navigator.clipboard.writeText(baseMd);
      toast('已复制完整骨架（Markdown），粘到 Word / Overleaf 即可');
    } catch (e) {
      prompt('复制下面这段 Markdown：', sc.markdown);
    }
  };
  const cl = $('#wb-ms-close');
  if (cl) cl.onclick = () => { WB.ms = null; wbRenderMs(); };
  const dl = $('#wb-ms-dl');
  if (dl) dl.onclick = () => {
    if (WB.msFill && WB.msFill.markdown) {
      wbDownload(WB.msFill.markdown, WB.msFill.filename || '稿件_已填入.md');
      return;
    }
    const day = new Date().toISOString().slice(0, 10).replace(/-/g, '');
    wbDownload(sc.markdown, '稿件骨架_' + sc.label + '_' + day + '.md');
  };
  const bf = $('#wb-bf-btn');
  if (bf) bf.onclick = () => { wbLoadBf(); };
  const mf = $('#wb-ms-fill');
  if (mf) mf.onclick = () => { wbLoadMsFill(); };
  wbBindMsFill();
}

/* ---------- 结果回填：把已跑分析的真实数值连出处交给用户 ----------
 *
 * 边界必须写在界面上，而不是只写在文档里：
 * 系统**只读产物、不改稿件**。用户真正容易出错的是从 Excel 里抄数字
 * （抄错一个小数点就是撤稿级事故），所以给一张「项目 → 数值 → 出处 → 填到哪」的表，
 * 让他复制粘贴一次，比让系统改写正文更安全，也更符合署名责任。 */
async function wbLoadBf() {
  const box = $('#wb-bf');
  if (!WB.paper) return;
  if (box) box.innerHTML = '<div class="wg-rec"><div class="wg-rec-h"><b>本次结果</b>'
    + '<span>正在读取分析产物…</span></div></div>';
  try {
    const r = await fetch('/api/workbench/backfill', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ file_id: WB.paper.fileId, plan_id: WB.pickedPaper }),
    });
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || '读取失败');
    WB.bf = d;
  } catch (e) {
    if (box) box.innerHTML = '<div class="wg-rec"><div class="wg-gaps">结果提取失败：'
      + esc(e.message) + '</div></div>';
    return;
  }
  wbRenderBf();
}

function wbRenderBf() {
  const box = $('#wb-bf');
  if (!box) return;
  const B = WB.bf;
  if (!B) { box.innerHTML = ''; return; }
  const st = B.stats || {};

  // 没跑过分析：明说，并给去跑的入口。不能显示成"0 项结果"让人以为提取失败
  if (!st.runs) {
    box.innerHTML = '<div class="wg-rec"><div class="wg-rec-h"><b>本次结果</b>'
      + '<span>还没有可提取的产物</span></div>'
      + '<div class="wg-note">' + esc((B.missing || [{}])[0].message || '') + '</div>'
      + '<div class="wg-actions"><a class="btn sm" href="#/stats">去临床统计跑一次</a></div>'
      + '</div>';
    return;
  }

  const groups = {};
  (B.items || []).forEach((it) => {
    (groups[it.group] = groups[it.group] || []).push(it);
  });

  const body = Object.keys(groups).map((g) => ''
    + '<div class="bf-group"><h5>' + esc(g) + '</h5>'
    + '<div class="tbl"><table><thead><tr>'
    + '<th>项目</th><th>数值</th><th>填入位置</th><th>来源</th>'
    + '</tr></thead><tbody>'
    + groups[g].map((it) => {
      const bad = !it.source.trusted;
      return '<tr' + (bad ? ' class="bf-bad"' : '') + '>'
        + '<td>' + esc(it.label)
        + (it.note ? '<div class="bf-note">' + esc(it.note) + '</div>' : '') + '</td>'
        + '<td><b class="bf-val">' + esc(it.display) + '</b></td>'
        + '<td style="font-size:11.5px">' + esc((it.maps_to || []).join('；')) + '</td>'
        + '<td class="mono" style="font-size:11px">run ' + esc(it.source.run_id)
        + '<br>' + esc(it.source.artifact)
        + (bad ? '<div class="bf-warn">sha256 与登记值不符，先查明产物是否被改动</div>' : '')
        + '</td></tr>';
    }).join('')
    + '</tbody></table></div></div>').join('');

  const missing = (B.missing || []).map((m) => '<li>' + esc(m.message) + '</li>').join('');

  box.innerHTML = '<div class="wg-rec bf-wrap">'
    + '<div class="wg-rec-h"><b>本次结果（可直接粘进稿件）</b><span>'
    + (st.items || 0) + ' 项 · 来自 ' + (st.runs_used || 0) + ' 次运行'
    + (st.untrusted ? ' · <b class="bf-warn-inline">' + st.untrusted + ' 项未通过校验</b>'
                    : ' · 全部通过 sha256 校验')
    + '</span></div>'
    + body
    + (missing ? '<div class="bf-missing"><b>尚未覆盖</b><ul>' + missing + '</ul></div>' : '')
    + '<div class="wg-actions">'
    + '<button class="btn sm" id="wb-bf-copy">复制清单</button>'
    + '<button class="btn sm ghost" id="wb-bf-dl">下载 .md</button>'
    + '<button class="btn sm ghost" id="wb-bf-close">收起</button>'
    + '</div>'
    + '<div class="ms-warn">' + esc(B.disclaimer || '') + '</div>'
    + '</div>';

  const cp = $('#wb-bf-copy');
  if (cp) cp.onclick = async () => {
    try {
      await navigator.clipboard.writeText(B.markdown || '');
      toast('已复制结果清单，粘到 Results 或表格即可');
    } catch (e) {
      prompt('复制下面这段：', B.markdown || '');
    }
  };
  const dl = $('#wb-bf-dl');
  if (dl) dl.onclick = () => wbDownload(B.markdown || '', B.filename || '结果清单.md');
  const cl = $('#wb-bf-close');
  if (cl) cl.onclick = () => { WB.bf = null; wbRenderBf(); };
}

/* ---------- 下载：方案包与骨架 ----------
 *
 * 界面上五样东西（画像/处理记录/路线/缺口/骨架）各有用，但拿不走。研究生真正需要的是
 * 能发给导师、能附标书、能存档的一份文件——所以做成 Blob 下载，不依赖服务端状态。 */
function wbDownload(text, filename) {
  try {
    const blob = new Blob(['\uFEFF' + text], { type: 'text/markdown;charset=utf-8' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 0);
    toast('已下载：' + filename);
  } catch (e) {
    prompt('下载失败，请手动复制保存：', text);
  }
}

async function wbDownloadPack() {
  if (!WB.paper || !WB.pickedPaper) return;
  const btn = $('#wb-pack-btn');
  if (btn) { btn.disabled = true; btn.textContent = '正在生成…'; }
  try {
    const r = await fetch('/api/workbench/research-pack', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        file_id: WB.paper.fileId,
        plan_id: WB.pickedPaper,
        data_name: WB.paper.dataName || '',
      }),
    });
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || '生成失败');
    wbDownload(d.markdown, d.filename || '研究方案包.md');
  } catch (e) {
    toast('方案包生成失败：' + e.message, true);
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = '导出研究方案包'; }
  }
}

/* 缺口清单：每条可点开，展开「怎么补」的三类路径。
 *
 * 只显示「缺外部验证队列」会让用户停滞；展开后给出「多中心 / 公开队列 / 降级设计」
 * 三条路与各自代价，他才能决定是补数据还是换设计。 */
const GAP_SEV = { blocker: 'err', major: 'warn', minor: '' };
const GAP_ROUTE_KIND = {
  'public-data': '公开数据', consortium: '多中心协作',
  prospective: '前瞻补采', 'design-change': '改设计',
};

/* 补齐供给：拿什么补、要多少、要哪些变量、凭什么这么说。
 * 数据源必须同时显示「能补什么」与「补不了什么」——只列库名等于给假希望。 */
function gapSupplyHtml(sup) {
  if (!sup) return '';
  const ds = (sup.public_data || []).map((d) => ''
    + '<div class="gap-ds">'
    + '<div class="gap-ds-h"><b>' + esc(d.name) + '</b><span class="chip">' + esc(d.kind) + '</span></div>'
    + '<div class="gap-ds-row"><i>有</i>' + esc(d.has) + '</div>'
    + '<div class="gap-ds-row"><i>限</i>' + esc(d.limits) + '</div>'
    + '<div class="gap-ds-row"><i>能补</i>' + esc(d.fit) + '</div>'
    + (d.access ? '<div class="gap-ds-row"><i>取</i>' + esc(d.access) + '</div>' : '')
    + '</div>').join('');
  const vars = (sup.variables || []).map((v) => '<span class="chip">' + esc(v) + '</span>').join(' ');
  const n = sup.n_needed || {};
  const nLine = (n.rule || n.events_min)
    ? '<div class="gap-n"><b>需要多少</b>'
      + (n.rule ? '<div>' + esc(n.rule) + '</div>' : '')
      + (n.events_min ? '<div>按你的数据：至少 <b>' + n.events_min + '</b> 个事件（' + esc(n.basis || '') + '）'
         + (n.n_min ? '，约 <b>' + n.n_min + '</b> 例' : '') + '</div>' : '')
      + (n.example ? '<div class="hint">' + esc(n.example) + '</div>' : '')
      + '</div>' : '';
  const cites = (sup.citations || []).map((c) => ''
    + '<li><b>' + esc(c.authors || '') + '</b> ' + esc(c.title)
    + ' <i>' + esc(c.journal) + '</i> ' + esc(c.year)
    + (c.doi ? ' · doi:' + esc(c.doi) : '') + (c.pmid ? ' · PMID:' + esc(c.pmid) : '')
    + '<div class="hint">' + esc(c.why || '') + (c.note ? '（' + esc(c.note) + '）' : '') + '</div></li>').join('');
  return '<div class="gap-supply">'
    + (ds ? '<div class="gap-sup-h">可以补的公开数据</div><div class="gap-ds-list">' + ds + '</div>' : '')
    + (nLine)
    + (vars ? '<div class="gap-vars"><b>需要哪些变量</b><div>' + vars + '</div></div>' : '')
    + (cites ? '<div class="gap-cites"><b>依据（真实检索记录）</b><ul>' + cites + '</ul></div>' : '')
    + (sup.reality_check ? '<div class="gap-real"><b>实话</b>' + esc(sup.reality_check) + '</div>' : '')
    + (sup.note ? '<div class="hint" style="margin-top:6px">' + esc(sup.note) + '</div>' : '')
    + '</div>';
}

function renderGapList(plan) {
  const items = plan.gaps_detail || [];
  if (!items.length) return '';
  const rows = items.map((g) => {
    const open = WB.openGap === g.id;
    const sev = GAP_SEV[g.severity] || '';
    const routes = open ? g.routes.map((r) => ''
      + '<div class="gap-route">'
      + '<span class="gap-kind">' + esc(GAP_ROUTE_KIND[r.kind] || r.kind) + '</span>'
      + '<div class="gap-route-body">'
      + '<b>' + esc(r.action) + '</b>'
      + '<div class="gap-route-meta">'
      + (r.effort ? '<i>工作量 ' + esc(r.effort) + '</i>' : '')
      + (r.lead_time ? '<i>周期 ' + esc(r.lead_time) + '</i>' : '')
      + (r.availability ? '<i>' + esc(r.availability) + '</i>' : '')
      + (r.certainty === '待验证' ? '<i class="unk">待验证</i>' : '')
      + '</div>'
      + (r.note ? '<div class="gap-route-note">' + esc(r.note) + '</div>' : '')
      + '</div></div>').join('') : '';

    return '<div class="gap-item' + (open ? ' open' : '') + '">'
      + '<button class="gap-head" data-gap="' + esc(g.id) + '">'
      + '<span class="chip ' + sev + '">' + esc(g.severity_label) + '</span>'
      + '<b>' + esc(g.label) + '</b>'
      + '<span class="gap-toggle">' + (open ? '收起' : '怎么补') + '</span>'
      + '</button>'
      + '<div class="gap-text">' + esc(g.text) + '</div>'
      + (open
        ? '<div class="gap-body">'
          + '<div class="gap-why"><b>为什么是硬伤</b>' + esc(g.why) + '</div>'
          + (g.threshold ? '<div class="gap-th">判定门槛：' + esc(g.threshold) + '</div>' : '')
          + gapSupplyHtml(g.supply)
          + '<div class="gap-routes">' + routes + '</div>'
          + '</div>'
        : '')
      + '</div>';
  }).join('');

  const blockers = plan.blockers || 0;
  return '<div class="wg-row" style="align-items:start"><b>缺口</b><span>'
    + '<div class="gap-list">' + rows + '</div>'
    + '<div class="gap-sum">共 ' + items.length + ' 条'
    + (blockers ? ' · <b class="gap-blk">' + blockers + ' 条不补必被拒</b>' : '')
    + ' · 点条目看补齐路径</div></span></div>';
}

function wbBindGaps() {
  $$('#wb-paper [data-gap]').forEach((b) => {
    b.onclick = () => {
      WB.openGap = (WB.openGap === b.dataset.gap) ? '' : b.dataset.gap;
      wbRenderPaper();
    };
  });
}

function wbRenderTrace() {
  const box = $('#wb-trace');
  if (!box) return;
  const T = WB.trace;
  if (!T) { box.innerHTML = ''; return; }
  const st = T.stats || {};

  // 按阶段分组，但不打乱顺序：阶段内保持原顺序
  const groups = [];
  T.steps.forEach((s) => {
    const last = groups[groups.length - 1];
    if (last && last.stage === s.stage) last.items.push(s);
    else groups.push({ stage: s.stage, items: [s] });
  });

  const body = groups.map((g) => {
    const items = g.items.map((s) => {
      const tag = TRACE_KIND[s.kind] || ['步骤', '#64748b'];
      return '<div class="tr-item">'
        + '<span class="tr-tag" style="color:' + tag[1] + ';border-color:' + tag[1] + '33">'
        + tag[0] + '</span>'
        + '<div class="tr-t"><b>' + esc(s.label) + '</b>'
        + (s.detail ? '<small>' + esc(s.detail) + '</small>' : '')
        + (s.why && s.why !== s.detail ? '<em>' + esc(s.why) + '</em>' : '')
        + ((s.gaps || []).length
          ? '<div class="tr-gap">缺：' + esc(s.gaps.join('；')) + '</div>' : '')
        + '<code class="tr-src">' + esc(s.source || '') + '</code>'
        + '</div></div>';
    }).join('');
    return '<div class="tr-group"><div class="tr-h">' + esc(g.stage)
      + '<span>' + g.items.length + '</span></div>' + items + '</div>';
  }).join('');

  box.innerHTML = '<div class="wg-rec tr-wrap">'
    + '<div class="wg-rec-h"><b>思维链路</b><span>画像 → 打分 → 路线 → 工作流 → 作图 → 技能 · '
    + '共 ' + (st.steps || 0) + ' 条</span></div>'
    + '<div class="tr-stats">'
    + '<i>' + (st.analyses || 0) + ' 个分析</i>'
    + '<i>' + (st.figures || 0) + ' 张图</i>'
    + '<i>' + (st.skills || 0) + ' 个技能</i>'
    + '<i>' + (st.writes || 0) + ' 步写作</i>'
    + '</div>'
    + '<div class="tr-body">' + body + '</div>'
    + '<div class="wg-note">' + esc(T.disclaimer || '') + '</div>'
    + '</div>';
}

/* 把论文路线写进输入框：不替用户发送，他可能想补临床背景 */
function wbUsePaper(plan) {
  const ta = $('#wb-ta');
  if (!ta || !plan) return;
  const figs = (plan.figures || []).map((f, i) => (i + 1) + ') ' + f.chart + '（' + f.why + '）').join('；');
  const steps = (plan.workflow || []).map((s) => (s.order) + '. ' + s.label).join('；');
  ta.value = '我选择「' + plan.label + '」这条路线（匹配 ' + plan.fit_pct + '%）。'
    + '设计：' + plan.design + '；报告规范：' + (plan.guidelines || []).join('、') + '。'
    + '请按以下工作流逐步推进，每一步说明输入、关键参数与判定标准，并在出图步骤给出可直接用的图：'
    + steps + '。必需图表：' + figs + '。'
    + (plan.gaps && plan.gaps.length ? '已知缺口：' + plan.gaps.join('；') + '，请说明这些缺口会如何影响结论。' : '');
  WB.mode = '';
  const cnt = $('#wb-count');
  if (cnt) cnt.textContent = ta.value.length + ' / 2000';
  const go = $('#wb-go');
  if (go) go.disabled = false;
  ta.focus();
  // 防御式：部分精简运行时（老 WebView、无头环境）没有 scrollIntoView，
  // 不能因为它缺失就把已经写好的输入内容丢掉。
  if (typeof ta.scrollIntoView === 'function') {
    ta.scrollIntoView({ block: 'center', behavior: 'smooth' });
  }
}

function chatBindWorkbench() {
  // chatRender 会重建整个 hero，上一次的数据推荐需要重挂回去
  if (WB.lastRec) wbRenderRec();
  if (WB.paper) { wbRenderPaper(); } else { wbRenderTrace(); }
  if (WB.ms) wbRenderMs();
  if (WB.bf) wbRenderBf();
  wfRenderList();
  const ta = $('#wb-ta');
  const go = $('#wb-go');
  const cnt = $('#wb-count');
  if (!ta || !go) return;
  const attBox = $('#wb-attach');
  const sync = () => {
    cnt.textContent = ta.value.length + ' / 2000';
    const hasFile = !!Chat.attach || (Chat.images || []).length > 0;
    go.disabled = (!ta.value.trim() && !hasFile) || Chat.busy;
  };
  ta.addEventListener('input', sync);
  ta.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); go.click(); }
  });
  go.onclick = () => {
    // 不选模式就不加前缀：用户问什么就答什么，不要硬塞一套框架模板
    const mode = WB_MODES.find((x) => x.k === WB.mode) || null;
    let txt = ta.value.trim();
    if (!txt && (Chat.attach || (Chat.images || []).length)) {
      txt = '请阅读附件，提炼研究问题、方法学要点和可执行的研究方案。';
      ta.value = txt;
      sync();
    }
    if (!txt) return;
    if (!Chat.cfg || !Chat.cfg.ready) { chatShowConfig(); return; }
    const inp = $('#c-input');
    if (!inp) return;
    inp.value = mode ? mode.prefix + txt : txt;
    Chat.prompt = mode ? mode.prompt : '';
    chatSend();
  };
  $$('#c-scroll [data-wb]').forEach((b) => {
    b.onclick = () => {
      const keep = ta.value;
      // 再点一次同一个 = 取消选择，回到自由提问
      WB.mode = (WB.mode === b.dataset.wb) ? '' : b.dataset.wb;
      chatRender();                     // 重画着陆页，再回填已输入内容
      const t2 = $('#wb-ta');
      if (t2) { t2.value = keep; t2.dispatchEvent(new Event('input')); t2.focus(); }
    };
  });
  $$('#c-scroll [data-chip]').forEach((b) => {
    b.onclick = () => { ta.value = b.dataset.chip; sync(); ta.focus(); };
  });

  /* 附件与语音：输入区只放图标，不占文字位置 */
  const renderAtt = () => {
    if (!attBox) return;
    const bits = [];
    if (Chat.attach) {
      bits.push('<span class="wb-chipfile"><b>📄 ' + esc(Chat.attach.name) + '</b><span>' +
        Chat.attach.chars + ' 字</span><button data-wbrm="file" title="移除">×</button></span>');
    }
    (Chat.images || []).forEach((im, i) => {
      bits.push('<span class="wb-chipfile"><b>🖼 ' + esc(im.name || '图片') + '</b>' +
        '<button data-wbrm="img" data-i="' + i + '" title="移除">×</button></span>');
    });
    attBox.hidden = !bits.length;
    attBox.innerHTML = bits.join('');
    attBox.querySelectorAll('[data-wbrm]').forEach((x) => {
      x.onclick = () => {
        if (x.dataset.wbrm === 'file') Chat.attach = null;
        else (Chat.images || []).splice(parseInt(x.dataset.i, 10), 1);
        renderAtt(); sync(); chatRenderFootHint();
      };
    });
  };

  const file = $('#wb-file');
  if (file) file.onchange = async () => {
    const f = file.files && file.files[0];
    if (!f) return;
    if (/^image\//.test(f.type)) {
      chatAddShot(f);
      renderAtt(); sync();
      toast('已添加图片：' + f.name);
    } else {
      const fd = new FormData();
      fd.append('file', f);
      try {
        const res = await fetch('/api/chat/attach', { method: 'POST', body: fd });
        const d = await res.json();
        if (!res.ok || d.ok === false) throw new Error(d.detail || d.error || '解析失败');
        Chat.attach = { name: d.name, chars: d.chars, text: d.text };
        renderAtt(); sync(); chatRenderFootHint();
        toast('已添加附件：' + d.name + '（' + d.chars + ' 字）');
        // 表格类附件顺带跑一次确定性画像：用户传数据的目的通常是「想发文章」，
        // 与其让他描述数据，不如直接把「这批数据能做什么」摊开给他挑。
        if (/\.(csv|xlsx|xls)$/i.test(f.name)) wbRecommendFromFile(f);
      } catch (err) { toast('附件失败：' + err.message, true); }
    }
    file.value = '';
  };

  const mic = $('#wb-mic');
  if (mic) {
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) {
      mic.onclick = () => toast('当前浏览器不支持语音输入，请用 Edge/Chrome', true);
    } else {
      let rec = null;
      mic.onclick = () => {
        if (rec) { try { rec.stop(); } catch (e) { /* 忽略 */ } return; }
        rec = new SR();
        rec.lang = 'zh-CN';
        rec.interimResults = true;
        rec.continuous = false;
        let base = ta.value;
        mic.classList.add('on');
        rec.onresult = (ev) => {
          let txt = '';
          for (let i = ev.resultIndex; i < ev.results.length; i++) txt += ev.results[i][0].transcript;
          ta.value = (base ? base + ' ' : '') + txt;
          sync();
        };
        rec.onerror = (ev) => toast('语音识别失败：' + (ev.error || '未知'), true);
        rec.onend = () => { rec = null; mic.classList.remove('on'); ta.focus(); };
        rec.start();
      };
    }
  }

  renderAtt();
  sync();
}

function chatRender() {
  const list = $('#c-list');
  if (list) {
    const rows = Chat.sessions.slice().sort((a, b) => (b.ts || 0) - (a.ts || 0));
    list.innerHTML = rows.length
      ? rows.map((s) => '<button class="chatitem' + (s.id === Chat.sid ? ' on' : '')
        + '" data-sid="' + esc(s.id) + '"><b>' + esc(s.title || '新对话') + '</b>'
        + '<span>' + new Date(s.ts || Date.now()).toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
        + '</span></button>').join('')
      : '<div class="chatempty-side">' + chatBoxArt() + '<span>暂无对话历史</span></div>';
  }

  const tabs = $('#c-tabs');
  if (tabs) {
    tabs.innerHTML = CHAT_TABS.map((t) => '<button class="chattab' + (Chat.tab === t.k ? ' on' : '')
      + '" data-tab="' + t.k + '">' + esc(t.cn) + '</button>').join('');
  }

  const user = $('#c-user');
  if (user) {
    const today = new Date().toLocaleDateString('zh-CN');
    user.innerHTML = '<div class="chatuser-row">'
      + '<div class="avatar">医</div>'
      + '<div><b>本地模式</b><span>' + esc(today) + ' · 不上传数据</span></div>'
      + '<button class="btn sm ghost" id="c-cfg" title="模型配置">⚙</button></div>';
    const cfgBtn = $('#c-cfg');
    if (cfgBtn) cfgBtn.onclick = chatShowConfig;
  }

  const scroll = $('#c-scroll');
  if (scroll) {
    if (!Chat.msgs.length) {
      scroll.innerHTML = workbenchHero();
    } else {
      scroll.innerHTML = Chat.msgs.map((m, i) => chatMsgHtml(m, i)).join('');
    }
    scroll.scrollTop = scroll.scrollHeight;
  }

  // 工作台着陆页不需要对话页签与输入条；一旦有消息就恢复
  const top = document.querySelector('.chattop');
  if (top) top.style.display = Chat.msgs.length ? '' : 'none';
  const composer = document.querySelector('.chatcomposer');
  if (composer) composer.style.display = Chat.msgs.length ? '' : 'none';

  chatPaintPrompt();
  chatPaintModel();
  chatRenderFootHint();
  chatBindControls();

  chatBindWorkbench();

  $$('#c-scroll .herotip').forEach((b) => {
    b.onclick = () => { const inp = $('#c-input'); if (inp) { inp.value = b.dataset.tip; chatGrow(); inp.focus(); } };
  });
  $$('#c-scroll [data-copy]').forEach((b) => {
    b.onclick = () => {
      const m = Chat.msgs[parseInt(b.dataset.copy, 10)];
      if (!m) return;
      if (navigator.clipboard) navigator.clipboard.writeText(m.content).then(() => toast('已复制'))
        .catch(() => toast('复制失败', true));
    };
  });
  $$('#c-scroll [data-regen]').forEach((b) => {
    b.onclick = () => chatRegenerate(parseInt(b.dataset.regen, 10));
  });

  // 工作台扩展（分组、搜索、分享、自定义模型）在每次重绘后同步一次状态
  if (window.WbExt) { try { WbExt.afterRender(); } catch (e) { console.warn('[wbx] afterRender', e); } }
}

/* 轻量 markdown：只处理代码块、行内代码、加粗、列表与换行。
 * 不引 marked：一个 CDN 依赖换不来多少收益，还得处理 sanitize。 */
function chatMd(text) {
  const blocks = String(text || '').split(/```/);
  return blocks.map((seg, i) => {
    if (i % 2 === 1) {
      const body = seg.replace(/^[a-zA-Z0-9]*\n/, '');
      return '<pre class="code">' + esc(body) + '</pre>';
    }
    return esc(seg)
      .replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>')
      .replace(/`([^`]+)`/g, '<code>$1</code>')
      .replace(/^(\s*)[-*]\s+/gm, '$1· ')
      .replace(/\n/g, '<br>');
  }).join('');
}

function chatMsgHtml(m, i) {
  if (m.role === 'user') {
    const shot = m.shots
      ? '<div class="shotchip">🖼 已附 ' + m.shots + ' 张截图（诊断用，图片本身不存本地）</div>' : '';
    return '<div class="msg user"><div class="bubble">' + chatMd(m.content) + shot + '</div></div>';
  }
  const p = PROMPT_TITLE(m.prompt);
  return '<div class="msg ai"><div class="who">' + (p ? esc(p) : '助手')
    + (m.streaming ? '<i class="dot"></i>' : '') + '</div>'
    + '<div class="bubble">' + (m.content ? chatMd(m.content) : '<span class="typing">思考中…</span>') + '</div>'
    + (m.streaming ? '' : '<div class="acts">'
      + '<button data-copy="' + i + '">复制</button>'
      + '<button data-regen="' + i + '">重新生成</button></div>')
    + '</div>';
}

function PROMPT_TITLE(key) {
  if (!key || !Chat.cfg) return '';
  const p = (Chat.cfg.prompts || []).find((x) => x.key === key);
  return p ? p.title : '';
}

function chatBoxArt() {
  return '<svg viewBox="0 0 120 96" class="boxart" aria-hidden="true">'
    + '<path d="M24 38h30v34H24z" fill="#f1f4fa" stroke="#dfe5ef"/>'
    + '<path d="M30 30h28l10 8H40z" fill="#f7f9fd" stroke="#dfe5ef"/>'
    + '<path d="M54 44h34v28H54z" fill="#fff" stroke="#dfe5ef"/>'
    + '<path d="M54 44l17-10 17 10-17 10z" fill="#f6f8fc" stroke="#dfe5ef"/>'
    + '<path d="M54 44l17 10 17-10" fill="none" stroke="#e6ebf4"/>'
    + '<path d="M71 54v18" stroke="#e6ebf4"/>'
    + '</svg>';
}

/* ---------------- 提示词 / 模型 / 附件 ---------------- */
function chatPaintPrompt() {
  const label = $('#c-prompt-label');
  if (!label) return;
  const p = (Chat.cfg && Chat.cfg.prompts || []).find((x) => x.key === Chat.prompt);
  label.textContent = p ? p.title : '选择快捷提示词';
  label.className = p ? 'on' : '';
  const inp = $('#c-input');
  if (inp) inp.placeholder = p && p.ask ? p.ask : '描述问题，或直接 Ctrl+V 粘贴截图…';
}

function chatPaintModel() {
  const sel = $('#c-model');
  if (!sel || !Chat.cfg) return;
  const models = Chat.cfg.models || [];
  if (!models.length) {
    sel.innerHTML = '<option value="">未连接模型</option>';
    sel.classList.add('bad');
  } else {
    sel.classList.remove('bad');
    sel.innerHTML = models.map((m) => '<option value="' + esc(m) + '"'
      + (m === Chat.model ? ' selected' : '') + '>' + esc(m) + '</option>').join('');
  }
  const ep = $('#c-endpoint');
  if (ep) {
    // 云服务商不是"本地端点"，标签按 base_url 判断，别写在公网上却提示本地
    const local = /127\.0\.0\.1|localhost|\[::1\]|10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\./.test(Chat.cfg.base_url || '');
    ep.textContent = Chat.cfg.ready ? ((local ? '本地端点 ' : '云端点 ') + Chat.cfg.base_url) : '未连接';
  }
}

async function chatLoadConfig() {
  try {
    Chat.cfg = await api('/api/chat/config');
    if (!Chat.providers) {
      try { Chat.providers = await api('/api/chat/providers'); } catch (e) { Chat.providers = null; }
    }
    Chat.model = Chat.cfg.default_model || (Chat.cfg.models || [])[0] || '';
    chatPaintModel();
    chatPaintPrompt();
    chatRenderFootHint();
  } catch (e) {
    toast('助手配置读取失败：' + e.message, true);
  }
}

function chatRenderFootHint() {
  const foot = $('#c-foot');
  if (!foot || !Chat.cfg) return;
  if (Chat.cfg.ready) {
    foot.innerHTML = Chat.attach
      ? '<span class="attachchip">📎 ' + esc(Chat.attach.name) + ' · ' + Chat.attach.chars + ' 字'
        + '<button id="c-attach-x" title="移除">×</button></span>'
      : '<span class="hint">回答仅供研究参考，文献与数字请回原文核对；对话只存本机浏览器。</span>';
  } else {
    foot.innerHTML = '<span class="hint warn">' + esc(Chat.cfg.hint || '未连接本地大模型')
      + ' <button class="linkbtn" id="c-cfg2">看配置</button></span>';
    const b = $('#c-cfg2');
    if (b) b.onclick = chatShowConfig;
    return;
  }
  const x = $('#c-attach-x');
  if (x) x.onclick = () => { Chat.attach = null; chatRenderFootHint(); };
}

function chatShowConfig() {
  const c = Chat.cfg || {};
  const pv = c.provider || {};
  const pack = Chat.providers || {};
  const list = pack.providers || [];
  const curId = pv.provider || pack.default || 'deepseek';
  const cur = list.filter((x) => x.id === curId)[0] || list[0] || {};
  const models = cur.models || [];
  const keyPh = pv.has_key ? '已设置，保留原地址时可留空' : '粘贴该服务商的 API Key';

  const head = ''
    + '<div class="row spread" style="align-items:center">'
    + '<b>连接大模型</b>'
    + (c.ready ? '<span class="chip ok">已连接 · ' + (c.models || []).length + ' 个模型</span>'
      : '<span class="chip warn">未连接</span>') + '</div>'
    + '<div class="sub" style="margin-top:6px">当前端点 <span class="mono">'
    + esc(c.base_url || '—') + '</span>' + (c.is_local ? '<span class="chip ok" style="margin-left:6px">本机</span>'
      : '<span class="chip warn" style="margin-left:6px">公网</span>') + '</div>';

  const form = ''
    + '<div class="kv" style="margin-top:10px">'
    + '<div class="k">服务商</div><div><select class="input" id="cfg-prov" style="width:100%">'
    + list.map((x) => '<option value="' + esc(x.id) + '"' + (x.id === curId ? ' selected' : '') + '>'
      + esc(x.name) + '</option>').join('')
    + '</select></div>'
    + '<div class="k">端点</div><div><input class="input" id="cfg-base" style="width:100%" value="'
    + esc(pv.base_url || cur.base_url || '') + '" placeholder="https://…/v1"></div>'
    + '<div class="k">模型</div><div><input class="input" id="cfg-model" style="width:100%" value="'
    + esc(pv.model || models[0] || '') + '" list="cfg-models" placeholder="可从下拉选，也可手填">'
    + '<datalist id="cfg-models">' + models.map((m) => '<option value="' + esc(m) + '">').join('') + '</datalist></div>'
    + '<div class="k">API Key</div><div><input class="input" id="cfg-key" type="password" autocomplete="off" style="width:100%" placeholder="'
    + esc(keyPh) + '"></div>'
    + '</div>'
    + (cur.note ? '<div class="hint" style="margin-top:6px">' + esc(cur.note) + '</div>' : '')
    + '<div class="row" style="margin-top:10px">'
    + '<button class="btn sm primary" id="cfg-save">保存并测试</button>'
    + '<button class="btn sm" id="cfg-test">测试连接</button>'
    + (cur.key_url ? '<a class="btn sm ghost" target="_blank" rel="noopener" href="' + esc(cur.key_url) + '">去申请 Key</a>' : '')
    + '</div>'
    + '<div class="hint" style="margin-top:8px">平台密钥由服务端保护，更换地址时需重新填写。</div>';

  const warn = ''
    + '<div class="note warn" style="margin-top:10px"><b>数据出境提醒</b>'
    + '<div class="sub" style="margin-top:4px">选公网服务商时，对话内容会离开本机。'
    + '含患者身份、住院号、影像原图的内容不要粘进来；组学/统计结果发出去前先脱敏。</div></div>';

  const r = c.recommend;
  const rec = r ? ''
    + '<details style="margin-top:12px"><summary class="sub" style="cursor:pointer">本机 8×910B 部署建议（点开）</summary>'
    + '<div class="sub" style="margin-top:6px">' + esc(r.hardware) + '：推荐 <b>' + esc(r.primary.model)
    + '</b>，TP=' + r.primary.tp + '。' + esc(r.primary.why) + '</div>'
    + '<div class="codeblock" style="margin-top:8px" id="cfg-cmd">' + esc(r.commands.join('\n')) + '</div>'
    + '<div class="row" style="margin-top:6px"><button class="btn sm" id="cfg-copy">复制命令</button></div>'
    + '</details>' : '';

  const html = '<div class="card" style="margin:0">' + head + form + warn + rec + '</div>';

  chatModal(html, () => {
    const sel = $('#cfg-prov');
    if (sel) sel.onchange = () => {
      const x = (pack.providers || []).filter((v) => v.id === sel.value)[0] || {};
      const b = $('#cfg-base'), m = $('#cfg-model'), dl = $('#cfg-models');
      if ($('#cfg-key')) $('#cfg-key').value = '';
      if (b) b.value = x.base_url || '';
      if (m) m.value = (x.models || [])[0] || '';
      if (dl) dl.innerHTML = (x.models || []).map((v) => '<option value="' + esc(v) + '">').join('');
    };

    const doSave = async () => {
      const body = {
        provider: ($('#cfg-prov') || {}).value || '',
        base_url: ($('#cfg-base') || {}).value || '',
        model: ($('#cfg-model') || {}).value || '',
      };
      const k = (($('#cfg-key') || {}).value || '').trim();
      if (k) body.api_key = k;
      const btn = $('#cfg-save');
      if (btn) { btn.disabled = true; btn.textContent = '保存中…'; }
      try {
        const res = await fetch('/api/chat/settings', {
          method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
        });
        const data = await res.json();
        await chatLoadConfig();
        toast(data.ready ? '已连接，可用模型 ' + (data.models || []).length + ' 个'
          : '已保存，但连接失败：' + (data.error || '未知原因'), !data.ready);
        chatShowConfig();
      } catch (e) {
        toast('保存失败：' + e.message, true);
      } finally {
        if (btn) { btn.disabled = false; btn.textContent = '保存并测试'; }
      }
    };

    const sb = $('#cfg-save');
    if (sb) sb.onclick = doSave;
    const tb = $('#cfg-test');
    if (tb) tb.onclick = async () => {
      tb.disabled = true;
      try {
        const d = await (await fetch('/api/chat/settings/test', { method: 'POST' })).json();
        toast(d.ready ? '连通，模型 ' + (d.models || []).join('、') : '连不通：' + (d.error || '未知'), !d.ready);
        await chatLoadConfig();
      } finally { tb.disabled = false; }
    };
    const cp = $('#cfg-copy');
    if (cp) cp.onclick = () => {
      const txt = ($('#cfg-cmd') || {}).textContent || '';
      navigator.clipboard.writeText(txt).then(() => toast('命令已复制'), () => toast('复制失败，手动选中即可', true));
    };
  });
}

function chatModal(html, after) {
  let mask = $('#c-modal');
  if (!mask) {
    mask = document.createElement('div');
    mask.id = 'c-modal';
    mask.className = 'cmodal';
    document.body.appendChild(mask);
    mask.addEventListener('click', (e) => { if (e.target === mask) mask.remove(); });
  }
  mask.innerHTML = '<div class="cmodal-box">' + html
    + '<button class="cmodal-x" id="c-modal-x">×</button></div>';
  $('#c-modal-x').onclick = () => mask.remove();
  if (after) after();
}

/* ---------------- 发送与流式 ---------------- */
function chatGrow() {
  const t = $('#c-input');
  if (!t) return;
  t.style.height = 'auto';
  t.style.height = Math.min(160, t.scrollHeight) + 'px';
}

async function chatSend() {
  const inp = $('#c-input');
  if (!inp || Chat.busy) return;
  let text = inp.value.trim();
  if (!text && (Chat.images || []).length) text = '这张截图里 kunai-npu 没跑通，请判断问题出在哪一层并给修复步骤。';
  if (!text) { toast('先写点什么，或粘贴一张截图', true); return; }
  if (!Chat.cfg || !Chat.cfg.ready) { chatShowConfig(); return; }

  inp.value = '';
  chatGrow();
  const shots = (Chat.images || []).slice();
  const msg = { role: 'user', content: text, ts: Date.now(), prompt: Chat.prompt, shots: shots.length };
  Chat.msgs.push(msg);
  const ai = { role: 'assistant', content: '', ts: Date.now(), prompt: Chat.prompt, streaming: true };
  Chat.msgs.push(ai);
  Chat.busy = true;
  Chat.images = [];
  chatRender();
  chatBusyUi(true);

  // 对话中自动识别研究标签并推一篇相关论文。
  // 不阻塞主对话：这个请求失败了不该影响用户拿到回答。
  chatDetectAndPush(text);

  const history = Chat.msgs.slice(0, -1).map((m) => ({ role: m.role, content: m.content }));
  Chat.ctrl = new AbortController();
  try {
    const res = await fetch('/api/chat/stream', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        messages: history,
        prompt_key: msg.prompt || null,
        model: Chat.model || null,
        attachment: Chat.attach ? ('【' + Chat.attach.name + '】\n' + Chat.attach.text) : null,
        images: shots,
        diagnostics: shots.length > 0,
        // 自定义模型：单次覆盖端点 / 密钥 / 协议，不改全局配置
        ...(window.WbExt ? WbExt.modelOverride() : {}),
      }),
      signal: Chat.ctrl.signal,
    });
    if (!res.ok) {
      const detail = await res.json().catch(() => ({ detail: res.statusText }));
      if (typeof window.kunaiPaywall === 'function') window.kunaiPaywall(res, detail.detail);
      throw new Error(detail.detail || res.statusText);
    }
    await chatReadStream(res, ai);
  } catch (e) {
    if (e.name === 'AbortError') {
      ai.content = (ai.content || '') + '\n\n（已停止）';
    } else {
      ai.content = (ai.content || '') + (ai.content ? '\n\n' : '') + '**出错：** ' + e.message;
    }
  } finally {
    ai.streaming = false;
    Chat.busy = false;
    Chat.ctrl = null;
    chatSave();
    chatRender();
    chatBusyUi(false);
  }
}

async function chatReadStream(res, ai) {
  const reader = res.body.getReader();
  const dec = new TextDecoder('utf-8');
  let buf = '';
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    const parts = buf.split('\n\n');
    buf = parts.pop() || '';
    for (const chunk of parts) {
      const line = chunk.split('\n').find((l) => l.startsWith('data:'));
      if (!line) continue;
      let evt;
      try { evt = JSON.parse(line.slice(5).trim()); } catch (e) { continue; }
      if (evt.delta) {
        ai.content += evt.delta;
        chatPaintStreaming(ai);
      }
      if (evt.error) {
        ai.content += (ai.content ? '\n\n' : '') + '**出错：** ' + evt.error;
        chatPaintStreaming(ai);
      }
      if (evt.done) return;
    }
  }
}

/* 流式时只刷新最后一条气泡，避免整页重绘导致滚动位置跳动 */
function chatPaintStreaming(ai) {
  const scroll = $('#c-scroll');
  if (!scroll) return;
  const nodes = scroll.querySelectorAll('.msg.ai');
  const last = nodes[nodes.length - 1];
  if (!last) return;
  const bubble = last.querySelector('.bubble');
  if (bubble) bubble.innerHTML = chatMd(ai.content || '');
  scroll.scrollTop = scroll.scrollHeight;
}

function chatBusyUi(busy) {
  const btn = $('#c-send');
  if (!btn) return;
  btn.classList.toggle('stop', busy);
  btn.textContent = busy ? '■' : '↑';
  btn.title = busy ? '停止生成' : '发送';
  const inp = $('#c-input');
  if (inp) inp.disabled = false;
}

function chatStop() {
  if (Chat.ctrl) Chat.ctrl.abort();
}

function chatRegenerate(idx) {
  const target = Chat.msgs[idx];
  if (!target || target.role !== 'assistant' || Chat.busy) return;
  // 找到它前面最近的一条用户消息，作为重发的输入
  let ui = idx - 1;
  while (ui >= 0 && Chat.msgs[ui].role !== 'user') ui--;
  if (ui < 0) return;
  const text = Chat.msgs[ui].content;
  Chat.msgs = Chat.msgs.slice(0, ui);
  const inp = $('#c-input');
  if (inp) inp.value = text;
  chatSend();
}

/* ---------------- 事件绑定 ----------------
 * 分两层：委托绑在 view 上（页面切走再回来只需重设一次），控件级绑定
 * 在每次 chatRender 之后重新执行 —— 因为重绘会换掉按钮与输入框的引用，
 * 复用旧引用会点不动。 */
function chatBindDelegate(view) {
  view.onclick = (e) => {
    const tab = e.target.closest('[data-tab]');
    if (tab) { Chat.tab = tab.dataset.tab; chatRender(); return; }
    const item = e.target.closest('[data-sid]');
    if (item) { chatOpenSession(item.dataset.sid); return; }
    if (e.target.closest('#c-prompt-btn')) { chatTogglePrompt(); return; }
    if (e.target.closest('#c-tools')) { chatToggleTools(); return; }
    if (!e.target.closest('.cpick') && !e.target.closest('#c-prompt-btn')) chatClosePop();
  };
}

function chatBindControls() {
  const send = $('#c-send');
  if (send) send.onclick = () => { if (Chat.busy) chatStop(); else chatSend(); };

  const inp = $('#c-input');
  if (inp) {
    inp.addEventListener('input', chatGrow);
    inp.onkeydown = (e) => {
      if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); chatSend(); }
    };
  }

  const nb = $('#c-new');
  if (nb) nb.onclick = () => { chatNewSession(true); const i = $('#c-input'); if (i) i.focus(); };

  const clr = $('#c-clear');
  if (clr) clr.onclick = () => {
    if (!Chat.msgs.length) return;
    if (!confirm('清空当前对话？记录只在浏览器里，清掉无法恢复。')) return;
    Chat.msgs = [];
    chatSave();
    chatRender();
  };

  const model = $('#c-model');
  if (model) model.onchange = () => { Chat.model = model.value; };

  const file = $('#c-file');
  if (file) file.onchange = async () => {
    const f = file.files && file.files[0];
    if (!f) return;
    if (/^image\//.test(f.type)) { chatAddShot(f); file.value = ''; return; }
    const fd = new FormData();
    fd.append('file', f);
    try {
      const res = await fetch('/api/chat/attach', { method: 'POST', body: fd });
      const d = await res.json();
      if (!res.ok || d.ok === false) throw new Error(d.detail || d.error || '解析失败');
      Chat.attach = { name: d.name, chars: d.chars, text: d.text };
      chatRenderFootHint();
      toast('已添加附件：' + d.name);
    } catch (err) { toast('附件失败：' + err.message, true); }
  };
}

/* ---------------- 截图：粘贴 / 选择 / 缩略图 ---------------- */
const SHOT_MAX = 4;
const SHOT_BYTES = 3.5 * 1024 * 1024;      // 转 base64 后约 4.6MB，留点余量

function chatAddShot(file) {
  Chat.images = Chat.images || [];
  if (Chat.images.length >= SHOT_MAX) { toast('最多 ' + SHOT_MAX + ' 张截图', true); return; }
  if (file.size > SHOT_BYTES) { toast('截图太大（>' + Math.round(SHOT_BYTES / 1024 / 1024) + 'MB），只截出错区域', true); return; }
  const fr = new FileReader();
  fr.onload = () => {
    Chat.images.push({ name: file.name || '截图', data: String(fr.result) });
    chatRenderShots();
  };
  fr.onerror = () => toast('截图读取失败', true);
  fr.readAsDataURL(file);
}

function chatRenderShots() {
  const box = $('#c-thumbs');
  if (!box) return;
  const list = Chat.images || [];
  box.innerHTML = list.length
    ? list.map((im, i) => '<span class="shot"><img src="' + im.data + '" alt=""><i data-shot="' + i + '" title="移除">×</i></span>').join('')
      + '<span class="shot-note">将随消息发送，并自动附带服务端自检信息</span>'
    : '';
}

function chatBindShots(view) {
  const ta = $('#c-input');
  if (ta) {
    ta.addEventListener('paste', (e) => {
      const items = (e.clipboardData && e.clipboardData.items) || [];
      let got = false;
      for (const it of items) {
        if (it.kind === 'file' && /^image\//.test(it.type)) {
          const f = it.getAsFile();
          if (f) { chatAddShot(f); got = true; }
        }
      }
      if (got) e.preventDefault();     // 只拦图片，文字照常粘贴
    });
  }
  const box = $('#c-thumbs');
  if (box) {
    box.onclick = (e) => {
      const b = e.target.closest('[data-shot]');
      if (!b) return;
      Chat.images.splice(+b.dataset.shot, 1);
      chatRenderShots();
    };
  }
}

/* 快捷提示词下拉：自定义浮层而不是 <select>，因为要显示每条的一句话说明 */
function chatTogglePrompt() {
  const btn = $('#c-prompt-btn');
  if (!btn) return;
  if ($('.cpick')) { chatClosePop(); return; }
  const groups = CHAT_TABS.find((t) => t.k === Chat.tab);
  const keys = groups && groups.keys;
  const all = (Chat.cfg && Chat.cfg.prompts) || [];
  const list = keys ? all.filter((p) => keys.includes(p.key)) : all;
  const box = document.createElement('div');
  box.className = 'cpick';
  box.innerHTML = '<div class="cpick-h">' + (groups && groups.k !== 'chat' ? esc(groups.cn) : '全部提示词')
    + '<span>' + list.length + ' 条</span></div>'
    + list.map((p) => '<button class="cpick-i' + (p.key === Chat.prompt ? ' on' : '')
      + '" data-pkey="' + esc(p.key) + '"><b>' + esc(p.title) + '</b>'
      + '<span>' + esc(p.hint) + '</span></button>').join('')
    + '<button class="cpick-i clear" data-pkey=""><b>不使用提示词</b><span>自由提问</span></button>';
  btn.parentNode.insertBefore(box, btn.nextSibling);
  $$('.cpick-i', box).forEach((b) => {
    b.onclick = () => {
      Chat.prompt = b.dataset.pkey || '';
      chatClosePop();
      chatPaintPrompt();
      const inp = $('#c-input');
      if (inp) inp.focus();
    };
  });
}

function chatToggleTools() {
  if ($('.ctools')) { chatClosePop(); return; }
  const btn = $('#c-tools');
  if (!btn) return;
  const row = ([href, name, desc]) => '<a class="cpick-i" href="' + href + '">'
    + '<b>' + esc(name) + '</b><span>' + esc(desc) + '</span></a>';
  const box = document.createElement('div');
  box.className = 'cpick ctools';
  box.innerHTML = '<div class="cpick-h">站内工具<span>跳转后当前问题不会带过去</span></div>'
    + '<div class="cpick-g">通用</div>'
    + CHAT_TOOLS.map(row).join('')
    + '<div class="cpick-g">中医药 · 专科</div>'
    + CHAT_TOOLS_SPECIALTY.map(row).join('')
    + '<div id="ct-tcm"><div class="cpick-g">中医药工具</div>'
    + '<div class="cpick-h" style="border:0;padding:2px 8px">读取中…</div></div>';
  btn.parentNode.insertBefore(box, btn.nextSibling);
  chatLoadTcmTools($('#ct-tcm'));
}

/* 中医药工具从 /api/tcm/tools 取：**能不能点开由后端 entry 决定**。
 * 前端不再维护一份「中医药有哪些场景」的副本——副本一定会过期，
 * 过期后用户点进去看到「未知页面」，就再也不信这一栏。 */
async function chatLoadTcmTools(host) {
  if (!host) return;
  let d = Chat.tcmTools;
  if (!d) {
    try {
      const r = await fetch('/api/tcm/tools');
      d = r.ok ? await r.json() : null;
    } catch (e) { d = null; }
    if (!d || !d.ok) {
      host.innerHTML = '<div class="cpick-g">中医药工具</div>'
        + '<div class="cpick-h" style="border:0;padding:2px 8px">清单读取失败，'
        + '<a href="#/tcm">打开能力总览</a></div>';
      return;
    }
    Chat.tcmTools = d;
  }
  const all = d.runnable || [];
  const cls = { ready: 'ok', partial: 'warn' };
  host.innerHTML = '<div class="cpick-g">中医药工具</div>'
    + all.slice(0, CHAT_TCM_PREVIEW).map((x) => '<a class="cpick-i" href="' + esc(x.entry) + '">'
      + '<b>' + esc(x.label) + ' <span class="wbx-tag ' + (cls[x.status] || '') + '">'
      + esc(x.status_label) + '</span></b><span>' + esc(x.note) + '</span></a>').join('')
    + '<button class="cpick-i" id="ct-tcm-all"><b>全部 ' + all.length + ' 个工具 →</b>'
    + '<span>资源抽屉里按能力域分组，含 ' + ((d.pending || []).length) + ' 个待建项</span></button>';
  const allBtn = $('#ct-tcm-all');
  if (allBtn) {
    allBtn.onclick = () => {
      chatClosePop();
      if (window.WbExt) WbExt.openDrawer('tcm');
    };
  }
}

function chatClosePop() {
  $$('.cpick').forEach((x) => x.remove());
}


/* 对话 → 研究标签 → 推一篇论文。
 *
 * 为什么静默失败：这是"锦上添花"的能力，推送接口挂了不该让聊天报错。
 * 但成功时**必须给用户一个可见的入口**——悄悄推了没人看等于没推。
 */
async function chatDetectAndPush(text) {
  if (!text || text.length < 8) return;
  try {
    const res = await fetch('/api/feed/detect?text=' + encodeURIComponent(text.slice(0, 1200)),
      { method: 'POST', credentials: 'same-origin' });
    if (!res.ok) return;
    const d = await res.json();
    if (!d || !d.pushed || !d.pushed.length) return;
    const p = d.pushed[0];
    const host = document.getElementById('c-c-push');
    if (host) host.remove();
    const bar = document.createElement('div');
    bar.id = 'c-c-push';
    bar.className = 'chat-push';
    bar.innerHTML = '<span class="cp-ico">📄</span>'
      + '<span class="cp-t">按「' + String(p.tag || '').replace(/</g, '&lt;')
      + '」为这篇推了一篇论文：<b>' + String(p.title || '').slice(0, 48).replace(/</g, '&lt;')
      + '</b></span>'
      + '<a class="cp-a" href="#/feed">去看看</a>'
      + '<button class="cp-x" title="关闭">×</button>';
    const scroll = document.getElementById('c-scroll');
    if (scroll) scroll.appendChild(bar);
    else document.body.appendChild(bar);
    bar.querySelector('.cp-x').onclick = () => bar.remove();
  } catch (e) { /* 静默 */ }
}
