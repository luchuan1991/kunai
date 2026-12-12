"""中介分析（Baron-Kenny）+ Bootstrap 置信区间。

三个回归：
  1) outcome ~ treatment                -> c（总效应）
  2) mediator ~ treatment               -> a
  3) outcome ~ treatment + mediator     -> c'（直接效应）与 b

间接效应 = a * b；总效应 = a*b + c'；中介比例 = a*b / (a*b + c')。
结局为二分类时用 logistic（系数乘积法近似），否则用 OLS。
"""
from __future__ import annotations

import numpy as np
import statsmodels.api as sm


def _is_binary(series) -> bool:
    """判断结局是否为二分类（取值仅 0/1）。"""
    uniq = set(np.unique(series.dropna().astype(float)))
    return uniq <= {0.0, 1.0}


def _fit_regression(df, exog_cols, outcome_col, binary=False):
    """拟合回归：binary=True 用 Logit，否则用 OLS。"""
    X = sm.add_constant(df[exog_cols].astype(float))
    y = df[outcome_col].astype(float)
    if binary:
        return sm.Logit(y, X).fit(disp=0)
    return sm.OLS(y, X).fit(disp=0)


def mediation_fit(df, treatment, mediator, outcome):
    """
    Baron-Kenny 中介分析。

    Parameters
    ----------
    df : pandas.DataFrame
        原始数据。
    treatment : str
        处理/暴露变量列名。
    mediator : str
        中介变量列名。
    outcome : str
        结局变量列名（二分类 0/1 用 Logit，否则用 OLS）。

    Returns
    -------
    dict
        含 a、b、c_prime、c_total、indirect、direct、total_effect、
        proportion_mediated 及各路径 p 值。
    """
    df = df.dropna(subset=[treatment, mediator, outcome]).copy()
    binary = _is_binary(df[outcome])

    # 1) outcome ~ treatment -> c（总效应）
    m1 = _fit_regression(df, [treatment], outcome, binary)
    c = float(m1.params[treatment])

    # 2) mediator ~ treatment -> a（中介变量为连续，用 OLS）
    m2 = _fit_regression(df, [treatment], mediator, False)
    a = float(m2.params[treatment])

    # 3) outcome ~ treatment + mediator -> c' 与 b
    m3 = _fit_regression(df, [treatment, mediator], outcome, binary)
    c_prime = float(m3.params[treatment])
    b = float(m3.params[mediator])

    indirect = a * b
    direct = c_prime
    total = indirect + direct
    prop = indirect / total if total != 0 else np.nan

    return {
        "treatment": treatment,
        "mediator": mediator,
        "outcome": outcome,
        "outcome_binary": binary,
        "a": a,
        "b": b,
        "c_prime": c_prime,
        "c_total": c,
        "indirect": indirect,
        "direct": direct,
        "total_effect": total,
        "proportion_mediated": prop,
        "p_a": float(m2.pvalues[treatment]),
        "p_b": float(m3.pvalues[mediator]),
        "p_c": float(m1.pvalues[treatment]),
        "p_c_prime": float(m3.pvalues[treatment]),
    }


def bootstrap_ci(df, treatment, mediator, outcome, n_boot=1000, seed=42):
    """
    Bootstrap 抽样重算间接效应，返回 2.5%/97.5% 分位置信区间。

    Parameters
    ----------
    df : pandas.DataFrame
        原始数据。
    treatment, mediator, outcome : str
        变量列名。
    n_boot : int
        Bootstrap 重抽样次数，默认 1000。
    seed : int
        随机种子（保证可复现），默认 42。

    Returns
    -------
    dict
        含 estimate（间接效应点估计）、ci_low、ci_high、boot（全部 bootstrap 值）。
    """
    df = df.dropna(subset=[treatment, mediator, outcome]).copy()
    n = len(df)
    rng = np.random.default_rng(seed)

    indirects = []
    for _ in range(n_boot):
        idx = rng.integers(0, n, n)
        boot = df.iloc[idx]
        try:
            res = mediation_fit(boot, treatment, mediator, outcome)
            indirects.append(res["indirect"])
        except Exception:
            continue

    indirects = np.asarray(indirects, dtype=float)
    ci_low = float(np.percentile(indirects, 2.5))
    ci_high = float(np.percentile(indirects, 97.5))

    return {
        "estimate": float(np.mean(indirects)) if indirects.size else np.nan,
        "ci_low": ci_low,
        "ci_high": ci_high,
        "boot": indirects,
        "n_boot_used": int(indirects.size),
    }
