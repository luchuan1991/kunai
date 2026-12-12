"""变量选择：CARS / UVE / SPA。

对应资产库第九十七章（化学计量学变量选择六法）。

用法：
    from medspectra.variable_selection import cars, uve, spa
    idx = cars(X, y, n_iter=30)
"""

from __future__ import annotations

import numpy as np


def _corr_weights(X: np.ndarray, y: np.ndarray) -> np.ndarray:
    """每个变量与 y 的 |相关系数| 作为重要性权重。"""
    Xc = X - X.mean(axis=0)
    yc = y - y.mean()
    xstd = Xc.std(axis=0) + 1e-9
    ystd = yc.std() + 1e-9
    corr = (Xc.T @ yc) / (X.shape[0] * xstd * ystd)
    return np.abs(corr)


def cars(X: np.ndarray, y: np.ndarray, n_iter: int = 30,
         keep_ratio: float = 0.1, seed: int = 0) -> np.ndarray:
    """竞争自适应重加权采样（CARS，简化版）。

    每轮按重要性权重蒙特卡洛采样，指数递减保留比例，选 RMSECV 最小的子集。
    返回最终选中的变量下标。
    """
    X = np.asarray(X, dtype=float)
    y = np.asarray(y, dtype=float)
    rng = np.random.default_rng(seed)
    n_samples, n_var = X.shape
    active = np.arange(n_var)  # 当前活跃变量（原始下标）
    w = _corr_weights(X, y)
    w = w / (w.sum() + 1e-9)

    # 指数递减保留比例序列
    ratios = np.exp(np.linspace(np.log(1.0), np.log(keep_ratio), n_iter))

    best_idx = np.arange(n_var)
    best_err = float("inf")
    for ratio in ratios:
        n_keep = max(2, int(len(active) * ratio))
        if n_keep > len(active):
            n_keep = len(active)
        idx_local = rng.choice(len(active), size=n_keep, replace=False, p=w)
        idx = active[idx_local]
        if len(idx) < 2:
            continue
        # 用简单线性拟合评估（避免每次调 sklearn）
        Xi = X[:, idx]
        beta = np.linalg.lstsq(np.column_stack([np.ones(n_samples), Xi]), y, rcond=None)[0]
        pred = np.column_stack([np.ones(n_samples), Xi]) @ beta
        err = np.mean((pred - y) ** 2)
        if err < best_err:
            best_err = err
            best_idx = idx
        # 下一轮：活跃变量收缩为当前保留集，权重在其上更新
        active = idx
        w = _corr_weights(X[:, active], y)
        w = w / (w.sum() + 1e-9)
    return np.sort(best_idx)


def uve(X: np.ndarray, y: np.ndarray, n_noise: int | None = None,
        seed: int = 0) -> np.ndarray:
    """无信息变量消除（UVE）。

    拼接随机噪声变量，用稳定性 s_j = |mean(b_j)| / std(b_j) 阈值化，
    保留稳定性超过噪声上限的真实变量。
    """
    X = np.asarray(X, dtype=float)
    y = np.asarray(y, dtype=float)
    rng = np.random.default_rng(seed)
    n_samples, n_var = X.shape
    n_noise = n_noise or n_var
    noise = rng.normal(0, 1, (n_samples, n_noise))
    Xaug = np.column_stack([X, noise])

    # 对每个变量做单变量线性回归，得系数；用 bootstrap 估计稳定性
    n_boot = 30
    coefs = np.zeros((n_boot, Xaug.shape[1]))
    for b in range(n_boot):
        idx = rng.integers(0, n_samples, n_samples)
        Xb, yb = Xaug[idx], y[idx]
        beta = np.linalg.lstsq(np.column_stack([np.ones(n_samples), Xb]), yb, rcond=None)[0][1:]
        coefs[b] = beta
    stability = np.abs(coefs.mean(0)) / (coefs.std(0) + 1e-9)

    real_stab = stability[:n_var]
    noise_stab = stability[n_var:]
    threshold = noise_stab.max() if len(noise_stab) else 0.0
    return np.where(real_stab > threshold)[0]


def spa(X: np.ndarray, y: np.ndarray, n_select: int | None = None) -> np.ndarray:
    """连续投影算法（SPA，简化版）。

    贪心选择：从相关性最高的变量出发，逐步加入与已选变量投影残差最大的变量，
    直到选够 n_select 个（默认 10 或变量数的 10%）。
    """
    X = np.asarray(X, dtype=float)
    y = np.asarray(y, dtype=float)
    n_samples, n_var = X.shape
    n_select = n_select or max(3, min(10, n_var // 2))

    w = _corr_weights(X, y)
    remaining = list(range(n_var))
    selected = [int(np.argmax(w))]
    remaining.remove(selected[0])

    while len(selected) < n_select and remaining:
        # 计算每个剩余变量在已选变量张成子空间上的投影残差
        Xsel = X[:, selected]
        max_res = -1.0
        best = remaining[0]
        for j in remaining:
            xj = X[:, j]
            # 正交投影残差
            proj = Xsel @ (np.linalg.lstsq(Xsel, xj, rcond=None)[0])
            res = np.linalg.norm(xj - proj)
            if res > max_res:
                max_res = res
                best = j
        selected.append(best)
        remaining.remove(best)
    return np.sort(selected)
