"""分析工作台任务注册表（纯数据，无重依赖）。

这是「白名单执行」的单一事实来源：
- 每个任务登记真实的 packages 入口（entrypoints，仅文档与校验用）与适配器名（adapter）；
- worker 只按 ``task_id`` 从本表反查 adapter，再 ``importlib.import_module`` + ``getattr``
  定位到 ``app.analysis_adapters`` 中的适配函数；请求字段绝不携带 module/path/CLI。

任务分类：
- track = "stat"：8 个临床统计任务（复用 packages/medstat 真实实现）；
- track = "ml"  ：4 个机器学习任务（复用 packages/medml/zkey_algo 真实实现）；
- track = "tcm" ：5 个中医统计任务（复用 packages/medtcm 真实实现）。
"""

from __future__ import annotations

from typing import Any, Optional

# ---------------------------------------------------------------------------
# 参数 schema 辅助常量
# ---------------------------------------------------------------------------
NUM = "numeric"          # 数值型列
CAT = "categorical"      # 分类/二值列
ANY = "any"              # 任意列

# 参数 schema 字段：key / label / kind(column|columns|select|number) / required /
# dtypes(numeric|categorical|any) / options / default
TASKS: list[dict[str, Any]] = [
    # ------------------------------------------------------------------ 统计
    {
        "id": "descriptive",
        "label": "描述统计 + 正态性",
        "track": "stat",
        "compute": "cpu",
        "entrypoints": [
            "descriptive_normality.describe:continuous_summary",
            "descriptive_normality.describe:categorical_summary",
            "descriptive_normality.describe:plot_continuous_distributions",
            "descriptive_normality.normality:shapiro_test",
            "descriptive_normality.normality:qq_plot",
        ],
        "adapter": "run_descriptive",
        "param_schema": [
            {"key": "continuous_cols", "label": "连续变量", "kind": "columns", "dtypes": NUM, "required": False},
            {"key": "categorical_cols", "label": "分类变量", "kind": "columns", "dtypes": CAT, "required": False},
        ],
        "outputs": [{"kind": "table", "ext": ".xlsx"}, {"kind": "image", "ext": ".png"}],
        "desc": "连续变量描述统计（正态则 Mean±SD，否则中位数[IQR]）、分类变量频数、Shapiro 正态检验与 QQ 图。",
    },
    {
        "id": "table1",
        "label": "三线表 Table1",
        "track": "stat",
        "compute": "cpu",
        "entrypoints": ["three_line_table_generator:ThreeLineTableGenerator"],
        "adapter": "run_table1",
        "param_schema": [
            {"key": "group_col", "label": "分组变量", "kind": "column", "dtypes": CAT, "required": True},
            {"key": "continuous_cols", "label": "连续变量", "kind": "columns", "dtypes": NUM, "required": False},
            {"key": "categorical_cols", "label": "分类变量", "kind": "columns", "dtypes": CAT, "required": False},
        ],
        "outputs": [{"kind": "table", "ext": ".xlsx"}, {"kind": "image", "ext": ".png"}],
        "desc": "按分组变量生成规范三线表（Table 1），自动正态检验选 Mean±SD 或中位数[IQR]，并给出组间 P 值与分组分布图。",
    },
    {
        "id": "hypothesis",
        "label": "假设检验",
        "track": "stat",
        "compute": "cpu",
        "entrypoints": ["hypothesis_testing.hypothesis:run_all"],
        "adapter": "run_hypothesis",
        "param_schema": [
            {"key": "group_col", "label": "分组变量", "kind": "column", "dtypes": CAT, "required": True},
            {"key": "continuous_cols", "label": "连续变量", "kind": "columns", "dtypes": NUM, "required": False},
            {"key": "categorical_cols", "label": "分类变量", "kind": "columns", "dtypes": CAT, "required": False},
        ],
        "outputs": [{"kind": "table", "ext": ".xlsx"}, {"kind": "image", "ext": ".png"}],
        "desc": "自动选择 t 检验 / Welch t / Mann-Whitney U / ANOVA / Kruskal-Wallis / 卡方 / Fisher 精确检验，输出检验结果表与 P 值条形图。",
    },
    {
        "id": "logistic",
        "label": "逻辑回归 OR",
        "track": "stat",
        "compute": "cpu",
        "entrypoints": [
            "logistic_regression.univariate:fit",
            "logistic_regression.multivariate:fit",
            "logistic_regression.forest_plot:plot",
        ],
        "adapter": "run_logistic",
        "param_schema": [
            {"key": "outcome", "label": "结局变量", "kind": "column", "dtypes": CAT, "required": True},
            {"key": "features", "label": "自变量", "kind": "columns", "dtypes": ANY, "required": True},
        ],
        "outputs": [{"kind": "table", "ext": ".xlsx"}, {"kind": "image", "ext": ".png"}],
        "desc": "单因素 + 多因素逻辑回归，输出 OR(95%CI) 与 P 值表及森林图。分类自变量首类为参照（get_dummies drop_first）。",
    },
    {
        "id": "cox",
        "label": "Cox 回归 + 列线图",
        "track": "stat",
        "compute": "cpu",
        "entrypoints": [
            "cox_confounding.stepwise_models:fit_all",
            "models.nomogram:create_cox_nomogram",
            "models.nomogram:plot_nomogram",
        ],
        "adapter": "run_cox",
        "param_schema": [
            {"key": "duration", "label": "生存时间", "kind": "column", "dtypes": NUM, "required": True},
            {"key": "event", "label": "事件指示", "kind": "column", "dtypes": NUM, "required": True},
            {"key": "exposure", "label": "暴露变量", "kind": "column", "dtypes": NUM, "required": True},
            {"key": "covariates", "label": "协变量", "kind": "columns", "dtypes": NUM, "required": False},
        ],
        "outputs": [{"kind": "table", "ext": ".xlsx"}, {"kind": "image", "ext": ".png"}],
        "desc": "粗 HR → 校正 HR 的多模型 Cox 回归（HR 森林图）+ 列线图（Nomogram）。生存时间/事件/暴露/协变量均需数值列。",
    },
    {
        "id": "km",
        "label": "KM 生存曲线",
        "track": "stat",
        "compute": "cpu",
        "entrypoints": [
            "survival_analysis.km:fit_and_plot",
            "survival_analysis.logrank:test",
            "survival_analysis.km:median_survival",
        ],
        "adapter": "run_km",
        "param_schema": [
            {"key": "duration", "label": "生存时间", "kind": "column", "dtypes": NUM, "required": True},
            {"key": "event", "label": "事件指示", "kind": "column", "dtypes": NUM, "required": True},
            {"key": "group", "label": "分组变量", "kind": "column", "dtypes": CAT, "required": False},
        ],
        "outputs": [{"kind": "table", "ext": ".xlsx"}, {"kind": "image", "ext": ".png"}],
        "desc": "Kaplan-Meier 生存曲线 + Log-rank 检验 + 中位生存时间表。",
    },
    {
        "id": "psm",
        "label": "PSM 倾向匹配",
        "track": "stat",
        "compute": "cpu",
        "entrypoints": ["propensity_score_matching.balance:run_psm"],
        "adapter": "run_psm",
        "param_schema": [
            {"key": "treatment", "label": "处理变量", "kind": "column", "dtypes": NUM, "required": True},
            {"key": "covariates", "label": "协变量", "kind": "columns", "dtypes": NUM, "required": True},
            {"key": "caliper", "label": "卡钳值 caliper", "kind": "number", "required": False, "default": 0.2},
            {"key": "ratio", "label": "匹配比例 ratio", "kind": "number", "required": False, "default": 1},
        ],
        "outputs": [{"kind": "table", "ext": ".xlsx"}, {"kind": "image", "ext": ".png"}],
        "desc": "倾向评分 + 贪心最近邻匹配，输出匹配前后 SMD 对比表与 Love 图。",
    },
    {
        "id": "subgroup",
        "label": "亚组森林图",
        "track": "stat",
        "compute": "cpu",
        "entrypoints": [
            "subgroup_forest_plot.subgroup:subgroup_analysis",
            "subgroup_forest_plot.forest_plot:forest_plot",
        ],
        "adapter": "run_subgroup",
        "param_schema": [
            {"key": "outcome", "label": "结局变量", "kind": "column", "dtypes": NUM, "required": True},
            {"key": "treatment", "label": "暴露/治疗变量", "kind": "column", "dtypes": NUM, "required": True},
            {"key": "subgroup_var", "label": "亚组变量", "kind": "column", "dtypes": CAT, "required": True},
            {"key": "covariates", "label": "协变量", "kind": "columns", "dtypes": NUM, "required": False},
        ],
        "outputs": [{"kind": "table", "ext": ".xlsx"}, {"kind": "image", "ext": ".png"}],
        "desc": "按亚组分层拟合 treatment 的 logistic OR，含交互检验 P 值，输出亚组 OR 表与森林图（结局/处理需 0/1 数值列）。",
    },
    # ------------------------------------------------------------------ ML
    {
        "id": "ml_feature_select",
        "label": "特征筛选",
        "track": "ml",
        "compute": "cpu",
        "entrypoints": [
            "custom.components.comp1:lasso_cv_coefs",
            "custom.components.comp1:select_feature",
            "custom.components.comp1:analysis_features",
        ],
        "adapter": "run_ml_feature_select",
        "param_schema": [
            {"key": "label", "label": "标签列", "kind": "column", "dtypes": NUM, "required": True},
            {"key": "features", "label": "特征列", "kind": "columns", "dtypes": NUM, "required": True},
            {"key": "topn", "label": "保留特征数 topn", "kind": "number", "required": False, "default": 10},
            {"key": "threshold", "label": "相关系数阈值", "kind": "number", "required": False, "default": 0.9},
        ],
        "outputs": [{"kind": "table", "ext": ".xlsx"}, {"kind": "image", "ext": ".png"}],
        "desc": "LASSO 最优 alpha + 相关性去冗余 + 单变量 P 值分析，输出筛选结果表与特征重要性图。",
    },
    {
        "id": "ml_model",
        "label": "结构化建模",
        "track": "ml",
        "compute": "cpu",
        "entrypoints": [
            "custom.components.comp1:create_clf_model",
            "custom.components.comp1:split_dataset",
            "custom.components.comp1:normalize_df",
            "custom.components.comp1:fillna",
        ],
        "adapter": "run_ml_model",
        "param_schema": [
            {"key": "label", "label": "标签列", "kind": "column", "dtypes": NUM, "required": True},
            {"key": "features", "label": "特征列", "kind": "columns", "dtypes": NUM, "required": True},
            {"key": "models", "label": "算法", "kind": "select", "multiple": True,
             "options": ["LR", "RandomForest", "SVM", "XGBoost"], "default": ["LR", "RandomForest"]},
            {"key": "test_size", "label": "测试集比例", "kind": "number", "required": False, "default": 0.2},
            {"key": "random_state", "label": "随机种子", "kind": "number", "required": False, "default": 0},
        ],
        "outputs": [{"kind": "table", "ext": ".xlsx"}, {"kind": "image", "ext": ".png"}],
        "desc": "LR / RandomForest / SVM / XGBoost 多模型训练，输出模型性能对比表 + ROC 曲线 + 预测结果表。",
    },
    {
        "id": "ml_evaluate",
        "label": "模型评估",
        "track": "ml",
        "compute": "cpu",
        "entrypoints": [
            "custom.components.metrics:analysis_pred_binary",
            "custom.components.comp1:draw_roc",
            "custom.components.comp1:draw_calibration",
        ],
        "adapter": "run_ml_evaluate",
        "param_schema": [
            {"key": "label", "label": "标签列", "kind": "column", "dtypes": NUM, "required": True},
            {"key": "features", "label": "特征列", "kind": "columns", "dtypes": NUM, "required": True},
            {"key": "model", "label": "算法", "kind": "select", "required": True,
             "options": ["LR", "RandomForest", "SVM", "XGBoost"], "default": "RandomForest"},
        ],
        "outputs": [{"kind": "table", "ext": ".xlsx"}, {"kind": "image", "ext": ".png"}],
        "desc": "AUC(95%CI) / 灵敏度 / 特异度 / PPV / NPV / F1 等评估指标 + ROC 与校准曲线。",
    },
    {
        "id": "ml_interpretability",
        "label": "模型可解释性",
        "track": "ml",
        "compute": "cpu",
        "entrypoints": ["custom.components.comp1:plot_feature_importance"],
        "adapter": "run_ml_interpretability",
        "param_schema": [
            {"key": "label", "label": "标签列", "kind": "column", "dtypes": NUM, "required": True},
            {"key": "features", "label": "特征列", "kind": "columns", "dtypes": NUM, "required": True},
            {"key": "model", "label": "算法", "kind": "select", "required": True,
             "options": ["RandomForest", "XGBoost", "LR"], "default": "RandomForest"},
            {"key": "topn", "label": "展示特征数 topn", "kind": "number", "required": False, "default": 20},
        ],
        "outputs": [{"kind": "table", "ext": ".xlsx"}, {"kind": "image", "ext": ".png"}],
        "desc": "基于 RF/XGB 的 feature_importances_（或 LR 系数绝对值）输出特征重要性图与排序表。",
    },
    # ------------------------------------------------------------------ 中医统计
    {
        "id": "tcm_freq",
        "label": "中药频次统计",
        "track": "tcm",
        "compute": "cpu",
        "entrypoints": ["medtcm.herb_stats:herb_frequency"],
        "adapter": "run_tcm_freq",
        "param_schema": [
            {"key": "herb_col", "label": "中药列", "kind": "column", "dtypes": CAT, "required": True},
        ],
        "outputs": [{"kind": "table", "ext": ".xlsx"}, {"kind": "image", "ext": ".png"}],
        "desc": "对「方剂-中药」长表的中药列做标准化（正名聚合）后频次统计，输出降序频次表与柱状图。",
    },
    {
        "id": "tcm_property",
        "label": "四气·五味·归经统计",
        "track": "tcm",
        "compute": "cpu",
        "entrypoints": ["medtcm.herb_stats:property_distribution"],
        "adapter": "run_tcm_property",
        "param_schema": [
            {"key": "herb_col", "label": "中药列", "kind": "column", "dtypes": CAT, "required": True},
        ],
        "outputs": [{"kind": "table", "ext": ".xlsx"}, {"kind": "image", "ext": ".png"}],
        "desc": "关联 HERB 属性库，统计四气（饼图/雷达图）、五味（饼图/雷达图）、归经（雷达图/柱状图），多值正确展开计数。",
    },
    {
        "id": "tcm_effect",
        "label": "功效分类统计",
        "track": "tcm",
        "compute": "cpu",
        "entrypoints": ["medtcm.herb_stats:effect_distribution"],
        "adapter": "run_tcm_effect",
        "param_schema": [
            {"key": "herb_col", "label": "中药列", "kind": "column", "dtypes": CAT, "required": True},
        ],
        "outputs": [{"kind": "table", "ext": ".xlsx"}, {"kind": "image", "ext": ".png"}],
        "desc": "按 HERB 功效分类分组计数，输出功效分类柱状图/饼图与降序表。",
    },
    {
        "id": "tcm_assoc",
        "label": "关联规则 Apriori",
        "track": "tcm",
        "compute": "cpu",
        "entrypoints": ["medtcm.association:apriori_rules", "medtcm.association:cooccurrence_network"],
        "adapter": "run_tcm_assoc",
        "param_schema": [
            {"key": "formula_col", "label": "方剂/处方列", "kind": "column", "dtypes": CAT, "required": True},
            {"key": "herb_col", "label": "中药列", "kind": "column", "dtypes": CAT, "required": True},
            {"key": "min_support", "label": "最小支持度", "kind": "number", "required": False, "default": 0.1},
            {"key": "min_confidence", "label": "最小置信度", "kind": "number", "required": False, "default": 0.5},
        ],
        "outputs": [{"kind": "table", "ext": ".xlsx"}, {"kind": "image", "ext": ".png"}],
        "desc": "Apriori 关联规则（调 mlxtend，可设支持度/置信度），输出药对/药组（lift/confidence/support）与药物共现网络图。",
    },
    {
        "id": "tcm_cluster",
        "label": "药对聚类（树状图）",
        "track": "tcm",
        "compute": "cpu",
        "entrypoints": [
            "medtcm.cluster:hierarchical_cluster",
            "medtcm.cluster:plot_dendrogram",
            "medtcm.cluster:cooccurrence_cluster",
        ],
        "adapter": "run_tcm_cluster",
        "param_schema": [
            {"key": "formula_col", "label": "方剂/处方列", "kind": "column", "dtypes": CAT, "required": True},
            {"key": "herb_col", "label": "中药列", "kind": "column", "dtypes": CAT, "required": True},
            {"key": "method", "label": "聚类方法", "kind": "select", "required": False,
             "options": ["single", "average", "complete", "ward"], "default": "average"},
            {"key": "top_n", "label": "展示药味数", "kind": "number", "required": False, "default": 30},
        ],
        "outputs": [{"kind": "table", "ext": ".xlsx"}, {"kind": "image", "ext": ".png"}],
        "desc": "系统聚类（调 scipy，可设相关度/方法），输出核心组合（共现聚类）表与树状图。",
    },
]

# task_id -> adapter 函数名（worker 在 app.analysis_adapters 中按此名反查）
ADAPTERS: dict[str, str] = {t["id"]: t["adapter"] for t in TASKS}


def get_task(task_id: str) -> Optional[dict[str, Any]]:
    """按 task_id 返回任务定义（含内部 entrypoints/adapter），找不到返回 None。"""
    for t in TASKS:
        if t["id"] == task_id:
            return t
    return None


def list_tasks() -> list[dict[str, Any]]:
    """返回面向前端的任务定义（剔除内部 entrypoints/adapter 字段）。"""
    public_keys = ("id", "label", "track", "compute", "param_schema", "outputs", "desc")
    return [{k: t[k] for k in public_keys} for t in TASKS]
