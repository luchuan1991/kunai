/* 组学分析 · 目录（蛋白组 / 代谢组 / 基因组 / 机器学习）
 *
 * 四块共用「特征 × 样本矩阵」这一种输入，所以放在同一个页面里，
 * 靠 `omics` 字段区分阈值含义（log2 强度差 / Δβ）与可用图。
 *
 * ready  = 前端真能算：差异检验、火山、热图、PCA、PLS-DA、代谢通路富集、PPI 绘图、KSEA。
 * planned= 需要外部库或专门算法：GO、OPLS-DA、染色体密度、模型评估。
 */
'use strict';

const OM_CATS = [
  {
    id: 'prot', cn: '蛋白组', en: 'Proteomics', ico: 'spectra',
    desc: '差异蛋白、丰度结构、样本 QC 与互作网络。',
  },
  {
    id: 'meta', cn: '代谢组', en: 'Metabolomics', ico: 'scatter',
    desc: '火山、PLS-DA、Z-score 与代谢通路富集。',
  },
  {
    id: 'genome', cn: '基因组', en: 'Genomics', ico: 'kg',
    desc: '甲基化差异（DMP）与热图，以及染色体结构图（idiogram）。',
  },
  {
    id: 'ml', cn: '机器学习', en: 'Machine learning', ico: 'wizard',
    desc: '内嵌机器学习工具：三法筛选、多模型训练、ROC/校准/DCA、SHAP。',
  },
];

