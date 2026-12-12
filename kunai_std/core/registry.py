"""能力注册表：六条能力线 → 可调用入口。

为什么要有它
------------
1. 命令行 ``kunai-std list`` 能自动列出"这个平台现在能做什么"，不写死文档。
2. 智能体（agent）把它当工具清单，不需要人工维护第二份映射。
3. 门户/测试可以按名字调用，不必知道内部文件路径。

约定：``entry`` 形如 ``"模块路径:函数名"``，**延迟导入**，避免一 import 就拖起 torch。
"""
from __future__ import annotations

import importlib
from dataclasses import dataclass, field

#: 六条能力线（顺序即门户展示顺序）
LINES: dict[str, str] = {
    "stats": "临床统计",
    "ml": "机器学习",
    "dl": "深度学习",
    "llm": "大模型",
    "kg": "知识图谱",
    "agent": "智能体",
    "radiomics": "影像组学",
    "causal": "因果推断",
    "uncertainty": "不确定性",
    "longitudinal": "纵向数据",
    "dynamic": "动态预测",
    "omics": "组学",
    "spectra": "光谱",
    "drug": "药物",
    "tcm": "中医客观化",
    "viz": "出版图表",
    "solutions": "方案编排",
    "serving": "投稿交付",
    "gap": "缺口复现（G1–G13）",
}


@dataclass(frozen=True)
class Capability:
    line: str
    name: str
    entry: str
    desc: str
    needs: tuple[str, ...] = field(default_factory=tuple)  # 依赖的 python 包

    def load(self):
        """按需导入并返回可调用对象。"""
        mod, _, func = self.entry.partition(":")
        return getattr(importlib.import_module(mod), func)

    def available(self) -> tuple[bool, str]:
        """检查依赖是否就绪，返回 (可用, 说明)。"""
        import importlib.util

        missing = [p for p in self.needs if importlib.util.find_spec(p) is None]
        if missing:
            return False, f"缺依赖：{', '.join(missing)}"
        return True, "就绪"


