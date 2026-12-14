/* 转录组分析 · 目录
 *
 * ready  = 前端真能算：Welch t + BH 差异分析、火山/热图、ssGSEA/GSEA、
 *          超几何富集（内置通路子集）及其气泡/圈图/网络/和弦。
 * planned = 需要 R 或完整注释库：limma、edgeR/DESeq2、WGCNA、GO、DO。
 */
'use strict';

const TR_CATS = [
  {
    id: 'prep', cn: '数据预处理', en: 'Preprocessing', ico: 'data',
    desc: '探针注释、count/FPKM/TPM 换算——差异分析之前要先做的那一步。',
  },
  {
    id: 'qc', cn: '质量控制', en: 'QC', ico: 'spectra',
    desc: '缺失值插补、样本表型分布——建模前先看清数据本来的样子。',
  },
  {
    id: 'diff', cn: '差异分析', en: 'Differential expression', ico: 'stats',
    desc: '两组比较、火山图、差异基因数目与热图。',
  },
  {
    id: 'enrich', cn: '富集分析', en: 'Enrichment', ico: 'network',
    desc: '超几何富集与四种展示：气泡、圈图、网络、和弦。',
  },
  {
    id: 'geneset', cn: '基因集评分', en: 'Gene set', ico: 'heatmap',
    desc: 'ssGSEA 逐样本打分、GSEA 在排序表上的富集轨迹。',
  },
  {
    id: 'relation', cn: '相关与互作', en: 'Correlation', ico: 'causal',
    desc: '两个基因集之间的相关结构。',
  },
  {
    id: 'advanced', cn: '进阶分析', en: 'Advanced', ico: 'model',
    desc: '需要 R 包或完整注释库，前端不接入。',
  },
];

