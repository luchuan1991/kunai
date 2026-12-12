"""倾向得分（Propensity Score）模块。

对应资产库第四十五章，需求 R-06~R-11。

提供：PS 估计（logistic 默认，可传自定义 sklearn 估计器）、IPTW 权重与
因果效应估计（修复旧版错误方差，改用 Hájek 影响函数稳健 SE）、加权 SMD、
PSM 最近邻匹配、重叠/正性诊断。

用法：
    from medcausal import propensity_score, ipw_estimate, smd
    ps = propensity_score(X, treatment)
    res = ipw_estimate(y, treatment, ps)   # dict
    res["effect"], res["se"], res["ci_low"], res["ci_high"]
"""

from __future__ import annotations

import warnings
from typing import Optional

import numpy as np

from medcausal._utils import (
    _as_float_array,
    _check_binary,
    _check_lengths_equal,
    _check_ps,
    _ci_bounds,
    _clip_ps,
    _ess,
    _hajek_iptw_se,
    _safe_divide,
    _stabilize_iptw,
    _trim_weights,
    _weighted_smd,
    _z_to_p,
)


def propensity_score(X, treatment, model=None, random_state: int = 42) -> np.ndarray:
    """估计倾向得分 P(T=1|X)。（R-11）

    参数:
        X: 协变量矩阵 (n, p)。
        treatment: 处理指示 (n,)，0/1。
        model: 可选自定义 sklearn 估计器（需具备 fit + predict_proba）；
            None 时默认 LogisticRegression(max_iter=1000, random_state=random_state)。
        random_state: 随机种子（仅默认模型使用）。

    返回:
        倾向得分 (n,)。
    """
    X = _as_float_array(X, name="协变量 X")
    treatment = _check_binary(treatment, "处理 treatment")
    if len(np.unique(treatment)) < 2:
        raise ValueError(
            f"处理 treatment 只有单一取值 {int(np.unique(treatment)[0])}，"
            "无法估计倾向得分（需同时包含 0 与 1 两类个体）"
        )
    if X.ndim == 1:
        X = X.reshape(-1, 1)
    if len(treatment) != len(X):
        raise ValueError(f"协变量 X 与处理 treatment 长度不一致：{len(X)} vs {len(treatment)}")
    if model is None:
        from sklearn.linear_model import LogisticRegression

        model = LogisticRegression(max_iter=1000, random_state=random_state)
    if not (hasattr(model, "fit") and hasattr(model, "predict_proba")):
        raise ValueError("model 需具备 fit 与 predict_proba 方法（如 sklearn 分类器）")
    model.fit(X, treatment)
    return model.predict_proba(X)[:, 1]


def ipw_weights(treatment, ps, stabilized: bool = False,
                trim_quantile: Optional[float] = None, target: str = "ATE") -> dict:
    """计算 IPTW 权重（含稳定化、缩尾、ESS）。（R-07）

    参数:
        treatment: 处理指示 (n,)，0/1。
        ps: 倾向得分 (n,)（自动截断到 [1e-3, 1-1e-3]）。
        stabilized: 是否稳定化（默认 False）。
        trim_quantile: 缩尾分位（None 不缩尾，默认 None）。
        target: "ATE" 或 "ATT"。

    返回:
        dict，键：weights（最终权重）、unstabilized（未稳定化权重）、
        ess（有效样本量）、n_trimmed（被缩尾数）、trimmed_mask（缩尾掩码）。
    """
    treatment = _check_binary(treatment, "处理 treatment")
    ps = _check_ps(ps)
    _check_lengths_equal({"treatment": treatment, "ps": ps})
    if target == "ATE":
        unstabilized = treatment / ps + (1.0 - treatment) / (1.0 - ps)
    elif target == "ATT":
        unstabilized = np.where(treatment == 1, 1.0, ps / (1.0 - ps))
    else:
        raise ValueError(f"未知 target：{target}（可选 ATE/ATT）")
    if stabilized:
        weights = _stabilize_iptw(treatment, ps, target=target)
    else:
        weights = unstabilized.copy()
    weights, n_trimmed, trimmed_mask = _trim_weights(weights, trim_quantile)
    return {
        "weights": weights,
        "unstabilized": unstabilized,
        "ess": _ess(weights),
        "n_trimmed": int(n_trimmed),
        "trimmed_mask": trimmed_mask,
    }


