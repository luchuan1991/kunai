/* 单细胞分析 · 目录
 *
 * 契约同微生物/肿瘤模块：条目是数据，运行逻辑在 pages_sc.js（RUNNERS_SC），
 * 计算在 sc_engine.js。
 *
 * 单细胞的现实约束：全表达矩阵动辄几百 MB，浏览器扛不住。
 * 所以本模块的输入定为「细胞宽表」——每行一个细胞，含 UMAP 坐标、样本、亚群、
 * 以及若干标记基因的表达值。用这份表能出的图（降维、组成、点图、周期）都已实现；
 * 必须吃全矩阵或外部参考的分析（inferCNV、CIBERSORT、自动注释、富集）标「需后端」。
 */
'use strict';

const SC_CATS = [
  {
    id: 'overview', cn: '总览', en: 'Overview', ico: 'wizard',
    desc: '先看流程，确认手上的表能接哪一步。',
  },
  {
    id: 'dimred', cn: '降维与分群', en: 'Embedding', ico: 'scatter',
    desc: 'UMAP 着色、分组分面、亚群比例气泡。',
  },
  {
    id: 'compose', cn: '组成比较', en: 'Composition', ico: 'stack',
    desc: '样本间亚群构成，以及组间比例差异的统计。',
  },
  {
    id: 'expr', cn: '表达与标记', en: 'Markers', ico: 'heatmap',
    desc: '基因表达叠加、点图、小提琴、丰度-表达关系。',
  },
  {
    id: 'state', cn: '细胞状态', en: 'Cell state', ico: 'uncertainty',
    desc: '细胞周期打分与组间周期分布比较。',
  },
  {
    id: 'advanced', cn: '进阶分析', en: 'Advanced', ico: 'model',
    desc: '需要全矩阵、参考图谱或外部签名矩阵的分析。',
  },
];

