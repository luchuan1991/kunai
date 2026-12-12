"""纵向边际结构模型（MSM）+ 序贯 IPTW 模块。

对应资产库第四十五章，需求 R-01~R-05；依据 Stallworthy et al. (2026)。

提供：序贯 IPTW 权重（分时点倾向得分、稳定化、缩尾）、加权 MSM 拟合、
暴露历程对比（多重比较校正）、正性/平衡性/ESS 诊断、高层编排 ``msm_iptw``。

约定：
- ``treatment_history``: (n, T) 0/1（连续暴露也支持，见各函数说明）。
- ``covariates``: (n, T, p) 时变混杂 L_t（L_t 为第 t 时点治疗前的测量值）。
- 分母模型 P(A_t | Ā_{t-1}, L̄_t, V)：条件于滞后治疗 Ā_{t-1}、
  混杂历史 L_0..L_t 与时不变协变量 V；分子 P(A_t | Ā_{t-1}) 仅条件于治疗历史。

用法：
    from medcausal import msm_iptw
    res = msm_iptw(outcome, treatment_history, covariates)
    res["effect"], res["se"], res["contrast"], res["balance_table"]
"""

from __future__ import annotations

from itertools import product
from typing import Optional

import numpy as np
from scipy.stats import norm

from medcausal._utils import (
    _adjust_pvalues,
    _as_float_array,
    _check_binary,
    _check_balance,
    _check_lengths_equal,
    _ci_bounds,
    _clip_ps,
    _ess,
    _sandwich_cov,
    _sandwich_se,
    _trim_weights,
    _z_to_p,
)


def exposure_histories(T: int) -> list:
    """枚举 T 个二分类时点的 2^T 种暴露历程。（R-03）

    参数:
        T: 时点数。

    返回:
        list[tuple]，如 T=3 → [(0,0,0), (0,0,1), ..., (1,1,1)]。
    """
    T = int(T)
    if T < 1:
        raise ValueError(f"T 必须为正整数，当前 {T}")
    return [tuple(p) for p in product([0, 1], repeat=T)]


