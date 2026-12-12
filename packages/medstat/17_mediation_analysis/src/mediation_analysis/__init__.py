"""mediation_analysis — 中介分析（Baron-Kenny + Bootstrap）。

Public API:
  - mediation_fit(df, treatment, mediator, outcome)   三回归中介分析
  - bootstrap_ci(df, treatment, mediator, outcome, ...)  Bootstrap 间接效应 CI
  - load_data(file_path=None)                          数据加载
"""
from .data_loader import load_data
from .mediation import bootstrap_ci, mediation_fit
from .utils import fmt_ci, fmt_or, fmt_pvalue

__all__ = [
    "mediation_fit",
    "bootstrap_ci",
    "load_data",
    "fmt_pvalue",
    "fmt_ci",
    "fmt_or",
]
