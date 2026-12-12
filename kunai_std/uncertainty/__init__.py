"""不确定性量化：保形预测、温度校准、ECE、选择性预测。

临床场景为什么需要
----------------
"模型说 0.8" 不等于 "80% 把握"。本模块回答三个必须回答的问题：

1. **这个 0.8 准不准？**（校准：ECE、温度缩放、可靠性曲线）
2. **单例预测能给出区间/集合吗？**（保形预测：分布无关、有限样本保证）
3. **不敢确定时能不能拒答？**（选择性预测：风险-覆盖率曲线）

只依赖 numpy/scipy；保形预测不需要任何模型内部信息（黑箱可用）。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import optimize, stats as st

from ..core.config import RunContext
from ..core.result import Result


# ---------------------------------------------------------------------------
# 校准
# ---------------------------------------------------------------------------
def ece(y: np.ndarray | pd.Series, prob: np.ndarray | pd.Series, n_bins: int = 10) -> dict:
    """期望校准误差（ECE）与最大校准误差（MCE）。"""
    y = np.asarray(y, dtype=float)
    p = np.asarray(prob, dtype=float)
    edges = np.quantile(p, np.linspace(0, 1, n_bins + 1))
    edges = np.unique(edges)
    if len(edges) < 2:          # 预测值恒定（例如全部 0.9）：单箱退化处理
        edges = np.array([-np.inf, np.inf])
    idx = np.clip(np.digitize(p, edges[1:-1]), 0, max(len(edges) - 2, 0))
    ece_v, mce_v, rows = 0.0, 0.0, []
    for b in range(len(edges) - 1):
        m = idx == b
        if not m.any():
            continue
        gap = abs(y[m].mean() - p[m].mean())
        ece_v += gap * m.mean()
        mce_v = max(mce_v, gap)
        rows.append({"bin": b + 1, "n": int(m.sum()), "mean_pred": round(float(p[m].mean()), 4),
                     "observed": round(float(y[m].mean()), 4), "gap": round(float(gap), 4)})
    return {"ece": float(ece_v), "mce": float(mce_v), "bins": pd.DataFrame(rows)}


def temperature_scale(logits: np.ndarray | pd.Series, y: np.ndarray | pd.Series, l2: float = 0.0) -> dict:
    """温度缩放（单参数校准）。返回温度 T 与校准后的概率。

    ``T>1`` 表示原模型过度自信（常见）；``T<1`` 表示过度保守。
    """
    z = np.asarray(logits, dtype=float)
    if z.ndim == 1:
        z = np.column_stack([-z / 2, z / 2])
    y = np.asarray(y, dtype=int)

    def nll(log_t: float) -> float:
        t = np.exp(log_t)
        s = z / t
        s = s - s.max(axis=1, keepdims=True)
        logp = s - np.log(np.exp(s).sum(axis=1, keepdims=True))
        return float(-logp[np.arange(len(y)), y].mean() + l2 * log_t**2)

    res = optimize.minimize_scalar(nll, bounds=(-2, 2), method="bounded")
    t = float(np.exp(res.x))
    s = z / t
    s = s - s.max(axis=1, keepdims=True)
    prob = np.exp(s) / np.exp(s).sum(axis=1, keepdims=True)
    return {"temperature": t, "nll_before": float(nll(0.0)), "nll_after": float(res.fun),
            "prob": prob}


# ---------------------------------------------------------------------------
# 保形预测
# ---------------------------------------------------------------------------
def split_conformal(y_cal: np.ndarray | pd.Series, prob_cal: np.ndarray | pd.Series, prob_test: np.ndarray | pd.Series,
                    alpha: float = 0.1) -> dict:
    """分类保形预测（split conformal）：给出满足 1−α 覆盖率的标签集合。

    对每个样本取真实类概率作为 conformity score，阈值取校准集 1−α 分位数，
    预测集 = {类: 概率 ≥ 1 − q}。样本量少时自动加有限样本修正。
    """
    y = np.asarray(y_cal, dtype=int)
    p = np.asarray(prob_cal, dtype=float)
    if p.ndim == 1:
        p = np.column_stack([1 - p, p])
    pt = np.asarray(prob_test, dtype=float)
    if pt.ndim == 1:
        pt = np.column_stack([1 - pt, pt])

    scores = 1 - p[np.arange(len(y)), y]
    n = len(scores)
    q_level = min(1.0, np.ceil((n + 1) * (1 - alpha)) / n)
    q = float(np.quantile(scores, q_level))
    sets = pt >= (1 - q)
    sizes = sets.sum(axis=1)
    return {
        "alpha": alpha, "q": round(q, 4), "empirical_coverage_cal": round(float((scores <= q).mean()), 4),
        "avg_set_size": float(sizes.mean()), "empty_sets": int((sizes == 0).sum()),
        "sets": sets, "prob_test": pt, "n_cal": n,
    }


def cqr(y_cal, lower_cal, upper_cal, lower_test, upper_test, alpha: float = 0.1) -> dict:
    """回归保形（CQR）：对已有的预测区间做宽度校正，保证覆盖率。"""
    y = np.asarray(y_cal, dtype=float)
    lo = np.asarray(lower_cal, dtype=float)
    hi = np.asarray(upper_cal, dtype=float)
    scores = np.maximum(lo - y, y - hi)
    n = len(scores)
    q_level = min(1.0, np.ceil((n + 1) * (1 - alpha)) / n)
    q = float(np.quantile(scores, q_level))
    lo_t = np.asarray(lower_test, dtype=float) - q
    hi_t = np.asarray(upper_test, dtype=float) + q
    return {"alpha": alpha, "q": round(q, 4), "lower": lo_t, "upper": hi_t,
            "avg_width": float((hi_t - lo_t).mean()), "n_cal": n}


def conformal_pvalue(y, prob_cal, prob_new) -> float:
    """单例保形 p 值：新样本属于某类的"异常程度"在校准集中的排名比例。"""
    y = np.asarray(y, dtype=int)
    p = np.asarray(prob_cal, dtype=float)
    if p.ndim == 1:
        p = np.column_stack([1 - p, p])
    scores = 1 - p[np.arange(len(y)), y]
    s_new = 1 - np.asarray(prob_new, dtype=float)
    return float((1 + (scores >= s_new).sum()) / (len(scores) + 1))


# ---------------------------------------------------------------------------
# 选择性预测
# ---------------------------------------------------------------------------
def risk_coverage(y: np.ndarray | pd.Series, prob: np.ndarray | pd.Series, n_points: int = 20) -> pd.DataFrame:
    """风险-覆盖率曲线：按置信度从高到低接受，看错误率如何变化。

    临床含义：覆盖率 80% 时错误率多少——决定"能否让模型先筛、医生复核剩下的"。
    """
    y = np.asarray(y, dtype=float)
    p = np.asarray(prob, dtype=float)
    conf = np.maximum(p, 1 - p)
    pred = (p >= 0.5).astype(float)
    order = np.argsort(-conf)
    y, pred = y[order], pred[order]
    rows = []
    for k in np.linspace(0.1, 1.0, n_points):
        m = max(int(len(y) * k), 1)
        rows.append({"coverage": round(float(k), 2), "n": m,
                     "error_rate": round(float((y[:m] != pred[:m]).mean()), 4),
                     "threshold": round(float(conf[m - 1]), 4)})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# 统一入口
# ---------------------------------------------------------------------------
def uncertainty_report(
    y_cal, prob_cal, y_test=None, prob_test=None,
    alpha: float = 0.1, n_bins: int = 10, run: RunContext | None = None,
    logits=None,
) -> Result:
    """一次给出：校准指标 + 保形预测集 + 风险-覆盖率。"""
    yc = np.asarray(y_cal, dtype=float)
    pc = np.asarray(prob_cal, dtype=float)
    res = Result.create("不确定性量化", run, n_cal=len(yc), alpha=alpha)

    cal = ece(yc, pc, n_bins)
    res.add_table("calibration_bins", cal["bins"])
    res.add_metric("ece", round(cal["ece"], 4))
    res.add_metric("mce", round(cal["mce"], 4))

    if logits is not None:
        ts = temperature_scale(logits, yc.astype(int))
        res.add_metric("temperature", round(ts["temperature"], 3))
        res.add_metric("nll_before", round(ts["nll_before"], 4))
        res.add_metric("nll_after", round(ts["nll_after"], 4))
        res.add_text(f"温度缩放 T={ts['temperature']:.2f}（NLL {ts['nll_before']:.3f}→{ts['nll_after']:.3f}）。")

    conf = split_conformal(yc.astype(int), pc, pc if prob_test is None else prob_test, alpha=alpha)
    rc = risk_coverage(yc.astype(int), pc)
    res.add_table("risk_coverage", rc)
    res.add_metric("conformal_q", conf["q"])
    res.add_metric("avg_set_size", round(conf["avg_set_size"], 3))
    res.add_metric("coverage_at_80", _coverage_at(rc, 0.8))

    if cal["ece"] > 0.1:
        res.warn(f"ECE={cal['ece']:.3f}（>0.1），概率输出系统性偏离，建议先做温度缩放或重校准")
    res.add_text(
        f"校准 ECE={cal['ece']:.3f}；保形预测集平均 {conf['avg_set_size']:.2f} 个标签"
        f"（α={alpha}，理论覆盖 {1-alpha:.0%}）；"
        f"覆盖率 80% 时错误率 {_coverage_at(rc, 0.8)}。"
    )
    res.save()
    return res


def _coverage_at(rc: pd.DataFrame, target: float) -> float:
    row = rc.iloc[(rc["coverage"] - target).abs().argmin()]
    return float(row["error_rate"])