def compute_iptw_weights(treatment_history, covariates, baseline_covariates=None,
                         stabilized: bool = True, trim_quantile: float = 0.95,
                         eps: float = 1e-3) -> dict:
    """序贯 IPTW 权重。（R-01）

    每个时点 t 拟合两个 logistic 模型：
        - 分母 P(A_t | Ā_{t-1}, L̄_t, V)
        - 分子 P(A_t | Ā_{t-1})
    分时点权重 = 分子/分母（稳定化）或 1/分母（未稳定化），总权重为各时点相乘。

    参数:
        treatment_history: 暴露历史 (n, T)，0/1。
        covariates: 时变混杂 (n, T, p)（或 (n, T) 视为 p=1）。
        baseline_covariates: 时不变协变量 (n, q) 或 None。
        stabilized: 是否稳定化（默认 True）。
        trim_quantile: 缩尾分位（默认 0.95）。
        eps: 倾向得分截断下限。

    返回:
        dict，键：weights(n,)（最终总权重，已缩尾）、
        unstabilized_weights(n,)（未稳定化未缩尾总权重）、
        time_weights(n,T)（分时点权重）、ps_history(n,T)（分母倾向得分）、
        n_trimmed、trimmed_mask(n,)、ess。
    """
    A = _as_float_array(treatment_history, name="treatment_history")
    if A.ndim == 1:
        A = A.reshape(-1, 1)
    n, T = A.shape
    for t in range(T):
        _check_binary(A[:, t], f"treatment_history[:, {t}]")

    L = _as_float_array(covariates, name="covariates")
    if L.ndim == 2:
        L = L.reshape(n, T, 1)
    if L.ndim != 3 or L.shape[0] != n or L.shape[1] != T:
        raise ValueError(
            f"covariates 形状应为 (n, T, p)，当前 {L.shape}，而 treatment_history 为 (n={n}, T={T})"
        )
    p = L.shape[2]

    V = None
    if baseline_covariates is not None:
        V = _as_float_array(baseline_covariates, name="baseline_covariates")
        if V.ndim == 1:
            V = V.reshape(-1, 1)
        if V.shape[0] != n:
            raise ValueError(f"baseline_covariates 样本量 {V.shape[0]} 与 {n} 不一致")

    log_w_stab = np.zeros((n, T))
    log_w_unstab = np.zeros((n, T))
    ps_den = np.zeros((n, T))

    from sklearn.linear_model import LogisticRegression

    for t in range(T):
        a_t = A[:, t]
        A_lag = A[:, :t]                          # (n, t)
        L_hist = L[:, :t + 1, :].reshape(n, (t + 1) * p)  # (n, (t+1)*p)

        # 分母设计矩阵：[V] + [A_lag] + [L_hist]
        den_parts = []
        if V is not None:
            den_parts.append(V)
        if t > 0:
            den_parts.append(A_lag)
        den_parts.append(L_hist)
        X_den = np.column_stack(den_parts)

        # 分子设计矩阵：[A_lag]（t=0 时仅截距）
        X_num = A_lag if t > 0 else np.ones((n, 1))

        den_model = LogisticRegression(max_iter=1000).fit(X_den, a_t)
        num_model = LogisticRegression(max_iter=1000).fit(X_num, a_t)
        p_den = _clip_ps(den_model.predict_proba(X_den)[:, 1], eps)
        p_num = _clip_ps(num_model.predict_proba(X_num)[:, 1], eps)
        ps_den[:, t] = p_den

        p_den_obs = np.where(a_t == 1, p_den, 1.0 - p_den)
        p_num_obs = np.where(a_t == 1, p_num, 1.0 - p_num)
        log_w_stab[:, t] = np.log(p_num_obs) - np.log(p_den_obs)
        log_w_unstab[:, t] = -np.log(p_den_obs)

    unstab = np.exp(np.sum(log_w_unstab, axis=1))
    if stabilized:
        time_weights = np.exp(log_w_stab)
        w = np.exp(np.sum(log_w_stab, axis=1))
    else:
        time_weights = np.exp(log_w_unstab)
        w = unstab.copy()

    w, n_trimmed, trimmed_mask = _trim_weights(w, trim_quantile)
    return {
        "weights": w,
        "unstabilized_weights": unstab,
        "time_weights": time_weights,
        "ps_history": ps_den,
        "n_trimmed": int(n_trimmed),
        "trimmed_mask": trimmed_mask,
        "ess": _ess(w),
    }


