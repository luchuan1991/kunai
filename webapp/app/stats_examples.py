# -*- coding: utf-8 -*-
"""临床统计「示例数据 + 默认参数」登记表。

为什么要有这张表
----------------
91 个统计入口的参数语义差别很大：同样是 ``group``，在基线表里是分组变量，
在 Cox 里可能是分层因素；``time``/``event`` 只对生存分析有意义。前端把参数
渲染成下拉框之后，用户第一眼看到的是一排「（选择列）」，不知道该选什么，
于是"点开就能跑"变成"点开先猜"。

这张表给每个入口配一份**能直接跑通**的数据与参数组合：

* ``data``：相对仓库根的示例表（都在 ``data/stats/`` 下，模拟数据）；
* ``params``：按该入口的列语义填好的默认值（列名与示例表严格对应）。

前端 Runner 读到 ``example`` 后会自动选数据、回填表单；用户点「开始运行」
即可。后端 ``/api/caps/catalog`` 把这份登记原样带出，保证前后端看到的是
同一套示例，不会出现"前端默认填了 A 列、后端示例数据里没有 A 列"。

约定：只登记 ``line == "stats"`` 的入口；漏登记的会被
``tests/test_stats_examples.py`` 拦下，避免新增方法后悄悄退回"空白表单"。
"""
from __future__ import annotations

from typing import Any

MAIN = "data/stats/临床统计示例队列.csv"
REPEAT = "data/stats/重复测量示例.csv"
SCALE = "data/stats/量表条目示例.csv"
META = "data/stats/Meta分析示例.csv"
COMPETING = "data/stats/竞争风险示例.csv"
RATE = "data/stats/率标准化示例.csv"
SURVEY = "data/stats/复杂抽样示例.csv"
GBD = "data/stats/GBD示例.csv"
COUNTING = "data/stats/计数过程示例.csv"
PSM_MATCHED = "data/stats/PSM匹配后示例.csv"
TRAIN = "data/stats/训练集示例.csv"
VALID = "data/stats/验证集示例.csv"
SPLIT = "data/stats/拆分后示例.csv"
MERGE_B = "data/stats/合并表示例B.csv"
FOREST_TABLE = "data/stats/森林图数据示例.csv"
THREE_LINE = "data/stats/三线表数据示例.csv"

ITEMS12 = [f"Q{i}" for i in range(1, 13)]
REVERSE = ["Q6", "Q11"]
# 三个潜在因子的真实结构：生成脚本按条目序号 mod 3 归因子（Q1/Q4/Q7/Q10、Q2/Q5/Q8/Q11、
# Q3/Q6/Q9/Q12）。示例结构必须与数据一致，否则 CFA 会给出 CFI≈0.5 的"模型不拟合"，
# 让用户误以为是方法坏了。
CFA_STRUCT = "F1:Q1,Q4,Q7,Q10|F2:Q2,Q5,Q8,Q11|F3:Q3,Q6,Q9,Q12"


def _e(_data: str | None, _data2: str | None = None, **params: Any) -> dict:
    return {"data": _data, "data2": _data2, "params": params}


