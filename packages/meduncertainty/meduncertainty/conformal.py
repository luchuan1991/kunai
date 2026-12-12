"""保形预测（Conformal Prediction）。

提供：
- 分类 split conformal（有限样本覆盖保证）: ``conformal_prediction``
- 类别条件保形预测（处理类别不平衡）: ``conformal_prediction_class_conditional``
- 回归保形预测（预测区间）: ``conformal_regression``
- 自适应（局部）保形回归（异方差区间）: ``conformal_regression_adaptive``
- 局部尺度估计: ``residual_scale_knn``
- 覆盖率 / 平均集大小 / 区间宽度 指标函数

理论：Vovk et al. 2005; Lei et al. 2018 (JRSSB)。在交换性（exchangeability）
假设下，split conformal 给出边际保证 ``P(Y_test ∈ C(X_test)) ≥ 1 − α``；
类别条件版本把该保证下放到每一类，缓解医学阳性样本稀有的不平衡问题。

用法：
    from meduncertainty import conformal_prediction
    pred_sets = conformal_prediction(cal_probs, cal_labels, test_probs, alpha=0.1)
"""

from typing import Dict, List, Optional, Sequence, Set, Tuple

import numpy as np

__all__ = [
    "conformal_prediction",
    "conformal_prediction_class_conditional",
    "conformal_regression",
    "conformal_regression_adaptive",
    "residual_scale_knn",
    "classification_coverage",
    "average_set_size",
    "regression_coverage",
    "average_interval_width",
]


def _quantile_level(n: int, alpha: float) -> float:
    """split conformal 校正分位数水平：(1-α)(1+1/n)，clamp 到 [0, 1]。"""
    return min((1.0 - alpha) * (1.0 + 1.0 / n), 1.0)


def _quantile(values: np.ndarray, level: float) -> float:
    """取上邻分位（method='higher'），避免插值破坏有限样本覆盖保证。"""
    try:
        return float(np.quantile(values, level, method="higher"))
    except TypeError:  # 旧版 numpy 无 method 参数
        k = int(np.ceil(level * len(values)))
        k = min(max(k, 1), len(values))
        return float(np.sort(values)[k - 1])


def conformal_prediction(
    cal_probs: np.ndarray,
    cal_labels: np.ndarray,
    test_probs: np.ndarray,
    alpha: float = 0.1,
    as_matrix: bool = False,
):
    """分类 split conformal：构造 (1-α) 覆盖率的预测集。

    cal_probs:  (n_cal, K)  校准集预测概率
    cal_labels: (n_cal,)    校准集真实标签
    test_probs: (n_test, K) 测试集预测概率
    alpha:      目标错误率（0.1 → 90% 覆盖率）
    as_matrix:  True 时返回 (n_test, K) bool 矩阵（推荐，O(1) 向量化）

    返回：list[set[int]] 或 bool 矩阵。
    """
    cal_probs = np.asarray(cal_probs, dtype=float)
    cal_labels = np.asarray(cal_labels, dtype=int)
    test_probs = np.asarray(test_probs, dtype=float)

    n = len(cal_labels)
    cal_scores = 1.0 - cal_probs[np.arange(n), cal_labels]
    q = _quantile(cal_scores, _quantile_level(n, alpha))

    if as_matrix:
        return (1.0 - test_probs) <= q

    pred_sets: List[Set[int]] = [
        set(np.where(1 - test_probs[i] <= q)[0].tolist())
        for i in range(len(test_probs))
    ]
    return pred_sets


def conformal_prediction_class_conditional(
    cal_probs: np.ndarray,
    cal_labels: np.ndarray,
    test_probs: np.ndarray,
    alpha: float = 0.1,
) -> List[Set[int]]:
    """类别条件保形预测（Mondrian）。逐类计算分位数 q_y，保证每类边际
    覆盖率（医学场景中类别高度不平衡时尤为关键）。

    返回：list[set[int]]，每个测试样本的预测类别集合。
    """
    cal_probs = np.asarray(cal_probs, dtype=float)
    cal_labels = np.asarray(cal_labels, dtype=int)
    test_probs = np.asarray(test_probs, dtype=float)
    K = cal_probs.shape[1]

    qs: Dict[int, float] = {}
    for y in np.unique(cal_labels):
        idx = cal_labels == y
        ny = int(idx.sum())
        if ny == 0:
            continue
        qs[int(y)] = _quantile(1.0 - cal_probs[idx, y], _quantile_level(ny, alpha))

    pred_sets: List[Set[int]] = []
    for i in range(len(test_probs)):
        s: Set[int] = set()
        for k in range(K):
            qk = qs.get(k, np.inf)  # 校准集中未出现的类 → 永不入选（保守）
            if 1 - test_probs[i, k] <= qk:
                s.add(k)
        pred_sets.append(s)
    return pred_sets


def conformal_regression(
    cal_pred: np.ndarray,
    cal_y: np.ndarray,
    test_pred: np.ndarray,
    alpha: float = 0.1,
) -> np.ndarray:
    """回归保形预测（Lei et al. 2018）：返回 (n_test, 2) 预测区间 [lo, hi]。

    cal_pred/cal_y: (n_cal,) 校准集点预测与真值
    test_pred:      (n_test,) 测试集点预测
    """
    cal_pred = np.asarray(cal_pred, dtype=float).ravel()
    cal_y = np.asarray(cal_y, dtype=float).ravel()
    test_pred = np.asarray(test_pred, dtype=float).ravel()

    n = len(cal_y)
    scores = np.abs(cal_y - cal_pred)
    q = _quantile(scores, _quantile_level(n, alpha))
    intervals = np.stack([test_pred - q, test_pred + q], axis=1)
    return intervals


