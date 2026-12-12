/* 微生物生信 · 分析目录
 *
 * 目录是数据，不是逻辑：分类、条目、参数、方法学口径都放这里，
 * 页面只负责渲染，运行时分派在 pages_microbio.js（RUNNERS）。
 *
 * 三条硬规矩
 * ----------
 * 1. **status 只有 ready / planned 两种**。ready = 前端内核真能算出图或表；
 *    planned = 需要后端 R/Bioconductor、系统发育加权或地理坐标，写明缺什么、
 *    现在能拿什么替代。不放「点了必报错」的入口。
 * 2. **不需要用户理解的参数不出现**。每张图只问 1–3 个真正影响结论的参数，
 *    其余走默认并在方法学说明里写清楚。
 * 3. **cite 写方法源头**，不是随手记的网址：Bray-Curtis 1957、Anderson 2001
 *    （PERMANOVA）、Clarke 1993（ANOSIM）、Segata 2011（LEfSe）、
 *    Sloan 2006（中性模型）、Mantel 1967。
 */
'use strict';

const MB_CATS = [
  {
    id: 'prep', cn: '数据处理', en: 'Preprocessing', ico: 'data',
    desc: '先把表洗干净：去噪、抽平、算距离矩阵。这一步的选择会被审稿人问。',
  },
  {
    id: 'tree', cn: '系统发育树', en: 'Phylogeny', ico: 'tree',
    desc: 'Newick 直接渲染，矩形与环形两种排布，可按分组着色。',
  },
  {
    id: 'comp', cn: '物种组成分析', en: 'Composition', ico: 'stack',
    desc: '门/属水平的相对丰度结构与核心菌群。',
  },
  {
    id: 'div', cn: '多样性分析', en: 'Diversity', ico: 'scatter',
    desc: 'α 多样性指数、β 多样性距离、PCoA 排序与组间检验。',
  },
  {
    id: 'net', cn: '相关性与网络分析', en: 'Co-occurrence', ico: 'network',
    desc: '共现网络看谁和谁一起出现；边是相关，不是因果。',
  },
  {
    id: 'bio', cn: '生物标志物识别', en: 'Biomarker', ico: 'barh',
    desc: 'LEfSe 找组间差异分类单元，并给出富集方向。',
  },
  {
    id: 'env', cn: '环境因子相关性分析', en: 'Env correlation', ico: 'corr',
    desc: 'Mantel 检验与因子-物种相关热图：群落结构是否跟着环境走。',
  },
  {
    id: 'model', cn: '群落模型', en: 'Community model', ico: 'model',
    desc: '有监督排序与群落构建零模型。',
  },
];