#: entry → {data, params}
STATS_EXAMPLES: dict[str, dict] = {
    # ---------------- 描述与检验 ----------------
    "kunai_std.stats.describe:describe_data": _e(
        MAIN, by="组别", vars=["年龄", "BMI", "C反应蛋白", "甘油三酯"],
        plot=True, max_plots=4, plots="hist,box,qq", n_sim=200),
    "kunai_std.stats.table1:table1": _e(
        MAIN, by="组别",
        vars=["年龄", "BMI", "收缩压", "C反应蛋白", "血红蛋白", "性别", "吸烟"]),
    "kunai_std.stats.three_line:three_line_table": _e(
        None, data=THREE_LINE, title="表1 两组基线特征比较",
        note="连续变量以均数±标准差或中位数（四分位数）表示；分类变量以 n(%) 表示。",
        basename="表1_基线特征"),
    "kunai_std.stats.hypothesis:hypothesis_test": _e(
        MAIN, kind="t2", y="收缩压", group="组别"),
    "kunai_std.stats.correlation:corr_matrix": _e(
        MAIN, cols=["年龄", "BMI", "收缩压", "C反应蛋白", "eGFR", "白蛋白"],
        method="pearson", heatmap=True),
    "kunai_std.stats.survival:life_table_report": _e(
        MAIN, time="随访月", event="事件", bins=6),

    # ---------------- 差异检验 ----------------
    "kunai_std.stats.compare:quant_compare": _e(
        MAIN, vars=["年龄", "BMI", "收缩压", "C反应蛋白"], group="组别",
        normality="test", export="word"),
    "kunai_std.stats.compare:batch_compare": _e(
        MAIN, by="组别", vars=["年龄", "BMI", "收缩压", "C反应蛋白", "eGFR", "性别"],
        correct="fdr", report="full", export="word"),
    "kunai_std.stats.trial:change_analysis": _e(
        MAIN, group="组别", endpoint="随访值", baseline=["基线值"],
        responder=10, better="lower"),
    "kunai_std.stats.trial:prepost_analysis": _e(
        MAIN, baseline=["基线值", "基线2"], followup=["随访值", "随访2"],
        group="组别", normality="auto"),
    "kunai_std.stats.diagnostic:agreement": _e(MAIN, test1="检测A", test2="检测B"),
    "kunai_std.stats.ranks:multi_rank_test": _e(
        MAIN, group="肿瘤分期", vars=["C反应蛋白", "eGFR", "年龄"],
        posthoc_method="dunn"),

    # ---------------- 回归模型 ----------------
    "kunai_std.stats.linear:ols": _e(
        MAIN, y="收缩压", xs=["年龄", "BMI", "C反应蛋白"], categorical=["性别"]),
    "kunai_std.stats.adjust:linear_adjusted": _e(
        MAIN, y="收缩压", exposure="炎症指数",
        confounders=["年龄", "BMI", "性别"], trend=True),
    "kunai_std.stats.logistic:logit": _e(
        MAIN, y="事件", xs=["年龄", "BMI", "C反应蛋白"], categorical=["性别"]),
    "kunai_std.stats.adjust:logistic_adjusted": _e(
        MAIN, y="事件", exposure="炎症指数",
        confounders=["年龄", "BMI", "性别"], trend=True),
    "kunai_std.stats.logistic_reg:logistic_regression": _e(
        MAIN, y="事件", candidates=["年龄", "BMI", "炎症指数", "性别"],
        regression_type="binary"),
    "kunai_std.stats:multinom": _e(
        MAIN, y="病理类型", xs=["年龄", "炎症指数", "性别"]),
    "kunai_std.stats.poisson:poisson_regression": _e(
        MAIN, y="发作次数", xs=["年龄", "组别", "炎症指数"], offset="随访月"),
    "kunai_std.stats.adjust:adjust_covariates": _e(
        MAIN, y="事件", exposure="组别",
        covariates=["年龄", "性别", "BMI"], family="logistic"),
    "kunai_std.stats.multimodel:multi_model_strategy": _e(
        MAIN, y="收缩压", exposure="炎症指数",
        models="年龄,性别|年龄,性别,BMI,C反应蛋白", family="linear"),
    "kunai_std.stats.uni:uni_multivar": _e(
        MAIN, y="事件", candidates=["年龄", "BMI", "C反应蛋白", "性别", "用药", "肿瘤分期"],
        family="logistic"),

    # ---------------- 生存分析 ----------------
    "kunai_std.stats.survival:survival_analysis": _e(
        MAIN, time="随访月", event="事件", group="组别", covariates=["年龄"]),
    "kunai_std.stats.survival:cox_regression": _e(
        MAIN, time="随访月", event="事件",
        candidates=["年龄", "性别", "组别", "C反应蛋白"]),
    "kunai_std.stats.adjust:cox_adjusted": _e(
        MAIN, time="随访月", event="事件", exposure="炎症指数",
        confounders=["年龄", "性别", "BMI"], trend=True),
    "kunai_std.stats.km:km_analysis": _e(
        MAIN, time="随访月", event="事件", group="组别",
        risk_table=True, p_value=True),
    "kunai_std.stats.ph:cox_zph": _e(
        MAIN, time="随访月", event="事件", xs=["年龄", "组别", "C反应蛋白"]),
    "kunai_std.stats.ph:cox_timevarying": _e(
        MAIN, time="随访月", event="事件", xs=["组别"], tt="log"),
    "kunai_std.stats.ph:cox_stratified": _e(
        MAIN, time="随访月", event="事件", strata="中心", xs=["年龄", "组别"]),
    "kunai_std.stats.ph:cox_counting": _e(
        COUNTING, start="起始月", stop="终止月", event="事件",
        xs=["组别", "年龄", "用药"], id_col="编号"),
    "kunai_std.stats.competing:competing_ph": _e(
        COMPETING, time="随访月", event="结局", xs=["年龄", "组别"], cause=1),
    "kunai_std.stats.competing:competing_risk": _e(
        COMPETING, time="随访月", status="结局", group="组别", cause=1,
        covariates=["年龄", "性别"], categorical=["性别"]),
    "kunai_std.stats.psm_flow:psm_km": _e(
        MAIN, time="随访月", event="事件", treat="用药",
        covariates=["年龄", "BMI", "C反应蛋白"], dataset="both", caliper=0.05),

    # ---------------- 效应修饰 ----------------
    "kunai_std.stats.subgroup:subgroup_analysis": _e(
        MAIN, outcome="事件", exposure="组别",
        subgroups=["性别", "肿瘤分期", "高血压史", "中心"], family="logistic"),
    "kunai_std.stats.trend:rcs_analysis": _e(
        MAIN, outcome="事件", exposure="年龄", family="logistic", knots="4",
        covariates=["性别", "BMI"], plot=True),
    "kunai_std.stats.trend:linear_trend": _e(
        MAIN, outcome="事件", exposure="等级暴露", family="logistic",
        scores="1,2,3,4", covariates=["年龄", "性别"], categorical=["等级暴露"]),
    "kunai_std.stats.threshold:threshold_analysis": _e(
        MAIN, outcome="事件", exposure="年龄", family="logistic",
        breakpoints="55,65,75", n_boot=200),
    "kunai_std.stats.mediation:mediation_analysis": _e(
        MAIN, exposure="组别", mediator="炎症指数", outcome="事件",
        covariates=["年龄", "性别"], family="logistic", n_boot=300),

    # ---------------- 倾向性评分 ----------------
    # 协变量取"年龄 + BMI + C反应蛋白"：示例里用药由 BMI 驱动，这三项匹配后
    # SMD 全部 <0.1，能演示"匹配成功"的样子；换成年纪+血压+性别会残留 0.17
    # 的不均衡，用户一跑就看到"匹配后仍不平衡"的警告，误以为方法坏了
    "kunai_std.stats.psm:psm": _e(
        MAIN, treat="用药", covariates=["年龄", "BMI", "C反应蛋白"],
        caliper=0.05, ratio=1, plot=True),
    "kunai_std.stats.psm_flow:psm_analysis": _e(
        MAIN, treat="用药", covariates=["年龄", "BMI", "C反应蛋白"],
        normal=["年龄", "BMI"], skewed=["C反应蛋白"], caliper=0.05),
    "kunai_std.stats.psm_flow:psm_regression": _e(
        MAIN, y="事件", matched=PSM_MATCHED,
        xs=["年龄", "BMI", "炎症指数"], kind="logistic"),
    "kunai_std.stats.psm_flow:psm_survival": _e(
        MAIN, time="随访月", event="事件", matched=PSM_MATCHED,
        xs=["年龄", "炎症指数"], kind="cox"),

    # ---------------- 预测模型 ----------------
    "kunai_std.stats.prediction:prediction_model": _e(
        MAIN, y="事件", prob="预测概率"),
    "kunai_std.stats.prediction:nomogram": _e(
        MAIN, y="事件", xs=["年龄", "BMI", "C反应蛋白", "炎症指数"],
        categorical=["性别"]),
    "kunai_std.stats.nomogram_plus:nomogram_ex": _e(
        MAIN, y="事件", xs=["年龄", "BMI", "C反应蛋白", "炎症指数"],
        categorical=["性别"]),
    "kunai_std.stats.nomogram_plus:nomogram_cox": _e(
        MAIN, time="随访月", event="事件", xs=["年龄", "C反应蛋白", "组别"],
        times="12,36,60"),
    "kunai_std.stats.prediction:dca": _e(
        MAIN, outcome="事件", models=["预测概率", "预测概率2"]),
    "kunai_std.stats.nri_idi:nri_idi": _e(
        MAIN, y="事件", p_old="预测概率", p_new="预测概率2"),
    "kunai_std.stats.predflow:split_dataset": _e(
        MAIN, strata="事件", outcome="事件", ratio=0.7, split_col="数据集", seed=2026),
    "kunai_std.stats.predflow:compare_sets": _e(
        SPLIT, split_col="数据集", vars=["年龄", "BMI", "收缩压", "C反应蛋白"],
        nonnormal=["C反应蛋白"]),
    "kunai_std.stats.predflow:train_screen": _e(
        MAIN, y="事件", xs=["年龄", "BMI", "C反应蛋白", "性别", "用药", "肿瘤分期"],
        p_enter=0.1),
    "kunai_std.stats.predflow:fit_logistic_prediction": _e(
        MAIN, y="事件", xs=["年龄", "BMI", "C反应蛋白", "性别"],
        categorical=["性别"]),
    "kunai_std.stats.predflow:validate_prediction": _e(
        TRAIN, y="事件", train=TRAIN, valid=VALID,
        xs=["年龄", "BMI", "C反应蛋白", "性别"]),
    "kunai_std.stats.predflow:prediction_flow": _e(
        MAIN, y="事件", xs=["年龄", "BMI", "C反应蛋白", "性别", "用药"],
        strata="事件", ratio=0.7, seed=2026),
    "kunai_std.stats.predflow:fit_cox_prediction": _e(
        MAIN, time="随访月", event="事件", xs=["年龄", "C反应蛋白", "组别"],
        times="12,36,60"),
    "kunai_std.stats.predflow:cox_prediction_flow": _e(
        MAIN, time="随访月", event="事件",
        xs=["年龄", "C反应蛋白", "组别", "性别"], strata="事件",
        ratio=0.7, times="12,36"),

    # ---------------- 评价与验证 ----------------
    "kunai_std.stats.calibration:calibration_binary": _e(
        MAIN, y="事件", p="预测概率"),
    "kunai_std.stats.diagnostic:diagnostic_test": _e(
        MAIN, gold="金标准", test="检验指标"),
    "kunai_std.stats.diagnostic:auc_compare": _e(
        MAIN, outcome="事件", reference="预测概率",
        models=["预测概率", "预测概率2"]),
    "kunai_std.stats.survpred:survival_prediction": _e(
        MAIN, time="随访月", event="事件", risk="风险评分", horizon=36),
    "kunai_std.stats.internal_validation:bootstrap_optimism": _e(
        MAIN, y="事件", xs=["年龄", "BMI", "C反应蛋白"], n_boot=200),
    "kunai_std.adapters:cox_pred_val": _e(
        TRAIN, VALID, time="随访月", event="事件", xs=["年龄", "C反应蛋白", "组别"],
        times="12,36"),

    # ---------------- 特征工程 / 降维 ----------------
    "kunai_std.stats.penalized:penalized_regression": _e(
        MAIN, y="事件",
        xs=["年龄", "BMI", "C反应蛋白", "炎症指数", "eGFR", "白蛋白", "尿酸"],
        family="binomial"),
    "kunai_std.stats.variable_selection:variable_selection": _e(
        MAIN, y="事件",
        xs=["年龄", "BMI", "C反应蛋白", "炎症指数", "eGFR", "白蛋白", "尿酸"],
        family="logistic", direction="forward"),
    "kunai_std.stats.dimreduce:pca_analysis": _e(
        MAIN, vars=["年龄", "BMI", "收缩压", "C反应蛋白", "eGFR", "白蛋白", "尿酸"],
        n_components=3),

    # ---------------- 量表与降维 ----------------
    "kunai_std.stats:scale_analysis": _e(
        SCALE, items=ITEMS12, reverse=REVERSE, n_factors=3,
        rotation="oblimin", cfa_factors=3),
    "kunai_std.stats.reliability:reliability": _e(
        SCALE, items=ITEMS12, reverse=REVERSE),
    "kunai_std.stats.r_advanced:r_cfa_ordinal": _e(
        SCALE, items=ITEMS12, structure=CFA_STRUCT, ordinal=True),
    "kunai_std.stats.r_advanced:r_table1": _e(
        MAIN, by="组别",
        vars=["年龄", "BMI", "收缩压", "C反应蛋白", "血红蛋白", "性别", "吸烟"],
        categorical=["性别", "吸烟"]),
    # R 方法集（survey / mice / cmprsk / WeightIt / lme4）：示例与前面 Python 版同源，
    # 便于在同一张表上对照两种引擎的结果
    "kunai_std.stats.r_advanced:r_survey_describe": _e(
        SURVEY, vars=["年龄", "BMI", "结局"], weight="抽样权重",
        strata="分层", psu="PSU", by="性别"),
    "kunai_std.stats.r_advanced:r_survey_glm": _e(
        SURVEY, y="结局", xs=["年龄", "性别", "BMI"], weight="抽样权重",
        strata="分层", psu="PSU", family="logistic"),
    "kunai_std.stats.r_advanced:r_mice_pool": _e(
        MAIN, y="事件", xs=["年龄", "BMI", "C反应蛋白", "白蛋白"],
        m=5, family="logistic"),
    "kunai_std.stats.r_advanced:r_finegray": _e(
        COMPETING, time="随访月", event="结局", xs=["年龄", "性别"], cause=1),
    "kunai_std.stats.r_advanced:r_cox_regression": _e(
        MAIN, time="随访月", event="事件", xs=["年龄", "组别", "C反应蛋白"]),
    "kunai_std.stats.r_advanced:r_iptw": _e(
        MAIN, treat="用药", outcome="事件",
        covariates=["年龄", "BMI", "收缩压", "性别"], estimand="ATE"),
    "kunai_std.stats.r_advanced:r_psm": _e(
        MAIN, treat="用药", covariates=["年龄", "BMI", "C反应蛋白"],
        ratio=1, caliper=0.2, method="nearest"),
    "kunai_std.stats.r_advanced:r_psm_effect": _e(
        MAIN, treat="用药", covariates=["年龄", "BMI", "C反应蛋白"],
        outcome="事件", ratio=1, caliper=0.2, method="nearest"),
    "kunai_std.stats.r_advanced:r_glmm": _e(
        MAIN, y="发作次数", group="中心", fixed=["年龄", "组别"], family="poisson"),
    "kunai_std.stats.r_advanced:r_logistic": _e(
        MAIN, y="事件", xs=["年龄", "BMI", "C反应蛋白"], firth=False),
    "kunai_std.stats.r_advanced:r_meta": _e(
        META, yi="效应量", se="标准误", study="研究", method="REML"),
    "kunai_std.stats.r_advanced:r_nomogram": _e(
        MAIN, y="事件", xs=["年龄", "BMI", "C反应蛋白", "炎症指数"]),
    "kunai_std.stats.r_advanced:r_calibration": _e(
        MAIN, y="事件", xs=["年龄", "BMI", "C反应蛋白", "炎症指数"], B=100),
    "kunai_std.stats.r_advanced:r_dca": _e(
        MAIN, y="事件", xs=["年龄", "BMI", "C反应蛋白"], thresholds="0.01,0.99,0.01"),
    "kunai_std.stats.cluster:cluster_analysis": _e(
        MAIN, vars=["年龄", "BMI", "C反应蛋白", "eGFR", "白蛋白", "尿酸"],
        k=3, label="组别"),
    "kunai_std.stats.discriminant:discriminant_analysis": _e(
        MAIN, y="组别", xs=["年龄", "BMI", "C反应蛋白", "eGFR"], method="lda"),

    # ---------------- 数据处理 ----------------
    "kunai_std.stats.missing:missing_report": _e(
        MAIN, cols=["年龄", "BMI", "C反应蛋白", "白蛋白", "尿酸", "糖化血红蛋白"]),
    "kunai_std.stats.missing:impute_and_pool": _e(
        MAIN, y="事件", xs=["年龄", "BMI", "C反应蛋白", "白蛋白", "尿酸"],
        m=5, family="binomial"),
    "kunai_std.stats.missing:detect_outliers": _e(
        MAIN, cols=["C反应蛋白", "甘油三酯", "年龄"], method="boxplot"),
    "kunai_std.stats.missing:winsorize_report": _e(
        MAIN, cols=["C反应蛋白", "甘油三酯"], limits="0.01,0.99"),
    "kunai_std.stats.dataops:dataops": _e(
        MAIN, action="crosstab", col="肿瘤分期", by="组别", percent="row"),
    "kunai_std.adapters:stats_merge": _e(
        MAIN, MERGE_B, on="编号", how="left"),

    # ---------------- 统计图 ----------------
    "kunai_std.stats.viz:viz": _e(MAIN, kind="box", x="组别", y="收缩压"),
    "kunai_std.stats.correlation:scatter_correlation": _e(
        MAIN, x="年龄", y="收缩压", method="pearson", trend=True, compute_r=True),
    "kunai_std.stats.forest:forest_plot_report": _e(
        MAIN, rows=FOREST_TABLE, unit="HR", label="森林图_多因素",
        marker="s", log_scale=True),

    # ---------------- 率与标准化 ----------------
    "kunai_std.stats.rates:one_proportion_ci": _e(
        MAIN, var="金标准", level="1", method="wilson"),
    "kunai_std.stats.standardize:rate_standardization": _e(
        RATE, cases="病例数", population="人口数", strata="年龄组",
        group="分组", method="both"),
    "kunai_std.stats.survey:survey_regression": _e(
        SURVEY, y="结局", weight="抽样权重", xs=["年龄", "性别", "BMI"],
        strata="分层", psu="PSU", family="logistic"),

    # ---------------- Meta 分析 ----------------
    "kunai_std.stats.meta:meta_analysis": _e(
        META, study="研究", effect="效应量", se="标准误", measure="OR", model="random"),
    "kunai_std.stats.meta_bias:meta_bias": _e(
        META, study="研究", effect="效应量", se="标准误", measure="OR", model="random"),
    "kunai_std.stats.meta_bias:meta_sensitivity": _e(
        META, study="研究", effect="效应量", se="标准误",
        subgroup="亚组", measure="OR", model="random"),
    "kunai_std.stats.nma:network_meta": _e(
        META, study="研究", treat1="治疗A", treat2="治疗B",
        effect="效应量", se="标准误", measure="OR", reference="A"),

    # ---------------- 样本量 / 公共数据库 / 试验设计 ----------------
    "kunai_std.stats.samplesize:sample_size": _e(
        None, kind="means", delta=5, sd=12, power=0.8, alpha=0.05),
    "kunai_std.datasets.public:gbd_read": _e(None, path=GBD),
    "kunai_std.gaps:g13": _e(
        None, auc=0.78, prevalence=0.3, looks=3, half_width=0.05),

    # ---------------- 纵向与轨迹 ----------------
    "kunai_std.stats.mixed:mixed_model": _e(
        REPEAT, y="测量值", group="编号", fixed=["时点", "组别", "年龄"], slope="时点"),
    "kunai_std.stats.trajectory:trajectory_lcga": _e(
        REPEAT, y="测量值", time="时点", subject="编号", k_range="2,4", degree=1),
}
