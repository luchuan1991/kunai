# -*- coding: utf-8 -*-
"""
delong —— DeLong AUC 检验（开源实现）。
"""
import numpy as np
from scipy.stats import norm


def _delong_components(y_true, score):
    """返回 (auc, V10, V01, n_pos, n_neg)。"""
    y = np.asarray(y_true).ravel()
    score = np.asarray(score, dtype=float).ravel()
    n_pos = int(np.sum(y == 1))
    n_neg = int(np.sum(y == 0))
    n = n_pos + n_neg
    if n_pos == 0 or n_neg == 0:
        return float('nan'), None, None, n_pos, n_neg
    idx_pos = np.where(y == 1)[0]
    idx_neg = np.where(y == 0)[0]
    V10 = np.zeros(n)
    V01 = np.zeros(n)
    for i in idx_pos:
        V10[i] = np.sum(score[idx_neg] > score[i]) / n_neg
        V01[i] = np.sum(score[idx_neg] < score[i]) / n_neg
    for i in idx_neg:
        V10[i] = np.sum(score[idx_pos] < score[i]) / n_pos
        V01[i] = np.sum(score[idx_pos] > score[i]) / n_pos
    # AUC (含 ties 0.5)
    diff = score[idx_pos][:, None] - score[idx_neg][None, :]
    auc = (np.sum(diff > 0) + 0.5 * np.sum(diff == 0)) / (n_pos * n_neg)
    return auc, V10, V01, n_pos, n_neg


def delong_roc_test(y_true, score1, score2):
    """比较两个预测分数的 AUC，返回 [(p_value, z_statistic)]。

    方案中通常用 delong_roc_test(...)[0][0] 取 p 值。
    方差/协方差按 DeLong(1988) 结构分量计算：S10/n_pos + S01/n_neg，
    其中 S10/S01 分别只对正/负样本的分量求样本方差。
    """
    auc1, V10_1, V01_1, n_pos, n_neg = _delong_components(y_true, score1)
    auc2, V10_2, V01_2, n_pos, n_neg = _delong_components(y_true, score2)
    if V10_1 is None or V10_2 is None:
        return [(float('nan'), float('nan'))]
    y = np.asarray(y_true).ravel()
    idx_pos = np.where(y == 1)[0]
    idx_neg = np.where(y == 0)[0]
    S10_1 = np.var(V10_1[idx_pos], ddof=1)
    S01_1 = np.var(V01_1[idx_neg], ddof=1)
    S10_2 = np.var(V10_2[idx_pos], ddof=1)
    S01_2 = np.var(V01_2[idx_neg], ddof=1)
    S10_12 = np.cov(V10_1[idx_pos], V10_2[idx_pos], ddof=1)[0, 1]
    S01_12 = np.cov(V01_1[idx_neg], V01_2[idx_neg], ddof=1)[0, 1]
    var1 = S10_1 / n_pos + S01_1 / n_neg
    var2 = S10_2 / n_pos + S01_2 / n_neg
    cov = S10_12 / n_pos + S01_12 / n_neg
    se = np.sqrt(max(var1 + var2 - 2 * cov, 1e-12))
    z = (auc1 - auc2) / se
    p = 2 * (1 - norm.cdf(abs(z)))
    return [(float(p), float(z))]


def calc_95_CI(y_true, score, alpha=0.05, **kwargs):
    """AUC 的 95% 置信区间，返回 (low, high)。"""
    from .metrics import calc_value_95ci
    _, low, high = calc_value_95ci(y_true, score, alpha=alpha)
    return (low, high)