def weighted_msm(outcome, treatment_history, weights, exposure_coding: str = "cumulative",
                 baseline_covariates=None, family: str = "gaussian") -> dict:
    """加权 MSM 拟合（稳健 sandwich 标准误）。（R-02）

    参数:
        outcome: 结局变量 (n,)。
        treatment_history: 暴露历史 (n, T)。
        weights: IPTW 权重 (n,)。
        exposure_coding: "cumulative"（单斜率，剂量-反应）或 "history"（每时点系数）。
        baseline_covariates: 可选额外调整的时不变协变量 (n, q)。
        family: "gaussian"（闭式 WLS + sandwich SE）或 "binomial"（statsmodels GLM）。

    返回:
        dict，键：coefficients(1,) 或 (T,)、se、ci_low、ci_high、p_value、
        intercept、cov（暴露系数的协方差矩阵，供 exposure_contrast 做 delta 法）。
    """
    y = _as_float_array(outcome, name="outcome")
    A = _as_float_array(treatment_history, name="treatment_history")
    if A.ndim == 1:
        A = A.reshape(-1, 1)
    n, T = A.shape
    w = _as_float_array(weights, name="weights")
    _check_lengths_equal({"outcome": y, "weights": w, "treatment_history": A})

    if exposure_coding == "cumulative":
        X_exp = A.sum(axis=1).reshape(-1, 1)   # (n, 1)
    elif exposure_coding == "history":
        X_exp = A                              # (n, T)
    else:
        raise ValueError(f"未知 exposure_coding：{exposure_coding}（可选 cumulative/history）")

    parts = [X_exp]
    if baseline_covariates is not None:
        V = _as_float_array(baseline_covariates, name="baseline_covariates")
        if V.ndim == 1:
            V = V.reshape(-1, 1)
        parts.append(V)
    Xd = np.column_stack([np.ones(n)] + parts)
    k = X_exp.shape[1]

    if family == "gaussian":
        Xw = Xd * w[:, None]
        beta = np.linalg.solve(Xw.T @ Xd, Xw.T @ y)
        resid = y - Xd @ beta
        cov_full = _sandwich_cov(Xd, w, resid, cov_type="HC0")
        se_full = np.sqrt(np.diag(cov_full))
    elif family == "binomial":
        import statsmodels.api as sm

        y_bin = _as_float_array(outcome, name="outcome")
        if not np.all(np.isin(np.unique(y_bin), [0.0, 1.0])):
            raise ValueError("family='binomial' 时结局必须为 0/1")
        # 连续 IPTW 权重用 var_weights（分析权重）语义；稳健 SE 直接复用
        # statsmodels 的二项 GLM HC0（bread 含迭代权重 w·μ(1-μ)），
        # 与手写二项 sandwich 逐位一致，避免高斯 WLS 式 sandwich 低估 SE。
        glm = sm.GLM(y_bin, Xd, family=sm.families.Binomial(),
                     var_weights=w).fit(cov_type="HC0")
        beta = np.asarray(glm.params, dtype=float)
        cov_full = np.asarray(glm.cov_params(), dtype=float)
        se_full = np.sqrt(np.diag(cov_full))
    else:
        raise ValueError(f"未知 family：{family}（可选 gaussian/binomial）")

    coef = beta[1:1 + k]
    se = se_full[1:1 + k]
    z = coef / np.where(se > 0, se, 1.0)
    p_value = np.array([_z_to_p(zz) for zz in z])
    zq = float(norm.ppf(0.975))
    ci_low = coef - zq * se
    ci_high = coef + zq * se
    cov = cov_full[1:1 + k, 1:1 + k]

    return {
        "coefficients": coef,
        "se": se,
        "ci_low": ci_low,
        "ci_high": ci_high,
        "p_value": p_value,
        "intercept": float(beta[0]),
        "cov": cov,
    }


def _default_histories(A: np.ndarray):
    """根据暴露是二值还是连续，返回默认参照/对比历程。

    二值：ref=全 0，alt=全 1；连续：ref=30 分位、alt=60 分位（逐时点）。
    """
    T = A.shape[1]
    is_binary = bool(np.all(np.isin(np.unique(A), [0.0, 1.0])))
    if is_binary:
        return np.zeros(T), np.ones(T)
    return np.quantile(A, 0.30, axis=0), np.quantile(A, 0.60, axis=0)


