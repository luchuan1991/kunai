"""T02：mr.py 单元测试（R-14~R-18）。"""

from __future__ import annotations

import numpy as np
import pytest

from medcausal.mr import (
    mr_cochran_q,
    mr_egger,
    mr_fstat,
    mr_ivw,
    mr_leave_one_out,
    mr_presso,
    mr_steiger,
    mr_weighted_median,
)
from _simdata import make_dgp4


def test_mr_ivw_tuple_unpack_and_keys():
    d = make_dgp4(n_outlier=0)
    beta, se = mr_ivw(d["beta_gy"], d["se_gy"], d["beta_gx"], d["se_gx"])
    assert isinstance(beta, float) and isinstance(se, float)
    assert beta == pytest.approx(d["true_causal"], abs=1e-6)
    res = mr_ivw(d["beta_gy"], d["se_gy"], d["beta_gx"], d["se_gx"])
    for key in ["beta", "se", "ci_low", "ci_high", "p_value"]:
        assert key in res


def test_mr_egger_tuple_unpack_and_intercept():
    d = make_dgp4(n_outlier=0)
    slope, intercept = mr_egger(d["beta_gy"], d["se_gy"], d["beta_gx"], d["se_gx"])
    assert slope == pytest.approx(d["true_causal"], abs=0.1)
    assert abs(intercept) < 0.5
    res = mr_egger(d["beta_gy"], d["se_gy"], d["beta_gx"], d["se_gx"])
    for key in ["beta", "beta_se", "intercept", "intercept_se", "intercept_p"]:
        assert key in res


def test_mr_weighted_median_robust():
    # 10 个 IV，2 个多效性离群（80% 有效），加权中位数应接近真值
    d = make_dgp4(n_outlier=2, pleiotropy=0.5)
    res = mr_weighted_median(d["beta_gy"], d["se_gy"], d["beta_gx"], d["se_gx"],
                             n_bootstrap=500, random_state=42)
    assert abs(res["beta"] - d["true_causal"]) / d["true_causal"] < 0.10


def test_mr_cochran_q_no_pleiotropy():
    d = make_dgp4(n_outlier=0)
    res = mr_cochran_q(d["beta_gy"], d["se_gy"], d["beta_gx"], d["se_gx"])
    assert res["p_value"] >= 0.05
    assert set(res.keys()) == {"Q", "df", "p_value", "I2"}


def test_mr_cochran_q_pleiotropy():
    d = make_dgp4(n_outlier=2, pleiotropy=0.5)
    res = mr_cochran_q(d["beta_gy"], d["se_gy"], d["beta_gx"], d["se_gx"])
    assert res["p_value"] < 0.05


def test_mr_presso_detects_outliers():
    d = make_dgp4(n_outlier=2, pleiotropy=0.5)
    res = mr_presso(d["beta_gy"], d["se_gy"], d["beta_gx"], d["se_gx"],
                    n_dist=500, random_state=42)
    for key in ["global_test_p", "rss_obs", "n_outliers", "outlier_idx",
                "beta_corrected", "se_corrected"]:
        assert key in res
    ivw_beta = mr_ivw(d["beta_gy"], d["se_gy"], d["beta_gx"], d["se_gx"])["beta"]
    assert res["n_outliers"] >= 1
    assert abs(res["beta_corrected"] - d["true_causal"]) < abs(ivw_beta - d["true_causal"])


def test_mr_beta_gx_zero_raises():
    bg = np.array([0.3, 0.4, 0.5])
    sg = np.array([0.05, 0.05, 0.05])
    bx = np.array([0.2, 0.0, 0.4])  # 含 0，会导致 Wald 比值除零
    sx = np.array([0.03, 0.03, 0.03])
    with pytest.raises(ValueError, match="beta_gx"):
        mr_ivw(bg, sg, bx, sx)
    with pytest.raises(ValueError, match="beta_gx"):
        mr_egger(bg, sg, bx, sx)


def test_mr_leave_one_out():
    d = make_dgp4(n_outlier=0)
    res = mr_leave_one_out(d["beta_gy"], d["se_gy"], d["beta_gx"], d["se_gx"])
    k = len(d["beta_gy"])
    assert res["beta"].shape == (k,)
    assert res["se"].shape == (k,)
    assert res["ci_low"].shape == (k,)
    assert res["ci_high"].shape == (k,)


def test_mr_steiger_direction():
    d = make_dgp4(n_outlier=0)
    n = 5000
    res = mr_steiger(d["beta_gx"], d["se_gx"], d["beta_gy"], d["se_gy"], n=n)
    assert res["r2_exposure"] > res["r2_outcome"]
    assert res["direction_correct"] is True
    assert 0.0 <= res["steiger_p"] <= 1.0


def test_mr_steiger_no_n():
    d = make_dgp4(n_outlier=0)
    res = mr_steiger(d["beta_gx"], d["se_gx"], d["beta_gy"], d["se_gy"], n=None)
    assert np.isnan(res["r2_exposure"]) and np.isnan(res["r2_outcome"])
    assert isinstance(res["direction_correct"], bool)


def test_mr_fstat():
    d = make_dgp4(n_outlier=0)
    res = mr_fstat(d["beta_gx"], d["se_gx"], n=5000)
    assert res["f_stat"].shape == (len(d["beta_gx"]),)
    assert res["mean_f"] > 10
    assert res["strong_instruments"] is True
