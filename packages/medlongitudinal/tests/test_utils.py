"""_utils.py 各函数单测 + 轨迹向量化数值正确性 + 2000 患者性能断言。"""

from __future__ import annotations

import math
import sys
import time
import warnings

import numpy as np
import pytest

from medlongitudinal._utils import (
    _UnpackableDict,
    _as_codes,
    _as_float_array,
    _auc_roc,
    _check_binary,
    _check_lengths_equal,
    _ci_bounds,
    _confusion,
    _group_auc,
    _group_change_point,
    _group_cv,
    _group_ols_linear,
    _group_quadratic,
    _group_residual_std,
    _group_stats,
    _group_velocity,
    _lazy,
    _ns_basis,
    _poly_basis,
    _result,
    _safe_divide,
    _trapz,
    _z_to_p,
    long_to_wide,
    validate_long,
    wide_to_long,
)

from _simdata import (
    make_delta_data,
    make_trajectory_linear,
    make_trajectory_quad,
)


# ============================================================================
# 校验函数
# ============================================================================


def test_as_float_array_basic():
    arr = _as_float_array([1, 2, 3])
    assert arr.dtype == float
    assert arr.shape == (3,)
    with pytest.raises(ValueError):
        _as_float_array([], name="x")
    with pytest.raises(ValueError):
        _as_float_array([1, np.nan, 3], name="x")
    with pytest.raises(ValueError):
        _as_float_array(["a", "b"], name="x")


def test_check_lengths_equal():
    with pytest.raises(ValueError):
        _check_lengths_equal({"a": [1, 2], "b": [1, 2, 3]})
    _check_lengths_equal({"a": [1, 2, 3], "b": [4, 5, 6]})


def test_check_binary():
    assert np.allclose(_check_binary([0, 1, 0, 1]), [0, 1, 0, 1])
    with pytest.raises(ValueError):
        _check_binary([0, 2, 1])


def test_as_codes_first_appearance_order():
    x = np.array(["b", "a", "b", "c", "a"])
    codes, sizes, offsets = _as_codes(x)
    # 首次出现序：b=0, a=1, c=2
    assert codes.tolist() == [0, 1, 0, 2, 1]
    assert sizes.tolist() == [2, 2, 1]
    assert offsets.tolist() == [0, 2, 4, 5]


# ============================================================================
# 长/宽格式
# ============================================================================


def test_validate_long_sorts_and_dedups():
    data = make_delta_data()
    df = validate_long(data)
    assert df["subject_id"].iloc[0] == "P1"
    assert df["time"].iloc[0] == 0.0


def test_validate_long_drops_nan_and_warns():
    pd = __import__("pandas")
    data = pd.DataFrame(
        {
            "subject_id": ["A", "A", "B"],
            "time": [0.0, 1.0, 0.0],
            "value": [1.0, np.nan, 3.0],
        }
    )
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        df = validate_long(data)
        assert len(w) >= 1
    assert len(df) == 2


def test_validate_long_dedups_mean():
    pd = __import__("pandas")
    data = pd.DataFrame(
        {
            "subject_id": ["A", "A"],
            "time": [0.0, 0.0],
            "value": [2.0, 4.0],
        }
    )
    with warnings.catch_warnings(record=True):
        warnings.simplefilter("always")
        df = validate_long(data)
    assert len(df) == 1
    assert df["value"].iloc[0] == 3.0


def test_long_wide_roundtrip():
    data = make_delta_data()
    wide = long_to_wide(data)
    assert wide.index.tolist() == ["P1", "P2"]
    assert set(wide.columns) == {"t_0.0", "t_6.0", "t_12.0"}
    long_df = wide_to_long(wide)
    assert set(long_df.columns) >= {"subject_id", "time", "value"}
    assert long_df["value"].dtype.kind == "f"
    assert sorted(long_df["time"].unique()) == [0.0, 6.0, 12.0]


def test_long_wide_roundtrip_multifeature():
    pd = __import__("pandas")
    data = pd.DataFrame(
        {
            "subject_id": ["A", "A", "A", "A", "B", "B", "B", "B"],
            "time": [0, 1, 0, 1, 0, 1, 0, 1],
            "feature": ["f1", "f1", "f2", "f2", "f1", "f1", "f2", "f2"],
            "value": [1, 2, 10, 20, 3, 4, 30, 40],
        }
    )
    wide = long_to_wide(data, feature="feature")
    assert isinstance(wide.columns, pd.MultiIndex)
    long_df = wide_to_long(wide, feature="feature")
    assert set(long_df.columns) == {"subject_id", "feature", "time", "value"}
    assert len(long_df) == 8


# ============================================================================
# 数值稳定性与显著性
# ============================================================================


