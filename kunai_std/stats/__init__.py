"""临床统计（stats）：对齐 Zstats「风暴统计」22 项功能，全部本地可跑、可复现。

功能对照（左侧为网站菜单，右侧为本包入口）
----------------------------------------
| 网站菜单 | 入口 |
|----------|------|
| 信效度分析 | :func:`reliability` |
| 数据集合并 | :func:`merge_datasets` |
| 统计描述与正态性检验 | :func:`describe_data` |
| 一键生成规范三线表 | :func:`three_line_table` |
| 定量资料批量差异性分析 | :func:`batch_compare` |
| 基本假设检验方法 | :func:`hypothesis_test`（及各具体检验） |
| 临床试验差值分析 | :func:`change_analysis` |
| 相关与线性回归方法 | :func:`corr_matrix` / :func:`corr_test` / :func:`ols` |
| 线性回归控制混杂偏倚 | :func:`linear_adjusted` / :func:`adjust_models` |
| logistic 回归分析 | :func:`logit` |
| logistic 回归控制混杂偏倚 | :func:`logistic_adjusted` |
| 生存分析 | :func:`survival_analysis` |
| Cox 回归控制混杂偏倚 | :func:`cox_adjusted` |
| 倾向性得分匹配方法 | :func:`psm` |
| 临床预测模型 | :func:`prediction_model` |
| 亚组分析与森林图 | :func:`subgroup_analysis` |
| 线性趋势分析与 RCS 曲线 | :func:`linear_trend` / :func:`rcs_analysis` |
| 阈值效应分析 | :func:`threshold_analysis` |
| 中介分析 | :func:`mediation_analysis` |
| 在线样本量计算 | :func:`sample_size` |
| 率的标准化 | :func:`rate_standardization` |
| meta 分析 | :func:`meta_analysis` |

统一口径：任何函数都返回 :class:`~kunai_std.core.result.Result`，
产物落到 ``<out>/runs/<run_id>/``（tables / figures / metrics.json / summary.md）。
"""
from __future__ import annotations

from .adjust import (
    adjust_covariates,
    adjust_models,
    cox_adjusted,
    linear_adjusted,
    logistic_adjusted,
)
from .calibration import brier_survival, calibration_binary, calibration_survival, hosmer_lemeshow
from .cluster import ari, cluster_analysis, kmeans, pam, silhouette
from .compare import batch_compare, compare_groups, quant_compare
from .competing import competing_ph, cif_estimate, competing_risk, finegray_fit
from .correlation import corr_matrix, corr_test, scatter_correlation
from .dataops import (
    aggregate_by,
    crosstab,
    data_profile,
    dataops,
    frequency_table,
    reshape_long,
    reshape_wide,
)
from .describe import describe_data
from .diagnostic import (
    agreement,
    auc_compare,
    auc_compare_table,
    compare_auc_paired,
    diagnostic_test,
    roc_delong,
)
from .dimreduce import factor_analysis, pca_analysis
from .dimreduce import kmo_bartlett as kmo_bartlett_mv
from .discriminant import discriminant_analysis, lda_fit, qda_fit
from .forest import forest_from_table, forest_plot
from .hypothesis import (
    anova_test,
    chi_square_test,
    hypothesis_test,
    independent_test,
    mcnemar_test,
    one_sample_t,
    paired_test,
    variance_test,
)
from .km import curve_with_ci, km_analysis, median_with_ci, surv_ci
from .linear import ols
from .logistic import logit, logit_fit, predict_proba
from .logistic_reg import logistic_regression, ordinal_fit
from .mediation import mediation_analysis
from .merge import merge_datasets
from .meta import meta_analysis
from .missing import (
    detect_outliers,
    impute_and_pool,
    impute_mice,
    missing_report,
    missing_summary,
    pool_estimates,
)
from .meta_bias import meta_bias, meta_sensitivity
from .mixed import mixed_model
from .multimodel import multi_model_strategy
from .multinom import multinom, multinom_fit, predict_multinom
from .nma import network_meta, nma_from_arms
from .nomogram_plus import NomogramModel, nomogram_cox, nomogram_ex
from .nri_idi import nri_binary, nri_idi, nri_survival
from .penalized import penalized_regression
from .ph import cox_counting, cox_stratified, cox_timevarying, cox_zph, schoenfeld_residuals
from .poisson import poisson_regression
from .predflow import (
    compare_sets,
    cox_prediction_flow,
    fit_cox_prediction,
    fit_logistic_prediction,
    prediction_flow,
    split_dataset,
    train_screen,
    validate_cox_prediction,
    validate_prediction,
)
from .prediction import dca, nomogram, prediction_model
from .psm import psm
from .psm_flow import (
    cond_logit_fit,
    cox_cluster_robust,
    cox_frailty_fit,
    match_ps,
    psm_analysis,
    psm_km,
    psm_regression,
    psm_survival,
)
from .r_advanced import (
    r_calibration,
    r_dca,
    r_cfa_ordinal,
    r_clpm,
    r_cox_regression,
    r_finegray,
    r_glmm,
    r_iptw,
    r_logistic,
    r_lmm_kr,
    r_measurement_invariance,
    r_meta,
    r_nomogram,
    r_psm,
    r_psm_effect,
    r_mice_pool,
    r_survey_describe,
    r_survey_glm,
    r_table1,
)
from .ranks import dunn_test, multi_rank_test, wilcoxon_pairs
from .rates import multi_proportion_test, one_proportion_ci, two_proportion_test
from .reliability import cronbach_alpha, icc21, kmo_bartlett, reliability
from .samplesize import (
    case_control,
    correlation,
    cox_events,
    diagnostic_accuracy,
    noninferiority,
    one_mean,
    one_proportion,
    sample_size,
    two_means,
    two_proportions,
)
from .scale import cfa, efa, parallel_analysis, reverse_score, rotate_loadings, scale_analysis
from .standardize import rate_standardization
from .subgroup import subgroup_analysis
from .survey import survey_describe, survey_regression
from .survival import (
    cox_fit,
    cox_regression,
    km_curve,
    life_table,
    logrank,
    median_survival,
    nelson_aalen,
    survival_analysis,
)
from .survpred import c_index, risk_to_prob, survival_dca, survival_prediction, time_auc
from .table1 import table1
from .three_line import three_line_table
from .threshold import threshold_analysis
from .trajectory import trajectory_lcga
from .trend import linear_trend, rcs_analysis
from .trial import change_analysis, prepost_analysis
from .uni import uni_multivar
from .variable_selection import stepwise, univariate_screen, variable_selection
from .viz import viz

