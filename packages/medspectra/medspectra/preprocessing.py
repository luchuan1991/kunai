"""光谱预处理：SNV / MSC / Savitzky-Golay 平滑 / 导数。

对应资产库第九十七章（化学计量学预处理六法）。

用法：
    from medspectra import snv, msc, savgol, derivative
    X_snv = snv(X)          # 标准正态变量（逐样本）
    X_msc = msc(X)          # 多元散射校正（逐样本，参考=平均光谱）
    x_sm = savgol(x, 15, 3) # SG 平滑
    X_d1 = derivative(X, order=1)
"""

from __future__ import annotations

import numpy as np


def snv(X: np.ndarray) -> np.ndarray:
    """标准正态变量变换（Standard Normal Variate）：逐样本减去均值、除以标准差。"""
    X = np.asarray(X, dtype=float)
    mu = X.mean(axis=1, keepdims=True)
    sd = X.std(axis=1, keepdims=True) + 1e-9
    return (X - mu) / sd


def msc(X: np.ndarray, ref: np.ndarray | None = None) -> np.ndarray:
    """多元散射校正（Multiplicative Scatter Correction）。

    对每个样本光谱拟合 x = a + b * ref，校正为 (x - a) / b。
    默认参考光谱为全体样本平均。
    """
    X = np.asarray(X, dtype=float)
    if ref is None:
        ref = X.mean(axis=0)
    ref = np.asarray(ref, dtype=float)
    out = np.empty_like(X)
    for i, x in enumerate(X):
        b = np.vstack([np.ones_like(ref), ref]).T
        coef, *_ = np.linalg.lstsq(b, x, rcond=None)
        a, bb = coef
        out[i] = (x - a) / (bb + 1e-9)
    return out


def savgol(x: np.ndarray, window: int = 15, polyorder: int = 3) -> np.ndarray:
    """Savitzky-Golay 平滑（用 scipy）。"""
    x = np.asarray(x, dtype=float)
    try:
        from scipy.signal import savgol_filter
        return savgol_filter(x, window, polyorder)
    except ImportError:
        # 兜底：简单移动平均
        w = max(3, window)
        k = np.ones(w) / w
        return np.convolve(x, k, mode="same")


def derivative(X: np.ndarray, order: int = 1, gap: int = 1) -> np.ndarray:
    """光谱导数（一阶/二阶），用差分近似。order: 1|2。"""
    X = np.asarray(X, dtype=float)
    if order == 1:
        return np.gradient(X, gap, axis=1)
    elif order == 2:
        d1 = np.gradient(X, gap, axis=1)
        return np.gradient(d1, gap, axis=1)
    else:
        raise ValueError("order 仅支持 1 或 2")
