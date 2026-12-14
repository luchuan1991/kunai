/* 页面：首页 / 能力线 / 统计（Zstats 风格）/ 运行器 / 缺口 / 助手 / 代码 / 运行记录 */
'use strict';

const LINE_META = {
  stats: { desc: '基线表、差异检验、回归、生存、预测模型、PSM、Meta' },
  ml: { desc: '划分、特征、训练、评价、解释、融合、网格搜索' },
  dl: { desc: '图像分类、推理、特征、热力图、U-Net 分割' },
  llm: { desc: '评测集与基线、配对检验、人工一致性、伦理披露' },
  kg: { desc: '建图 / 体检 / 查询 / GraphRAG / 评测' },
  radiomics: { desc: '组学流水线、单例特征、瘤周环、生境分区' },
  omics: { desc: '差异表达、WGCNA、签名、富集、反卷积' },
  tcm: { desc: '舌象、脉波、证候、体质、舌面融合' },
  causal: { desc: 'IPTW、DiD、IV、孟德尔随机化、中介' },
  uncertainty: { desc: '校准、保形预测、风险-覆盖率' },
  longitudinal: { desc: '混合模型、GEE、轨迹、ITS' },
  dynamic: { desc: '患者-次面板、时间验证、动态 AUC' },
  spectra: { desc: '光谱预处理、PLSR、色度' },
  drug: { desc: '相似性、网络药理、配伍、QSAR、分子图' },
  viz: { desc: '拼图、桑基、瀑布、热图、雨云、KM' },
  solutions: { desc: '研究设计 / 方案规格 / 体检 / 执行 / 汇总' },
  agent: { desc: '智能体论文流水线：任务集 → 工具 → 轨迹 → 评测 → 消融 → 复现' },
  serving: { desc: '环境快照 / 产物清单 / 素材体检 / 复现包 / 本地服务' },
  gap: { desc: 'G1–G13 论文复现缺口' },
};

/* 临床统计左栏的短名。
 * 原来靠 desc 截前 16 字，结果出现「多样本秩和检验：数据探索 + K…」这种半截名。
 * 这里按命令名给一一对应的短名（≤8 字），缩写优先；左栏宽度约 200px，
 * 12 字以内都能完整显示，超过就得靠悬停看全称。 */
const STATS_SHORT = {
  // 基础统计
  describe: '统计描述', table1: '基线表', three_line: '三线表',
  quant: '定量批量比较', batch: '分组批量比较', merge: '数据集合并',
  standardize: '率标准化', rates: '率的比较', rank: '多组秩和',
  // 差异检验
  test: '假设检验', change: '试验差值', prepost: '前后差值',
  // 回归与相关
  linear: '线性回归', logistic: 'Logistic 回归', uni_multivar: '单/多因素回归',
  multimodel: '多模型递进', adjust_cov: '协变量调整',
  logistic_reg: 'Logistic 三型', logistic_adjust: 'Logistic 校正',
  linear_adjust: '线性校正',
  correlate: '相关矩阵',
  // 生存分析
  survival: '生存一键分析', km: 'KM 曲线', cox_reg: 'Cox 回归',
  cox_adjust: 'Cox 校正', zph: 'PH 假设检验', cox_tv: '时依 Cox',
  cox_count: '计数过程 Cox', cox_strata: '分层 Cox',
  competing: '竞争风险', surveval: '生存模型评价',
  cg_ph: '竞争风险 PH',
  // 诊断与预测
  prediction: '预测模型评价', nomogram: '列线图',
  nomogram_ex: '增强列线图', nomogram_cox: 'Cox 列线图',
  pred_flow: '预测全流程', cox_pred_flow: 'Cox 全流程',
  pred_split: '数据拆分', sets_cmp: '训练验证比较', screen: '变量初筛',
  pred_fit: 'Logistic 建模', pred_val: '模型验证',
  cox_pred_fit: 'Cox 建模', cox_pred_val: 'Cox 验证',
  calibration: '校准度', nri: 'NRI / IDI',
  // 倾向性评分
  psm: 'PSM 匹配', psm_flow: 'PSM 全流程', psm_reg: 'PSM 后回归',
  psm_surv: 'PSM 后生存', psm_km: 'PSM 前后 KM',
  // 中介 / 亚组 / 趋势
  mediation: '中介分析', subgroup: '亚组森林图', trend: '趋势与 RCS',
  threshold: '阈值效应', forest: '回归森林图', scatter: '相关散点图',
  // Meta
  meta: 'Meta 分析', meta_bias: '发表偏倚', meta_sens: '敏感性分析',
  nma: '网状 Meta',
  // 样本量与信效度
  samplesize: '样本量', reliability: '信效度', scale: '量表分析',
  survey: '复杂抽样', radv: 'R 进阶方法', multinom: '多分类回归',
  // 其余
  mixed: '混合效应模型', trajectory: '轨迹 LCGA', gbd: '公共数据库',
  poisson: 'Poisson 回归', cluster: '聚类分析', discriminant: '判别分析',
  pca: '主成分分析', diagnostic: '诊断试验', agreement: '一致性',
  missing: '缺失与插补', outlier: '异常值', dataops: '数据框操作',
  viz: '出版图形', lifetable: '寿命表', penalized: '惩罚回归',
  vselect: '变量四步筛', g13_rct: '前瞻设计', '前瞻性验证设计': '前瞻设计',
  // 补齐原来靠 desc 截断的入口；R 实现在列表里另挂一个 R 标记，短名里不再写「(R)」
  mi: '多重插补', winsor: '缩尾处理', dca: 'DCA 决策曲线', auc_compare: 'AUC 比较',
  internal_val: '内部验证', ptrend: 'P for trend',
  rmice: '多重插补', rtable1: '基线表', rsurvey: '抽样描述', rlogistic: 'Logistic 回归',
  rsvyglm: '加权回归', rcox: 'Cox 回归', rfinegray: 'Fine-Gray', rglmm: '广义混合模型',
  rdca: 'DCA 决策曲线', rnomogram: '列线图', rcalib: '校准曲线', rpsm: 'PSM 匹配',
  rpsmeff: 'PSM 后效应', riptw: 'IPTW 加权', rmeta: 'Meta 分析',
};

/* 这些入口由 R 计算（R 不可用时回退 Python），列表里标一个 R */
const STATS_R = new Set(['rmice', 'rtable1', 'rsurvey', 'rlogistic', 'rsvyglm', 'rcox', 'rfinegray',
  'rglmm', 'rdca', 'rnomogram', 'rcalib', 'rpsm', 'rpsmeff', 'riptw', 'rmeta', 'radv']);

/* 临床统计按研究推进的步骤排：开题算样本量 → 整理数据 → 出基线表 → 组间比较 →
 * 回归找关联 → 生存 → 预测模型 → 控制混杂与解释效应 → 纵向/量表 → Meta。
 * 后端 catalog 的 group 是方法学分类，医生不按它找；这里没登记的入口
 * 会收进末尾「其他方法」，不会从页面上消失。 */
const STATS_STAGES = [
  { k: 'design', cn: '研究设计', hint: '样本量与验证方案',
    names: ['samplesize', '前瞻性验证设计'] },
  { k: 'prep', cn: '整理数据', hint: '合并、缺失、异常值、标准化',
    names: ['dataops', 'merge', 'missing', 'mi', 'rmice', 'outlier', 'winsor', 'standardize', 'gbd'] },
  { k: 'base', cn: '描述与基线表', hint: '人群特征与分布',
    names: ['table1', 'rtable1', 'describe', 'three_line', 'survey', 'rsurvey', 'lifetable', 'viz'] },
  { k: 'cmp', cn: '组间比较', hint: '独立组、配对与一致性',
    names: ['test', 'quant', 'batch', 'rates', 'rank', 'change', 'prepost', 'agreement'] },
  { k: 'reg', cn: '相关与回归', hint: '相关性与调整后关联',
    names: ['correlate', 'uni_multivar', 'logistic', 'logistic_reg', 'logistic_adjust', 'rlogistic',
      'linear', 'linear_adjust', 'multimodel', 'adjust_cov', 'poisson', 'multinom', 'rsvyglm',
      'screen', 'penalized', 'vselect'] },
  { k: 'surv', cn: '生存分析', hint: 'KM、Cox 与竞争风险',
    names: ['survival', 'km', 'cox_reg', 'rcox', 'cox_adjust', 'zph', 'cox_tv', 'cox_count',
      'cox_strata', 'competing', 'rfinegray', 'cg_ph', 'surveval'] },
  { k: 'pred', cn: '预测模型', hint: '模型开发、验证与评价',
    names: ['pred_flow', 'pred_split', 'sets_cmp', 'pred_fit', 'pred_val', 'cox_pred_flow',
      'cox_pred_fit', 'cox_pred_val', 'prediction', 'nomogram', 'nomogram_ex', 'nomogram_cox',
      'rnomogram', 'calibration', 'rcalib', 'dca', 'rdca', 'nri', 'auc_compare', 'internal_val',
      'diagnostic'] },
  { k: 'effect', cn: '混杂控制与效应解释', hint: '匹配、加权与效应异质性',
    names: ['psm', 'psm_flow', 'psm_reg', 'psm_surv', 'psm_km', 'rpsm', 'rpsmeff', 'riptw',
      'subgroup', 'forest', 'mediation', 'trend', 'ptrend', 'threshold', 'scatter'] },
  { k: 'long', cn: '纵向、降维与量表', hint: '重复测量、轨迹、聚类、信效度',
    names: ['mixed', 'rglmm', 'trajectory', 'pca', 'cluster', 'discriminant', 'radv',
      'scale', 'reliability'] },
  { k: 'meta', cn: 'Meta 分析', hint: '多项研究的证据合成',
    names: ['meta', 'rmeta', 'meta_bias', 'meta_sens', 'nma'] },
];

const STATS_GUIDE = {
  design: ['note', '预先明确主要结局、效应量、显著性水平与把握度。记录估计依据和预计失访比例。', ['prep']],
  prep: ['data', '核对分析单位、唯一标识、变量编码和缺失模式。记录纳排标准及每步样本量。', ['base']],
  base: ['chartGrid', '按变量类型与分布选择描述指标，报告各组分母和缺失数。随机试验的基线平衡宜用描述性指标评价。', ['cmp', 'reg', 'surv', 'pred']],
  cmp: ['layers', '先区分独立组、配对或重复测量，再依据结局类型选择检验。报告组间差异与置信区间，多重比较需考虑校正。', ['reg', 'long']],
  reg: ['stats', '按结局类型选择模型，预先确定调整变量。检查共线性与模型假设，报告效应估计和置信区间。', ['effect', 'base']],
  surv: ['survival', '明确随访起点、时间单位、事件和删失编码。检查竞争事件，使用 Cox 模型时核对比例风险假设。', ['zph', 'competing', 'surveval']],
  pred: ['viz', '先定义预测时点与结局。插补、筛选和调参应在训练数据内完成，验证时报告区分度和校准度。', ['internal_val', 'calibration', 'dca']],
  effect: ['causal', '明确目标人群、暴露和目标效应，依据研究设计选取混杂因素。匹配或加权后核对重叠性与协变量平衡。', ['psm_reg', 'psm_surv', 'subgroup']],
  long: ['longitudinal', '重复测量需核对受试者标识、时间点和组内相关性。量表分析需核对计分方向、维度及缺失条目。', ['mixed', 'reliability']],
  meta: ['library', '预先确定纳入标准与效应量，统一效应方向并核对研究独立性。报告异质性、偏倚风险和敏感性分析。', ['meta_sens', 'meta_bias']],
};

/* ---------------- 能力线的分组 ----------------
 * 19 条线平铺成网格时，医生看不出「先做哪个、后做哪个」。这里按论文推进顺序归成五组：
 * 数据与特征 → 建模与预测 → 机制与因果 → 统计与成稿 → 平台设施。
 * 分组只影响首页展示，能力线页面本身不变；新增的线如果没在这里登记，会落到「其他能力」，
 * 不会从首页消失。
 */
const LINE_GROUPS = [
  { k: 'data', cn: '① 数据与特征准备',
    note: '手上是影像、组学、光谱还是四诊数据，决定能提哪些特征、能被谁复现。',
    keys: ['radiomics', 'omics', 'spectra', 'tcm'] },
  { k: 'model', cn: '② 建模与预测',
    note: '从可解释基线到深度模型。这一步的重点不是把 AUC 做高，而是验证能不能站住。',
    keys: ['ml', 'dl', 'dynamic', 'uncertainty'] },
  { k: 'cause', cn: '③ 机制、因果与解释',
    note: '回答「为什么」与「是不是因果」，而不是「能不能分开」。审稿人常在这里追问。',
    keys: ['causal', 'longitudinal', 'kg', 'llm', 'agent', 'drug'] },
  { k: 'write', cn: '④ 统计与成稿',
    note: '把结果变成能进正文的表与图，并按目标期刊的格式要求落地。',
    keys: ['stats', 'viz', 'solutions'] },
  { k: 'infra', cn: '⑤ 平台设施',
    note: '跑完之后的事：环境快照、素材体检、复现包。',
    keys: ['serving'] },
];

/** 论文推进路径条：给一个顺序感，点击滚到对应分组。 */
const LINE_PATH = [
  ['data', '数据与特征'], ['model', '建模与预测'], ['cause', '机制与因果'],
  ['write', '统计与成稿'],
];

const Pages = {};

