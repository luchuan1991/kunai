"""propensity_score_matching — 倾向性评分匹配（PSM）。

Public API:
  - run_psm(df, treatment, covariates, caliper=None, ratio=1)  完整流程
  - propensity_score(df, treatment, covariates)                估计 PS
  - smd(group1, group2)                                        标准化均差
  - nearest_neighbor_matching(ps_treated, ps_control, ...)     贪心最近邻匹配
  - balance_table(df, treatment, covariates, matched_idx=None) 平衡评估
  - load_data(file_path=None)                                  数据集加载
"""
from .balance import balance_table, run_psm
from .data_loader import load_data
from .matching import (
    nearest_neighbor_matching,
    propensity_score,
    smd,
)
from .utils import (
    fmt_ci,
    fmt_hr,
    fmt_or,
    fmt_pvalue,
    save_figure,
    save_table,
)

__all__ = [
    "run_psm",
    "propensity_score",
    "smd",
    "nearest_neighbor_matching",
    "balance_table",
    "load_data",
    "fmt_pvalue",
    "fmt_ci",
    "fmt_or",
    "fmt_hr",
    "save_table",
    "save_figure",
]