def exposure_contrast(msm_result, treatment_history, ref_history=None,
                      alt_history=None, correction: str = "bonferroni") -> dict:
    """暴露历程对比 + delta 法 SE + 多重比较校正。（R-03）

    参数:
        msm_result: weighted_msm 返回的 dict（含 coefficients 与 cov）。
        treatment_history: 暴露历史 (n, T)（用于取默认参照/对比历程）。
        ref_history: 参照历程（默认全 0，连续暴露为 30 分位）。
        alt_history: 对比历程（默认全 1，连续暴露为 60 分位）。
        correction: "bonferroni" | "holm" | "none"（单对比时 p_adjusted≈p_value）。

    返回:
        dict，键：contrast_effect / se / ci_low / ci_high / p_value /
        p_adjusted / ref_history / alt_history。
    """
    A = _as_float_array(treatment_history, name="treatment_history")
    if A.ndim == 1:
        A = A.reshape(-1, 1)
    T = A.shape[1]
    coef = np.asarray(msm_result["coefficients"], dtype=float).reshape(-1)
    cov = np.asarray(msm_result["cov"], dtype=float)

    if len(coef) == 1:
        # cumulative 编码：效应 = β·(Σalt - Σref)
        if ref_history is None or alt_history is None:
            ref_def, alt_def = _default_histories(A)
        ref = (np.asarray(ref_history, dtype=float).reshape(-1)
               if ref_history is not None else ref_def)
        alt = (np.asarray(alt_history, dtype=float).reshape(-1)
               if alt_history is not None else alt_def)
        if ref.shape[0] != T or alt.shape[0] != T:
            raise ValueError(f"历程长度应为 {T}")
        grad = float(np.sum(alt) - np.sum(ref))
        contrast = float(coef[0] * grad)
        se = float(np.sqrt(grad * cov[0, 0] * grad))
    else:
        # history 编码：效应 = Σ coef_j·(alt_j - ref_j)
        if ref_history is None or alt_history is None:
            ref_def, alt_def = _default_histories(A)
        ref = (np.asarray(ref_history, dtype=float).reshape(-1)
               if ref_history is not None else ref_def)
        alt = (np.asarray(alt_history, dtype=float).reshape(-1)
               if alt_history is not None else alt_def)
        diff = alt - ref
        contrast = float(np.sum(coef * diff))
        se = float(np.sqrt(diff @ cov @ diff))

    ci_low, ci_high = _ci_bounds(contrast, se)
    p_value = _z_to_p(contrast / se) if se > 0 else 1.0
    p_adjusted = float(_adjust_pvalues(np.array([p_value]), correction)[0])
    return {
        "contrast_effect": float(contrast),
        "se": float(se),
        "ci_low": float(ci_low),
        "ci_high": float(ci_high),
        "p_value": p_value,
        "p_adjusted": p_adjusted,
        "ref_history": [float(x) for x in ref],
        "alt_history": [float(x) for x in alt],
    }


def all_exposure_contrasts(msm_result, treatment_history,
                           correction: str = "bonferroni") -> dict:
    """枚举所有暴露历程对并做多重比较校正。（R-03，辅助）

    二值暴露时枚举 C(2^T, 2) 个无序历程对（含默认全 0 vs 全 1）；连续暴露
    仅返回默认（30 vs 60 分位）对比。注意复杂度随 T 指数增长（T≤5 建议）。

    返回:
        dict，键：contrasts（list[dict]，每个含 p_adjusted）、correction。
    """
    A = _as_float_array(treatment_history, name="treatment_history")
    if A.ndim == 1:
        A = A.reshape(-1, 1)
    T = A.shape[1]
    is_binary = bool(np.all(np.isin(np.unique(A), [0.0, 1.0])))

    if not is_binary:
        single = exposure_contrast(msm_result, A, correction="none")
        single["p_adjusted"] = float(_adjust_pvalues(np.array([single["p_value"]]), correction)[0])
        return {"contrasts": [single], "correction": correction}

    histories = exposure_histories(T)
    contrasts = []
    pvals = []
    for i in range(len(histories)):
        for j in range(i + 1, len(histories)):
            c = exposure_contrast(msm_result, A,
                                  ref_history=list(histories[i]),
                                  alt_history=list(histories[j]),
                                  correction="none")
            contrasts.append(c)
            pvals.append(c["p_value"])
    adj = _adjust_pvalues(np.array(pvals), correction)
    for c, pa in zip(contrasts, adj):
        c["p_adjusted"] = float(pa)
    return {"contrasts": contrasts, "correction": correction}


