"""clinical_trial_difference — 临床试验差值分析。

Public API:
  - cfb(df, group_col, baseline_col, followup_col)   change-from-baseline + 组间比较
  - plot_cfb(df, ...)                                CFB 柱状图
  - ancova(df, group_col, outcome_col, baseline_col, covariates=None)  协方差分析
  - load_data(file_path=None)                        数据加载
  - fmt_pvalue / fmt_ci                              格式化辅助
"""
from .ancova import ancova
from .cfb import cfb, plot_cfb
from .data_loader import load_data
from .utils import fmt_ci, fmt_pvalue

__all__ = [
    "cfb",
    "plot_cfb",
    "ancova",
    "load_data",
    "fmt_pvalue",
    "fmt_ci",
]
