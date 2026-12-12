"""threshold_effect — 阈值效应（分段线性回归找拐点）。

Public API:
  - piecewise_fit(df, x, y, n_candidates)   分段线性回归，返回拐点、两段斜率、模型 p、LR 检验
  - load_data(file_path=None)               数据加载
"""
from .data_loader import load_data
from .piecewise import piecewise_fit
from .utils import fmt_ci, fmt_or, fmt_pvalue

__all__ = [
    "piecewise_fit",
    "load_data",
    "fmt_pvalue",
    "fmt_ci",
    "fmt_or",
]
