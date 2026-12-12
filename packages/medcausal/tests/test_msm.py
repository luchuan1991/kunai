"""T03：msm.py 单元测试（R-01~R-05）。"""

from __future__ import annotations

import numpy as np
import pytest

from medcausal.msm import (
    all_exposure_contrasts,
    check_balance,
    check_positivity,
    compute_iptw_weights,
    ess,
    exposure_contrast,
    exposure_histories,
    msm_iptw,
    weighted_msm,
)
from _simdata import make_dgp5


def test_exposure_histories():
    h = exposure_histories(3)
    assert len(h) == 8
    assert (0, 0, 0) in h and (1, 1, 1) in h
    assert all(len(x) == 3 for x in h)


def test_compute_iptw_weights_shapes(dgp5):
    A = dgp5["treatment_history"]
    L = dgp5["covariates"]
    res = compute_iptw_weights(A, L, baseline_covariates=dgp5["baseline_covariates"],
                               stabilized=True, trim_quantile=0.95)
    assert res["weights"].shape == (len(A),)
    assert res["time_weights"].shape == A.shape
    assert res["ps_history"].shape == A.shape
    assert res["ess"] > 0


def test_compute_iptw_weights_stabilized_mean_and_trim(dgp5):
    A = dgp5["treatment_history"]
    L = dgp5["covariates"]
    unstab = compute_iptw_weights(A, L, baseline_covariates=dgp5["baseline_covariates"],
                                  stabilized=True, trim_quantile=None)
    trim = compute_iptw_weights(A, L, baseline_covariates=dgp5["baseline_covariates"],
                                stabilized=True, trim_quantile=0.95)
    assert np.mean(unstab["weights"]) == pytest.approx(1.0, abs=0.1)
    assert trim["weights"].max() <= np.quantile(unstab["weights"], 0.95) + 1e-9
    assert trim["n_trimmed"] > 0


def test_weighted_msm_cumulative_and_history(dgp5):
    A = dgp5["treatment_history"]
    L = dgp5["covariates"]
    w = compute_iptw_weights(A, L, baseline_covariates=dgp5["baseline_covariates"])["weights"]
    y = dgp5["outcome"]
    cum = weighted_msm(y, A, w, exposure_coding="cumulative")
    hist = weighted_msm(y, A, w, exposure_coding="history")
    assert cum["coefficients"].shape == (1,)
    assert hist["coefficients"].shape == (A.shape[1],)
    assert "intercept" in cum and "cov" in cum


def test_weighted_msm_cumulative_bias(dgp5):
    A = dgp5["treatment_history"]
    L = dgp5["covariates"]
    w = compute_iptw_weights(A, L, baseline_covariates=dgp5["baseline_covariates"])["weights"]
    res = weighted_msm(dgp5["outcome"], A, w, exposure_coding="cumulative")
    slope = float(res["coefficients"][0])
    assert abs(slope - dgp5["cumulative_slope"]) / dgp5["cumulative_slope"] < 0.10


def test_weighted_msm_se_matches_statsmodels():
    import statsmodels.api as sm

    d = make_dgp5(n=2000, seed=1)
    A = d["treatment_history"]
    L = d["covariates"]
    w = compute_iptw_weights(A, L, baseline_covariates=d["baseline_covariates"])["weights"]
    y = d["outcome"]
    Xd = np.column_stack([np.ones(len(y)), A.sum(axis=1)])
    res_sm = sm.WLS(y, Xd, weights=w).fit(cov_type="HC0")
    res_my = weighted_msm(y, A, w, exposure_coding="cumulative")
    assert float(res_my["se"][0]) == pytest.approx(float(res_sm.bse[1]), rel=0.05)


def test_exposure_contrast_default(dgp5):
    A = dgp5["treatment_history"]
    L = dgp5["covariates"]
    w = compute_iptw_weights(A, L, baseline_covariates=dgp5["baseline_covariates"])["weights"]
    msm = weighted_msm(dgp5["outcome"], A, w, exposure_coding="cumulative")
    c = exposure_contrast(msm, A, correction="bonferroni")
    assert c["contrast_effect"] == pytest.approx(dgp5["contrast_always_vs_never"], abs=0.3)
    assert c["ref_history"] == [0.0, 0.0, 0.0]
    assert c["alt_history"] == [1.0, 1.0, 1.0]
    assert "p_adjusted" in c


def test_all_exposure_contrasts(dgp5):
    A = dgp5["treatment_history"]
    L = dgp5["covariates"]
    w = compute_iptw_weights(A, L, baseline_covariates=dgp5["baseline_covariates"])["weights"]
    msm = weighted_msm(dgp5["outcome"], A, w, exposure_coding="history")
    res = all_exposure_contrasts(msm, A, correction="bonferroni")
    assert res["correction"] == "bonferroni"
    assert len(res["contrasts"]) == 28  # C(8, 2)
    assert all("p_adjusted" in c for c in res["contrasts"])


