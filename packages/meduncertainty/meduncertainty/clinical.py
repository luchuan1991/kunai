"""临床决策：不确定性驱动的"转人工"闭环（risk-coverage / selective prediction）。

医学 AI 落地不能只"准"，还要"知道自己不准"。本模块把任意不确定性分数
（EDL 总不确定性 u、MC Dropout 互信息、OOD 分数、校准熵、保形区间宽度等）
转化为**可审计**的转诊/自动判读决策，核心回答三个临床问题：

1. 风险-覆盖曲线：随自动判读比例（coverage）上升，自动判读子集的错误率
   （分类）或误差（回归）如何变化？—— Geifman & El-Yaniv (2017)
   selective prediction 的标准刻画。
2. 给定可容忍的"自信但错"比例（分类 max_risk）或最大误差（回归 max_error），
   最大能自动判读多少（coverage）？对应阈值是多少？超过阈值即转人工。
3. 给定阈值，自动判读比例、转人工比例、自动判读子集的准确率/误差，以及
   最危险的"自信但错误/大误差"样本占比各是多少？

分类 API：`selective_risk_coverage` / `recommend_referral` /
`evaluate_referral` / `apply_referral`（probs + labels）。
回归 API：`selective_risk_coverage_regression` / `recommend_referral_regression`
/ `evaluate_referral_regression` / `apply_referral_regression`（连续预测
preds + y_true），并可用 `uncertainty_from_interval_width` 直接把保形预测
区间宽度转为不确定性信号。

参考：Geifman & El-Yaniv 2017 (Selective Classification for Deep Neural
Networks); 临床 human-in-the-loop 部署范式。

用法：
    from meduncertainty import recommend_referral, evaluate_referral, apply_referral
    rec = recommend_referral(probs, labels, u_edl, max_risk=0.05)
    actions, preds = apply_referral(probs, u_edl, rec["threshold"])

    from meduncertainty import recommend_referral_regression, uncertainty_from_interval_width
    u = uncertainty_from_interval_width(intervals)      # 保形区间宽度→不确定性
    rec = recommend_referral_regression(pred, y_true, u, max_error=2.0, metric="mae")
"""

from typing import Dict, Optional, Tuple

import numpy as np

__all__ = [
    # 分类转诊
    "selective_risk_coverage",
    "selective_error_at_coverage",
    "recommend_referral",
    "evaluate_referral",
    "apply_referral",
    # 回归转诊
    "selective_risk_coverage_regression",
    "recommend_referral_regression",
    "evaluate_referral_regression",
    "apply_referral_regression",
    "uncertainty_from_interval_width",
    # 融合信号 → 转诊一体化
    "recommend_referral_from_scores",
]

_REGRESSION_METRICS = ("mae", "mse", "rmse")


def _argmax_pred(probs: np.ndarray) -> np.ndarray:
    return np.asarray(probs, dtype=float).argmax(1)


def _check_shapes(probs: np.ndarray, labels: np.ndarray, uncertainty: np.ndarray) -> int:
    probs = np.asarray(probs, dtype=float)
    labels = np.asarray(labels, dtype=int).ravel()
    u = np.asarray(uncertainty, dtype=float).ravel()
    n = probs.shape[0]
    if u.shape[0] != n or labels.shape[0] != n:
        raise ValueError("probs/labels/uncertainty 长度必须一致")
    return n


def _check_pair(a, b, uncertainty, a_name: str, b_name: str) -> int:
    a = np.asarray(a, dtype=float).ravel()
    b = np.asarray(b, dtype=float).ravel()
    u = np.asarray(uncertainty, dtype=float).ravel()
    n = a.shape[0]
    if b.shape[0] != n or u.shape[0] != n:
        raise ValueError(f"{a_name}/{b_name}/uncertainty 长度必须一致")
    return n


def _prefix_mean(values, uncertainty) -> Tuple[np.ndarray, np.ndarray]:
    """按 uncertainty 升序排列 values，返回 (coverage, 逐前缀均值)。

    coverage: (n+1,) ∈ [0,1]；prefix_mean: (n+1,)，prefix_mean[0]=0（空集）。
    """
    u = np.asarray(uncertainty, dtype=float).ravel()
    v = np.asarray(values, dtype=float).ravel()
    n = v.shape[0]
    if u.shape[0] != n:
        raise ValueError("values/uncertainty 长度必须一致")
    order = np.argsort(u, kind="mergesort")  # 升序：最确定在前
    vs = v[order]
    cum = np.concatenate([[0.0], np.cumsum(vs)])
    idx = np.arange(n + 1)
    safe = np.where(idx > 0, idx, 1)  # 避免 0/0
    mean = np.where(idx > 0, cum / safe, 0.0)
    return idx / n, mean


