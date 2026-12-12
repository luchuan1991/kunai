"""统一不确定性评估指标（高层 API）。

重导出 conformal 的覆盖/集大小/区间指标与 ood 的检测指标，并提供一键
评估报告函数，便于在医学模型验收时直接产出"覆盖率 / 集大小 / 区间宽度 /
OOD 检测率"等可解释指标。

用法：
    from meduncertainty import evaluate_classification_cp, evaluate_ood
    report = evaluate_classification_cp(pred_sets, test_labels, alpha=0.1)
    ood_report = evaluate_ood(scores, ood_labels, id_scores=id_scores)
"""
from typing import Dict, Optional

import numpy as np

from meduncertainty.conformal import (
    average_interval_width,
    average_set_size,
    classification_coverage,
    regression_coverage,
)
from meduncertainty.ood import (
    ood_evaluate,
    ood_roc,
    suggest_ood_threshold,
    combine_ood_scores,
)
from meduncertainty.report import acceptance_report

__all__ = [
    "classification_coverage",
    "average_set_size",
    "regression_coverage",
    "average_interval_width",
    "evaluate_classification_cp",
    "evaluate_regression_cp",
    # OOD 高层 API
    "evaluate_ood",
    "ood_evaluate",
    "ood_roc",
    "suggest_ood_threshold",
    "combine_ood_scores",
    # 验收报告
    "acceptance_report",
]

# 高层 API 别名：统一 evaluate_* 命名风格
evaluate_ood = ood_evaluate


def evaluate_classification_cp(
    pred_sets,
    test_labels: np.ndarray,
    alpha: float,
) -> Dict[str, float]:
    """分类保形预测一键评估。

    返回：coverage（实测覆盖率）、average_set_size（平均集大小）、
          target_coverage（=1-α）、marginal_guarantee（是否满足下界保证）。
    """
    cov = classification_coverage(pred_sets, test_labels)
    size = average_set_size(pred_sets)
    n = len(test_labels)
    lower_bound = 1 - alpha - 1.0 / max(n, 1)
    return {
        "coverage": cov,
        "average_set_size": size,
        "target_coverage": 1 - alpha,
        "marginal_guarantee": bool(cov >= lower_bound),
    }


def evaluate_regression_cp(
    intervals: np.ndarray,
    y_true: np.ndarray,
    alpha: float,
) -> Dict[str, float]:
    """回归保形预测一键评估。

    返回：coverage（区间覆盖率）、average_width（平均区间宽度）、
          target_coverage（=1-α）。
    """
    cov = regression_coverage(intervals, y_true)
    width = average_interval_width(intervals)
    return {
        "coverage": cov,
        "average_width": width,
        "target_coverage": 1 - alpha,
    }
