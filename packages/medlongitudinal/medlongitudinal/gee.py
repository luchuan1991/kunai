"""广义估计方程 GEE 模块（对应需求 R4）。

处理组间重复测量相关，比较总体均值变化；工作相关结构可选
exchangeable / independence / ar1。设计矩阵列序与 mixed_effects.py 一致
（``[1, time, group, time×group, cov1, ...]``）。

顶层仅 import numpy + ``medlongitudinal._utils``；statsmodels 在函数体内局部 import。
"""

from __future__ import annotations

import warnings
from typing import List, Optional

import numpy as np

from medlongitudinal._utils import (
    _check_binary,
    _ci_bounds,
    _get_pandas,
    _lazy,
    _result,
    _z_to_p,
    validate_long,
)

__all__ = ["gee"]

_COV_STRUCT_MAP = {
    "exchangeable": "Exchangeable",
    "independence": "Independence",
    "ar1": "Autoregressive",
}


def gee(data, subject_id: str = "subject_id", time: str = "time", value: str = "value",
        group=None, covariates=None, family: str = "gaussian",
        corr_struct: str = "exchangeable") -> dict:
    """GEE 重复测量模型（R4）。

    参数:
        data: 长格式 DataFrame。
        subject_id: 患者 ID 列名。
        time: 时点列名。
        value: 指标值列名。
        group: 分组列名（0/1）；None 表示无分组。
        covariates: 附加协变量列名列表（可选）。
        family: 分布族（当前仅支持 "gaussian"）。
        corr_struct: 工作相关结构 ∈ {"exchangeable", "independence", "ar1"}。

    返回:
        dict 键：
        - effect / se / ci_low / ci_high / p_value（time×group 交互项，系数尺度）；
        - params（DataFrame，全部系数）；
        - corr_struct（元信息 str）；
        - model（GEEResults）。
    """
    pd = _get_pandas()
    if family != "gaussian":
        raise ValueError(f"当前仅支持 family='gaussian'，收到 {family}")
    if corr_struct not in _COV_STRUCT_MAP:
        raise ValueError(
            f"未知 corr_struct：{corr_struct}（可选 {list(_COV_STRUCT_MAP)}）"
        )

    gee_mod = _lazy(
        "statsmodels.genmod.generalized_estimating_equations", "statsmodels",
        extra="statsmodels",
    )
    families_mod = _lazy("statsmodels.genmod.families", "statsmodels", extra="statsmodels")
    cov_mod = _lazy("statsmodels.genmod.cov_struct", "statsmodels", extra="statsmodels")

    GEE = gee_mod.GEE
    Gaussian = families_mod.Gaussian
    Exchangeable = cov_mod.Exchangeable
    Independence = cov_mod.Independence
    Autoregressive = cov_mod.Autoregressive

    if corr_struct == "ar1":
        # grid=True 避免等距时点下 Autoregressive「unable to find right bracket」
        cov_struct = Autoregressive(grid=True)
    elif corr_struct == "exchangeable":
        cov_struct = Exchangeable()
    else:
        cov_struct = Independence()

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

    model = GEE(
        endog=y,
        exog=X,
        groups=groups,
        family=Gaussian(),
        cov_struct=cov_struct,
    )
    fit = model.fit()  # 默认 robust（sandwich）SE

    params = np.asarray(fit.params, dtype=float)
    bse = np.asarray(fit.bse, dtype=float)
    effect = float(params[effect_idx])
    se = float(bse[effect_idx])
    ci_low, ci_high = _ci_bounds(effect, se)
    p_value = _z_to_p(fit.tvalues[effect_idx])

    params_df = pd.DataFrame(
        {
            "term": names,
            "coefficient": params,
            "std_error": bse,
            "z": np.asarray(fit.tvalues, dtype=float),
            "p_value": np.asarray(fit.pvalues, dtype=float),
            "ci_low": [params[i] - 1.959963984540054 * bse[i] for i in range(len(params))],
            "ci_high": [params[i] + 1.959963984540054 * bse[i] for i in range(len(params))],
        }
    )

    return _result(
        effect,
        se,
        ci_low,
        ci_high,
        p_value,
        params=params_df,
        corr_struct=corr_struct,
        model=fit,
    )
