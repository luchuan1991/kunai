"""
协方差分析 (ANCOVA)。

以 baseline（及可选协变量）为协变量，用 statsmodels OLS 拟合
``outcome ~ group + baseline + covariates``，得到校正后的组间差、
95% 置信区间与 p 值。
"""
from __future__ import annotations

from typing import List, Optional

import numpy as np
import pandas as pd
import statsmodels.api as sm

from .utils import fmt_ci, fmt_pvalue


def _coef_table(model: sm.regression.linear_model.RegressionResultsWrapper) -> pd.DataFrame:
    """把 OLS 结果转成系数表 DataFrame。"""
    ci = model.conf_int(alpha=0.05)  # 95% CI
    table = pd.DataFrame({
        "term": list(model.params.index),
        "coef": model.params.values,
        "se": model.bse.values,
        "t": model.tvalues.values,
        "p_value": model.pvalues.values,
        "ci_lower": ci.iloc[:, 0].values,
        "ci_upper": ci.iloc[:, 1].values,
    })
    table["p_value_fmt"] = table["p_value"].apply(fmt_pvalue)
    table["ci_fmt"] = [fmt_ci(lo, hi) for lo, hi in zip(table["ci_lower"], table["ci_upper"])]
    return table


def ancova(df: pd.DataFrame, group_col: str, outcome_col: str,
           baseline_col: str, covariates: Optional[List[str]] = None) -> dict:
    """
    以 baseline（+协变量）为协变量拟合 outcome ~ group 的 OLS 模型。

    Parameters
    ----------
    df : pd.DataFrame
    group_col : str
        分组变量。
    outcome_col : str
        结局变量。
    baseline_col : str
        基线（连续性）协变量。
    covariates : list of str, optional
        额外的连续性协变量。

    Returns
    -------
    dict
        键：outcome, group_col, baseline_col, covariates, reference, group_levels,
        n, r2, adjusted_difference, se, ci_lower, ci_upper, p_value, coefficients。
        其中 adjusted_difference 为校正后组间差（二分类 group 时取组效应系数）。
    """
    covariates = list(covariates or [])
    cols = [outcome_col, group_col, baseline_col] + covariates
    for c in cols:
        if c not in df.columns:
            raise ValueError(f"列 '{c}' 不存在。")

    data = df[cols].dropna()
    y = data[outcome_col].astype(float)
    levels = sorted(data[group_col].dropna().unique())
    if len(levels) < 2:
        raise ValueError("分组变量水平数必须 >= 2。")
    reference = str(levels[0])

    # 组哑变量（以第一个水平为参照，drop_first）
    cat = pd.Categorical(data[group_col], categories=levels)
    group_dummies = pd.get_dummies(cat, prefix=group_col, drop_first=True).astype(float)

    # 设计矩阵：组 + baseline + 协变量
    covs = data[[baseline_col] + covariates].astype(float).reset_index(drop=True)
    design = pd.concat([group_dummies.reset_index(drop=True), covs], axis=1)
    X = sm.add_constant(design.astype(float))

    model = sm.OLS(y, X).fit()
    coef_table = _coef_table(model)

    # 组效应项：与 group_col 前缀匹配的哑变量列
    group_terms = [t for t in coef_table["term"] if t.startswith(f"{group_col}_")]

    result = {
        "outcome": outcome_col,
        "group_col": group_col,
        "baseline_col": baseline_col,
        "covariates": covariates,
        "reference": reference,
        "group_levels": levels,
        "n": int(len(y)),
        "r2": float(model.rsquared),
        "adjusted_difference": None,
        "se": None,
        "ci_lower": None,
        "ci_upper": None,
        "p_value": None,
        "coefficients": coef_table,
    }

    if len(group_terms) == 1:
        # 二分类分组：组效应即校正后组间差
        row = coef_table[coef_table["term"] == group_terms[0]].iloc[0]
        result["adjusted_difference"] = float(row["coef"])
        result["se"] = float(row["se"])
        result["ci_lower"] = float(row["ci_lower"])
        result["ci_upper"] = float(row["ci_upper"])
        result["p_value"] = float(row["p_value"])

    return result
