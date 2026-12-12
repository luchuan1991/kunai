"""孟德尔随机化（Mendelian Randomization）模块。

对应资产库第六十五章，需求 R-14~R-18。

实现 IVW（逆方差加权）、Egger 回归、加权中位数、Cochran Q 异质性检验、
MR-PRESSO（近似实现）、留一法、Steiger 方向检验、F 统计量（工具强度）。

用法：
    from medcausal import mr_ivw, mr_egger
    beta, se = mr_ivw(beta_gy, se_gy, beta_gx, se_gx)      # 仍可 tuple 解包
    slope, intercept = mr_egger(beta_gy, se_gy, beta_gx, se_gx)
"""

from __future__ import annotations

from typing import Optional

import numpy as np
from scipy.stats import chi2, norm

from medcausal._utils import (
    _UnpackableDict,
    _as_float_array,
    _bootstrap,
    _check_lengths_equal,
    _ci_bounds,
    _z_to_p,
)


def _check_mr_inputs(beta_gy, se_gy, beta_gx, se_gx):
    """校验 MR 四向量长度一致且非空。"""
    beta_gy = _as_float_array(beta_gy, name="beta_gy")
    se_gy = _as_float_array(se_gy, name="se_gy")
    beta_gx = _as_float_array(beta_gx, name="beta_gx")
    se_gx = _as_float_array(se_gx, name="se_gx")
    _check_lengths_equal({"beta_gy": beta_gy, "se_gy": se_gy,
                          "beta_gx": beta_gx, "se_gx": se_gx})
    if len(beta_gy) < 1:
        raise ValueError("至少需要一个工具变量（SNP）")
    if np.any(beta_gx == 0):
        bad = np.where(beta_gx == 0)[0].tolist()
        raise ValueError(
            f"beta_gx 含 0 值（下标 {bad}），会导致 Wald 比值除零，请剔除这些工具变量"
        )
    return beta_gy, se_gy, beta_gx, se_gx


def _ratio_and_var(beta_gy, beta_gx, se_gy):
    """每个 SNP 的 Wald 比值及其方差。"""
    ratio = beta_gy / beta_gx
    var_ratio = se_gy ** 2 / beta_gx ** 2
    return ratio, var_ratio


def mr_ivw(beta_gy, se_gy, beta_gx, se_gx) -> _UnpackableDict:
    """IVW 逆方差加权（MR 主方法）。（R-14 基础，向后兼容 tuple 解包）

    参数:
        beta_gy: SNP→结局效应 (k,)。
        se_gy: 其标准误 (k,)。
        beta_gx: SNP→暴露效应 (k,)。
        se_gx: 其标准误 (k,)（本方法不使用，保留接口）。

    返回:
        _UnpackableDict，键 {beta, se, ci_low, ci_high, p_value}；
        支持 ``beta, se = mr_ivw(...)``。
    """
    beta_gy, se_gy, beta_gx, _ = _check_mr_inputs(beta_gy, se_gy, beta_gx, se_gx)
    ratio, var_ratio = _ratio_and_var(beta_gy, beta_gx, se_gy)
    w = 1.0 / var_ratio
    beta = float(np.sum(w * ratio) / np.sum(w))
    se = float(np.sqrt(1.0 / np.sum(w)))
    ci_low, ci_high = _ci_bounds(beta, se)
    p_value = _z_to_p(beta / se) if se > 0 else 1.0
    return _UnpackableDict(
        {
            "beta": beta,
            "se": se,
            "ci_low": float(ci_low),
            "ci_high": float(ci_high),
            "p_value": p_value,
        },
        unpack_order=["beta", "se"],
    )


