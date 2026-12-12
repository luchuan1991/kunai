"""R3（LMM）/ R4（GEE）/ R8（非线性混合效应）单测。"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from medlongitudinal.gee import gee
from medlongitudinal.mixed_effects import linear_mixed_model, nonlinear_mixed_model
from medlongitudinal._utils import _ns_basis

from _simdata import make_longitudinal_cohort


def _make_quadratic_cohort(n_patients: int = 60, seed: int = 42):
    """二次轨迹合成数据 y = t² + b0 + b1·t + ε。

    b0~N(0,0.1)（随机截距）、b1~N(0,0.1)（随机斜率）、ε~N(0,0.05)；总体均值曲线为 t²。
    """
    rng = np.random.default_rng(seed)
    times = np.arange(5, dtype=float)
    rows = []
    for i in range(n_patients):
        b0 = rng.normal(0.0, 0.1)
        b1 = rng.normal(0.0, 0.1)
        for t in times:
            y = t ** 2 + b0 + b1 * t + rng.normal(0.0, 0.05)
            rows.append({"subject_id": f"S{i:03d}", "time": t, "value": y})
    return pd.DataFrame(rows)


# ============================================================================
# R3 线性混合效应模型
# ============================================================================


def test_lmm_reference_case_slope_diff():
    """参考案例：case 斜率 1.13 vs control 0.09，斜率差 ≈1.04，p<0.001。"""
    data = make_longitudinal_cohort()
    res = linear_mixed_model(data, group="group")
    assert 0.94 <= res["effect"] <= 1.14
    assert res["effect"] > 0.0
    assert res["p_value"] < 0.001
    assert res["effect"] == pytest.approx(1.04, abs=0.10)


def test_lmm_returns_required_keys():
    res = linear_mixed_model(make_longitudinal_cohort(), group="group")
    for key in ("effect", "se", "ci_low", "ci_high", "p_value"):
        assert key in res
    assert "fixed_effects" in res
    assert "random_effects" in res
    assert "ic" in res
    assert "model" in res
    # 方差分量键
    for key in ("intercept_var", "slope_var", "cov", "residual_var"):
        assert key in res["random_effects"]
    # ic
    for key in ("aic", "bic", "loglik"):
        assert key in res["ic"]
    # fixed_effects 含交互项
    terms = res["fixed_effects"]["term"].tolist()
    assert "time:group" in terms
    assert res["fixed_effects"]["coefficient"].dtype.kind == "f"


def test_lmm_no_group_effect_is_time():
    res = linear_mixed_model(make_longitudinal_cohort(), group=None)
    # 无分组时 effect = time 系数（约等于两组合并均值斜率，接近 (1.13+0.09)/2 附近）
    assert abs(res["effect"]) < 2.0
    terms = res["fixed_effects"]["term"].tolist()
    assert "time" in terms and "time:group" not in terms


def test_lmm_binary_group_validation():
    data = make_longitudinal_cohort()
    data.loc[data.index[0], "group"] = 2.0
    with pytest.raises(ValueError):
        linear_mixed_model(data, group="group")


# ============================================================================
# R4 GEE
# ============================================================================


def test_gee_reference_case():
    data = make_longitudinal_cohort()
    res = gee(data, group="group", corr_struct="exchangeable")
    assert 0.94 <= res["effect"] <= 1.14
    assert res["p_value"] < 0.001
    assert res["corr_struct"] == "exchangeable"
    assert "params" in res and "model" in res


def test_gee_cross_validates_with_lmm():
    data = make_longitudinal_cohort()
    lmm = linear_mixed_model(data, group="group")
    g = gee(data, group="group", corr_struct="exchangeable")
    assert abs(lmm["effect"] - g["effect"]) < 0.2
    # 方向一致
    assert (lmm["effect"] > 0) == (g["effect"] > 0)


def test_gee_corr_struct_variants():
    data = make_longitudinal_cohort()
    for cs in ("exchangeable", "independence", "ar1"):
        res = gee(data, group="group", corr_struct=cs)
        assert res["corr_struct"] == cs
        assert 0.94 <= res["effect"] <= 1.14


def test_gee_invalid_corr_struct():
    with pytest.raises(ValueError):
        gee(make_longitudinal_cohort(), group="group", corr_struct="bad")


# ============================================================================
# R8 非线性混合效应
# ============================================================================


def test_nonlinear_poly_degree_2():
    data = _make_quadratic_cohort()
    res = nonlinear_mixed_model(data, poly_degree=2)
    # time² 项系数显著且方向为正（≈1）
    assert res["effect"] > 0.0
    assert res["effect"] == pytest.approx(1.0, abs=0.2)
    assert res["p_value"] < 0.05
    terms = res["fixed_effects"]["term"].tolist()
    assert "time^2" in terms


def test_nonlinear_spline_mse():
    data = _make_quadratic_cohort()
    knots = [0.5, 1.5, 2.5, 3.5]
    res = nonlinear_mixed_model(data, spline_knots=knots)
    params = np.asarray(res["model"].fe_params, dtype=float)
    times = np.arange(5, dtype=float)
    basis = _ns_basis(times, knots)
    pred = basis @ params
    mse = float(np.mean((pred - times ** 2) ** 2))
    assert mse < 0.05
    assert res["effect"] == res["fixed_effects"]["coefficient"].iloc[-1]


def test_nonlinear_requires_exactly_one():
    data = _make_quadratic_cohort()
    with pytest.raises(ValueError):
        nonlinear_mixed_model(data)  # 两者都未指定
    with pytest.raises(ValueError):
        nonlinear_mixed_model(data, poly_degree=2, spline_knots=[1.0, 2.0])
