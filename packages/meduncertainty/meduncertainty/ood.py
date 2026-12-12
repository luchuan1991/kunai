"""分布外 (OOD) 检测。

医学模型部署时必然遇到与训练分布不同的输入：罕见病、低质量影像、
非目标人群、标注不一致等。此时模型不应"自信地错判"，而应识别自身
不确定性高、主动转人工或拒绝预测。

EDL 的总不确定性 u = K/S 天然可作 OOD 指标——OOD 样本证据少、u 趋近 1；
同理预测熵、最大概率负值、集成 / MC Dropout 互信息都可作为 OOD 分数。
本模块统一这些分数与评估（ROC / AUROC / PR-AUC、给定 FPR 的 TPR）。

参考：Hendrycks & Gimpel 2017 (Baseline for Detecting Misclassified and
OOD Examples); Sensoy 2018 (EDL 的 u 作 OOD); Lakshminarayanan 2017 (集成)。

用法：
    from meduncertainty import ood_score_edl, suggest_ood_threshold, ood_evaluate
    thr = suggest_ood_threshold(ood_score_edl(id_logits), target_fpr=0.05)
    report = ood_evaluate(ood_score_edl(test_logits), ood_labels,
                          id_scores=ood_score_edl(id_logits))
"""

from typing import Dict, Optional

import numpy as np

__all__ = [
    "ood_score_entropy",
    "ood_score_maxprob",
    "ood_score_edl",
    "ood_score_edl_epistemic",
    "ood_score_mutual_information",
    "suggest_ood_threshold",
    "ood_classify",
    "ood_roc",
    "ood_evaluate",
    "combine_ood_scores",
]


def _trapz(y: np.ndarray, x: np.ndarray) -> float:
    """兼容 numpy 1.x/2.x 的梯形积分。"""
    if hasattr(np, "trapezoid"):
        return float(np.trapezoid(y, x))
    return float(np.trapz(y, x))


def ood_score_entropy(probs: np.ndarray) -> np.ndarray:
    """预测熵（越高越 OOD）。probs: (n, K) → (n,)。"""
    p = np.clip(np.asarray(probs, dtype=float), 1e-12, 1.0)
    return -(p * np.log(p)).sum(axis=1)


def ood_score_maxprob(probs: np.ndarray) -> np.ndarray:
    """最大类概率的负值（越高越 OOD，统一"高=OOD"约定）。"""
    return -np.asarray(probs, dtype=float).max(axis=1)


def ood_score_edl(logits: np.ndarray) -> np.ndarray:
    """EDL 总不确定性 u = K/S（越高越 OOD）。logits: (n, K) 或 (K,)。"""
    from meduncertainty.edl import edl_uncertainty

    return np.asarray(edl_uncertainty(logits), dtype=float).ravel()


def ood_score_edl_epistemic(logits: np.ndarray) -> np.ndarray:
    """EDL 认知不确定性（对分布偏移更敏感，越高越 OOD）。"""
    from meduncertainty.edl import edl_uncertainty_decompose

    _, _, epi = edl_uncertainty_decompose(logits)
    return np.asarray(epi, dtype=float).ravel()


def ood_score_mutual_information(per_sample_probs: np.ndarray) -> np.ndarray:
    """MC Dropout / 集成的互信息（认知不确定性，越高越 OOD）。

    per_sample_probs 形状：
      - 分类 (M, n, K)：返回 (n,) = 预测熵 − 期望熵。
      - 回归 (M, n)    ：返回 (n,) = 预测方差（epistemic 近似）。
    """
    arr = np.asarray(per_sample_probs, dtype=float)
    if arr.ndim == 3:
        mean_p = arr.mean(axis=0)
        p = np.clip(mean_p, 1e-12, 1.0)
        H_mean = -(p * np.log(p)).sum(axis=1)
        p2 = np.clip(arr, 1e-12, 1.0)
        H_each = -(p2 * np.log(p2)).sum(axis=2)
        return H_mean - H_each.mean(axis=0)
    return arr.var(axis=0)


def suggest_ood_threshold(id_scores: np.ndarray, target_fpr: float = 0.05) -> float:
    """由 ID 分数建议阈值：使约 target_fpr 比例的 ID 被误判 OOD（高分侧）。

    取 ID 分数在 (1 − target_fpr) 分位数作为阈值。
    """
    s = np.asarray(id_scores, dtype=float).ravel()
    return float(np.quantile(s, 1.0 - target_fpr))


def ood_classify(scores: np.ndarray, threshold: float) -> np.ndarray:
    """按阈值判定 OOD（True=OOD）。scores 越高越 OOD。"""
    return np.asarray(scores, dtype=float).ravel() > threshold


def _roc_curve_numpy(scores: np.ndarray, y: np.ndarray):
    """纯 numpy ROC 曲线。y: 1=OOD, 0=ID（分数越高越 OOD）。

    返回 (fpr, tpr, thresholds, n_pos, n_neg)。
    """
    s = np.asarray(scores, dtype=float).ravel()
    y = np.asarray(y, dtype=int).ravel()
    n_pos = int(y.sum())
    n_neg = int(len(y) - n_pos)
    if n_pos == 0 or n_neg == 0:
        raise ValueError("ood_labels 必须同时包含 ID(0) 与 OOD(1) 样本")

    order = np.argsort(-s, kind="mergesort")  # 降序：高分先判 OOD
    ys = y[order]
    tps = np.cumsum(ys)
    fps = np.cumsum(1 - ys)
    tpr = np.concatenate([[0.0], tps / n_pos])
    fpr = np.concatenate([[0.0], fps / n_neg])
    thr = np.concatenate([[np.inf], s[order]])
    return fpr, tpr, thr, n_pos, n_neg