/* ---------------- 首页 ---------------- */
Pages.home = function (view) {
  const caps = (App.catalog && App.catalog.caps) || [];
  const lines = (App.catalog && App.catalog.lines) || [];
  const recent = App.jobs.slice(0, 5);

  // 概览按科研流程的五个阶段组织，与侧栏、流程条共用 workflow.js 的同一份定义。
  // 版式是「研究路线单」而不是卡片墙：阶段有先后，所以纵向排、共用一条染色脊线；
  // 每个阶段写明产出，入口贴着阶段名排，扫一眼就知道这一步能点哪里。
  // 只取五个流程阶段；「开始 / 扩展 / 账号」不是流程，不在路线里排队。
  const STAGES = ((window.KWF && KWF.STAGES) || []).filter((s) => s.flow);
  const env = App.env || {};

  const statOf = (href) => {
    // 卡片右下角的小字统计：能拿到真实数字的就显示，拿不到的不编。
    if (href === '#/stats') {
      const n = caps.filter((c) => c.line === 'stats').length;
      return n ? n + ' 法' : '';
    }
    if (href === '#/line/ml') {
      const l = lines.find((x) => x.key === 'ml');
      return l ? l.count + ' 个命令' : '';
    }
    if (href === '#/line/dl') {
      const l = lines.find((x) => x.key === 'dl');
      return l ? l.count + ' 个命令' : '';
    }
    return '';
  };

  const runHref = (j) => (j.kind === 'gap'
    ? '#/gap/' + esc(j.gap) : '#/run/' + encodeURIComponent(j.target || ''));
  const RUN_CLS = { running: 'run', succeeded: 'ok', failed: 'err', unknown: 'warn' };
  // 窄栏里放不下完整时间：「月/日 时:分」足够回答「最近」，年份与秒是噪音。
  const runWhen = (ts) => (ts ? new Date(ts * 1000).toLocaleString('zh-CN',
    { month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit' }) : '');
  // 任务标题一般是「主名：参数」：主名放粗体，参数退到后面做小字。
  const splitRun = (t) => {
    const i = t.indexOf('：');
    return i > 0 ? [t.slice(0, i), t.slice(i + 1)] : [t, ''];
  };
  const runList = recent.length ? recent.map((j) => {
    const full = j.title || j.gap || '未命名任务';
    const [name, detail] = splitRun(full);
    return '<a class="ov-run" href="' + runHref(j) + '" title="' + esc(full) + '">'
      + '<span class="ov-run-dot ' + (RUN_CLS[j.status] || '') + '"></span>'
      + '<span class="ov-run-t"><b>' + esc(name) + '</b>'
      + (detail ? '<small>' + esc(detail) + '</small>' : '') + '</span>'
      + '<span class="ov-run-m">' + esc(runWhen(j.created))
      + (j.elapsed != null ? ' · ' + esc(fmtDur(j.elapsed)) : '') + '</span></a>';
  }).join('')
    : '<p class="ov-empty">还没有运行记录。在工作台或临床统计里跑完第一个分析，'
      + '这里会按时间列出命令与产物。</p>';

  view.innerHTML = ''
    + '<div class="ov-page">'
    + '<header class="ov-head">'
    + '  <div class="ov-head-l">'
    + '    <h2>从研究问题到投稿，五步</h2>'
    + '    <p class="ov-lede">每一步的产出就是下一步的输入：定题出方案与候选数据，'
    + '建模出三线表与模型指标，作图画成 300 dpi 图件，归档留下可复现的记录。'
    + '从任一阶段接手，都不必回头翻上一页。</p>'
    + '    <p class="ov-alt"><a href="#/projects?mode=method">'
    + '手上还没有数据？按数据类型倒推一个能做的问题</a></p>'
    + '  </div>'
    + '  <div class="ov-head-r">'
    + '    <a class="ov-cta" href="#/studio"><span class="ov-cta-t">交给工作台</span>'
    + '<span class="ov-cta-s">描述问题，自动拆解并执行</span></a>'
    + '    <a class="ov-cta quiet" href="#/projects"><span class="ov-cta-t">新建研究方案</span>'
    + '<span class="ov-cta-s">按研究类型选模板</span></a>'
    + '  </div>'
    + '</header>'
    // 五站一条线：横向读顺序，站点色沿用侧栏与流程条；
    // 每站底部给出「下一步」，让流程落到一次点击上。
    + '<section class="ov-flow" role="list" aria-label="科研流程的五个阶段">'
    + STAGES.map((st, i) => {
      const nx = STAGES[i + 1];
      return '<section class="ov-step" role="listitem" data-tone="' + st.tone + '"'
        + ' data-n="' + st.items.length + '" style="--i:' + i + '">'
        + '  <div class="ov-step-head"><span class="ov-step-n">' + st.n + '</span></div>'
        + '  <b class="ov-step-name">' + esc(st.cn) + '</b>'
        + '  <p class="ov-step-hint">' + esc(st.hint) + '</p>'
        + '  <div class="ov-step-out"><span>产出</span>' + esc(st.out || '') + '</div>'
        + '  <div class="ov-step-entries">'
        + st.items.map((it) => {
          const cnt = statOf(it.href);
          return '<a class="ov-entry" href="' + it.href + '">'
            + '<span class="ov-entry-ico">' + (window.KWF ? KWF.icon(it.ico, 18) : ic(it.ico, 16)) + '</span>'
            + '<span class="ov-entry-t"><b>' + esc(it.name) + '</b>'
            + '<small>' + esc(it.desc || '') + '</small></span>'
            + (cnt ? '<span class="ov-entry-cnt">' + esc(cnt) + '</span>' : '')
            + '</a>';
        }).join('')
        + '  </div>'
        + (nx
          ? '<a class="ov-step-next" href="' + nx.items[0].href + '">'
            + '<span>下一步</span>' + esc(nx.cn) + '</a>'
          : '<a class="ov-step-next" href="#/jobs"><span>归档</span>查看全部记录</a>')
        + '</section>';
    }).join('')
    + '</section>'
    + '<div class="ov-lower">'
    + '  <section class="ov-panel ov-runs">'
    + '    <div class="ov-panel-h"><h3>最近运行</h3><a href="#/jobs">全部记录</a></div>'
    + runList
    + '  </section>'
    + '  <details class="ov-panel ov-env"><summary><span class="ov-env-dot"></span>环境 <b>'
    + esc(env.device || '检测中') + '</b></summary>'
    + '    <div class="kv" id="home-env"></div>'
    + '    <p class="ov-env-note">训练在子进程里跑，用的是这里的解释器；网页进程本身不需要 torch。</p>'
    + '  </details>'
    + '</div>'
    + '<section class="ov-catalog">'
    + '  <div class="ov-cat-h">'
    + '    <div><h3>全部能力线</h3><p class="sub">' + caps.length + ' 个命令 / ' + lines.length
    + ' 条线。按主题浏览时用这一节，按进度做事时用上面的路线。</p></div>'
    + '    <div class="pathbar">' + LINE_PATH.map(([k, cn], i) => (i ? '<span class="arw">→</span>' : '')
      + '<a href="javascript:void 0" data-jump="' + k + '">' + esc(cn) + '</a>').join('')
      + '</div>'
    + '  </div>'
    + '  <div id="ov-lines"></div>'
    + '</section>'
    + '</div>';

  // 能力线分组：保留原有折叠逻辑，但挪进"能力线总览"卡里，不再抢占首屏
  (() => {
    const host = $('#ov-lines');
    if (!host) return;
    const byKey = {};
    lines.forEach((l) => { byKey[l.key] = l; });
    const used = new Set();
    const groups = LINE_GROUPS.map((g) => {
      const items = g.keys.map((k) => byKey[k]).filter(Boolean);
      items.forEach((l) => used.add(l.key));
      return { cn: g.cn, k: g.k, note: g.note, items };
    }).filter((g) => g.items.length);
    const rest = lines.filter((l) => !used.has(l.key));
    if (rest.length) {
      groups.push({ cn: '其他能力', k: 'other', note: '尚未归组的能力线（新增的会自动落到这里）。',
        items: rest });
    }
    host.innerHTML = groups.map((g) => ''
      + '<div class="line-group" id="lg-' + g.k + '">'
      + '  <div class="line-group-h"><b>' + esc(g.cn) + '</b>'
      + '    <span class="sub">' + g.items.length + ' 条 · '
      + g.items.reduce((a, l) => a + l.count, 0) + ' 个命令</span></div>'
      + '  <div class="line-group-note">' + esc(g.note) + '</div>'
      + '  <div class="line-grid">'
      + g.items.map((l) => {
        const meta = LINE_META[l.key] || { desc: '' };
        // 目录行：名称在左、说明在中、命令数在右。说明取全量文案，
        // 不再截 26 字——截断常留下「GraphRAG /」这种悬空的斜杠。
        return '<a class="line-card" href="#/line/' + l.key + '"><b>' + ic(l.key, 15) + ' '
          + esc(l.cn) + '</b><span class="lc-d">' + esc(meta.desc) + '</span>'
          + '<em class="lc-n">' + l.count + ' 个命令</em></a>';
      }).join('')
      + '  </div></div>').join('');
  })();

  // 路径条用滚动而不是改 hash：改 hash 会触发路由跳走
  $$('.pathbar [data-jump]').forEach((a) => {
    a.onclick = () => {
      const el = $('#lg-' + a.dataset.jump);
      // jsdom 没有 scrollIntoView，判断一下再调，避免测试环境报错
      if (el && typeof el.scrollIntoView === 'function') {
        el.scrollIntoView({ behavior: 'smooth', block: 'start' });
      }
    };
  });

  $('#home-env').innerHTML = [
    ['设备', env.device || 'unknown'], ['torch', env.torch || '未安装'],
    ['torch_npu', env.torch_npu || '未安装'], ['解释器', (env.python || '').split(/[\\/]/).pop()],
    ['数据目录', env.data_dir || '—'],
  ].map(([k, v]) => '<div class="k">' + k + '</div><div class="mono">' + esc(v) + '</div>').join('');
};

/* ---------------- 论文工作流（按投稿顺序，而不是按命令字母序） ----------------
 * 为什么单独做一层
 * --------------
 * 命令表按功能分组（划分 / 筛选 / 训练 / 评价），但论文的推进顺序不是这个：
 * 审稿人看的是「队列怎么定的、特征在哪一步选的、外部验证有没有、校准和 DCA 报没报」。
 * 所以这里按 TRIPOD+AI 的写作顺序排阶段，每个阶段写明「要产出什么」与「最常被挑错的点」，
 * 命令挂在对应阶段里。想看完整参数表仍可切到「全部命令」。
 */
const LINE_WORKFLOW = {
  ml: {
    title: '机器学习 · 按投稿顺序走',
    note: '顺序本身就会影响结论：特征筛选若在全体样本上做，测试集信息已经泄漏，'
      + 'AUC 会虚高；外部验证若在调参之后才出现，就不能算独立验证。',
    checklist: [
      'AUC 报 95%CI（Bootstrap ≥1000 次），只给点估计会被要求重做',
      '校准曲线与 ICI/斜率必须报，AUC 高但校准差是常见退稿理由',
      '决策曲线（DCA）说明临床净获益，尤其要给出阈值区间',
      '训练/验证/外部测试三集分开，外部集不参与任何选择',
      '缺失处理写清：完整病例分析还是多重插补，各多少例',
      '样本量与 EPV：每个候选变量至少 10 个事件',
    ],
    stages: [
      {
        cn: '队列与数据划分',
        goal: '先定谁能进研究、怎么分训练与验证。划分要在看结果之前完成，并留下可复现的随机种子。',
        outputs: ['Table 1 队列基线', 'Figure 1 入组流程图'],
        traps: ['按时间或中心外推时不要用随机划分，否则同一时期的病例会同时出现在训练与验证集',
          '同一患者多次检查必须整组进同一侧，否则个体特征被重复计入'],
        cmds: ['split'],
      },
      {
        cn: '特征筛选（只在训练集）',
        goal: '把候选特征压到与事件数匹配的量级。单变量先看方向与量级，再用相关性剪枝和 Lasso 做多变量筛选。',
        outputs: ['Figure 2 单变量 ROC 小多图', '附表 特征筛选流程与保留变量'],
        traps: ['Lasso 与单变量筛选都只能在训练集内做，在全体样本上做等于提前看了答案',
          '先筛特征再划分数据，是这类研究最常见的方法学错误'],
        cmds: ['features', 'uni_roc'],
      },
      {
        cn: '建模与调参',
        goal: '给出一个可解释的基线（Logistic），再放 1–2 个非线性模型做对照。调参只在训练集内交叉验证。',
        outputs: ['Table 2 候选模型与超参', '附表 交叉验证结果'],
        traps: ['只报最好的那个模型，不报基线与失败尝试，会被认为选择性报告',
          '类别不平衡时 AUC 会偏乐观，需同时给 PR-AUC 与敏感度/特异度'],
        cmds: ['train', 'grid'],
      },
      {
        cn: '验证与评价',
        goal: '内部验证（交叉验证或 Bootstrap）拿置信区间，外部验证看泛化。评价三件套一起报：区分度、校准、临床效用。',
        outputs: ['Figure 3 ROC（含 CI）', 'Figure 4 校准曲线', 'Figure 5 DCA', 'Table 3 多模型对比'],
        traps: ['把训练集 AUC 当模型性能写进摘要',
          '外部验证集也参与了特征筛选或调参，这种「外部验证」不算数'],
        cmds: ['evaluate', 'compare'],
      },
      {
        cn: '可解释与稳健性',
        goal: '说明模型在看什么，以及结论在亚组里是否成立。可解释性是给人看的，不是给 AUC 加分的。',
        outputs: ['Figure 6 重要性排序或系数表', '附表 亚组与敏感性分析'],
        traps: ['把重要性当成因果效应写进讨论',
          '多视图融合的权重在同一批数据上拟合又评价，会高估融合收益'],
        cmds: ['explain', 'fusion'],
      },
      {
        cn: '报告与归档',
        goal: '按 TRIPOD+AI 清单逐条对照，把配置、种子、模型文件与结果目录一起归档，保证别人能复现。',
        outputs: ['TRIPOD+AI 对照表', '可复现的运行目录 runs/'],
        traps: ['只留最终模型不留中间结果，审稿人要复算时无法回溯',
          '方法学段漏写软件版本与随机种子'],
        links: [
          { href: '#/projects', label: '研究方案 → 论文生成' },
          { href: '#/market?sec=batch', label: '影像工具 → 生成论文草稿' },
        ],
      },
      {
        cn: '联邦与多中心外推',
        goal: '数据不能出院时用联邦学习联合建模；用留一中心验证评估跨中心外推，'
          + '而不是随机划分给出的乐观估计。',
        outputs: ['联邦训练曲线与各中心 AUC', '留一中心外推表（含最差中心）'],
        traps: ['各中心结局定义不一致却直接聚合', '只报聚合指标，不报最差中心的下降幅度'],
        cmds: ['g5_fed'],
      },
    ],
  },
  dl: {
    title: '深度学习 · 按 CLAIM 清单走',
    note: '影像深度学习翻车的两处都不在网络上：切片级划分让同一患者跨进训练与测试集，'
      + '指标虚高；只报平均 Dice，把小病灶的失败平均掉。这条线把「分类」与「分割」的适用范围分开标注。',
    checklist: [
      '按患者划分训练/验证/测试，切片不得跨集，划分单位要写进方法',
      '随机增强只用于训练集，验证与测试用确定性预处理',
      '分割报 Dice/IoU/HD95 的中位数与四分位距，不只给均值',
      '按病灶大小分层报告，避免小病灶被大体积分摊',
      '分类阈值在验证集确定，测试集只用于评价',
      '方法学段写清骨干、预训练权重来源、框架版本与随机种子',
      '至少做外部中心或另一时间段验证；没有就在局限性里写明',
    ],
    stages: [
      {
        cn: '数据准备与划分', scope: '分类 · 分割',
        goal: '先把例数、阳性数、标注一致性算清楚，再按患者分组划分。分类用 train/val/test 三层目录，'
          + '分割用 images/ 与 masks/ 配对，并按患者 ID 归组。',
        outputs: ['数据集构成表（各集例数与阳性数）', '标注一致性（分类 kappa / 分割 Dice）'],
        traps: ['按切片随机划分，同一患者同时落在训练与测试集，是最常见的致命错误',
          '类别极不平衡又不分层，某一折可能一个阳性都没有'],
        cmds: ['seg_prepare'],
      },
      {
        cn: '预处理与增强', scope: '分类 · 分割',
        goal: '固定窗宽窗位、重采样间距与归一化方式；训练集开随机增强，验证与测试只做确定性变换。',
        outputs: ['预处理参数表（直接进方法学段）', '增强策略清单（类型、概率、幅度）'],
        traps: ['验证集也开了随机旋转/翻转，指标随运行次数抖动',
          '多中心数据用不同窗宽却不记录，外部验证时性能断崖'],
        cmds: ['g3_diffusion'],
        links: [{ href: '#/run/kunai_std.adapters:dl_train',
          label: '训练参数里的 size / augment / in_channels' }],
      },
      {
        cn: '模型与即插即用模块', scope: '分类 · 分割',
        goal: '先用标准骨干跑出基线，再决定加不加注意力或动态卷积。加模块必须有理由，也要留出消融的空间。',
        outputs: ['模型结构表（骨干 + 模块 + 参数量）', '模块来源引用（原论文或仓库）'],
        traps: ['直接堆注意力模块却不做消融，审稿人无法判断收益来自哪一步',
          '模块论文的预训练权重与你的输入通道数不匹配，却直接加载'],
        cmds: ['pnp', 'enhance', 'catalog', 'zoo'],
      },
      {
        cn: '训练策略', scope: '分类 · 分割',
        goal: '固定种子与早停规则，记录每轮损失与验证指标。类别不平衡用加权或重采样，并在方法里写明。',
        outputs: ['训练曲线（损失 + 验证指标）', '超参表（学习率、批大小、早停轮数）'],
        traps: ['只报最好一轮的结果，不报早停与平均轮次',
          '测试集被用来挑 epoch，等于把测试集变成了验证集'],
        cmds: ['train', 'seg_train', 'g1_ssl', 'g12_ddp'],
      },
      {
        cn: '推理与后处理', scope: '分类 · 分割',
        goal: '批量推理出概率表或掩膜，阈值与后处理（去小连通域、填洞）在验证集上定，然后原样用到测试集。',
        outputs: ['预测概率表 / NIfTI 掩膜', '阈值选择依据（验证集上的敏感度-特异度权衡）'],
        traps: ['在测试集上挑阈值再报测试集指标，AUC 之外的所有指标都会虚高',
          '后处理参数每批数据单独调，等于把人工判断混进结果'],
        cmds: ['predict', 'seg_predict'],
      },
      {
        cn: '评价（分类 / 分割）', scope: '分类 · 分割',
        goal: '分类报 AUC 与 95%CI、敏感度/特异度、校准；分割报 Dice/IoU/HD95 的分布，并按病灶大小分层。',
        outputs: ['ROC 与校准曲线', 'Dice/IoU/HD95 箱线图（含中位数与 IQR）'],
        traps: ['只给平均 Dice，不说分布，大病灶会掩盖小病灶的失败',
          '分割评价用体素级指标却不报表面距离，边界偏移看不出来'],
        cmds: ['seg_metrics'],
        links: [{ href: '#/line/ml', label: '分类评价三件套：切到机器学习线的「验证与评价」' }],
      },
      {
        cn: '可解释与错误分析', scope: '分类',
        goal: '用 Grad-CAM 看模型关注区是否落在病灶，再逐例看错误病例，归纳错误模式（伪影、体位、金属、标注漏）。',
        outputs: ['典型病例热图（正确与错误各若干例）', '错误模式分类表'],
        traps: ['热图落在体外或标记上，仍在讨论「模型学会了病灶」',
          '只展示成功病例，不列失败原因'],
        cmds: ['gradcam'],
      },
      {
        cn: '消融、外部验证与报告', scope: '分类 · 分割',
        goal: '逐项去掉模块做消融，与已发表方法在同一测试集上比，再做外部中心或另一时间段验证，最后按 CLAIM 清单归档。',
        outputs: ['消融表', '外部验证表', 'CLAIM 对照表与可复现目录'],
        traps: ['只在自己数据上报最优，未与公开方法在同一划分上比较',
          '外部集参与了模型选择或阈值调整，这种「外部验证」不成立'],
        cmds: ['features'],
        links: [
          { href: '#/line/ml', label: '外部集上的统计与校准：机器学习线的评价命令' },
          { href: '#/projects', label: '研究方案 → 论文生成' },
        ],
      },
      {
        cn: '报告生成与部署核验', scope: '分类 · 分割',
        goal: '把模型输出变成结构化结论，并核验推理链路的一致性：同一病例在不同批大小、'
          + '不同设备配置下应给出同样的概率。报告与上线是两件事，别混成一句「模型可用」。',
        outputs: ['结构化报告样例（含不确定性提示）', '推理一致性记录（CPU/GPU、批大小）'],
        traps: ['报告只挑漂亮病例展示，没评估幻觉（写出影像上不存在的征象）',
          '批大小或设备一变概率就漂移，却当成同一个模型在报'],
        cmds: ['g2_report'],
      },
    ],
  },
  radiomics: {
    title: '影像组学 · 按 RQS 评分项组织',
    note: '组学研究的分数不在模型上，而在前面几步：分割是谁勾的、层厚是否一致、离散化参数有没有固定、'
      + '特征筛选有没有在全体样本上做。这些都不写清楚，RQS 分数上不去，方法学段也过不了审。',
    checklist: [
      '采集参数齐全：设备型号、层厚、kVp、序列与重建核，逐中心列表',
      '勾画一致性：至少 20 例双医师复勾，报 Dice 与特征 ICC',
      '特征稳定性：ICC ≥ 0.75 才保留，且在训练集内计算',
      '离散化参数固定（bin width 或 bin count），跨批次不能变',
      '特征数 : 样本数 控制在 1:10 以内，超出先降维再建模',
      '外部验证或至少时间外推；单中心单时间点很难过审',
      '报告 pyradiomics 版本、特征类别与 IBSI 术语编号',
    ],
    stages: [
      {
        cn: '图像采集与格式统一',
        goal: '先把各中心的序列、层厚、重建核摊开看清楚，统一转成 NIfTI 并记录来源。层厚差异大的批次不能混着提纹理特征。',
        outputs: ['Table 1 病例与采集参数（逐中心）', '序列纳入/排除清单'],
        traps: ['不同层厚的扫描混在一起提 3D 纹理，特征差异主要来自层厚而不是病变',
          '只保留有增强的病例却不写，等于隐式纳排'],
        cmds: ['io'],
      },
      {
        cn: '分割与 ROI 定义',
        goal: '写清勾画来源（手工/半自动/自动）、勾画者资历、是否包含瘤周环。瘤内与瘤周要分开提特征，不能合并成一个 ROI。',
        outputs: ['勾画示例图（含瘤周环示意）', '一致性分析（Dice、Bland-Altman）'],
        traps: ['只在最大层面勾画却按三维特征报告，体积与形状特征会系统性偏小',
          '自动分割未经抽样核对就直接进入组学流程'],
        cmds: ['roi', 'g11_seg'],
      },
      {
        cn: '预处理与离散化',
        goal: '重采样到统一体素、强度归一化方式固定、离散化参数写死。这三项是组学可复现的底线。',
        outputs: ['预处理参数表（插值方式、目标体素、归一化、bin width）', '预处理前后对比图'],
        traps: ['每个中心用自己的归一化，等于两套特征空间',
          'bin width 中途换一次，所有纹理特征都会变，前后不可比'],
        cmds: ['preprocess'],
      },
      {
        cn: '特征提取',
        goal: '按类别提特征（一阶、形状、GLCM、GLRLM、GLSZM、GLDM、NGTDM），记录类别数与软件版本。',
        outputs: ['特征清单（类别 × 数量 × IBSI 编号）', '单例特征表样例'],
        traps: ['只报「提取了 1000+ 特征」不说类别与参数，别人无法复算',
          '形状特征用体素近似却不说明，体积有 5% 量级偏差'],
        cmds: ['extract'],
      },
      {
        cn: '特征稳定性与筛选',
        goal: '先 ICC 去不稳定特征，再去冗余（高相关），然后单变量，最后 Lasso。每一步都只在训练集内做。',
        outputs: ['筛选漏斗图（原始 → ICC → 相关 → 单变量 → Lasso）', '保留特征清单'],
        traps: ['在全体样本上算 ICC 与 Lasso，测试集信息提前泄漏',
          '跳过 ICC 直接 Lasso，留下的可能是分割抖动带来的噪声'],
        cmds: ['select'],
      },
      {
        cn: '特征表与临床合并',
        goal: '把组学特征与临床变量按 ID 对齐，做一次显式审计：谁没配上、标签是否错位、缺失多少。',
        outputs: ['建模用宽表（n × p）', 'ID 对齐审计表'],
        traps: ['ID 对不齐导致标签错配，且不报错，最后 AUC 异常也查不出来',
          '临床变量与组学特征来自不同时间点却当同期变量'],
        cmds: ['table'],
      },
      {
        cn: '建模与验证',
        goal: '临床模型、组学模型、联合模型三条线对比，报 AUC 与 CI、校准、DCA。有外部集就单独报，不参与任何选择。',
        outputs: ['Table 2 三模型性能对比（含 CI）', 'Figure ROC / 校准 / DCA', '外部验证表'],
        traps: ['只报联合模型不报临床基线，看不出组学增量',
          '特征数与事件数比例失衡（EPV<10）仍用多变量模型'],
        cmds: ['model'],
        links: [{ href: '#/line/ml', label: '校准与 DCA 的完整口径：机器学习线的「验证与评价」' }],
      },
      {
        cn: '报告与合规',
        goal: '按 RQS 16 项逐条打分，方法学段写全参数，附可复现的运行目录。',
        outputs: ['RQS 评分表', '方法学段草稿（MD/HTML/Word）'],
        traps: ['RQS 低于 10 分基本进不了影像方向的好刊',
          '方法学段只写「使用 pyradiomics 提取特征」，不写参数与版本'],
        cmds: ['report'],
      },
    ],
    appendix: [
      { cn: '端到端流水线', desc: 'step0–step6 一次跑完，适合先跑通再逐步替换参数；'
        + '正式分析仍建议按上面的阶段逐段确认。', cmds: ['pipeline'] },
      { cn: '与 HuangSir 实现对照', desc: '212 条功能逐项处置，写方法学时用来核对哪些能力等价、哪些没迁移。',
        cmds: ['parity'] },
    ],
  },
  causal: {
    title: '因果推断 · 分临床因果与孟德尔随机化两条支线',
    note: '这条线最容易出的不是算错，而是「问题没定义清楚就开跑」：时间零点没定会出现永生时间偏倚，'
      + 'DAG 漏掉适应证会把治疗选择当成混杂。前五个阶段针对观察性数据，后三个阶段是遗传工具变量，'
      + '两边的方法学报告清单不同，不要混写。',
    checklist: [
      '时间零点明确（入组/首次用药/首次诊断），避免永生时间偏倚',
      '混杂清单来自 DAG 的后门路径，不是「数据库里有什么变量」',
      'IPTW 报加权后 SMD（<0.1）与有效样本量 ESS，不要用 P 值判断平衡',
      'DiD 必须给平行趋势图与事件研究系数，不能只报交互项',
      'IV 报第一阶段 F（>10）并论证外生性，弱工具的结果不可解释',
      'E-value 要算 CI 下限对应的值，说明需要多强的未测混杂才能推翻结论',
      'MR 至少三法并列（IVW / MR-Egger / 加权中位数），并报异质性与多效性检验',
      'MR 做留一法；回文 SNP 与连锁不平衡的处理要写进方法',
    ],
    stages: [
      {
        cn: '因果问题与 DAG', scope: '临床因果',
        goal: '把暴露、结局、人群、时间零点与效应度量写成一句话，画 DAG 列出所有后门路径，再决定调整哪一组变量。',
        outputs: ['DAG 图（暴露/结局/混杂/中介/对撞）', 'estimand 定义句（ATE 或 ATT）'],
        traps: ['时间零点没定就按「是否用药」分组，用药前的死亡者被排除，产生永生时间偏倚',
          '把中介变量（如治疗后指标）当混杂调整，反而引入过度调整偏倚'],
        links: [{ href: '#/line/ml', label: '先看暴露与结局的分布：机器学习线的描述与划分' }],
      },
      {
        cn: '混杂控制（IPTW / 标准化）', scope: '临床因果',
        goal: '用倾向评分做加权或标准化，让两组在可测混杂上可比。权重用稳定权重，并检查极端权重。',
        outputs: ['加权前后 SMD 表（Love plot）', '有效样本量 ESS 与权重分布图'],
        traps: ['只报加权前的基线表，看不出加权是否真的平衡了',
          '用 P 值判断平衡：大样本下 0.05 的差异也会显著，应该看 SMD<0.1'],
        cmds: ['iptw'],
      },
      {
        cn: '准实验：DiD 与工具变量', scope: '临床因果',
        goal: '有政策/时间断点时用 DiD，有外生变异时用 IV。两者都要先把识别假设摆出来再报结果。',
        outputs: ['平行趋势图与事件研究系数', '第一阶段 F 统计量与外生性论证'],
        traps: ['DiD 不做平行趋势检验，处理组与对照组本来趋势就不同',
          '工具变量第一阶段 F<10（弱工具），2SLS 的估计与置信区间都不可信'],
        cmds: ['did', 'iv'],
      },
      {
        cn: '中介分析', scope: '临床因果',
        goal: '明确中介变量是否在暴露之后、结局之前测量；估计自然间接效应并给 Bootstrap 置信区间。',
        outputs: ['直接/间接效应与中介比例表', 'Bootstrap CI 与中介路径图'],
        traps: ['中介与结局之间存在未测混杂时，中介比例不能被解释为机制占比',
          '中介变量与结局同期测量，时间顺序不成立'],
        cmds: ['mediation'],
      },
      {
        cn: '未测混杂的敏感性分析', scope: '临床因果',
        goal: '算出 E-value：需要多强的未测混杂才能把效应解释掉。这是观察性研究回应「残余混杂」质疑的标准动作。',
        outputs: ['E-value 表（点估计与 CI 下限各一列）', '阴性对照或不同假设下的重复结果'],
        traps: ['只对点估计算 E-value，不对 CI 下限算，结论强度会被高估',
          '敏感性分析只写「结果稳健」而不给具体数值'],
        cmds: ['evalue'],
      },
      {
        cn: 'MR：工具变量准备', scope: '孟德尔随机化',
        goal: '选出与暴露强相关的 SNP，做等位基因谐调、回文位点处理与连锁不平衡剪枝。错一个方向，后面全部反号。',
        outputs: ['谐调后 SNP 数与剔除清单', '回文 SNP 与 LD 剪枝参数记录'],
        traps: ['等位基因方向不统一，效应量正负混杂，IVW 结果接近 0',
          '回文 SNP 不处理，或 LD 阈值随意设定且不报告'],
        cmds: ['mr_harmonize'],
      },
      {
        cn: 'MR：主分析与多效性', scope: '孟德尔随机化',
        goal: 'IVW 为主分析，MR-Egger 与加权中位数做稳健性对照，同时报 Cochran Q 与 Egger 截距。三法方向不一致要如实写。',
        outputs: ['三法效应量对比表（含 CI）', '异质性 I²、Egger 截距 P、留一法图'],
        traps: ['只报 IVW，稳健性方法结果相反时不提',
          'Egger 截距显著（存在定向多效性）仍按主结论写'],
        cmds: ['mr', 'mr_methods', 'mr_egger', 'mr_wm'],
      },
      {
        cn: 'MR：多变量与个体层面', scope: '孟德尔随机化',
        goal: '多个相关暴露时用 MVMR 互相校正；有个体层面数据时用加权遗传评分做工具，报条件 F。',
        outputs: ['MVMR 各暴露的直接效应表', '个体层面 OR 与条件 F 统计量'],
        traps: ['MVMR 不报条件 F，无法判断是否仍有弱工具',
          '个体层面 MR 直接把遗传评分当工具，忽略评分与混杂的相关'],
        cmds: ['mr_mvmr', 'mr_onesample'],
      },
    ],
  },
  omics: {
    title: '组学 · 按转录组论文的常规顺序',
    note: '组学论文最常见的返工不在分析，而在矩阵本身：把 TPM 当 counts 做检验、两个平台的数据直接合并、'
      + '富集分析的背景基因集说不清。这些在方法学段一写就露。所以第一步不是差异分析，是把矩阵与批次交代清楚。',
    checklist: [
      '表达矩阵单位明确（counts / TPM / FPKM），不同单位不能混算',
      '批次检查：PCA 按批次与中心着色，必要时做 ComBat 并报告',
      '差异分析用原始 counts + 负二项模型，别对 TPM 直接做 t 检验',
      '多重检验用 BH/FDR，同时报校正前后的 P 值',
      '富集背景写清：全基因组还是表达检出基因，两者结果不同',
      '预后签名必须外部队列验证，报 C-index 与校准，不只在训练集报 P',
      '数据可用性声明（GEO/TCGA 编号）与分析代码一并归档',
    ],
    stages: [
      {
        cn: '数据准备与质控',
        goal: '确认矩阵是 counts 还是 TPM、样本注释是否对齐、批次有几批。先看 PCA 与样本相关性热图，'
          + '再决定要不要校正批次。这一步不做，后面所有 P 值都建立在混着批次的数据上。',
        outputs: ['Table 1 样本特征（分组、批次、平台）', 'PCA 与样本相关性热图'],
        traps: ['counts 与 TPM 混用：TPM 的方差不独立，负二项模型不适用',
          '不同平台或不同中心的矩阵直接 rbind，批次效应被当成生物学差异'],
        links: [{ href: '#/run/kunai_std.omics:deg',
          label: '先跑一次差异表达，确认矩阵与分组能正确读入' }],
      },
      {
        cn: '差异表达',
        goal: '按分组做差异分析，报告效应量与校正后 P，画火山图与热图。分组阈值要在方法里写明，不能事后挑。',
        outputs: ['Figure 1 火山图与聚类热图', 'Table 2 差异基因清单（logFC、P、FDR）'],
        traps: ['只按 P<0.05 选基因不设 logFC 阈值，差异基因被大量微小变化淹没',
          '样本量小（每组 <3）仍做差异分析，结论无法重复'],
        cmds: ['deg'],
      },
      {
        cn: '功能富集',
        goal: '差异基因做 ORA，全基因排序做 GSEA，两条互补：ORA 看「哪些通路富集」，GSEA 看「通路整体是否偏移」。',
        outputs: ['Figure 2 富集条形图或气泡图', 'Table 3 富集结果（通路、基因数、FDR）'],
        traps: ['背景基因集用错（用全基因组做背景，但实际只检出 1.5 万个基因）',
          'GSEA 的基因集版本不写（MSigDB v7 与 v2023 结果会不同）'],
        cmds: ['enrich', 'gsea'],
      },
      {
        cn: '共表达模块',
        goal: '用 WGCNA 找与临床表型相关的模块。软阈值 power 要按 scale-free 拟合选，模块与表型的相关要报 FDR。',
        outputs: ['Figure 3 模块-性状相关性热图', 'Table 4 模块基因与 kME'],
        traps: ['power 直接取默认 6，不与 scale-free 拓扑拟合对照',
          '样本数少于 15 仍做 WGCNA，模块划分不稳定'],
        cmds: ['wgcna'],
      },
      {
        cn: '免疫与微环境打分',
        goal: '用 ssGSEA 给免疫细胞与通路打分，比较组间差异，并看与预后的关系。打分方法要写清（秩次还是 z-score）。',
        outputs: ['Figure 4 免疫浸润组间比较', 'Table 5 免疫细胞评分与临床特征'],
        traps: ['不同打分方法（ssGSEA / CIBERSORT / xCell）结果混着解释',
          '把免疫打分当成实测细胞比例，过度解读'],
        cmds: ['ssgsea'],
      },
      {
        cn: '细胞组成与反卷积',
        goal: 'bulk 表达是细胞混合物。反卷积估计免疫与基质比例，才能判断差异表达是'
          + '「细胞内真的变了」还是「细胞组成变了」。',
        outputs: ['细胞比例矩阵', '比例与临床变量的关联表'],
        traps: ['用与 signature 矩阵不匹配的平台数据直接反卷积',
          '把估计比例当真实测量，未做跨平台一致性检验'],
        cmds: ['g6_deconv'],
      },
      {
        cn: '预后签名',
        goal: '单因素筛选 → 多因素 Cox → 风险评分 → C-index。训练集内完成，切点固定后原样用到验证集。',
        outputs: ['Figure 5 KM 曲线与风险评分分布', 'Table 6 多因素 Cox 与 C-index'],
        traps: ['在全体样本上筛基因再做 Cox，风险评分天然过拟合',
          '切点用最优 P 值搜索，等于把验证集信息用进了训练'],
        cmds: ['signature'],
      },
      {
        cn: '外部验证与报告',
        goal: '在独立队列（GEO/其他中心）按同一公式算风险评分，报 C-index 与校准。结论只在验证集成立时才写进摘要。',
        outputs: ['Figure 6 外部验证 KM 与校准', '数据可用性与代码归档'],
        traps: ['用外部队列的基因交集重新拟合模型，这不是验证而是二次训练',
          '外部验证 C-index 明显低于训练集却不讨论原因'],
        links: [
          { href: '#/run/kunai_std.omics:signature_cox', label: '在验证队列上重跑签名（参数保持一致）' },
          { href: '#/projects', label: '研究方案 → 论文生成' },
        ],
      },
    ],
  },
  llm: {
    title: '大模型 · 按论文产出走（评测 / 微调 / RAG 系统）',
    note: '这条线不是「让模型替你写论文」，而是研究大模型本身、把结果写成论文。'
      + '四类论文（基准评测、领域适配、RAG/Agent 系统、临床应用验证）的审稿人关注点不同，'
      + '但都绕不开同一件事：与谁比、用什么衡量、差异是不是运气。'
      + '先定比较基线，再谈方法创新；只报单点 BLEU 或准确率的稿子，第一轮就会被要求补 CI 与配对检验。',
    checklist: [
      '先定论文类型与对照：同规模开源 / 商用 API / 无辅助人工，缺一类就没有参照系',
      '评测集、few-shot 示例、提示词调优集必须物理隔离，病例级去重（同一患者不同就诊算一个 case）',
      '每个指标报 95%CI；模型间比较用配对重采样，不要各算各的区间',
      '自动指标必须配人工评分，并报两者相关性；相关性低时以人工为准',
      '模型名、版本号、调用日期、温度、最大长度、提示词全文进附录，缺一项都无法复现',
      '消融一次只改一个因素（提示 / 检索 / 微调），否则说不清增益来自哪一步',
      '失败案例按错误类型学分类并给比例，不能只放成功案例',
      '伦理三件套：数据脱敏记录、AI 使用声明、商用 API 的数据条款与许可',
    ],
    stages: [
      {
        cn: '论文类型与贡献定位',
        scope: '先定类型',
        goal: '四类里先选一类：基准评测（现有评测集缺什么）、领域适配（微调带来多少增益）、'
          + '系统（RAG/Agent 里哪个环节换成 LLM 才有意义）、临床应用验证（对决策或效率的真实影响）。'
          + '再写一句话贡献，并列三条「与最近工作比，差在哪」。',
        outputs: ['贡献声明（一句话）', '对比方案表（基线 / 指标 / 数据来源）'],
        traps: ['只与最弱基线比，评审会直接问「为什么不和同规模开源模型比」',
          '把提示词调优当方法创新，缺少可复现的消融',
          '贡献落在「我们使用了 GPT-4」，模型本身不构成贡献'],
        links: [
          { href: '#/projects', label: '研究方案：把类型与对照写成可执行规格' },
          { href: '#/papers', label: '论文复现：看同类研究怎么设基线' },
        ],
      },
      {
        cn: '评测集、金标准与标注',
        goal: '从真实病历抽 case，写清纳入排除、难度分层与金标准来源。金标准双人独立标注、'
          + '第三人裁决，报 Kappa 或 ICC；训练语料、few-shot 示例与评测集三者隔离，并做病例级去重。',
        outputs: ['评测集说明表（例数 / 来源 / 科室 / 难度分层）', '标注一致性（Kappa 或 ICC）'],
        traps: ['金标准由一位医生一次写成且无复核，一致性无从谈起',
          '评测集病例出现在模型训练语料或 few-shot 示例里，分数虚高且查不出来',
          '只报总体 Kappa，不分难度层；难例全被排除后指标自然好看'],
        links: [
          { href: '#/run/kunai_std.stats.diagnostic:agreement', label: '一致性分析：Kappa / ICC / Bland-Altman' },
          { href: '#/datasets', label: '数据集：找可对标的评测集' },
        ],
      },
      {
        cn: '基线与系统实现',
        goal: '至少三类基线：同规模开源模型、商用 API、无辅助的人工。方法侧一次只改一个因素，'
          + '提示词、检索参数、微调配置各自留档，形成「版本—配置—结果」可追溯的链条。',
        outputs: ['基线清单（模型名 + 版本 + 解码参数）', '系统配置表（分块大小 / 检索条数 / 温度 / 最大长度）'],
        traps: ['只报最好的一次调用，不写重试次数与温度，等于不可复现',
          '商用 API 的数据留存与训练条款没核对，伦理审查过不了',
          '同规模基线用了更差的提示词，「我们的方法更好」变成提示词工程比较'],
        cmds: ['ask', 'rag'],
      },
      {
        cn: '自动评测（Table 2）',
        goal: '每个病例、每个模型逐条算指标：字符 F1、ROUGE-L、chrF、BLEU-4、精确匹配与长度比。'
          + '报均值 + 95%CI，并在同一批病例上做配对重采样，得到模型间差值区间。',
        outputs: ['Table 2 模型×指标（含 95%CI）', '配对差异表（差值 + CI + 结论）'],
        traps: ['只报单点 BLEU，不给区间；两个模型差 0.02 就宣称更优',
          '不同模型用了不同的病例子集，差值里混进抽样噪声',
          '把长度比当质量指标解读，输出越长分越高是 BLEU 的已知偏差'],
        cmds: ['eval'],
        links: [{ href: '#/figures', label: '结果图：指标对比、森林图、热图' }],
      },
      {
        cn: '人工评价与一致性',
        goal: '量表要具体（准确性 / 完整性 / 安全性 / 可读性，1–5 分并给锚点），双人盲评、报 ICC；'
          + '再算自动指标与人工分的 Spearman 相关，说明自动指标能否作代理。',
        outputs: ['人工评分表（评分者 × 病例 × 模型）', 'ICC / 加权 Kappa', '自动指标-人工相关性'],
        traps: ['评分者知道模型身份，期望效应会把差异放大',
          '只报平均分不报评分者一致性，读者无法判断分数可信度',
          '自动指标与人工相关性只有 0.3 仍宣称「模型更优」'],
        cmds: ['eval'],
      },
      {
        cn: '统计检验与消融',
        goal: '差值用配对 Bootstrap 给 CI，二分类结果用 McNemar 精确检验；多模型多指标要做'
          + '多重比较校正（Holm 或 BH）。消融表一次移一个组件，报每一步的增量。',
        outputs: ['消融表（提示 / 检索 / 微调各自增量）', '校正后 P 值与效应量'],
        traps: ['对同一批病例的准确率直接用 t 检验，配对结构被丢掉',
          '做了 20 组比较不校正，靠 1 个 P<0.05 下结论',
          '消融同时改提示与温度，增益归因说不清'],
        cmds: ['eval'],
        links: [{ href: '#/line/ml', label: '模型比较与校准的完整口径：机器学习线' }],
      },
      {
        cn: '误差分析与案例',
        goal: '错误按类型学分类（事实错误 / 关键项遗漏 / 超出证据 / 格式不合 / 拒答），给各类比例；'
          + '每类配 1–2 段原文与输出对照。失败要能指到环节：检索没命中、上下文被截断、提示歧义。',
        outputs: ['错误类型分布图', '代表性案例表（原文片段 + 输出片段 + 判定理由）'],
        traps: ['只挑成功案例展示，评审一眼看出选择性报告',
          '错误分类由模型自己打标且人工不复核，类型学本身不可信',
          '把「模型答错」写成「数据质量差」，回避系统性问题'],
        links: [
          { href: '#/figures', label: '出图：错误类型分布与案例对照' },
        ],
      },
      {
        cn: '复现、伦理与成稿',
        goal: '方法学段写全模型名/版本/调用日期/温度/提示词（放附录），附数据脱敏与 PHI 扫描记录；'
          + '披露 AI 使用与利益冲突；讨论里写清失败场景、不适用人群与部署成本。',
        outputs: ['方法学段（含提示词附录）', 'PHI 扫描记录', 'AI 使用声明与局限段'],
        traps: ['只写「使用 GPT-4 辅助分析」，期刊会要求补充具体用途与人工核对方式',
          '把含姓名住院号的病历原文直接粘进外部 API',
          '局限只写「样本量小」，不写提示词敏感性、版本漂移与成本'],
        cmds: ['guard'],
        links: [
          { href: '#/projects', label: '研究方案 → 论文生成（方法学段留披露位置）' },
        ],
      },
    ],
  },
  tcm: {
    title: '中医客观化 · 按四诊客观化的报告要求组织',
    note: '这类研究被质疑的位置几乎固定：光源与采样条件没写清、证候条目权重是自拟的、'
      + '只有一位医师辨证。客观化的价值在于「可重复」，所以前两个阶段花的篇幅应当比建模多。',
    checklist: [
      '舌象采集写清光源（色温/照度）、拍摄距离、白平衡方式，禁用闪光灯与美颜',
      '脉波写清采样率、探头压力、取脉部位与持续时长',
      '受试者准备：空腹时长、静息时间，是否吸烟、饮茶、染苔、处于经期',
      '医师辨证至少两人独立完成，报 Kappa 或 Gwet AC1（偏态分布下 Kappa 会低估）',
      '证候条目与权重写清来源（专家共识 / 文献 / 数据驱动），不能自拟后当标准',
      '体质转化分按标准公式与 5 级评分，不能自行改分档',
      '同时报与医师判断的一致性、与临床终点的关联，两者缺一都不足以说明效度',
      '条件允许时换季节、换地域、换设备做一次外部验证',
    ],
    stages: [
      {
        cn: '采集与质量控制',
        goal: '固定设备与采集条件：舌象的光源与距离、脉波的采样率与取法、问诊的条目顺序。'
          + '这些参数不固定，后面的特征差异分不清是受试者差异还是采集差异。',
        outputs: ['采集参数表（设备、光源、采样率、环境）', '受试者准备与纳排记录'],
        traps: ['舌象在自然光与诊室灯下混拍，Lab 值系统性偏移',
          '受试者刚喝完茶或刚吸烟就采集，舌色与脉率都被干扰'],
        links: [{ href: '#/market?sec=batch', label: '舌象照片的批量裁剪/统一尺寸（技能市场 → 批处理工具 → 隐私与脱敏、影像处理）' }],
      },
      {
        cn: '四诊特征提取',
        goal: '舌象取 Lab、饱和度、纹理熵、光泽；脉波取上升时间、谐波比、重搏波。特征定义要与文献可对照，'
          + '便于别人复算。',
        outputs: ['特征清单（名称、定义、单位、计算方式）', '典型样本的特征取值表'],
        traps: ['同一特征在不同文献里定义不同（如上升时间的起点），不写清就无法比较',
          ' ROI 靠人工框选却不报勾选者与重复性'],
        cmds: ['tongue', 'pulse', 'g10_tongue'],
      },
      {
        cn: '证候量化与判定',
        goal: '把症状条目按权重合成证候分值，再按阈值判定。权重来源与阈值确定方式必须写进方法。',
        outputs: ['证候评分表（条目、权重、分值）', '判定阈值与依据'],
        traps: ['权重凭经验自拟后当作标准使用，等于把主观判断包装成客观指标',
          '阈值在同一批数据上搜索得到，又用同一批数据评价'],
        cmds: ['syndrome', 'g9_syndrome'],
      },
      {
        cn: '信度：医师间一致性',
        goal: '两名以上医师独立辨证，算一致性。客观化特征与医师判断的一致性也要报，这是「客观化是否成立」的核心证据。',
        outputs: ['一致性表（Kappa / Gwet AC1 / 百分比一致）', '分歧病例清单与复核结论'],
        traps: ['只有一位医师辨证，无法区分「客观化」与「个人经验」',
          '证型分布极度偏斜时用 Kappa，数值被低估，应改用 Gwet AC1 或报 PABAK'],
      },
      {
        cn: '效度：与临床终点关联',
        goal: '客观化特征要能对应临床事实：与实验室指标、影像、疗效或随访结局相关。这一步才谈得上「客观化有意义」。',
        outputs: ['特征与临床指标的关联表', '区分效度（不同证型间特征差异）'],
        traps: ['只在同一种病患者内部比较，没有健康对照或不同证型对照',
          '把相关性写成诊断效能，没有做 ROC 与阈值评估'],
        links: [{ href: '#/line/ml', label: '证候判别建模与评价：机器学习线的训练与验证' }],
      },
      {
        cn: '体质分型',
        goal: '按《中医体质分类与判定》标准算九种体质转化分，取最高分判定主体质。分档与公式不要改。',
        outputs: ['九种体质转化分表', '主体质分布与临床特征'],
        traps: ['把 5 级评分改成 7 级或自行加权，转化分与他人研究不可比',
          '平和质判定条件（各项均需达标）写错，导致平和质比例异常偏高'],
        cmds: ['constitution'],
      },
      {
        cn: '报告与可复现',
        goal: '方法学段写全设备、采集、特征定义、权重来源与一致性结果；原始数据与计算脚本一并归档，'
          + '让别的中心能照着复做一遍。',
        outputs: ['方法学段（含采集与判读规范）', '特征计算脚本与原始数据归档'],
        traps: ['只写「采用某型舌诊仪采集」，不写光源与参数',
          '原始图像/脉波不留档，无法复核特征提取是否稳定'],
        links: [
          { href: '#/projects', label: '研究方案 → 论文生成' },
          { href: '#/line/causal', label: '要做「证候与结局」的因果推断，走因果推断线' },
        ],
      },
    ],
  },
  uncertainty: {
    title: '不确定性 · 先证明置信度可信，再谈阈值',
    note: '模型给出 0.8 的概率，不等于 100 例里 80 例阳性。校准、保形预测、选择性预测解决的是三个不同的问题：'
      + '概率准不准、区间有没有覆盖保证、拿不准的时候能不能弃权。三项都要在独立数据上做。',
    checklist: [
      '校准在验证集上拟合、在测试集上评价，不能同一批数据又修又评',
      'ECE 依赖分箱，报告分箱数并同时给 MCE（最大分箱偏差）',
      '温度缩放的参数只在验证集拟合，不能拿测试集调',
      '保形预测的校准集必须与测试集独立（或做交换），覆盖率保证才成立',
      '报告平均预测集大小：覆盖率 90% 但每例输出全部类别，等于没做',
      '选择性预测要写清弃权后由谁接手，以及弃权率在临床流程里可不可接受',
    ],
    stages: [
      {
        cn: '校准评估与修正',
        goal: '先量出概率偏了多少（ECE/MCE 与可靠性图），再决定要不要做温度缩放。多数树模型与深度模型都偏自信，'
          + '不做这一步，后面的阈值全站不住。',
        outputs: ['可靠性分箱图', 'ECE/MCE 表（修正前后对比）'],
        traps: ['在测试集上拟合温度参数，再报测试集校准，等于自证',
          '只报 ECE 不看可靠性图，系统性偏差被平均值掩盖'],
        cmds: ['ece', 'temperature'],
      },
      {
        cn: '保形预测（覆盖保证）',
        goal: '用独立校准集构造预测集，给出有限样本的覆盖率保证。对分类是预测集大小，对回归是区间宽度。',
        outputs: ['名义覆盖率 vs 实际覆盖率', '平均预测集大小'],
        traps: ['校准集与测试集重叠，覆盖率保证失效（会明显高于名义值）',
          '只报覆盖率不报集合大小，实际是把所有类别都输出了一遍'],
        cmds: ['conformal'],
      },
      {
        cn: '选择性预测与报告',
        goal: '按置信度排序，画风险-覆盖率曲线，选一个临床可接受的工作点：弃权多少例、留下的那些准确率多少。',
        outputs: ['风险-覆盖率曲线', '工作点表（覆盖率、弃权率、剩余准确率）'],
        traps: ['只报最高准确率，不报为此弃权了多少例',
          '曲线用测试集选工作点，再报同一测试集的性能'],
        cmds: ['risk_coverage'],
        links: [{ href: '#/line/ml', label: '校准与 DCA 的报告口径：机器学习线的「验证与评价」' }],
      },
    ],
  },
  longitudinal: {
    title: '纵向数据 · 分重复测量与干预评估两条线',
    note: '同一患者多次测量不能当独立样本，这是纵向数据唯一的铁律；其余都是选模型的问题。'
      + '另有一条独立支线是中断时间序列，用于评估政策或流程改动的效果，识别假设与前者不同。',
    checklist: [
      '报告每人测量次数与间隔，以及脱落模式（MCAR / MAR / MNAR）',
      '混合模型报 ICC，并用 LRT 说明随机斜率是否必要',
      'GEE 要写清工作相关结构（独立/可交换/AR1）与稳健 SE',
      '轨迹分析报 k 的选择依据（BIC 或临床可解释性）与每类样本量',
      'ITS 至少 8 个时间点，并处理自相关（Newey-West 或 AR 误差）',
      'LMM 默认假定 MAR；怀疑 MNAR 时做敏感性分析，不能只写「假设随机缺失」',
    ],
    stages: [
      {
        cn: '数据结构与描述', scope: '重复测量',
        goal: '先看每个受试者有几次测量、间隔是否等距、多少人中途脱落。这决定能不能用随机斜率、要不要考虑时间间隔不等。',
        outputs: ['测量次数与间隔分布', '脱落模式图（spaghetti plot）'],
        traps: ['把不等间隔的随访当成等距处理，斜率估计有偏',
          '脱落与结局相关（MNAR）却按完全随机处理'],
        links: [{ href: '#/line/stats', label: '先做描述统计与缺失模式：临床统计线' }],
      },
      {
        cn: '混合模型（个体轨迹）', scope: '重复测量',
        goal: '关心个体轨迹与between/within变异时用 LMM：随机截距起步，用 LRT 判断要不要随机斜率。',
        outputs: ['固定效应表 + 随机效应方差', 'ICC 与 LRT 结果'],
        traps: ['不加随机截距直接 pooled OLS，标准误被低估',
          '随机斜率导致不收敛仍强行报告，不说明简化过程'],
        cmds: ['lmm'],
      },
      {
        cn: '总体平均模型（GEE）', scope: '重复测量',
        goal: '关心群体平均效应时用 GEE，对工作相关结构不敏感，但要选对相关结构并报稳健 SE。',
        outputs: ['边际效应表（OR/β + 稳健 95%CI）', '相关结构选择说明'],
        traps: ['把 GEE 的系数当个体效应解释（它是群体平均）',
          '用模型基础 SE 而不是稳健 SE，聚类内相关被忽略'],
        cmds: ['gee'],
      },
      {
        cn: '轨迹亚组', scope: '重复测量',
        goal: '用截距与斜率做聚类，识别不同的变化模式。k 的选择要有依据，且每类样本量不能太少。',
        outputs: ['轨迹图（各类均值曲线）', '各类样本量与基线特征对比'],
        traps: ['k 靠肉眼挑，不报 BIC 或轮廓系数',
          '某一类只有个位数患者，却当成一种「轨迹表型」讨论'],
        cmds: ['trajectory'],
      },
      {
        cn: '中断时间序列（干预评估）', scope: '干预评估',
        goal: '评估政策或流程改动前后的水平与斜率变化。要有足够的干预前后时间点，并处理自相关。',
        outputs: ['ITS 拟合图（水平/斜率变化）', '自相关处理与新息法的效应估计'],
        traps: ['只有 3–4 个时间点就做 ITS，无法区分趋势与干预',
          '不处理自相关，标准误被低估、P 值虚小'],
        cmds: ['its'],
      },
      {
        cn: '报告与敏感性分析', scope: '两条线共用',
        goal: '把模型选择过程写清（为什么 LMM 而不是 GEE），报告 ICC、随机效应与敏感性分析结果。',
        outputs: ['模型对比表（LMM / GEE）', '敏感性分析（缺失机制、异常值）'],
        traps: ['两种模型结果不一致时只报支持结论的那个',
          '方法学段漏写相关结构与缺失处理方式'],
        links: [
          { href: '#/line/dynamic', label: '需要时间依赖的预测性能，走动态预测线' },
          { href: '#/projects', label: '研究方案 → 论文生成' },
        ],
      },
    ],
  },
  dynamic: {
    title: '动态预测 · 时间零点决定一切',
    note: '动态预测与普通预测模型的区别只有一个：每个时点重新预测，且只能用该时点之前的信息。'
      + '这一步做错（特征窗口跨到未来、随机划分），AUC 会高得离谱，而且是不可复现的高。',
    checklist: [
      '时间零点与预测窗口写清：用多长的历史、预测未来多久内的事件',
      '特征只用时间零点之前的数据，窗口不得跨到未来（含随访化验与出院诊断）',
      '用时间外推验证（滚动重训），不用随机划分',
      '报 AUC 随时间的变化曲线，不只给一个平均 AUC',
      '多个结局定义下重复一次，结论一致性用 Cohen κ 量化',
      '联合模型说明是两步法还是联合似然，以及删失处理方式',
      '在临床决策时点上报告性能（第 3 天、第 7 天），而不是只报「全程」',
    ],
    stages: [
      {
        cn: '面板构造与时间零点',
        goal: '把每次就诊整理成一行，注明该行可用哪些历史信息、要预测未来多久的事件。窗口特征必须严格只看过去。',
        outputs: ['面板结构表（行数、每人次数、窗口定义）', '泄漏自查记录'],
        traps: ['窗口把未来的化验值算进来，模型等于提前看了结果',
          '把出院诊断当入院时的特征，任何模型都会很好'],
        cmds: ['panel'],
      },
      {
        cn: '时间外推验证',
        goal: '按时间切分训练与验证，模拟「用过去的数据预测未来」，并滚动重训看性能是否随时间漂移。',
        outputs: ['动态 AUC 曲线（按时间窗）', '滚动重训的性能表'],
        traps: ['随机划分面板数据，同一患者的不同次就诊跨集',
          '只报一个总 AUC，掩盖了后期的性能衰减'],
        cmds: ['eval'],
      },
      {
        cn: '结局定义稳健性',
        goal: '同一批数据换几种结局定义（不同时间窗、不同严重程度）各跑一遍，看结论是否稳定。',
        outputs: ['各定义 AUC 对比表', '定义间一致性（Cohen κ）'],
        traps: ['只报最好看的那个定义，不报其他定义的衰减',
          '不同定义之间一致性很低，却仍按单一结论讨论'],
        cmds: ['multi'],
      },
      {
        cn: '纵向指标与生存联合建模',
        goal: '当纵向指标（如肌酐、BNP）本身随时间变化且与事件相关时，用联合建模同时处理纵向轨迹与生存结局。',
        outputs: ['联合模型效应表', '与两步法的对比'],
        traps: ['把时变协变量当基线协变量放进 Cox（时间依赖偏倚）',
          '不说明用的是两步法还是联合似然，读者无法判断假设'],
        cmds: ['joint'],
      },
      {
        cn: '报告与临床落地',
        goal: '在具体决策时点报性能与校准，说明模型多久重训一次、上线后如何监测漂移。',
        outputs: ['决策时点性能表（AUC/校准）', '漂移监测方案'],
        traps: ['只在方法学段写「动态更新」，不说更新频率与触发条件',
          '不报校准随时间的变化，只报区分度'],
        links: [
          { href: '#/line/uncertainty', label: '时点级置信度：走不确定性线做校准与保形预测' },
          { href: '#/projects', label: '研究方案 → 论文生成' },
        ],
      },
    ],
  },
  spectra: {
    title: '光谱 · 预处理决定上限',
    note: '光谱建模的分数几乎由预处理决定：散射校正、基线、平滑窗口选错，后面的 PLSR 再好也救不回来。'
      + '所以前两步的篇幅应当比建模多，且每一步都要说明为什么选这个参数。',
    checklist: [
      '采集条件写清：仪器型号、光程、扫描次数、环境温湿度',
      '预处理按散射校正 → 基线 → 平滑/导数的顺序，每步参数给依据',
      '预处理参数只能在训练集上选，不能看完测试集结果再回头调',
      'PLSR 的主成分数用交叉验证选，报 RMSECV 随主成分数的曲线',
      '报 R²、RMSEP、RPD，不只报相关系数',
      '色度指标要说明色空间（CIE Lab / sRGB）与光源',
    ],
    stages: [
      {
        cn: '采集与原始谱检查',
        goal: '先把仪器参数与采集条件固定，再看原始谱有没有饱和、基线漂移、异常样本。',
        outputs: ['采集参数表', '原始谱叠加图与异常样本清单'],
        traps: ['不同批次用不同光程或不同仪器，谱形差异被当成样本差异',
          '饱和或信噪比过低的谱不剔除，直接进预处理'],
        links: [{ href: '#/market?sec=batch', label: '谱图批量预处理与裁剪：技能市场 → 批处理工具' }],
      },
      {
        cn: '预处理',
        goal: '散射校正（SNV/MSC）、去趋势、Savitzky-Golay 平滑与导数，按固定顺序做，参数在训练集上定。',
        outputs: ['预处理前后对比图', '参数选择依据（如平滑窗口与峰宽匹配）'],
        traps: ['先看测试集结果再回头调预处理参数，等于用测试集做选择',
          'SG 窗口大于峰宽，把信号一起平滑掉'],
        cmds: ['pretreat'],
      },
      {
        cn: '建模（PLSR）',
        goal: '偏最小二乘回归建模，主成分数由交叉验证决定，报告 RMSECV 随主成分数的变化与 VIP 排序。',
        outputs: ['RMSECV vs 主成分数曲线', '预测值-实测值散点图与 VIP 表'],
        traps: ['主成分数直接取默认值，不画 RMSECV 曲线',
          '用全部样本做交叉验证又报同一批的预测误差'],
        cmds: ['plsr'],
      },
      {
        cn: '色度与验证',
        goal: '研究涉及颜色（饮片、制剂、食品）时用 CIE Lab 与色差 ΔE 量化；无论定量还是色度，都要独立验证集。',
        outputs: ['验证集性能表（R²/RMSEP/RPD）', '色度参数与 ΔE 表'],
        traps: ['只报训练集 R²，不报独立验证；RPD 低于 2 仍声称可定量',
          '色空间或光源不写，ΔE 无法跨研究比较'],
        cmds: ['color'],
        links: [{ href: '#/projects', label: '研究方案 → 论文生成' }],
      },
    ],
  },
  drug: {
    title: '药物 · 先查配伍，再谈网络',
    note: '网络药理学的通病是「预测了一堆通路，没有一条被验证」。这条线先做中药复方必须做的配伍核查，'
      + '再把预测与验证分开，最后一步明确哪些结论只是计算假设。',
    checklist: [
      '成分来源写清（数据库、批次、含量阈值），不能只写「主要成分」',
      '配伍先查十八反十九畏，这是复方研究的安全底线',
      '成分相似性做一遍聚类，避免同一骨架重复计数',
      '靶点预测用至少两个数据库取交集，并说明阈值',
      '富集分析的背景与物种写清（人/鼠基因集不能混）',
      'QSAR 或对接只能算支持性证据，结论里要区分预测与实验',
    ],
    stages: [
      {
        cn: '配伍与成分核查',
        goal: '先查十八反十九畏与用量冲突，再对成分做指纹聚类，看是否存在同骨架的重复成分把网络撑大。',
        outputs: ['配伍核查表（违规项与剂量）', '成分相似性聚类（Tanimoto）'],
        traps: ['复方研究跳过配伍核查，安全性问题在讨论里也没提',
          '同一骨架的十几个衍生物各算一个节点，网络规模虚高'],
        cmds: ['compat', 'fingerprint'],
      },
      {
        cn: '网络药理与富集',
        goal: '构建成分-靶点-疾病网络，做超几何富集，算拓扑参数找关键节点。',
        outputs: ['网络图与拓扑参数表', '富集气泡图（通路、基因数、FDR）'],
        traps: ['hub 全是文献热门的通用蛋白（如 TP53、AKT1），缺乏药物特异性',
          '只用单一数据库的靶点，网络系统性偏移'],
        cmds: ['network'],
      },
      {
        cn: '计算验证（QSAR）',
        goal: '用指纹加机器学习建 QSAR 模型，或做分子对接，对关键成分的活性做支持性验证。',
        outputs: ['QSAR 模型性能与关键描述符', '待验证成分优先级清单'],
        traps: ['把对接打分当结合亲和力的实测值',
          'QSAR 训练集与测试集有同骨架泄漏，性能虚高'],
        cmds: ['qsar', 'g7_molgraph'],
      },
      {
        cn: '报告与实验设计',
        goal: '结论里分开写「计算预测」与「实验验证」，并据此设计最小可行的体外实验。',
        outputs: ['机制假设清单（可检验形式）', '验证实验方案'],
        traps: ['写成「证实了某成分通过某通路起效」，实际只有计算证据',
          '不设计验证实验，文章停在预测层面'],
        links: [
          { href: '#/line/omics', label: '转录组层面的验证：走组学线的差异表达与富集' },
          { href: '#/projects', label: '研究方案 → 把验证实验排进计划' },
        ],
      },
    ],
  },
  agent: {
    title: '智能体 · 按审稿顺序走',
    note: '这类论文被拒，极少是因为"效果不好"，多数是因为"说不清跟谁比、差多少、代价多大"。'
      + '所以顺序是：先把任务集和判据写死，再冻结工具版本，然后才是跑分；'
      + '消融必须与主结果用同一批任务，否则差值里混的是任务难度，不是组件贡献。',
    checklist: [
      '成功率必须与任务数一起报，并给 95%CI（Wilson）；n<30 的组只作探索性描述',
      '消融在同一批任务上配对做，报 McNemar 精确检验 P 与不一致对数（<10 对说明功效不足）',
      '失败类型分布与典型失败案例必须有；只放成功样例，评审会怀疑选择性报告',
      '写清模型版本、温度、最大步数、prompt 版本、工具实现版本 —— 缺一项就无法复现',
      '报单任务成本（token 或金额）与延迟；智能体的实用性主要看这两项',
      '成功判据由谁判：规则判定还是人工双评，双评要给 Kappa',
      '评测集不得与示例、few-shot、训练数据重叠；调 prompt 时不能看评测结果',
      '对照里必须有单轮 RAG 与固定流水线；声称"多智能体"要有路由或证据归因',
    ],
    stages: [
      {
        cn: '任务集与成功判据',
        scope: '先定题，再跑分',
        goal: '把"任务从哪来、什么算做对"写死。任务集决定结论的适用范围，判据决定成功率'
          + '的含义 —— 这两件事后置修改，等于整批实验重做。',
        outputs: ['Table 1 任务集构成（类别 / 来源 / 划分）', '判据定义段（规则 or 人工双评 + Kappa）'],
        traps: ['任务与 prompt 里的 few-shot 示例重叠，评测集实际已被"看过"',
          '事后按结果改判据（原本判错的改成对），这是最容易被撤稿的做法'],
        cmds: ['template', 'audit'],
        links: [{ href: '#/datasets', label: '任务素材：数据集与外部导航' }],
      },
      {
        cn: '工具与技能冻结',
        scope: '能力边界先于能力表现',
        goal: '把工具列成签名（名称 / 参数 / 返回）并冻结版本，技能卡约束调用顺序与禁忌。'
          + '工具集合一变，历史成功率就不可比 —— 论文里必须给出冻结后的清单。',
        outputs: ['附表 工具清单与签名', '技能卡（适用场景 / 禁忌 / 失败处理）'],
        traps: ['实验中途加了一个工具、成功率涨 5 点，却当成方法改进',
          '只写"接入了 N 个工具"不写参数与权限，读者无法判断可执行范围'],
        cmds: ['skills'],
      },
      {
        cn: '规划-执行-观察（轨迹采集）',
        scope: '每条任务留一条完整轨迹',
        goal: '固定步数上限、温度与 prompt 版本，跑完整个任务集，把每一步的工具、参数、'
          + '观察与耗时都落表。轨迹是这类论文的原始数据：没有轨迹，只剩结论，无法被检验。',
        outputs: ['轨迹表（每任务一行，含 steps / cost / error_type）', '附录：典型轨迹与失败轨迹各 2 条'],
        traps: ['只存最终答案不存中间步骤，审稿人无法判断是"推理"还是"猜对"',
          '步数上限设得远高于平均步数，失败样本全被"未收敛"吃掉，问题被掩盖'],
        cmds: ['run'],
        links: [{ href: '#/run/kunai_std.agent.bench:eval_traces', label: '拿到轨迹后直接算指标' }],
      },
      {
        cn: '主结果',
        scope: '成功率必须带区间',
        goal: '成功率、95%CI、步数、工具调用有效率、单任务成本一起报。四件事同表，读者才能'
          + '判断高成功率是不是靠多跑几步、多烧钱换来的。',
        outputs: ['Table 2 主结果（成功率 95%CI / 步数 / 工具 / 成本）',
          'Figure 2 成功率点区间图', 'Figure 3 失败类型分布'],
        traps: ['只报一个百分比，没有 n 与区间',
          '超时或报错的任务被静默剔除，成功率虚高（应记为失败并列进失败类型）'],
        cmds: ['eval'],
      },
      {
        cn: '消融与对照',
        scope: '配对检验，不是比两个百分比',
        goal: '同一批任务上逐个去掉组件（规划 / 工具 / 检索 / 多智能体），用 McNemar 判断差异'
          + '是否成立；再做"预算相同"的对照（同 token、同步数），否则赢的可能是算力。',
        outputs: ['Table 3 消融表（Δ + 95%CI + P）', 'Figure 4 逐任务变化'],
        traps: ['两组跑不同任务集，差值里混的是任务难度',
          '只和更弱的自己比，不与单轮 RAG / 固定流水线比，增量主张不成立'],
        cmds: ['ablate', 'train'],
        links: [
          { href: '#/line/llm', label: '对照基线：单轮 RAG 与直接问答（大模型线）' },
          { href: '#/figures/abilities', label: '换更强的底座或路由：看能力清单里的智能体条目' },
        ],
      },
      {
        cn: '复现包与稿件',
        scope: '方法段按五小节写',
        goal: '归档模型版本、温度、prompt 版本、工具版本、任务集版本、种子与全部轨迹。'
          + '方法段固定五小节：任务 — 工具 — 循环 — 判据 — 指标，逐节对应上面的产出。',
        outputs: ['复现包（配置 + 轨迹 + 运行目录）', '方法段五小节草稿', '失败案例附录'],
        traps: ['模型只写"GPT-4 级别"，无法复现，也不会被当作可比较的基线',
          '温度、最大步数不写，别人重跑得不到同一个数'],
        cmds: [],
        links: [
          { href: '#/jobs', label: '运行记录：取回每次运行的参数与产物' },
          { href: '#/papers', label: '论文复现：对照同系列论文的写法' },
        ],
      },
    ],
  },

  serving: {
    title: '投稿交付 · 从跑完到能投',
    note: '审稿人不会看截图，只看两件事：数字能不能复算、图和表合不合规。'
      + '这条线把这两件事拆成可检查的步骤 —— 环境写得出、参数留得下、图够不够清楚、'
      + '附表有没有标识符、打包后别人能不能重跑。全部只读文件系统，不改你的任何产物。',
    checklist: [
      '图 ≥300 dpi；单栏 85 mm、双栏 170 mm，导出前就按栏宽定 figsize，别事后缩',
      '正文图号与文件一一对应，补充材料统一 S1/S2 编号，图注单独成段',
      '附表与补充材料不含姓名、住院号、身份证、电话等直接标识符',
      'Methods 写清软件与版本（Python/R、关键包、模型权重版本）',
      '所有随机过程有种子，结果能按 runs/ 里记录的参数重放',
      '数据可用性写具体途径：公开库给库名与访问日期，院内数据给伦理批号与申请流程',
      '代码可用性给仓库地址或复现包，并注明许可证',
      '保留中间产物与失败运行，审稿人要复算具体数字时能回溯',
    ],
    stages: [
      {
        cn: '环境与版本冻结',
        scope: '先写死版本，再谈结果',
        goal: '把 Python、关键包、GPU 与代码版本记下来，直接对应 Methods 的"软件与版本"一段。'
          + '版本没写全是复算失败最常见的原因，而它只需要一条命令就能避免。',
        outputs: ['环境快照表（包版本 / 硬件 / 代码版本）', 'Methods 可用的软件版本一句'],
        traps: ['只写"Python 3.x"，不写包版本；numpy / pandas 大版本会改默认行为',
          '代码没纳入版本控制，出问题无法定位是哪次改动引入的'],
        cmds: ['env'],
      },
      {
        cn: '运行留痕与参数固化',
        scope: '每次跑都留命令、参数、产物',
        goal: '每次分析都在 runs/ 下留一个目录：图、表、指标，加上 params.json。'
          + '没有参数，图就是"看起来对"，别人既复算不了也质疑不了。',
        outputs: ['runs/<id>/：figures、tables、metrics.json、params.json', '运行记录页可回溯每次的参数'],
        traps: ['只留最终图，中间产物删掉，审稿人要复算某个数字时无法回溯',
          '手工修过图却没重跑，图与表里的数字对不上'],
        cmds: [],
        links: [
          { href: '#/jobs', label: '运行记录：查每次的命令、参数与产物' },
          { href: '#/figures', label: '图不满意就重画：数据作图模板' },
        ],
      },
      {
        cn: '产物清单与图表编号',
        scope: '先数清楚有几个图几张表',
        goal: '把最近几次运行的图与表列成清单，给出建议编号、像素、按 dpi 折算的宽度。'
          + '投稿前一天才发现 Figure 4 是 150 dpi，通常来不及重画。',
        outputs: ['图表清单（像素 / dpi / 宽 mm / 行列数）', '图宽与单双栏的对照图'],
        traps: ['清单里的图号与正文引用对不上，返修时被要求逐张重编',
          '只提交"最终版"图，正文里引用的中间版本没留下'],
        cmds: ['inventory'],
      },
      {
        cn: '投稿素材体检',
        scope: '按期刊硬要求过一遍',
        goal: '查 dpi、栏宽、文件命名与附表标识符。只报投稿系统会卡住的问题，不评价审美；'
          + '级别分高/中/低，高优先是会被退改或违反伦理要求的。',
        outputs: ['问题清单（对象 / 问题 / 怎么改）', '分辨率分布图'],
        traps: ['图名带空格或中文，投稿系统重命名后与正文对不上',
          '附表里留着住院号或姓名，技术审查阶段直接退回'],
        cmds: ['precheck'],
      },
      {
        cn: '复现包',
        scope: '产物 + 参数 + 环境 + 说明',
        goal: '把运行目录、参数、环境快照与 README 打成一个 zip。原始数据默认不打包：'
          + '多数临床数据不能再分发，README 里留出获取途径的位置更符合数据可用性要求。',
        outputs: ['repro-<时间>.zip（README / environment.csv / inventory.csv / runs/）',
          '数据可用性声明草稿'],
        traps: ['包体过大：补充材料上限多在 100–500 MB，塞满中间图会被退回',
          'README 只写"数据可向作者索取"，越来越多期刊要求写具体流程与时限'],
        cmds: ['bundle'],
      },
      {
        cn: '对外服务与可用性声明',
        scope: '让合作者能复算',
        goal: '需要给合作者或审稿人一个可跑的入口时，用本地 HTTP 服务把方案与运行记录暴露出去；'
          + '同时把代码可用性与数据可用性两段写进稿件。',
        outputs: ['服务实例与接口自检结果', 'Code / Data availability 两段'],
        traps: ['直接把带患者数据的服务开到公网，既违规也没必要',
          '可用性声明只写"见补充材料"，补充材料里却没有对应文件'],
        cmds: ['本地服务'],
        links: [
          { href: '#/papers', label: '论文复现：对照同类论文的交付方式' },
          { href: '#/datasets', label: '数据集：数据来源与访问方式' },
        ],
      },
    ],
  },

  solutions: {
    title: '方案编排 · 从设计到可复核的分析',
    note: '方法学审稿问的往往不是"结果好不好"，而是"这套分析是不是事先定好的"。'
      + '这条线把研究设计写成一份可执行、可体检、可留痕的方案文件：'
      + '设计 → 规格 → 体检 → 执行 → 汇总，每一步都留得下证据。'
      + '模板是骨架不是答案 —— 体检会直接指出骨架里必须先改的地方。',
    checklist: [
      '方案在跑之前定稿留档；改一版存一版，不要覆盖上一版',
      '变量筛选必须在数据划分之后（默认模板是先筛后分，这项要手工调整）',
      '预测模型报三件套：区分度（AUC + 95%CI）、校准（曲线 + ICI）、临床净获益（DCA）',
      '生存分析给 HR + 95%CI 与 PH 假设结果，删失与缺失比例写清',
      '每步产物留在各自 run 目录，中间表不删，失败日志也留着',
      '改了上游参数要全量重跑（force），只续跑下游会吃到旧产物',
      'Methods 写清软件版本、检验方法与缺失处理方式',
      '方案文件随复现包归档，作为"预定义分析"的证据',
    ],
    stages: [
      {
        cn: '选研究设计',
        scope: '先定设计，再谈跑什么',
        goal: '5 个骨架分别对应预测模型、生存分析、影像组学二分类/生存与调参。'
          + '选错骨架，后面每一步的产出都对不上论文的研究设计。',
        outputs: ['设计卡：任务类型 / 步骤数 / 说明', '与论文研究设计对应的分析清单'],
        traps: ['先跑再补设计，最后加一句"探索性分析"兜底',
          '把调参模板当建模模板用，结果缺基线表与校准'],
        cmds: ['方案模板'],
      },
      {
        cn: '生成方案规格',
        scope: '模板 + 你的列名 → 一份可入库的文件',
        goal: '把模板固化成 *.solution.json，填上自己的结局、暴露与协变量。'
          + '这份文件就是论文的 Analysis plan：执行前定稿，改一版存一版。',
        outputs: ['<id>.solution.json（含数据路径与全部变量）', '步骤表与变量表'],
        traps: ['方案里留着默认列名（label / age / crp），跑到那一步才发现列不存在',
          '改完参数直接覆盖原文件，评审要"预定义方案"时拿不出执行前那一版'],
        cmds: ['方案编排'],
      },
      {
        cn: '方案体检',
        scope: '跑之前先挑错',
        goal: '核对列名、调用路径、依赖关系与环节完整性。最常命中的是两条：'
          + '预测模型没有校准与 DCA；变量筛选发生在划分之前（默认模板就是这样）。',
        outputs: ['问题清单（高 / 中 / 低 + 怎么改）', '步骤顺序核对结果'],
        traps: ['筛选用了全体样本，AUC 会虚高 —— 这是这类论文最常见的硬伤',
          '只报 AUC，不报校准与临床净获益'],
        cmds: ['体检'],
        links: [{ href: '#/figures', label: '补校准 / DCA 图：数据作图里的统计与模型' }],
      },
      {
        cn: '逐步执行',
        scope: '按依赖顺序跑，每步留痕',
        goal: '状态写 state.json，失败留 traceback，已成功的步骤默认跳过。'
          + '改上游参数时必须 force 全量重跑，否则下游吃的是旧产物。',
        outputs: ['state.json（每步状态与耗时）', '各步 run 目录（图 / 表 / 指标）', 'logs/'],
        traps: ['改了上游参数却用续跑，下游还是旧结果，图与方案对不上',
          '只留最终表，中间产物与失败日志都删了，审稿人要复算时无从下手'],
        cmds: ['执行'],
      },
      {
        cn: '结果汇总与 Methods',
        scope: '状态、产物、方法段一次给齐',
        goal: '把每步状态、图、表与关键指标汇成一张表，同时生成只描述方法、'
          + '不含任何结果数字的 Methods 骨架 —— 数字必须从产物取，换数据才不会对不上。',
        outputs: ['步骤状态表（含关键指标）', '产物清单（图 / 表）', 'Methods 段落骨架'],
        traps: ['把骨架里的方法句直接当 Methods 交，缺软件版本与检验细节',
          '手抄指标进正文，改了方案却没同步，最后图表与文字打架'],
        cmds: ['汇总'],
      },
      {
        cn: '成稿与归档',
        scope: '方案文件也要进复现包',
        goal: '方案文件、各步产物与复现包一起归档。投稿材料走「投稿交付」的清单、体检与打包，'
          + '那里会把图号表号、dpi 与标识符一并查掉。',
        outputs: ['复现包（含 *.solution.json）', 'Code / Data availability 两段'],
        traps: ['方案文件不随稿归档，"预定义分析"就只是一句自述',
          '补充材料只有最终表，缺中间过程，复算时给不出对应数字'],
        cmds: [],
        links: [
          { href: '#/line/serving', label: '投稿交付：清单 / 体检 / 复现包' },
          { href: '#/papers', label: '论文复现：对照同类的分析计划写法' },
        ],
      },
    ],
  },

  kg: {
    title: '知识图谱 · 从三元组到可评测的问答',
    note: '图谱类论文最容易被打的两处：图从哪来、答得准不准。'
      + '这条线把两件事都变成可检查的表 —— 建图 → 体检 → 查询 → 问答 → 评测，'
      + '清洗前后的条数、实体是否归一、答对时依据对不对，都有数可查。',
    checklist: [
      '报图谱规模：实体数、关系类型数、三元组数、平均度数',
      '报清洗过程：原始条数 → 去重 / 自环 / 空值 → 入图条数，三级数字都要给',
      '实体归一化规则写清（大小写、别名、全半角）；合并前后必须重新评测',
      '报碎片化程度：只出现一次的实体占比，它决定多跳查询能走多远',
      '抽取任务报 P/R/F1（精确匹配 + 实体级），并给人工抽检条数与 Kappa',
      '问答报 EM / F1 + 弃答率 + 证据命中率，同时给错例，不只放成功案例',
      '每个回答要能回溯到支撑三元组；只给答案不给证据，等于不可验证',
      '本体来源（指南 / 词典 / 专家共识）、图数据库与工具版本写清',
    ],
    stages: [
      {
        cn: '三元组与本体约束',
        scope: '先把图建出来，并把规则写清',
        goal: '从 CSV 建图，指定头实体 / 关系 / 尾实体列，关系名做规范化。'
          + '这一步的列名与归一化规则，就是方法段里"图谱如何构建"的全部内容。',
        outputs: ['入图三元组表', 'graph.jsonl（供查询与 GraphRAG 复用）', '实体数 / 关系类型数'],
        traps: ['关系名不归一（属于 / 隶属于 / belongs_to 并存），统计时关系类型翻倍',
          '实体不 strip 直接入图，空格差异变成两个实体'],
        cmds: ['build'],
      },
      {
        cn: '图谱体检',
        scope: '清洗掉了什么，必须有数',
        goal: '数清去重、自环、空值，找出近重复实体（T2DM / t2dm / ２型糖尿病），'
          + '看度数分布与碎片化程度。这就是图谱论文的 Table 1 与数据清洗一段。',
        outputs: ['概览表（原始 → 空值 / 重复 / 自环 → 入图）', '度数分布与高频实体图', '问题清单'],
        traps: ['只报"入图 N 条"，不报清洗掉多少，读者无法判断筛选是否影响结论',
          '大小写 / 全半角变体没合并，实体数与度数全部虚高'],
        cmds: ['audit'],
      },
      {
        cn: '查询与子图验证',
        scope: '抽查几个实体，看多跳能不能走通',
        goal: '对关键实体查邻居、多跳与路径，确认图的连接是否符合医学常识。'
          + '碎片化的图在这里会立刻暴露：两跳都走不通。',
        outputs: ['邻居 / 路径查询结果', '关键实体的子图'],
        traps: ['只查"好查"的实体，回避稀疏区域',
          '跳数（hops）不写进方法，别人复现出来的子图不一样'],
        cmds: ['query'],
      },
      {
        cn: 'GraphRAG 问答',
        scope: '答案必须能指回三元组',
        goal: '先从图里检索子图，再让模型基于子图作答。每一步都要留下命中的三元组，'
          + '否则答对也不知道是靠图还是靠模型记忆。',
        outputs: ['问答结果 + 命中子图', '每题引用的三元组'],
        traps: ['模型没用到子图，纯靠参数记忆作答，这类"GraphRAG"经不起消融',
          '检索 hop 与 max_triples 不固定，同一问题两次结果不同'],
        cmds: ['graphrag'],
        links: [{ href: '#/assistant', label: '需要换模型或改提示词：科研工作台' }],
      },
      {
        cn: '问答评测',
        scope: 'EM / F1 / 弃答 / 证据命中',
        goal: '在金标准问答集上打分，并给出错例表。证据命中率低于 EM 时，'
          + '说明有相当一部分"答对了但依据不对"，这在图谱论文里是硬伤。',
        outputs: ['汇总表（EM / F1 / 弃答率 / 证据命中率）', '错例表', '评测柱状图'],
        traps: ['只挑答得好的问题展示，不报总体与错例',
          '字符 F1 高就当医学正确，实际结论可能反了 —— 错例必须逐条看'],
        cmds: ['qa_eval'],
      },
      {
        cn: '图学习与成稿',
        scope: '可选：GNN 冷启动；最后归档',
        goal: '实体或关系冷启动场景可加图神经网络；定稿时把图谱统计、问答指标与'
          + '复现包一起归档，投稿材料走「投稿交付」。',
        outputs: ['GNN 冷启动对照（可选）', '复现包（含 graph.jsonl 与问答集）'],
        traps: ['图神经网络的划分没按实体切分，同一实体的边同时出现在训练与测试',
          '问答集与复现包不一起归档，别人无法复核指标'],
        cmds: ['g4_gnn'],
        links: [
          { href: '#/line/serving', label: '投稿交付：清单 / 体检 / 复现包' },
          { href: '#/papers', label: '论文复现：对照同类图谱论文的写法' },
        ],
      },
    ],
  },

};

/** 按名取命令对象（caps 的 name 是短名，如 split / train）。 */
/* 原「缺口复现」的 13 个实验已按方法并入各领域线路。只进「全部命令」表还不够 ——
 * 工作流页才是用户真正从头读到尾的那一页，所以把它们挂到对应线路的附录里。
 * 名字必须与能力目录的 name 完全一致：cmdRow() 找不到会静默跳过，test_line_gap_appendix 会盯。
 */
const GAP_APPENDIX = {
  dl: ['自监督预训练', '影像报告生成', '条件扩散生成', 'DDP 等价性与加速比'],
  ml: ['联邦学习（单机多进程）'],
  kg: ['图神经网络冷启动'],
  omics: ['bulk 反卷积'],
  drug: ['分子图学习'],
  llm: ['可训练智能体路由'],
  tcm: ['证候层级评测', '舌面三路深度融合'],
  radiomics: ['分割-组学一致性'],
};
Object.keys(GAP_APPENDIX).forEach((k) => {
  const wf = LINE_WORKFLOW[k];
  if (!wf) return;
  wf.appendix = (wf.appendix || []).concat([{
    cn: '可复现实验',
    desc: '能在本机跑的复现实验（torch / scipy），日常不必跑，需要复现某个方法时再点',
    cmds: GAP_APPENDIX[k],
  }]);
});

function capByName(all, name) {
  return all.find((c) => c.name === name) || null;
}

function renderWorkflow(view, key, all, wf) {
  const cmdRow = (name) => {
    const c = capByName(all, name);
    if (!c) return '';
    const req = (c.params || []).filter((p) => p.required).length;
    return '<div class="wf-cmd"><a class="btn sm" href="#/run/'
      + encodeURIComponent(c.entry) + '">运行</a>'
      + '<b class="mono">' + esc(c.name) + '</b>'
      + '<span class="sub">' + esc(c.desc || '') + '</span>'
      + '<span class="wf-dep">' + (c.params || []).length + (req ? ' 参 · 必填 ' + req : ' 参')
      + (c.error ? ' · 不可用' : '') + '</span></div>';
  };

  view.innerHTML = ''
    + '<div class="card tight"><h2 style="margin:0 0 6px">' + esc(wf.title) + '</h2>'
    + '  <div class="sub">' + esc(wf.note) + '</div>'
    + '  <div class="wf-check"><b>投稿前逐条自查</b><ol>'
    + wf.checklist.map((x) => '<li>' + esc(x) + '</li>').join('')
    + '</ol></div></div>'
    + '<div class="wf" id="wf-body">'
    + wf.stages.map((s, i) => ''
      + '<div class="wf-stage"><div class="wf-no">' + (i + 1) + '</div>'
      + '  <div class="wf-body">'
      + '    <div class="row spread"><span class="row" style="gap:8px">'
      + '      <b class="wf-h">' + esc(s.cn) + '</b>'
      + (s.scope ? '<span class="wf-scope">' + esc(s.scope) + '</span>' : '') + '</span>'
      + '      <span class="sub">产出 ' + s.outputs.length + ' 项</span></div>'
      + '    <div class="wf-goal">' + esc(s.goal) + '</div>'
      + '    <div class="wf-row">' + s.outputs.map((o) =>
        '<span class="wf-tag out">' + esc(o) + '</span>').join('') + '</div>'
      + '    <div class="wf-trap">常被挑错：' + s.traps.map(esc).join('；') + '</div>'
      + '    <div class="wf-cmds">' + (s.cmds || []).map(cmdRow).join('') + '</div>'
      + ((s.links || []).length ? '<div class="wf-links">' + s.links.map((l) =>
        '<a class="wf-link" href="' + esc(l.href) + '">' + esc(l.label) + ' →</a>').join('')
        + '</div>' : '')
      + '</div></div>').join('')
    + '</div>'
    + (wf.appendix ? '<div class="card" style="margin-top:12px"><b class="wf-h">附：工具性命令</b>'
      + wf.appendix.map((a) => '<div style="margin-top:8px"><div class="sub">'
        + esc(a.cn) + ' — ' + esc(a.desc) + '</div><div class="wf-cmds">'
        + a.cmds.map(cmdRow).join('') + '</div></div>').join('') + '</div>' : '')
    + '<div class="card tight" style="margin-top:12px"><div class="row spread">'
    + '  <span class="sub">需要看参数细节或直接跑某条命令时，切到完整命令表。</span>'
    + (key === 'ml' ? '<a class="btn sm ghost" href="#/ml">打开四步建模向导</a>' : '')
    + '</div></div>';
}

/* ---------------- 能力线（按功能分组 + 命令表格） ---------------- */
Pages.line = function (view, key) {
  const all = ((App.catalog && App.catalog.caps) || []).filter((c) => c.line === key);
  const meta = LINE_META[key] || { desc: '' };
  const cn = (all[0] && all[0].line_cn) || key;
  setTitle(cn, '<a href="#/">概览</a> / 研究入口 / ' + esc(cn), key);

  // 有论文工作流定义的线（机器学习、大模型），先给阶段视图；
  // 想按命令查参数时仍可切回下面的完整表格
  const wf = LINE_WORKFLOW[key];
  if (wf) {
    view.innerHTML = '<div class="tabs" id="line-view-tabs" style="margin-bottom:12px">'
      + '<button class="tab on" data-v="wf">工作流</button>'
      + '<button class="tab" data-v="table">全部命令 ' + all.length + '</button></div>'
      + '<div id="line-body"></div>';
    const paint = (v) => {
      const host = $('#line-body');
      host.innerHTML = '';
      if (v === 'wf') renderWorkflow(host, key, all, wf);
      else renderLineTable(host, key, all, meta);
    };
    $('#line-view-tabs').addEventListener('click', (e) => {
      const b = e.target.closest('button[data-v]');
      if (!b) return;
      $$('#line-view-tabs .tab').forEach((x) => x.classList.toggle('on', x === b));
      paint(b.dataset.v);
    });
    paint('wf');
    return;
  }

  renderLineTable(view, key, all, meta);
};

/** 通用命令表：按后端 group 分组，保留搜索与全量浏览。 */
function renderLineTable(view, key, all, meta) {
  const order = [];
  const buckets = {};
  all.forEach((c) => {
    const g = c.group || '其他';
    if (!buckets[g]) { buckets[g] = []; order.push(g); }
    buckets[g].push(c);
  });

  const state = { g: '__all__', kw: '' };
  view.innerHTML = ''
    + '<div class="card tight"><div class="row spread" style="gap:12px">'
    + '  <div class="sub">' + esc(meta.desc || '选择命令 → 填参数 → 运行，结果落 runs/') + '</div>'
    + '  <input class="search" id="cap-search" placeholder="搜命令名或说明…">'
    + '</div>'
    + '<div class="tabs" id="cap-tabs" style="margin-top:10px"></div></div>'
    + '<div class="card" style="padding:0;overflow:hidden">'
    + '<table class="grid"><thead><tr>'
    + '<th style="width:170px">命令</th><th>说明</th><th style="width:100px">参数</th>'
    + '<th style="width:120px">依赖</th><th style="width:88px">操作</th>'
    + '</tr></thead><tbody id="cap-body"></tbody></table></div>';

  const tabs = $('#cap-tabs');
  tabs.innerHTML = [{ k: '__all__', label: '全部', n: all.length }]
    .concat(order.map((g) => ({ k: g, label: g, n: buckets[g].length })))
    .map((t) => '<button class="tab' + (t.k === state.g ? ' on' : '') + '" data-g="'
      + esc(t.k) + '">' + esc(t.label) + '<i>' + t.n + '</i></button>').join('');

  const rowOf = (c) => {
    const req = (c.params || []).filter((p) => p.required).length;
    return '<tr><td class="mono">' + esc(c.name) + '</td>'
      + '<td>' + esc(c.desc || '') + (c.error ? ' <span class="badge err">不可用</span>' : '')
      + '</td>'
      + '<td class="sub">' + (c.params || []).length + (req ? ' · 必填 ' + req : '') + '</td>'
      + '<td>' + (c.needs || []).map((n) => '<span class="badge '
        + (n === 'torch' ? 'torch' : '') + '">' + esc(n) + '</span>').join(' ') + '</td>'
      + '<td><a class="btn sm" href="#/run/' + encodeURIComponent(c.entry) + '">运行</a></td></tr>';
  };

  const render = () => {
    const kw = state.kw.toLowerCase();
    let html = '';
    if (state.g === '__all__') {
      order.forEach((g) => {
        const list = buckets[g].filter((c) => !kw
          || (c.name + c.desc).toLowerCase().includes(kw));
        if (!list.length) return;
        html += '<tr class="grp"><td colspan="5">' + esc(g) + ' · ' + list.length + '</td></tr>'
          + list.map(rowOf).join('');
      });
    } else {
      const list = buckets[state.g].filter((c) => !kw
        || (c.name + c.desc).toLowerCase().includes(kw));
      html = list.length ? list.map(rowOf).join('')
        : '<tr><td colspan="5" class="empty">没有匹配的命令</td></tr>';
    }
    $('#cap-body').innerHTML = html || '<tr><td colspan="5" class="empty">没有匹配的命令</td></tr>';
  };

  tabs.addEventListener('click', (e) => {
    const b = e.target.closest('button[data-g]');
    if (!b) return;
    state.g = b.dataset.g;
    $$('.tab', tabs).forEach((x) => x.classList.toggle('on', x === b));
    render();
  });
  $('#cap-search').addEventListener('input', (e) => { state.kw = e.target.value; render(); });
  render();
};

/* ---------------- 临床统计（研究步骤 + 方法条 + 表单） ----------------
 * 左边一列是研究步骤（按 STATS_STAGES 的顺序），右边先给当前步骤的全部方法，
 * 下面挂选中方法的表单。地址仍是 #/stats/<entry>，步骤由方法反推，旧书签照常可用。 */
function statsStages(caps) {
  const byName = {};
  caps.forEach((c) => { byName[c.name] = c; });
  const used = new Set();
  const stages = STATS_STAGES.map((s) => {
    const items = [];
    s.names.forEach((n) => {
      const c = byName[n];
      if (c && !used.has(n)) { used.add(n); items.push(c); }
    });
    return { k: s.k, cn: s.cn, hint: s.hint, items };
  });
  const rest = caps.filter((c) => !used.has(c.name));
  if (rest.length) stages.push({ k: 'other', cn: '其他方法', hint: '还没归入研究步骤的入口', items: rest });
  return stages.filter((s) => s.items.length);
}

Pages.stats = function (view, entry) {
  const caps = ((App.catalog && App.catalog.caps) || []).filter((c) => c.line === 'stats');
  setTitle('临床统计', '<a href="#/">概览</a> / 研究入口 / 临床统计', 'stats');
  if (!caps.length) {
    view.innerHTML = '<div class="empty">统计方法目录还没载入。后端首次启动要导出命令签名，几秒后刷新。</div>';
    return;
  }
  const stages = statsStages(caps);
  const cap = caps.find((c) => c.entry === entry) || stages[0].items[0];
  const si = Math.max(0, stages.findIndex((s) => s.items.includes(cap)));
  const st = stages[si];
  const [, guidance, follow] = STATS_GUIDE[st.k] || ['misc', st.hint, []];
  const section = { design: '研究准备', cmp: '按研究目的选择', meta: '证据合成' };
  const chip = (c, group) => '<button type="button" class="sx-m' + (c === cap ? ' on' : '')
    + '" data-entry="' + esc(c.entry) + '" title="' + esc(c.desc || c.name) + '"'
    + (c === cap ? ' aria-current="true"' : '') + '>' + esc(titleOf(c))
    + (STATS_R.has(c.name) ? '<i class="sx-r" title="R 实现">R</i>' : '')
    + (group ? '<small class="sx-in">' + esc(group) + '</small>' : '') + '</button>';
  const links = follow.map((key) => {
    const stage = stages.find((s) => s.k === key);
    const item = stage ? stage.items[0] : caps.find((c) => c.name === key);
    if (!item || item === cap) return '';
    return '<button type="button" data-entry="' + esc(item.entry) + '">'
      + esc(stage ? stage.cn : titleOf(item)) + ic('arrowRight', 14) + '</button>';
  });

  view.innerHTML = '<div class="sx" data-tone="meth">'
    + '<nav class="sx-rail" id="stats-tree" aria-label="研究流程">'
    + '<div class="sx-label"><strong>研究流程</strong><span>' + caps.length + ' 种方法</span></div>'
    + '<input type="search" id="sx-q" aria-label="搜索全部统计方法" placeholder="搜索方法、缩写或关键词">'
    + '<ol class="sx-steps">'
    + stages.map((s, i) => '<li>' + (section[s.k] ? '<div class="sx-group">' + section[s.k] + '</div>' : '')
      + '<button type="button" class="sx-step' + (i === si ? ' on' : '') + '" data-stage="' + i
      + '"' + (i === si ? ' aria-current="step"' : '') + ' title="' + esc(s.hint) + '">'
      + ic((STATS_GUIDE[s.k] || ['misc'])[0], 17)
      + '<span class="sx-t"><b>' + esc(s.cn) + '</b><small>' + esc(s.hint) + '</small></span>'
      + '<span class="sx-c">' + s.items.length + '</span></button></li>').join('')
    + '</ol><div class="sx-rstat" id="stats-rbadge">R 引擎检测中</div></nav>'
    + '<section class="sx-main"><header class="sx-head" id="sx-head">'
    + '<div class="sx-hl"><h2>' + esc(st.cn) + '</h2><span id="sx-count" aria-live="polite"></span>'
    + '<button type="button" id="sx-more" aria-controls="sx-ms"></button></div>'
    + '<div class="sx-ms" id="sx-ms"></div>'
    + '<div class="sx-guide">' + ic('approve', 17) + '<span>' + esc(guidance) + '</span></div>'
    + '</header><div id="stats-runner"></div>'
    + '<footer class="sx-next"><span>可接着做</span>' + links.join('')
    + '<a href="#/figures">数据作图' + ic('arrowRight', 14) + '</a></footer></section></div>';

  const ms = $('#sx-ms');
  const search = $('#sx-q');
  const more = $('#sx-more');
  let expanded = false;
  function drawMethods() {
    const kw = search.value.trim().toLowerCase();
    const matches = kw ? caps.filter((c) => [titleOf(c), c.name, c.desc, c.entry.split(':').pop()]
      .join(' ').toLowerCase().includes(kw)) : st.items;
    const collapse = !kw && matches.length > 8;
    more.hidden = !collapse;
    more.textContent = expanded ? '收起' : '全部方法';
    more.setAttribute('aria-expanded', String(expanded));
    $('#sx-count').textContent = kw ? '搜索结果 · ' + matches.length : matches.length + ' 种方法';
    ms.classList.toggle('searching', !!kw);
    ms.innerHTML = matches.map((c, i) => {
      const html = chip(c, kw && stages.find((s) => s.items.includes(c)).cn);
      return collapse && !expanded && i >= 7 && c !== cap ? html.replace('<button ', '<button hidden ') : html;
    }).join('') || '<span class="sub">没有匹配的方法，请尝试其他名称或缩写。</span>';
    ms.scrollTop = 0;
    $('.sx-guide', view).hidden = !!kw;
  }
  drawMethods();
  more.onclick = () => { expanded = !expanded; drawMethods(); };
  search.oninput = drawMethods;
  search.onkeydown = (e) => {
    if (e.key === 'Escape') { search.value = ''; drawMethods(); }
    if (e.key === 'Enter') ms.querySelector('button')?.click();
  };
  $('.sx', view).addEventListener('click', (e) => {
    const button = e.target.closest('[data-entry], [data-stage]');
    if (!button) return;
    const target = button.dataset.entry || stages[+button.dataset.stage].items[0].entry;
    if (target === cap.entry) { search.value = ''; drawMethods(); return; }
    location.hash = '#/stats/' + encodeURIComponent(target);
  });


  // R 状态：让用户知道这批方法是 R 算的还是 Python 兜底
  const rb = $('#stats-rbadge');
  api('/api/env/r').then((d) => {
    if (d.available && !(d.missing || []).length) {
      const v = String(d.version || '').match(/\d+\.\d+(?:\.\d+)?/);
      rb.dataset.s = 'ok';
      rb.innerHTML = '<span class="sx-dot"></span>R ' + esc(v ? v[0] : '') + ' 已启用，标 R 的方法由 R 计算';
    } else if (d.available) {
      rb.dataset.s = 'warn';
      rb.innerHTML = '<span class="sx-dot"></span>R 缺包：' + esc((d.missing || []).join('、'))
        + '，相关方法回退 Python';
    } else {
      rb.dataset.s = 'err';
      rb.innerHTML = '<span class="sx-dot"></span>R 未就绪，标 R 的方法回退 Python';
    }
  }).catch(() => { rb.remove(); });

  // 窄屏下步骤列表是横向滚动条：深链接到第 10 步时，当前步骤会在屏幕外
  const onStep = $('.sx-step.on');
  if (onStep && window.matchMedia && window.matchMedia('(max-width: 1000px)').matches) {
    const box = onStep.closest('.sx-steps');
    if (box) box.scrollLeft = onStep.parentElement.offsetLeft - 8;
  }

  mountCapRunner($('#stats-runner'), cap, null);
};

function titleOf(c) {
  // 优先用人工短名；没有再退回"切冒号 + 切括号"，最后才截断
  if (STATS_SHORT[c.name]) return STATS_SHORT[c.name];
  const s = (c.desc || '').split('：')[0].split(/[（(，,]/)[0].trim();
  return s.length > 12 ? s.slice(0, 12) + '…' : (s || c.name);
}

/* ---------------- 单命令运行 ---------------- */
Pages.run = function (view, entry, query) {
  const cap = ((App.catalog && App.catalog.caps) || []).find((c) => c.entry === entry);
  if (!cap) { view.innerHTML = '<div class="empty">找不到命令：' + esc(entry) + '</div>'; return; }
  // cap.name 是动作名（如 logistic_reg），给医生看的标题和面包屑要用中文：
  // 取 desc 里冒号前的短语（"Logistic 回归基本方法：二元/多分类…" → "Logistic 回归基本方法"）
  const h1 = cap.title || (cap.desc || '').split(/[：:]/)[0].trim() || cap.name;
  setTitle(h1, '<a href="#/">概览</a> / <a href="#/line/' + cap.line + '">' + esc(cap.line_cn)
    + '</a> / ' + esc(h1));
  mountCapRunner(view, cap, query);
};

function mountCapRunner(host, cap, query) {
  if (App.runner) App.runner.destroy();
  host.innerHTML = '';
  const holder = document.createElement('div');
  host.appendChild(holder);
  const hasQuery = query && typeof query.get === 'function';
  const initParams = {};
  if (hasQuery && query.get('outcome')) initParams.outcome = query.get('outcome');
  if (hasQuery && query.get('features')) initParams.features = query.get('features').split(',');
  if (hasQuery && query.get('p')) {
    try { Object.assign(initParams, JSON.parse(query.get('p'))); } catch (e) { /* 忽略坏参数 */ }
  }
  const runExample = hasQuery && query.get('demo') === '1' && !!cap.example && !query.get('data');
  // 一键试跑只提交目录预设值。自定义参数在表单中确认后运行。
  const presetModel = cap.entry === 'kunai_std.ml.train:train_classifier'
    && ['xgb', 'svm', 'knn', 'lgbm', 'rf'].includes(initParams.model);
  App.runner = new Runner({
    kind: 'cap', target: cap.entry, name: cap.desc || cap.name,
    stats: host.id === 'stats-runner' ? cap : null,
    desc: (cap.group || '') + ' · ' + cap.line_cn,
    params: cap.params || [], needsData: !!cap.needs_data,
    needsData2: !!cap.needs_data2, onDone: () => loadJobs(),
    dataRef: hasQuery ? query.get('data') : null, initParams,
    example: cap.example || null,
    runExample: runExample && Object.keys(initParams).every((key) => key === 'model' && presetModel),
  });
  App.runner.mount(holder);
}

/* ---------------- 缺口 ---------------- */
Pages.gaps = function (view) {
  const gaps = (App.gaps && (App.gaps.gaps || App.gaps.catalog)) || [];
  setTitle('复现实验', '<a href="#/">概览</a> / 工具 / 复现实验', 'solutions');
  view.innerHTML = '<div class="card tight"><div class="sub">G1–G13 对应 13 篇论文的通用问题，'
    + '与 <code>kunai-std gap g10 --demo</code> 跑同一套代码。</div></div>'
    + '<div class="card" style="padding:0;overflow:hidden"><table class="grid"><thead><tr>'
    + '<th style="width:70px">ID</th><th style="width:200px">能力</th><th style="width:70px">问题</th>'
    + '<th>验收线</th><th style="width:80px">依赖</th><th style="width:90px">操作</th></tr></thead><tbody>'
    + gaps.map((g) => '<tr><td class="mono">' + esc(g.code) + '</td><td><b>' + esc(g.title) + '</b></td>'
      + '<td><span class="badge q">' + esc(g.question) + '</span></td>'
      + '<td class="sub">' + esc(g.accept) + '</td>'
      + '<td><span class="badge ' + (g.needs === 'torch' ? 'torch' : '') + '">' + esc(g.needs) + '</span></td>'
      + '<td><a class="btn sm" href="#/gap/' + esc(g.id) + '">运行</a></td></tr>').join('')
    + '</tbody></table></div>';
};

Pages.gapRun = function (view, gid, query) {
  const g = ((App.gaps && (App.gaps.gaps || App.gaps.catalog)) || []).find((x) => x.id === gid);
  if (!g) { view.innerHTML = '<div class="empty">找不到缺口：' + esc(gid) + '</div>'; return; }
  setTitle(g.title, '<a href="#/">概览</a> / <a href="#/gaps">复现实验</a> / ' + esc(g.title));
  if (App.runner) App.runner.destroy();
  const holder = document.createElement('div');
  view.innerHTML = '';
  view.appendChild(holder);
  App.runner = new Runner({
    kind: 'gap', target: g.id, name: g.title, desc: g.desc + '（验收线：' + g.accept + '）',
    params: g.params || [], needsData: false,
    initParams: query && query.get('p') ? JSON.parse(query.get('p')) : null,
  });
  App.runner.mount(holder);
};

/* ---------------- 研究助手（harness） ----------------
 * 先问数据类型，再给方法。三条流水线的入口字段完全不同，所以表单随类型切换：
 * 表格 → 统计/表格机器学习；影像 → 分割/组学/深度学习；文本 → 抽取/结构化/再统计。
 * 早起版本用一个 CSV 下拉覆盖所有情况，结果手上只有表的人也会收到「影像组学」建议。 */
/* opts.embed：嵌在研究方案页「按数据推荐方法」页签里时不改页面标题。
 * 独立路由 #/planner 已并入 #/projects?mode=method，这里只剩嵌入用法。 */
Pages.assistant = function (view, query, opts) {
  if (!(opts && opts.embed)) setTitle('研究助手', '<a href="#/">概览</a> / 研究助手', 'assistant');
  const KINDS = [
    { k: 'table', ico: 'stats', cn: '表格数据', hint: '临床表 / 组学表 / 随访表（CSV、Excel）' },
    { k: 'imaging', ico: 'radiomics', cn: '影像数据', hint: 'CT·MRI·PET 加勾画，或已按类别分好的图片目录' },
    { k: 'text', ico: 'library', cn: '文本数据', hint: '病历、报告、主诉等自由文本' },
  ];
  const state = {
    kind: KINDS.find(item => item.k === query?.get('kind'))?.k || 'table',
    files: [],
  };

  view.innerHTML = ''
    + '<div class="card harness-planner">'
    + '  <div class="harness-head"><div><span class="harness-kicker">研究设计向导</span>'
    + '    <h2>从研究问题到可执行方案</h2>'
    + '    <p>选好数据类型，填入数据位置，系统会按结局和数据结构推荐分析方法。</p></div>'
    + '    <button class="btn sm" id="h-demo">载入本地示例</button></div>'
    + '  <ol class="harness-steps" aria-label="方案生成流程">'
    + '    <li class="current"><i>1</i><span>研究问题</span></li>'
    + '    <li><i>2</i><span>选择数据</span></li>'
    + '    <li><i>3</i><span>生成建议</span></li></ol>'
    + '  <div class="field harness-question"><label class="fl" for="h-q">你想回答什么问题？</label>'
    + '    <textarea id="h-q" placeholder="例如：CRP 与 90 天预后相关吗？想做一个能上线的预测模型">'
    + '我想评估 CRP 与结局的关系，并做一个能上线的预测模型</textarea></div>'
    + '  <div class="harness-data-head"><div><b>你手头的数据是什么？</b>'
    + '    <span class="sub">选择最接近的一类</span></div></div>'
    + '  <div class="harness-kinds" id="h-kinds"></div>'
    + '  <p class="sub harness-kind-hint" id="h-kind-hint"></p>'
    + '  <div class="harness-input" id="h-form"></div>'
    + '  <div class="harness-submit"><span class="sub" id="h-hint">根据问题、数据结构和结局匹配方法</span>'
    + '    <button class="btn primary" id="h-plan">生成方案建议 <span aria-hidden="true">→</span></button></div>'
    + '</div>'
    + '<div id="h-out"></div>';

  const paintKinds = () => {
    $('#h-kinds').innerHTML = KINDS.map((x) => ''
      + '<button class="tab' + (x.k === state.kind ? ' on' : '') + '" data-kind="' + x.k + '" aria-pressed="' + (x.k === state.kind) + '">'
      + '<span class="ic-in">' + ic(x.ico, 18) + '</span><b>' + x.cn + '</b><small>' + x.hint + '</small></button>').join('');
    const cur = KINDS.find((x) => x.k === state.kind);
    $('#h-kind-hint').textContent = cur ? cur.hint : '';
  };

  const FORM = {
    table: () => ''
    + '<div class="grid3">'
      + '  <div class="field"><label class="fl">数据文件</label><select id="h-data"></select></div>'
      + '  <div class="field"><label class="fl">结局变量</label><select id="h-outcome"></select></div>'
      + '  <div class="field"><label class="fl">候选自变量（可多选）</label>'
      + '    <select id="h-features" multiple size="4" style="height:auto"></select></div>'
      + '</div>'
      + '<div class="sub" style="margin-top:8px">这条路看终点类型（二分类 / 时间-事件）、'
      + '样本量、中心数，再决定统计方法与模型。</div>',
    imaging: () => ''
      + '<div class="grid2">'
      + '  <div class="field"><label class="fl">影像根目录 <b>*</b></label>'
      + '    <input id="h-img" type="text" placeholder="D:/data/lung（含 images/ 与 masks/，或 classA/ classB/）"></div>'
      + '  <div class="field"><label class="fl">是否已有勾画</label>'
      + '    <select id="h-mask">'
      + '      <option value="1">有：images/ 与 masks/ 已配对</option>'
      + '      <option value="0">没有：需要先做分割</option></select></div>'
      + '  <div class="field"><label class="fl">配对临床/标签表（可空）</label>'
      + '    <input id="h-clin" type="text" placeholder="D:/data/lung/clinical.csv"></div>'
      + '  <div class="field"><label class="fl">结局列名（可空）</label>'
      + '    <input id="h-imgout" type="text" placeholder="label"></div>'
      + '</div>'
      + '<div class="sub" style="margin-top:8px">这条路走 图像 → 分割 → 组学/深度学习 → 建模。'
      + '多序列先在「影像工具 → 多模态配准」对齐；勾画质量决定上限。</div>',
    text: () => ''
      + '<div class="grid2">'
      + '  <div class="field"><label class="fl">文本文件或目录 <b>*</b></label>'
      + '    <input id="h-text" type="text" placeholder="D:/data/notes（txt / csv 均可）"></div>'
      + '  <div class="field"><label class="fl">要抽取的字段（可空）</label>'
      + '    <input id="h-field" type="text" placeholder="主诉、诊断、检验、用药"></div>'
      + '</div>'
      + '<div class="sub" style="margin-top:8px">这条路走 文本 → 结构化抽取 → 人工核对 → 统计。'
      + '抽取结果必须逐条核对，不能直接拿去建模。</div>',
  };

  const renderForm = () => {
    $('#h-plan').disabled = false;
    $('#h-form').innerHTML = FORM[state.kind]();
    if (state.kind === 'table') wireTable();
  };

  const wireTable = () => {
    const sel = $('#h-data');
    const clinic = '_data/demo/clinic.csv';
    // 先读取与默认研究问题匹配的示例，其他文件在目录扫描完成后加入。
    sel.add(new Option('clinic.csv（本地示例）', clinic));
    sel.onchange = () => loadProfile(sel);
    loadProfile(sel);
    const appendFiles = files => {
      if (!sel.isConnected) return;
      for (const f of files) {
        if (f.ref !== clinic) sel.add(new Option(f.name + '（' + f.rows + ' 行）', f.ref));
      }
    };
    if (state.files.length) appendFiles(state.files);
    else api('/api/caps/demo-files').then(d => {
      state.files = d.files || [];
      appendFiles(state.files);
    }).catch(() => {
      if (sel.isConnected) toast('数据目录读取失败，可继续使用本地示例', true);
    });
  };

  async function loadProfile(sel) {
    const ref = sel.value;
    const outSel = $('#h-outcome');
    const featSel = $('#h-features');
    const button = $('#h-plan');
    outSel.replaceChildren();
    featSel.replaceChildren();
    button.disabled = true;
    try {
      const p = await api('/api/harness/profile?data=' + encodeURIComponent(ref));
      if (!sel.isConnected || ref !== sel.value) return;
      const num = p.numeric || [];
      const clinical = ref === '_data/demo/clinic.csv';
      const outcome = clinical && num.includes('y') ? 'y' : p.profile.outcome;
      for (const name of num) outSel.add(new Option(name, name, false, name === outcome));
      const predictors = clinical ? ['age', 'bmi', 'sbp', 'crp', 'egfr'] : num;
      for (const name of p.columns) {
        featSel.add(new Option(name, name, false, predictors.includes(name) && name !== outSel.value));
      }
      outSel.onchange = () => {
        for (const item of featSel.options) {
          item.disabled = item.value === outSel.value;
          if (item.disabled) item.selected = false;
        }
      };
      outSel.onchange();
    } catch (e) {
      if (sel.isConnected && ref === sel.value) toast('数据画像读取失败，' + e.message, true);
    } finally {
      if (sel.isConnected && ref === sel.value) button.disabled = false;
    }
  }

  $('#h-demo').onclick = async e => {
    const button = e.currentTarget;
    const kind = state.kind;
    $('#h-out').innerHTML = '';
    if (kind === 'table') {
      $('#h-q').value = '评估 CRP 与结局的关系，并构建预测模型';
      $('#h-data').value = '_data/demo/clinic.csv';
      return loadProfile($('#h-data'));
    }
    button.disabled = true;
    try {
      const p = await api('/api/harness/profile?data=_data/demo/clinic.csv');
      if (!button.isConnected || state.kind !== kind) return;
      const root = p.data.replaceAll('\\', '/').split('/_data/demo/')[0];
      if (kind === 'imaging') {
        const folder = root + '/solutions/sol39.radiomics-3D_deep_learning-single_multi_center-survival_analysis-clinical/demo_data';
        $('#h-img').value = folder;
        $('#h-mask').value = '1';
        $('#h-clin').value = folder + '/survival.csv';
        $('#h-imgout').value = 'OS';
        $('#h-q').value = '使用配对的影像与勾画，提取影像组学特征并预测二分类结局 OS';
      } else {
        $('#h-text').value = root + '/webapp/static/sample/research_notes.csv';
        $('#h-field').value = '主诉、持续时间';
        $('#h-q').value = '从模拟就诊记录中提取主诉和持续时间，统计症状分布';
      }
    } catch (e) {
      toast('示例路径读取失败，' + e.message, true);
    } finally {
      button.disabled = false;
    }
  };

  const collect = () => {
    const body = { question: $('#h-q').value, kind: state.kind, top_k: 6 };
    if (state.kind === 'table') {
      body.data = ($('#h-data') || {}).value || null;
      body.outcome = ($('#h-outcome') || {}).value || null;
      const f = $('#h-features');
      body.features = f ? Array.from(f.selectedOptions).map((o) => o.value) : [];
    } else if (state.kind === 'imaging') {
      body.image_dir = ($('#h-img') || {}).value || '';
      body.has_mask = (($('#h-mask') || {}).value || '1') === '1';
      body.clinical = ($('#h-clin') || {}).value || '';
      body.outcome = ($('#h-imgout') || {}).value || '';
    } else {
      body.text_dir = ($('#h-text') || {}).value || '';
      const want = ($('#h-field') || {}).value || '';
      if (want) body.question += '（需要抽取的字段：' + want + '）';
    }
    return body;
  };

  $('#h-kinds').addEventListener('click', (e) => {
    const b = e.target.closest('button[data-kind]');
    if (!b) return;
    state.kind = b.dataset.kind;
    paintKinds();
    renderForm();
    $('#h-out').innerHTML = '';
    $('#h-hint').textContent = '根据研究问题和数据类型匹配方法';
  });

  $('#h-plan').addEventListener('click', async () => {
    const body = collect();
    if (state.kind === 'imaging' && !String(body.image_dir || '').trim()) {
      toast('请先填影像根目录', true); return;
    }
    if (state.kind === 'text' && !String(body.text_dir || '').trim()) {
      toast('请先填文本目录', true); return;
    }
    const output = $('#h-out');
    const form = $('#h-form').firstElementChild;
    $('#h-hint').textContent = '正在匹配方法…';
    try {
      const r = await api('/api/harness/plan', { method: 'POST', body: JSON.stringify(body) });
      if (!form.isConnected || !output.isConnected) return;
      const n = (r.candidates || []).length;
      $('#h-hint').textContent = n ? ('已生成 ' + n + ' 条候选') : '没有候选，检查数据是否填对';
      renderPlan(r);
    } catch (e) {
      if (!form.isConnected || !output.isConnected) return;
      $('#h-hint').textContent = /^401\b/.test(e.message) ? '请先在门户登录，再返回此页生成方案。' : e.message;
    }
  });

  function renderPlan(r) {
    const kindCn = (KINDS.find((x) => x.k === r.kind) || {}).cn || r.kind;
    let html = '<div class="card"><div class="row spread"><h2>建议路径</h2>'
      + '<span class="chip">' + esc(kindCn) + '</span></div>'
      + '<div class="note">' + esc(r.narrative || '').replace(/\n/g, '<br>') + '</div>';
    if ((r.notes || []).length) {
      html += '<div class="sub" style="margin-top:8px">' + r.notes.map(esc).join(' · ') + '</div>';
    }
    const dataRef = state.kind === 'table' ? (($('#h-data') || {}).value || '') : '';
    html += '<div class="cands" style="margin-top:12px">'
      + (r.candidates || []).map((c, i) => {
        const q = new URLSearchParams();
        if (dataRef) q.set('data', dataRef);
        if (Object.keys(c.params || {}).length) q.set('p', JSON.stringify(c.params));
        return '<div class="cand"><div class="row spread"><div class="t">' + (i + 1) + '. '
          + esc(c.title) + '</div><span class="badge ' + (c.online === false ? 'err' : 'ok') + '">'
          + (c.online === false ? '环境缺依赖' : '可运行') + '</span></div>'
          + '<div class="r">' + esc(c.reason) + '</div>'
          + '<div class="meta"><span>约 ' + c.est_seconds + ' 秒</span>'
          + (c.caveats || []).map((x) => '<span>· ' + esc(x) + '</span>').join('') + '</div>'
          + '<div class="acts"><a class="btn sm primary" href="#/run/' + encodeURIComponent(c.entry)
          + '?' + q.toString() + '">打开并运行</a>'
          + '<span class="mono sub">' + esc(c.entry) + '</span></div></div>';
      }).join('') + '</div>';
    if (!(r.candidates || []).length) {
      html += '<div class="empty">没有可用候选：检查数据类型、目录与结局列是否填对。</div>';
    }
    $('#h-out').innerHTML = html + '</div>';
  }

  paintKinds();
  renderForm();
};

/* ---------------- 代码浏览 ---------------- */
Pages.code = function (view, query) {
  setTitle('代码浏览', '<a href="#/">概览</a> / 工具 / 代码浏览', 'studio');
  const want = (query && query.get('p')) || '';
  view.innerHTML = '<div class="card tight"><div class="sub">只读浏览 <code>kunai_std/</code>：'
    + '页面上的每一条命令都能在这里找到实现。改代码请用编辑器 + git，不要在线上热改。</div></div>'
    + '<div class="code-layout"><div class="card" style="padding:8px;max-height:74vh;overflow:auto">'
    + '<div id="code-tree">载入中…</div></div>'
    + '<div class="card" style="padding:0;overflow:hidden"><div class="row spread" '
    + 'style="padding:10px 12px;border-bottom:1px solid var(--line)"><b id="code-name">选择左侧文件</b>'
    + '<span class="sub" id="code-meta"></span></div><pre class="code" id="code-body">'
    + '<span class="sub">← 点击文件查看源码</span></pre></div></div>';

  api('/api/code/tree?depth=2').then((d) => {
    $('#code-tree').innerHTML = renderNodes(d.children);
    $$('#code-tree .f').forEach((f) => f.addEventListener('click', () => {
      location.hash = '#/code?p=' + encodeURIComponent(f.dataset.path);
    }));
    $$('#code-tree .d').forEach((n) => n.addEventListener('click', () => {
      n.parentElement.classList.toggle('open');
    }));
    if (want) openFile(want);
  }).catch((e) => { $('#code-tree').textContent = '载入失败：' + e.message; });

  function renderNodes(nodes) {
    return nodes.map((n) => {
      if (n.type === 'dir') {
        return '<div class="dir-node"><div class="d">▸ ' + esc(n.name)
          + ' <span class="sub">' + (n.py || 0) + '</span></div><div class="children">'
          + renderNodes(n.children || []) + '</div></div>';
      }
      return '<div class="f" data-path="' + esc(n.path) + '">' + esc(n.name) + '</div>';
    }).join('');
  }

  async function openFile(path) {
    try {
      const d = await api('/api/code/file?path=' + encodeURIComponent(path));
      $('#code-name').textContent = d.path;
      $('#code-meta').textContent = d.lines + ' 行 · ' + (d.size / 1024).toFixed(1) + ' KB'
        + (d.truncated ? '（已截断）' : '');
      const text = d.text.split('\n').map((ln, i) =>
        '<span class="ln-no">' + (i + 1) + '</span>' + esc(ln)).join('\n');
      $('#code-body').innerHTML = text;
      $$('#code-tree .f').forEach((f) => f.classList.toggle('active', f.dataset.path === d.path));
    } catch (e) { toast(e.message, true); }
  }
};

/* ---------------- 运行记录 ---------------- */
Pages.jobs = function (view) {
  setTitle('运行记录', '<a href="#/">概览</a> / 工具 / 运行记录', 'jobs');
  view.innerHTML = '<div class="card" style="padding:0;overflow:hidden"><div id="jobs-table">载入中…</div></div>'
    + '<div class="card tight"><div class="sub">任务元数据在 <code>webapp/var/gap_jobs/</code>，'
    + '产物在 <code>_data/_outputs/runs/</code>；服务重启后记录仍在。</div></div>';
  loadJobs().then(() => {
    $('#jobs-table').innerHTML = App.jobs.length ? jobTable(App.jobs, true) : '<div class="empty">还没有运行记录</div>';
  });
};

function jobTable(jobs, withTarget) {
  return '<div class="tbl"><table><thead><tr><th>时间</th><th>能力</th>'
    + (withTarget ? '<th>命令</th>' : '') + '<th>状态</th><th>用时</th><th>关键指标</th><th></th>'
    + '</tr></thead><tbody>' + jobs.map((j) => {
      const m = j.metrics || {};
      const keys = Object.keys(m).slice(0, 3).map((k) => esc(k) + ' ' + fmtNum(m[k])).join(' · ');
      const href = j.kind === 'gap' ? '#/gap/' + esc(j.gap) : '#/run/' + encodeURIComponent(j.target || '');
      return '<tr><td class="mono">' + fmtTime(j.created) + '</td>'
        + '<td>' + esc(j.title || j.gap) + '</td>'
        + (withTarget ? '<td class="mono ellip">' + esc(j.target || '') + '</td>' : '')
        + '<td>' + statusBadge(j.status) + '</td><td class="mono">' + fmtDur(j.elapsed) + '</td>'
        + '<td class="sub">' + (keys || '—') + '</td>'
        + '<td><a class="btn sm" href="' + href + '">打开</a></td></tr>';
    }).join('') + '</tbody></table></div>';
}

async function loadJobs() {
  try {
    const d = await api('/api/caps/jobs?kind=all');
    App.jobs = d.jobs || [];
  } catch (e) { App.jobs = []; }
  return App.jobs;
}

function setTitle(t, crumb, icoName) {
  const h = $('#title');
  // 图标走 SVG，文字仍要转义：能力线中文名来自后端目录，不能当 HTML 拼
  h.innerHTML = (icoName ? '<span class="h1-ico">' + ic(icoName, 19) + '</span>' : '')
    + esc(t);
  $('#crumb').innerHTML = crumb || '';
}