def mr_egger(beta_gy, se_gy, beta_gx, se_gx) -> _UnpackableDict:
    """Egger 回归（检测/校正水平多效性）。（R-18，向后兼容 tuple 解包）

    参数:
        beta_gy / se_gy / beta_gx / se_gx: 同上。

    返回:
        _UnpackableDict，键 {beta, beta_se, intercept, intercept_se,
        intercept_p, ci_low, ci_high, p_value}；
        支持 ``slope, intercept = mr_egger(...)``（前两元素仍为 slope/intercept）。
    """
    beta_gy, se_gy, beta_gx, _ = _check_mr_inputs(beta_gy, se_gy, beta_gx, se_gx)
    w = 1.0 / se_gy ** 2
    x = beta_gx
    y = beta_gy
    s_w = np.sum(w)
    s_wx = np.sum(w * x)
    s_wy = np.sum(w * y)
    s_wxx = np.sum(w * x * x)
    s_wxy = np.sum(w * x * y)
    denom = s_w * s_wxx - s_wx ** 2
    if abs(denom) < 1e-12:
        raise ValueError("Egger 回归设计矩阵奇异，无法估计")
    beta = float((s_w * s_wxy - s_wx * s_wy) / denom)
    intercept = float((s_wy - beta * s_wx) / s_w)
    beta_se = float(np.sqrt(s_w / denom))
    intercept_se = float(np.sqrt(s_wxx / denom))
    intercept_p = _z_to_p(intercept / intercept_se) if intercept_se > 0 else 1.0
    ci_low, ci_high = _ci_bounds(beta, beta_se)
    p_value = _z_to_p(beta / beta_se) if beta_se > 0 else 1.0
    return _UnpackableDict(
        {
            "beta": beta,
            "beta_se": beta_se,
            "intercept": intercept,
            "intercept_se": intercept_se,
            "intercept_p": intercept_p,
            "ci_low": float(ci_low),
            "ci_high": float(ci_high),
            "p_value": p_value,
        },
        unpack_order=["beta", "intercept"],
    )


def _weighted_median_est(beta_gy, se_gy, beta_gx, se_gx) -> float:
    """加权中位数点估计（Bowden et al. 2016）。"""
    ratio = beta_gy / beta_gx
    w = beta_gx ** 2 / se_gy ** 2
    order = np.argsort(ratio)
    ratio_sorted = ratio[order]
    w_sorted = w[order]
    cum = np.cumsum(w_sorted)
    total = cum[-1]
    pos = np.searchsorted(cum, total / 2.0)
    pos = min(pos, len(ratio_sorted) - 1)
    return float(ratio_sorted[pos])


def mr_weighted_median(beta_gy, se_gy, beta_gx, se_gx,
                       n_bootstrap: int = 1000, random_state: int = 42) -> dict:
    """加权中位数估计（对 >50% 无效 IV 稳健）。（R-14）

    SE 通过 bootstrap（按 IV 有放回重采样）获得。

    返回:
        dict，键 {beta, se, ci_low, ci_high, p_value}。
    """
    beta_gy, se_gy, beta_gx, se_gx = _check_mr_inputs(beta_gy, se_gy, beta_gx, se_gx)
    beta = _weighted_median_est(beta_gy, se_gy, beta_gx, se_gx)
    boot = _bootstrap(_weighted_median_est, beta_gy, se_gy, beta_gx, se_gx,
                      n_bootstrap=n_bootstrap, random_state=random_state)
    se = float(np.std(boot, ddof=1))
    ci_low, ci_high = _ci_bounds(beta, se)
    p_value = _z_to_p(beta / se) if se > 0 else 1.0
    return {
        "beta": beta,
        "se": se,
        "ci_low": float(ci_low),
        "ci_high": float(ci_high),
        "p_value": p_value,
    }


def mr_cochran_q(beta_gy, se_gy, beta_gx, se_gx) -> dict:
    """Cochran Q 异质性检验 + I²。（R-15）

    返回:
        dict，键 {Q, df, p_value, I2}。
    """
    beta_gy, se_gy, beta_gx, _ = _check_mr_inputs(beta_gy, se_gy, beta_gx, se_gx)
    ratio, var_ratio = _ratio_and_var(beta_gy, beta_gx, se_gy)
    w = 1.0 / var_ratio
    beta = np.sum(w * ratio) / np.sum(w)
    q = float(np.sum(w * (ratio - beta) ** 2))
    df = len(ratio) - 1
    p_value = float(chi2.sf(q, df)) if df > 0 else 1.0
    i2 = float(max(0.0, (q - df) / q)) if q > 0 else 0.0
    return {"Q": q, "df": int(df), "p_value": p_value, "I2": i2}