def ipw_estimate(y, treatment, ps, target: str = "ATE", stabilized: bool = False,
                 trim_quantile: Optional[float] = None, robust_se: bool = True, *,
                 clip: Optional[float] = None) -> dict:
    """IPTW 逆概率加权因果效应估计（Hájek 估计量）。（R-06）

    修复旧版错误方差（np.var(w*y)/n），默认使用 Hájek 影响函数稳健 SE。

    参数:
        y: 结局变量 (n,)。
        treatment: 处理指示 (n,)，0/1。
        ps: 倾向得分 (n,)。
        target: "ATE" 或 "ATT"。
        stabilized: 是否稳定化权重。
        trim_quantile: 缩尾分位。
        robust_se: True 用 _hajek_iptw_se，False 用旧 naive 方差（不推荐）。
        clip: 已弃用的旧关键字（旧 ps 截断阈值），触发 FutureWarning。

    返回:
        dict，键：effect / se / ci_low / ci_high / z / p_value / ess / n_trimmed。

    迁移说明（旧版返回嵌套 tuple (ate, (lo, hi))，现已改为纯 dict）：
        res = ipw_estimate(y, t, ps)
        ate, (lo, hi) = res["effect"], (res["ci_low"], res["ci_high"])
    """
    y = _as_float_array(y, name="结局 y")
    treatment = _check_binary(treatment, "处理 treatment")
    if clip is not None:
        warnings.warn(
            "clip parameter is deprecated; it is treated as the ps truncation threshold. "
            "Pass already-truncated ps or use the default eps=1e-3.",
            FutureWarning,
            stacklevel=2,
        )
        ps = _clip_ps(ps, eps=float(clip))
    else:
        ps = _check_ps(ps)
    _check_lengths_equal({"y": y, "treatment": treatment, "ps": ps})

    wres = ipw_weights(treatment, ps, stabilized=stabilized,
                       trim_quantile=trim_quantile, target=target)
    weights = wres["weights"]

    # Hájek 估计量：μ1 - μ0
    mu1 = _safe_divide(np.sum(weights * treatment * y), np.sum(weights * treatment))
    mu0 = _safe_divide(np.sum(weights * (1.0 - treatment) * y),
                       np.sum(weights * (1.0 - treatment)))
    effect = float(mu1 - mu0)

    if robust_se:
        se = _hajek_iptw_se(y, treatment, weights, target=target)
    else:
        n = len(y)
        se = float(np.sqrt(np.var(weights * y) / n))

    z = effect / se if se > 0 else 0.0
    p_value = _z_to_p(z)
    ci_low, ci_high = _ci_bounds(effect, se)
    return {
        "effect": effect,
        "se": float(se),
        "ci_low": float(ci_low),
        "ci_high": float(ci_high),
        "z": float(z),
        "p_value": p_value,
        "ess": float(wres["ess"]),
        "n_trimmed": int(wres["n_trimmed"]),
    }


def smd(X, treatment, weights=None, binary_vars=None) -> np.ndarray:
    """标准化均差 SMD（<0.1 为均衡）。（R-08）

    参数:
        X: 协变量矩阵 (n, p)。
        treatment: 处理指示 (n,)，0/1。
        weights: 可选权重 (n,)；None 时与旧版逐位一致（未加权 SMD）。
        binary_vars: 布尔数组 (p,)，标记二分类变量。

    返回:
        (p,) SMD 绝对值数组。
    """
    return _weighted_smd(X, treatment, weights=weights, binary_vars=binary_vars)


