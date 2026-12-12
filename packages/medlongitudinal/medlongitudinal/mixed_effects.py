"""混合效应模型模块（对应需求 R3 线性混合效应、R8 非线性混合效应）。

顶层仅 import numpy + ``medlongitudinal._utils``；statsmodels 在 ``_fit_lmm`` 内
局部 import（``MixedLM``），保证 ``import medlongitudinal`` 不触发重依赖。

设计矩阵列序约定（与 gee.py 共享）：``[1, time, group, time×group, cov1, ...]``；
``group=None`` 时 ``[1, time, cov1, ...]``。有 group 时 effect=下标 3（交互项），
无 group 时 effect=下标 1（time）。
"""

from __future__ import annotations

import warnings
from typing import List, Optional, Sequence

import numpy as np

from medlongitudinal._utils import (
    _check_binary,
    _ci_bounds,
    _get_pandas,
    _lazy,
    _ns_basis,
    _poly_basis,
    _result,
    _z_to_p,
    validate_long,
)

__all__ = ["_fit_lmm", "linear_mixed_model", "nonlinear_mixed_model"]


def _build_fixed_effects_df(fit, names: Sequence[str]):
    """由 MixedLMResults 组装命名后的 fixed_effects DataFrame（列 snake_case）。

    仅取固定效应（``fit.fe_params``/``fit.bse_fe``），排除方差分量。
    """
    pd = _get_pandas()
    params = np.asarray(fit.fe_params, dtype=float)
    bse = np.asarray(fit.bse_fe, dtype=float)
    tvals = params / bse
    pvals = np.array([_z_to_p(tv) for tv in tvals])
    ci = [_ci_bounds(params[i], bse[i]) for i in range(len(params))]
    return pd.DataFrame(
        {
            "term": list(names),
            "coefficient": params,
            "std_error": bse,
            "z": tvals,
            "p_value": pvals,
            "ci_low": [c[0] for c in ci],
            "ci_high": [c[1] for c in ci],
        }
    )


def _compute_ic(fit, n_obs: int) -> dict:
    """由 MixedLM REML 对数似然手工计算 AIC/BIC（statsmodels MixedLM 的 aic/bic 为 NaN）。

    AIC = -2·llf + 2·k；BIC = -2·llf + k·log(n_obs)；k = 参数总数（固定 + 方差分量）。
    """
    llf = float(getattr(fit, "llf", np.nan))
    k = len(np.asarray(fit.params, dtype=float))
    return {
        "aic": float(-2.0 * llf + 2.0 * k),
        "bic": float(-2.0 * llf + k * np.log(max(n_obs, 1))),
        "loglik": llf,
    }


