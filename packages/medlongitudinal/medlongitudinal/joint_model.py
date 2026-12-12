"""联合模型模块（对应需求 R7 两阶段联合、R11 共享参数联合近似）。

顶层仅 import numpy + ``medlongitudinal._utils`` + ``mixed_effects._fit_lmm``
（mixed_effects 顶层无 statsmodels，import 安全）；lifelines 在函数体内局部 import。

两阶段法为 naive 两阶段（忽略 BLUP 估计误差），仅供探索性预后分析；
共享参数法为纯 Python 近似，与 R JMbayes2 不逐位对齐。
"""

from __future__ import annotations

import warnings
from typing import List, Optional

import numpy as np

from medlongitudinal._utils import (
    _ci_bounds,
    _get_pandas,
    _lazy,
    _result,
    _z_to_p,
    validate_long,
)
from medlongitudinal.mixed_effects import _fit_lmm

__all__ = ["two_stage_joint_model", "joint_model_shared"]


def _stage1_lmm(data, subject_id: str, time: str, value: str,
                random_intercept: bool, random_slope: bool) -> dict:
    """阶段 1：对纵向轨迹拟合 LMM（value ~ time + 随机截距/斜率），返回 BLUP 与摘要。

    返回:
        dict：``stage1``（LMM 结果 dict）、``blup``（DataFrame subject_id/b0/b1）、
        ``df``（排序后长表）。
    """
    df = validate_long(data, subject_id, time, value)
    n = len(df)
    t = df[time].to_numpy(dtype=float)
    y = df[value].to_numpy(dtype=float)
    groups = df[subject_id].to_numpy()

    X = np.column_stack([np.ones(n), t])
    z_cols: List[np.ndarray] = []
    if random_intercept:
        z_cols.append(np.ones(n))
    if random_slope:
        z_cols.append(t)
    if not z_cols:
        raise ValueError("random_intercept 与 random_slope 至少需开启其一")
    Z = np.column_stack(z_cols)

    fit_out = _fit_lmm(y, X, Z, groups, random_intercept=random_intercept,
                       random_slope=random_slope)
    fit = fit_out["fit"]
    params = np.asarray(fit.fe_params, dtype=float)
    bse = np.asarray(fit.bse_fe, dtype=float)
    time_effect = float(params[1])
    time_se = float(bse[1])
    lo, hi = _ci_bounds(time_effect, time_se)

    stage1 = _result(
        time_effect,
        time_se,
        lo,
        hi,
        _z_to_p(time_effect / time_se),
        random_effects=fit_out["var_components"],
        model=fit,
    )
    return {"stage1": stage1, "blup": fit_out["random_effects"], "df": df}


def _baseline_survival(df, subject_id: str, duration: str, event: str, covariates):
    """从长表抽取每患者唯一的基线生存信息（duration/event/基线协变量）。"""
    keep = [subject_id, duration, event] + list(covariates or [])
    return df.drop_duplicates(subject_id, keep="first")[keep].reset_index(drop=True)


def two_stage_joint_model(data, subject_id: str = "subject_id", time: str = "time",
                          value: str = "value", duration: str = "duration",
                          event: str = "event", random_intercept: bool = True,
                          random_slope: bool = True, covariates=None,
                          time_covariates=None) -> dict:
    """两阶段联合模型（R7，naive 两阶段，忽略 BLUP 估计误差）。

    阶段 1：LMM（BLUP 随机截距/斜率）；阶段 2：Cox PH（随机斜率 b1 + 基线协变量）。
    ``time_covariates`` 为 API 预留（naive 两阶段只用基线协变量）。

    参数:
        data: 长格式 DataFrame（含 subject_id/time/value/duration/event）。
        subject_id: 患者 ID 列名。
        time: 时点列名。
        value: 指标值列名。
        duration: 生存时长列名。
        event: 事件指示列名（0/1）。
        random_intercept: 阶段 1 是否含随机截距。
        random_slope: 阶段 1 是否含随机斜率（b1 为阶段 2 主协变量）。
        covariates: 阶段 2 基线协变量列名列表（可选）。
        time_covariates: 预留参数（当前未使用）。

    返回:
        dict 键：
        - effect / se / ci_low / ci_high / p_value（随机斜率 log HR，系数尺度）；
        - hazard_ratio / hr_ci_low / hr_ci_high；
        - stage1（LMM 结果 dict）、stage2（Cox 结果 dict）；
        - random_effects（DataFrame：subject_id/b0/b1，BLUP）；
        - model（CoxPHFitter）。
    """
    pd = _get_pandas()
    if duration not in data.columns or event not in data.columns:
        raise ValueError(f"data 缺少生存结局列：{duration}/{event}")

    out = _stage1_lmm(data, subject_id, time, value, random_intercept, random_slope)
    stage1 = out["stage1"]
    blup = out["blup"]
    df = out["df"]

    baseline = _baseline_survival(df, subject_id, duration, event, covariates)
    baseline = baseline.merge(blup, on=subject_id, how="inner")

    lifelines_mod = _lazy("lifelines", "lifelines", extra="lifelines")
    CoxPHFitter = lifelines_mod.CoxPHFitter
    cox_cols = ["b1"] + list(covariates or [])
    cph = CoxPHFitter()
    cph.fit(baseline[[duration, event] + cox_cols], duration_col=duration, event_col=event)

    summary = cph.summary
    effect = float(summary.loc["b1", "coef"])
    se = float(summary.loc["b1", "se(coef)"])
    ci_low = float(summary.loc["b1", "coef lower 95%"])
    ci_high = float(summary.loc["b1", "coef upper 95%"])
    p_value = _z_to_p(effect / se)
    hazard_ratio = float(summary.loc["b1", "exp(coef)"])
    hr_ci_low = float(summary.loc["b1", "exp(coef) lower 95%"])
    hr_ci_high = float(summary.loc["b1", "exp(coef) upper 95%"])

    stage2 = _result(
        effect,
        se,
        ci_low,
        ci_high,
        p_value,
        hazard_ratio=hazard_ratio,
        hr_ci_low=hr_ci_low,
        hr_ci_high=hr_ci_high,
        params=pd.DataFrame(
            {
                "term": summary.index.tolist(),
                "coefficient": summary["coef"].tolist(),
                "hazard_ratio": summary["exp(coef)"].tolist(),
                "std_error": summary["se(coef)"].tolist(),
                "z": summary["z"].tolist(),
                "p_value": summary["p"].tolist(),
                "ci_low": summary["coef lower 95%"].tolist(),
                "ci_high": summary["coef upper 95%"].tolist(),
            }
        ),
        model=cph,
    )

    return _result(
        effect,
        se,
        ci_low,
        ci_high,
        p_value,
        hazard_ratio=hazard_ratio,
        hr_ci_low=hr_ci_low,
        hr_ci_high=hr_ci_high,
        stage1=stage1,
        stage2=stage2,
        random_effects=blup,
        model=cph,
    )