__all__ = [
    # 数据准备
    "merge_datasets", "describe_data", "three_line_table", "table1",
    # 差异比较
    "compare_groups", "batch_compare", "quant_compare", "uni_multivar", "mixed_model",
    "forest_plot", "forest_from_table",
    "prepost_analysis", "scatter_correlation", "km_analysis", "cox_regression",
    "surv_ci", "curve_with_ci", "median_with_ci",
    "cox_zph", "cox_timevarying", "cox_counting", "cox_stratified",
    "schoenfeld_residuals",
    "multi_model_strategy", "logistic_regression", "ordinal_fit", "adjust_covariates",
    "competing_ph", "psm_analysis", "psm_regression", "psm_survival", "psm_km", "match_ps",
    "cond_logit_fit", "cox_cluster_robust", "cox_frailty_fit",
    "hypothesis_test", "one_sample_t",
    "paired_test", "independent_test", "chi_square_test", "mcnemar_test",
    "variance_test", "anova_test", "change_analysis",
    # 关联与回归
    "corr_matrix", "corr_test", "ols", "logit", "logit_fit", "predict_proba",
    "adjust_models", "linear_adjusted", "logistic_adjusted", "cox_adjusted",
    # 生存与因果
    "survival_analysis", "km_curve", "logrank", "median_survival", "cox_fit",
    "psm", "subgroup_analysis", "trajectory_lcga", "linear_trend", "rcs_analysis",
    "threshold_analysis", "mediation_analysis",
    # 评价与汇总
    "prediction_model", "nomogram", "split_dataset", "compare_sets", "train_screen",
    "fit_logistic_prediction", "validate_prediction", "prediction_flow",
    "fit_cox_prediction", "validate_cox_prediction", "cox_prediction_flow", "reliability", "cronbach_alpha", "icc21", "kmo_bartlett",
    "sample_size", "two_proportions", "two_means", "one_proportion", "one_mean",
    "correlation", "case_control", "noninferiority", "cox_events", "diagnostic_accuracy",
    "rate_standardization", "one_proportion_ci", "two_proportion_test",
    "multi_proportion_test", "multi_rank_test", "dunn_test", "wilcoxon_pairs",
    "meta_analysis", "meta_bias", "meta_sensitivity",
    "survey_describe", "survey_regression",
    "r_survey_describe", "r_survey_glm", "r_mice_pool", "r_finegray", "r_iptw",
    "r_cfa_ordinal", "r_measurement_invariance", "r_clpm", "r_glmm", "r_lmm_kr",
    # 多分类与量表
    "multinom", "multinom_fit", "predict_multinom",
    "scale_analysis", "efa", "cfa", "parallel_analysis", "reverse_score", "rotate_loadings",
    # 预测模型评价扩展（Ch5–Ch14、Ch18）
    "calibration_binary", "calibration_survival", "hosmer_lemeshow", "brier_survival",
    "nri_binary", "nri_survival", "nri_idi",
    "competing_risk", "cif_estimate", "finegray_fit",
    "survival_prediction", "c_index", "time_auc", "survival_dca", "risk_to_prob",
    "network_meta", "nma_from_arms", "nomogram_ex", "nomogram_cox", "NomogramModel",
    # 回归与变量筛选（Ch2、Ch16、Ch17；R 书 Ch8）
    "penalized_regression", "variable_selection", "univariate_screen", "stepwise",
    "poisson_regression",
    # 多变量方法（R 书 Ch10–Ch13）
    "cluster_analysis", "kmeans", "pam", "silhouette", "ari",
    "discriminant_analysis", "lda_fit", "qda_fit",
    "pca_analysis", "factor_analysis", "kmo_bartlett_mv",
    "diagnostic_test", "roc_delong", "compare_auc_paired", "agreement",
    "auc_compare", "auc_compare_table",
    "auc_compare_table",
    # 数据准备与作图（R 书 Ch1–Ch4；Ch15）
    "missing_report", "missing_summary", "detect_outliers", "impute_mice",
    "impute_and_pool", "pool_estimates",
    "dataops", "data_profile", "frequency_table", "crosstab", "aggregate_by",
    "reshape_long", "reshape_wide", "viz",
    # 生存补充
    "nelson_aalen", "life_table",
]
