"""R5（时变 Cox）/ R6（固定时点预测）/ R7（两阶段联合）/ R11（共享参数联合）单测。"""

from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
import pytest

from medlongitudinal.joint_model import joint_model_shared, two_stage_joint_model
from medlongitudinal.survival import fixed_timepoint_predict, time_varying_cox

from _simdata import (
    make_fixed_tp_data,
    make_joint_data,
    make_tvc_data,
)

LN2 = np.log(2.0)


# ============================================================================
# R5 时变 Cox
# ============================================================================


def test_time_varying_cox_log_hr():
    res = time_varying_cox(make_tvc_data(), covariates=["z"])
    assert LN2 - 0.15 <= res["effect"] <= LN2 + 0.15
    assert 1.8 <= res["hazard_ratio"] <= 2.2
    assert res["effect"] == pytest.approx(np.log(res["hazard_ratio"]), abs=1e-9)


def test_time_varying_cox_returns_keys():
    res = time_varying_cox(make_tvc_data(), covariates=["z"])
    for key in ("effect", "se", "ci_low", "ci_high", "p_value",
                "hazard_ratio", "hr_ci_low", "hr_ci_high", "params", "model"):
        assert key in res
    assert res["params"]["term"].tolist() == ["z"]


# ============================================================================
# R6 固定时点预测
# ============================================================================


def test_fixed_timepoint_logistic_auc():
    res = fixed_timepoint_predict(
        make_fixed_tp_data(), timepoint=6.0, feature_columns=["x1", "x2", "x3"]
    )
    assert res["performance"]["auc"] >= 0.8
    for key in ("auc", "accuracy", "sensitivity", "specificity"):
        assert key in res["performance"]
    assert "coefficients" in res and "model" in res
    assert res["effect"] == res["coefficients"]["coefficient"].iloc[1]  # x1 系数


def test_fixed_timepoint_reproducible():
    a = fixed_timepoint_predict(make_fixed_tp_data(), timepoint=6.0,
                                feature_columns=["x1", "x2", "x3"])
    b = fixed_timepoint_predict(make_fixed_tp_data(), timepoint=6.0,
                                feature_columns=["x1", "x2", "x3"])
    assert a["performance"]["auc"] == b["performance"]["auc"]
    assert a["effect"] == b["effect"]


def test_fixed_timepoint_missing_timepoint_warns():
    data = make_fixed_tp_data()
    # 把部分患者的时点改为 3.0（患者仍在数据中，但缺失 time=6.0 时点）
    subj = data["subject_id"].unique()[:5]
    mask = data["subject_id"].isin(subj)
    data.loc[mask, "time"] = 3.0
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        fixed_timepoint_predict(data, timepoint=6.0, feature_columns=["x1", "x2", "x3"])
        assert len(w) >= 1


# ============================================================================
# R7 两阶段联合模型
# ============================================================================


def test_two_stage_joint_model_direction():
    """斜率越大 → 生存越差 → effect(log HR) > 0、HR > 1。"""
    res = two_stage_joint_model(make_joint_data())
    assert res["effect"] > 0.0
    assert res["hazard_ratio"] > 1.0
    assert res["p_value"] < 0.05
    assert res["effect"] == pytest.approx(np.log(res["hazard_ratio"]), abs=1e-9)


def test_two_stage_joint_model_keys():
    res = two_stage_joint_model(make_joint_data())
    for key in ("effect", "se", "ci_low", "ci_high", "p_value",
                "hazard_ratio", "hr_ci_low", "hr_ci_high",
                "stage1", "stage2", "random_effects", "model"):
        assert key in res
    blup = res["random_effects"]
    assert list(blup.columns) == ["subject_id", "b0", "b1"]
    assert len(blup) == 200


def test_two_stage_joint_model_reproducible():
    a = two_stage_joint_model(make_joint_data())
    b = two_stage_joint_model(make_joint_data())
    assert a["effect"] == b["effect"]
    assert np.allclose(a["random_effects"]["b1"], b["random_effects"]["b1"])


# ============================================================================
# R11 共享参数联合（P2 预留）
# ============================================================================


def test_joint_model_shared_returns_alpha():
    res = joint_model_shared(make_joint_data())
    assert "alpha" in res
    assert isinstance(res["alpha"], float)
    for key in ("effect", "se", "ci_low", "ci_high", "p_value",
                "hazard_ratio", "hr_ci_low", "hr_ci_high",
                "stage1", "stage2", "random_effects", "model"):
        assert key in res
    # 方向应与两阶段一致（斜率越大风险越高）
    assert res["alpha"] > 0.0


# ============================================================================
# BUG#2：joint_model random_intercept 开关失效
# ============================================================================


def test_two_stage_joint_random_slope_only():
    """random_intercept=False, random_slope=True 时 exog_re 应为 1 列、无截距方差。"""
    res = two_stage_joint_model(make_joint_data(), random_intercept=False, random_slope=True)
    var = res["stage1"]["random_effects"]
    # 方差分量：无截距方差，斜率方差 > 0
    assert var["intercept_var"] == 0.0
    assert var["slope_var"] > 0.0
    assert var["cov"] == 0.0
    # 底层 fit 的 cov_re 应为 (1,1)
    fit = res["stage1"]["model"]
    assert np.asarray(fit.cov_re).shape == (1, 1)
    # BLUP：b0 全 0（无截距），b1 承载随机斜率（非全 0）
    blup = res["random_effects"]
    assert np.allclose(blup["b0"], 0.0)
    assert not np.allclose(blup["b1"], 0.0)


def test_two_stage_joint_both_random_off_raises():
    with pytest.raises(ValueError):
        two_stage_joint_model(make_joint_data(), random_intercept=False, random_slope=False)