CAPABILITIES: list[Capability] = [
    # ---------------- 临床统计（22 项，对齐 Zstats 菜单） ----------------
    Capability("stats", "table1", "kunai_std.stats.table1:table1",
               "基线表（三线表）+ 正态性检验", ("numpy", "pandas", "scipy")),
    Capability("stats", "batch", "kunai_std.stats.compare:batch_compare",
               "分组批量差异性分析（简单版/完整版 + FDR + Excel/Word）", ("scipy",)),
    Capability("stats", "quant", "kunai_std.stats.compare:quant_compare",
               "定量数据批量差异（正态/偏态/软件检验三选一）", ("scipy",)),
    Capability("stats", "describe", "kunai_std.stats.describe:describe_data",
               "统计描述与正态性检验（四法并列 + 分布图）", ("scipy",)),
    Capability("stats", "three_line", "kunai_std.stats.three_line:three_line_table",
               "一键生成规范三线表（Word/HTML/CSV）", ("numpy", "pandas")),
    Capability("stats", "merge", "kunai_std.stats.merge:merge_datasets",
               "数据集合并（列对齐/匹配率/去重报告）", ("pandas",)),
    Capability("stats", "test", "kunai_std.stats.hypothesis:hypothesis_test",
               "基本假设检验（t/秩和/卡方/Fisher/McNemar/ANOVA）", ("scipy",)),
    Capability("stats", "change", "kunai_std.stats.trial:change_analysis",
               "临床试验差值分析（组内/组间/ANCOVA/反应率）", ("scipy",)),
    Capability("stats", "correlate", "kunai_std.stats.correlation:corr_matrix",
               "相关矩阵（Pearson/Spearman）+ 显著性", ("scipy",)),
    Capability("stats", "linear", "kunai_std.stats.linear:ols",
               "线性回归（含 95%CI、标准化 β、VIF）", ("scipy",)),
    Capability("stats", "linear_adjust", "kunai_std.stats.adjust:linear_adjusted",
               "线性回归控制混杂（三模型递进 + P trend）", ("scipy",)),
    Capability("stats", "uni_multivar", "kunai_std.stats.uni:uni_multivar",
               "一键单因素+多因素回归（linear/logistic/cox，整体 LRT）", ("scipy",)),
    Capability("stats", "trajectory", "kunai_std.stats.trajectory:trajectory_lcga",
               "组基轨迹模型 LCGA：BIC/AvePP 选组数 + 轨迹图 + 个体分组概率", ("scipy", "matplotlib")),
    Capability("stats", "gbd", "kunai_std.datasets.public:gbd_read",
               "公共数据库读取：NHANES（XPT 合并/多周期权重）、CHARLS、GBD（长转宽）", ("pandas",)),
    Capability("stats", "mixed", "kunai_std.stats.mixed:mixed_model",
               "线性混合效应模型（随机截距/斜率、ICC、R²、LRT）", ("scipy",)),
    Capability("stats", "logistic", "kunai_std.stats.logistic:logit",
               "Logistic 回归（OR + 95%CI + HL 检验）", ("scipy",)),
    Capability("stats", "logistic_adjust", "kunai_std.stats.adjust:logistic_adjusted",
               "Logistic 控制混杂（粗/部分/全校正三模型）", ("scipy",)),
    Capability("stats", "survival", "kunai_std.stats.survival:survival_analysis",
               "KM 曲线 + Log-rank + Cox（HR）", ("scipy",)),
    Capability("stats", "cox_adjust", "kunai_std.stats.adjust:cox_adjusted",
               "Cox 回归控制混杂（三模型 HR 表）", ("scipy",)),
    Capability("stats", "psm", "kunai_std.stats.psm:psm",
               "倾向性评分匹配 + 匹配前后均衡性（SMD）", ("scipy",)),
    Capability("stats", "prediction", "kunai_std.stats.prediction:prediction_model",
               "预测模型评价：ROC/AUC、校准曲线、DCA", ("scipy",)),
    Capability("stats", "nomogram", "kunai_std.stats.prediction:nomogram",
               "临床预测模型：列线图（打分卡）+ 概率换算", ("scipy",)),
    Capability("stats", "subgroup", "kunai_std.stats.subgroup:subgroup_analysis",
               "亚组分析与森林图（含交互作用 LRT）", ("scipy",)),
    Capability("stats", "trend", "kunai_std.stats.trend:rcs_analysis",
               "限制性立方样条（RCS）：总体关联 P、非线性 P、剂量-反应曲线",
               ("scipy", "matplotlib")),
    Capability("stats", "ptrend", "kunai_std.stats.trend:linear_trend",
               "等级暴露的线性趋势检验（P for trend），含各水平效应与趋势图",
               ("scipy", "matplotlib")),
    Capability("stats", "threshold", "kunai_std.stats.threshold:threshold_analysis",
               "阈值效应分析（分段线性 + Bootstrap 切点 CI）", ("scipy",)),
    Capability("stats", "mediation", "kunai_std.stats.mediation:mediation_analysis",
               "中介分析（Sobel + Bootstrap 间接效应）", ("scipy",)),
    Capability("stats", "psm_flow", "kunai_std.stats.psm_flow:psm_analysis",
               "PSM 全流程：匹配前后基线、SMD、PS 密度图、Love 图、匹配后数据导出", ("scipy", "matplotlib")),
    Capability("stats", "psm_reg", "kunai_std.stats.psm_flow:psm_regression",
               "PSM 后回归：线性 / 常规 logistic / 条件 logistic（配对）", ("scipy",)),
    Capability("stats", "psm_surv", "kunai_std.stats.psm_flow:psm_survival",
               "PSM 后生存：常规/分层/稳健/脆弱 Cox（单因素+多因素）", ("scipy",)),
    Capability("stats", "psm_km", "kunai_std.stats.psm_flow:psm_km",
               "PSM 前后 KM 曲线（数据集选匹配前/匹配后）+ 中位生存时间", ("scipy", "matplotlib")),
    Capability("stats", "zph", "kunai_std.stats.ph:cox_zph",
               "比例风险假设检验（Schoenfeld 残差 / 时依系数 LRT）+ 残差图", ("scipy", "matplotlib")),
    Capability("stats", "cox_tv", "kunai_std.stats.ph:cox_timevarying",
               "时依系数 Cox：x×g(t) 交互 + HR(t) 曲线", ("scipy",)),
    Capability("stats", "cox_count", "kunai_std.stats.ph:cox_counting",
               "计数过程 Cox（start-stop，协变量随时间变化）", ("scipy",)),
    Capability("stats", "cox_strata", "kunai_std.stats.ph:cox_stratified",
               "分层 Cox（strata，各层基线风险独立）", ("scipy",)),
    Capability("stats", "pred_split", "kunai_std.stats.predflow:split_dataset",
               "数据集拆分：分层随机/导入已有划分，生成 split_value，导出三份数据", ("pandas",)),
    Capability("stats", "sets_cmp", "kunai_std.stats.predflow:compare_sets",
               "训练集与验证集比较：基线表 + SMD（可比性看 SMD 不看 P）", ("scipy",)),
    Capability("stats", "screen", "kunai_std.stats.predflow:train_screen",
               "训练集统计分析：单因素筛选 → 多因素 logistic + EPV 提示", ("scipy",)),
    Capability("stats", "pred_fit", "kunai_std.stats.predflow:fit_logistic_prediction",
               "logistic 预测模型：系数/OR、拟合优度、公式、列线图、森林图", ("scipy", "matplotlib")),
    Capability("stats", "pred_val", "kunai_std.stats.predflow:validate_prediction",
               "模型评价与验证：训练/验证集 AUC(DeLong)、校准、DCA、AUC 差异检验", ("scipy", "matplotlib")),
    Capability("stats", "pred_flow", "kunai_std.stats.predflow:prediction_flow",
               "预测模型全流程五步（拆分→比较→筛选→建模→验证）", ("scipy", "matplotlib")),
    Capability("stats", "cox_pred_fit", "kunai_std.stats.predflow:fit_cox_prediction",
               "Cox 预测模型：HR、似然比检验、列线图、森林图", ("scipy", "matplotlib")),
    Capability("stats", "cox_pred_val", "kunai_std.stats.predflow:validate_cox_prediction",
               "Cox 模型评价与验证：三集 C-index、时间 AUC、校准、DCA、风险分层 KM", ("scipy", "matplotlib")),
    Capability("stats", "cox_pred_flow", "kunai_std.stats.predflow:cox_prediction_flow",
               "Cox 预测模型全流程五步（拆分→比较→筛选→建模→验证）", ("scipy", "matplotlib")),
    Capability("stats", "cg_ph", "kunai_std.stats.competing:competing_ph",
               "竞争风险 PH 检验：cause-specific Cox + Fine-Gray 两条路线 + sHR(t)", ("scipy", "matplotlib")),
    Capability("stats", "km", "kunai_std.stats.km:km_analysis",
               "KM 曲线：CI 带/删失/Log-rank P/风险表 + 中位生存时间（5 种 CI 变换）", ("scipy", "matplotlib")),
    Capability("stats", "cox_reg", "kunai_std.stats.survival:cox_regression",
               "Cox 比例风险模型：批量单因素 + 多因素 + 逐步 + 森林图", ("scipy",)),
    Capability("stats", "adjust_cov", "kunai_std.stats.adjust:adjust_covariates",
               "回归调整协变量：焦点暴露 + 指定协变量（单因素/多因素/变化%）", ("scipy",)),
    Capability("stats", "logistic_reg", "kunai_std.stats.logistic_reg:logistic_regression",
               "Logistic 回归基本方法：二元/多分类(RRR)/有序(比例优势) + 逐步 + 森林图", ("scipy",)),
    Capability("stats", "multimodel", "kunai_std.stats.multimodel:multi_model_strategy",
               "线性回归多模型策略：同一完整样本 + 递增校正 + ΔR² + 暴露效应变化", ("scipy",)),
    Capability("stats", "prepost", "kunai_std.stats.trial:prepost_analysis",
               "前后差值差异性分析：多组基线/随访/差值 + 两两比较（Tukey/LSD/Scheffé/Dunnett）", ("scipy",)),
    Capability("stats", "forest", "kunai_std.stats.forest:forest_plot_report",
               "回归森林图（点估计/CI/坐标轴/颜色/下载格式可调）", ("matplotlib",)),
    Capability("stats", "scatter", "kunai_std.stats.correlation:scatter_correlation",
               "相关分析散点图：Pearson/Spearman/Kendall + 趋势线与 CI 带", ("matplotlib",)),
    Capability("stats", "rates", "kunai_std.stats.rates:one_proportion_ci",
               "率的估计与比较：单率 CI（5 种法）、两率（RD/RR/OR + 期望频数）、多率卡方+事后", ("scipy",)),
    Capability("stats", "rank", "kunai_std.stats.ranks:multi_rank_test",
               "多样本秩和检验：数据探索 + Kruskal-Wallis + Dunn/两两 Wilcoxon", ("scipy",)),
    Capability("stats", "samplesize", "kunai_std.stats.samplesize:sample_size",
               "样本量：率/均数/相关/病例对照/非劣效/生存/诊断", ()),
    Capability("stats", "standardize", "kunai_std.stats.standardize:rate_standardization",
               "率的标准化（直接法 + SMR）", ("scipy",)),
    Capability("stats", "meta_bias", "kunai_std.stats.meta_bias:meta_bias",
               "Meta 漏斗图与发表偏倚（Egger / Begg / 剪补法）", ("scipy", "matplotlib")),
    Capability("stats", "meta_sens", "kunai_std.stats.meta_bias:meta_sensitivity",
               "Meta 敏感性分析（逐一剔除 / 亚组 / 研究权重）", ("scipy", "matplotlib")),
    Capability("stats", "nma", "kunai_std.stats.nma:network_meta",
               "网状 Meta：GLS 估计、设计分解一致性、节点拆分、SUCRA、网络图", ("scipy", "matplotlib")),
    Capability("stats", "meta", "kunai_std.stats.meta:meta_analysis",
               "Meta 分析：固定/随机效应、I²、森林图", ("scipy",)),
    Capability("stats", "survey", "kunai_std.stats.survey:survey_regression",
               "复杂抽样加权：权重/分层/PSU（R survey 优先，Python 兜底）", ("scipy",)),
    Capability("stats", "radv", "kunai_std.stats.r_advanced:r_cfa_ordinal",
               "R 先进方法：mice/Fine-Gray/IPTW/lavaan CFA/GLMM", ()),
    # 上面那条只挂了 CFA，其余 R 方法此前没登记，页面里点不到；
    # 这里逐条挂出来，方法名用 r 前缀避免和 Python 版撞名（find 按动作名查）
    Capability("stats", "rdca", "kunai_std.stats.r_advanced:r_dca",
               "决策曲线 DCA（R dcurves：模型/全治/全不治三线 + 净收益表）", ()),
    Capability("stats", "rnomogram", "kunai_std.stats.r_advanced:r_nomogram",
               "列线图（R rms::nomogram，含各变量取值→点值映射表）", ()),
    Capability("stats", "rcalib", "kunai_std.stats.r_advanced:r_calibration",
               "预测模型校准（R rms::calibrate：Bootstrap 校正曲线 + 截距/斜率/C/Brier）", ()),
    Capability("stats", "rpsmeff", "kunai_std.stats.r_advanced:r_psm_effect",
               "PSM 匹配后效应（R clogit/coxph + 配对稳健方差，报 OR/HR）", ()),
    Capability("stats", "rpsm", "kunai_std.stats.r_advanced:r_psm",
               "倾向性评分匹配（R MatchIt：最近邻/optimal + 卡钳 + SMD 平衡表）", ()),
    Capability("stats", "rlogistic", "kunai_std.stats.r_advanced:r_logistic",
               "二元 logistic（R glm / Firth 惩罚，罕见事件与完全分离）", ()),
    Capability("stats", "rmeta", "kunai_std.stats.r_advanced:r_meta",
               "Meta 分析（R metafor：REML/τ²/I²，含森林图）", ()),
    Capability("stats", "rtable1", "kunai_std.stats.r_advanced:r_table1",
               "基线表（R tableone：自动选检验 + SMD，投稿 Table 1）", ()),
    Capability("stats", "rcox", "kunai_std.stats.r_advanced:r_cox_regression",
               "Cox 比例风险（R coxph：多因素 + cox.zph 检验 + C-index）", ()),
    Capability("stats", "rsurvey", "kunai_std.stats.r_advanced:r_survey_describe",
               "复杂抽样加权描述（R survey::svymean，设计校正 SE）", ()),
    Capability("stats", "rsvyglm", "kunai_std.stats.r_advanced:r_survey_glm",
               "复杂抽样加权回归（R survey::svyglm，linear/logistic）", ()),
    Capability("stats", "rmice", "kunai_std.stats.r_advanced:r_mice_pool",
               "多重插补 + Rubin 合并（R mice，pooled 估计）", ()),
    Capability("stats", "rfinegray", "kunai_std.stats.r_advanced:r_finegray",
               "Fine-Gray 竞争风险模型（R cmprsk::crr，子分布 HR）", ()),
    Capability("stats", "riptw", "kunai_std.stats.r_advanced:r_iptw",
               "IPTW 倾向评分加权（R WeightIt + survey，ATE/ATT）", ()),
    Capability("stats", "rglmm", "kunai_std.stats.r_advanced:r_glmm",
               "广义线性混合模型（R lme4::glmer，随机截距/斜率）", ()),
    Capability("stats", "multinom", "kunai_std.stats:multinom",
               "多分类 logistic 回归（OR + 预测）", ("scipy",)),
    Capability("stats", "scale", "kunai_std.stats:scale_analysis",
               "量表分析：EFA/CFA/平行分析/旋转/反向计分", ("scipy",)),
    Capability("stats", "reliability", "kunai_std.stats.reliability:reliability",
               "量表信效度：α/条目分析/EFA(平行分析+旋转)/CFA(拟合指标)", ("scipy",)),
    # ---- 两本方法学专著迁移：预测模型评价扩展 ----
    Capability("stats", "calibration", "kunai_std.stats.calibration:calibration_binary",
               "校准度：Hosmer-Lemeshow / 校准斜率 / Brier / ECE（另含生存校准）", ("scipy",)),
    Capability("stats", "nri", "kunai_std.stats.nri_idi:nri_idi",
               "模型比较：NRI（分类/连续/生存）+ IDI + 重分类表", ("scipy",)),
    Capability("stats", "dca", "kunai_std.stats.prediction:dca",
               "决策曲线分析：净收益 vs 阈值概率（含 Bootstrap 置信带与适用区间）",
               ("scipy", "matplotlib")),
    Capability("stats", "auc_compare", "kunai_std.stats.diagnostic:auc_compare",
               "多指标 AUC 比较：配对 DeLong（含 BH 校正）+ NRI/IDI + 叠图 ROC",
               ("scipy", "matplotlib")),
    Capability("stats", "competing", "kunai_std.stats.competing:competing_risk",
               "竞争风险：CIF、Fine-Gray sHR、竞争风险列线图", ("scipy",)),
    Capability("stats", "surveval", "kunai_std.stats.survpred:survival_prediction",
               "生存模型评价：C-index / 时间依赖 AUC / 生存校准 / 生存 DCA", ("scipy",)),
    Capability("stats", "internal_val", "kunai_std.stats.internal_validation:bootstrap_optimism",
               "内部验证：Bootstrap 乐观度校正的 AUC/C-index + 校准斜率（收缩系数）",
               ("scipy", "matplotlib")),
    Capability("stats", "nomogram_ex", "kunai_std.stats.nomogram_plus:nomogram_ex",
               "增强列线图：逐水平得分表 + 总分风险映射 + 可复现公式", ("scipy",)),
    Capability("stats", "nomogram_cox", "kunai_std.stats.nomogram_plus:nomogram_cox",
               "Cox 列线图：得分 → 多时点预测生存率", ("scipy",)),
    # ---- 回归族扩展 ----
    Capability("stats", "penalized", "kunai_std.stats.penalized:penalized_regression",
               "岭回归 / LASSO / 弹性网（线性、Logistic、Cox）+ 交叉验证", ("scipy",)),
    Capability("stats", "vselect", "kunai_std.stats.variable_selection:variable_selection",
               "变量筛选四步法：单因素 + VIF + 逐步 AIC + LASSO", ("scipy",)),
    Capability("stats", "poisson", "kunai_std.stats.poisson:poisson_regression",
               "Poisson / 负二项回归：IRR、过离散、零膨胀检查", ("scipy",)),
    # ---- 多变量方法 ----
    Capability("stats", "cluster", "kunai_std.stats.cluster:cluster_analysis",
               "聚类：层次/K-means/PAM + 轮廓系数 + 群特征画像", ("scipy",)),
    Capability("stats", "discriminant", "kunai_std.stats.discriminant:discriminant_analysis",
               "判别分析：LDA / QDA / 朴素贝叶斯 + 交叉验证", ("scipy",)),
    Capability("stats", "pca", "kunai_std.stats.dimreduce:pca_analysis",
               "主成分分析：方差解释 / 载荷 / 得分 / 碎石图（FA 见 scale）", ("scipy",)),
    # ---- 诊断与一致性 ----
    Capability("stats", "diagnostic", "kunai_std.stats.diagnostic:diagnostic_test",
               "诊断试验：DeLong AUC、最佳切点、敏感度/特异度/似然比", ("scipy",)),
    Capability("stats", "agreement", "kunai_std.stats.diagnostic:agreement",
               "一致性：Kappa / PABAK / McNemar", ("scipy",)),
    # ---- 数据准备与作图 ----
    Capability("stats", "missing", "kunai_std.stats.missing:missing_report",
               "缺失数据报告：缺失率 / 缺失模式 / 与其它变量的关联（判 MCAR）",
               ("scipy", "matplotlib")),
    Capability("stats", "mi", "kunai_std.stats.missing:impute_and_pool",
               "多重插补（MICE）+ Rubin 合并，并与完整病例分析对照",
               ("scipy", "matplotlib")),
    Capability("stats", "outlier", "kunai_std.stats.missing:detect_outliers",
               "异常值识别：箱线 / z / MAD / 马氏距离（只识别不删除，含判定区间）",
               ("scipy", "matplotlib")),
    Capability("stats", "winsor", "kunai_std.stats.missing:winsorize_report",
               "缩尾处理（Winsorize）：极端值压到分位点，出前后对比并导出数据",
               ("scipy", "matplotlib")),
    Capability("stats", "dataops", "kunai_std.stats.dataops:dataops",
               "数据框操作：宽长转换 / 分箱 / 聚合 / 频数表 / 查重", ("pandas",)),
    Capability("stats", "viz", "kunai_std.stats.viz:viz",
               "出版级图形：直方/箱线/柱状±SE/散点拟合/热图/QQ/配对", ("matplotlib",)),
    Capability("stats", "lifetable", "kunai_std.stats.survival:life_table_report",
               "寿命表与 Nelson-Aalen 累积风险（KM 的补充）", ("scipy",)),

    # ---------------- 机器学习 ----------------
    Capability("ml", "split", "kunai_std.ml.split:split_cohort",
               "数据划分（分层/按中心），防泄漏", ()),
    Capability("ml", "features", "kunai_std.ml.features:select_features",
               "特征筛选：单变量 + 相关剪枝（+Lasso，需 sklearn）", ()),
    Capability("ml", "grid", "kunai_std.ml.grid:grid_search",
               "网格搜索：模型 × 超参的交叉验证选型 + 留出集报告", ("pandas",)),
    Capability("ml", "train", "kunai_std.ml.train:train_classifier",
               "分类建模：默认零依赖 logit_np，可选 RF/XGB/LGBM/ET/SVM", ()),
    Capability("ml", "evaluate", "kunai_std.ml.evaluate:evaluate_binary",
               "评价：AUC/敏感度/特异度 + Bootstrap CI", ()),
    Capability("ml", "explain", "kunai_std.ml.explain:explain_model",
               "可解释性：置换重要性 / Logistic 系数", ()),
    Capability("ml", "fusion", "kunai_std.ml.fusion:fuse_views",
               "多视图自适应融合（多组学/多模态概率）：AUC-softmax 权重，防泄漏", ()),
    Capability("ml", "compare", "kunai_std.ml.insight:compare_models",
               "多模型性能对比（同一划分，Precision/Recall/F1/AUC + ROC 叠加）", ()),
    Capability("ml", "uni_roc", "kunai_std.ml.insight:uni_roc",
               "单变量 ROC（逐特征 AUC 小多图，自动处理反向）", ()),
    Capability("ml", "workflow", "kunai_std.ml.workflow:run_ml_workflow",
               "机器学习全流程：三法筛选 → 多模型训练 → 进阶分析（10 张投稿级图）",
               ("sklearn",)),

    # ---------------- 深度学习 ----------------
    Capability("dl", "train", "kunai_std.dl.train:train_image_classifier",
               "图像分类训练（NPU 自适应，bf16 混合精度）", ("torch",)),
    Capability("dl", "predict", "kunai_std.dl.predict:predict_folder",
               "批量推理：目录 → 概率表", ("torch",)),
    Capability("dl", "features", "kunai_std.dl.features:extract_features",
               "深度特征提取（迁移学习）→ CSV", ("torch",)),
    Capability("dl", "gradcam", "kunai_std.dl.gradcam:gradcam",
               "Grad-CAM 热力图（可解释性）", ("torch",)),
    Capability("dl", "pnp", "kunai_std.dl.pnp:list_modules",
               "即插即用模块清单（13 个：GAM/STN/SE/ODConv/FAN/CA/ASFF/CEDNet/"
               "SimAM/Triplet/SQR/MedAugment/SAN-SAW）", ()),
    Capability("dl", "enhance", "kunai_std.dl.pnp:enhance",
               "给现成骨干装注意力/动态卷积/STN（attn/conv/stn 三个开关）", ("torch",)),
    Capability("dl", "zoo", "kunai_std.dl.pnp.zoo:summary",
               "上游模块全集 82 项（External-Attention-pytorch，MIT）：注意力 38/骨干 29/"
               "卷积 6/MLP 6/重参数 3，含依赖分级", ()),
    Capability("dl", "catalog", "kunai_std.dl.pnp:catalog",
               "全部即插即用模块合并清单（自实现 13 + 上游 82）", ()),
    Capability("dl", "seg_prepare", "kunai_std.dl.segmentation:prepare_cases",
               "分割数据体检：影像/掩膜配对、前景层数、尺寸一致性（无需 torch）", ("scipy",)),
    Capability("dl", "seg_train", "kunai_std.dl.segmentation:train_segmenter",
               "2D U-Net 分割训练（Dice+BCE、bf16、早停）", ("torch",)),
    Capability("dl", "seg_predict", "kunai_std.dl.segmentation:segment_folder",
               "批量自动勾画 → NIfTI 掩膜（可直接进影像组学）", ("torch",)),
    Capability("dl", "seg_metrics", "kunai_std.dl.segmentation:case_metrics",
               "分割评价：Dice/IoU/HD95（无需 torch）", ("scipy",)),

    # ---------------- 大模型 ----------------
    Capability("llm", "ask", "kunai_std.llm.client:ask",
               "调用本地大模型（OpenAI 兼容端点）", ()),
    Capability("llm", "rag", "kunai_std.llm.rag:RagPipeline",
               "检索增强问答（本地文档 → 带引用回答）", ("numpy",)),
    Capability("llm", "guard", "kunai_std.llm.guard:check_outbound",
               "出网与 PHI 双闸：发送前审计", ()),
    Capability("llm", "eval", "kunai_std.llm.evaluate:evaluate_llm",
               "输出评测：字符F1/ROUGE-L/chrF/BLEU-4 + 配对 Bootstrap（论文 Table 2）",
               ("numpy", "pandas")),

    # ---------------- 知识图谱 ----------------
    # 原 entry 收 source 参数，门户的文件选择器注入的是 df，页面上永远报缺参
    Capability("kg", "build", "kunai_std.kg.paperkit:build_graph_ui",
               "三元组建图（CSV → 图，落 graph.jsonl 供查询复用）", ("pandas",)),
    Capability("kg", "query", "kunai_std.kg.query:query",
               "查询：邻居/多跳/路径/子图", ()),
    Capability("kg", "graphrag", "kunai_std.kg.graphrag:graph_answer",
               "GraphRAG：子图检索 + 大模型作答", ()),
    # 图谱论文必报的两张表：图结构统计、问答评测
    Capability("kg", "audit", "kunai_std.kg.paperkit:audit_triples",
               "图谱体检：重复 / 自环 / 近重复实体 / 度数分布 / 碎片化",
               ("matplotlib",)),
    Capability("kg", "qa_eval", "kunai_std.kg.paperkit:qa_eval",
               "问答评测：EM / 字符 F1 / 弃答率 / 证据命中率 + 错例",
               ("matplotlib",)),

    # ---------------- 智能体 ----------------
    Capability("agent", "run", "kunai_std.agent.loop:run_agent",
               "工具调用智能体（规划-执行-观察）", ()),
    Capability("agent", "skills", "kunai_std.agent.skills:list_skills",
               "加载 kunai 平台技能（SKILL.md）", ()),
    # 评测三件套：任务集 / 轨迹 / 消融。都不调大模型，只统计表 —— 换底座换框架口径不变
    Capability("agent", "template", "kunai_std.agent.bench:trace_template",
               "轨迹字段模板（每行一条轨迹 + 各列用途）", ("pandas",)),
    Capability("agent", "audit", "kunai_std.agent.bench:audit_tasks",
               "任务集体检：重复 / 参考答案缺失 / 划分泄漏 / 类别失衡", ("matplotlib",)),
    Capability("agent", "eval", "kunai_std.agent.bench:eval_traces",
               "轨迹评测：成功率 + Wilson CI / 步数 / 工具有效率 / 成本 / 失败类型",
               ("scipy", "matplotlib")),
    Capability("agent", "ablate", "kunai_std.agent.bench:ablate_test",
               "配对消融：同一批任务上 McNemar 精确检验 + 差值 Bootstrap CI",
               ("scipy", "matplotlib")),
    Capability("agent", "train", "kunai_std.agent.train:train_router",
               "路由训练与归因（冻结底座 + 小路由头，需 torch）", ("torch",)),

    # ---------------- 影像组学（HuangSir 迁移） ----------------
    Capability("radiomics", "io", "kunai_std.radiomics.datasets:read_nifti",
               "NIfTI/DICOM/图片读写（自实现，无需 SimpleITK）", ()),
    Capability("radiomics", "preprocess", "kunai_std.radiomics.preprocess:preprocess_case",
               "裁剪→重采样→归一化→去噪（对应 step0）", ("scipy",)),
    Capability("radiomics", "roi", "kunai_std.radiomics.roi:multi_region",
               "瘤内/瘤周环/生境分区（按毫米定义）", ("scipy",)),
    Capability("radiomics", "extract", "kunai_std.radiomics.features:extract_case",
               "特征提取：内置 firstorder/shape/glcm，可委托 pyradiomics", ("numpy",)),
    Capability("radiomics", "table", "kunai_std.radiomics.table:build_feature_table",
               "特征表汇总 + 临床合并（ID 对齐审计）", ("pandas",)),
    Capability("radiomics", "select", "kunai_std.radiomics.selection:select_features",
               "ICC→方差→相关→单变量→Lasso（对应 step3）", ("scipy",)),
    Capability("radiomics", "model", "kunai_std.radiomics.model:train_classification",
               "分类/多分类/生存建模（对应 step4）", ()),
    Capability("radiomics", "report", "kunai_std.radiomics.report:radiomics_report",
               "MD/HTML/Word 报告 + 方法学段（对应 step6）", ()),
    Capability("radiomics", "pipeline", "kunai_std.radiomics.pipeline:run_pipeline",
               "step0–step6 端到端流水线", ()),
    Capability("radiomics", "parity", "kunai_std.radiomics.parity:write_markdown",
               "HuangSir 212 条功能对照表", ()),

    # ---------------- 因果推断 ----------------
    Capability("causal", "evalue", "kunai_std.causal:evalue_result",
               "E-value：推翻结论所需的未测混杂强度（含偏倚因子等高线图）",
               ("scipy", "matplotlib")),
    Capability("causal", "iv", "kunai_std.causal:iv_result",
               "工具变量 2SLS（弱工具 F / 过度识别 Sargan / 内生性 DWH 三项诊断）",
               ("scipy", "matplotlib")),
    Capability("causal", "iptw", "kunai_std.causal:iptw_result",
               "逆概率加权（ATE/ATT/ATO + 加权后 SMD + 有效样本量 ESS + 正性诊断）",
               ("scipy", "matplotlib")),
    Capability("causal", "did", "kunai_std.causal:did",
               "双重差分（可聚类稳健）", ()),
    Capability("causal", "mediation", "kunai_std.causal:mediation",
               "中介效应（Bootstrap CI + 中介比例）", ()),
    Capability("causal", "mr", "kunai_std.causal.mr:mr_report",
               "孟德尔随机化：IVW/MR-Egger/加权中位数 + 图（一条命令跑完）", ("scipy",)),
    Capability("causal", "mr_harmonize", "kunai_std.causal.mr:harmonize",
               "等位基因对齐（链翻转/回文 SNP 定相，不静默错向）", ()),
    Capability("causal", "mr_methods", "kunai_std.causal.mr:ivw",
               "IVW（固定/随机，含 Cochran Q 与 I²）", ("scipy",)),
    Capability("causal", "mr_egger", "kunai_std.causal.mr:mr_egger",
               "MR-Egger（斜率＝校正效应，截距＝定向多效性）", ("scipy",)),
    Capability("causal", "mr_wm", "kunai_std.causal.mr:weighted_median",
               "加权中位数（容忍 50% 无效工具）", ()),
    Capability("causal", "mr_mvmr", "kunai_std.causal.mr:multivariable_ivw",
               "多变量 IVW（MVMR，多个相关暴露互相校正）", ()),
    Capability("causal", "mr_onesample", "kunai_std.causal.mr:one_sample_mr",
               "个体层面 MR：加权遗传评分 + logistic（论文主分析写法）", ("scipy",)),

    # ---------------- 不确定性 ----------------
    Capability("uncertainty", "ece", "kunai_std.uncertainty:ece",
               "期望校准误差 ECE/MCE + 可靠性分箱", ()),
    Capability("uncertainty", "conformal", "kunai_std.uncertainty:split_conformal",
               "保形预测集（有限样本覆盖保证）", ("numpy",)),
    Capability("uncertainty", "temperature", "kunai_std.uncertainty:temperature_scale",
               "温度缩放校准（单参数）", ("scipy",)),
    Capability("uncertainty", "risk_coverage", "kunai_std.uncertainty:risk_coverage",
               "选择性预测：风险-覆盖率曲线", ()),

    # ---------------- 纵向数据 ----------------
    Capability("longitudinal", "lmm", "kunai_std.longitudinal:lmm",
               "线性混合模型（EM，随机截距/斜率）", ("scipy",)),
    Capability("longitudinal", "gee", "kunai_std.longitudinal:gee_robust",
               "总体平均模型 + 聚类稳健 SE", ("scipy",)),
    Capability("longitudinal", "trajectory", "kunai_std.longitudinal:trajectory_kmeans",
               "轨迹亚组（截距+斜率 k-means）", ()),
    Capability("longitudinal", "its", "kunai_std.longitudinal:its",
               "中断时间序列（水平/斜率变化）", ()),

    # ---------------- 动态预测 ----------------
    Capability("dynamic", "panel", "kunai_std.dynamic:build_patient_visit",
               "患者—次面板：窗口特征（严格只看过去）+ 个体分组概率", ("pandas",)),
    Capability("dynamic", "eval", "kunai_std.dynamic:dynamic_eval",
               "时间验证 + 滚动重训 + 动态 AUC 漂移", ("scipy", "matplotlib")),
    Capability("dynamic", "multi", "kunai_std.dynamic:multi_definition",
               "多定义稳健性：各定义 AUC + Cohen κ + 泄漏告警", ("scipy",)),
    Capability("dynamic", "joint", "kunai_std.dynamic:joint_model",
               "纵向指标 + 生存联合建模（两步法 + R JM 脚本）", ("scipy",)),

    # ---------------- 组学 ----------------
    Capability("omics", "deg", "kunai_std.omics:deg",
               "差异表达（t/秩和 + BH 校正 + 火山图）", ("scipy",)),
    Capability("omics", "wgcna_report", "kunai_std.omics:wgcna_report",
               "WGCNA 模块树 + 模块概览（图库出图版）", ("scipy",)),
    Capability("omics", "wgcna", "kunai_std.omics:wgcna_lite",
               "WGCNA 精简版（幂邻接→TOM→模块→kME）", ("scipy",)),
    Capability("omics", "signature", "kunai_std.omics:signature_cox",
               "预后签名（单因素筛选→多因素 Cox→C-index）", ("scipy",)),
    Capability("omics", "ssgsea", "kunai_std.omics:ssgsea_lite",
               "通路/免疫浸润打分（秩富集）", ()),
    Capability("omics", "enrich", "kunai_std.omics:ora",
               "富集分析 ORA：GO/KEGG/Reactome/Hallmark（内置基因集，离线）", ("scipy",)),
    Capability("omics", "gsea", "kunai_std.omics:gsea_preranked",
               "预排序 GSEA（加权 KS + 基因集置换 1000 次）", ()),
    # 一步出图版：ora / gsea_preranked 只回表格，图库里"富集条形/气泡图"和
    # "GSEA 曲线"要的是图，统一走 enrichment（method=ora/gsea 切换）。
    Capability("omics", "enrichment", "kunai_std.omics:enrichment",
               "富集/GSEA 一步出图（表格 + 条形/气泡/富集曲线）", ("scipy",)),
    # deg 只回表格、volcano 只吃结果表；图库的「火山图」卡片需要一键出图
    Capability("omics", "deg_report", "kunai_std.omics:deg_report",
               "差异表达 + 火山图一步出图（t/秩和 + BH 校正）", ("scipy",)),

    # ---------------- 光谱 ----------------
    Capability("spectra", "pretreat", "kunai_std.spectra:spectral_report",
               "光谱预处理（SG/SNV/MSC/去趋势）", ("scipy",)),
    Capability("spectra", "plsr", "kunai_std.spectra:plsr",
               "PLSR 定量（NIPALS + VIP）", ()),
    Capability("spectra", "color", "kunai_std.spectra:cielab_from_rgb",
               "色度 CIELAB 与色差 ΔE", ()),

    # ---------------- 药物 ----------------
    Capability("drug", "fingerprint", "kunai_std.drug:fingerprint",
               "SMILES 子结构哈希指纹 + Tanimoto", ()),
    Capability("drug", "network", "kunai_std.drug:network_pharmacology",
               "网络药理：靶点-疾病超几何富集", ("scipy",)),
    Capability("drug", "compat", "kunai_std.drug:check_compatibility",
               "十八反/十九畏配伍核查", ()),
    Capability("drug", "qsar", "kunai_std.drug:qsar",
               "QSAR：指纹 + 机器学习建模", ()),

    # ---------------- 中医客观化 ----------------
    Capability("tcm", "tongue", "kunai_std.tcm:tongue_features",
               "舌象客观化（Lab/饱和度/纹理熵/光泽）", ("matplotlib",)),
    Capability("tcm", "pulse", "kunai_std.tcm:pulse_features",
               "脉波特征（上升时间/谐波比/重搏波）", ("scipy",)),
    Capability("tcm", "syndrome", "kunai_std.tcm:syndrome_score",
               "证候加权评分与判定", ()),
    Capability("tcm", "constitution", "kunai_std.tcm:constitution",
               "九种体质转化分与主体质", ()),

    # ---------------- 出版图表 ----------------
    Capability("viz", "panel", "kunai_std.viz.result:panel_result",
               "多面板拼图（Figure 1A/1B/1C），矢量优先", ("matplotlib",)),
    # 原 save 收内存里的 Figure 对象，网页端构造不出来（一直标不可用）。
    # 改成文件到文件的导出：换容器 + 补 dpi + 按 dpi 折算物理宽度。
    Capability("viz", "export", "kunai_std.viz.export:export_figures",
               "投稿格式导出：PNG/PDF/TIFF，按目标 dpi 折算宽度（不增像素）",
               ("pillow", "matplotlib")),
    Capability("viz", "sankey", "kunai_std.viz.result:sankey_result",
               "桑基图（流程/去向，按层级自动分列）", ("matplotlib",)),
    Capability("viz", "waterfall", "kunai_std.viz.result:waterfall_result",
               "瀑布图（突变频率/个体疗效）", ("matplotlib",)),
    Capability("viz", "network", "kunai_std.viz.result:network_result",
               "网络图（靶点-通路/共表达，自实现力导向）", ("matplotlib",)),
    Capability("viz", "heatmap", "kunai_std.viz.result:heatmap_result",
               "聚类热图（行列层次聚类 + 树）", ("scipy",)),
    Capability("viz", "raincloud", "kunai_std.viz.result:raincloud_result",
               "雨云图（分布+箱线+散点）", ("scipy",)),
    Capability("viz", "km_risk", "kunai_std.viz.result:km_risk_result",
               "KM 曲线 + Number at risk 表", ("matplotlib",)),
    # 形状类图形：医生在 GraphPad/Origin 里最常画的那几种。
    # 单独成一组而不是塞进 stats.viz，是因为它们的输入是「长表 + 列映射」，
    # 与 stats.viz 的 kind 枚举不是同一个模型，混在一起会让参数面板说不清。
    Capability("viz", "bar", "kunai_std.viz.shapes:bar",
               "柱状图（均值/中位 + SE/SD/95%CI 误差线，可按组并列）", ("matplotlib",)),
    Capability("viz", "barh", "kunai_std.viz.shapes:barh",
               "水平条形图（长标签排序，通路/基因名首选）", ("matplotlib",)),
    Capability("viz", "bar_grouped", "kunai_std.viz.shapes:bar_grouped",
               "分组柱状图（同一 x 下并列多个指标）", ("matplotlib",)),
    Capability("viz", "bar_stacked", "kunai_std.viz.shapes:bar_stacked",
               "堆叠柱状图（百分比或绝对计数）", ("matplotlib",)),
    Capability("viz", "facet_stack_line", "kunai_std.viz.shapes:facet_stack_line",
               "复合连线堆叠柱（分面平滑堆叠带 + 其中一条折线）", ("matplotlib",)),
    Capability("viz", "matrix_stack", "kunai_std.viz.shapes:matrix_stack",
               "矩阵堆叠柱状图（一个指标一个小面板，面板内每柱 100% 堆叠）",
               ("matplotlib",)),
    Capability("viz", "bar_3d_group_stack", "kunai_std.viz.shapes:bar_3d_group_stack",
               "3D 分组堆叠柱（横轴=列、纵深=分组、层高=分类）", ("matplotlib",)),
    Capability("viz", "bar_stack_break", "kunai_std.viz.shapes:bar_stack_break",
               "堆积截断柱状图（剪掉空区间 + 把紧邻窗口放大）", ("matplotlib",)),
    Capability("viz", "bar_count_stack", "kunai_std.viz.shapes:bar_count_stack",
               "堆叠柱状图（绝对计数 + 柱顶合计 + 段内占比）", ("matplotlib",)),
    Capability("viz", "river_origami", "kunai_std.viz.shapes:river_origami",
               "折纸河流图（百分比堆积柱 + 平滑河流带 + 极坐标环）", ("matplotlib",)),
    Capability("viz", "bar_pct", "kunai_std.viz.shapes:bar_pct",
               "百分比堆积柱状图（每组归一化 100%，看组内构成与组间差异）",
               ("matplotlib",)),
    Capability("viz", "bar_pct_cut", "kunai_std.viz.shapes:bar_pct_cut",
               "截断百分比堆积柱状图（大占比内部截断，小占比才看得见）", ("matplotlib",)),
    Capability("viz", "pie_collection", "kunai_std.viz.shapes:pie_collection",
               "集合饼图（一个类别一个饼，横排比构成）", ("matplotlib",)),
    Capability("viz", "pie", "kunai_std.viz.shapes:pie",
               "饼图 / 环形图（>8 类自动合并其他）", ("matplotlib",)),
    Capability("viz", "bar_pie", "kunai_std.viz.shapes:bar_pie",
               "复合柱饼图（分组柱看数量 + 逐类饼看构成，可横纵互换）",
               ("matplotlib",)),
    Capability("viz", "area", "kunai_std.viz.shapes:area",
               "面积图（多指标累积趋势，可堆叠）", ("matplotlib",)),
    Capability("viz", "line_multi", "kunai_std.viz.shapes:line_multi",
               "多列折线图（宽表直接画，免 reshape）", ("matplotlib",)),
    Capability("viz", "bubble", "kunai_std.viz.shapes:bubble",
               "气泡图（x/y + 大小 + 颜色四维映射）", ("matplotlib",)),
    Capability("viz", "radar", "kunai_std.viz.shapes:radar",
               "雷达图（多指标画像，min-max 归一化）", ("matplotlib",)),
    Capability("viz", "treemap", "kunai_std.viz.shapes:treemap",
               "矩形树图（面积 ∝ 数值，squarify 布局）", ("matplotlib",)),
    Capability("viz", "lollipop", "kunai_std.viz.shapes:lollipop",
               "棒棒糖图（排名类数据，比条形更轻）", ("matplotlib",)),
    Capability("viz", "density", "kunai_std.viz.shapes:density",
               "核密度曲线（组间分布叠加对比）", ("scipy", "matplotlib")),
    # 基础分析图库：旭日、玫瑰、极坐标、漏斗、河流、哑铃、蜂群等 28 种。
    # 与 shapes 分开是因为它们的输入是「长表 + kind 枚举」，一个入口按 kind 分发，
    # 否则能力台会被几十个"参数几乎一样"的命令撑爆。
    Capability("viz", "gallery", "kunai_std.viz.gallery:gallery",
               "基础分析图库（旭日/玫瑰/极坐标/漏斗/河流/哑铃/蜂群/包泡等）",
               ("scipy", "matplotlib")),
    # 高阶分析图库：带统计或降维计算的图（韦恩/UpSet、聚类树、RCS、多模型 ROC、
    # PCA/t-SNE、富集气泡、混淆矩阵……）。与 gallery 分成两个入口，是因为依赖更重
    # （sklearn）且参数语义不同，混在一起会让"装不上 sklearn 就整屏不可用"。
    Capability("viz", "advanced", "kunai_std.viz.advanced:advanced",
               "高阶分析图库（韦恩/聚类/RCS/多模型 ROC/PCA/t-SNE/富集气泡等）",
               ("scipy", "sklearn", "matplotlib")),
    # 地图与其它：自重要输入（边界/词频/流向/时间轴）且实现方式特殊（投影、文字装箱、
    # 贝塞尔缎带、逐帧动画），单独一个入口并内置边界文件，保证离线可用。
    Capability("viz", "extra", "kunai_std.viz.extra:extra",
               "地图与动态图（词云/中国地图/世界地图/弦图/三元图/GIF 条形竞赛）",
               ("PIL", "matplotlib")),
    # ---------------- 方案编排（两条工程线） ----------------
    Capability("solutions", "方案模板", "kunai_std.solutions.catalog:list_templates",
               "5 个覆盖常见研究设计的可执行模板（预测 / 生存 / 影像组学 / 调参）"),
    # 原「方案编排」直接返回 SolutionSpec 对象，网页只拿到字符串；改为落成方案文件
    Capability("solutions", "方案编排", "kunai_std.solutions.paperkit:compose",
               "按模板生成方案规格（*.solution.json，即论文的 Analysis plan）", ("pandas",)),
    Capability("solutions", "体检", "kunai_std.solutions.paperkit:lint_plan",
               "方案体检：列名 / 调用路径 / 依赖 / 缺校准与 DCA / 未划分先筛选", ("pandas",)),
    Capability("solutions", "执行", "kunai_std.solutions.paperkit:run_plan",
               "逐步执行：每步留痕、失败可续跑，已成功步骤默认跳过", ()),
    Capability("solutions", "汇总", "kunai_std.solutions.paperkit:plan_report",
               "运行汇总：步骤状态、产物清单、Methods 骨架（不含结果数字）", ("pandas",)),
    Capability("serving", "本地服务", "kunai_std.serving.server:make_server",
               "HTTP 接口：方案管理、逐步执行、运行记录与产物读取"),
    # 投稿交付四件套：都只读文件系统，不训练、不调模型
    Capability("serving", "env", "kunai_std.serving.repro:env_snapshot",
               "环境与版本快照（Python/包版本/GPU/代码版本）→ Methods 软件段",
               ("pandas",)),
    Capability("serving", "inventory", "kunai_std.serving.repro:inventory",
               "产物清单：图与表的尺寸/DPI/行列数 + 建议图号表号", ("matplotlib",)),
    Capability("serving", "precheck", "kunai_std.serving.repro:precheck",
               "投稿素材体检：dpi / 栏宽 / 文件命名 / 附表标识符",
               ("matplotlib",)),
    Capability("serving", "bundle", "kunai_std.serving.repro:bundle",
               "复现包：产物 + 参数 + 环境 + README 打成 zip", ("pandas",)),
    # ---------------- 原 G1–G13「缺口复现」 ----------------
    # 这 13 条曾经单独挂在 gap 线上，问题是医生不会去一个叫「缺口复现」的地方找工具：
    # 他要做自监督就进深度学习线，要做反卷积就进组学线。现已按技术归属拆到各行，
    # 说明前缀「缺口 Gx｜」保留来历，#/gaps 页面仍按缺口编号单独展示（数据源 gap_catalog）。
    Capability("dl", "g1_ssl", "kunai_std.gaps:g1",
               "缺口 G1｜自监督预训练（Q01）：SimCLR+EMA teacher，线性探测对照", ("torch",)),
    Capability("dl", "g2_report", "kunai_std.gaps:g2",
               "缺口 G2｜影像报告生成（Q02）：冻结编码器+注意力解码+幻觉闸门", ("torch",)),
    Capability("dl", "g3_diffusion", "kunai_std.gaps:g3",
               "缺口 G3｜条件扩散（Q03）：合成样本+下游增广增益", ("torch",)),
    Capability("kg", "g4_gnn", "kunai_std.gaps:g4",
               "缺口 G4｜GNN 冷启动（Q04）：R-GCN+inductive 切分+路径解释", ("torch",)),
    Capability("ml", "g5_fed", "kunai_std.gaps:g5",
               "缺口 G5｜联邦学习（Q05）：FedAvg/FedDG/GRACE+留一中心", ("numpy",)),
    Capability("omics", "g6_deconv", "kunai_std.gaps:g6",
               "缺口 G6｜bulk 反卷积（Q06）：NNLS/泊松IRLS/softmax，跨平台 PCC", ("numpy", "pandas")),
    Capability("drug", "g7_molgraph", "kunai_std.gaps:g7",
               "缺口 G7｜分子图（Q07）：D-MPNN-lite+骨架切分+校准", ("torch",)),
    Capability("llm", "g8_router", "kunai_std.gaps:g8",
               "缺口 G8｜可训练智能体（Q08）：冻结底座+门控路由+归因", ("torch",)),
    Capability("tcm", "g9_syndrome", "kunai_std.gaps:g9",
               "缺口 G9｜证候层级评测（Q09）：DCKA-lite+macro-F1+层级一致率", ("torch",)),
    Capability("tcm", "g10_tongue", "kunai_std.gaps:g10",
               "缺口 G10｜舌面三路融合（Q10）：注意力融合+区域归因+ICC", ("torch",)),
    Capability("radiomics", "g11_seg", "kunai_std.gaps:g11",
               "缺口 G11｜分割-组学一致性（Q11）：Dice+自动/人工掩膜 AUC 差", ("torch",)),
    Capability("dl", "g12_ddp", "kunai_std.gaps:g12",
               "缺口 G12｜DDP 等价性（Q12）：多进程对照+加速比", ("torch",)),
    Capability("stats", "g13_rct", "kunai_std.gaps:g13",
               "缺口 G13｜前瞻设计（Q13）：样本量+序贯边界+清单", ("scipy", "pandas")),
]


def by_line(line: str | None = None) -> list[Capability]:
    return [c for c in CAPABILITIES if line is None or c.line == line]


def find(name: str) -> Capability:
    for c in CAPABILITIES:
        if c.name == name:
            return c
    raise KeyError(f"未注册的能力：{name}（可用：{[c.name for c in CAPABILITIES]}）")


def find_entry(entry: str):
    """按 ``module:func`` 精确查能力（``find`` 是按中文名/动作名，会撞名：ml.train vs dl.train）。"""
    for c in CAPABILITIES:
        if c.entry == entry:
            return c
    return None


def summary() -> list[dict]:
    """供 ``kunai-std list`` 与门户使用。"""
    out = []
    for c in CAPABILITIES:
        ok, why = c.available()
        out.append({
            "line": c.line, "line_cn": LINES[c.line], "name": c.name,
            "desc": c.desc, "ready": ok, "detail": why,
        })
    return out