def psm_match(X, treatment, ps=None, caliper: float = 0.2, ratio: int = 1,
              replace: bool = False, random_state: int = 42) -> dict:
    """倾向得分最近邻匹配（PSM）。（R-09）

    参数:
        X: 协变量矩阵 (n, p)（用于匹配后平衡性评估）。
        treatment: 处理指示 (n,)，0/1。
        ps: 倾向得分 (n,)；None 时自动用 logistic 估计。
        caliper: 卡钳（以 ps 标准差为单位，默认 0.2）。
        ratio: 每个处理个体匹配的对照数（默认 1）。
        replace: 是否放回匹配（默认 False）。
        random_state: 随机种子。

    返回:
        dict，键：matched_treated_idx / matched_control_idx / n_matched /
        caliper / balance（{"smd_before", "smd_after"}）。
    """
    X = _as_float_array(X, name="协变量 X")
    treatment = _check_binary(treatment, "处理 treatment")
    if X.ndim == 1:
        X = X.reshape(-1, 1)
    if ps is None:
        ps = propensity_score(X, treatment, random_state=random_state)
    ps = _check_ps(ps)
    _check_lengths_equal({"treatment": treatment, "ps": ps, "X": X})

    treated_idx = np.where(treatment == 1)[0]
    control_idx = np.where(treatment == 0)[0]
    if len(treated_idx) == 0 or len(control_idx) == 0:
        warnings.warn("treated or control group is empty, cannot match", stacklevel=2)
        return {
            "matched_treated_idx": np.array([], dtype=int),
            "matched_control_idx": np.array([], dtype=int),
            "n_matched": 0,
            "caliper": caliper,
            "balance": {"smd_before": smd(X, treatment), "smd_after": None},
        }

    caliper_dist = caliper * float(np.std(ps))
    ps_treated = ps[treated_idx]
    ps_control = ps[control_idx]
    dist = np.abs(ps_treated[:, None] - ps_control[None, :])
    order = np.argsort(dist, axis=1)

    matched_treated: list = []
    matched_control: list = []
    used_control: set = set()
    for i, ti in enumerate(treated_idx):
        for k in range(min(ratio, order.shape[1])):
            ci = int(control_idx[order[i, k]])
            if dist[i, order[i, k]] > caliper_dist:
                break
            if not replace and ci in used_control:
                continue
            matched_treated.append(int(ti))
            matched_control.append(ci)
            used_control.add(ci)
            break

    if len(matched_treated) == 0:
        warnings.warn("no matched pairs within caliper", stacklevel=2)

    mt = np.array(matched_treated, dtype=int)
    mc = np.array(matched_control, dtype=int)
    smd_before = smd(X, treatment)
    if len(mt) > 0:
        X_matched = np.vstack([X[mt], X[mc]])
        t_matched = np.concatenate([np.ones(len(mt)), np.zeros(len(mc))])
        smd_after = smd(X_matched, t_matched)
    else:
        smd_after = None
    return {
        "matched_treated_idx": mt,
        "matched_control_idx": mc,
        "n_matched": int(len(mt)),
        "caliper": float(caliper),
        "balance": {"smd_before": smd_before, "smd_after": smd_after},
    }


def check_overlap(ps, treatment, bins: int = 20, min_count: int = 10) -> dict:
    """倾向得分重叠 / 正性诊断。（R-10）

    参数:
        ps: 倾向得分 (n,)。
        treatment: 处理指示 (n,)，0/1。
        bins: 分箱数（默认 20）。
        min_count: 每箱每组最小计数阈值（默认 10）。

    返回:
        dict，键：overlap（bool）、positivity_violation（bool）、
        bin_counts（list[dict]，每箱 {"treated","control"} 计数）、
        min_bin_count（int）。
    """
    ps = _check_ps(ps)
    treatment = _check_binary(treatment, "处理 treatment")
    _check_lengths_equal({"ps": ps, "treatment": treatment})
    treated_ps = ps[treatment == 1]
    control_ps = ps[treatment == 0]
    counts_t, _ = np.histogram(treated_ps, bins=bins, range=(0.0, 1.0))
    counts_c, _ = np.histogram(control_ps, bins=bins, range=(0.0, 1.0))
    bin_counts = [
        {"treated": int(t), "control": int(c)} for t, c in zip(counts_t, counts_c)
    ]
    all_counts = np.concatenate([counts_t, counts_c]) if len(counts_t) else np.array([])
    min_bin_count = int(all_counts.min()) if all_counts.size else 0
    positivity_violation = bool(min_bin_count < min_count)
    return {
        "overlap": not positivity_violation,
        "positivity_violation": positivity_violation,
        "bin_counts": bin_counts,
        "min_bin_count": min_bin_count,
    }


__all__ = [
    "propensity_score",
    "ipw_weights",
    "ipw_estimate",
    "smd",
    "psm_match",
    "check_overlap",
]
