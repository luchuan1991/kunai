"""贝叶斯式不确定性（经典确定性估计方法）。

提供 Deep Ensembles 与 MC Dropout 的不确定性分解。这两类方法不需要修改
网络结构，仅靠"多次前向"即可把不确定性分解为 **总（predictive entropy）**
与 **认知（mutual information）** 两部分，是临床模型落地最实用的工具。

参考：Gal & Ghahramani 2016 (Dropout as Bayesian Approximation);
Lakshminarayanan et al. 2017 (Deep Ensembles, NeurIPS)。

用法：
    from meduncertainty import mc_dropout_uncertainty
    out = mc_dropout_uncertainty(samples)   # samples: (T, n, K)
    # out["mutual_information"] 高 → 认知不确定 → 建议转人工
"""

from typing import Dict

import numpy as np

__all__ = ["ensemble_uncertainty", "mc_dropout_uncertainty"]


def _entropy(p: np.ndarray) -> np.ndarray:
    """沿最后一轴计算香农熵，p 已做安全 clip。"""
    p = np.clip(p, 1e-12, 1.0)
    return -np.sum(p * np.log(p), axis=-1)


def ensemble_uncertainty(predictions: np.ndarray) -> Dict[str, np.ndarray]:
    """Deep Ensembles 不确定性。

    predictions: (M, n, K) M 个独立模型输出的概率。
    返回：
        mean_prob:           (n, K) 集成平均概率
        predictive_entropy: (n,)   总不确定性 H(E[p])
        epistemic_variance: (n,)   集成预测方差的期望（认知不确定性的代理）
    """
    preds = np.asarray(predictions, dtype=float)
    if preds.ndim != 3:
        raise ValueError("predictions 形状应为 (M, n, K)")

    mean_p = preds.mean(axis=0)
    H = _entropy(mean_p)
    # 集成认知不确定性：各成员预测与集成均值之差的二阶矩
    var = np.mean(np.sum((preds - mean_p[None]) ** 2, axis=-1), axis=0)
    return {
        "mean_prob": mean_p,
        "predictive_entropy": H,
        "epistemic_variance": var,
    }


def mc_dropout_uncertainty(samples: np.ndarray) -> Dict[str, np.ndarray]:
    """MC Dropout 不确定性分解。

    samples: (T, n, K) T 次随机前向（开启 dropout）得到的概率。
    返回：
        mean_prob:         (n, K)   平均预测概率
        predictive_entropy:(n,)     总不确定性 H(E[p])
        expected_entropy:  (n,)     期望熵 E[H(p)]（随机/数据噪声）
        mutual_information:(n,)     H(E[p]) − E[H(p)]（认知不确定性，clip≥0）
    """
    s = np.asarray(samples, dtype=float)
    if s.ndim != 3:
        raise ValueError("samples 形状应为 (T, n, K)")

    mean_p = s.mean(axis=0)
    pred_H = _entropy(mean_p)            # 总不确定性
    exp_H = np.mean(_entropy(s), axis=0)  # 期望熵（随机）
    mi = np.clip(pred_H - exp_H, 0.0, None)  # 互信息（认知）
    return {
        "mean_prob": mean_p,
        "predictive_entropy": pred_H,
        "expected_entropy": exp_H,
        "mutual_information": mi,
    }