def ood_roc(scores: np.ndarray, ood_labels: np.ndarray) -> Dict:
    """计算 ROC 曲线与 AUROC。返回 dict(fpr, tpr, thresholds, auroc)。"""
    fpr, tpr, thr, _, _ = _roc_curve_numpy(scores, ood_labels)
    auroc = _trapz(tpr, fpr)
    return {"fpr": fpr, "tpr": tpr, "thresholds": thr, "auroc": auroc}


def ood_evaluate(
    scores: np.ndarray,
    ood_labels: np.ndarray,
    id_scores: Optional[np.ndarray] = None,
    target_fpr: float = 0.05,
) -> Dict:
    """OOD 综合评估。

    scores: (n,) 测试分数（越高越 OOD）；ood_labels: (n,) 1=OOD/0=ID。
    id_scores: 可选独立 ID 参考集分数，用于建议阈值（默认用测试集 ID 子集）。
    target_fpr: 目标假阳性率（ID 被误判 OOD 的比例）。

    返回：auroc, auprc, threshold（达到 target_fpr 的建议阈值）,
          tpr_at_fpr（该阈值下 OOD 召回率）, fpr_at_threshold, target_fpr。
    """
    fpr, tpr, thr, n_pos, n_neg = _roc_curve_numpy(scores, ood_labels)
    auroc = _trapz(tpr, fpr)

    # PR-AUC（OOD 为正类，recall 为横轴）
    order = np.argsort(tpr, kind="mergesort")
    rec = tpr[order]
    tp = rec * n_pos
    fp = fpr[order] * n_neg
    prec = np.where(tp + fp > 0, tp / (tp + fp + 1e-15), 1.0)
    prec = np.where(rec == 0, 1.0, prec)
    auprc = _trapz(prec, rec)

    # 建议阈值
    if id_scores is not None:
        threshold = suggest_ood_threshold(id_scores, target_fpr)
    else:
        id_mask = np.asarray(ood_labels, dtype=int) == 0
        threshold = (
            suggest_ood_threshold(scores[id_mask], target_fpr)
            if id_mask.sum() > 0
            else float(np.quantile(np.asarray(scores, float), 1.0 - target_fpr))
        )

    s = np.asarray(scores, dtype=float).ravel()
    pred_ood = s > threshold
    y = np.asarray(ood_labels, dtype=int).ravel()
    tp_flag = int(np.logical_and(pred_ood, y == 1).sum())
    fp_flag = int(np.logical_and(pred_ood, y == 0).sum())
    return {
        "auroc": auroc,
        "auprc": auprc,
        "threshold": threshold,
        "tpr_at_fpr": tp_flag / max(n_pos, 1),
        "fpr_at_threshold": fp_flag / max(n_neg, 1),
        "target_fpr": target_fpr,
    }


def combine_ood_scores(score_arrays, weights=None, method: str = "zscore") -> np.ndarray:
    """多方法 OOD 分数融合（缓解单方法偏差，提升鲁棒性）。

    单一 OOD 分数各有盲区（熵对错误校准敏感、EDL u 对极端证据饱和）。
    融合多条信号可得到更稳健的拒绝判据。

    score_arrays: 长度 M 的序列，每元素 (n,) OOD 分数（约定越高越 OOD）。
    method:
      - "zscore"：逐方法标准化 (z=(x−μ)/σ) 后加权平均（默认，消除量纲差）。
      - "rank"   ：转经验分位 [0,1] 后平均（仅保留排序，最稳健）。
      - "max"    ：取各方法最强信号（保守拒绝，适高召回场景）。
    weights: 可选长度 M 的权重（默认等权），自动归一化。

    返回 (n,) 融合分数（越高越 OOD）。
    """
    if len(score_arrays) == 0:
        raise ValueError("score_arrays 不能为空")
    n = np.asarray(score_arrays[0], dtype=float).ravel().shape[0]
    mats = []
    for s in score_arrays:
        s = np.asarray(s, dtype=float).ravel()
        if s.shape[0] != n:
            raise ValueError("所有分数数组长度必须一致")
        if method == "zscore":
            mu, sd = s.mean(), s.std()
            mats.append((s - mu) / (sd + 1e-12))
        elif method == "rank":
            order = s.argsort()
            rank = np.empty(n)
            rank[order] = np.arange(n) / max(n - 1, 1)
            mats.append(rank)
        elif method == "max":
            mats.append(s)
        else:
            raise ValueError(f"未知 method: {method}")
    stacked = np.stack(mats, axis=0)
    if method == "max":
        return stacked.max(axis=0)
    w = np.ones(len(mats)) if weights is None else np.asarray(weights, dtype=float)
    if w.shape[0] != len(mats):
        raise ValueError("weights 长度需与 score_arrays 一致")
    return (stacked * w[:, None]).sum(axis=0) / (w.sum() + 1e-12)
