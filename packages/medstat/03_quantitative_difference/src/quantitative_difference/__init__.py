"""quantitative_difference — 定量资料批量差异性分析。

Public API:
  - run_all(df, group_col, ...)                     batch comparison entry point
  - compare_two_groups(x, y, ...)                   two-group comparison
  - compare_two_group_columns(df, group_col, col)   two-group comparison by column
  - compare_multi_groups(groups, ...)               multi-group comparison
  - compare_multi_group_columns(df, group_col, col) multi-group comparison by column
  - load_data(file_path=None)                       dataset loader
  - fmt_pvalue(p)                                   p-value formatting helper
"""
from .batch import plot_boxplots, run_all, run_two_group
from .data_loader import (
    detect_group_columns,
    detect_numeric_columns,
    load_data,
)
from .multi_group import (
    compare_multi_group_columns,
    compare_multi_groups,
    select_multi_group_method,
)
from .normality import all_groups_normal, equal_variance, shapiro_pvalue
from .two_group import (
    compare_two_group_columns,
    compare_two_groups,
    select_two_group_method,
)
from .utils import fmt_mean_sd, fmt_median_iqr, fmt_pvalue, fmt_statistic

__all__ = [
    "run_all",
    "run_two_group",
    "plot_boxplots",
    "load_data",
    "detect_group_columns",
    "detect_numeric_columns",
    "compare_two_groups",
    "compare_two_group_columns",
    "select_two_group_method",
    "compare_multi_groups",
    "compare_multi_group_columns",
    "select_multi_group_method",
    "shapiro_pvalue",
    "all_groups_normal",
    "equal_variance",
    "fmt_pvalue",
    "fmt_statistic",
    "fmt_mean_sd",
    "fmt_median_iqr",
]
