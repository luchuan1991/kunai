"""科研能力清单：把常见 R 教程里那套「分析 + 出图」条目逐条对齐到本平台。

为什么要有这份清单
------------------
医生拿着别人的教程来找功能，问的往往是"你有没有 Boruta / 一致性聚类 / 药靶共定位"，
而不是"你有没有 penalized_regression 这个函数"。如果图库里搜不到，他会以为平台没有，
或者更糟——点进一个空壳。

这份清单的作用是把**能力**（而不是命令）作为检索单位，并且每条都给出三态结论：

* ``ready``   —— 有图库模板，点进去填字段就能出图（``chart`` 指向模板 id）；
* ``data``    —— 命令已实现，但对数据形态有要求（GWAS 汇总、表达矩阵、概率列），
                页面上给"去运行"按钮直达参数表单，并写清需要什么；
* ``planned`` —— 尚未实现，写明缺什么依赖、当前能用什么替代。**不做假入口**。

条目来源是一套公开的 R 教程目录（78 条，含建模、评价、机器学习、图形、孟德尔与药靶、
组学）。命名沿用其习惯叫法，方便对照；描述与状态按本平台实际情况重写。
"""
from __future__ import annotations

GROUPS = [
    {"id": "stat", "cn": "统计与建模", "desc": "基线、差异、回归、变量筛选、中介与亚组"},
    {"id": "eval", "cn": "预测与评价", "desc": "ROC、校准、DCA、NRI、时间依赖评价、列线图"},
    {"id": "ml", "cn": "机器学习", "desc": "单模型、多模型对比、重要性、聚类与降维"},
    {"id": "plot", "cn": "图形表达", "desc": "分布、相关、热图、流向与排名"},
    {"id": "mr", "cn": "孟德尔与药靶", "desc": "MR、多变量 MR、药靶与共定位"},
    {"id": "omics", "cn": "组学与富集", "desc": "差异、富集、免疫浸润、聚类热图"},
    {"id": "other", "cn": "其他", "desc": "文献计量等"},
]


def A(aid: str, name: str, group: str, desc: str, status: str,
      chart: str = "", entry: str = "", note: str = "") -> dict:
    """一条能力。``status=ready`` 必须给 chart；``data`` 必须给 entry。"""
    return {"id": aid, "name": name, "group": group, "desc": desc,
            "status": status, "chart": chart, "entry": entry, "note": note}


