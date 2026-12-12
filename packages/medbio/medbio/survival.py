"""LASSO-Cox 预后签名。

对应资产库第八十四章。用 Cox 偏似然 + L1 正则筛选预后相关基因/lncRNA。

主实现 `lasso_cox` / `lasso_cox_path` 采用 **glmnet 坐标下降算法**
（Simon et al. 2011, Regularization Paths for Cox's Proportional Hazards
Model via Coordinate Descent，即 R 包 `glmnet` 的 `coxnet` 核心算法）：
对角 Hessian 牛顿近似 + 软阈值 + Gauss-Seidel 坐标更新 + warm start，
收敛有保证、可复现，无需 lifelines/sksurv 等外部依赖。

原 ISTA 教学版保留为 `lasso_cox_ista`，仅作算法对照（Cox 偏似然非强凸，
固定步长 ISTA 可能震荡不收敛），不推荐正式分析使用。

用法：
    from medbio import lasso_cox, lasso_cox_path
    beta, selected = lasso_cox(X, time, event, alpha=0.05)
    lambdas, betas = lasso_cox_path(X, time, event)
"""

from typing import Tuple

import numpy as np
from scipy.optimize import minimize


def _cox_nll(beta: np.ndarray, X: np.ndarray, time: np.ndarray,
             event: np.ndarray) -> float:
    """Cox 负对数偏似然（用于数值校验，非核心求解）。"""
    lin = X @ beta
    n = len(time)
    nll = 0.0
    for i in range(n):
        if event[i]:
            risk = time >= time[i]
            log_sum = np.log(np.exp(lin[risk]).sum() + 1e-12)
            nll += -(lin[i] - log_sum)
    return nll


def _standardize(X: np.ndarray):
    """列标准化：返回 (标准化矩阵, 均值, 标准差)。"""
    X_mean = X.mean(axis=0, keepdims=True)
    X_std = X.std(axis=0, keepdims=True) + 1e-8
    return (X - X_mean) / X_std, X_mean, X_std


def _solve(Xs: np.ndarray, time: np.ndarray, ev_idx: np.ndarray,
           alpha: float, beta_init: np.ndarray,
           max_iter: int, tol: float) -> np.ndarray:
    """单次 λ 的坐标下降求解（Gauss-Seidel + warm start）。

    目标：min (1/n)·L(β) + alpha·||β||_1，L 为 Cox 负对数偏似然。
    对每个坐标 j 做对角 Hessian 牛顿近似，再软阈值收缩，并在更新后
    立即同步 η（Gauss-Seidel），保证收敛。
    """
    n, p = Xs.shape
    beta = beta_init.copy()
    eta = Xs @ beta

    for _ in range(max_iter):
        beta_old = beta.copy()
        for j in range(p):
            grad = 0.0
            hess = 0.0
            for i in ev_idx:
                risk = time >= time[i]
                e = eta[risk] - eta[risk].max()      # 防溢出
                w = np.exp(e)
                w /= w.sum()                          # Breslow 权重
                xr = Xs[risk, j]
                grad += (w * xr).sum() - Xs[i, j]
                hess += (w * xr ** 2).sum() - (w * xr).sum() ** 2
            grad /= n
            hess /= n
            hess = max(hess, 1e-6)
            # 牛顿步 + L1 软阈值
            z = beta[j] - grad / hess
            beta_new = np.sign(z) * max(abs(z) - alpha / hess, 0.0)
            # 立即更新 η（Gauss-Seidel，收敛关键）
            eta += (beta_new - beta[j]) * Xs[:, j]
            beta[j] = beta_new

        if np.abs(beta - beta_old).max() < tol:
            break
    return beta


def _lambda_max(Xs: np.ndarray, time: np.ndarray, ev_idx: np.ndarray) -> float:
    """β=0 时的最大梯度范数，作为 λ 路径的上界（glmnet 惯例）。

    当 alpha >= lambda_max 时，所有系数被收缩到 0。
    """
    n, p = Xs.shape
    g = np.zeros(p)
    for j in range(p):
        for i in ev_idx:
            risk = time >= time[i]
            nr = risk.sum()
            # β=0 时 Breslow 权重为 1/|R_i|
            g[j] += Xs[risk, j].sum() / nr - Xs[i, j]
    g /= n
    return float(np.abs(g).max())


