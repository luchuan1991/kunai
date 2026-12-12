"""subgroup_forest_plot — 亚组分析 + 森林图（含交互检验）。

Public API:
  - subgroup_analysis(df, outcome, treatment, subgroup_var, covariates)  亚组 OR/CI/p + 交互检验
  - interaction_test(df, outcome, treatment, subgroup_var, covariates)   treatment×subgroup 似然比检验
  - forest_plot(results, save_path)                                      森林图
  - load_data(file_path=None)                                            数据加载
"""
from .data_loader import load_data
from .forest_plot import forest_plot
from .subgroup import interaction_test, subgroup_analysis
from .utils import fmt_ci, fmt_or, fmt_pvalue

__all__ = [
    "subgroup_analysis",
    "interaction_test",
    "forest_plot",
    "load_data",
    "fmt_pvalue",
    "fmt_ci",
    "fmt_or",
]