# ---------------------------------------------------------------------------
# 分类转诊（risk = 错误率）
# ---------------------------------------------------------------------------
def selective_risk_coverage(
    probs,
    labels,
    uncertainty,
) -> Dict[str, np.ndarray]:
    """计算分类风险-覆盖（selective prediction）曲线数据。

    uncertainty: (n,) 越高表示越不确定（与"转人工"同方向）。
    按不确定性升序排序后，自前 1..n 个"最确定"样本被自动判读，其余转诊。

    返回 dict：
      coverage          : (n+1,) 自动判读比例 [0, 1]，含 0 与 1
      risk              : (n+1,) 自动判读子集的错误率（selective risk）
      selective_accuracy: (n+1,) = 1 - risk
    """
    probs = np.asarray(probs, dtype=float)
    labels = np.asarray(labels, dtype=int).ravel()
    u = np.asarray(uncertainty, dtype=float).ravel()
    n = _check_shapes(probs, labels, u)

    pred = _argmax_pred(probs)
    correct = (pred == labels).astype(float)
    cov, acc = _prefix_mean(correct, u)
    risk = 1.0 - acc
    risk[0] = 0.0  # 空集无风险
    return {
        "coverage": cov,
        "risk": risk,
        "selective_accuracy": 1.0 - risk,
    }


def selective_error_at_coverage(
    probs,
    labels,
    uncertainty,
    target_coverage: float,
) -> float:
    """给定目标覆盖（自动判读比例），返回可实现的自动判读子集错误率（线性插值）。"""
    if target_coverage <= 0.0:
        return 0.0
    rc = selective_risk_coverage(probs, labels, uncertainty)
    if target_coverage >= 1.0:
        return float(rc["risk"][-1])
    return float(np.interp(target_coverage, rc["coverage"], rc["risk"]))


def recommend_referral(
    probs,
    labels,
    uncertainty,
    max_risk: float = 0.05,
) -> Dict[str, float]:
    """给定最大可容忍自判读错误率，推荐最大可自动判读比例与对应阈值。

    在按不确定性升序排列的样本中，找到"自动判读子集错误率 ≤ max_risk"的
    最大前缀，其规模即推荐自动判读比例；对应阈值为该前缀中最大的不确定性
    （u ≤ threshold 自动判读，u > threshold 转人工）。

    返回 dict：coverage（推荐自动判读比例）、refer_rate（转诊比例）、
              threshold（不确定性阈值）、selective_accuracy（该比例下自判读
              准确率）、max_risk（输入的风险容忍）。
    """
    if not (0.0 <= max_risk <= 1.0):
        raise ValueError("max_risk 必须在 [0, 1]")
    rc = selective_risk_coverage(probs, labels, uncertainty)
    risk = rc["risk"]
    u = np.asarray(uncertainty, dtype=float).ravel()
    n = u.shape[0]

    valid = np.where(risk <= max_risk)[0]
    if valid.size == 0 or int(valid[-1]) == 0:
        # 即使只处理 1 个样本也超风险 → 全部转诊
        return {
            "coverage": 0.0,
            "refer_rate": 1.0,
            "threshold": float(u.min()) - 1.0,
            "selective_accuracy": 1.0,
            "max_risk": max_risk,
        }
    idx = int(valid[-1])  # 最大可行前缀长度（cov[idx] = idx/n）
    sorted_u = np.sort(u)
    threshold = float(sorted_u[idx - 1])  # 前 idx 个（最确定）自动判读
    return {
        "coverage": idx / n,
        "refer_rate": 1.0 - idx / n,
        "threshold": threshold,
        "selective_accuracy": float(1.0 - risk[idx]),
        "max_risk": max_risk,
    }