def _fit_lmm(y, X, Z, groups, random_state: int = 42,
             random_intercept: bool = True, random_slope: bool = True) -> dict:
    """私有：局部 import MixedLM 拟合，返回规范化的 BLUP DataFrame 与方差分量。

    供 ``linear_mixed_model`` 与 ``joint_model.two_stage_joint_model`` 复用
    （BLUP 单一事实来源）。收敛失败降级重试（lbfgs+maxiter）或抛 RuntimeError。

    参数:
        y: 结局向量 (n,)。
        X: 固定效应设计矩阵 (n, p)。
        Z: 随机效应设计矩阵 (n, q)。
        groups: 分组（患者 ID）向量 (n,)。
        random_state: 保留参数（MixedLM 为确定性优化，无随机性）。
        random_intercept: Z 是否含随机截距列（决定 BLUP/方差分量列标签）。
        random_slope: Z 是否含随机斜率列（决定 BLUP/方差分量列标签）。

    返回:
        dict：
        - ``fit``：MixedLMResults 对象；
        - ``random_effects``：DataFrame(subject_id, b0, b1)（BLUP，b1 为随机斜率效应；
          仅斜率时 b0=0、仅截距时 b1=0）；
        - ``var_components``：dict（intercept_var/slope_var/cov/residual_var）；
        - ``fixed_df``：DataFrame（term 为通用名 x0/x1/...）。
    """
    pd = _get_pandas()
    mixed_mod = _lazy(
        "statsmodels.regression.mixed_linear_model", "statsmodels", extra="statsmodels"
    )
    MixedLM = mixed_mod.MixedLM

    y = np.asarray(y, dtype=float)
    X = np.asarray(X, dtype=float)
    Z = np.asarray(Z, dtype=float)
    groups = np.asarray(groups)
    model = MixedLM(endog=y, exog=X, groups=groups, exog_re=Z)

    def _fit_try(method=None, maxiter=None):
        kwargs = {}
        if method is not None:
            kwargs["method"] = method
        if maxiter is not None:
            kwargs["maxiter"] = maxiter
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            fit = model.fit(**kwargs)
        return fit, caught

    try:
        fit, caught = _fit_try()
    except Exception as first_exc:  # noqa: BLE001
        try:
            fit, caught = _fit_try(method="lbfgs", maxiter=1000)
        except Exception as second_exc:  # noqa: BLE001
            raise RuntimeError(
                f"LMM 拟合失败：{first_exc}；降级重试（lbfgs,maxiter=1000）仍失败：{second_exc}"
            ) from second_exc

    if not getattr(fit, "converged", True):
        try:
            fit, caught = _fit_try(method="lbfgs", maxiter=1000)
        except Exception as second_exc:  # noqa: BLE001
            summary = "\n".join(str(fit.summary()).split("\n")[:15])
            raise RuntimeError(
                f"LMM 未收敛且降级重试失败：{second_exc}\n模型摘要（截断）：\n{summary}"
            ) from second_exc
        if not getattr(fit, "converged", True):
            summary = "\n".join(str(fit.summary()).split("\n")[:15])
            raise RuntimeError(f"LMM 收敛失败（lbfgs 重试后仍未收敛）。摘要（截断）：\n{summary}")

    # 收敛告警统一透出：statsmodels 内部 ConvergenceWarning 被捕获，
    # 此处转成一条中文提示（随机效应方差趋 0 或优化接近边界）。
    cov_re = np.asarray(fit.cov_re, dtype=float)
    diag = np.diag(cov_re)
    if caught or np.any(diag < 1e-6):
        warnings.warn("LMM 优化接近边界或随机效应方差趋 0，结果可能不稳定", stacklevel=3)

    # BLUP 提取（fit.random_effects: dict[group → ndarray(1,q)]）
    re = fit.random_effects
    subjects = list(re.keys())
    arr = np.vstack([np.asarray(re[s], dtype=float).reshape(1, -1) for s in subjects])
    q = arr.shape[1]
    if random_intercept and random_slope:
        b0 = arr[:, 0]
        b1 = arr[:, 1] if q >= 2 else np.zeros(len(subjects), dtype=float)
    elif random_intercept:
        b0 = arr[:, 0]
        b1 = np.zeros(len(subjects), dtype=float)
    else:  # 仅随机斜率
        b0 = np.zeros(len(subjects), dtype=float)
        b1 = arr[:, 0]
    re_df = pd.DataFrame({"subject_id": subjects, "b0": b0, "b1": b1})

    if random_intercept and random_slope:
        intercept_var = float(cov_re[0, 0])
        slope_var = float(cov_re[1, 1]) if cov_re.shape[0] >= 2 else 0.0
        cov = float(cov_re[0, 1]) if cov_re.shape[0] >= 2 else 0.0
    elif random_intercept:
        intercept_var = float(cov_re[0, 0])
        slope_var = 0.0
        cov = 0.0
    else:  # 仅随机斜率
        intercept_var = 0.0
        slope_var = float(cov_re[0, 0])
        cov = 0.0
    var_components = {
        "intercept_var": intercept_var,
        "slope_var": slope_var,
        "cov": cov,
        "residual_var": float(fit.scale),
    }

    fixed_df = _build_fixed_effects_df(fit, [f"x{i}" for i in range(X.shape[1])])
    return {
        "fit": fit,
        "random_effects": re_df,
        "var_components": var_components,
        "fixed_df": fixed_df,
    }


def linear_mixed_model(data, subject_id: str = "subject_id", time: str = "time",
                       value: str = "value", group=None, covariates=None,
                       random_intercept: bool = True, random_slope: bool = True) -> dict:
    """随机截距 + 随机斜率线性混合效应模型（R3）。

    固定效应含 time/group/time×group 交互；返回主效应（交互项系数，系数尺度）。

    参数:
        data: 长格式 DataFrame。
        subject_id: 患者 ID 列名。
        time: 时点列名。
        value: 指标值列名。
        group: 分组列名（0/1）；None 表示无分组。
        covariates: 附加协变量列名列表（可选）。
        random_intercept: 是否含随机截距。
        random_slope: 是否含随机斜率。

    返回:
        dict 键：
        - effect / se / ci_low / ci_high / p_value（主效应，系数尺度）；
        - fixed_effects（DataFrame，全部固定效应系数）；
        - random_effects（dict，方差分量 intercept_var/slope_var/cov/residual_var）；
        - ic（dict：aic/bic/loglik）；
        - model（MixedLMResults）。
    """
    df = validate_long(data, subject_id, time, value)
    n = len(df)
    t = df[time].to_numpy(dtype=float)
    y = df[value].to_numpy(dtype=float)
    groups = df[subject_id].to_numpy()

    cols: List[np.ndarray] = [np.ones(n)]
    names: List[str] = ["intercept"]
    cols.append(t)
    names.append(time)

    effect_idx = 1
    if group is not None:
        if group not in df.columns:
            raise ValueError(f"缺少分组列：{group}")
        g = _check_binary(df[group].to_numpy(), name=group)
        if np.unique(g).size < 2:
            warnings.warn(
                f"分组 {group} 无变异（全 {int(g[0])}），time×group 交互项无意义",
                stacklevel=2,
            )
        cols.append(g)
        names.append(group)
        cols.append(t * g)
        names.append(f"{time}:{group}")
        effect_idx = 3

    if covariates is not None:
        for c in list(covariates):
            if c not in df.columns:
                raise ValueError(f"缺少协变量列：{c}")
            cols.append(df[c].to_numpy(dtype=float))
            names.append(c)

    X = np.column_stack(cols)

    z_cols: List[np.ndarray] = []
    if random_intercept:
        z_cols.append(np.ones(n))
    if random_slope:
        z_cols.append(t)
    if not z_cols:
        z_cols.append(np.ones(n))
    Z = np.column_stack(z_cols)

    out = _fit_lmm(y, X, Z, groups, random_intercept=random_intercept, random_slope=random_slope)
    fit = out["fit"]

    params = np.asarray(fit.fe_params, dtype=float)
    bse = np.asarray(fit.bse_fe, dtype=float)
    effect = float(params[effect_idx])
    se = float(bse[effect_idx])
    ci_low, ci_high = _ci_bounds(effect, se)
    p_value = _z_to_p(params[effect_idx] / bse[effect_idx])

    ic = _compute_ic(fit, n)

    return _result(
        effect,
        se,
        ci_low,
        ci_high,
        p_value,
        fixed_effects=_build_fixed_effects_df(fit, names),
        random_effects=out["var_components"],
        ic=ic,
        model=fit,
    )


