"""手写 ROC 曲线与 AUC 计算（不依赖 sklearn）。

实现要点：
  - 对预测得分降序排列，在每个唯一阈值处累加 TP/FP，得到 TPR/FPR。
  - AUC 用梯形积分（trapezoidal rule）对 (FPR, TPR) 曲线求面积。
"""
from __future__ import annotations

import numpy as np

# numpy 2.x 移除 np.trapz，1.x 无 np.trapezoid；做版本兼容
_trapz = getattr(np, "trapezoid", None) or getattr(np, "trapz")


def roc_curve(y_true, y_score):
    """
    手写 ROC 曲线。

    对每个唯一的预测得分阈值计算 TPR / FPR。

    Parameters
    ----------
    y_true : array-like
        真实二分类标签（0/1）。
    y_score : array-like
        预测概率（连续得分，越大越倾向正类）。

    Returns
    -------
    fpr : np.ndarray
        假阳性率，长度 = 唯一阈值数 + 1（首点为 0）。
    tpr : np.ndarray
        真阳性率，长度 = 唯一阈值数 + 1（首点为 0）。
    thresholds : np.ndarray
        对应的阈值（降序），长度 = 唯一阈值数。
    """
    y_true = np.asarray(y_true, dtype=float)
    y_score = np.asarray(y_score, dtype=float)

    # 按得分降序排列
    order = np.argsort(y_score)[::-1]
    y_score = y_score[order]
    y_true = y_true[order]

    # 每个"不同得分"作为一个阈值：只在这些位置更新曲线
    distinct = np.where(np.diff(y_score))[0]
    thr_idx = np.r_[distinct, y_true.size - 1]

    tps = np.cumsum(y_true)[thr_idx]          # 截至该阈值的累计真阳性数
    fps = (1 + thr_idx) - tps                 # 累计假阳性数 = 样本数 - 真阳性数

    tpr = tps / tps[-1]                       # 真阳性率
    fpr = fps / fps[-1]                       # 假阳性率
    thresholds = y_score[thr_idx]

    # 曲线从 (0, 0) 起始
    fpr = np.r_[0, fpr]
    tpr = np.r_[0, tpr]

    return fpr, tpr, thresholds


def auc(fpr, tpr):
    """
    用梯形积分计算 ROC 曲线下面积（AUC）。

    AUC = ∫ TPR d(FPR)，等价于随机正例得分高于随机负例得分的概率。

    Parameters
    ----------
    fpr : array-like
        假阳性率序列（需按升序排列，本函数内部会先排序）。
    tpr : array-like
        对应的真阳性率序列。

    Returns
    -------
    float
        AUC 值，范围 [0, 1]。
    """
    fpr = np.asarray(fpr, dtype=float)
    tpr = np.asarray(tpr, dtype=float)
    order = np.argsort(fpr)
    fpr = fpr[order]
    tpr = tpr[order]
    return float(_trapz(tpr, fpr))
