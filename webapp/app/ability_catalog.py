"""科研能力清单：把常见 R 教程里那套「分析 + 出图」条目逐条对齐到本平台。

为什么要有这份清单
------------------
医生拿着别人的教程来找功能，问的往往是"你有没有 Boruta / 一致性聚类 / 药靶共定位"，
而不是"你有没有 penalized_regression 这个函数"。如果图库里搜不到，他会以为平台没有，
或者更糟——点进一个空壳。

这份清单的作用是把**能力**（而不是命令）作为检索单位，并且每条都给出三态结论：

* ``ready``   —— 图库模板或可运行的分析页面；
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
      chart: str = "", entry: str = "", note: str = "", route: str = "", model: str = "") -> dict:
    """一条能力。``status=ready`` 必须给 chart 或 route；``data`` 必须给 entry。"""
    return {"id": aid, "name": name, "group": group, "desc": desc,
            "status": status, "chart": chart, "entry": entry, "note": note, "route": route, "model": model}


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
    A("wqs", "加权分位数和回归（WQS）", "stat", "多暴露混合效应的加权分位数和回归。", "ready",
      route="figures/abilities?analysis=wqs", note="连续结局 y 和数值暴露列。正向约束，训练集重抽样后在验证集估计效应。"),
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
    A("pred_interval", "预测区间曲线图", "eval", "个体预测值的区间估计随协变量变化。", "ready",
      route="figures/abilities?analysis=pred_interval", note="连续结局 y 和一个连续自变量，估计新观测的 95% 预测区间。"),
    A("var_sensitivity", "变量敏感性", "eval", "逐变量扰动看模型输出的稳定程度。", "ready",
      route="figures/abilities?analysis=var_sensitivity", note="二分类结局 y（0/1），其余各列为数值特征。"),
    A("cutoff", "不同截断值灵敏度与特异度", "eval", "阈值扫描表 + ROC，选决策点用。", "data",
      entry="kunai_std.stats.diagnostic:diagnostic_test",
      note="给阈值表、约登指数与 ROC；比单纯 ROC 多一张决策点参考。"),
    A("time_roc", "时间依赖 ROC", "eval", "生存结局下按时间点计算的 AUC 与 ROC。", "data",
      entry="kunai_std.stats.survpred:survival_prediction",
      note="命令已实现（C-index / 时间 AUC / 生存校准），图以表与曲线为主；目前没有独立模板。"),
    A("nomogram", "诺模图（列线图）", "eval", "把回归模型变成纸质打分卡，床旁可用。", "ready",
      chart="nomogram"),
    A("bio_nomogram", "生信列线图（Logistic）", "eval", "多基因评分 + 临床变量的列线图。", "ready",
      route="figures/abilities?analysis=bio_nomogram", note="二分类结局 y（0/1），其余为基因表达量和临床数值。示例基因值为模拟数据。"),
    A("km", "K-M 曲线", "eval", "生存曲线 + 风险人数表 + Log-rank。", "ready",
      chart="km"),
    A("forest", "森林图", "eval", "效应量与置信区间并列展示。", "ready",
      chart="forest"),

    # ---------------- 机器学习 ----------------
    A("boruta", "Boruta 特征筛选", "ml", "用随机森林影子特征做全相关特征选择。", "ready",
      route="figures/abilities?analysis=boruta", note="二分类结局 y（0/1）和候选特征，每行一个样本。"),
    A("lollipop", "棒棒糖图", "ml", "排名类数据的轻量表达。", "ready", chart="lollipop"),
    A("decision_tree", "决策树", "ml", "树模型训练与指标评价。", "ready",
      chart="decision_tree"),
    A("xgboost", "XGBoost", "ml", "梯度提升树。", "data",
      entry="kunai_std.ml.train:train_classifier", model="xgb"),
    A("svm", "SVM 支持向量机", "ml", "RBF 核支持向量机。", "data",
      entry="kunai_std.ml.train:train_classifier", model="svm"),
    A("knn", "KNN K 近邻", "ml", "K 近邻分类。", "data",
      entry="kunai_std.ml.train:train_classifier", model="knn"),
    A("lightgbm", "LightGBM", "ml", "叶子生长式梯度提升。", "data",
      entry="kunai_std.ml.train:train_classifier", model="lgbm"),
    A("multi_roc", "多模型对比 ROC", "ml", "同一测试集上叠加多条 ROC。", "ready",
      chart="compare_models"),
    A("multi_dca", "多模型对比 DCA", "ml", "多个模型的决策曲线同图比较。", "ready",
      chart="dca_custom"),
    A("multi_cal", "多模型对比校准", "ml", "多个模型的校准曲线同图比较。", "ready",
      route="figures/abilities?analysis=multi_cal", note="实际结局 y（0/1）和各模型的预测概率，每个模型一列。"),
    A("multi_auc", "多模型对比 AUC", "ml", "多模型 AUC 与指标表对比。", "ready",
      chart="compare_models"),
    A("rf", "随机森林", "ml", "随机森林分类。", "data",
      entry="kunai_std.ml.train:train_classifier", model="rf"),
    A("ml_combo", "101 组机器学习模型对比", "ml", "交叉验证比较模型参数与特征组合。", "ready",
      route="figures/abilities?analysis=ml_combo", note="二分类结局 y（0/1）和数值特征。比较三折交叉验证表现，最高分仍需独立验证。"),
    A("consensus_cluster", "一致性聚类", "ml", "多次重抽样评估聚类稳定性。", "ready",
      chart="consensus_cluster"),
    A("nmf", "NMF 非负矩阵分解", "ml", "非负矩阵分解做特征提取。", "ready",
      route="figures/abilities?analysis=nmf", note="首列 sample 为样本编号，其余填写非负特征，分解为两个成分。"),
    A("leave_one_out", "LeaveOneOut", "ml", "留一法交叉验证。", "ready",
      route="figures/abilities?analysis=leave_one_out", note="二分类结局 y（0/1）和数值特征，逐例留出并重新拟合 Logistic 模型。"),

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
    A("circular_heatmap", "环形热图", "plot", "极坐标下展示热图。", "ready",
      chart="polar_heatmap"),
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
    A("snp_result", "单个 SNP 结果", "mr", "单个工具变量的 Wald 比估计。", "data",
      entry="kunai_std.causal.mr:mr_report", note="查看 per_snp 表中的 Wald 比与标准误。"),
    A("snp_forest", "SNP 森林图", "mr", "逐 SNP 的效应量森林图。", "data",
      entry="kunai_std.causal.mr:mr_report", note="查看报告中的 forest 图，逐行展示 SNP 与合并估计。"),
    A("mr_forest", "孟德尔森林图", "mr", "各 MR 方法的效应量并列。", "data",
      entry="kunai_std.causal.mr:mr_report",
      note="MR 报告自带森林图（IVW / Egger / 加权中位数并列）。"),
    A("mr_mediation", "孟德尔中介分析", "mr", "两步 MR 估计中介比例。", "ready",
      route="figures/abilities?analysis=mr_mediation", note="已对齐的独立工具汇总表。set 标明 X 或 M，分别提供暴露、中介和结局的效应与标准误。"),
    A("mv_mr", "多变量 MR 分析", "mr", "多个相关暴露互相校正的 MVMR。", "data",
      entry="kunai_std.causal.mr:multivariable_ivw",
      note="已实现多变量 IVW；数据需按暴露分组的 SNP 汇总表。"),
    A("mv_heterogeneity", "多变量敏感性及异质性", "mr", "MVMR 的 Cochran Q 与留一法。", "ready",
      route="figures/abilities?analysis=mv_heterogeneity", note="已对齐的独立 SNP 汇总数据，提供两种暴露及结局的效应和标准误。"),
    A("mv_pleiotropy", "多变量水平多效性", "mr", "MVMR-Egger 的定向多效性检验。", "ready",
      route="figures/abilities?analysis=mv_pleiotropy", note="已对齐的独立 SNP 汇总数据，提供两种暴露及结局的效应和标准误。"),
    A("mv_lasso_mr", "多变量 LASSO 后 MR", "mr", "用 LASSO 筛查直接效应，再做 MVMR。", "ready",
      route="figures/abilities?analysis=mv_lasso_mr", note="已对齐的独立 SNP 汇总数据，提供两种暴露及结局的效应和标准误。"),
    A("drug_mr", "药靶 MR 分析", "mr", "以药物靶点为暴露的 MR。", "ready",
      route="figures/abilities?analysis=drug_mr", note="按 target 分组，每个靶点至少 3 条独立且已对齐的 SNP 效应记录。"),
    A("drug_pleiotropy", "药靶水平多效性", "mr", "药靶 MR 的多效性检验。", "ready",
      route="figures/abilities?analysis=drug_pleiotropy", note="按 target 分组，每个靶点至少 3 条独立且已对齐的 SNP 效应记录。"),
    A("drug_heterogeneity", "药靶异质性", "mr", "药靶 MR 的异质性检验。", "ready",
      route="figures/abilities?analysis=drug_heterogeneity", note="按 target 分组，每个靶点至少 3 条独立且已对齐的 SNP 效应记录。"),
    A("drug_coloc", "药靶共定位", "mr", "共定位分析（coloc）判断两性状共享因果变异。", "ready",
      route="figures/abilities?analysis=drug_coloc", note="同一区域内已对齐的 SNP 汇总表。两性状各假设至多一个因果变异。"),
    A("tt_tv", "Tt/Tv 分析图", "mr", "转换/颠换比，评估测序突变特征。", "ready",
      route="figures/abilities?analysis=tt_tv", note="每行一条单碱基替换，提供样本编号 sample、参考碱基 ref、替换碱基 alt。"),
    A("cooccur", "共现互斥关系图", "mr", "基因突变共现与互斥网络。", "ready",
      route="tumor/tb-cooccur"),
    A("vaf", "VAF 图", "mr", "变异等位基因频率分布。", "ready",
      route="figures/abilities?analysis=vaf", note="每行一个位点，提供样本编号 sample、变异读段数 alt_count 和总深度 depth。"),
    A("oncoplot", "突变图谱（Oncoplot）", "mr", "基因 × 样本突变矩阵。", "ready",
      route="tumor/tb-onco"),

    # ---------------- 组学与富集 ----------------
    A("enrich", "GO / KEGG 可视化", "omics", "富集条形图与气泡图（离线内置基因集）。", "ready",
      chart="enrich"),
    A("immune", "免疫浸润", "omics", "免疫细胞浸润打分（秩富集法）。", "ready",
      route="tr/tr-ssgsea"),
    A("volcano", "差异表达火山图", "omics", "logFC × -log10(P)，标注 Top 基因。", "ready",
      chart="volcano"),

    # ---------------- 其他 ----------------
    A("bibliometrics", "文献计量", "other", "发文量、机构、关键词共现与引文网络。", "ready",
      route="figures/abilities?analysis=bibliometrics", note="每篇文献一行。关键词和引用编号用 | 分隔，无引用填 -。"),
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
