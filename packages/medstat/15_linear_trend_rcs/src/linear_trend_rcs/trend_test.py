"""趋势检验（P for trend）：暴露按分位数分组，用组中位数做 logistic 线性趋势检验。"""
from __future__ import annotations

import numpy as np
import pandas as pd
import statsmodels.api as sm


def trend_test(df, exposure, outcome, n_categories=4):
    """
    暴露-结局的线性趋势检验（P for trend）。

    方法：将暴露按分位数分为 n_categories 组，以每组中位数作为该组的代表值，
    对结局做 logistic 回归 outcome ~ 组中位数，其系数 Wald 检验即线性趋势检验。

    Parameters
    ----------
    df : pandas.DataFrame
        原始数据。
    exposure : str
        连续暴露变量列名。
    outcome : str
        二分类结局变量列名（0/1）。
    n_categories : int
        分组数，默认 4（四分位分组）。

    Returns
    -------
    dict
        含 p_trend、coef、or_per_unit、ci_low、ci_high、category_table。
        category_table 给出每类的 n、事件数、中位数及以最低类为参照的 OR/CI/p。
    """
    df = df.dropna(subset=[exposure, outcome]).copy()
    df["_grp"] = pd.qcut(df[exposure], q=n_categories, labels=False, duplicates="drop")

    medians = df.groupby("_grp")[exposure].median()
    df["_grp_median"] = df["_grp"].map(medians)

    y = df[outcome].astype(float)

    # 1) 线性趋势检验：outcome ~ 组中位数（连续）
    X = sm.add_constant(df["_grp_median"].astype(float))
    fit = sm.Logit(y, X).fit(disp=0)
    coef = float(fit.params["_grp_median"])
    p_trend = float(fit.pvalues["_grp_median"])
    ci = fit.conf_int().loc["_grp_median"].values
    or_per_unit = float(np.exp(coef))
    ci_low = float(np.exp(ci[0]))
    ci_high = float(np.exp(ci[1]))

    # 2) 各类别 OR（以最低暴露组为参照）
    dummies = pd.get_dummies(df["_grp"], prefix="grp", dtype=float).iloc[:, 1:]
    X2 = sm.add_constant(dummies.astype(float))
    fit2 = sm.Logit(y, X2).fit(disp=0)

    levels = sorted(df["_grp"].unique())
    cat_rows = []
    for i, level in enumerate(levels):
        sub = df[df["_grp"] == level]
        row = {
            "category": int(level) + 1,
            "n": int(len(sub)),
            "n_events": int(sub[outcome].sum()),
            "median": float(medians[level]),
        }
        if i == 0:
            row.update({"or": 1.0, "ci_low": 1.0, "ci_high": 1.0, "p_value": np.nan})
        else:
            col = dummies.columns[i - 1]
            row["or"] = float(np.exp(fit2.params[col]))
            c = fit2.conf_int().loc[col].values
            row["ci_low"] = float(np.exp(c[0]))
            row["ci_high"] = float(np.exp(c[1]))
            row["p_value"] = float(fit2.pvalues[col])
        cat_rows.append(row)

    return {
        "p_trend": p_trend,
        "coef": coef,
        "or_per_unit": or_per_unit,
        "ci_low": ci_low,
        "ci_high": ci_high,
        "n_categories": int(df["_grp"].nunique()),
        "category_table": pd.DataFrame(cat_rows),
    }
