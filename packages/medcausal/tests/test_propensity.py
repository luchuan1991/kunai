"""T02：propensity.py 单元测试（R-06~R-11）。"""

from __future__ import annotations

import numpy as np
import pytest

from medcausal.propensity import (
    check_overlap,
    ipw_estimate,
    ipw_weights,
    propensity_score,
    psm_match,
    smd,
)
from _simdata import make_dgp2


def test_propensity_score_shape_and_range(dgp2):
    ps = propensity_score(dgp2["X"], dgp2["treatment"])
    assert ps.shape == (len(dgp2["treatment"]),)
    assert np.all((ps > 0) & (ps < 1))


def test_propensity_score_custom_model(dgp2):
    from sklearn.ensemble import RandomForestClassifier

    ps = propensity_score(dgp2["X"], dgp2["treatment"],
                          model=RandomForestClassifier(n_estimators=50,
                                                       random_state=42),
                          random_state=42)
    assert ps.shape == (len(dgp2["treatment"]),)
    assert np.all((ps >= 0) & (ps <= 1))


def test_propensity_score_single_class_raises():
    rng = np.random.default_rng(0)
    X = rng.normal(0, 1, (100, 2))
    with pytest.raises(ValueError, match="单一取值"):
        propensity_score(X, np.ones(100))
    with pytest.raises(ValueError, match="单一取值"):
        propensity_score(X, np.zeros(100))


def test_ipw_weights_keys(dgp2):
    ps = propensity_score(dgp2["X"], dgp2["treatment"])
    res = ipw_weights(dgp2["treatment"], ps, stabilized=False)
    assert set(res.keys()) == {"weights", "unstabilized", "ess", "n_trimmed", "trimmed_mask"}
    assert res["ess"] == pytest.approx(
        np.sum(res["weights"]) ** 2 / np.sum(res["weights"] ** 2))


def test_ipw_weights_stabilized_and_trim(dgp2):
    ps = propensity_score(dgp2["X"], dgp2["treatment"])
    untrimmed = ipw_weights(dgp2["treatment"], ps, stabilized=True, trim_quantile=None)
    assert np.mean(untrimmed["weights"]) == pytest.approx(1.0, abs=0.1)
    trimmed = ipw_weights(dgp2["treatment"], ps, stabilized=True, trim_quantile=0.95)
    q95 = np.quantile(untrimmed["weights"], 0.95)
    assert trimmed["weights"].max() <= q95 + 1e-9
    assert trimmed["n_trimmed"] > 0


def test_ipw_weights_att_treated_one(dgp2):
    ps = propensity_score(dgp2["X"], dgp2["treatment"])
    res = ipw_weights(dgp2["treatment"], ps, target="ATT")
    assert np.allclose(res["weights"][dgp2["treatment"] == 1], 1.0)


def test_ipw_estimate_returns_dict(dgp2):
    ps = propensity_score(dgp2["X"], dgp2["treatment"])
    res = ipw_estimate(dgp2["y"], dgp2["treatment"], ps)
    assert isinstance(res, dict)
    for key in ["effect", "se", "ci_low", "ci_high", "z", "p_value", "ess", "n_trimmed"]:
        assert key in res


def test_ipw_estimate_clip_deprecation(dgp2):
    ps = propensity_score(dgp2["X"], dgp2["treatment"])
    with pytest.warns(FutureWarning):
        res = ipw_estimate(dgp2["y"], dgp2["treatment"], ps, clip=0.05)
    assert "effect" in res


def test_ipw_estimate_bias_with_estimated_ps():
    """估计 PS 下效应无偏（符号偏差 <10%）。"""
    n_reps = 150
    n = 1000
    effects = []
    for seed in range(n_reps):
        d = make_dgp2(n=n, seed=seed)
        ps = propensity_score(d["X"], d["treatment"])
        res = ipw_estimate(d["y"], d["treatment"], ps)
        effects.append(res["effect"])
    mean_effect = float(np.mean(effects))
    assert abs(mean_effect - 1.0) / 1.0 < 0.10


def test_ipw_estimate_coverage_with_known_ps():
    """已知 PS 下 Hájek 稳健 SE 的 95%CI 覆盖率 90%~98%。"""
    n_reps = 150
    n = 1000
    coverage = 0
    for seed in range(n_reps):
        d = make_dgp2(n=n, seed=seed)
        ps = np.clip(d["ps_true"], 1e-3, 1 - 1e-3)
        res = ipw_estimate(d["y"], d["treatment"], ps)
        if res["ci_low"] <= d["ate"] <= res["ci_high"]:
            coverage += 1
    cov_rate = coverage / n_reps
    assert 0.90 <= cov_rate <= 0.98, f"覆盖率 {cov_rate} 超出 [0.90, 0.98]"


def test_smd_unweighted_matches_legacy():
    rng = np.random.default_rng(0)
    X = rng.normal(0, 1, (500, 3))
    t = (rng.random(500) < 0.5).astype(float)
    got = smd(X, t)
    legacy = []
    for j in range(X.shape[1]):
        x1 = X[t == 1, j]
        x0 = X[t == 0, j]
        s = (np.mean(x1) - np.mean(x0)) / np.sqrt((np.var(x1) + np.var(x0)) / 2 + 1e-8)
        legacy.append(abs(s))
    assert np.allclose(got, legacy)


def test_smd_weighted_reduces(dgp2):
    ps = propensity_score(dgp2["X"], dgp2["treatment"])
    w = ipw_weights(dgp2["treatment"], ps)["weights"]
    smd_un = smd(dgp2["X"], dgp2["treatment"])
    smd_w = smd(dgp2["X"], dgp2["treatment"], weights=w)
    assert smd_w[0] < smd_un[0] and smd_w[1] < smd_un[1]


def test_psm_match_keys_and_balance(dgp2):
    ps = propensity_score(dgp2["X"], dgp2["treatment"])
    res = psm_match(dgp2["X"], dgp2["treatment"], ps=ps, caliper=0.2, ratio=1)
    for key in ["matched_treated_idx", "matched_control_idx", "n_matched", "caliper", "balance"]:
        assert key in res
    assert res["n_matched"] > 0
    assert res["balance"]["smd_after"][0] < 0.1


def test_psm_match_no_caliper_warns():
    X = np.array([[0.0], [10.0], [0.1], [9.9]])
    t = np.array([1, 1, 0, 0], dtype=float)
    ps = np.array([0.5, 0.5, 0.1, 0.9])
    with pytest.warns(UserWarning):
        res = psm_match(X, t, ps=ps, caliper=0.001)
    assert res["n_matched"] == 0


def test_check_overlap_keys(dgp2):
    ps = propensity_score(dgp2["X"], dgp2["treatment"])
    res = check_overlap(ps, dgp2["treatment"], bins=10, min_count=10)
    for key in ["overlap", "positivity_violation", "bin_counts", "min_bin_count"]:
        assert key in res
    assert isinstance(res["overlap"], bool)
    assert len(res["bin_counts"]) == 10