def test_safe_divide():
    out = _safe_divide(np.array([1.0, 1.0]), np.array([2.0, 0.0]))
    assert out[0] == pytest.approx(0.5)
    assert out[1] == 0.0
    out_nan = _safe_divide(np.array([1.0]), np.array([0.0]), fill=np.nan)
    assert np.isnan(out_nan[0])


def test_z_to_p_known_values():
    assert _z_to_p(0.0) == pytest.approx(1.0)
    assert _z_to_p(1.959963984540054) == pytest.approx(0.05, abs=1e-6)
    # 下界防下溢
    assert _z_to_p(100.0) == 1e-300


def test_ci_bounds_z_value():
    lo, hi = _ci_bounds(0.0, 1.0, alpha=0.05)
    assert lo == pytest.approx(-1.959963984540054)
    assert hi == pytest.approx(1.959963984540054)


def test_auc_roc_perfect_and_reverse():
    y_true = np.array([0, 0, 1, 1])
    y_score = np.array([1.0, 2.0, 3.0, 4.0])
    assert _auc_roc(y_true, y_score) == pytest.approx(1.0)
    assert _auc_roc(y_true, -y_score) == pytest.approx(0.0)
    # ties → 0.5
    assert _auc_roc([0, 1], [0.5, 0.5]) == pytest.approx(0.5)
    # 空类 → 0.5
    assert _auc_roc([0, 0], [1.0, 2.0]) == pytest.approx(0.5)


def test_confusion():
    out = _confusion([0, 1, 1, 0], [0, 1, 0, 0])
    assert out["accuracy"] == pytest.approx(0.75)
    assert out["sensitivity"] == pytest.approx(0.5)
    assert out["specificity"] == pytest.approx(1.0)


def test_trapz_matches_manual():
    x = [0, 1, 3]
    y = [0, 1, 4]
    manual = 0.5 * 1 * (0 + 1) + 0.5 * 2 * (1 + 4)
    assert _trapz(y, x) == pytest.approx(manual, abs=1e-12)


# ============================================================================
# 轨迹向量化核心
# ============================================================================


def test_group_ols_linear():
    t = np.array([0.0, 1.0, 2.0])
    y = np.array([1.0, 2.0, 3.0])
    sid = np.array([0, 0, 0])
    sizes = np.array([3])
    slope, intercept = _group_ols_linear(t, y, sid, sizes)
    assert slope[0] == pytest.approx(1.0)
    assert intercept[0] == pytest.approx(1.0)


def test_group_velocity():
    t = np.array([0.0, 1.0, 2.0])
    y = np.array([1.0, 2.0, 3.0])
    sizes = np.array([3])
    offsets = np.array([0, 3])
    v = _group_velocity(t, y, sizes, offsets)
    assert v[0] == pytest.approx(1.0)


def test_group_quadratic_acceleration():
    t = np.array([0.0, 1.0, 2.0])
    y = np.array([0.0, 1.0, 4.0])
    sid = np.array([0, 0, 0])
    sizes = np.array([3])
    b0, b1, b2 = _group_quadratic(t, y, sid, sizes)
    assert b2[0] == pytest.approx(1.0)  # acceleration = b2 > 0


def test_group_residual_std():
    t = np.array([0.0, 1.0, 2.0])
    y = np.array([1.0, 2.0, 3.0])
    sid = np.array([0, 0, 0])
    sizes = np.array([3])
    slope, intercept = _group_ols_linear(t, y, sid, sizes)
    fluct = _group_residual_std(t, y, sid, sizes, slope, intercept)
    assert fluct[0] == pytest.approx(0.0, abs=1e-12)


def test_group_cv():
    y = np.array([1.0, 3.0])
    sid = np.array([0, 0])
    sizes = np.array([2])
    cv = _group_cv(y, sid, sizes)
    # std(ddof=0)=1, mean=2 → cv=0.5
    assert cv[0] == pytest.approx(0.5)


def test_group_auc_nonuniform():
    t = np.array([0.0, 1.0, 3.0])
    y = np.array([0.0, 1.0, 4.0])
    sid = np.array([0, 0, 0])
    sizes = np.array([3])
    auc = _group_auc(t, y, sid, sizes)
    assert auc[0] == pytest.approx(_trapz(y, t), abs=1e-9)


def test_group_change_point_arrival_time():
    # X=[1,3,2] → 差分 |dy|=[2,1]，峰值到达时点 t_{j+1}=t[1]=1
    t = np.array([0.0, 1.0, 2.0])
    y = np.array([1.0, 3.0, 2.0])
    sid = np.array([0, 0, 0])
    sizes = np.array([3])
    offsets = np.array([0, 3])
    cp = _group_change_point(t, y, sid, sizes, offsets)
    assert cp[0] == pytest.approx(1.0)
    # 全零差分 → NaN
    y_flat = np.array([1.0, 1.0, 1.0])
    cp2 = _group_change_point(t, y_flat, sid, sizes, offsets)
    assert np.isnan(cp2[0])


