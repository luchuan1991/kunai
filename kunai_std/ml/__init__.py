"""机器学习（ml）：从划分、编码、筛选到建模、评价、解释的完整链路。

| 需求 | 入口 |
|------|------|
| 数据划分（随机/按中心/按时间） | :func:`split_cohort` / :func:`cv_folds` |
| 编码与缺失值 | :class:`TabularEncoder` |
| 特征筛选 | :func:`select_features` |
| 单模型训练 | :func:`train_classifier` |
| 多模型对比 | :func:`train_multiple` |
| 评价 | :func:`evaluate_binary` / :func:`compare_two_models` |
| 可解释性 | :func:`explain_model` |
| 多视图自适应融合（多组学） | :func:`fuse_views` / :func:`fit_view_weights` |

默认模型 ``logit_np`` 零依赖可跑；其余模型需 scikit-learn（xgb/lgbm 另装）。
"""
from __future__ import annotations

from .curves import cv_roc, learning_curve, pr_curve, roc_curve
from .evaluate import (
    bootstrap_auc,
    compare_two_models,
    evaluate_binary,
    metric_summary,
    metrics,
    metrics_table,
    threshold_table,
)
from .explain import explain_model, shap_summary, shap_values
from .features import TabularEncoder, select_features
from .fusion import fit_view_weights, fuse_scores, fuse_views
from .imbalance import balance_report, class_weights, smote
from .models import available_models, feature_importance, make_model
from .queue import TuneQueue
from .split import cv_folds, split_cohort
from .text import add_text_features, text_stats, tfidf_features, tokenize_zh
from .train import train_classifier, train_multiple
from .tune import grid_search, param_grid, random_search

__all__ = [
    "split_cohort", "cv_folds",
    "TabularEncoder", "select_features",
    "make_model", "available_models", "feature_importance",
    "train_classifier", "train_multiple",
    "metrics", "evaluate_binary", "bootstrap_auc", "compare_two_models",
    "metric_summary", "metrics_table", "threshold_table",
    "explain_model", "shap_values", "shap_summary",
    "fit_view_weights", "fuse_scores", "fuse_views",
    "roc_curve", "pr_curve", "learning_curve", "cv_roc",
    "smote", "class_weights", "balance_report",
    "param_grid", "grid_search", "random_search", "TuneQueue",
    "tokenize_zh", "tfidf_features", "text_stats", "add_text_features",
]
