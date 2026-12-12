"""校准曲线（calibration curve）：按预测概率分箱对比预测均值与实际发生率。"""
from __future__ import annotations

import numpy as np


def calibration_curve(y_true, y_score, n_bins=10):
    """
    按预测概率等宽分箱，输出每箱预测均值与实际事件发生率。

    Parameters
    ----------
    y_true : array-like
        真实二分类标签（0/1）。
    y_score : array-like
        预测概率。
    n_bins : int
        分箱数，默认 10（即 [0, 0.1), ..., [0.9, 1.0]）。

    Returns
    -------
    frac_pos : np.ndarray
        每箱实际发生率（该箱内 y_true 的均值）。
    mean_pred : np.ndarray
        每箱预测概率均值。
    counts : np.ndarray
        每箱样本数。
    """
    y_true = np.asarray(y_true, dtype=float)
    y_score = np.asarray(y_score, dtype=float)

    bins = np.linspace(0.0, 1.0, n_bins + 1)
    bin_idx = np.digitize(y_score, bins) - 1
    bin_idx = np.clip(bin_idx, 0, n_bins - 1)

    frac_pos = np.full(n_bins, np.nan)
    mean_pred = np.full(n_bins, np.nan)
    counts = np.zeros(n_bins, dtype=int)

    for b in range(n_bins):
        mask = bin_idx == b
        counts[b] = int(mask.sum())
        if counts[b] > 0:
            frac_pos[b] = float(y_true[mask].mean())
            mean_pred[b] = float(y_score[mask].mean())

    return frac_pos, mean_pred, counts


def calibration_table(y_true, y_score, n_bins=10):
    """
    返回校准曲线的表格形式（DataFrame），便于保存与展示。

    Returns
    -------
    pandas.DataFrame
        含 bin、n、mean_predicted、observed_rate 列。
    """
    import pandas as pd

    frac_pos, mean_pred, counts = calibration_curve(y_true, y_score, n_bins)
    return pd.DataFrame({
        "bin": np.arange(1, n_bins + 1),
        "n": counts,
        "mean_predicted": mean_pred,
        "observed_rate": frac_pos,
    })
