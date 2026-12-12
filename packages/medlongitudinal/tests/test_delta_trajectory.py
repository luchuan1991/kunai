"""R1（delta）/ R2（trajectory）单测。"""

from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
import pytest

from medlongitudinal.delta import delta, pairwise_delta
from medlongitudinal.trajectory import extract_trajectory_features

from _simdata import (
    make_delta_data,
    make_trajectory_linear,
    make_trajectory_quad,
)


# ============================================================================
# R1 delta
# ============================================================================


def test_delta_absolute():
    out = delta(make_delta_data(), kind="absolute")
    assert out["delta"].tolist() == pytest.approx([6.0, -4.0])
    assert list(out.columns) == ["subject_id", "x_base", "x_end", "delta"]


def test_delta_relative():
    out = delta(make_delta_data(), kind="relative")
    assert out["delta_pct"].tolist() == pytest.approx([0.6, -0.4])
    assert "delta" not in out.columns


def test_delta_both():
    out = delta(make_delta_data(), kind="both")
    assert out["delta"].tolist() == pytest.approx([6.0, -4.0])
    assert out["delta_pct"].tolist() == pytest.approx([0.6, -0.4])


def test_delta_specified_baseline():
    # baseline=6 → 用 t=6 的值作为 x_base
    out = delta(make_delta_data(), kind="absolute", baseline=6)
    assert out["x_base"].tolist() == pytest.approx([12.0, 8.0])
    assert out["delta"].tolist() == pytest.approx([4.0, -2.0])


def test_delta_zero_denominator_nan_and_warn():
    data = pd.DataFrame(
        {
            "subject_id": ["A", "A"],
            "time": [0.0, 1.0],
            "value": [0.0, 5.0],
        }
    )
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        out = delta(data, kind="relative")
        assert len(w) >= 1
    assert np.isnan(out["delta_pct"].iloc[0])


def test_pairwise_delta_combinations():
    out = pairwise_delta(make_delta_data())
    # 每患者 C(3,2)=3 行
    assert len(out) == 6
    p1 = out[out["subject_id"] == "P1"].sort_values(["time_a", "time_b"])
    assert p1["delta"].tolist() == pytest.approx([2.0, 6.0, 4.0])
    # 符号正确：后时点 − 前时点
    assert (p1["time_b"] > p1["time_a"]).all()
    p2 = out[out["subject_id"] == "P2"].sort_values(["time_a", "time_b"])
    assert p2["delta"].tolist() == pytest.approx([-2.0, -4.0, -2.0])


# ============================================================================
# R2 trajectory
# ============================================================================


def test_trajectory_linear_known_truths():
    out = extract_trajectory_features(make_trajectory_linear())
    row = out.iloc[0]
    assert row["slope"] == pytest.approx(1.0)
    assert row["velocity"] == pytest.approx(1.0)
    assert row["acceleration"] == pytest.approx(0.0, abs=1e-9)
    assert row["fluctuation"] == pytest.approx(0.0, abs=1e-9)
    # 梯形积分真值 = 4.0（∫₀²(x+1)dx；ARCH/PRD 写 3.0 系笔误）
    assert row["auc"] == pytest.approx(4.0)


def test_trajectory_quad_acceleration():
    out = extract_trajectory_features(make_trajectory_quad())
    row = out.iloc[0]
    assert row["acceleration"] > 0.0


def test_trajectory_slope_differs_from_velocity():
    # 非等距时点使 slope(回归) 与 velocity(首末差) 区分开
    data = pd.DataFrame(
        {
            "subject_id": ["S0"] * 3,
            "time": [0.0, 1.0, 3.0],
            "value": [0.0, 1.0, 4.0],
        }
    )
    out = extract_trajectory_features(data)
    assert out["velocity"].iloc[0] == pytest.approx(4.0 / 3.0)
    assert out["slope"].iloc[0] != pytest.approx(out["velocity"].iloc[0], abs=1e-6)


def test_trajectory_auc_nonuniform_matches_trapezoid():
    data = pd.DataFrame(
        {
            "subject_id": ["S0"] * 3,
            "time": [0.0, 1.0, 3.0],
            "value": [0.0, 1.0, 4.0],
        }
    )
    out = extract_trajectory_features(data)
    assert out["auc"].iloc[0] == pytest.approx(np.trapezoid([0.0, 1.0, 4.0], [0.0, 1.0, 3.0]))


def test_trajectory_noisy_cv_and_fluctuation():
    from _simdata import make_trajectory_noisy

    data = make_trajectory_noisy(n_patients=5)
    out = extract_trajectory_features(data)
    assert (out["fluctuation"] > 0).all()
    assert (out["cv"] > 0).all()


def test_trajectory_insufficient_points_nan_and_warn():
    data = pd.DataFrame(
        {
            "subject_id": ["A", "B", "B"],
            "time": [0.0, 0.0, 1.0],
            "value": [5.0, 1.0, 2.0],
        }
    )
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        out = extract_trajectory_features(data)
        assert len(w) >= 1
    # 患者 A 只有 1 个时点 → 特征 NaN
    row_a = out[out["subject_id"] == "A"].iloc[0]
    for col in ("slope", "velocity", "acceleration", "fluctuation", "auc", "change_point", "cv"):
        assert np.isnan(row_a[col])


def test_trajectory_features_selection():
    out = extract_trajectory_features(make_trajectory_linear(), features=["slope", "auc"])
    assert list(out.columns) == ["subject_id", "slope", "auc"]
    with pytest.raises(ValueError):
        extract_trajectory_features(make_trajectory_linear(), features=["bad_col"])


def test_trajectory_single_point_no_crash():
    """BUG#1 退化输入：单患者单时点 / 两患者各 1 时点 → NaN（不崩溃）。"""
    single = pd.DataFrame({"subject_id": ["A"], "time": [0.0], "value": [5.0]})
    two = pd.DataFrame({"subject_id": ["A", "B"], "time": [0.0, 0.0], "value": [5.0, 7.0]})
    for data in (single, two):
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            out = extract_trajectory_features(data)
            assert len(w) >= 1
        for col in ("slope", "velocity", "acceleration", "fluctuation", "auc", "change_point"):
            assert np.isnan(out[col]).all(), f"{col} 应为 NaN"


def test_trajectory_change_point_single_patient():
    """退化不破坏正常 3 时点转折点计算（到达时点 t_{j+1}）。"""
    data = pd.DataFrame(
        {"subject_id": ["A"] * 3, "time": [0.0, 1.0, 2.0], "value": [1.0, 3.0, 2.0]}
    )
    out = extract_trajectory_features(data)
    assert out["change_point"].iloc[0] == pytest.approx(1.0)
