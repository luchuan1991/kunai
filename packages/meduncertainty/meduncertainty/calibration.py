"""概率校准（Calibration）。

提供 Temperature Scaling / Platt Scaling、期望校准误差 (ECE)、最大校准误差
(MCE)、多类 Brier Score，以及可靠性图数据（供 matplotlib 绘制）。

现代神经网络常"校准不良"（过度自信），温度缩放可无伤准确率地修正。
参考：Guo et al. 2017 (On Calibration of Modern Neural Networks, ICML);
Platt 1999; Naeini et al. 2015 (Beta Calibration)。

用法：
    from meduncertainty import temperature_scaling, expected_calibration_error
    T = temperature_scaling(logits, labels)        # 温度（>1 缓解过度自信）
    ece = expected_calibration_error(probs, labels, n_bins=10)
"""

from typing import Optional, Tuple

import numpy as np
from scipy.optimize import minimize
from scipy.special import softmax as _softmax

__all__ = [
    "temperature_scaling",
    "apply_temperature",
    "platt_scaling",
    "apply_platt",
    "expected_calibration_error",
    "maximum_calibration_error",
    "brier_score",
    "reliability_diagram",
]


def _log_softmax(logits: np.ndarray, T: float) -> np.ndarray:
    """数值稳定的 log-softmax（按温度缩放）。"""
    z = np.asarray(logits, dtype=float) / T
    z = z - z.max(axis=1, keepdims=True)
    return z - np.log(np.exp(z).sum(axis=1, keepdims=True))


def temperature_scaling(
    logits: np.ndarray,
    labels,
    T_init: float = 1.0,
    bounds: Tuple[float, float] = (1e-3, 100.0),
) -> float:
    """在验证集上优化温度 T 最小化 NLL（logsumexp 数值稳定）。

    logits: (n, K)；labels: (n,) 整数类标。
    返回最优 T（T>1 表示原模型过度自信，需"降温"分散概率）。
    """
    logits = np.asarray(logits, dtype=float)
    labels = np.asarray(labels, dtype=int)
    n = len(labels)

    def nll(T):
        ls = _log_softmax(logits, T[0])
        return -float(np.mean(ls[np.arange(n), labels]))

    res = minimize(nll, x0=np.array([T_init]), bounds=[bounds])
    return float(res.x[0])


def apply_temperature(logits: np.ndarray, T: float) -> np.ndarray:
    """用温度 T 缩放 logits → 校准概率。"""
    return _softmax(np.asarray(logits, dtype=float) / T, axis=1)


def platt_scaling(logits: np.ndarray, labels) -> Tuple[float, float]:
    """二分类 Platt 缩放：拟合 p = sigmoid(a·z + b)。返回 (a, b)。"""
    z = np.asarray(logits, dtype=float).ravel()
    y = np.asarray(labels, dtype=float).ravel()

    def nll(params):
        a, b = params
        logit = a * z + b
        p = 1.0 / (1.0 + np.exp(-logit))
        p = np.clip(p, 1e-12, 1 - 1e-12)
        return -float(np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))

    res = minimize(
        nll,
        x0=np.array([1.0, 0.0]),
        bounds=[(1e-3, 1e3), (-50.0, 50.0)],
    )
    return tuple(float(v) for v in res.x)


def apply_platt(logits: np.ndarray, params: Tuple[float, float]) -> np.ndarray:
    """用 Platt 参数 (a, b) 缩放二分类 logits → 校准概率。"""
    a, b = params
    z = np.asarray(logits, dtype=float).ravel()
    return 1.0 / (1.0 + np.exp(-(a * z + b)))


def _bin_indices(conf: np.ndarray, n_bins: int, strategy: str):
    """返回每个样本的 bin 下标（clip 到有效范围），便于向量化 ECE/MCE。"""
    if strategy == "quantile":
        edges = np.unique(np.quantile(conf, np.linspace(0, 1, n_bins + 1)))
        if len(edges) < 2:
            edges = np.linspace(0, 1, n_bins + 1)
    else:
        edges = np.linspace(0, 1, n_bins + 1)
    idx = np.clip(np.digitize(conf, edges) - 1, 0, len(edges) - 2)
    return idx, len(edges) - 1


def expected_calibration_error(
    probs: np.ndarray,
    labels,
    n_bins: int = 10,
    strategy: str = "uniform",
) -> float:
    """ECE：预测置信度与真实准确率的平均偏差（越低越校准好）。"""
    probs = np.asarray(probs, dtype=float)
    labels = np.asarray(labels, dtype=int)
    conf = probs.max(axis=1)
    pred = probs.argmax(axis=1)
    acc = (pred == labels).astype(float)

    idx, n_bins_eff = _bin_indices(conf, n_bins, strategy)
    total = len(labels)
    ece = 0.0
    for b in range(n_bins_eff):
        m = idx == b
        cnt = int(m.sum())
        if cnt == 0:
            continue
        ece += (cnt / total) * abs(acc[m].mean() - conf[m].mean())
    return float(ece)


def maximum_calibration_error(
    probs: np.ndarray,
    labels,
    n_bins: int = 10,
    strategy: str = "uniform",
) -> float:
    """MCE：最坏 bin 的 |准确率 − 置信度|（比 ECE 更保守）。"""
    probs = np.asarray(probs, dtype=float)
    labels = np.asarray(labels, dtype=int)
    conf = probs.max(axis=1)
    pred = probs.argmax(axis=1)
    acc = (pred == labels).astype(float)

    idx, n_bins_eff = _bin_indices(conf, n_bins, strategy)
    mce = 0.0
    for b in range(n_bins_eff):
        m = idx == b
        cnt = int(m.sum())
        if cnt == 0:
            continue
        mce = max(mce, abs(acc[m].mean() - conf[m].mean()))
    return float(mce)


def brier_score(probs: np.ndarray, labels) -> float:
    """多类 Brier Score：均方概率误差（越小越好，最优为 0）。

    Brier = (1/n) Σ_i Σ_k (p_{i,k} − o_{i,k})²，o 为 one-hot 真值。
    """
    probs = np.asarray(probs, dtype=float)
    labels = np.asarray(labels, dtype=int)
    K = probs.shape[1]
    o = np.zeros((len(labels), K), dtype=float)
    o[np.arange(len(labels)), labels] = 1.0
    return float(np.mean(((probs - o) ** 2).sum(axis=1)))


def reliability_diagram(
    probs: np.ndarray,
    labels,
    n_bins: int = 10,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """可靠性图数据：返回 (bin_confidence, bin_accuracy, bin_counts)。

    可直接用 matplotlib 绘制 confidence vs accuracy 折线（理想为 y=x）。
    """
    probs = np.asarray(probs, dtype=float)
    labels = np.asarray(labels, dtype=int)
    conf = probs.max(axis=1)
    pred = probs.argmax(axis=1)
    acc = (pred == labels).astype(float)

    edges = np.linspace(0, 1, n_bins + 1)
    centers, accs, counts = [], [], []
    for i in range(n_bins):
        m = (conf > edges[i]) & (conf <= edges[i + 1])
        cnt = int(m.sum())
        if cnt == 0:
            continue
        centers.append(float(conf[m].mean()))
        accs.append(float(acc[m].mean()))
        counts.append(cnt)
    return np.array(centers), np.array(accs), np.array(counts)
