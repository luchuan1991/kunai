/* 肿瘤生信 · 分析目录
 *
 * 与微生物模块同一套契约：条目是数据，运行逻辑在 pages_tumor.js（RUNNERS），
 * 计算在 tb_engine.js。status 只有 ready / planned 两种：
 *   ready   = 前端内核真能出图/出表
 *   planned = 需要后端（CNV 分段文件、NMF 特征分解、克隆演化推断、融合、新抗原）
 *             必须写清 need / why / alt，不放点了必报错的入口。
 *
 * 方法学口径写进 note，前端会一并显示并随图注复制。
 */
'use strict';

const TB_CATS = [
  {
    id: 'overview', cn: '突变总览', en: 'Overview', ico: 'stack',
    desc: '一眼看清队列的突变格局：谁突变多、哪些基因反复出现。',
  },
  {
    id: 'pattern', cn: '突变图谱', en: 'Pattern', ico: 'heatmap',
    desc: '聚类、样本级突变构成与碱基替换谱。',
  },
  {
    id: 'single', cn: '单基因视图', en: 'Single gene', ico: 'scatter',
    desc: '把单个基因的突变摊到蛋白序列上，看热点在哪。',
  },
  {
    id: 'interaction', cn: '共现与互斥', en: 'Co-occurrence', ico: 'network',
    desc: '基因两两之间是同现还是互斥——常用来提示通路冗余。',
  },
  {
    id: 'advanced', cn: '进阶分析', en: 'Advanced', ico: 'model',
    desc: '需要后端算法或额外输入（CNV、特征分解、克隆演化）。',
  },
];