def lasso_cox(X: np.ndarray, time: np.ndarray, event: np.ndarray,
              alpha: float = 0.05, max_iter: int = 500,
              tol: float = 1e-6) -> Tuple[np.ndarray, np.ndarray]:
    """LASSO-Cox：Cox 偏似然 + L1 惩罚，glmnet 坐标下降。

    X: 特征矩阵 (n_samples, n_features)
    time: 生存时间 (n_samples,)
    event: 事件指示 (n_samples,)，1=发生事件
    alpha: L1 惩罚强度 λ（glmnet 语义，目标 (1/n)L + λ‖β‖₁；
           越大越稀疏；建议用 `lasso_cox_path` 交叉验证选 λ）
    max_iter: 最大坐标下降轮数
    tol: 系数变化收敛阈值
    返回：(系数 beta, 被选中的特征下标)
    """
    X = np.asarray(X, float)
    time = np.asarray(time, float)
    event = np.asarray(event, int)
    n, p = X.shape
    Xs, _, X_std = _standardize(X)
    ev_idx = np.where(event == 1)[0]

    beta = _solve(Xs, time, ev_idx, alpha, np.zeros(p), max_iter, tol)

    beta_orig = beta / X_std.ravel()
    selected = np.where(np.abs(beta) > 1e-4)[0]
    return beta_orig, selected


def lasso_cox_path(X: np.ndarray, time: np.ndarray, event: np.ndarray,
                   n_lambda: int = 100, lambda_min_ratio: float = 1e-4,
                   max_iter: int = 500, tol: float = 1e-6
                   ) -> Tuple[np.ndarray, np.ndarray]:
    """LASSO-Cox 正则化路径（glmnet 风格）。

    返回 λ 序列从 lambda_max 递减到 lambda_max·lambda_min_ratio，
    沿路径 warm start 求解，供交叉验证选 λ 或画系数路径图。

    X/time/event 同 `lasso_cox`。
    n_lambda: λ 序列长度
    lambda_min_ratio: 最小 λ / 最大 λ 的比值
    返回：(lambdas 数组 (n_lambda,), beta 矩阵 (n_lambda, n_features))
    """
    X = np.asarray(X, float)
    time = np.asarray(time, float)
    event = np.asarray(event, int)
    n, p = X.shape
    Xs, _, X_std = _standardize(X)
    ev_idx = np.where(event == 1)[0]

    lam_max = _lambda_max(Xs, time, ev_idx)
    lambdas = lam_max * np.exp(np.linspace(0, np.log(lambda_min_ratio), n_lambda))

    beta = np.zeros(p)
    betas = np.zeros((n_lambda, p))
    for k, lam in enumerate(lambdas):
        beta = _solve(Xs, time, ev_idx, lam, beta, max_iter, tol)  # warm start
        betas[k] = beta / X_std.ravel()
    return lambdas, betas


def lasso_cox_ista(X: np.ndarray, time: np.ndarray, event: np.ndarray,
                   alpha: float = 0.1, lr: float = 0.1,
                   n_iter: int = 500) -> Tuple[np.ndarray, np.ndarray]:
    """LASSO-Cox 教学版（ISTA 近端梯度下降）。

    ⚠️ 仅供算法对照：Cox 偏似然非强凸，固定步长 ISTA 可能震荡不收敛。
    正式分析请用 `lasso_cox`（glmnet 坐标下降）或 R glmnet / sksurv。

    参数与返回值同 `lasso_cox`（alpha 语义略有差异，仅作对照）。
    """
    X = np.asarray(X, float)
    time = np.asarray(time, float)
    event = np.asarray(event, int)
    n, p = X.shape

    Xs, _, X_std = _standardize(X)

    def cox_grad(beta):
        lin = Xs @ beta
        grad = np.zeros(p)
        for i in range(n):
            if event[i]:
                risk = time >= time[i]
                w = np.exp(lin[risk] - lin[risk].max())
                wsum = w.sum()
                grad += (Xs[risk] * w[:, None]).sum(axis=0) / wsum - Xs[i]
        return grad

    def soft_threshold(v, lam):
        return np.sign(v) * np.maximum(np.abs(v) - lam, 0.0)

    beta = np.zeros(p)
    for _ in range(n_iter):
        beta = soft_threshold(beta - lr * cox_grad(beta), lr * alpha)

    beta_orig = beta / X_std.ravel()
    selected = np.where(np.abs(beta) > 1e-4)[0]
    return beta_orig, selected
