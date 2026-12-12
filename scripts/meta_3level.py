# -*- coding: utf-8 -*-
"""三水平随机效应元分析（REML），等价于 metafor::rma.mv(yi, vi, random = ~1|Article/Datapoint)。

模型：yi = Xβ + b_article + b_datapoint + e,  e ~ N(0, vi)
- b_article   ~ N(0, τ²_article)   研究间异质性（第三水平）
- b_datapoint ~ N(0, τ²_datapoint) 研究内效应量间异质性（第二水平，含过散布）
- vi          已知抽样方差（第一水平）

REML 对数似然用 Cholesky 分解计算，τ² 用对数参数化后优化。
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.linalg import cho_factor, cho_solve, solve_triangular
from scipy.optimize import minimize


def _build_v(vi: np.ndarray, za: np.ndarray, tau2_a: float, tau2_d: float) -> np.ndarray:
    """V = diag(vi + τ²_d) + τ²_a·Za·Za'  （Za 为研究指示矩阵）。"""
    V = np.diag(vi + tau2_d) + tau2_a * (za @ za.T)
    return V


def _reml_negll(theta, y, X, vi, za, n, p):
    tau2_a, tau2_d = np.exp(theta)
    V = _build_v(vi, za, tau2_a, tau2_d)
    try:
        c, low = cho_factor(V, lower=True)
    except np.linalg.LinAlgError:
        return 1e10
    logdetV = 2 * np.sum(np.log(np.diag(c)))
    Vi_y = cho_solve((c, low), y)
    Vi_X = cho_solve((c, low), X)
    XtViX = X.T @ Vi_X
    try:
        sign, logdet_xtvix = np.linalg.slogdet(XtViX)
        if sign <= 0:
            return 1e10
    except np.linalg.LinAlgError:
        return 1e10
    beta = np.linalg.solve(XtViX, X.T @ Vi_y)
    r = y - X @ beta
    quad = float(r @ Vi_y)
    ll = -0.5 * (logdetV + logdet_xtvix + quad + (n - p) * np.log(2 * np.pi))
    return -ll


def fit_3level(y: np.ndarray, X: np.ndarray, vi: np.ndarray,
               groups_outer: np.ndarray) -> dict:
    """拟合三水平随机效应模型，返回 β、Var(β)、τ² 与拟合信息。"""
    y = np.asarray(y, float)
    vi = np.asarray(vi, float)
    n, p = X.shape

    # 研究指示矩阵（n × J）
    lv = {g: i for i, g in enumerate(pd.unique(groups_outer))}
    za = np.zeros((n, len(lv)))
    for i, g in enumerate(groups_outer):
        za[i, lv[g]] = 1.0

    # 初始值：τ²_a 取研究均值间方差的一半，τ²_d 取残差的一半
    w = 1.0 / vi
    beta_w = np.linalg.lstsq(X * w[:, None] ** 0.5, y * w ** 0.5, rcond=None)[0]
    resid = y - X @ beta_w
    tau_init = max(np.var(resid) - np.mean(vi), 1e-4)
    best = None
    for start in [(tau_init * 0.5, tau_init * 0.5),
                  (tau_init, tau_init * 0.1),
                  (tau_init * 0.1, tau_init)]:
        res = minimize(_reml_negll, np.log(np.maximum(start, 1e-8)),
                       args=(y, X, vi, za, n, p), method="Nelder-Mead",
                       options={"maxiter": 4000, "xatol": 1e-10, "fatol": 1e-10})
        if best is None or res.fun < best.fun:
            best = res
    tau2_a, tau2_d = np.exp(best.x)
    V = _build_v(vi, za, tau2_a, tau2_d)
    c, low = cho_factor(V, lower=True)
    Vi_X = cho_solve((c, low), X)
    XtViX = X.T @ Vi_X
    beta = np.linalg.solve(XtViX, X.T @ cho_solve((c, low), y))
    vcov = np.linalg.inv(XtViX)
    return {
        "beta": beta, "vcov": vcov, "se": np.sqrt(np.diag(vcov)),
        "tau2_article": float(tau2_a), "tau2_datapoint": float(tau2_d),
        "negll": float(best.fun), "converged": bool(best.success),
        "k": n, "n_study": len(lv),
        "tau2_total": float(tau2_a + tau2_d),
    }


def modality_table(res: dict, names: list[str], z: float = 1.959964) -> pd.DataFrame:
    """每个模态的 estimate / CL / PR。"""
    b, se = res["beta"], res["se"]
    tau2 = res["tau2_total"]
    out = pd.DataFrame({
        "modality": names,
        "estimate": b,
        "se": se,
        "lowerCL": b - z * se,
        "upperCL": b + z * se,
        "lowerPR": b - z * np.sqrt(se ** 2 + tau2),
        "upperPR": b + z * np.sqrt(se ** 2 + tau2),
    })
    return out
