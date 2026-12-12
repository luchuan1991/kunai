"""EDL 证据深度学习（Evidential Deep Learning）。

对应资产库第七十八章。用 Dirichlet 分布替代 softmax，单次前向即得预测
概率与不确定性，并将不确定性分解为 **认知（epistemic）** 与 **随机
（aleatoric）** 两部分（Sensoy et al., 2018, AAAI; 另见附件材料）。

核心公式：
    e   = softplus(logits)         # 证据量（非负）
    α_k = e_k + 1                  # Dirichlet 第 k 类参数
    S   = Σ α_k                   # 总证据强度
    p_k = α_k / S                 # 预测概率
    u   = K / S                   # 总不确定性（证据少 → u 大）

不确定性分解（Dirichlet 期望熵闭式，digamma ψ）：
    U_aleatoric = Σ_k p_k·(ψ(S) − ψ(α_k))       # 数据固有噪声（期望熵）
    U_epistemic = H(E[p]) − U_aleatoric          # 认知（模型知识缺口），clip≥0
    H(E[p])     = −Σ_k p_k·log p_k               # 预测分布熵

训练损失（Bayes 风险 + 证据正则，Sensoy 2018）：
    L = Σ_k ((α_k − o_k)/S)²  +  λ·KL(Dir(α)‖Dir(1))
其中 o_k 为 one-hot 标签，KL 为 Dirichlet 到均匀分布散度。正则项惩罚
"过度自信的错误证据"，迫使模型在不确定时降低证据（→ 高 u）。

用法：
    from meduncertainty import edl_predict, edl_uncertainty_decompose, edl_loss
    prob, u = edl_predict(logits)                       # u 可直接当"转人工"阈值
    total, alea, epi = edl_uncertainty_decompose(logits)
    loss = edl_loss(logits, labels, lambda_reg=0.2)
"""

from typing import Tuple

import numpy as np
from scipy.special import digamma, gammaln

__all__ = [
    "edl_predict",
    "edl_uncertainty",
    "edl_uncertainty_decompose",
    "edl_loss",
]


def _evidence(logits: np.ndarray) -> np.ndarray:
    """logits → 证据量（softplus，数值稳定 log(1+exp(x))）。"""
    return np.logaddexp(0.0, np.asarray(logits, dtype=float))


def _dirichlet_params(logits: np.ndarray):
    """返回 (alpha, S, prob)，并支持 (K,) 输入自动升维。"""
    lg = np.asarray(logits, dtype=float)
    if lg.ndim == 1:
        lg = lg.reshape(1, -1)
    e = _evidence(lg)
    alpha = e + 1.0
    S = alpha.sum(axis=1, keepdims=True)
    prob = alpha / S
    return alpha, S, prob


def edl_predict(logits: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """EDL 预测：返回 (预测概率, 不确定性 u=K/S)。

    logits: (n, K) 或 (K,)，网络原始输出（未过 softmax）。
    返回概率 p_k = α_k/S，不确定性 u = K/S。single 输入时返回
    (1d-prob, float) 以兼容原 API。
    """
    single = np.asarray(logits).ndim == 1
    alpha, S, prob = _dirichlet_params(logits)
    K = alpha.shape[1]
    uncertainty = (K / S).ravel()
    if single:
        return prob.ravel(), float(uncertainty[0])
    return prob, uncertainty


def edl_uncertainty(logits: np.ndarray) -> np.ndarray:
    """仅返回 EDL 总不确定性 u = K/S（array 或 float）。"""
    single = np.asarray(logits).ndim == 1
    alpha, S, _ = _dirichlet_params(logits)
    K = alpha.shape[1]
    u = (K / S).ravel()
    return float(u[0]) if single else u


def edl_uncertainty_decompose(logits: np.ndarray):
    """不确定性分解：返回 (total, aleatoric, epistemic)。

    - total:     u = K/S，∈(0,1]，最稳健的临床"转人工"阈值（单调、非负）。
    - aleatoric: 期望熵（数据噪声），≥0 近似。
    - epistemic: H(E[p]) − aleatoric，clip≥0（认知缺口，低证据时趋近 total）。
    single 输入时三个值均为 float。
    """
    single = np.asarray(logits).ndim == 1
    alpha, S, prob = _dirichlet_params(logits)
    K = alpha.shape[1]
    eps = 1e-12
    p = np.clip(prob, eps, 1.0)

    total = (K / S).ravel()
    # 期望熵（随机不确定性）
    aleatoric = (prob * (digamma(S) - digamma(alpha))).sum(axis=1)
    aleatoric = np.clip(aleatoric, 0.0, None)
    # 预测分布熵
    H = -(p * np.log(p)).sum(axis=1)
    epistemic = np.clip(H - aleatoric, 0.0, None)

    if single:
        return float(total[0]), float(aleatoric[0]), float(epistemic[0])
    return total, aleatoric, epistemic


def _kl_dirichlet_uniform(alpha: np.ndarray) -> np.ndarray:
    """KL(Dir(α) ‖ Dir(1...1))，非负，解析闭式。"""
    S = alpha.sum(axis=1)
    # Γ(1)=1 → log Γ(1)=0，对应均匀先验项省略
    kl = (
        gammaln(alpha).sum(axis=1)
        - gammaln(S)
        + ((alpha - 1.0) * (digamma(alpha) - digamma(S[:, None]))).sum(axis=1)
    )
    return np.clip(kl, 0.0, None)


def edl_loss(
    logits: np.ndarray,
    labels,
    lambda_reg: float = 0.2,
    reduction: str = "mean",
):
    """EDL 训练损失（Sensoy 2018）。

    logits: (n, K) 网络原始输出；labels: (n,) 整数类标 或 (n, K) one-hot。
    lambda_reg: 证据正则系数（训练时可按步数退火，见 torch_edl.EDLLoss）。

    返回：标量（reduction="mean"/"sum"）或 per-sample 数组。
    """
    lg = np.asarray(logits, dtype=float)
    n, K = lg.shape
    labels = np.asarray(labels)
    if labels.ndim == 1:
        o = np.zeros((n, K), dtype=float)
        o[np.arange(n), labels.astype(int)] = 1.0
    else:
        o = labels.astype(float)

    alpha, S, prob = _dirichlet_params(lg)
    # 误差项 L_err = Σ_k ((α_k − o_k)/S)²
    err = ((alpha - o) / S) ** 2
    # 证据正则项 KL(Dir(α) ‖ 均匀)
    reg = _kl_dirichlet_uniform(alpha)
    loss = err.sum(axis=1) + lambda_reg * reg

    if reduction == "mean":
        return float(loss.mean())
    if reduction == "sum":
        return float(loss.sum())
    return loss