/* 字段：type 只支持 number / select / textarea；default 会渲染成初值 */
const MB_ITEMS = [
  /* ---------------- 数据处理 ---------------- */
  {
    id: 'mb-filter', cat: 'prep', name: 'OTU 筛选', en: 'Feature filtering',
    desc: '按检出比例与平均相对丰度剔除噪声 OTU，保留可解释的菌群',
    thumb: 'otu', status: 'ready', data: 'otu',
    fields: [
      { name: 'minPrev', label: '最低检出比例', type: 'number', default: 0.2, hint: '0.2 = 至少 20% 的样本里有这条序列' },
      { name: 'minRel', label: '最低平均相对丰度', type: 'number', default: 0.0001, hint: '0.0001 = 万分之一' },
    ],
    need: 'OTU 表（特征 × 样本，计数）',
    note: '过滤阈值随图注一起输出。预印本常见做法是 20% 检出 + 0.01% 均值，正式稿按目标期刊要求调整。',
  },
  {
    id: 'mb-rarefy', cat: 'prep', name: 'OTU 抽平', en: 'Rarefaction',
    desc: '各样本无放回抽到同一深度，消除测序量差异带来的多样性偏差',
    thumb: 'otu', status: 'ready', data: 'otu',
    fields: [
      { name: 'depth', label: '抽平深度', type: 'number', default: 0, hint: '0 = 自动取最小样本深度' },
      { name: 'seed', label: '随机种子', type: 'number', default: 42 },
    ],
    need: 'OTU 表；样本深度需 ≥ 目标深度',
    note: '抽平会丢弃部分序列，近两年也有审稿人反对抽平（McMurdie & Holmes 2014）。'
      + '平台照做，但建议同时报告未抽平结果的敏感性分析。',
  },
  {
    id: 'mb-sim', cat: 'prep', name: '相似丰度计算', en: 'Similarity matrix',
    desc: '样本两两 1−Bray-Curtis 相似度，热图直观看组内是否聚在一起',
    thumb: 'heatmap', status: 'ready', data: 'otu',
    fields: [
      { name: 'metric', label: '距离指标', type: 'select', default: 'bray', options: ['bray', 'jaccard'] },
    ],
    need: 'OTU 表',
    note: 'Bray-Curtis 对丰度敏感、对双零不惩罚；Jaccard 只看有无。选哪个要在方法里写清楚。',
  },

  /* ---------------- 系统发育树 ---------------- */
  {
    id: 'mb-tree-rect', cat: 'tree', name: '矩形进化树', en: 'Rectangular tree',
    desc: 'Newick 直接渲染成矩形系统发育树，按分支长度排布',
    thumb: 'tree', status: 'ready', data: 'tree',
    fields: [],
    need: 'Newick 文本（.nwk / .tree）',
    note: '只做可视化，不做建树。建树请用 IQ-TREE / FastTree 后把 Newick 贴进来。',
  },
  {
    id: 'mb-tree-circ', cat: 'tree', name: '环形进化树', en: 'Circular tree',
    desc: '叶节点多的树用环形排布，省纵向空间',
    thumb: 'tree-circ', status: 'ready', data: 'tree',
    fields: [],
    need: 'Newick 文本',
    note: '环形只是排布方式，拓扑与矩形树完全一致。',
  },
  {
    id: 'mb-tree-rect-group', cat: 'tree', name: '矩形分组进化树', en: 'Grouped tree',
    desc: '按叶节点名称前缀分组着色，看分组是否与进化枝一致',
    thumb: 'tree', status: 'ready', data: 'tree',
    fields: [],
    need: 'Newick 文本；叶节点名以分组前缀开头（如 CK1、A2）',
    note: '分组取自叶节点名的前缀（去掉末尾编号）。颜色只反映命名规则，不代表统计支持度。',
  },
  {
    id: 'mb-tree-circ-group', cat: 'tree', name: '环形分组进化树', en: 'Grouped circular tree',
    desc: '环形排布 + 分组着色，适合几十到上百个 OTU/ASV',
    thumb: 'tree-circ', status: 'ready', data: 'tree',
    fields: [],
    need: 'Newick 文本；叶节点名带分组前缀',
    note: '同上：着色依据是命名前缀。',
  },
  {
    id: 'mb-tangle', cat: 'tree', name: '配对连线进化树', en: 'Tanglegram',
    desc: '两棵树左右对排，用连线标出同一 OTU 的位置变化',
    thumb: 'tangle', status: 'planned',
    need: '两棵 Newick 树 + OTU 对应关系表',
    why: '需要中序重排（untangle）算法把两棵树的叶序对齐，否则连线会大面积交叉，图反而更难读。',
    alt: '先用「矩形/环形分组进化树」逐棵核对拓扑，再用表格列出拓扑不一致的 OTU。',
  },

  /* ---------------- 物种组成 ---------------- */
  {
    id: 'mb-stack', cat: 'comp', name: '物种组成堆叠柱状图', en: 'Stacked composition',
    desc: '每个样本一根柱，按门或属堆叠，超出 Top N 的并入 Other',
    thumb: 'stacked', status: 'ready', data: 'otu',
    fields: [
      { name: 'level', label: '分类层级', type: 'select', default: 'phylum', options: ['phylum', 'class', 'order', 'family', 'genus', 'otu'] },
      { name: 'topN', label: '展示前 N 类', type: 'number', default: 8 },
    ],
    need: 'OTU 表；分类注释列（形如 Bacteria;Firmicutes;...）',
    note: '没有注释列时只能按 OTU 展示。Other 的占比写进图注，避免视觉上夸大主要菌群。',
  },
  {
    id: 'mb-rank', cat: 'comp', name: '丰度等级曲线', en: 'Rank-abundance',
    desc: '按组画秩次-丰度曲线，斜率反映均匀度、长度反映丰富度',
    thumb: 'curve', status: 'ready', data: 'otu',
    fields: [],
    need: 'OTU 表',
    note: '纵轴是 log10（相对丰度 %）。曲线越平 = 群落越均匀；右端越长 = 稀有 OTU 越多。',
  },
  {
    id: 'mb-flower', cat: 'comp', name: '花瓣图（核心 OTU）', en: 'Flower plot',
    desc: '中心是所有组共有的核心 OTU，每个花瓣是该组特有的数量',
    thumb: 'flower', status: 'ready', data: 'otu',
    fields: [],
    need: 'OTU 表 + 分组（≥2 组）',
    note: '「检出」定义为该组内至少 1 个样本计数 > 0。若先做抽平或过滤，结果会变，须在同一步骤内比较。',
  },
  {
    id: 'mb-core', cat: 'comp', name: '核心 OTU 清单', en: 'Core taxa table',
    desc: '列出所有组共有的 OTU，含分类注释与平均相对丰度，可直接进附表',
    thumb: 'table', status: 'ready', data: 'otu',
    fields: [],
    need: 'OTU 表 + 分组',
    note: '核心菌群的定义方式很多（全员检出 / ≥80% 样本检出）。这里用最严格的全组检出，避免过度声称。',
  },

  /* ---------------- 多样性分析 ---------------- */
  {
    id: 'mb-alpha-table', cat: 'div', name: 'α 多样性指数计算', en: 'Alpha diversity',
    desc: '逐样本输出 9 个指数：S.obs、Chao1、ACE 及其标准误、Shannon、Gini-Simpson、Pielou、覆盖度',
    thumb: 'table', status: 'ready', data: 'otu', tool: 'alphadiv', foot: 'OTU 表',
    fields: [],
    need: 'OTU 表（计数矩阵，非负整数）',
    note: 'Chao1 与 ACE 是外推的估计值，带标准误；样本深度不同不能直接比。'
      + 'Shannon 的对数底数可切 e/2/10，只改单位不改排序；Pielou 与底数无关。',
  },
  {
    id: 'mb-alpha-box', cat: 'div', name: 'α 多样性展示图', en: 'Alpha diversity plot',
    desc: '8 个指标并排：箱线 + 散点 + 回归趋势，组间总体与两两检验标在图上',
    thumb: 'box', status: 'ready', data: 'otu', tool: 'alphabox', foot: '指标表', fields: [],
    need: '指标表：首列分组，其余列 α 多样性指数（S.obs / Chao1 / ACE / Shannon / Simpson / Coverage / Pielou，Heip 可缺）',
    note: '每个指标先做 z-score，8 个量纲不同的指标才能共用一条 y 轴；z-score 不改变 p 值。'
      + '图上只标最显著的 2 对两两比较，不等于只做了 2 次比较——完整结果看导出的表。',
  },
  {
    id: 'mb-beta-heat', cat: 'div', name: 'β多样性聚类热图', en: 'Beta diversity heatmap',
    desc: 'OTU × 样本丰度热图，样本按 β 多样性距离聚类，两侧色条对分组',
    thumb: 'heatmap', status: 'ready', data: 'otu', tool: 'betaheat', foot: 'OTU + 分组',
    fields: [],
    need: '丰度表（必填）+ 样本分组表 + OTU 分组表（后两张可选）',
    note: '列（样本）聚类才是 β 多样性，行（OTU）用同一指标跨样本聚类。'
      + '聚类是展示用的排序，没有支持度；组间差异请用 PCoA + PERMANOVA。',
  },
  {
    id: 'mb-beta-treebar', cat: 'div', name: 'β多样性聚类条形图', en: 'Beta diversity bar plot',
    desc: '样本按 β 多样性聚类排序，每个样本一条 OTU 组成堆叠条，右侧配 OTU 色表',
    thumb: 'stack', status: 'ready', data: 'otu', tool: 'betabar', foot: 'OTU 表',
    fields: [],
    need: 'OTU × 样本丰度表（一张）',
    note: '颜色按 OTU 分，60 个 OTU 时必然相近——建议先把低丰度 OTU 合并成 Other 再画。'
      + '聚类只改样本排列顺序，不改变每根条里的组成比例，也没有支持度。',
  },
  {
    id: 'mb-beta-bar', cat: 'div', name: 'β 多样性组内距离', en: 'Within-group distance',
    desc: '各组样本到组内两两距离的均值，看哪一组个体间差异更大',
    thumb: 'barh', status: 'ready', data: 'otu',
    fields: [
      { name: 'metric', label: '距离指标', type: 'select', default: 'bray', options: ['bray', 'jaccard'] },
    ],
    need: 'OTU 表 + 分组（每组 ≥2 个样本）',
    note: '组内距离常与离散度检验（betadisper）一起报告；这里只给描述统计，不做检验。',
  },
  {
    id: 'mb-beta-tree', cat: 'div', name: 'β多样性进化树', en: 'Beta diversity tree',
    desc: '样本间距离矩阵 + 层次聚类，按分组着色成进化树',
    thumb: 'tree', status: 'ready', data: 'otu', tool: 'betatree', foot: 'OTU + 分组',
    fields: [],
    need: '丰度表（OTU × 样本）+ 分组表（id / group，可缺）',
    note: '树只表达「谁和谁更像」，没有 bootstrap 支持度；换距离或连接方式拓扑就会变。'
      + '分组着色要求该枝下的叶全为同一组，混组枝画成深灰。',
  },
  {
    id: 'mb-beta-annot', cat: 'div', name: 'β多样性注释树图', en: 'Annotated beta tree',
    desc: '环形聚类树 + 热图环 + 标签环 + 组成柱环，一张图看样本分组与物种组成',
    thumb: 'tree-circ', status: 'ready', data: 'otu', tool: 'annotree', foot: '四张表', fields: [],
    need: 'tree 丰度表（必填）+ 热图 / symbol 标签 / 柱状图三张按样本对齐的表（可选）',
    note: '所有环共用树的叶序；换距离或连接方式，树形和环的图案会一起变。'
      + '热图以 0 为中点（数据是 z 分数），样本名只能很小——要清晰版请导出 SVG 放大。',
  },
  {
    id: 'mb-pcoa', cat: 'div', name: 'PCoA分析', en: 'PCoA',
    desc: '丰度表或已算好的距离矩阵 → 二维排序，按分组着色并画置信椭圆',
    thumb: 'scatter', status: 'ready', data: 'otu', tool: 'pcoa', foot: '丰度/距离 + 分组', fields: [],
    need: '数据一 丰度表（ASV × 样本）或 距离矩阵（样本 × 样本）；数据二 分组表（样本 / 组名）',
    note: '轴解释率 = 该轴特征值 / 正特征值之和（与 vegan 的 MDS 口径一致）。'
      + '椭圆默认是数据椭圆（约 ±3 SD），不是均值的置信区间；组内 <4 个样本不画。'
      + '要检验组间差异请用「质心PCoA+PERMANOVA分析」。',
  },
  {
    id: 'mb-pcoa-perm', cat: 'div', name: '质心PCoA+PERMANOVA分析', en: 'Centroid PCoA + PERMANOVA',
    desc: '样本 PCoA 排序 + 组质心连线 + 置信椭圆，PERMANOVA 的 R² 与 p 标在图上',
    thumb: 'scatter', status: 'ready', data: 'otu', tool: 'pcoacen', foot: 'ASV + 分组', fields: [],
    need: '数据一 丰度表（ASV × 样本）+ 数据二 分组表（样本 / 组名，两列）',
    note: '椭圆默认是 Hotelling T² 的数据椭圆（约 ±3 个标准差），不是均值的置信区间；'
      + '组内只有 4–5 个样本时它会大得离谱，可改成「均值置信区间」或「1 SD」。'
      + 'R² 与 p 要一起报：R² 说明效应大小，p 说明是否可重复。',
  },
  {
    id: 'mb-anosim', cat: 'div', name: 'ANOSIM 分析', en: 'ANOSIM',
    desc: '基于距离秩的组间差异检验，给出 R 统计量与置换 p',
    thumb: 'table', status: 'ready', data: 'otu',
    fields: [
      { name: 'metric', label: '距离指标', type: 'select', default: 'bray', options: ['bray', 'jaccard'] },
      { name: 'perms', label: '置换次数', type: 'number', default: 999 },
    ],
    need: 'OTU 表 + 分组',
    note: 'R 接近 1 表示组内距离秩明显小于组间；接近 0 表示无区分。ANOSIM 对组内离散度差异敏感，'
      + '报告时建议与 PERMANOVA 并列。',
  },
  {
    id: 'mb-adonis', cat: 'div', name: 'Adonis（PERMANOVA）', en: 'Adonis / PERMANOVA',
    desc: '用距离矩阵做多元方差分析，输出 F、R² 与置换 p',
    thumb: 'table', status: 'ready', data: 'otu',
    fields: [
      { name: 'metric', label: '距离指标', type: 'select', default: 'bray', options: ['bray', 'jaccard'] },
      { name: 'perms', label: '置换次数', type: 'number', default: 999 },
    ],
    need: 'OTU 表 + 分组',
    note: 'R² 是该分组能解释的群落变异比例。单因子设计下与 PCoA 图配套最常见；'
      + '多因子或协变量调整需后端 adonis2，本页只做单因子。',
  },
  {
    id: 'mb-pcoa3d', cat: 'div', name: '3D PCoA', en: '3D PCoA',
    desc: '三轴旋转查看样本分布，适合前两轴解释率偏低的数据',
    thumb: 'scatter', status: 'planned',
    need: 'OTU 表 + 前端 3D 渲染（WebGL）',
    why: '需要可交互的三维画布与导出方案（截图 vs 矢量），当前前端图层是纯 SVG，导出的三维图不能进期刊。',
    alt: '先看「PCoA 分析」的前两轴解释率；若合计 < 40%，改用「β 多样性聚类热图」按样本对看结构。',
  },
  {
    id: 'mb-nmds', cat: 'div', name: 'NMDS + PERMANOVA', en: 'NMDS',
    desc: '非度量多维尺度，只保留距离的秩次，对非线性群落关系更稳健',
    thumb: 'scatter', status: 'planned',
    need: '后端 vegan::metaMDS（多次随机起始 + stress 收敛）',
    why: 'NMDS 要迭代寻优并报告 stress，纯前端实现容易卡在局部最优，给出看似正常但错误的结果。',
    alt: '用「PCoA 分析」代替并说明是线性排序；或把表导出到 R 跑 vegan::metaMDS。',
  },

  /* ---------------- 网络 ---------------- */
  {
    id: 'mb-net', cat: 'net', name: '微生物共现网络', en: 'Co-occurrence network',
    desc: '按相对丰度取 Top 物种算 Spearman 相关，画出正/负关联网络',
    thumb: 'network', status: 'ready', data: 'otu',
    fields: [
      { name: 'engine', label: '计算方法', type: 'select', default: 'frontend', options: ['frontend', 'backend'],
        hint: '后端 = SPIEC-EASI-MB（CLR + L1 邻域选择 + 半样本稳定性），投稿建议用后端' },
      { name: 'topN', label: '纳入物种数', type: 'number', default: 30 },
      { name: 'minR', label: '|r| 阈值', type: 'number', default: 0.6 },
      { name: 'alpha', label: 'p 值阈值', type: 'select', default: 0.05, options: [0.05, 0.01, 0.1] },
    ],
    need: 'OTU 表（样本数建议 ≥ 15，否则相关不稳定）',
    note: '边是 Spearman 相关，不代表互作。样本数少时假阳性高，建议同时报告置换检验或 SPIEC-EASI 结果。'
      + '节点大小按度数，颜色按门。',
  },
  {
    id: 'mb-net-multi', cat: 'net', name: '微生物组共现网络', en: 'Multi-omics network',
    desc: '跨组学（16S + 代谢组/转录组）联合网络，看菌群与功能分子的关联',
    thumb: 'network', status: 'planned',
    need: '两套组学矩阵 + 样本对齐 + 稀疏相关估计（SPIEC-EASI / CCLasso）',
    why: '两套高维数据直接算相关几乎全显著，必须做稀疏估计与稳定性选择，这套迭代在前端跑不动。',
    alt: '先用「微生物共现网络」看菌群内部结构；跨组学关联放到 R（SpiecEasi / mixOmics）。',
  },

  /* ---------------- 生物标志物 ---------------- */
  {
    id: 'mb-lefse', cat: 'bio', name: 'LEfSe 分析', en: 'LEfSe',
    desc: 'Kruskal-Wallis 筛选 + 组间均值比效应量，条形图展示富集方向',
    thumb: 'barh', status: 'ready', data: 'otu',
    fields: [
      { name: 'method', label: '方法', type: 'select', default: 'linda', options: ['linda', 'lefse'],
        hint: 'LinDA = 后端 CLR + 线性模型 + BH-FDR（推荐）；LEfSe-like 在前端算，速度快但效应量是近似' },
      { name: 'alpha', label: '显著性阈值', type: 'select', default: 0.05, options: [0.05, 0.01, 0.1],
        hint: 'LinDA 用 q 值，LEfSe-like 用 KW 的 p' },
      { name: 'minEffect', label: '最小效应量（仅 LEfSe-like）', type: 'number', default: 1, hint: 'log10(组间丰度比)，1 = 10 倍' },
      { name: 'minRel', label: '最低平均相对丰度', type: 'number', default: 0.001 },
    ],
    need: 'OTU 表 + 分组（≥2 组，每组 ≥3 样本）',
    note: '【简化实现】官方 LEfSe 是 KW → 成对 Wilcoxon → LDA 降维求效应量；'
      + '这里用 KW + log10 均值比（LDA 近似）。方向可信，效应量数值不能与官方 LDA 分数直接比较，'
      + '投稿时请如实写「LEfSe-like analysis」或改用官方工具复核。',
  },

  /* ---------------- 环境因子 ---------------- */
  {
    id: 'mb-mantel', cat: 'env', name: 'Mantel test 相关性检验', en: 'Mantel test',
    desc: '群落距离矩阵与环境距离矩阵的相关性，置换检验给 p 值',
    thumb: 'heatmap', status: 'ready', data: 'otu', needsEnv: true,
    fields: [
      { name: 'env', label: '环境因子', type: 'select', default: '', hint: '载入环境表后选择' },
      { name: 'metric', label: '群落距离', type: 'select', default: 'bray', options: ['bray', 'jaccard'] },
      { name: 'perms', label: '置换次数', type: 'number', default: 999 },
    ],
    need: 'OTU 表 + 环境因子表（样本对齐）',
    note: '环境距离默认用欧氏距离（单因子）；多因子可先做 PCA 取主成分再算距离，避免量纲主导。',
  },
  {
    id: 'mb-env-heat', cat: 'env', name: '物种-环境相关性热图', en: 'Env-taxa correlation',
    desc: 'Top 物种与环境因子逐对 Spearman 相关，颜色表示方向与强度，星号标显著性',
    thumb: 'corr', status: 'ready', data: 'otu', needsEnv: true,
    fields: [
      { name: 'topN', label: '纳入物种数', type: 'number', default: 12 },
    ],
    need: 'OTU 表 + 环境因子表',
    note: 'p 值用 Fisher z 近似（小样本偏乐观），星号只作提示；正式报告建议用置换 p 或 BH 校正。',
  },
  {
    id: 'mb-vpa', cat: 'env', name: 'VPA 方差分解', en: 'Variance partitioning',
    desc: '多组环境因子各自解释的群落变异比例，以及共同解释部分',
    thumb: 'flower', status: 'planned',
    need: '后端 vegan::varpart（含负 R² 调整）',
    why: '方差分解要做校正 R² 与各因子的边际/偏效应分解，且有负值截断规则，自己实现容易出现解释率之和 > 100%。',
    alt: '先用「物种-环境相关性热图」看单因子关联强度，再在 R 里跑 varpart 出韦恩式分解图。',
  },
  {
    id: 'mb-decay', cat: 'env', name: '距离衰减模型', en: 'Distance-decay',
    desc: '群落相似度随地理距离衰减的斜率，检验生物地理格局',
    thumb: 'scatter', status: 'planned',
    need: '样本经纬度 + 大尺度采样（跨区域）',
    why: '需要地理坐标与空间距离矩阵；单中心采样时距离范围太窄，拟合出的斜率没有解释力。',
    alt: '若有多中心样本，可先把经纬度换算成距离矩阵（Haversine），再用「Mantel test」检验。',
  },

  /* ---------------- 群落模型 ---------------- */
  {
    id: 'mb-plsda', cat: 'model', name: 'PLS-DA 分析', en: 'PLS-DA',
    desc: '有监督降维：在已知分组下找最能分开组别的投影方向，给得分图、解释率与 VIP',
    thumb: 'scatter', status: 'ready', data: 'otu', tool: 'mbplsda', foot: 'OTU 表 + 分组', fields: [],
    need: '数据一 OTU 丰度表（OTU × 样本）；数据二 分组表（样本 / 组名，两列）',
    note: '轴上的百分比是该成分解释的 X 方差，不是分类准确率。'
      + '得分图好看不等于模型有效：本页同时给 R²Y 与置换检验 p，但两者都来自同一批数据，'
      + '只能说明「分组与群落组成有关联」，不能说明能预测新样本。'
      + '组数 > 2 时两个成分只承载部分判别方向，R²Y 偏低是正常的。',
  },
  {
    id: 'mb-ncm', cat: 'model', name: 'Sloan 中性群落模型', en: 'Neutral community model',
    desc: '发生频率-相对丰度关系：拟合中性模型，给出 R²、Nm 与偏离中性预测的 OTU',
    thumb: 'model', status: 'ready', data: 'otu', tool: 'ncm', foot: 'OTU 表', fields: [],
    need: '一张 OTU 丰度表（OTU × 样本，整数 read count）；不需要分组表',
    note: 'R² 只描述「频率-丰度」这条曲线被中性模型解释了多少，不等于「中性过程占 R² 比例」。'
      + '点落在 95% 二项区间内只说明样本量不足以判定，不是「符合中性」；样本越少带越宽。'
      + 'Nm 与测序深度口径绑定（本工具用每样本总 reads 均值），换抽平深度会整体位移，看趋势别看绝对值。',
  },
  {
    id: 'mb-nst', cat: 'model', name: '标准化随机率模型（NST）', en: 'NST',
    desc: '零模型打乱群落表，算每组样本对的 NST / MST，看随机与确定性过程的相对强弱',
    thumb: 'model', status: 'ready', data: 'otu', tool: 'nst', foot: 'OTU 表 + 分组', fields: [],
    need: '数据一 OTU 丰度表（OTU × 样本）；数据二 分组表（样本 / 组名，两列）',
    note: 'NST 的归一化用到各次零模型的组内均值最大值，是极值统计量：换种子、换次数会有百分之几的波动，'
      + '跨软件对比允许这个量级差异。箱线图的每个点是一个「样本对」，7 个样本就有 21 对，'
      + '所以 p 值很容易显著，别把对数当样本量。0.5 是惯用阈值，不是检验结论。',
  },
];
