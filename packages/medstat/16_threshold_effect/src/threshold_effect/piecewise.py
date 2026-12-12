"""阈值效应：分段线性回归（piecewise / segmented linear regression）寻找拐点。"""
from __future__ import annotations

import numpy as np
import statsmodels.api as sm
from scipy import stats


def piecewise_fit(df, x, y, n_candidates=100):
    """
    分段线性回归寻找拐点（阈值效应）。

    模型：y = b0 + b1*x + b2*(x - k)_+，其中 (x-k)_+ = max(0, x-k)，
    拐点 k 处连续。在 x 的 5%~95% 分位区间内遍历 n_candidates 个候选拐点，
    选取残差平方和（SSE）最小者；再用对数似然比检验比较单一线性 vs 分段。

    Parameters
    ----------
    df : pandas.DataFrame
        原始数据。
    x : str
        连续自变量列名。
    y : str
        连续因变量列名。
    n_candidates : int
        候选拐点个数，默认 100。

    Returns
    -------
    dict
        含 breakpoint、slope1、slope2、delta_slope、model_p、
        p_lr（单线性 vs 分段似然比检验）、sse_*、r2_* 等。
    """
    df = df.dropna(subset=[x, y]).copy()
    xv = df[x].astype(float).values
    yv = df[y].astype(float).values
    n = len(xv)

    lo, hi = np.percentile(xv, [5, 95])
    if hi <= lo:
        hi = lo + 1e-6
    candidates = np.linspace(lo, hi, n_candidates)

    # 1) 遍历候选拐点，选 SSE 最小者
    best_k, best_sse = float(candidates[0]), np.inf
    for k in candidates:
        hinge = np.clip(xv - k, 0.0, None)
        X = np.column_stack([np.ones(n), xv, hinge])
        beta, *_ = np.linalg.lstsq(X, yv, rcond=None)
        resid = yv - X @ beta
        sse = float(resid @ resid)
        if sse < best_sse:
            best_sse = sse
            best_k = float(k)

    # 2) 在最佳拐点处用 statsmodels 重拟合，获取 p 值 / 对数似然
    hinge = np.clip(xv - best_k, 0.0, None)
    Xp = sm.add_constant(np.column_stack([xv, hinge]))
    ols_piece = sm.OLS(yv, Xp).fit()

    Xl = sm.add_constant(xv)
    ols_lin = sm.OLS(yv, Xl).fit()

    slope1 = float(ols_piece.params[1])            # x < k 段的斜率
    delta = float(ols_piece.params[2])             # 拐点后斜率增量
    slope2 = slope1 + delta                        # x >= k 段的斜率

    # 对数似然比检验：单一线性 vs 分段（df=1）
    lr = 2.0 * (ols_piece.llf - ols_lin.llf)
    p_lr = float(stats.chi2.sf(lr, 1))

    return {
        "breakpoint": best_k,
        "slope1": slope1,
        "slope2": slope2,
        "delta_slope": delta,
        "sse_piecewise": float(ols_piece.ssr),
        "sse_linear": float(ols_lin.ssr),
        "r2_piecewise": float(ols_piece.rsquared),
        "r2_linear": float(ols_lin.rsquared),
        "model_p": float(ols_piece.f_pvalue),      # 分段模型整体 F 检验 p
        "lr_stat": lr,
        "p_lr": p_lr,                              # 单线性 vs 分段 LR 检验 p
        "n": n,
        "model": ols_piece,
    }