def residual_scale_knn(
    cal_X,
    cal_resid,
    test_X,
    n_neighbors: int = 20,
    min_scale: float = 1e-6,
) -> Tuple[np.ndarray, np.ndarray]:
    """用 k 近邻残差标准差估计局部尺度 σ(x)（异方差信号）。

    对每个点，取其在特征空间中 k 个最近校准点的残差的标准差作为该点的
    局部尺度；无额外模型、纯 scipy cKDTree，适合作自适应保形的 σ(x)。

    cal_X/test_X: (n, d) 特征（1-D 自动升为 (n,1)）
    cal_resid:    (n,) 校准集残差（真值 − 预测）
    返回 (cal_scale, test_scale)，各 (n,)；对 0 尺度加 min_scale 下限。
    """
    from scipy.spatial import cKDTree

    cal_X = np.asarray(cal_X, dtype=float)
    test_X = np.asarray(test_X, dtype=float)
    cal_resid = np.asarray(cal_resid, dtype=float).ravel()
    if cal_X.ndim == 1:
        cal_X = cal_X.reshape(-1, 1)
    if test_X.ndim == 1:
        test_X = test_X.reshape(-1, 1)
    if cal_X.shape[0] != cal_resid.shape[0]:
        raise ValueError("cal_X 与 cal_resid 长度必须一致")

    k = min(max(int(n_neighbors), 1), cal_X.shape[0])
    tree = cKDTree(cal_X)
    _, cal_idx = tree.query(cal_X, k=k)
    _, test_idx = tree.query(test_X, k=k)
    if k == 1:
        cal_scale = np.abs(cal_resid[cal_idx].ravel())
        test_scale = np.abs(cal_resid[test_idx].ravel())
    else:
        cal_scale = cal_resid[cal_idx].std(axis=1)
        test_scale = cal_resid[test_idx].std(axis=1)
    return np.maximum(cal_scale, min_scale), np.maximum(test_scale, min_scale)


def conformal_regression_adaptive(
    cal_pred,
    cal_y,
    test_pred,
    cal_scale,
    test_scale,
    alpha: float = 0.1,
) -> np.ndarray:
    """自适应（局部）保形回归：区间宽度随局部尺度 σ(x) 变化。

    采用归一化非一致性分数 ``|y − ŷ| / σ``（Lei et al. 2018, "locally
    weighted split conformal"），在交换性假设下仍保留有限样本边际覆盖保证
    ``P(Y_test ∈ C(X_test)) ≥ 1 − α``，但区间在异方差大处更宽、小处更窄。

    cal_scale/test_scale: 每点的局部尺度（可用 residual_scale_knn 估计，
                          或由集成方差 / 异方差模型给出）。
    返回 (n_test, 2) 预测区间 [lo, hi]。
    """
    cal_pred = np.asarray(cal_pred, dtype=float).ravel()
    cal_y = np.asarray(cal_y, dtype=float).ravel()
    test_pred = np.asarray(test_pred, dtype=float).ravel()
    cal_scale = np.asarray(cal_scale, dtype=float).ravel()
    test_scale = np.asarray(test_scale, dtype=float).ravel()

    n = cal_y.shape[0]
    if cal_pred.shape[0] != n or cal_scale.shape[0] != n:
        raise ValueError("cal_pred/cal_y/cal_scale 长度必须一致")
    if test_pred.shape[0] != test_scale.shape[0]:
        raise ValueError("test_pred/test_scale 长度必须一致")

    scores = np.abs(cal_y - cal_pred) / np.maximum(cal_scale, 1e-12)
    q = _quantile(scores, _quantile_level(n, alpha))
    width = q * test_scale
    return np.stack([test_pred - width, test_pred + width], axis=1)


# ----------------------------- 评估指标 -----------------------------


def classification_coverage(pred_sets, test_labels: np.ndarray) -> float:
    """预测集覆盖率 = 真实标签落入预测集的比例。"""
    test_labels = np.asarray(test_labels, dtype=int)
    if isinstance(pred_sets, np.ndarray):
        covered = pred_sets[np.arange(len(test_labels)), test_labels].mean()
    else:
        covered = np.mean([y in s for s, y in zip(pred_sets, test_labels)])
    return float(covered)


def average_set_size(pred_sets) -> float:
    """平均预测集大小（越小越精确；=1 时退化为点预测）。"""
    if isinstance(pred_sets, np.ndarray):
        return float(pred_sets.sum(axis=1).mean())
    return float(np.mean([len(s) for s in pred_sets]))


def regression_coverage(intervals: np.ndarray, y_true: np.ndarray) -> float:
    """区间覆盖率 = 真值落入预测区间的比例。"""
    y_true = np.asarray(y_true, dtype=float).ravel()
    lower, upper = intervals[:, 0], intervals[:, 1]
    return float(np.mean((y_true >= lower) & (y_true <= upper)))


def average_interval_width(intervals: np.ndarray) -> float:
    """平均区间宽度（越窄越精确）。"""
    return float(np.mean(intervals[:, 1] - intervals[:, 0]))
