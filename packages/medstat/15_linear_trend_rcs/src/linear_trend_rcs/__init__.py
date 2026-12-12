"""linear_trend_rcs — 趋势检验（P for trend）+ 限制性立方样条（RCS）。

Public API:
  - trend_test(df, exposure, outcome, n_categories)    线性趋势检验（P for trend）
  - rcs_basis(x, knots)                                手写 RCS 基函数
  - rcs_fit(df, exposure, outcome, n_knots)            RCS logistic 拟合
  - load_data(file_path=None)                          数据加载
"""
from .data_loader import load_data
from .rcs import rcs_basis, rcs_fit
from .trend_test import trend_test
from .utils import fmt_ci, fmt_or, fmt_pvalue

__all__ = [
    "trend_test",
    "rcs_basis",
    "rcs_fit",
    "load_data",
    "fmt_pvalue",
    "fmt_ci",
    "fmt_or",
]