def check_positivity(treatment_history, covariates=None, min_prop: float = 0.01) -> dict:
    """正性（positivity）诊断。（R-04）

    参数:
        treatment_history: 暴露历史 (n, T)。
        covariates: 可选时变混杂（保留接口，当前未使用）。
        min_prop: 每时点暴露率最小阈值（默认 0.01）。

    返回:
        dict，键：time_prevalence(T,)（每时点暴露率）、min_cell_count、
        positivity_ok（bool）。
    """
    A = _as_float_array(treatment_history, name="treatment_history")
    if A.ndim == 1:
        A = A.reshape(-1, 1)
    n, T = A.shape
    time_prevalence = A.mean(axis=0)
    min_prop_obs = float(np.min(np.minimum(time_prevalence, 1.0 - time_prevalence)))
    min_cell_count = int(np.round(min_prop_obs * n))
    positivity_ok = bool(min_prop_obs >= min_prop)
    return {
        "time_prevalence": time_prevalence,
        "min_cell_count": min_cell_count,
        "positivity_ok": positivity_ok,
    }


def check_balance(covariates, treatment, weights=None, smd_threshold: float = 0.1,
                  core_threshold: float = 0.05, core_confounder_mask=None) -> dict:
    """加权前后平衡性诊断（SMD）。（R-04）

    支持 (n, p)+(n,) 或 (n, T, p)+(n, T) 两种输入。

    返回:
        dict，键：smd_unweighted / smd_weighted / balanced / failed_vars。
        三维输入时 smd_unweighted/smd_weighted 形状 (T, p)，failed_vars 为 [(t, j), ...]。
    """
    X = _as_float_array(covariates, name="covariates")
    trt = _as_float_array(treatment, name="treatment")

    if X.ndim == 2 and trt.ndim == 1:
        return _check_balance(X, trt, weights=weights, smd_threshold=smd_threshold,
                              core_threshold=core_threshold, core_mask=core_confounder_mask)

    if X.ndim == 3 and trt.ndim == 2:
        n, T, p = X.shape
        per_time = [
            _check_balance(X[:, t, :], trt[:, t], weights=weights,
                           smd_threshold=smd_threshold, core_threshold=core_threshold,
                           core_mask=core_confounder_mask)
            for t in range(T)
        ]
        smd_un = np.stack([r["smd_unweighted"] for r in per_time])
        smd_w = np.stack([r["smd_weighted"] for r in per_time])
        balanced = bool(all(r["balanced"] for r in per_time))
        failed_vars = [(t, j) for t, r in enumerate(per_time) for j in r["failed_vars"]]
        return {
            "smd_unweighted": smd_un,
            "smd_weighted": smd_w,
            "balanced": balanced,
            "failed_vars": failed_vars,
        }

    raise ValueError("covariates/treatment 维度不匹配：支持 (n,p)+(n,) 或 (n,T,p)+(n,T)")


def ess(weights) -> float:
    """有效样本量 ESS = (Σw)²/Σw²。（R-04，薄封装）"""
    return _ess(weights)