const SC_ITEMS = [
  /* ---------------- 总览 ---------------- */
  {
    id: 'sc-pipeline', cat: 'overview', name: '单细胞流程', en: 'Pipeline',
    desc: '从质控到注释的五步流程，标出每一步的输入、工具和平台对应页面',
    thumb: 'pipeline', status: 'ready', noData: true,
    fields: [],
    need: '无需数据（流程对照图）',
    note: '本页从第 4 步接起。建库、比对、定量、质控在上游完成；'
      + '需要重跑上游时走「组学流程」页或 Seurat/Scanpy。',
  },

  /* ---------------- 降维与分群 ---------------- */
  {
    id: 'sc-umap', cat: 'dimred', name: '细胞 UMAP 分群图', en: 'UMAP embedding',
    desc: '按亚群、样本、分组或某个基因的表达着色，亚群名标在质心',
    thumb: 'umap', status: 'ready',
    fields: [
      { name: 'colorBy', label: '着色方式', type: 'select', default: 'cluster', options: ['cluster', 'sample', 'group', 'gene'] },
      { name: 'gene', label: '基因（仅「基因表达」时生效）', type: 'gene', default: '' },
    ],
    need: '细胞宽表（含 UMAP1/UMAP2 与亚群列）',
    note: '坐标直接取表里的 UMAP（由上游算出）。本页不做降维，'
      + '所以图注里的「UMAP」指上游 embedding，参数（n_neighbors / min_dist）要写在那里。',
  },
  {
    id: 'sc-facet', cat: 'dimred', name: '分组分面 UMAP', en: 'Faceted UMAP',
    desc: '按样本或分组拆成多个小图，灰度显示其余细胞，看亚群是否只来自某组',
    thumb: 'facet', status: 'ready',
    fields: [
      { name: 'by', label: '按什么拆分', type: 'select', default: 'group', options: ['group', 'sample'] },
    ],
    need: '细胞宽表 + 样本/分组列',
    note: '同一坐标范围下分面，灰色是「其它组」的细胞。'
      + '若某亚群几乎只在一个分组里出现，提示它可能是批次效应或该组特有状态，需要回到 QC 核对。',
  },
  {
    id: 'sc-bubble', cat: 'dimred', name: '亚群比例气泡图', en: 'Proportion bubble',
    desc: '亚群 × 样本的气泡矩阵，点大小表示该样本内的占比',
    thumb: 'bubble', status: 'ready',
    fields: [
      { name: 'by', label: '列方向', type: 'select', default: 'sample', options: ['sample', 'group'] },
    ],
    need: '细胞宽表 + 样本列',
    note: '比堆叠柱状图更容易比较单个亚群：一眼能看出某亚群在哪几个样本里缺位。'
      + '点大小按占比的平方根缩放，避免稀有亚群完全看不见。',
  },

  /* ---------------- 组成比较 ---------------- */
  {
    id: 'sc-umap-compare', cat: 'dimred', name: 'UMAP细胞亚群比对', en: 'UMAP subtype comparison',
    desc: '两个分组并排、共享坐标与配色，比组间细胞组成差异',
    thumb: 'facet', status: 'ready',
    tool: 'umapcompare', hint: '四列：UMAP_1 / UMAP_2 / 亚群 / 分组',
    fields: [],
    need: '已有的降维结果（UMAP 或 tSNE 坐标）+ 亚群 + 分组；分组多于两个只取前两个',
    why: '',
    alt: '',
    note: '本页不做降维，坐标必须是你在 Seurat / Scanpy 里算好的。两组细胞数常差很多，'
      + '面板看起来「密」不等于比例高——要比组成请用「亚群比例比较」。',
  },
  {
    id: 'sc-composition', cat: 'compose', name: '样本组成堆叠柱状图', en: 'Composition',
    desc: '每个样本一根柱，按亚群堆叠，看整体构成',
    thumb: 'stacked', status: 'ready',
    fields: [
      { name: 'by', label: '横轴单位', type: 'select', default: 'sample', options: ['sample', 'group'] },
    ],
    need: '细胞宽表 + 样本列',
    note: '分母是该样本（或该组）的全部细胞。细胞数差异大时，比例图会掩盖绝对量的差异，'
      + '论文里最好把每组的细胞总数也标出来（本图在样本名下给了 n）。',
  },
  {
    id: 'sc-proportion', cat: 'compose', name: '亚群比例比较', en: 'Proportion comparison',
    desc: '各亚群的组均值 ± SE，附整体构成卡方检验',
    thumb: 'barh', status: 'ready',
    fields: [],
    need: '细胞宽表 + 样本 + 分组（每组 ≥2 个样本）',
    note: '统计用「亚群 × 分组」列联表的卡方检验，检验的是整体构成是否随分组变化，'
      + '不是单个亚群。要逐亚群下结论，需做比例回归（如 speckle / propeller）或置换检验（后端）。',
  },

  /* ---------------- 表达与标记 ---------------- */
  {
    id: 'sc-feature', cat: 'expr', name: '基因表达 UMAP', en: 'Feature plot',
    desc: '把一个基因的表达量铺到 UMAP 上，灰→蓝→红，看它在哪个亚群高',
    thumb: 'feature', status: 'ready',
    fields: [
      { name: 'gene', label: '基因', type: 'gene', default: '' },
    ],
    need: '细胞宽表，且包含该基因的表达列',
    note: '颜色按本数据的最大值归一，不同基因之间不可直接比颜色深浅。'
      + '低表达细胞保留灰底，是为了不把所有细胞都染成同一种颜色。',
  },
  {
    id: 'sc-dot', cat: 'expr', name: '多基因点图', en: 'Dot plot',
    desc: '基因 × 亚群：颜色为跨亚群 z 分数，点大小为表达细胞比例',
    thumb: 'dot', status: 'ready',
    fields: [
      { name: 'genes', label: '基因（逗号分隔）', type: 'genes', default: '' },
    ],
    need: '细胞宽表 + 标记基因列',
    note: '颜色是每个基因跨亚群的 z 分数，所以同一个点不能跨基因比较绝对值；'
      + '点大小是表达该基因（>0）的细胞比例。注释时看「哪个亚群又高又广」。',
  },
  {
    id: 'sc-violin', cat: 'expr', name: '多行多列小提琴图', en: 'Violin grid',
    desc: '每行一个基因、横轴为亚群，看分布形状而不只是均值',
    thumb: 'violin', status: 'ready',
    fields: [
      { name: 'genes', label: '基因（逗号分隔，最多 6 个）', type: 'genes', default: '' },
    ],
    need: '细胞宽表 + 基因表达列',
    note: '密度用 12 个分位点近似，形状够判断「单峰 / 双峰 / 长尾」，但不是严格的 KDE；'
      + '黑点是中位数。',
  },
  {
    id: 'sc-abundance', cat: 'expr', name: '细胞丰度与基因表达相关', en: 'Abundance vs expression',
    desc: '每个「样本 × 亚群」格子的占比与该基因平均表达做散点，给 Spearman ρ',
    thumb: 'scatter', status: 'ready',
    fields: [
      { name: 'gene', label: '基因', type: 'gene', default: '' },
    ],
    need: '细胞宽表（每格 ≥3 个细胞）',
    note: '这是在「样本 × 亚群」层面看关系，不是单细胞层面；点的大小是该格细胞数。'
      + '格子少（<8）时 ρ 不稳，只作探索。',
  },

  /* ---------------- 细胞状态 ---------------- */
  {
    id: 'sc-cycle', cat: 'state', name: '细胞周期分析', en: 'Cell cycle',
    desc: '按细胞周期（G1 / S / G2M）给降维图着色，看增殖细胞集中在哪个亚群',
    thumb: 'cycle', status: 'ready',
    tool: 'cellcycle', hint: '细胞宽表（含 UMAP/tSNE 坐标）',
    fields: [],
    need: '细胞宽表，含 S 期与 G2M 期标记基因（如 PCNA、TOP2A）',
    note: '打分是「标记基因均值 − 该细胞全体基因均值」（AddModuleScore 的简化版）；'
      + '判定规则同 Seurat：两者都 ≤0 记 G1，否则取较高者。'
      + '标记基因不全时结论偏粗，正式分析请用完整 cc.genes.2019。',
  },
  {
    id: 'sc-cycle-bar', cat: 'state', name: '细胞周期比例图', en: 'Cell cycle proportion',
    desc: '每个亚群的 G1 / G2M / S 构成比（堆叠条）与细胞数（单色条）并排',
    thumb: 'cyclebar', status: 'ready',
    tool: 'cyclebar', hint: '细胞宽表（亚群 + phase 或周期 marker）',
    fields: [],
    need: '细胞宽表：细胞 ID、亚群（cluster / celltype）、phase 列或 S·G2M 标记基因',
    note: '左栏是构成比（每行加起来为 1），右栏才是样本量——80 个细胞里 30% 是 S 期，'
      + '和 8000 个细胞里 30% 是 S 期差一个数量级。本图不报 p 值；'
      + '同一批细胞的分期不是独立观测，当独立样本做卡方会高估显著性。',
  },

  /* ---------------- 进阶（需后端） ---------------- */
  {
    id: 'sc-cibersort', cat: 'advanced', name: 'CIBERSORT 免疫浸润', en: 'CIBERSORT',
    desc: '用单细胞参考反卷积 bulk 表达谱，估计各细胞类型比例（堆积柱 + 箱线图）',
    thumb: 'stacked', status: 'ready',
    tool: 'cibersort', hint: '参考 + bulk + 分组',
    fields: [],
    need: '三个文件：参考（签名矩阵 CSV / .rds / .h5ad）、bulk 表达矩阵、样本分组',
    why: '',
    alt: '',
    note: '参考来自你自己的单细胞注释，不是固定 LM22。比例是相对值、彼此不独立；'
      + '不含置换检验，所以没有 deconvolution P-value。',
  },
  {
    id: 'sc-cnv', cat: 'advanced', name: '单细胞CNV分析（infercnv）', en: 'inferCNV',
    desc: '按基因座顺序排表达矩阵，滑窗 + 3 状态 HMM，蓝缺失 / 红扩增',
    thumb: 'heatmap', status: 'ready', foot: '表达矩阵+注释',
    tool: 'infercnv', hint: '表达矩阵 + 细胞注释',
    fields: [],
    need: '表达矩阵（基因 × 细胞）+ 细胞注释（cell、celltype）；基因座顺序取自 HGNC 细胞遗传带',
    why: '',
    alt: '',
    note: '参考细胞填细胞类型名（逗号分隔），才会逐箱扣掉正常细胞的本底；留空等于不做参考扣除。'
      + '横轴是基因顺序不是碱基坐标，HMM 是 3 状态简化模型——方法段要照实写，'
      + '别把段边界当碱基级断点。',
  },
  {
    id: 'sc-annotate', cat: 'advanced', name: 'scMayoMap自动注释', en: 'Auto annotation',
    desc: 'marker 打分给每个亚群贴标签，UMAP 着色 + 簇×细胞类型 score 热图',
    thumb: 'umap', status: 'ready',
    tool: 'mayomap', hint: '细胞宽表 + marker 表',
    fields: [],
    need: '细胞宽表（UMAP1/UMAP2 + 亚群列 + 基因列）+ marker 表（细胞类型 + 基因）；'
      + '内置一套肺组织经典 marker 可直接跑',
    why: '',
    alt: '',
    note: '内置 marker 是人工整理的肺组织经典标记，不是 scMayoMap 的组织特异库；正式分析请上传自己的 marker 表。'
      + 'margin < 0.3 的簇说明两种类型打分接近，别硬信标签。',
  },
  {
    id: 'sc-kegg', cat: 'advanced', name: '富集分析（KEGG）', en: 'KEGG enrichment',
    desc: '亚群 marker 表映射到 KEGG 通路，出气泡图 / 条带图 / 双拼',
    thumb: 'barh', status: 'ready',
    tool: 'keggenrich', hint: 'marker 表 / rds', foot: 'marker 表',
    fields: [],
    need: 'marker 表（FindAllMarkers 形状：gene、cluster、avg_log2FC、p_val_adj）或一列基因清单；'
      + '内置人 320 条 / 小鼠 302 条通路',
    why: '',
    alt: '',
    note: '默认只留 avg_log2FC > 0.25 且 p_val_adj < 0.05 的正向 marker——直接拿整张全表去富集，'
      + '等于把全转录组当输入。rds 只在里面存的是 data.frame 时能直读，'
      + 'Seurat 的 S4 对象页面会给一行 R 导出命令。',
  },
  {
    id: 'sc-go', cat: 'advanced', name: '富集分析（GO）', en: 'GO enrichment',
    desc: 'marker 表映射到 GO 三本体，出气泡图或条带图，颜色/大小/X 轴可换指标',
    thumb: 'barh', status: 'ready', tool: 'goenrich', hint: 'Seurat marker 表（rds / csv）', foot: 'marker 表',
    fields: [],
    need: '单细胞 marker 表（gene / cluster / avg_log2FC / p_val_adj）+ GO 注释库（8 个物种已构建）',
    why: '',
    alt: '',
    note: '「功能选择」选 all 是把 BP/CC/MF 混在一起排 p 值，条目多的本体容易霸榜；'
      + '图上会标出各占几条。GO 是 DAG 不是通路表，显著项成串多半是同一条路径的不同层级。',
  },
];