const TB_ITEMS = [
  /* ---------------- 突变总览 ---------------- */
  {
    id: 'tb-onco', cat: 'overview', name: '基因突变瀑布图', en: 'Oncoplot',
    desc: 'MAF 直接出图：顶部 TMB、中间基因×样本矩阵、右侧突变频率，可叠加分组注释',
    thumb: 'oncoplot', status: 'ready',
    tool: 'oncoplot', hint: 'MAF + 生存表（可选）',
    fields: [],
    need: 'MAF（须含 Hugo_Symbol / Tumor_Sample_Barcode / Variant_Classification）；生存表可选',
    note: '样本按突变总数排序。同一格子里有多条突变时按主类型着色，格内数字为条数。'
      + '只画前 N 个基因，图注要写 N，否则读者会以为这是全基因组的频率排序。',
  },
  {
    id: 'tb-swimlane', cat: 'overview', name: '突变泳道图', en: 'Mutation swimlane',
    desc: '每个样本一条泳道，竖线标出突变落在哪个基因，一眼看负荷与分布',
    thumb: 'swimlane', status: 'ready',
    fields: [{ name: 'topGenes', label: '展示基因数', type: 'number', default: 18 }],
    need: 'MAF / 长表',
    note: '与瀑布图同一份数据的不同读法：瀑布图强调「哪个基因常突变」，泳道图强调'
      + '「哪个样本突变密集」。行按突变负荷排序。',
  },
  {
    id: 'tb-treatment', cat: 'overview', name: '治疗泳道图', en: 'Treatment swimlane',
    desc: '每个患者一条泳道，色块是治疗区间，条形末端与时间点是结局/事件',
    thumb: 'swimlane', status: 'ready',
    tool: 'swimlane', hint: '患者时间线（三张表）',
    fields: [],
    need: '表1 患者/时长/治疗（必需）；表2 患者/结局；表3 患者/时间/状态',
    note: '第二列必须是时长不是日期。同一患者可多行（多段治疗），表2 一个患者只能有一个结局。'
      + '行按总时长降序排，随访最久的在最上面。',
  },
  {
    id: 'tb-swimheat', cat: 'overview', name: '热图泳道图', en: 'Annotated swimlane',
    desc: '左侧临床注释热图，右侧随访虚线，线上标出治疗与进展事件',
    thumb: 'swimlane', status: 'ready',
    tool: 'swimheat', hint: '注释表 + 随访 + 事件',
    fields: [],
    need: '表1 患者+临床注释（列数不限）；表2 患者/总时长/末次状态；表3 患者/时间/事件',
    note: '与「治疗泳道图」的区别：这张用一条线+散点表示"随访到哪天、期间发生了什么"，'
      + '适合患者多、只需要事件时点的队列；要画每段治疗各占多久请用堆叠条那张。',
  },
  {
    id: 'tb-genefreq', cat: 'overview', name: '驱动基因频率', en: 'Gene frequency',
    desc: '前 N 个基因的突变样本占比，条形按突变类型堆叠',
    thumb: 'genefreq', status: 'ready',
    fields: [{ name: 'topGenes', label: '展示基因数', type: 'number', default: 15 }],
    need: 'MAF / 长表',
    note: '分母是队列样本数（含未突变样本），不是突变总数。若队列里混入正常对照，'
      + '先把对照剔除，否则频率会被稀释。',
  },
  {
    id: 'tb-tmb', cat: 'overview', name: 'TMB 计算与分布', en: 'Tumor mutation burden',
    desc: '逐样本突变负荷（突变/Mb），按分组着色并标中位数',
    thumb: 'barh', status: 'ready',
    fields: [{ name: 'panelMb', label: '检测区间大小（Mb）', type: 'number', default: 30, hint: 'WES 约 30 Mb；目标面板按实际设计填，常见 0.5–2 Mb' }],
    need: 'MAF / 长表 + 检测区间大小',
    note: 'TMB = 突变数 / 区间大小（Mb）。口径差异极大：是否计入同义突变、是否只算编码区、'
      + '阈值取多少，各癌种指南不同。写方法时必须交代 panel 大小与计数范围，否则数字不可比。',
  },

  /* ---------------- 突变图谱 ---------------- */
  {
    id: 'tb-mutheat', cat: 'pattern', name: '基因突变热图', en: 'Mutation heatmap',
    desc: '基因 × 样本矩阵，格色=突变类型；顶部突变数、底部临床注释',
    thumb: 'heatmap', status: 'ready',
    tool: 'mutheat', hint: '矩阵 + 注释表',
    fields: [],
    need: '表1 基因×样本矩阵（格内填突变类型）；表2 样本×临床注释（可选）',
    note: '行序按表一原样保留（基因顺序本身是信息，自动重排会打乱作者想强调的重点）；'
      + '列序可改按突变数降序。表二按样本名精确对齐，名字不一致会整列留白。',
  },
  {
    id: 'tb-heatlane', cat: 'pattern', name: '热图泳道图', en: 'Heatmap with lanes',
    desc: '样本 × 突变类型的构成热图，左侧分组泳道、右侧 TMB 条，看负荷与类型偏好',
    thumb: 'heatlane', status: 'ready',
    fields: [{ name: 'panelMb', label: '检测区间大小（Mb）', type: 'number', default: 30 }],
    need: 'MAF / 长表',
    note: '颜色深浅是「该样本该类型的突变条数」相对全队列最大值，不是比例；'
      + '所以高负荷样本整行都深。要比较组间类型构成，看「突变频谱」更合适。',
  },
  {
    id: 'tb-spectrum', cat: 'pattern', name: '突变频谱（6 类）', en: 'Mutational spectrum',
    desc: 'C>A / C>G / C>T / T>A / T>C / T>G 六类替换的组内构成比',
    thumb: 'spectrum', status: 'ready',
    fields: [],
    need: 'MAF 含 Reference_Allele 与 Tumor_Seq_Allele2',
    note: '以嘧啶为参照做互补归一。这是 6 通道构成，不是 96 通道 SBS signature ——'
      + '后者需要三核苷酸上下文与 NMF 分解，属后端（见「突变特征分解」）。',
  },

  /* ---------------- 单基因 ---------------- */
  {
    id: 'tb-lollipop', cat: 'single', name: '基因突变棒棒糖图', en: 'Lollipop plot',
    desc: '一个基因一张图：棒高=该位点突变数，点色=突变类型，底部是蛋白结构域',
    thumb: 'lollipop', status: 'ready',
    tool: 'lollipop', hint: 'MAF 文件',
    fields: [],
    need: 'MAF（须含 Hugo_Symbol / Start_Position / Variant_Classification / HGVSp_Short）',
    note: '横轴是氨基酸位置，不是基因组坐标；位置取自 HGVSp_Short。结构域按基因名查 UniProt。'
      + '热点只表示「本队列里反复出现」，跨队列热点请对照 COSMIC。',
  },

  /* ---------------- 共现与互斥 ---------------- */
  {
    id: 'tb-cooccur', cat: 'interaction', name: '共突变 / 互斥分析', en: 'Co-occurrence',
    desc: '基因两两做 Fisher 精确检验，上三角为 log2 优势比，星号标显著',
    thumb: 'cooccur', status: 'ready',
    fields: [{ name: 'topGenes', label: '纳入基因数', type: 'number', default: 12 }],
    need: 'MAF / 长表（样本数建议 ≥ 30）',
    note: '优势比 >1 表示同现、<1 表示互斥；p 为双侧 Fisher，未做多重校正，'
      + '星号只作筛选提示。样本 <30 时格子太稀疏，结论不稳。'
      + '若要做通路层面的互斥，需 MutComFocal / DISCOVER 这类带背景校正的方法（后端）。',
  },

  /* ---------------- 进阶（需后端） ---------------- */
  {
    id: 'tb-cnv', cat: 'advanced', name: '拷贝数变异（CNV）', en: 'Copy number',
    desc: '基因水平的扩增/缺失图谱，常与突变瀑布图上下拼在一起',
    thumb: 'heatmap', status: 'planned',
    need: 'SEG / copy-number 文件（ASCAT、CNVkit、GISTIC 输出）',
    why: 'MAF 里没有拷贝数；需要分段文件与参考倍性校正，还要处理多倍体与肿瘤纯度，'
      + '前端没有这些输入。',
    alt: '先用「基因突变瀑布图」看点突变格局；拷贝数谱等拿到 SEG 文件后在 GISTIC2 里跑。',
  },
  {
    id: 'tb-signature', cat: 'advanced', name: '突变特征分解', en: 'Mutational signatures',
    desc: '96 通道矩阵的 NMF 分解，对照 COSMIC SBS 特征解释突变来源',
    thumb: 'spectrum', status: 'planned',
    need: '参考基因组 + 三核苷酸上下文 + NMF（R 的 sigminer / MutationalPatterns）',
    why: '需要按 5\' 和 3\' 邻碱基统计 96 通道，再做 NMF 分解与 cosine 相似度匹配；'
      + '前端只有 6 类替换，信息量差一个数量级。',
    alt: '先用「突变频谱（6 类）」看整体偏好（如 C>T 偏高提示 UV/年龄相关），'
      + '正式分解用 sigminer 或 MutationalPatterns。',
  },
  {
    id: 'tb-clone', cat: 'advanced', name: '克隆演化', en: 'Clonal evolution',
    desc: '用 VAF 与肿瘤纯度推断克隆结构、画鱼形图或进化树',
    thumb: 'model', status: 'planned',
    need: 'VAF + 拷贝数 + 肿瘤纯度（PyClone-VI / PhyloWGS / SciClone）',
    why: 'VAF 要按局部拷贝数校正才能转成癌症细胞分数（CCF）；缺拷贝数与纯度时，'
      + '任何「克隆比例」都是错的。',
    alt: '先用「TMB」与「共突变」看负荷和基因间关系；克隆结构待 WES + 拷贝数齐备后做。',
  },
  {
    id: 'tb-fusion', cat: 'advanced', name: '融合基因', en: 'Gene fusions',
    desc: 'RNA-seq 检出的融合事件，按 5\'/3\' 基因对汇总',
    thumb: 'network', status: 'planned',
    need: 'STAR-Fusion / Arriba 的 fusion 输出（不是 MAF）',
    why: '融合来自 RNA-seq 重排比对，和点突变是两条数据链；前端没有融合表输入口。',
    alt: '融合结果通常是表格，可直接放进论文附表；需要汇总图时在 R（Arriba 可视化）里出。',
  },
  {
    id: 'tb-neoantigen', cat: 'advanced', name: '新抗原预测', en: 'Neoantigen',
    desc: '突变肽与 HLA 亲和力预测，筛候选新抗原',
    thumb: 'model', status: 'planned',
    need: 'HLA 分型 + NetMHCpan / MHCflurry + 表达量',
    why: '要 HLA  typing 与亲和力预测模型，计算量与依赖都在后端；预测结果还要实验验证。',
    alt: '先看「TMB」与「突变频谱」：高 TMB + 吸烟特征常提示新抗原负荷高，可作筛选依据。',
  },
  {
    id: 'tb-pathway', cat: 'advanced', name: '通路富集', en: 'Pathway enrichment',
    desc: '把突变基因映射到通路，看哪条通路被反复打击',
    thumb: 'genefreq', status: 'planned',
    need: '通路注释库（KEGG / Reactome / GO）+ 背景基因集',
    why: '富集要处理基因长度偏倚与背景集选择，属于统计推断而非绘图；'
      + '放在前端容易给出没有校正的结果。',
    alt: '先用「驱动基因频率」列出高频基因，再到「组学与富集」页做 GO/KEGG。',
  },
];
