"""
线性回归 (linear regression)。

使用 statsmodels OLS 实现一元与多元线性回归。
"""
from __future__ import annotations

from typing import List

import numpy as np
import pandas as pd
import statsmodels.api as sm

from .utils import fmt_ci, fmt_pvalue


def simple_lr(df: pd.DataFrame, x: str, y: str) -> dict:
    """
    一元线性回归 ``y ~ x``。

    Returns
    -------
    dict
        键：intercept, beta, se, t, p, r2, ci_lower, ci_upper。
    """
    if x not in df.columns or y not in df.columns:
        raise ValueError(f"列 '{x}' 或 '{y}' 不存在。")

    data = df[[x, y]].dropna()
    X = sm.add_constant(data[[x]].astype(float))
    model = sm.OLS(data[y].astype(float), X).fit()
    ci = model.conf_int(alpha=0.05).loc[x]

    return {
        "intercept": float(model.params["const"]),
        "beta": float(model.params[x]),
        "se": float(model.bse[x]),
        "t": float(model.tvalues[x]),
        "p": float(model.pvalues[x]),
        "r2": float(model.rsquared),
        "ci_lower": float(ci.iloc[0]),
        "ci_upper": float(ci.iloc[1]),
    }


def multiple_lr(df: pd.DataFrame, y: str, xs: List[str]) -> pd.DataFrame:
    """
    多元线性回归 ``y ~ xs``。

    Returns
    -------
    pd.DataFrame
        系数表，列含 term, beta, se, t, p, ci_lower, ci_upper, p_fmt, ci_fmt。
        模型 R² 与样本量存放在 ``table.attrs`` 中。
    """
    if y not in df.columns:
        raise ValueError(f"结局列 '{y}' 不存在。")
    xs = [c for c in xs if c in df.columns]
    if not xs:
        raise ValueError("至少需要一个自变量。")

    data = df[[y] + xs].dropna()
    X = sm.add_constant(data[xs].astype(float))
    model = sm.OLS(data[y].astype(float), X).fit()
    ci = model.conf_int(alpha=0.05)

    table = pd.DataFrame({
        "term": list(model.params.index),
        "beta": model.params.values,
        "se": model.bse.values,
        "t": model.tvalues.values,
        "p": model.pvalues.values,
        "ci_lower": ci.iloc[:, 0].values,
        "ci_upper": ci.iloc[:, 1].values,
    })
    table["p_fmt"] = table["p"].apply(fmt_pvalue)
    table["ci_fmt"] = [fmt_ci(lo, hi) for lo, hi in zip(table["ci_lower"], table["ci_upper"])]

    table.attrs["r2"] = float(model.rsquared)
    table.attrs["adj_r2"] = float(model.rsquared_adj)
    table.attrs["n"] = int(len(data))
    return table


def plot_simple_lr(df: pd.DataFrame, x: str, y: str, path: str = None) -> None:
    """绘制一元线性回归散点图与拟合直线。"""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from .config import FIGURE_SIZE

    data = df[[x, y]].dropna().astype(float)
    X = sm.add_constant(data[[x]])
    model = sm.OLS(data[y], X).fit()

    xs = data[x].values
    ys = data[y].values
    grid = np.linspace(xs.min(), xs.max(), 100)
    pred = model.params["const"] + model.params[x] * grid

    fig, ax = plt.subplots(figsize=FIGURE_SIZE)
    ax.scatter(xs, ys, s=12, alpha=0.5, color="#4C72B0")
    ax.plot(grid, pred, color="#C44E52", linewidth=2,
            label=f"y = {model.params['const']:.2f} + {model.params[x]:.3f}·x")
    ax.set_xlabel(x)
    ax.set_ylabel(y)
    ax.set_title(f"Simple linear regression: {y} ~ {x}  (R2 = {model.rsquared:.3f})")
    ax.legend()
    ax.grid(True, alpha=0.3)
    fig.tight_layout()

    from .utils import save_figure
    save_figure(fig, path)