def nonlinear_mixed_model(data, subject_id: str = "subject_id", time: str = "time",
                          value: str = "value", group=None, poly_degree=None,
                          spline_knots=None, random_intercept: bool = True,
                          random_slope: bool = True, **kw) -> dict:
    """非线性混合效应模型（R8）：时间多项式（poly_degree）或自然三次样条（spline_knots）。

    主效应 ``effect`` = 主非线性项系数（poly 为最高阶 t^poly_degree；样条为最后一个基列）。
    样条基用 ``_ns_basis`` 手写（numpy，不引 R）。

    参数:
        data: 长格式 DataFrame。
        subject_id: 患者 ID 列名。
        time: 时点列名。
        value: 指标值列名。
        group: 分组列名（可选，作为主效应加入）。
        poly_degree: 时间多项式最高阶（≥2）；与 spline_knots 二选一。
        spline_knots: 自然三次样条内结点（升序数组）。
        random_intercept: 是否含随机截距。
        random_slope: 是否含随机斜率。

    返回:
        dict 键：effect/se/ci_low/ci_high/p_value、fixed_effects、random_effects、
        ic、model。
    """
    if (poly_degree is None) == (spline_knots is None):
        raise ValueError("poly_degree 与 spline_knots 必须且只能指定其一")

    df = validate_long(data, subject_id, time, value)
    n = len(df)
    t = df[time].to_numpy(dtype=float)
    y = df[value].to_numpy(dtype=float)
    groups = df[subject_id].to_numpy()

    if poly_degree is not None:
        degree = int(poly_degree)
        if degree < 2:
            raise ValueError("poly_degree 必须 ≥ 2（非线性至少二阶）")
        basis = _poly_basis(t, degree)  # [1, t, ..., t^degree]
        names = [time] + [f"{time}^{k}" for k in range(1, degree + 1)]
        effect_idx = degree
    else:
        knots = np.asarray(spline_knots, dtype=float)
        basis = _ns_basis(t, knots)  # (n, K)
        names = [f"ns{k}" for k in range(basis.shape[1])]
        effect_idx = basis.shape[1] - 1

    cols = [basis]
    if group is not None:
        if group not in df.columns:
            raise ValueError(f"缺少分组列：{group}")
        g = _check_binary(df[group].to_numpy(), name=group)
        cols.append(g.reshape(-1, 1))
        names.append(group)
    X = np.column_stack(cols)
    # 设计矩阵列序：时间基在前，group 追加在后 → effect_idx 仍指向主非线性项

    z_cols: List[np.ndarray] = []
    if random_intercept:
        z_cols.append(np.ones(n))
    if random_slope:
        z_cols.append(t)
    if not z_cols:
        z_cols.append(np.ones(n))
    Z = np.column_stack(z_cols)

    out = _fit_lmm(y, X, Z, groups, random_intercept=random_intercept, random_slope=random_slope)
    fit = out["fit"]

    params = np.asarray(fit.fe_params, dtype=float)
    bse = np.asarray(fit.bse_fe, dtype=float)
    effect = float(params[effect_idx])
    se = float(bse[effect_idx])
    ci_low, ci_high = _ci_bounds(effect, se)
    p_value = _z_to_p(params[effect_idx] / bse[effect_idx])

    ic = _compute_ic(fit, n)

    return _result(
        effect,
        se,
        ci_low,
        ci_high,
        p_value,
        fixed_effects=_build_fixed_effects_df(fit, names),
        random_effects=out["var_components"],
        ic=ic,
        model=fit,
    )