def test_group_stats_known_truths():
    data = make_trajectory_linear()
    df = validate_long(data)
    sid, sizes, offsets = _as_codes(df["subject_id"].to_numpy())
    stats = _group_stats(df["time"].to_numpy(), df["value"].to_numpy(), sid, sizes, offsets)
    assert stats["slope"][0] == pytest.approx(1.0)
    assert stats["velocity"][0] == pytest.approx(1.0)
    assert stats["acceleration"][0] == pytest.approx(0.0, abs=1e-9)
    assert stats["fluctuation"][0] == pytest.approx(0.0, abs=1e-9)
    # 梯形积分真值：∫₀²(x+1)dx = 4.0（ARCH/PRD 写 3.0 系笔误，公式 §3.6 得 4.0）
    assert stats["auc"][0] == pytest.approx(_trapz([1.0, 2.0, 3.0], [0.0, 1.0, 2.0]))

    data_q = make_trajectory_quad()
    df_q = validate_long(data_q)
    sid_q, sizes_q, offsets_q = _as_codes(df_q["subject_id"].to_numpy())
    stats_q = _group_stats(
        df_q["time"].to_numpy(), df_q["value"].to_numpy(), sid_q, sizes_q, offsets_q
    )
    assert stats_q["acceleration"][0] > 0.0
    assert stats_q["auc"][0] == pytest.approx(3.0)


def test_group_stats_performance_2000_patients():
    """2000 患者 × 5 时点 < 2s（time.perf_counter 断言）。"""
    n_patients = 2000
    n_times = 5
    sid = np.repeat(np.arange(n_patients), n_times)
    rng = np.random.default_rng(0)
    t = np.tile(np.arange(n_times, dtype=float), n_patients)
    y = rng.normal(0.0, 1.0, size=n_patients * n_times)
    sizes = np.bincount(sid, minlength=n_patients)
    offsets = np.concatenate(([0], np.cumsum(sizes)))
    start = time.perf_counter()
    stats = _group_stats(t, y, sid, sizes, offsets)
    elapsed = time.perf_counter() - start
    assert elapsed < 2.0
    assert stats["slope"].shape == (n_patients,)


# ============================================================================
# 样条/多项式基
# ============================================================================


def test_ns_basis_shape_and_first_columns():
    x = np.linspace(-2, 5, 21)
    knots = np.array([1.0, 2.0, 3.0])
    b = _ns_basis(x, knots)
    assert b.shape == (21, 3)
    assert np.allclose(b[:, 0], 1.0)
    assert np.allclose(b[:, 1], x)


def test_ns_basis_linear_outside_boundary():
    """自然样条在 [knots[0], knots[-1]] 外应线性外推（二阶差分为 0）。"""
    knots = np.array([1.0, 2.0, 3.0])
    x_out = np.array([3.0, 4.0, 5.0])
    b = _ns_basis(x_out, knots)
    for j in range(b.shape[1]):
        second_diff = b[2, j] - 2.0 * b[1, j] + b[0, j]
        assert abs(second_diff) < 1e-9


def test_poly_basis():
    x = np.array([1.0, 2.0, 3.0])
    b = _poly_basis(x, 2)
    assert b.shape == (3, 3)
    assert np.allclose(b[:, 0], 1.0)
    assert np.allclose(b[:, 2], x ** 2)


# ============================================================================
# 懒加载 / 结果组装 / 兼容
# ============================================================================


def test_lazy_missing_dependency_friendly_error():
    with pytest.raises(ImportError) as exc:
        _lazy("medlongitudinal_nonexistent_mod_xyz", "fakepkg", extra="fakepkg")
    assert "缺少 fakepkg 依赖" in str(exc.value)
    assert "pip install" in str(exc.value)


def test_result_floats_are_python_float():
    out = _result(1, 2, 3, 4, 5, extra_key="x")
    for key in ("effect", "se", "ci_low", "ci_high", "p_value"):
        assert isinstance(out[key], float)
    assert out["extra_key"] == "x"


def test_unpackable_dict_iter_semantics():
    d = _UnpackableDict({"a": 1, "b": 2}, unpack_order=["b", "a"])
    assert list(d) == [2, 1]
    b_val, a_val = d
    assert b_val == 2 and a_val == 1
    assert len(d) == 2
    assert d["a"] == 1


# ============================================================================
# 顶层零重依赖（子进程隔离，避免同文件其他测试已 import pandas 的干扰）
# ============================================================================


def test_utils_module_no_heavy_imports():
    """import medlongitudinal._utils 不触发 pandas/statsmodels/lifelines/torch/matplotlib。"""
    import subprocess

    code = (
        "import sys; import medlongitudinal._utils; "
        "print('OK' if all(m not in sys.modules for m in "
        "['pandas','statsmodels','lifelines','torch','matplotlib']) else 'FAIL')"
    )
    out = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert "OK" in out.stdout
