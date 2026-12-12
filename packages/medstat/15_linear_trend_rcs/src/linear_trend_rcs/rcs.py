"""限制性立方样条（Restricted Cubic Spline, RCS）：手写 Harrell 节点基函数 + logistic 拟合。"""
from __future__ import annotations

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats


def rcs_basis(x, knots):
    """
    构造 RCS 基函数（含线性项与 k-2 个样条项）。

    对 k 个节点 t1 < ... < tk，第 j 个样条基（j = 1..k-2）为：
        s_j(x) = (x - t_j)_+^3
                 - (x - t_{k-1})_+^3 * (t_k - t_j)/(t_k - t_{k-1})
                 + (x - t_k)_+^3   * (t_{k-1} - t_j)/(t_k - t_{k-1})

    Parameters
    ----------
    x : array-like
        连续暴露变量。
    knots : array-like
        节点值（已排序）。

    Returns
    -------
    np.ndarray
        设计矩阵，列依次为 [x, s1, ..., s_{k-2}]（不含截距）。
    """
    x = np.asarray(x, dtype=float)
    knots = np.asarray(knots, dtype=float)
    k = len(knots)

    cols = [x]  # 线性项
    for j in range(k - 2):
        tj = knots[j]
        tk1 = knots[k - 2]  # t_{k-1}
        tk = knots[k - 1]   # t_k
        term1 = np.clip(x - tj, 0.0, None) ** 3
        term2 = np.clip(x - tk1, 0.0, None) ** 3 * (tk - tj) / (tk - tk1)
        term3 = np.clip(x - tk, 0.0, None) ** 3 * (tk1 - tj) / (tk - tk1)
        cols.append(term1 - term2 + term3)

    return np.column_stack(cols)


def _harrell_knots(x, n_knots):
    """Harrell 节点法：3 节点取 10/50/90 百分位，其余按 10~90 等分百分位。"""
    x = np.asarray(x, dtype=float)
    if n_knots == 3:
        return np.percentile(x, [10, 50, 90])
    pct = np.linspace(10, 90, n_knots)
    return np.percentile(x, pct)


def rcs_fit(df, exposure, outcome, n_knots=3):
    """
    拟合 RCS logistic 模型（手写样条基函数）。

    模型：logit(P) = b0 + b1*x + b2*s1 + ...（s_j 为样条项）。
    总 p 值用似然比检验（full vs 仅截距，df = k-1）；
    非线性 p 值用似然比检验（full vs 仅线性项，df = k-2）。

    Parameters
    ----------
    df : pandas.DataFrame
        原始数据。
    exposure : str
        连续暴露变量列名。
    outcome : str
        二分类结局变量列名（0/1）。
    n_knots : int
        节点数，默认 3（Harrell 10/50/90 百分位）。

    Returns
    -------
    dict
        含 knots、coef（各基函数系数）、p_overall、p_nonlinear、
        lr_overall、lr_nonlinear、model。
    """
    df = df.dropna(subset=[exposure, outcome]).copy()
    x = df[exposure].astype(float).values
    y = df[outcome].astype(float).values

    knots = _harrell_knots(x, n_knots)
    basis = rcs_basis(x, knots)  # 列：[x, s1, ..., s_{k-2}]

    X_full = sm.add_constant(basis)
    fit = sm.Logit(y, X_full).fit(disp=0)

    # 总 p：full vs 仅截距
    X_null = sm.add_constant(np.ones_like(x))
    fit_null = sm.Logit(y, X_null).fit(disp=0)
    lr_overall = 2.0 * (fit.llf - fit_null.llf)
    p_overall = float(stats.chi2.sf(lr_overall, basis.shape[1]))  # df = k-1

    # 非线性 p：full vs 仅线性项 x
    X_lin = sm.add_constant(x)
    fit_lin = sm.Logit(y, X_lin).fit(disp=0)
    lr_nonlin = 2.0 * (fit.llf - fit_lin.llf)
    p_nonlin = float(stats.chi2.sf(lr_nonlin, max(n_knots - 2, 1)))

    names = ["const", "x"] + [f"s{i}" for i in range(1, n_knots - 1)]
    coef = dict(zip(names, np.asarray(fit.params)))

    return {
        "knots": knots,
        "coef": coef,
        "p_overall": p_overall,
        "p_nonlinear": p_nonlin,
        "lr_overall": lr_overall,
        "lr_nonlinear": lr_nonlin,
        "model": fit,
    }