const OM_ITEMS = [
  /* ---------------- 蛋白组 ---------------- */
  {
    id: 'prot-volcano', cat: 'prot', omics: 'prot', name: '差异蛋白火山图', en: 'Protein volcano',
    desc: 'Welch t + BH，横轴为 log2 强度差，阈值线标出显著上下调',
    thumb: 'volcano', status: 'ready',
    tool: 'volcano', hint: '差异结果表',
    fields: [
      { name: 'ref', label: '参照组', type: 'level', default: '' },
      { name: 'alt', label: '比较组', type: 'level', default: '' },
      { name: 'delta', label: '差值阈值（log2）', type: 'number', default: 1 },
      { name: 'q', label: 'padj 阈值', type: 'number', default: 0.05 },
    ],
    need: '蛋白强度矩阵（建议 log2）+ 分组',
    note: '强度通常已做 log2 与归一化；若原始强度未取对数，差值阈值 1 的含义会变。'
      + '缺失值在解析时按 0 处理，缺得多的蛋白要先过滤（本页不做缺失填补）。',
  },
  {
    id: 'prot-heat', cat: 'prot', omics: 'prot', name: '蛋白丰度热图', en: 'Protein heatmap',
    desc: '显著差异蛋白的行 z 分数，样本按相关距离聚类',
    thumb: 'heatmap', status: 'ready',
    fields: [
      { name: 'ref', label: '参照组', type: 'level', default: '' },
      { name: 'alt', label: '比较组', type: 'level', default: '' },
      { name: 'top', label: '展示蛋白数', type: 'number', default: 24 },
    ],
    need: '蛋白强度矩阵 + 分组',
    note: '颜色是每个蛋白跨样本的 z 分数，只能看相对高低。'
      + '聚类用于排序，不作为分型证据；分组色条与聚类块不一致时先查批次。',
  },
  {
    id: 'prot-pca', cat: 'prot', omics: 'prot', name: '样本 PCA / QC', en: 'PCA',
    desc: '全体蛋白的相关矩阵降维，看样本是否按分组聚开、有无离群',
    thumb: 'scatter', status: 'ready',
    fields: [],
    need: '蛋白强度矩阵 + 分组',
    note: 'PCA 用的是样本间 Pearson 相关矩阵的特征分解（与 R 的 prcomp 等价）。'
      + '前两轴解释率低（<30%）时不要过度解读分离。',
  },
  {
    id: 'prot-go', cat: 'prot', omics: 'prot', name: 'GO 富集', en: 'GO enrichment',
    desc: 'UniProt 基因集映射到 GO 术语，BP/CC/MF 分开做超几何检验',
    thumb: 'bubble', status: 'ready',
    tool: 'go', hint: '基因 ID 表',
    fields: [],
    need: 'UniProt accession 列表（可带 log2FC）',
    note: '背景为该物种全部 GO 注释基因；术语名来自 go-basic.obo。',
  },
  {
    id: 'prot-ppi', cat: 'prot', omics: 'prot', name: '蛋白互作网络', en: 'PPI network',
    desc: '输入蛋白 ID 调 STRING 取互作，按连接度排布并着色',
    thumb: 'network', status: 'ready',
    tool: 'ppi', hint: '蛋白 ID 表',
    fields: [],
    need: 'UniProt ID 或基因名列表（可选 log2FC 列）',
    note: '边来自 STRING v12 在线接口（需联网，结果会缓存），阈值默认 400。'
      + '节点大小按连接度、颜色按 log2FC。连接度只说明"在库里被研究得多"，'
      + '不等于在你的疾病里更重要，枢纽蛋白要结合差异显著性再解读。',
  },
  {
    id: 'prot-go', cat: 'prot', omics: 'prot', name: 'GO 富集', en: 'GO enrichment',
    desc: '差异蛋白映射到 GO 三个本体',
    thumb: 'barh', status: 'planned',
    need: '完整 GO 注释（clusterProfiler / org.Hs.eg.db）',
    why: 'GO 注释库数万条、版本更新频繁，塞进前端既大又易过期；平台统一走「组学与富集」页的后端。',
    alt: '先用「差异蛋白火山图」拿到蛋白列表，再到「组学与富集」页做 GO/KEGG。',
  },
  {
    id: 'prot-ksea', cat: 'prot', omics: 'prot', name: 'KSEA 激酶富集', en: 'KSEA',
    desc: '用激酶-底物关系推断上游激酶活性',
    thumb: 'barh', status: 'ready',
    tool: 'ksea', hint: '磷酸化位点表',
    fields: [],
    need: '磷酸化位点表（Protein / Gene / Peptide / 位点 / p / FC）+ PhosphoSitePlus 底物库',
    note: '底物库是 PhosphoSitePlus + NetworKIN 的 2016 快照（395 个激酶 / 约 4 万个位点）。'
      + 'KSEA 反映的是"底物被磷酸化的程度"，不等于激酶蛋白量或直接活性；'
      + '底物数 m < 5 的激酶 z 值不稳，只看趋势。',
  },

  /* ---------------- 代谢组 ---------------- */
  {
    id: 'meta-volcano', cat: 'meta', omics: 'meta', name: '代谢物火山图', en: 'Metabolite volcano',
    desc: '差异代谢物的 log2 倍数变化与 −log10(padj)',
    thumb: 'volcano', status: 'ready',
    tool: 'volcano', hint: '差异结果表',
    fields: [
      { name: 'ref', label: '参照组', type: 'level', default: '' },
      { name: 'alt', label: '比较组', type: 'level', default: '' },
      { name: 'delta', label: '差值阈值（log2）', type: 'number', default: 1 },
      { name: 'q', label: 'padj 阈值', type: 'number', default: 0.05 },
    ],
    need: '代谢物峰面积矩阵（建议 log 转换 + 归一化）+ 分组',
    note: '代谢组常见「峰面积」量纲差异极大，务必先做 log 与归一化（PQN/中位数）；'
      + '本页不做归一化，直接按输入数值算差值。',
  },
  {
    id: 'meta-zscore-dot', cat: 'meta', omics: 'meta', name: 'Z-score 点图', en: 'Z-score dot plot',
    desc: '每个代谢物一行、z 值横向展开，看两组相对含量的高低',
    thumb: 'scatter', status: 'ready',
    tool: 'zscore', hint: '矩阵 + 分组',
    fields: [],
    need: '代谢物矩阵 + 分组 + 比较组',
    note: '对照组取比较组文件第二列；不取对数时 z 容易被组内极小标准差放大，'
      + '工具里可切 log10 并设 Z 截断。',
  },
  {
    id: 'meta-plsda', cat: 'meta', omics: 'meta', name: '(O)PLS-DA', en: 'PLS-DA',
    desc: '有监督降维：两组或多组在 PLS 空间的分离情况',
    thumb: 'scatter', status: 'ready',
    tool: 'plsda', hint: '矩阵 + 分组',
    fields: [],
    need: '代谢物矩阵 + ≥2 个分组',
    note: '卡片右上角「可编辑」进精细版：真 OPLS（Trygg & Wold 正交信号校正）+ 留一 Q2 + 置换检验，'
      + '三张图可分别导出。这里的快速版只算 PLS-DA 两个成分。',
  },
  {
    id: 'meta-zscore', cat: 'meta', omics: 'meta', name: 'Z-score 热图', en: 'Z-score heatmap',
    desc: '变异最大的代谢物做行 z 分数，样本聚类后看模式',
    thumb: 'heatmap', status: 'ready',
    fields: [
      { name: 'top', label: '展示代谢物数', type: 'number', default: 24 },
    ],
    need: '代谢物矩阵',
    note: '按跨样本标准差取前 N 个（不是按差异显著性）。适合看整体模式，'
      + '不能替代统计检验——显著与否请看火山图。',
  },
  {
    id: 'meta-kegg', cat: 'meta', omics: 'meta', name: 'KEGG 富集', en: 'KEGG enrichment',
    desc: '差异代谢物映射到代谢通路，超几何检验 + BH',
    thumb: 'bubble', status: 'ready',
    tool: 'kegg', hint: '化合物 ID 表',
    fields: [
      { name: 'ref', label: '参照组', type: 'level', default: '' },
      { name: 'alt', label: '比较组', type: 'level', default: '' },
      { name: 'delta', label: '差值阈值', type: 'number', default: 1 },
      { name: 'q', label: 'padj 阈值', type: 'number', default: 0.05 },
    ],
    need: '代谢物矩阵 + 分组 + 代谢通路库',
    note: '用的是**内置 8 条代谢通路**（糖酵解、TCA、嘌呤、嘧啶、脂肪酸、氨基酸、胆汁酸、'
      + '花生四烯酸，真实代谢物名，条目有限）。适合看方向，正式分析请用 KEGG 全库或 MetaboAnalyst。',
  },
  {
    id: 'meta-opls', cat: 'meta', omics: 'meta', name: 'OPLS-DA', en: 'OPLS-DA',
    desc: '正交偏最小二乘，分离与分组相关的变异和正交噪声',
    thumb: 'scatter', status: 'planned',
    need: 'R（ropls / muma）+ 交叉验证确定正交成分数',
    why: 'OPLS 要先做 OSC 滤波再建 PLS，正交成分数靠交叉验证选，'
      + '前端实现容易给出过拟合的 R2Y/Q2。',
    alt: '先用本页 PLS-DA 看分离趋势；OPLS-DA 与置换检验在 R 里跑（ropls），结果可直接贴回画图。',
  },

  /* ---------------- 基因组 ---------------- */
  {
    id: 'genome-dmp', cat: 'genome', omics: 'genome', name: '甲基化差异分析', en: 'DMP',
    desc: 'CpG β 值的组间差值 + Welch t + BH，输出 DMP 表与火山图',
    thumb: 'volcano', status: 'ready',
    fields: [
      { sec: 'stat', name: 'ref', label: '参照组', type: 'level', default: '' },
      { sec: 'stat', name: 'alt', label: '比较组', type: 'level', default: '' },
      { sec: 'stat', name: 'delta', label: 'Δβ 阈值', type: 'number', default: 0.1 },
      { sec: 'stat', name: 'q', label: 'padj 阈值', type: 'number', default: 0.05 },

      /* 图形设置：与成图面板一一对应，默认值走惯例，改哪项动哪项 */
      { sec: 'text', name: 'font', label: '字体', type: 'select', default: 'Arial',
        options: [['Arial', 'Arial'], ["'Times New Roman'", 'Times New Roman'], ['Calibri', 'Calibri'],
          ['Verdana', 'Verdana'], ["'Microsoft YaHei'", '微软雅黑'], ['SimSun', '宋体'], ['KaiTi', '楷体']],
        hint: '英文期刊多用 Arial / Times New Roman；中文变量名需雅黑或宋体兜底。' },

      { sec: 'title', name: 'title', label: '图内标题', type: 'text', default: '',
        hint: '留空＝不在图里放标题（多数期刊要求标题写进图注）。' },
      { sec: 'title', name: 'titleSize', label: '标题字号', type: 'number', default: 12 },
      { sec: 'title', name: 'titleColor', label: '标题颜色', type: 'color', default: '#1c2230' },

      { sec: 'axes', name: 'xlab', label: 'X 轴名称', type: 'text', default: 'Delta Beta' },
      { sec: 'axes', name: 'ylab', label: 'Y 轴名称', type: 'text', default: '-log10(FDR)' },
      { sec: 'axes', name: 'axisSize', label: '轴标签字号', type: 'number', default: 10.5 },
      { sec: 'axes', name: 'tickSize', label: '刻度字号', type: 'number', default: 9.5 },
      { sec: 'axes', name: 'xtickAngle', label: 'X 刻度旋转（度）', type: 'number', default: 0 },
      { sec: 'axes', name: 'xmin', label: 'X 最小值（空＝自动）', type: 'number', default: null },
      { sec: 'axes', name: 'xmax', label: 'X 最大值（空＝自动）', type: 'number', default: null },
      { sec: 'axes', name: 'ymax', label: 'Y 最大值（空＝自动）', type: 'number', default: null },

      { sec: 'plot', name: 'pointSize', label: '点大小（0＝按点数自适应）', type: 'number', default: 0 },
      { sec: 'plot', name: 'gridY', label: 'Y 网格线', type: 'select', default: '1',
        options: [['1', '显示'], ['0', '隐藏']] },
      { sec: 'plot', name: 'gridX', label: 'X 网格线', type: 'select', default: '0',
        options: [['1', '显示'], ['0', '隐藏']] },
      { sec: 'plot', name: 'annotate', label: '每侧标注 CpG 数', type: 'number', default: 0,
        hint: '标 0 更贴近惯例；标 2–3 个可指出最显著位点，但点密时会压字。' },

      { sec: 'legend', name: 'legendLoc', label: '图例位置', type: 'select', default: 'right',
        options: [['right', '绘图区右侧（不挡点）'], ['upper right', '右上'], ['upper left', '左上'],
          ['lower right', '右下'], ['lower left', '左下']] },
      { sec: 'legend', name: 'legendSize', label: '图例字号', type: 'number', default: 9.5 },
      { sec: 'legend', name: 'legendFrame', label: '图例边框', type: 'select', default: '0',
        options: [['1', '显示'], ['0', '隐藏']] },

      { sec: 'colors', name: 'cUp', label: 'Up（高甲基化）', type: 'color', default: '#d43a1e' },
      { sec: 'colors', name: 'cDown', label: 'Down（低甲基化）', type: 'color', default: '#2f6fbf' },
      { sec: 'colors', name: 'cLightred', label: 'lightred', type: 'color', default: '#f2a679' },
      { sec: 'colors', name: 'cLightblue', label: 'lightblue', type: 'color', default: '#9dc3e6' },
      { sec: 'colors', name: 'cNs', label: 'Not（不显著）', type: 'color', default: '#bdbdbd' },

      { sec: 'size', name: 'width', label: '宽（px）', type: 'number', default: 680 },
      { sec: 'size', name: 'height', label: '高（px）', type: 'number', default: 520 },
      { sec: 'size', name: 'padT', label: '上边距（px）', type: 'number', default: 16 },
      { sec: 'size', name: 'padB', label: '下边距（px）', type: 'number', default: 16 },
      { sec: 'size', name: 'padL', label: '左边距（px）', type: 'number', default: 16 },
      { sec: 'size', name: 'padR', label: '右边距（px）', type: 'number', default: 20 },
    ],
    need: '甲基化 β 矩阵（行=CpG，列=样本，值 0–1）+ 分组',
    note: 'Δβ 阈值常用 0.1（10 个百分点）；β 值是比例，做 t 检验属于近似，'
      + '更严格的做法是 logistic 或 beta 回归（后端）。M 值转换后再检验也可作为敏感性分析。',
  },
  {
    id: 'genome-dmpheat', cat: 'genome', omics: 'genome', name: '差异甲基化热图', en: 'DMP heatmap',
    desc: 'Top DMP 的 β 值行 z 分数，样本聚类看甲基化模式',
    thumb: 'heatmap', status: 'ready',
    fields: [
      { name: 'ref', label: '参照组', type: 'level', default: '' },
      { name: 'alt', label: '比较组', type: 'level', default: '' },
      { name: 'top', label: '展示 CpG 数', type: 'number', default: 24 },
    ],
    need: '甲基化 β 矩阵 + 分组',
    note: 'β 值本身在 0–1，z 分数后颜色只表示相对高低；高/低甲基化方向请看火山图或结果表。',
  },
  {
    id: 'genome-idiogram', cat: 'genome', omics: 'genome', name: '染色体结构图', en: 'Chromosome idiogram',
    desc: '核型条带 + 基因密度色段 + 基因/miRNA/QTL 标签，一屏看完整条基因组',
    thumb: 'idiogram', status: 'ready',
    tool: 'chromidiogram', hint: '核型 + 热图 + 标签',
    fields: [],
    need: '数据一 核型 5 列（Chr/Start/End/CE_start/CE_end）；数据二 热图 4 列（Chr/Start/End/Value，可选）；'
      + '数据三 标签 6 列（Type/Shape/Chr/Start/End/Color，可选）',
    note: '条带高度按染色体长度线性缩放，着丝粒处收窄成缢痕。热图色标按 Value 的全局最小—最大值'
      + '分档，换一批数据后同一颜色不代表同一数值——跨图比较必须统一色标范围。'
      + '标签位置取区间中点并做最小间距避让，精确位置以数据表为准。',
  },
  {
    id: 'genome-circos', cat: 'genome', omics: 'genome', name: '染色体密度图', en: 'Circos density',
    desc: '把 DMP 按染色体位置画成环形密度轨道',
    thumb: 'circle', status: 'planned',
    need: 'CpG 染色体坐标（chr:pos）+ 染色体长度表',
    why: '需要基因组坐标与染色体长度，且环图轨道多、可读性差；'
      + '本页的 β 矩阵只有 CpG 名字，没有位置信息。',
    alt: '先在「甲基化差异分析」拿到 DMP 表；只要看「按染色体的位置与密度」用「染色体结构图」即可，'
      + '要环形轨道再在 R（circlize）里画。',
  },

  /* ---------------- 机器学习 ---------------- */
  {
    id: 'ml-flow', cat: 'ml', name: '机器学习工具', en: 'ML tool',
    desc: '直接内嵌机器学习工具：选数据 → 三法筛选 → 训练 → 结果与进阶分析',
    thumb: 'pipeline', status: 'ready', noData: true,
    fields: [],
    need: '无需额外数据（工具内选表）',
    note: '嵌入的是平台真实执行的机器学习页，训练、交叉验证与校准都算在同一处；'
      + '不会再出现第二套对不上的 AUC。',
  },
  {
    id: 'ml-wgcna', cat: 'ml', name: 'WGCNA 共表达网络', en: 'WGCNA',
    desc: '软阈值 → 共表达模块 → 模块-性状关联 → 核心基因，四步全出图',
    thumb: 'heatmap', status: 'ready',
    tool: 'wgcna', hint: '表达矩阵 + 表型',
    fields: [],
    need: '基因×样本表达矩阵（已标准化，无空值）+ 样本×表型表（可选）',
    note: '不要用差异基因做——差异基因天然共表达，会聚成单个巨型模块、软阈值失效。'
      + '样本 < 15 时模块边界不稳，模块-性状相关 |r| 到 0.9 也可能换批就变。',
  },
  {
    id: 'ml-eval', cat: 'ml', name: '模型评估（ROC / 校准）', en: 'Model evaluation',
    desc: '对已训练模型的预测概率出 ROC、校准与 DCA',
    thumb: 'curve', status: 'planned',
    need: '预测概率表 + 真实标签（或直接用「机器学习」页）',
    why: '评估必须作用在独立验证集上，且要与训练时的划分一致；'
      + '零散上传一张预测表很容易算出乐观的 AUC。',
    alt: '直接走「机器学习」（#/ml）或「研究方案」页，那里有完整划分、交叉验证与校准曲线。',
  },
];
