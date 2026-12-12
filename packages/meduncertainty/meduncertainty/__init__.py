"""meduncertainty — 医学不确定性量化工具箱。

EDL 证据深度学习、保形预测、概率校准、贝叶斯集成、分布外(OOD)检测、
临床转诊决策（风险-覆盖/选择性预测）与验收报告，给临床预测模型加上
"置信度"，支撑"不确定就转人工"的可靠决策闭环。

设计原则（临床问题驱动，拒绝为 AI 而 AI）：
- 所有方法在交换性/校准集假设下给出**可解释、可统计保证**的不确定性；
- 核心 API 仅依赖 numpy/scipy/sklearn，torch 与 matplotlib 作为可选依赖；
- 不确定性量纲统一、可直接作为"转人工"阈值或 OOD 拒绝判据。
"""

from meduncertainty.edl import (
    edl_predict,
    edl_uncertainty,
    edl_uncertainty_decompose,
    edl_loss,
)
from meduncertainty.conformal import (
    conformal_prediction,
    conformal_prediction_class_conditional,
    conformal_regression,
    conformal_regression_adaptive,
    residual_scale_knn,
    classification_coverage,
    average_set_size,
    regression_coverage,
    average_interval_width,
)
from meduncertainty.calibration import (
    temperature_scaling,
    apply_temperature,
    platt_scaling,
    apply_platt,
    expected_calibration_error,
    maximum_calibration_error,
    brier_score,
    reliability_diagram,
)
from meduncertainty.bayesian import (
    ensemble_uncertainty,
    mc_dropout_uncertainty,
)
from meduncertainty.ood import (
    ood_score_entropy,
    ood_score_maxprob,
    ood_score_edl,
    ood_score_edl_epistemic,
    ood_score_mutual_information,
    suggest_ood_threshold,
    ood_classify,
    ood_roc,
    ood_evaluate,
    combine_ood_scores,
)
from meduncertainty.clinical import (
    selective_risk_coverage,
    selective_error_at_coverage,
    recommend_referral,
    evaluate_referral,
    apply_referral,
    selective_risk_coverage_regression,
    recommend_referral_regression,
    evaluate_referral_regression,
    apply_referral_regression,
    uncertainty_from_interval_width,
    recommend_referral_from_scores,
)
from meduncertainty.metrics import (
    evaluate_classification_cp,
    evaluate_regression_cp,
    evaluate_ood,
    acceptance_report,
)
from meduncertainty.report import save_report_pdf
from meduncertainty import plot

__all__ = [
    # EDL
    "edl_predict",
    "edl_uncertainty",
    "edl_uncertainty_decompose",
    "edl_loss",
    # Conformal
    "conformal_prediction",
    "conformal_prediction_class_conditional",
    "conformal_regression",
    "conformal_regression_adaptive",
    "residual_scale_knn",
    "classification_coverage",
    "average_set_size",
    "regression_coverage",
    "average_interval_width",
    # Calibration
    "temperature_scaling",
    "apply_temperature",
    "platt_scaling",
    "apply_platt",
    "expected_calibration_error",
    "maximum_calibration_error",
    "brier_score",
    "reliability_diagram",
    # Bayesian
    "ensemble_uncertainty",
    "mc_dropout_uncertainty",
    # OOD detection
    "ood_score_entropy",
    "ood_score_maxprob",
    "ood_score_edl",
    "ood_score_edl_epistemic",
    "ood_score_mutual_information",
    "suggest_ood_threshold",
    "ood_classify",
    "ood_roc",
    "ood_evaluate",
    "combine_ood_scores",
    # Clinical referral (risk-coverage / selective prediction)
    "selective_risk_coverage",
    "selective_error_at_coverage",
    "recommend_referral",
    "evaluate_referral",
    "apply_referral",
    "selective_risk_coverage_regression",
    "recommend_referral_regression",
    "evaluate_referral_regression",
    "apply_referral_regression",
    "uncertainty_from_interval_width",
    "recommend_referral_from_scores",
    # Metrics (high-level)
    "evaluate_classification_cp",
    "evaluate_regression_cp",
    "evaluate_ood",
    "acceptance_report",
    "save_report_pdf",
    # Plotting (optional matplotlib)
    "plot",
]

__version__ = "0.6.0"
