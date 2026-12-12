"""hypothesis_testing — 基本假设检验封装。

Public API:
  - t_test(a, b, paired=False)        两样本 t 检验 (Student / 配对)
  - mannwhitney(a, b)                 Mann-Whitney U 检验
  - chi_square(observed_2d_table)     Pearson 卡方检验
  - fisher_exact(observed_2d_table)   Fisher 精确检验 (2x2)
  - anova(*groups)                    单因素方差分析
  - kruskal(*groups)                  Kruskal-Wallis H 检验
  - run_all(df, group_col, ...)       批量自动选择检验
  - load_data(file_path=None)         数据加载
  - fmt_pvalue(p)                     p 值格式化
"""
from .data_loader import (
    detect_categorical_columns,
    detect_continuous_columns,
    load_data,
    make_contingency,
)
from .hypothesis import (
    anova,
    chi_square,
    fisher_exact,
    kruskal,
    mannwhitney,
    run_all,
    t_test,
)
from .utils import fmt_ci, fmt_or, fmt_pvalue

__all__ = [
    "t_test",
    "mannwhitney",
    "chi_square",
    "fisher_exact",
    "anova",
    "kruskal",
    "run_all",
    "load_data",
    "detect_categorical_columns",
    "detect_continuous_columns",
    "make_contingency",
    "fmt_pvalue",
    "fmt_ci",
    "fmt_or",
]
