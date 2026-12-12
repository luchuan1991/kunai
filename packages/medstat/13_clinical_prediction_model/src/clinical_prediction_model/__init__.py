"""clinical_prediction_model — 临床预测模型（ROC/AUC/校准曲线/DCA）。

Public API:
  - roc_curve(y_true, y_score)                    手写 ROC 曲线
  - auc(fpr, tpr)                                 ROC 曲线下面积（梯形积分）
  - calibration_curve(y_true, y_score, n_bins)    校准曲线
  - calibration_table(y_true, y_score, n_bins)    校准曲线表格
  - net_benefit(y_true, y_score, threshold)       单阈值净获益
  - dca(y_true, y_score, thresholds)              决策曲线分析
  - fit_logit(df, outcome, features)              logistic 拟合
  - run_pipeline(df, outcome, features)           完整流程入口
  - load_data(file_path=None)                     数据加载
"""
from .calibration import calibration_curve, calibration_table
from .data_loader import load_data
from .dca import dca, net_benefit
from .pipeline import fit_logit, run_pipeline
from .roc import auc, roc_curve
from .utils import fmt_ci, fmt_or, fmt_pvalue

__all__ = [
    "roc_curve",
    "auc",
    "calibration_curve",
    "calibration_table",
    "net_benefit",
    "dca",
    "fit_logit",
    "run_pipeline",
    "load_data",
    "fmt_pvalue",
    "fmt_ci",
    "fmt_or",
]