ABILITIES: list[dict] = [
    # ---------------- 统计与建模 ----------------
    A("sample_size", "临床模型样本量估算", "stat",
      "按预期 AUC / 事件率 / 自变量个数估算所需样本量。", "data",
      entry="kunai_std.stats.samplesize:sample_size",
      note="命令已实现，产物是表不是图；给出参数与公式依据，可直接写进 Methods。"),
    A("table1", "基线分析", "stat", "生成三线表格式的基线数据，含正态性检验。", "ready",
      chart="table1"),
    A("diff", "差异性分析", "stat", "批量比较组间差异，自动挑检验并做 FDR 校正。", "ready",
      chart="diff"),
    A("uni_multi", "单/多因素回归", "stat", "先单因素筛选再进多因素，输出 OR/HR 与森林图。", "ready",
      chart="reg_multi"),
    A("lasso", "LASSO 回归", "stat", "L1 惩罚压缩变量，出交叉验证曲线与系数路径。", "ready",
      chart="lasso"),
    A("best_subset", "最优子集回归", "stat", "比较不同变量组合，选 AIC/BIC 最优模型。", "data",
      entry="kunai_std.stats.variable_selection:variable_selection",
      note="实现为「变量筛选四步法」（单因素 + VIF + 逐步 AIC + LASSO），逐步 AIC 部分即最优子集思路；没有穷举全部子集。"),
    A("heterogeneity", "异质性检验", "stat", "Q 检验与 I²，判断多研究/多组结果能否合并。", "data",
      entry="kunai_std.stats.meta:meta_analysis",
      note="在 Meta 分析里给 I²、Q 与 τ²；不是独立命令。"),
    A("wqs", "加权分位数和回归（WQS）", "stat", "多暴露混合效应的加权分位数和回归。", "planned",
      note="未实现。当前可用「分位数分组 + 多因素回归」近似，或先做 PCA 降维。"),
    A("weighted_reg", "加权回归", "stat", "考虑抽样权重/分层/PSU 的回归。", "data",
      entry="kunai_std.stats.survey:survey_regression",
      note="支持复杂抽样设计（权重 + 分层 + PSU），NHANES 类数据用它。"),
    A("mediation", "中介分析", "stat", "暴露 → 中介 → 结局的间接效应与中介比例。", "ready",
      chart="mediation"),
    A("subgroup", "亚组分析", "stat", "按亚组分层给效应量与交互 P，森林图呈现。", "ready",
      chart="forest_group"),
    A("linear", "线性回归", "stat", "连续结局的多因素线性回归（β、95%CI、VIF）。", "data",
      entry="kunai_std.stats.linear:ols",
      note="命令已实现，产物以表为主；需要图时用「森林图」模板画系数。"),
    A("group_table", "分组比较汇总表", "stat", "一次给出所有变量的组间比较结果表。", "ready",
      chart="diff"),
    A("rcs", "单变量限制性立方样条", "stat", "看暴露与结局的非线性关系（默认 3 节点）。", "ready",
      chart="rcs"),

    # ---------------- 预测与评价 ----------------
    A("roc", "区分度分析（ROC）", "eval", "AUC、最佳切点、敏感度与特异度。", "ready",
      chart="roc"),
    A("calibration", "校准度分析", "eval", "预测概率与实际发生率的吻合程度。", "ready",
      chart="calibration"),
    A("dca", "决策曲线分析（DCA）", "eval", "净获益随阈值变化，判断模型值不值得用。", "ready",
      chart="dca"),
    A("nri", "多模型 NRI / IDI 比较", "eval", "新旧模型的重分类改善与判别改善。", "ready",
      chart="nri"),
    A("pred_interval", "预测区间曲线图", "eval", "个体预测值的区间估计随协变量变化。", "planned",
      note="未实现。可用「校准曲线」或分位数回归近似；预测区间本身需 bootstrap 逐点估计。"),
    A("var_sensitivity", "变量敏感性", "eval", "逐变量扰动看模型输出的稳定程度。", "planned",
      note="未实现。当前可用「变量重要性」看贡献，用 ml.compare 换模型看稳定性。"),
    A("cutoff", "不同截断值灵敏度与特异度", "eval", "阈值扫描表 + ROC，选决策点用。", "data",
      entry="kunai_std.stats.diagnostic:diagnostic_test",
      note="给阈值表、约登指数与 ROC；比单纯 ROC 多一张决策点参考。"),
    A("time_roc", "时间依赖 ROC", "eval", "生存结局下按时间点计算的 AUC 与 ROC。", "data",
      entry="kunai_std.stats.survpred:survival_prediction",
      note="命令已实现（C-index / 时间 AUC / 生存校准），图以表与曲线为主；目前没有独立模板。"),
    A("nomogram", "诺模图（列线图）", "eval", "把回归模型变成纸质打分卡，床旁可用。", "ready",
      chart="nomogram"),
    A("bio_nomogram", "生信诺模图（regplot）", "eval", "多基因评分 + 临床变量的列线图。", "planned",
      note="未实现 regplot 风格。可用「诺模图」模板替代，把风险评分当作一个预测因子即可。"),
    A("km", "K-M 曲线", "eval", "生存曲线 + 风险人数表 + Log-rank。", "ready",
      chart="km"),
    A("forest", "森林图", "eval", "效应量与置信区间并列展示。", "ready",
      chart="forest"),

    # ---------------- 机器学习 ----------------
    A("boruta", "Boruta 特征筛选", "ml", "用随机森林影子特征做全相关特征选择。", "planned",
      note="需 boruta_py（当前环境未装）。替代：ml.features 的单变量 + 相关剪枝 + Lasso 三步筛选，"
           "或直接用「变量重要性」看置换贡献。"),
    A("lollipop", "棒棒糖图", "ml", "排名类数据的轻量表达。", "ready", chart="lollipop"),
    A("decision_tree", "决策树", "ml", "树模型训练与指标评价。", "data",
      entry="kunai_std.ml.train:train_classifier",
      note="能训练并出 ROC/指标，但不出树结构图（需要 graphviz 渲染）。"),
    A("xgboost", "XGBoost", "ml", "梯度提升树。", "data",
      entry="kunai_std.ml.train:train_classifier",
      note="当前解释器未装 xgboost；可先用 gbdt（sklearn 梯度提升）或 rf。"),
    A("svm", "SVM 支持向量机", "ml", "RBF 核支持向量机。", "data",
      entry="kunai_std.ml.train:train_classifier",
      note="ml.train 选 model=svm 即可，内部已做标准化。"),
    A("knn", "KNN K 近邻", "ml", "K 近邻分类。", "data",
      entry="kunai_std.ml.train:train_classifier",
      note="ml.train 选 model=knn；仅建议作对照，可解释性差。"),
    A("lightgbm", "LightGBM", "ml", "叶子生长式梯度提升。", "data",
      entry="kunai_std.ml.train:train_classifier",
      note="当前解释器未装 lightgbm；可先用 gbdt / rf。"),
    A("multi_roc", "多模型对比 ROC", "ml", "同一测试集上叠加多条 ROC。", "ready",
      chart="compare_models"),
    A("multi_dca", "多模型对比 DCA", "ml", "多个模型的决策曲线同图比较。", "planned",
      note="未实现。compare 只给 PRF/AUC 与 ROC 叠加；DCA 目前一次只画一个模型（「决策曲线」模板）。"),
    A("multi_cal", "多模型对比校准", "ml", "多个模型的校准曲线同图比较。", "planned",
      note="未实现。可对每个模型分别跑「校准曲线」，再人工拼图（或用「多面板拼图」）。"),
    A("multi_auc", "多模型对比 AUC", "ml", "多模型 AUC 与指标表对比。", "ready",
      chart="compare_models"),
    A("rf", "随机森林", "ml", "随机森林分类。", "data",
      entry="kunai_std.ml.train:train_classifier",
      note="ml.train 选 model=rf；特征重要性由「变量重要性」单独出图。"),
    A("ml_combo", "101 种机器学习算法组合", "ml", "穷举模型与特征组合，筛最优方案。", "planned",
      note="未实现。相近能力：ml.grid 的模型 × 超参网格搜索（当前最多 60 组），"
           "或用「多模型性能对比」先粗筛 3–5 个模型。"),
    A("consensus_cluster", "一致性聚类", "ml", "多次重抽样评估聚类稳定性。", "planned",
      note="未实现（ConsensusClusterPlus 风格）。相近：stats.cluster 的 K-means/层次聚类 + 轮廓系数 + k 选择图。"),
    A("nmf", "NMF 非负矩阵分解", "ml", "非负矩阵分解做特征提取。", "planned",
      note="未实现。相近：PCA 降维（stats.pca）；NMF 需要非负约束，sklearn 有实现但未接命令。"),
    A("leave_one_out", "LeaveOneOut", "ml", "留一法交叉验证。", "planned",
      note="未实现。相近：ml.grid 的 K 折交叉验证（cv 参数），留一法在 n 较大时计算代价高、方差大。"),

    # ---------------- 图形表达 ----------------
    A("scatter", "散点图", "plot", "两连续变量的关系，可加拟合线与置信带。", "ready",
      chart="scatter"),
    A("time_evolution", "时间演变图", "plot", "多指标随时间的趋势。", "ready",
      chart="line_multi"),
    A("alluvial", "冲积图", "plot", "多阶段流向关系（患者筛选、状态转换）。", "ready",
      chart="sankey", note="用桑基图实现同一表达：流量宽度正比于数量。"),
    A("cluster_heatmap", "聚类热图", "plot", "行列层次聚类 + 树。", "ready",
      chart="heatmap"),
    A("silhouette", "轮廓图", "plot", "聚类轮廓系数与 k 选择。", "ready",
      chart="cluster"),
    A("cluster_bar", "簇数条形图", "plot", "各簇样本量的分布。", "ready",
      chart="bar"),
    A("stacked_bar", "堆积条形图", "plot", "构成比或绝对计数堆叠。", "ready",
      chart="bar_stacked"),
    A("factoextra", "聚类结果可视化", "plot", "factoextra 风格的聚类散点与热图。", "ready",
      chart="cluster", note="输出 k 选择图、树状图、聚类散点与聚类热图四张。"),
    A("complex_heatmap", "复杂热图", "plot", "带注释条与分组信息的热图。", "ready",
      chart="heatmap", note="当前版本支持行 z-score 与行列聚类；注释条需在模板外扩展。"),
    A("stacked_col", "堆积柱状图", "plot", "分组构成比柱状图。", "ready",
      chart="bar_stacked"),
    A("circular_heatmap", "环形热图", "plot", "极坐标下展示热图。", "planned",
      note="未实现（需极坐标热图布局）。相近：普通聚类热图，或「雷达图」看多维轮廓。"),
    A("corr_heatmap", "相关性热图", "plot", "变量两两相关矩阵。", "ready",
      chart="corr"),
    A("density", "样本密度曲线", "plot", "连续变量的分布密度。", "ready",
      chart="density"),
    A("boxplot", "箱线图", "plot", "中位数、四分位与离群点。", "ready",
      chart="box"),
    A("spearman", "斯皮尔曼相关系数", "plot", "秩相关及其显著性。", "ready",
      chart="corr", note="在相关热图的 method 里选 spearman；也支持 Kendall。"),

    # ---------------- 孟德尔与药靶 ----------------
    A("mr", "MR 分析", "mr", "两样本孟德尔随机化：IVW / MR-Egger / 加权中位数。", "data",
      entry="kunai_std.causal.mr:mr_report",
      note="需 GWAS 汇总数据（SNP、beta、se、等位基因）。一次运行同时出散点、森林与漏斗图。"),
    A("snp_result", "单个 SNP 结果", "mr", "单个工具变量的 Wald 比估计。", "planned",
      note="未单独成图。MR 报告的表里已含每个 SNP 的 Wald 比与 SE。"),
    A("snp_forest", "SNP 森林图", "mr", "逐 SNP 的效应量森林图。", "planned",
      note="MR 报告的森林图按方法汇总，不是逐 SNP。需要逐 SNP 时可先用「森林图」模板整理表。"),
    A("mr_forest", "孟德尔森林图", "mr", "各 MR 方法的效应量并列。", "data",
      entry="kunai_std.causal.mr:mr_report",
      note="MR 报告自带森林图（IVW / Egger / 加权中位数并列）。"),
    A("mr_mediation", "孟德尔中介分析", "mr", "两步 MR 估计中介比例。", "planned",
      note="未实现。可用两次独立 MR + 手算比例（需 delta 法给 CI）；普通中介分析见「中介分析」模板。"),
    A("mv_mr", "多变量 MR 分析", "mr", "多个相关暴露互相校正的 MVMR。", "data",
      entry="kunai_std.causal.mr:multivariable_ivw",
      note="已实现多变量 IVW；数据需按暴露分组的 SNP 汇总表。"),
    A("mv_heterogeneity", "多变量敏感性及异质性", "mr", "MVMR 的 Cochran Q 与留一法。", "planned",
      note="未实现独立输出。当前可看单变量 MR 的 Q 与留一法结果作为参照。"),
    A("mv_pleiotropy", "多变量水平多效性", "mr", "MVMR-Egger 的定向多效性检验。", "planned",
      note="未实现 MVMR-Egger。单变量可用 mr_egger（截距即定向多效性）。"),
    A("mv_lasso_mr", "多变量 LASSO 后 MR", "mr", "先 LASSO 选 SNP 再做 MVMR。", "planned",
      note="未实现该组合流程。可拆成两步：LASSO（stats.penalized）+ 多变量 IVW。"),
    A("drug_mr", "药靶 MR 分析", "mr", "以药物靶点为暴露的 MR。", "planned",
      note="未实现专用流程。可用 mr_report + 药靶基因对应的 cis-SNP 自行组织数据。"),
    A("drug_pleiotropy", "药靶水平多效性", "mr", "药靶 MR 的多效性检验。", "planned",
      note="未实现。单变量 MR-Egger 截距可作为近似。"),
    A("drug_heterogeneity", "药靶异质性", "mr", "药靶 MR 的异质性检验。", "planned",
      note="未实现专用输出。MR 报告里有 Cochran Q。"),
    A("drug_coloc", "药靶共定位", "mr", "共定位分析（coloc）判断两性状共享因果变异。", "planned",
      note="未实现（需 coloc 的贝叶斯因子计算）。这是与 MR 互补的证据，缺它不宜单独下因果结论。"),
    A("tt_tv", "Tt/Tv 分析图", "mr", "转换/颠换比，评估测序突变特征。", "planned",
      note="未实现（需 VCF/MAF 变异数据解析）。"),
    A("cooccur", "共现互斥关系图", "mr", "基因突变共现与互斥网络。", "planned",
      note="未实现。相近：用「网络图」模板手工给共现边表。"),
    A("vaf", "VAF 图", "mr", "变异等位基因频率分布。", "planned",
      note="未实现（需 MAF/VCF 的 allele frequency 字段）。"),
    A("oncoplot", "突变图谱（Oncoplot）", "mr", "基因 × 样本突变矩阵。", "data",
      note="图库有占位模板但未接入（需 MAF 解析）。当前可先用「瀑布图」看突变频率排名。"),

    # ---------------- 组学与富集 ----------------
    A("enrich", "GO / KEGG 可视化", "omics", "富集条形图与气泡图（离线内置基因集）。", "ready",
      chart="enrich"),
    A("immune", "免疫浸润", "omics", "免疫细胞浸润打分（秩富集法）。", "data",
      entry="kunai_std.omics:ssgsea_lite",
      note="ssGSEA 打分为主，不是 CIBERSORT 反卷积；结果以表为主，可用热图/箱线图呈现。"),
    A("volcano", "差异表达火山图", "omics", "logFC × -log10(P)，标注 Top 基因。", "ready",
      chart="volcano"),

    # ---------------- 其他 ----------------
    A("bibliometrics", "文献计量", "other", "发文量、机构、关键词共现与引文网络。", "planned",
      note="未实现。站内「文献助手 / 综述助手」可做检索与筛选，但没有计量学图谱；"
           "需要 WoS/Scopus 导出记录才能做。"),
]


def catalog() -> dict:
    counts = {g["id"]: 0 for g in GROUPS}
    by_status = {"ready": 0, "data": 0, "planned": 0}
    for a in ABILITIES:
        counts[a["group"]] = counts.get(a["group"], 0) + 1
        by_status[a["status"]] = by_status.get(a["status"], 0) + 1
    return {
        "groups": [{**g, "count": counts.get(g["id"], 0)} for g in GROUPS],
        "abilities": ABILITIES,
        "n_total": len(ABILITIES),
        "by_status": by_status,
    }