def msm_iptw(outcome, treatment_history, covariates, baseline_covariates=None,
             stabilized: bool = True, trim_quantile: float = 0.95,
             exposure_coding: str = "cumulative", family: str = "gaussian",
             smd_threshold: float = 0.1, core_smd_threshold: float = 0.05,
             random_state: int = 42) -> dict:
    """纵向 MSM + 序贯 IPTW 高层编排（R-01→R-04 一次完成）。（R-05）

    参数:
        outcome: 结局 (n,)。
        treatment_history: 暴露历史 (n, T)。
        covariates: 时变混杂 (n, T, p)。
        baseline_covariates: 时不变协变量 (n, q) 或 None。
        stabilized / trim_quantile: 权重稳定化/缩尾。
        exposure_coding: "cumulative" | "history"。
        family: "gaussian" | "binomial"。
        smd_threshold: 普通混杂 SMD 阈值。
        core_smd_threshold: 核心混杂（基线协变量）SMD 阈值。
        random_state: 随机种子（保留接口）。

    返回:
        dict，键：effect / se / ci_low / ci_high / p_value / weights / ess /
        n_trimmed / weight_summary / balance_table / positivity / contrast / report。
    """
    y = _as_float_array(outcome, name="outcome")
    A = _as_float_array(treatment_history, name="treatment_history")
    if A.ndim == 1:
        A = A.reshape(-1, 1)
    n, T = A.shape
    L = _as_float_array(covariates, name="covariates")
    if L.ndim == 2:
        L = L.reshape(n, T, 1)
    _check_lengths_equal({"outcome": y, "treatment_history": A})

    V = None
    if baseline_covariates is not None:
        V = _as_float_array(baseline_covariates, name="baseline_covariates")
        if V.ndim == 1:
            V = V.reshape(-1, 1)

    positivity = check_positivity(A, min_prop=0.01)
    wres = compute_iptw_weights(A, L, V, stabilized=stabilized,
                                trim_quantile=trim_quantile)
    weights = wres["weights"]

    balance_table = []
    for t in range(T):
        r = check_balance(L[:, t, :], A[:, t], weights=weights,
                          smd_threshold=smd_threshold, core_threshold=core_smd_threshold)
        r["time"] = t
        balance_table.append(r)
    if V is not None:
        r = check_balance(V, A[:, 0], weights=weights, smd_threshold=smd_threshold,
                          core_threshold=core_smd_threshold,
                          core_confounder_mask=np.ones(V.shape[1], dtype=bool))
        r["time"] = "baseline"
        balance_table.append(r)

    msm_result = weighted_msm(y, A, weights, exposure_coding=exposure_coding,
                              baseline_covariates=V, family=family)
    contrast = exposure_contrast(msm_result, A, correction="none")

    weight_summary = {
        "mean": float(np.mean(weights)),
        "min": float(np.min(weights)),
        "max": float(np.max(weights)),
        "ess": float(wres["ess"]),
    }

    # 组装平衡性摘要（仅数值时点）
    weighted_smds = [r["smd_weighted"] for r in balance_table
                     if isinstance(r.get("time"), int)]
    balance_summary = (np.round(np.vstack(weighted_smds), 3)
                       if weighted_smds else "N/A")

    report = (
        "=== 纵向 MSM + 序贯 IPTW 结果 ===\n"
        f"效应估计（{exposure_coding} 编码）: {contrast['contrast_effect']:.4f} "
        f"(SE {contrast['se']:.4f}, 95%CI {contrast['ci_low']:.4f} ~ "
        f"{contrast['ci_high']:.4f}, p = {contrast['p_value']:.4g})\n"
        f"参照历程: {contrast['ref_history']}；对比历程: {contrast['alt_history']}\n"
        f"有效样本量 ESS = {wres['ess']:.1f}，缩尾个体数 = {wres['n_trimmed']}\n"
        f"权重均值 {weight_summary['mean']:.3f}，最大值 {weight_summary['max']:.3f}\n"
        f"正性: {'通过' if positivity['positivity_ok'] else '未通过'} "
        f"(各时点暴露率 {np.round(positivity['time_prevalence'], 3)})\n"
        f"平衡性(加权SMD): {balance_summary}"
    )

    return {
        "effect": float(contrast["contrast_effect"]),
        "se": float(contrast["se"]),
        "ci_low": float(contrast["ci_low"]),
        "ci_high": float(contrast["ci_high"]),
        "p_value": float(contrast["p_value"]),
        "weights": weights,
        "ess": float(wres["ess"]),
        "n_trimmed": int(wres["n_trimmed"]),
        "weight_summary": weight_summary,
        "balance_table": balance_table,
        "positivity": positivity,
        "contrast": contrast,
        "report": report,
    }


__all__ = [
    "exposure_histories",
    "compute_iptw_weights",
    "weighted_msm",
    "exposure_contrast",
    "all_exposure_contrasts",
    "check_positivity",
    "check_balance",
    "ess",
    "msm_iptw",
]