def mr_presso(beta_gy, se_gy, beta_gx, se_gx,
              n_dist: int = 1000, random_state: int = 42) -> dict:
    """MR-PRESSO 全局检验 + 离群校正（**近似实现**）。（R-16）

    近似策略（docstring 明示）：留一（迭代剔除）回归 + 标准化残差 +
    参考分布（在原模型下模拟 beta_gy 得到 RSS 与最大标准化残差的零分布）。
    与 R 包 MR-PRESSO 不完全等价。

    参数:
        beta_gy / se_gy / beta_gx / se_gx: MR 汇总统计量。
        n_dist: 参考分布模拟次数。
        random_state: 随机种子。

    返回:
        dict，键 {global_test_p, rss_obs, n_outliers, outlier_idx,
        beta_corrected, se_corrected}。
    """
    beta_gy, se_gy, beta_gx, _ = _check_mr_inputs(beta_gy, se_gy, beta_gx, se_gx)
    k = len(beta_gy)
    ratio = beta_gy / beta_gx
    var_ratio = se_gy ** 2 / beta_gx ** 2
    w = 1.0 / var_ratio
    beta_full = float(np.sum(w * ratio) / np.sum(w))

    def _rss(bg, bx, sg):
        r = bg / bx
        v = sg ** 2 / bx ** 2
        ww = 1.0 / v
        b = np.sum(ww * r) / np.sum(ww)
        return float(np.sum(((r - b) / np.sqrt(v)) ** 2))

    rss_obs = _rss(beta_gy, beta_gx, se_gy)

    rng = np.random.default_rng(random_state)
    rss_sim = np.zeros(n_dist, dtype=float)
    max_abs_sim = np.zeros(n_dist, dtype=float)
    for b in range(n_dist):
        bg_sim = beta_full * beta_gx + rng.normal(0.0, se_gy)
        r_sim = bg_sim / beta_gx
        ww = 1.0 / var_ratio
        b_sim = np.sum(ww * r_sim) / np.sum(ww)
        std_sim = (r_sim - b_sim) / np.sqrt(var_ratio)
        rss_sim[b] = np.sum(std_sim ** 2)
        max_abs_sim[b] = np.max(np.abs(std_sim))
    global_test_p = float(np.mean(rss_sim >= rss_obs))
    threshold = float(np.quantile(max_abs_sim, 0.95))

    # 迭代剔除离群 IV（仅当全局检验显著）
    idx = np.arange(k)
    outliers: list = []
    if global_test_p < 0.05:
        while len(idx) > 2:
            bg_c = beta_gy[idx]
            bx_c = beta_gx[idx]
            sg_c = se_gy[idx]
            r_c = bg_c / bx_c
            v_c = sg_c ** 2 / bx_c ** 2
            w_c = 1.0 / v_c
            b_c = np.sum(w_c * r_c) / np.sum(w_c)
            std_c = (r_c - b_c) / np.sqrt(v_c)
            j = int(np.argmax(np.abs(std_c)))
            if abs(std_c[j]) > threshold:
                outliers.append(int(idx[j]))
                idx = np.delete(idx, j)
            else:
                break

    bg_c = beta_gy[idx]
    bx_c = beta_gx[idx]
    sg_c = se_gy[idx]
    r_c = bg_c / bx_c
    v_c = sg_c ** 2 / bx_c ** 2
    w_c = 1.0 / v_c
    beta_corrected = float(np.sum(w_c * r_c) / np.sum(w_c))
    se_corrected = float(np.sqrt(1.0 / np.sum(w_c)))

    return {
        "global_test_p": global_test_p,
        "rss_obs": rss_obs,
        "n_outliers": int(len(outliers)),
        "outlier_idx": np.array(outliers, dtype=int),
        "beta_corrected": beta_corrected,
        "se_corrected": se_corrected,
    }