def evaluate_referral(
    probs,
    labels,
    uncertainty,
    threshold: float,
) -> Dict[str, float]:
    """给定不确定性阈值，评估分类转诊/自动判读方案的核心指标。

    自动判读：u ≤ threshold；转人工：u > threshold。

    返回 dict：
      coverage           : 自动判读比例
      refer_rate         : 转人工比例
      full_accuracy      : 全体 argmax 准确率（模型本身能力上限参考）
      selective_accuracy : 自动判读子集准确率（P(correct | auto)）
      unsafe_auto_rate   : "自信但错误"样本占全体比例（= P(auto ∧ wrong)，漏诊风险）
    """
    probs = np.asarray(probs, dtype=float)
    labels = np.asarray(labels, dtype=int).ravel()
    u = np.asarray(uncertainty, dtype=float).ravel()
    n = _check_shapes(probs, labels, u)

    pred = _argmax_pred(probs)
    correct = (pred == labels).astype(float)
    wrong = correct < 0.5
    auto = u <= threshold
    refer = ~auto

    full_acc = float(correct.mean())
    if auto.sum() > 0:
        sel_acc = float(correct[auto].mean())
    else:
        sel_acc = float("nan")
    # 危险：模型自信（自动判读）却判错 —— 直接对应漏诊/误诊风险
    unsafe_auto_rate = float((wrong & auto).mean())
    return {
        "coverage": float(auto.mean()),
        "refer_rate": float(refer.mean()),
        "full_accuracy": full_acc,
        "selective_accuracy": sel_acc,
        "unsafe_auto_rate": unsafe_auto_rate,
    }


def apply_referral(
    probs,
    uncertainty,
    threshold: float,
) -> Tuple[np.ndarray, np.ndarray]:
    """按阈值产出逐样本动作与预测。

    返回 (actions, preds)：
      actions: (n,) "auto"（自动判读）或 "refer"（转人工复核）
      preds  : (n,) argmax 预测类标（供自动判读分支使用）
    """
    probs = np.asarray(probs, dtype=float)
    u = np.asarray(uncertainty, dtype=float).ravel()
    preds = _argmax_pred(probs)
    actions = np.where(u <= threshold, "auto", "refer").astype(str)
    return actions, preds


# ---------------------------------------------------------------------------
# 回归转诊（risk = 误差幅度，mae/mse/rmse）
# ---------------------------------------------------------------------------
def _regression_loss(err: np.ndarray, metric: str) -> np.ndarray:
    if metric == "mae":
        return np.abs(err)
    if metric in ("mse", "rmse"):
        return err ** 2
    raise ValueError(f"未知 metric: {metric}，可选 {_REGRESSION_METRICS}")


def _compute_metric(err: np.ndarray, metric: str) -> float:
    if metric == "mae":
        return float(np.mean(np.abs(err)))
    if metric == "mse":
        return float(np.mean(err ** 2))
    if metric == "rmse":
        return float(np.sqrt(np.mean(err ** 2)))
    raise ValueError(f"未知 metric: {metric}，可选 {_REGRESSION_METRICS}")


def selective_risk_coverage_regression(
    preds,
    y_true,
    uncertainty,
    metric: str = "mae",
) -> Dict[str, np.ndarray]:
    """计算回归风险-覆盖曲线（selective prediction for regression）。

    uncertainty: (n,) 越高越不确定。按升序排序后，自前 1..n 个"最确定"
    样本自动判读，其余转诊；risk 为自动判读子集的误差（mae/mse/rmse）。

    返回 dict：coverage (n+1,)、risk (n+1,)、metric。
    """
    preds = np.asarray(preds, dtype=float).ravel()
    y = np.asarray(y_true, dtype=float).ravel()
    u = np.asarray(uncertainty, dtype=float).ravel()
    n = _check_pair(preds, y, u, "preds", "y_true")

    err = preds - y
    loss = _regression_loss(err, metric)
    cov, mean_loss = _prefix_mean(loss, u)
    risk = np.sqrt(mean_loss) if metric == "rmse" else mean_loss
    risk[0] = 0.0
    return {"coverage": cov, "risk": risk, "metric": metric}


def recommend_referral_regression(
    preds,
    y_true,
    uncertainty,
    max_error: float = 2.0,
    metric: str = "mae",
) -> Dict[str, float]:
    """给定最大可容忍误差，推荐最大可自动判读比例与对应阈值。

    返回 dict：coverage、refer_rate、threshold、selective_error（该比例下
              自动判读子集误差）、max_error、metric。
    """
    if max_error < 0.0:
        raise ValueError("max_error 必须 ≥ 0")
    rc = selective_risk_coverage_regression(preds, y_true, uncertainty, metric)
    risk = rc["risk"]
    u = np.asarray(uncertainty, dtype=float).ravel()
    n = u.shape[0]

    valid = np.where(risk <= max_error)[0]
    if valid.size == 0 or int(valid[-1]) == 0:
        return {
            "coverage": 0.0,
            "refer_rate": 1.0,
            "threshold": float(u.min()) - 1.0,
            "selective_error": 0.0,
            "max_error": max_error,
            "metric": metric,
        }
    idx = int(valid[-1])
    sorted_u = np.sort(u)
    threshold = float(sorted_u[idx - 1])
    return {
        "coverage": idx / n,
        "refer_rate": 1.0 - idx / n,
        "threshold": threshold,
        "selective_error": float(risk[idx]),
        "max_error": max_error,
        "metric": metric,
    }