def test_check_positivity(dgp5):
    res = check_positivity(dgp5["treatment_history"], min_prop=0.01)
    assert set(res.keys()) == {"time_prevalence", "min_cell_count", "positivity_ok"}
    assert res["positivity_ok"] is True


def test_check_balance_2d_and_3d(dgp5):
    A = dgp5["treatment_history"]
    L = dgp5["covariates"]
    w = compute_iptw_weights(A, L, baseline_covariates=dgp5["baseline_covariates"])["weights"]
    # 3D 输入
    res3 = check_balance(L, A, weights=w)
    assert res3["smd_weighted"].shape == (A.shape[1], L.shape[2])
    assert isinstance(res3["balanced"], bool)
    # 2D 输入（单时点）
    res2 = check_balance(L[:, 0, :], A[:, 0], weights=w)
    assert res2["smd_weighted"].shape == (1,)


def test_ess_manual():
    w = np.array([1.0, 2.0, 3.0, 4.0])
    assert ess(w) == pytest.approx(np.sum(w) ** 2 / np.sum(w ** 2))


def test_msm_iptw_top_level(dgp5):
    res = msm_iptw(dgp5["outcome"], dgp5["treatment_history"], dgp5["covariates"],
                   baseline_covariates=dgp5["baseline_covariates"],
                   exposure_coding="cumulative")
    for key in ["effect", "se", "ci_low", "ci_high", "p_value", "weights", "ess",
                "n_trimmed", "weight_summary", "balance_table", "positivity",
                "contrast", "report"]:
        assert key in res
    # 全程暴露 vs 全程不暴露效应偏差 <10%
    truth = dgp5["contrast_always_vs_never"]
    rel_bias = abs(res["effect"] - truth) / truth
    assert rel_bias < 0.10
    assert isinstance(res["report"], str)


def test_weighted_msm_binomial_se_matches_statsmodels():
    """二项 MSM 稳健 SE 与 statsmodels GLM(var_weights)+HC0 误差 <5%。"""
    import statsmodels.api as sm

    rng = np.random.default_rng(42)
    n = 4000
    A = rng.binomial(1, 0.5, (n, 3)).astype(float)
    cum = A.sum(axis=1)
    y = (rng.random(n) < 1 / (1 + np.exp(-0.5 * cum))).astype(float)
    w = rng.uniform(0.5, 2.0, n)  # 非平凡权重，验证 var_weights 语义
    Xd = np.column_stack([np.ones(n), cum])

    res_my = weighted_msm(y, A, w, exposure_coding="cumulative", family="binomial")
    res_sm = sm.GLM(y, Xd, family=sm.families.Binomial(),
                    var_weights=w).fit(cov_type="HC0")

    assert float(res_my["coefficients"][0]) == pytest.approx(float(res_sm.params[1]), abs=1e-6)
    assert float(res_my["se"][0]) == pytest.approx(float(res_sm.bse[1]), rel=0.05)
    # CI 非退化且包含点估计
    assert res_my["ci_low"][0] <= res_my["coefficients"][0] <= res_my["ci_high"][0]


def test_msm_iptw_binomial():
    """msm_iptw(family='binomial') 返回有效 effect/se/ci。"""
    rng = np.random.default_rng(7)
    n = 2000
    L0 = rng.normal(0, 1, n)
    A0 = (rng.random(n) < 1 / (1 + np.exp(-(0.5 * L0 - 0.2)))).astype(float)
    L1 = 0.5 * L0 + rng.normal(0, 0.5, n)
    A1 = (rng.random(n) < 1 / (1 + np.exp(-(0.5 * L1 - 0.2 + 0.4 * A0)))).astype(float)
    L2 = 0.5 * L1 + rng.normal(0, 0.5, n)
    A2 = (rng.random(n) < 1 / (1 + np.exp(-(0.5 * L2 - 0.2 + 0.4 * A1)))).astype(float)
    A = np.column_stack([A0, A1, A2])
    L = np.stack([L0, L1, L2], axis=1).reshape(n, 3, 1)
    y = (rng.random(n) < 1 / (1 + np.exp(-(0.4 * (A0 + A1 + A2) + 0.3 * L0)))).astype(float)

    res = msm_iptw(y, A, L, exposure_coding="cumulative", family="binomial")
    for key in ["effect", "se", "ci_low", "ci_high", "p_value"]:
        assert key in res
    assert res["se"] > 0
    assert res["ci_low"] <= res["effect"] <= res["ci_high"]