const TR_ITEMS = [
  /* ---------------- 数据预处理 ---------------- */
  {
    id: 'tr-count-conv', cat: 'prep', name: 'Count / FPKM / TPM 转换', en: 'Count · FPKM · TPM',
    desc: '按基因有效长度归一化：count→FPKM、count→TPM、FPKM→TPM，TPM 每列合计 1e6',
    thumb: 'table', status: 'ready',
    tool: 'countconv', hint: '表达矩阵 + 长度表',
    fields: [],
    need: '表达矩阵（基因 × 样本）+ 基因长度表（gene_id, eff_length）',
    why: '',
    alt: '',
    note: 'TPM 与 FPKM 互为线性变换，用同一组 count 算出的 TPM 必然一致；'
      + '直接把 FPKM 表当输入时，前提是表里确实是 FPKM。'
      + '缺长度的基因会跳过，若跳过很多，多半是 ID 版本号（ENSG… 后面那截 .13）对不上。',
  },
  {
    id: 'tr-geo-annot', cat: 'prep', name: 'GEO 探针注释（GSE）', en: 'Probe → Symbol (GSE)',
    desc: '按数据集注释：探针矩阵换成基因符号矩阵，未注释的探针删除',
    thumb: 'table', status: 'ready',
    tool: 'geoannt', hint: '探针 × 样本矩阵',
    fields: [],
    need: '表达矩阵（第一列探针 ID，其余列样本）',
    why: '',
    alt: '',
    note: '内置注释覆盖 GSE80178 的 GPL16686（3,412 个探针有符号）。'
      + '换数据集请确认平台，必要时上传该 GPL 的注释表（两列：探针 + 符号）。',
  },
  {
    id: 'tr-gpl-annot', cat: 'prep', name: 'GEO 探针注释（GPL）', en: 'Probe → Symbol (GPL)',
    desc: '按平台注释：只吃第一列探针 ID，logFC / P 值原样保留',
    thumb: 'table', status: 'ready',
    tool: 'gplannt', hint: '探针表 / 差异结果表',
    fields: [],
    need: '任意以探针 ID 打头的表（表达矩阵或 limma 结果表都行）',
    why: '',
    alt: '',
    note: '内置 GPL85（大鼠 U34A，7,804 / 8,798 条有符号）。'
      + '输入含 P 值列时，去重方式选「点号」或「最大值」，平均值会让统计量失真。',
  },
  {
    id: 'tr-padjust', cat: 'prep', name: 'P 值校正', en: 'P adjust',
    desc: '八种多重检验校正（BH / Holm / Bonferroni / BY 等），含显著数前后对比',
    thumb: 'table', status: 'ready',
    tool: 'padjust', hint: '一列 p 值',
    fields: [],
    need: '单列 p 值（表头 p_val）',
    why: '',
    alt: '',
    note: '与 R p.adjust() 逐位一致，已用 statsmodels 交叉验证。'
      + 'hommel 是 O(n²)，几万个检验会慢；校正不能替代效应量与样本量判断。',
  },
  {
    id: 'tr-symbol-merge', cat: 'prep', name: '数据去重（基因符号合并）', en: 'Symbol merge',
    desc: '把同一基因的多行合并成唯一行：点号保留全部、平均值或最大值合成一行',
    thumb: 'table', status: 'ready',
    tool: 'symbolmerge', hint: '符号 + 表达矩阵',
    fields: [],
    need: '第一列基因符号，其余列为数值',
    why: '',
    alt: '',
    note: '重复符号来自多探针或多转录本。下游要做差异分析、热图、富集，通常合成唯一行；'
      + '只是核对探针归属时用点号法保留全部。',
  },
  {
    id: 'tr-geneid', cat: 'prep', name: '基因 ID 转换', en: 'ID conversion',
    desc: 'ENSEMBL / ENTREZID / SYMBOL 互转，回填坐标、生物类型与描述',
    thumb: 'table', status: 'ready',
    tool: 'geneid', hint: '一列基因 ID',
    fields: [],
    need: '一列基因 ID（带列名），并指定物种与源/目标类型',
    why: '',
    alt: '',
    note: '先查内置表（离线即时），未命中的批量走 Ensembl REST。涉及未发表数据时关掉联网，'
      + '改用自家映射表——查询会把基因 ID 发到 Ensembl。',
  },
  {
    id: 'tr-impute', cat: 'qc', name: '缺失值插补', en: 'Missing value imputation',
    desc: '按变量类型自动选模型：连续变量用 pmm/norm/cart/rf，分类变量用 logreg，多次插补取平均',
    thumb: 'table', status: 'ready',
    tool: 'impute', hint: '含缺失值的宽表',
    fields: [],
    need: '一张含空值或 NA 的表（每列一个变量）',
    why: '',
    alt: '',
    note: '思路对齐 R mice：链式方程逐列建模、迭代多轮。插补值只是合理猜测，'
      + '缺失比例高的变量建议直接剔除，别用插补硬撑。',
  },
  {
    id: 'tr-sample-donut', cat: 'qc', name: '样本分布甜甜圈', en: 'Sample donut',
    desc: '表型特征分布矩阵一把画成多层甜甜圈，附卡方检验标注组间差异',
    thumb: 'table', status: 'ready',
    tool: 'sampledonut', hint: '样本 × 表型',
    fields: [],
    need: '样本 × 表型特征（分类型）矩阵',
    why: '',
    alt: '',
    note: '每层一个表型维度，扇区大小是该类占比；卡方 p 值用于提示该特征在组间是否失衡，'
      + '样本量小的层不要过度解读。',
  },
  /* ---------------- 差异分析 ---------------- */
  {
    id: 'tr-de', cat: 'diff', name: '差异分析（两组）', en: 'Differential expression',
    desc: 'Welch t 检验 + BH-FDR，输出每个基因的 log2FC、t、p、padj',
    thumb: 'table', status: 'ready',
    fields: [
      { name: 'ref', label: '参照组', type: 'level', default: '' },
      { name: 'alt', label: '比较组', type: 'level', default: '' },
      { name: 'lfc', label: 'log2FC 阈值', type: 'number', default: 1 },
      { name: 'q', label: 'padj 阈值', type: 'number', default: 0.05 },
    ],
    need: '表达矩阵（基因 × 样本，建议 log2）+ 分组',
    note: '这是 Welch t + BH，不是 limma 的 eBayes：小样本下方差收缩更弱，'
      + 'p 值可能比 limma 略激进。结论方向通常一致，但方法段必须写清检验方式。'
      + '每组至少 2 个样本；只有 1 组时无法比较。',
  },
  {
    id: 'tr-volcano', cat: 'diff', name: '火山图', en: 'Volcano',
    desc: '吃现成的差异结果表：红上调、绿下调、灰不显著，显著区背景打底',
    thumb: 'volcano', status: 'ready',
    tool: 'volcanotr', hint: '4 列结果表',
    fields: [],
    need: '4 列：名称、log2FC、p 或 q、标签 0/1（顺序不能换）',
    why: '',
    alt: '',
    note: '「|log2FC|≥阈值 且 p≤阈值」才算显著，不显著的点即使标签填 1 也不标名字。'
      + '手上只有表达矩阵时，先跑「两组 edgeR / DESeq2」或 limma，把结果表贴进来。',
  },
  {
    id: 'tr-volcano-group', cat: 'diff', name: '分组火山图', en: 'Grouped volcano',
    desc: '吃现成的差异结果表：点按分组着色，显著区背景打底，只标显著基因',
    thumb: 'volcano', status: 'ready',
    tool: 'volcanogroup', hint: '结果表 + 分组列',
    fields: [],
    need: '5 列：名称、log2FC、p 或 q、分组、标签 0/1（5 列顺序不能换）',
    why: '',
    alt: '',
    note: '「|log2FC|≥阈值 且 p≤阈值」才算显著；不显著的点即使标签列填 1 也不标名字。'
      + '分组只是上色用，不参与任何统计。',
  },
  {
    id: 'tr-volcano-multi', cat: 'diff', name: '多组火山图', en: 'Multi-cluster volcano',
    desc: '横轴按分组分带、纵轴 log2FC，多个比较并排在一张图里',
    thumb: 'volcano', status: 'ready',
    tool: 'volcanocluster', hint: '5 列结果表（含 cluster）',
    fields: [],
    need: '5 列：名称、log2FC、p 或 q、cluster、标签 0/1',
    why: '',
    alt: '',
    note: '横轴是分组不是 log2FC，纵轴才是 log2FC——它更像"分组的条带图"，p 只决定颜色。'
      + '组内横向抖动只为避免重叠，不携带信息。',
  },
  {
    id: 'tr-diffbar', cat: 'diff', name: '差异基因数目', en: 'DE counts',
    desc: '每个比较的上调/下调基因数，横向条形对比',
    thumb: 'barh', status: 'ready',
    fields: [
      { name: 'ref', label: '参照组', type: 'level', default: '' },
      { name: 'lfc', label: 'log2FC 阈值', type: 'number', default: 1 },
      { name: 'q', label: 'padj 阈值', type: 'number', default: 0.05 },
    ],
    need: '表达矩阵 + ≥2 个分组',
    note: '数目受阈值和测序深度影响很大，跨研究比较前先确认阈值一致。'
      + '数目多不等于生物学重要，方向与效应量更值得看。',
  },
  {
    id: 'tr-diffbubble', cat: 'diff', name: '差异气泡图', en: 'DE bubble',
    desc: 'Top 差异基因的 log2FC 与显著性，点大小表示 −log10(padj)',
    thumb: 'bubble', status: 'ready',
    fields: [
      { name: 'ref', label: '参照组', type: 'level', default: '' },
      { name: 'alt', label: '比较组', type: 'level', default: '' },
      { name: 'top', label: '展示基因数', type: 'number', default: 16 },
    ],
    need: '表达矩阵 + 分组',
    note: '按 padj 排序取前 N 个，所以图里没有「不显著」的基因；'
      + '想看整体分布请用火山图。',
  },
  {
    id: 'tr-heatmap', cat: 'diff', name: '差异基因热图', en: 'DE heatmap',
    desc: 'Top 差异基因的行 z 分数，样本按相关距离聚类',
    thumb: 'heatmap', status: 'ready',
    fields: [
      { name: 'ref', label: '参照组', type: 'level', default: '' },
      { name: 'alt', label: '比较组', type: 'level', default: '' },
      { name: 'topGenes', label: '展示基因数', type: 'number', default: 20 },
      { name: 'lfc', label: 'log2FC 阈值', type: 'number', default: 1 },
    ],
    need: '表达矩阵 + 分组',
    note: '颜色是每个基因跨样本的 z 分数（不是原始表达），所以只能看相对高低。'
      + '样本聚类用 1−Pearson 距离 + 平均连接；聚类只用于排序，不作为分型证据。',
  },
  {
    id: 'tr-group-heat', cat: 'diff', name: '多分组聚类热图', en: 'Grouped cluster heatmap',
    desc: '基因 × 样本的 log(FC) 热图，上方两级分组色条，行按层次聚类重排，可导出四格式',
    thumb: 'heatmap', status: 'ready', tool: 'groupheat',
    fields: [],
    need: '数值矩阵（首列物质 ID、首行样本名，NA 填 0）+ 分组表（首列样本名，其余列各级分组）',
    note: '列按分组表排列、不做聚类——分组色条要能合并成标签块；行聚类只用于排序。'
      + '色标默认按 |最大值| 对称，0 落在白色中点。NA 一律按 0 处理，图注必须写明。',
  },

  /* ---------------- 富集分析 ---------------- */
  {
    id: 'tr-beeswarm', cat: 'diff', name: '蜂巢小提琴图', en: 'Beeswarm violin',
    desc: '基因 × 分组，每格把观测值按数值展开成蜂群，红不红看表达',
    thumb: 'beeswarm', status: 'ready',
    tool: 'beeswarm', hint: '长表（基因/分组/数值）或宽表',
    fields: [],
    need: '长数据三列（基因 / 分组 / 数值），或宽数据（首列分组、其余列基因）；允许缺失值',
    why: '',
    alt: '',
    note: '横向位置就是数值，重叠的点按「蜂群排布」上下错开；一格里点太多时会按等距抽稀，'
      + '状态栏会告诉你抽掉了多少。',
  },
  {
    id: 'tr-enrich', cat: 'enrich', name: '富集气泡图', en: 'Enrichment bubble',
    desc: '差异基因的超几何富集，点大小为命中数、颜色为 −log10 padj',
    thumb: 'bubble', status: 'ready',
    fields: [
      { name: 'ref', label: '参照组', type: 'level', default: '' },
      { name: 'alt', label: '比较组', type: 'level', default: '' },
      { name: 'lfc', label: 'log2FC 阈值', type: 'number', default: 1 },
      { name: 'q', label: 'padj 阈值', type: 'number', default: 0.05 },
      { name: 'top', label: '展示通路数', type: 'number', default: 12 },
    ],
    need: '表达矩阵 + 分组 + 通路基因集',
    note: '用的是**内置通路子集**（KEGG/Reactome 摘录，每条约 14–24 个基因），'
      + '超几何检验 + BH。它适合快速看方向，不能替代 clusterProfiler 的完整库；'
      + '正式分析请用完整 GMT 或走「组学与富集」页。',
  },
  {
    id: 'tr-enrich-circle', cat: 'enrich', name: '富集圈图', en: 'Enrichment circle',
    desc: '四圈组合图：分类色带 / 背景基因数（色=-log10P）/ 上下调比例 / RichFactor 极坐标柱',
    thumb: 'circle', status: 'ready',
    tool: 'enrichcircle', hint: '6 列富集表',
    fields: [],
    need: '6 列：ID、分类、背景基因数、P 或 Q、上调数、下调数（只有 5 列时第 5 列=前景数）',
    why: '',
    alt: '',
    note: '分类名大小写要一致，否则同一分类会被拆成多个颜色。'
      + '柱长是效应量（比例）、圈色是显著性，两者不要混读。',
  },
  {
    id: 'tr-enrich-net', cat: 'enrich', name: '富集网络图', en: 'Enrichment network',
    desc: '通路—基因二部图，一个基因连多条通路时说明通路间共享基因',
    thumb: 'network', status: 'ready',
    fields: [
      { name: 'ref', label: '参照组', type: 'level', default: '' },
      { name: 'alt', label: '比较组', type: 'level', default: '' },
      { name: 'lfc', label: 'log2FC 阈值', type: 'number', default: 1 },
      { name: 'top', label: '通路数', type: 'number', default: 6 },
    ],
    need: '表达矩阵 + 分组',
    note: '节点位置是按行等距排的（不是力导向），所以「看起来近」没有含义；'
      + '要看的是连线密度与共享基因。',
  },
  {
    id: 'tr-kegg-gene', cat: 'enrich', name: 'KEGG 通路富集', en: 'KEGG pathway enrichment',
    desc: 'Ensembl/SYMBOL → KEGG 通路，柱状/气泡/和弦/圈图 + 结果表',
    thumb: 'barh', status: 'ready',
    tool: 'kegggene', hint: '基因列表（第二列可放 log2FC）',
    fields: [],
    need: '第一列基因 ID（ENSEMBL 优先，也可 SYMBOL），第二列可放 log2FC；内置人 320 条 / 小鼠 302 条通路',
    why: '',
    alt: '',
    note: '打开「包含 log2FC 列」后结果表会多出上调/下调数与平均 log2FC，柱状图也能按方向着色。'
      + '通路之间基因重叠严重，显著项常成串出现——报结果时优先挑小而干净的通路。',
  },
  {
    id: 'tr-enrich-chord', cat: 'enrich', name: '富集和弦柱图', en: 'Chord + bar',
    desc: '左半圆基因、右半圆通路（和弦连接）+ 右上角 −log10(P) 横条',
    thumb: 'chord', status: 'ready',
    tool: 'chordbar', hint: '3 列富集表',
    fields: [],
    need: '3 列：通路、基因或代谢物（用 / 分隔）、P 值',
    why: '',
    alt: '',
    note: '默认取前 5 条。多通路共享同一批基因时线会很密——这正是「通路冗余」的证据，'
      + '不要当成多条独立结论。',
  },

  /* ---------------- 基因集评分 ---------------- */
  {
    id: 'tr-enrich-chord-diff', cat: 'enrich', name: '富集差异和弦图', en: 'Chord (differential)',
    desc: '左半圆基因（外环色 = log2FC 深浅）、右半圆通路，连线表示归属',
    thumb: 'chord', status: 'ready',
    tool: 'chorddiff', hint: '0/1 矩阵 + logFC',
    fields: [],
    need: '首行通路名、首列基因、中间 0/1、末列 log2FC（一列都不能少）',
    why: '',
    alt: '',
    note: '连线由 0/1 决定，没有阈值可调——筛基因这一步在上游做完。'
      + '多条通路共享同一批基因时线会很密，这反映的是注释冗余，不是多个独立结论。',
  },
  {
    id: 'tr-sankeybubble', cat: 'enrich', name: '桑基气泡图', en: 'Sankey + bubble',
    desc: '左边「基因/代谢物 → 通路」桑基，右边同一条 y 上叠气泡（Rich factor / 数量 / P）',
    thumb: 'chord', status: 'ready',
    tool: 'sankeybubble', hint: '5 列富集结果表',
    fields: [],
    need: '5 列：通路、GeneRatio 或 Impact、P 或 Q、基因列表（用 / 分隔）、数量',
    why: '',
    alt: '',
    note: '通路名带逗号时不能用逗号分隔粘贴（会被拆列），请用 Excel 上传或 Tab 分隔。'
      + '与「富集气泡图」的区别：这张把成员摊开，能看出每条通路具体由哪些基因撑起来的。',
  },
  {
    id: 'tr-gsea', cat: 'geneset', name: 'GSEA', en: 'GSEA',
    desc: '全基因组排序 → 基因集 ES/NES → 汇总曲线 + 单集三面板富集图',
    thumb: 'line', status: 'ready',
    tool: 'gsea', hint: '表达矩阵 + 分组',
    fields: [],
    need: '基因×样本表达矩阵（全转录组）+ 两组分组；基因集库 GO/KEGG/Reactome/DO/MSigDB/自定义',
    why: '',
    alt: '',
    note: '不筛差异基因，直接在全排序表上扫基因集，能看到「细微但协调」的变化。'
      + 'p 用同规模随机基因集的经验零分布近似的，不是 fgsea 的精确置换 p。',
  },
  {
    id: 'tr-gsva', cat: 'geneset', name: 'GSVA', en: 'GSVA',
    desc: '表达矩阵 + 两组 → 每样本基因集评分 → 组间 t 检验 → 双色条形图',
    thumb: 'barh', status: 'ready',
    tool: 'gsva', hint: '表达矩阵 + 分组',
    fields: [],
    need: '基因×样本表达矩阵 + 样本分组（恰好两组，第一组=实验组）；内置 GO(8 物种)/KEGG(人鼠)/Hallmark(人)',
    why: '',
    alt: '',
    note: 't 值只反映两组评分差异，不是通路活性绝对值；n=3 vs 3 时排前几名的不稳定。'
      + '与 ssGSEA 的分工：那张出「基因集 × 样本」矩阵，这张直接出组间比较结果。',
  },
  {
    id: 'tr-ssgsea', cat: 'geneset', name: 'ssGSEA', en: 'ssGSEA',
    desc: '每个样本对每条通路的富集分数，输出基因集 × 样本矩阵与热图',
    thumb: 'heatmap', status: 'ready',
    tool: 'ssgsea', hint: '表达矩阵',
    fields: [],
    need: '表达矩阵（基因 × 样本）+ 基因集（内置 GO BP 250 集，或上传 gmt）',
    why: '',
    alt: '',
    note: '秩权重默认 0.75（GSVA 的实现口径），设 0 退回 Barbie 原版等权。'
      + '分数只在同一基因集内跨样本可比，跨基因集不可直接比大小。'
      + 'KEGG / MSigDB 未内置（授权与体积），请自行下载 gmt 上传。',
  },
  {
    id: 'tr-gsea-ranked', cat: 'geneset', name: 'GSEA（按差异倍数排序）', en: 'Ranked GSEA',
    desc: '按 log2FC 排序基因，计算通路的富集轨迹、NES 与置换 p',
    thumb: 'curve', status: 'ready',
    fields: [
      { name: 'alt', label: '比较组', type: 'level', default: '' },
      { name: 'ref', label: '参照组', type: 'level', default: '' },
      { name: 'perms', label: '置换次数', type: 'number', default: 200 },
    ],
    need: '表达矩阵 + 分组 + 通路基因集',
    note: '置换的是「哪些位置算命中」而不是样本标签（基因集置换），'
      + '所以 p 值的含义是「随机基因集能达到同样 ES 的概率」。'
      + '200 次置换的 p 下限约 0.005，需要更小的 p 请提高置换次数或换 fgsea。',
  },

  /* ---------------- 相关与互作 ---------------- */
  {
    id: 'tr-immcorr', cat: 'relation', name: '细胞丰度与基因表达量的相关性热图',
    en: 'Immune abundance × gene expression',
    desc: '免疫细胞丰度 × 基因表达量，逐格求 r 与 p，红正蓝负，按 p 打星号',
    thumb: 'heatmap', status: 'ready',
    tool: 'immcorr', hint: '表达 + 丰度 + 基因清单（三张表）',
    fields: [],
    need: '表一 基因×样本表达量、表二 样本×细胞类型丰度（CIBERSORT 输出即可）、表三 要展示的基因清单',
    why: '',
    alt: '',
    note: '星号是原始 p，没有做多重校正——6 个细胞类型 × 10 个基因 = 60 次检验，'
      + '全是噪声也会有几个 p<0.05。把星号当证据之前，先用导出的 r/p 表自己算 BH。',
  },
  {
    id: 'tr-corrmatrix', cat: 'relation', name: '相关性和弦图', en: 'Correlation chord',
    desc: '物质两两相关：色带宽度 ∝ |r|，红正绿负；按 P 值筛后取 |r| 前 N',
    thumb: 'chord', status: 'ready',
    tool: 'corchord', hint: '物质 × 样本矩阵',
    fields: [],
    need: '首行样本名、首列物质 ID 的数值矩阵，样本数 ≥ 5',
    why: '',
    alt: '',
    note: '样本少时 |r| 门槛极高（n=12 需 |r|≥0.576 才 p<0.05），图稀疏是统计事实不是画错。'
      + '原始强度跨几个数量级时用 spearman 或勾选先取 log2。',
  },
  {
    id: 'tr-corrchord', cat: 'relation', name: '基因集交叉相关弦图', en: 'Cross-set correlation',
    desc: '两个基因集之间的基因对相关，线宽表示 |r|、颜色表示方向',
    thumb: 'chord', status: 'ready',
    fields: [
      { name: 'setA', label: '基因集 A', type: 'set', default: '' },
      { name: 'setB', label: '基因集 B', type: 'set', default: '' },
      { name: 'minR', label: '|r| 阈值', type: 'number', default: 0.6 },
    ],
    need: '表达矩阵 + 两组基因列表',
    note: '只画 |r| ≥ 阈值的前 40 对，按 |r| 排序。样本数少时相关不稳，'
      + '线多不代表通路之间真有调控关系。',
  },

  /* ---------------- 进阶（需后端） ---------------- */
  {
    id: 'tr-limma', cat: 'diff', name: 'limma 差异分析', en: 'limma',
    desc: '线性模型 + 经验贝叶斯方差收缩，输出 logFC / P / adj.P，可导出 Excel',
    thumb: 'volcano', status: 'ready',
    tool: 'limma', hint: '矩阵 + 分组',
    fields: [],
    need: '探针/基因 × 样本表达矩阵 + 样本分组（每组 ≥ 2）',
    why: '',
    alt: '',
    note: '第一组为实验组、第二组为对照组，logFC = 实验 − 对照。'
      + '芯片原始值先 log2；已取过对数的矩阵不要再取。'
      + 'arrayWeights 用样本残差方差的迭代近似，与 R 的 REML 版不完全等价，方法段需写明。',
  },
  {
    id: 'tr-de2', cat: 'diff', name: '两组 edgeR / DESeq2', en: 'Two-group edgeR / DESeq2',
    desc: '不写比较组表：分组第一组为实验组，直接出一张 logFC / P / 校正 P 的表',
    thumb: 'table', status: 'ready',
    tool: 'de2', hint: 'count + 分组',
    fields: [],
    need: '原始 read count 矩阵 + 样本分组（恰好两组）',
    why: '',
    alt: '',
    note: '组别方向由分组表里组别出现的先后决定：先出现的是实验组。'
      + '超过两组会报错并提示改用带比较组表的版本。',
  },
  {
    id: 'tr-edger', cat: 'diff', name: 'edgeR / DESeq2 差异分析', en: 'edgeR / DESeq2',
    desc: '负二项模型检验 read count，输出各比较组的上调/下调基因数',
    thumb: 'barh', status: 'ready',
    tool: 'edger', hint: 'count + 分组 + 比较组',
    need: '原始 read count 矩阵 + 分组表 + 比较组表',
    why: '负二项模型的离散度估计（经验贝叶斯收缩、趋势拟合）与标准化因子计算都在 R 里；'
      + '前端拿 log 表达值做不了这套。',
    alt: '把 counts 交给 R（DESeq2）出结果表，再用本页的火山图/热图展示。',
  },
  {
    id: 'tr-wgcna', cat: 'advanced', name: 'WGCNA', en: 'WGCNA',
    desc: '软阈值 → 共表达模块 → 模块-性状关联 → 核心基因，四步出九张图',
    thumb: 'network', status: 'ready',
    tool: 'wgcna', hint: '表达矩阵 + 表型',
    fields: [],
    need: '基因×样本表达矩阵（已标准化、无空值）+ 样本×表型表（可选）；基因上限 800',
    why: '',
    alt: '',
    note: '与「机器学习 → WGCNA 共表达网络」是同一个工具页，这里只是转录组入口。'
      + '样本 <15 时模块边界不稳，|r|=0.9 的模块相关换批可能就没了。',
  },
  {
    id: 'tr-go', cat: 'enrich', name: 'GO 富集', en: 'GO enrichment',
    desc: 'Ensembl/SYMBOL → GO 术语（BP/CC/MF），柱状/气泡/圈图/和弦图 + 结果表',
    thumb: 'barh', status: 'ready',
    tool: 'gogene', hint: '基因列表（第二列可放 log2FC）',
    fields: [],
    need: '第一列基因 ID（ENSEMBL 优先，也可 SYMBOL），第二列可放 log2FC；内置 8 个物种的 GO 注释',
    why: '',
    alt: '',
    note: 'BP/CC/MF 不要混着排序：CC 的小术语容易占满前 20 条。'
      + '只测某个分类时背景按该分类重算，p 值才可比。',
  },
  {
    id: 'tr-do', cat: 'advanced', name: 'DO 富集', en: 'Disease ontology',
    desc: 'Ensembl 基因 → 疾病本体术语，柱状/气泡/和弦/网络/圈图 + 结果表',
    thumb: 'barh', status: 'ready',
    tool: 'doenrich', hint: 'Ensembl ID 列表',
    fields: [],
    need: 'Ensembl gene ID 一列（ENSG00000…），DO 注释库已内置（1,425 术语 / 8,229 基因）',
    why: '',
    alt: '',
    note: 'DO 术语粒度很细，小术语（背景几十个基因）容易产生极小 p 值，'
      + '看结果要同时看 size 和 RichFactor，别只盯 padj。',
  },
];
