"""决策曲线分析（Decision Curve Analysis, DCA）。

净获益（net benefit）公式：
    NB = (TP / n) - (FP / n) * (pt / (1 - pt))
其中 pt 为阈值概率，TP/FP 为按"预测概率 >= pt"判定为正类时的真/假阳性数。
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def net_benefit(y_true, y_score, threshold):
    """
    计算单一阈值下的净获益。

    Parameters
    ----------
    y_true : array-like
        真实二分类标签（0/1）。
    y_score : array-like
        预测概率。
    threshold : float
        阈值概率 pt，需满足 0 < pt < 1。

    Returns
    -------
    float
        净获益值。
    """
    y_true = np.asarray(y_true, dtype=float)
    y_score = np.asarray(y_score, dtype=float)
    n = y_true.size

    pred_pos = y_score >= threshold
    tp = float(np.sum(pred_pos & (y_true == 1)))
    fp = float(np.sum(pred_pos & (y_true == 0)))

    nb = (tp / n) - (fp / n) * (threshold / (1.0 - threshold))
    return nb


def dca(y_true, y_score, thresholds=None):
    """
    决策曲线分析：遍历阈值输出净获益，同时给出"全部治疗"与"都不治疗"参考线。

    Parameters
    ----------
    y_true : array-like
        真实二分类标签（0/1）。
    y_score : array-like
        预测概率。
    thresholds : array-like, optional
        阈值序列；默认 0.01~0.99 步长 0.01。

    Returns
    -------
    pandas.DataFrame
        含 threshold、net_benefit、treat_all、treat_none 列。
    """
    y_true = np.asarray(y_true, dtype=float)
    y_score = np.asarray(y_score, dtype=float)
    n = y_true.size

    if thresholds is None:
        thresholds = np.arange(0.01, 1.0, 0.01)
    thresholds = np.asarray(thresholds, dtype=float)

    # "全部治疗"参考线：所有人均判为正类
    n_pos = float(np.sum(y_true == 1))
    n_neg = n - n_pos

    rows = []
    for pt in thresholds:
        if pt >= 1.0:  # 避免除零，1.0 处不定义
            continue
        nb_model = net_benefit(y_true, y_score, pt)
        nb_all = (n_pos / n) - (n_neg / n) * (pt / (1.0 - pt))
        rows.append((pt, nb_model, nb_all, 0.0))

    return pd.DataFrame(rows, columns=["threshold", "net_benefit", "treat_all", "treat_none"])