def _cox_breslow_loglik(duration, event, eta) -> float:
    """Breslow 偏对数似然（给定风险得分 eta，系数固定为 1）。用于 profile 似然网格搜索。"""
    duration = np.asarray(duration, dtype=float)
    event = np.asarray(event, dtype=float)
    eta = np.asarray(eta, dtype=float)
    order = np.argsort(duration)
    ev = event[order]
    e = eta[order]
    shift = float(np.max(e))
    exp_e = np.exp(e - shift)
    cum = np.cumsum(exp_e[::-1])[::-1]
    ll = 0.0
    for i in np.where(ev == 1)[0]:
        ll += (e[i] - shift) - np.log(cum[i])
    return float(ll)


def joint_model_shared(data, subject_id: str = "subject_id", time: str = "time",
                       value: str = "value", duration: str = "duration",
                       event: str = "event", alpha_grid=None,
                       random_intercept: bool = True, random_slope: bool = True,
                       **kw) -> dict:
    """共享参数法联合模型（R11，P2 预留）。

    **Python 近似实现，与 R JMbayes2 不逐位对齐。**

    阶段 1：LMM 得 BLUP 随机斜率 b1_i（共享随机效应）；
    阶段 2：生存子模型 h_i(t) = h0(t)·exp(α·b1_i)，在 ``alpha_grid`` 上最大化
    Breslow 偏似然（profile 似然）估计关联参数 α。

    参数:
        data: 长格式 DataFrame（含 subject_id/time/value/duration/event）。
        subject_id: 患者 ID 列名。
        time: 时点列名。
        value: 指标值列名。
        duration: 生存时长列名。
        event: 事件指示列名（0/1）。
        alpha_grid: 关联参数候选网格（默认 linspace(-2, 2, 81)）。
        random_intercept / random_slope: 阶段 1 随机效应开关。

    返回:
        dict 键：alpha、effect/se/ci_low/ci_high/p_value（=alpha 及近似 Wald）、
        hazard_ratio/hr_ci_low/hr_ci_high、stage1、stage2、random_effects、model。
    """
    pd = _get_pandas()
    if duration not in data.columns or event not in data.columns:
        raise ValueError(f"data 缺少生存结局列：{duration}/{event}")

    out = _stage1_lmm(data, subject_id, time, value, random_intercept, random_slope)
    stage1 = out["stage1"]
    blup = out["blup"]
    df = out["df"]

    baseline = _baseline_survival(df, subject_id, duration, event, covariates=None)
    baseline = baseline.merge(blup, on=subject_id, how="inner")
    dur = baseline[duration].to_numpy(dtype=float)
    ev = baseline[event].to_numpy(dtype=float)
    b1 = baseline["b1"].to_numpy(dtype=float)

    if alpha_grid is None:
        alpha_grid = np.linspace(-2.0, 2.0, 81)
    alpha_grid = np.asarray(alpha_grid, dtype=float)
    lls = np.array([_cox_breslow_loglik(dur, ev, a * b1) for a in alpha_grid])
    alpha = float(alpha_grid[int(np.argmax(lls))])

    # 用 CoxPHFitter 估计 b1 的 Wald 标准误（近似），供 se/ci/p 与 HR 计算
    lifelines_mod = _lazy("lifelines", "lifelines", extra="lifelines")
    CoxPHFitter = lifelines_mod.CoxPHFitter
    cph = CoxPHFitter()
    cph.fit(baseline[[duration, event, "b1"]], duration_col=duration, event_col=event)
    se = float(cph.summary.loc["b1", "se(coef)"])
    ci_low, ci_high = _ci_bounds(alpha, se)
    p_value = _z_to_p(alpha / se)
    hazard_ratio = float(np.exp(alpha))
    hr_ci_low = float(np.exp(ci_low))
    hr_ci_high = float(np.exp(ci_high))

    stage2 = _result(
        alpha,
        se,
        ci_low,
        ci_high,
        p_value,
        hazard_ratio=hazard_ratio,
        hr_ci_low=hr_ci_low,
        hr_ci_high=hr_ci_high,
        alpha=alpha,
        model=cph,
    )

    return _result(
        alpha,
        se,
        ci_low,
        ci_high,
        p_value,
        alpha=alpha,
        hazard_ratio=hazard_ratio,
        hr_ci_low=hr_ci_low,
        hr_ci_high=hr_ci_high,
        stage1=stage1,
        stage2=stage2,
        random_effects=blup,
        model=cph,
    )
