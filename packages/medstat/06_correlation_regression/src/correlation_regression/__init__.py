"""correlation_regression — 相关 + 线性回归。

Public API:
  - pearson(x, y) / spearman(x, y)             相关系数 (r, p)
  - correlation_matrix(df, cols, method)       下三角相关矩阵
  - simple_lr(df, x, y)                        一元 OLS 回归
  - multiple_lr(df, y, xs)                     多元 OLS 回归
  - load_data(file_path=None)                  数据加载
"""
from .correlation import (
    correlation_matrix,
    pearson,
    plot_correlation_matrix,
    spearman,
)
from .data_loader import load_data
from .multiple_lr import multiple_lr, plot_simple_lr, simple_lr
from .utils import fmt_ci, fmt_pvalue

__all__ = [
    "pearson",
    "spearman",
    "correlation_matrix",
    "plot_correlation_matrix",
    "simple_lr",
    "multiple_lr",
    "plot_simple_lr",
    "load_data",
    "fmt_pvalue",
    "fmt_ci",
]