def mr_leave_one_out(beta_gy, se_gy, beta_gx, se_gx) -> dict:
    """留一法（LOO）敏感性分析。（R-17）

    返回:
        dict，键 {beta(k,), se(k,), ci_low(k,), ci_high(k,)}。
    """
    beta_gy, se_gy, beta_gx, _ = _check_mr_inputs(beta_gy, se_gy, beta_gx, se_gx)
    k = len(beta_gy)
    betas = np.zeros(k)
    ses = np.zeros(k)
    for i in range(k):
        mask = np.ones(k, dtype=bool)
        mask[i] = False
        res = mr_ivw(beta_gy[mask], se_gy[mask], beta_gx[mask], se_gx[mask])
        betas[i] = res["beta"]
        ses[i] = res["se"]
    ci_low = betas - norm.ppf(0.975) * ses
    ci_high = betas + norm.ppf(0.975) * ses
    return {"beta": betas, "se": ses, "ci_low": ci_low, "ci_high": ci_high}


def _per_snp_r2(beta, se, n):
    """每 SNP 解释方差（R² = F/(F+n-2)，F=(β/se)²）。"""
    f = (beta / se) ** 2
    return f / (f + n - 2)


def mr_steiger(beta_gx, se_gx, beta_gy, se_gy, n=None) -> dict:
    """Steiger 方向检验（暴露方向是否解释更多方差）。（R-17）

    参数:
        beta_gx / se_gx: SNP→暴露效应与 SE。
        beta_gy / se_gy: SNP→结局效应与 SE。
        n: 样本量；None 时 r2_exposure/r2_outcome 返回 NaN，
            方向判断退化为 |beta_gx|>|beta_gy| 启发式。

    返回:
        dict，键 {r2_exposure, r2_outcome, direction_correct, steiger_p}。
    """
    beta_gx, se_gx, beta_gy, se_gy = _check_mr_inputs(beta_gx, se_gx, beta_gy, se_gy)
    if n is None:
        direction_correct = bool(np.sum(np.abs(beta_gx)) > np.sum(np.abs(beta_gy)))
        return {
            "r2_exposure": float("nan"),
            "r2_outcome": float("nan"),
            "direction_correct": direction_correct,
            "steiger_p": float("nan"),
        }

    r2_exp = float(np.sum(_per_snp_r2(beta_gx, se_gx, n)))
    r2_out = float(np.sum(_per_snp_r2(beta_gy, se_gy, n)))

    # delta 法近似 steiger_p：d(r²)/dβ = 2β/se² · c/(F+c)²，c=n-2
    def _se_r2(beta, se, n):
        f = (beta / se) ** 2
        c = n - 2
        grad = 2.0 * beta / se ** 2 * c / (f + c) ** 2
        return np.sqrt(np.sum((grad * se) ** 2))

    se_exp = _se_r2(beta_gx, se_gx, n)
    se_out = _se_r2(beta_gy, se_gy, n)
    diff = r2_exp - r2_out
    se_diff = np.sqrt(se_exp ** 2 + se_out ** 2)
    steiger_p = float(1.0 - norm.cdf(diff / se_diff)) if se_diff > 0 else 1.0
    return {
        "r2_exposure": r2_exp,
        "r2_outcome": r2_out,
        "direction_correct": bool(r2_exp > r2_out),
        "steiger_p": steiger_p,
    }


def mr_fstat(beta_gx, se_gx, n) -> dict:
    """F 统计量（工具强度）。（R-17）

    参数:
        beta_gx / se_gx: SNP→暴露效应与 SE。
        n: 样本量（本函数 F=(β/se)² 不依赖 n，保留接口）。

    返回:
        dict，键 {f_stat(k,), mean_f, strong_instruments(bool)}。
    """
    beta_gx = _as_float_array(beta_gx, name="beta_gx")
    se_gx = _as_float_array(se_gx, name="se_gx")
    _check_lengths_equal({"beta_gx": beta_gx, "se_gx": se_gx})
    f_stat = (beta_gx / se_gx) ** 2
    mean_f = float(np.mean(f_stat))
    return {
        "f_stat": f_stat,
        "mean_f": mean_f,
        "strong_instruments": bool(mean_f > 10),
    }


__all__ = [
    "mr_ivw",
    "mr_egger",
    "mr_weighted_median",
    "mr_cochran_q",
    "mr_presso",
    "mr_leave_one_out",
    "mr_steiger",
    "mr_fstat",
]
