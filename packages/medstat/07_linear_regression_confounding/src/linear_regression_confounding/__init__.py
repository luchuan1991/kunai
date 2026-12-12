"""linear_regression_confounding — 线性回归逐步控制混杂。

Public API:
  - fit_all(df, outcome, exposure, covariates, model_specs=None)  逐步校正模型对比
  - load_data(file_path=None)                                     数据集加载
  - fmt_pvalue / fmt_ci / fmt_beta / fmt_or / fmt_hr              格式化辅助
  - save_table / save_figure                                      结果保存
"""
from .data_loader import load_data
from .stepwise_models import fit_all
from .utils import (
    fmt_beta,
    fmt_ci,
    fmt_hr,
    fmt_or,
    fmt_pvalue,
    save_figure,
    save_table,
)

__all__ = [
    "fit_all",
    "load_data",
    "fmt_pvalue",
    "fmt_ci",
    "fmt_beta",
    "fmt_or",
    "fmt_hr",
    "save_table",
    "save_figure",
]