def evaluate_referral_regression(
    preds,
    y_true,
    uncertainty,
    threshold: float,
    metric: str = "mae",
    error_tolerance: Optional[float] = None,
) -> Dict[str, float]:
    """给定不确定性阈值，评估回归转诊方案的核心指标。

    自动判读：u ≤ threshold；转人工：u > threshold。
    error_tolerance：判定"过大误差"的绝对阈值；默认取全体 |误差| 的 90 分位
    （即误差排进前 10% 视为不可接受）。

    返回 dict：
      coverage             : 自动判读比例
      refer_rate           : 转人工比例
      full_error           : 全体预测误差（metric）
      selective_error      : 自动判读子集误差（metric）
      error_tolerance      : 实际采用的大误差阈值
      unsafe_auto_rate     : 自动判读且误差超阈的样本占全体比例（漏诊风险）
      excessive_auto_rate  : 自动判读子集中误差超阈的比例
    """
    preds = np.asarray(preds, dtype=float).ravel()
    y = np.asarray(y_true, dtype=float).ravel()
    u = np.asarray(uncertainty, dtype=float).ravel()
    n = _check_pair(preds, y, u, "preds", "y_true")

    err = preds - y
    auto = u <= threshold
    refer = ~auto

    full_error = _compute_metric(err, metric)
    if auto.sum() > 0:
        selective_error = _compute_metric(err[auto], metric)
    else:
        selective_error = float("nan")

    tol = (
        error_tolerance
        if error_tolerance is not None
        else float(np.quantile(np.abs(err), 0.9))
    )
    excessive = np.abs(err) > tol
    unsafe_auto_rate = float((excessive & auto).mean())
    if auto.sum() > 0:
        excessive_auto_rate = float(excessive[auto].mean())
    else:
        excessive_auto_rate = float("nan")

    return {
        "coverage": float(auto.mean()),
        "refer_rate": float(refer.mean()),
        "full_error": full_error,
        "selective_error": selective_error,
        "error_tolerance": tol,
        "unsafe_auto_rate": unsafe_auto_rate,
        "excessive_auto_rate": excessive_auto_rate,
    }


def apply_referral_regression(
    preds,
    uncertainty,
    threshold: float,
) -> Tuple[np.ndarray, np.ndarray]:
    """按阈值产出回归逐样本动作与连续预测。

    返回 (actions, preds)：actions 为 "auto"/"refer"；preds 为连续预测值
    （透传，供自动判读分支使用）。
    """
    preds = np.asarray(preds, dtype=float).ravel()
    u = np.asarray(uncertainty, dtype=float).ravel()
    actions = np.where(u <= threshold, "auto", "refer").astype(str)
    return actions, preds


def uncertainty_from_interval_width(intervals) -> np.ndarray:
    """把保形回归预测区间转成不确定性分数（区间越宽越不确定）。

    intervals: (n, 2) [lo, hi]（conformal_regression 的输出）。
    返回 (n,) 宽度 hi − lo。
    """
    arr = np.asarray(intervals, dtype=float)
    if arr.ndim != 2 or arr.shape[1] < 2:
        raise ValueError("intervals 需为 (n, 2) 的 [lo, hi] 数组")
    return arr[:, 1] - arr[:, 0]


def recommend_referral_from_scores(
    probs,
    labels,
    score_arrays,
    weights=None,
    method: str = "zscore",
    max_risk: float = 0.05,
) -> Dict[str, float]:
    """融合多路不确定性分数后，直接驱动转诊推荐（一体化工作流）。

    先 `combine_ood_scores` 融合 score_arrays（如 EDL u、预测熵、认知不确定
    性、MC Dropout 互信息等多路 OOD/不确定性信号），再把融合分数作为
    `recommend_referral` 的不确定性输入，反解最大可自动判读比例与阈值。

    score_arrays: 长度 M 的序列，每元素 (n,) 不确定性（越高越不确定）。
    method/weights: 见 combine_ood_scores（zscore/rank/max）。
    返回 recommend_referral 的 dict（另附 fused_scores 供复现）。

    注：score_arrays 各分数无需同量纲，zscore 融合已消除量纲差；推荐阈值
    与融合分数同量纲，可直接作部署判据。
    """
    from meduncertainty.ood import combine_ood_scores

    fused = combine_ood_scores(score_arrays, weights=weights, method=method)
    rec = recommend_referral(probs, labels, fused, max_risk=max_risk)
    rec["fused_scores"] = fused
    rec["method"] = method
    return rec
