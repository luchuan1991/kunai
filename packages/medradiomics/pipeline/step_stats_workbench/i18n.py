"""Bilingual (zh / en) label registry for every rendered table.

One analysis result, two renderings. Nothing in the analysis modules is allowed
to hard-code a display string: they emit stable keys, and the DOCX renderer
resolves the keys through this table. That keeps 中文期刊 and SCI output from
drifting apart.
"""

from __future__ import annotations

from typing import Dict


LANGUAGES = ("zh", "en")
DEFAULT_LANGUAGE = "zh"

_LABELS = {
    # --- generic table furniture -------------------------------------------------
    "characteristic": {"zh": "变量", "en": "Characteristic"},
    "overall": {"zh": "总体", "en": "Overall"},
    "missing": {"zh": "缺失", "en": "Missing"},
    "statistic": {"zh": "统计量", "en": "Statistic"},
    "method": {"zh": "统计方法", "en": "Method"},
    "p_value": {"zh": "P 值", "en": "P value"},
    "p_adjusted": {"zh": "校正 P 值", "en": "Adjusted P"},
    "smd": {"zh": "标准化均数差", "en": "SMD"},
    "n_fmt": {"zh": "（n = {n}）", "en": " (n = {n})"},
    "variable_1": {"zh": "变量 1", "en": "Variable 1"},
    "variable_2": {"zh": "变量 2", "en": "Variable 2"},
    "coefficient": {"zh": "相关系数", "en": "Coefficient"},
    "ci95": {"zh": "95% CI", "en": "95% CI"},
    "n_used": {"zh": "有效样本", "en": "n"},
    # --- table titles -------------------------------------------------------------
    "title_table_one": {
        "zh": "表 1  研究人群基线特征",
        "en": "Table 1  Baseline characteristics of the study population",
    },
    "title_table_one_grouped": {
        "zh": "表 1  按 {group} 分组的基线特征比较",
        "en": "Table 1  Baseline characteristics stratified by {group}",
    },
    "title_correlation": {
        "zh": "表 2  变量相关性分析",
        "en": "Table 2  Correlation analysis of candidate variables",
    },
    "title_correlation_target": {
        "zh": "表 2  各变量与 {target} 的相关性",
        "en": "Table 2  Correlation of each variable with {target}",
    },
    "title_regression": {
        "zh": "表 3  {outcome} 的单因素与多因素 {model}分析",
        "en": "Table 3  Univariable and multivariable {model} analysis for {outcome}",
    },
    "title_quality": {
        "zh": "表 0  数据质量核查",
        "en": "Table 0  Data quality assessment",
    },
    # --- regression column headers ------------------------------------------------
    "univariable": {"zh": "单因素分析", "en": "Univariable analysis"},
    "multivariable": {"zh": "多因素分析", "en": "Multivariable analysis"},
    "effect_or": {"zh": "OR (95% CI)", "en": "OR (95% CI)"},
    "effect_hr": {"zh": "HR (95% CI)", "en": "HR (95% CI)"},
    "effect_beta": {"zh": "β (95% CI)", "en": "β (95% CI)"},
    "reference": {"zh": "参照", "en": "Reference"},
    "model_logistic": {"zh": "Logistic 回归", "en": "logistic regression"},
    "model_cox": {"zh": "Cox 回归", "en": "Cox regression"},
    "model_linear": {"zh": "线性回归", "en": "linear regression"},
    # --- quality table ------------------------------------------------------------
    "variable": {"zh": "变量", "en": "Variable"},
    "var_type": {"zh": "变量类型", "en": "Type"},
    "missing_rate": {"zh": "缺失率", "en": "Missing (%)"},
    "n_unique": {"zh": "取值个数", "en": "Distinct values"},
    "outliers": {"zh": "离群值", "en": "Outliers"},
    "vif": {"zh": "方差膨胀因子", "en": "VIF"},
    "quality_flag": {"zh": "提示", "en": "Flag"},
    # --- variable type names ------------------------------------------------------
    "type_continuous": {"zh": "连续变量", "en": "Continuous"},
    "type_binary": {"zh": "二分类变量", "en": "Binary"},
    "type_ordinal": {"zh": "有序分类变量", "en": "Ordinal"},
    "type_nominal": {"zh": "无序分类变量", "en": "Nominal"},
    "type_constant": {"zh": "常量", "en": "Constant"},
    "type_identifier": {"zh": "标识列", "en": "Identifier"},
    "type_datetime": {"zh": "日期", "en": "Datetime"},
    "type_text": {"zh": "自由文本", "en": "Free text"},
    "type_empty": {"zh": "全空", "en": "Empty"},
    # --- statistical test names ---------------------------------------------------
    "test_t": {"zh": "独立样本 t 检验", "en": "Independent t test"},
    "test_welch": {"zh": "Welch t 检验", "en": "Welch t test"},
    "test_mannwhitney": {"zh": "Mann-Whitney U 检验", "en": "Mann-Whitney U test"},
    "test_anova": {"zh": "单因素方差分析", "en": "One-way ANOVA"},
    "test_kruskal": {"zh": "Kruskal-Wallis H 检验", "en": "Kruskal-Wallis H test"},
    "test_chi2": {"zh": "Pearson 卡方检验", "en": "Pearson chi-square test"},
    "test_chi2_yates": {"zh": "连续性校正卡方检验", "en": "Chi-square test with continuity correction"},
    "test_fisher": {"zh": "Fisher 确切概率法", "en": "Fisher exact test"},
    "test_pearson": {"zh": "Pearson 相关", "en": "Pearson correlation"},
    "test_spearman": {"zh": "Spearman 相关", "en": "Spearman correlation"},
    "test_kendall": {"zh": "Kendall tau-b 相关", "en": "Kendall tau-b correlation"},
    "test_pointbiserial": {"zh": "点二列相关", "en": "Point-biserial correlation"},
    "test_cramersv": {"zh": "Cramér's V", "en": "Cramér's V"},
    "test_eta": {"zh": "相关比 η（Kruskal-Wallis）", "en": "Correlation ratio η (Kruskal-Wallis)"},
    "test_none": {"zh": "未做检验", "en": "Not tested"},
    # --- descriptive statistic forms ----------------------------------------------
    "desc_mean_sd": {"zh": "均数 ± 标准差", "en": "Mean ± SD"},
    "desc_median_iqr": {"zh": "中位数 [P25, P75]", "en": "Median [IQR]"},
    "desc_count_pct": {"zh": "例数 (%)", "en": "n (%)"},
    # --- footnotes ------------------------------------------------------------------
    "foot_continuous": {
        "zh": "连续变量根据 Shapiro-Wilk 正态性检验结果，服从正态分布者以均数 ± 标准差表示，否则以中位数 [P25, P75] 表示。",
        "en": "Continuous variables are presented as mean ± SD when the Shapiro-Wilk test supported normality, and as median [IQR] otherwise.",
    },
    "foot_categorical": {
        "zh": "分类变量以例数 (%) 表示。",
        "en": "Categorical variables are presented as n (%).",
    },
    "foot_test_choice": {
        "zh": "组间比较方法由变量类型、正态性与理论频数自动选择，见「统计方法」列。",
        "en": "The between-group test was selected automatically from variable type, normality and expected cell counts; see the Method column.",
    },
    "foot_fdr": {
        "zh": "校正 P 值采用 Benjamini-Hochberg 法控制错误发现率。",
        "en": "Adjusted P values were obtained with the Benjamini-Hochberg false discovery rate procedure.",
    },
    "foot_multivariable": {
        "zh": "多因素模型纳入单因素分析中 P < {threshold} 的变量。",
        "en": "The multivariable model included variables with P < {threshold} in the univariable analysis.",
    },
    "foot_multivariable_manual": {
        "zh": "多因素模型纳入变量由使用者指定。",
        "en": "Variables entered into the multivariable model were specified by the user.",
    },
    "foot_significance": {
        "zh": "P < 0.05 认为差异有统计学意义。",
        "en": "A two-sided P < 0.05 was considered statistically significant.",
    },
    "foot_abbrev_or": {
        "zh": "OR，比值比；CI，置信区间。",
        "en": "OR, odds ratio; CI, confidence interval.",
    },
    "foot_abbrev_hr": {
        "zh": "HR，风险比；CI，置信区间。",
        "en": "HR, hazard ratio; CI, confidence interval.",
    },
    "foot_quality": {
        "zh": "离群值按 1.5 倍四分位距规则计数；方差膨胀因子仅对连续变量计算，VIF > 5 提示共线性。",
        "en": "Outliers were counted with the 1.5 x IQR rule; the variance inflation factor was computed for continuous variables only, and VIF > 5 indicates collinearity.",
    },
}


def label(key: str, language: str = DEFAULT_LANGUAGE, **fields: object) -> str:
    """Resolve a label key for the requested language.

    Unknown keys degrade to the key itself rather than raising, so a missing
    translation never takes down an analysis run that already produced numbers.
    """

    language = language if language in LANGUAGES else DEFAULT_LANGUAGE
    entry = _LABELS.get(key)
    if not isinstance(entry, dict):
        return str(key)
    text = str(entry.get(language, entry.get(DEFAULT_LANGUAGE, key)))
    if fields:
        try:
            return text.format(**fields)
        except (KeyError, IndexError, ValueError):
            return text
    return text


def label_map(language: str = DEFAULT_LANGUAGE) -> Dict[str, str]:
    return dict((key, label(key, language)) for key in _LABELS)


__all__ = ["DEFAULT_LANGUAGE", "LANGUAGES", "label", "label_map"]
