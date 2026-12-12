"""T04：aipw.py / did.py / cate.py 单元测试（R-20~R-25）。"""

from __future__ import annotations

import numpy as np
import pytest
from sklearn.dummy import DummyClassifier, DummyRegressor
from sklearn.linear_model import LinearRegression, LogisticRegression

from medcausal.aipw import aipw_estimate
from medcausal.cate import cate_estimate
from medcausal.did import (
    callaway_santanna,
    did_diagnostics,
    sun_abraham,
    twfe_did,
)
from _simdata import make_dgp2, make_dgp6, make_dgp7


# ============================================================================
# AIPW（R-20）
# ============================================================================

def test_aipw_correct_outcome_wrong_ps():
    d = make_dgp2(n=4000, seed=1)
    res = aipw_estimate(d["y"], d["treatment"], d["X"],
                        outcome_model=LinearRegression(),
                        ps_model=DummyClassifier(strategy="prior"),
                        cross_fit=False)
    assert abs(res["effect"] - d["ate"]) / d["ate"] < 0.10


def test_aipw_correct_ps_wrong_outcome():
    d = make_dgp2(n=4000, seed=1)
    res = aipw_estimate(d["y"], d["treatment"], d["X"],
                        outcome_model=DummyRegressor(strategy="mean"),
                        ps_model=LogisticRegression(max_iter=1000),
                        cross_fit=False)
    assert abs(res["effect"] - d["ate"]) / d["ate"] < 0.10


def test_aipw_keys_and_cross_fit():
    d = make_dgp2(n=1000, seed=2)
    res = aipw_estimate(d["y"], d["treatment"], d["X"], cross_fit=True, random_state=42)
    for key in ["effect", "se", "ci_low", "ci_high", "z", "p_value"]:
        assert key in res


def test_aipw_coverage():
    """双模型正确时覆盖率 90%~98%。"""
    n_reps = 100
    coverage = 0
    for seed in range(n_reps):
        d = make_dgp2(n=1000, seed=seed)
        res = aipw_estimate(d["y"], d["treatment"], d["X"],
                            outcome_model=LinearRegression(),
                            ps_model=LogisticRegression(max_iter=1000),
                            cross_fit=True, random_state=42)
        if res["ci_low"] <= d["ate"] <= res["ci_high"]:
            coverage += 1
    cov_rate = coverage / n_reps
    assert 0.90 <= cov_rate <= 0.98, f"覆盖率 {cov_rate} 超出 [0.90, 0.98]"


# ============================================================================
# DiD（R-21~R-24）
# ============================================================================

@pytest.fixture(scope="module")
def did_data():
    return make_dgp6()


def test_twfe_did(did_data):
    d = did_data
    res = twfe_did(d["data"], d["y_col"], d["unit_col"], d["time_col"], d["treat_time_col"])
    for key in ["att", "se", "ci_low", "ci_high", "p_value", "bacon_decomposition"]:
        assert key in res
    assert len(res["bacon_decomposition"]) > 0
    assert "estimate" in res["bacon_decomposition"][0]


def test_callaway_santanna(did_data):
    d = did_data
    res = callaway_santanna(d["data"], d["y_col"], d["unit_col"], d["time_col"],
                            d["treat_time_col"], control_type="notyet")
    assert len(res["group_time_att"]) > 0
    # 真值 overall ATT
    truth_att = np.mean(list(d["truth_att"].values()))
    assert abs(res["overall_att"]["att"] - truth_att) / truth_att < 0.10
    es = res["event_study"]
    assert set(es.keys()) >= {"relative_time", "effect", "se", "simultaneous_cv"}


def test_callaway_event_study_truth(did_data):
    d = did_data
    res = callaway_santanna(d["data"], d["y_col"], d["unit_col"], d["time_col"],
                            d["treat_time_col"], control_type="notyet")
    es = res["event_study"]
    for e in d["event_truth"]:
        j = es["relative_time"].index(e)
        assert abs(es["effect"][j] - d["event_truth"][e]) < 0.25


def test_sun_abraham_close_to_cs(did_data):
    d = did_data
    cs = callaway_santanna(d["data"], d["y_col"], d["unit_col"], d["time_col"],
                           d["treat_time_col"], control_type="notyet")
    sa = sun_abraham(d["data"], d["y_col"], d["unit_col"], d["time_col"], d["treat_time_col"])
    assert abs(sa["att"] - cs["overall_att"]["att"]) / abs(cs["overall_att"]["att"]) < 0.05
    assert "event_study" in sa


def test_did_diagnostics(did_data):
    d = did_data
    res = did_diagnostics(d["data"], d["y_col"], d["unit_col"], d["time_col"], d["treat_time_col"])
    for key in ["parallel_trend_p", "placebo_p", "event_study"]:
        assert key in res
    assert 0.0 <= res["parallel_trend_p"] <= 1.0
    assert 0.0 <= res["placebo_p"] <= 1.0


# ============================================================================
# CATE（R-25）
# ============================================================================

def test_cate_correlation():
    d = make_dgp7(n=2000, seed=42)
    res = cate_estimate(d["y"], d["treatment"], d["X"], method="x_learner", random_state=42)
    corr = np.corrcoef(res["cate"], d["tau"])[0, 1]
    assert corr > 0.7, f"CATE 与真值相关 {corr} 应 > 0.7"
    assert abs(res["ate"] - d["ate"]) / d["ate"] < 0.15


@pytest.mark.parametrize("method", ["s_learner", "t_learner", "x_learner", "honest_forest"])
def test_cate_methods_keys(method):
    d = make_dgp7(n=1000, seed=1)
    res = cate_estimate(d["y"], d["treatment"], d["X"], method=method, random_state=42)
    assert res["cate"].shape == (len(d["y"]),)
    assert res["cate_se"].shape == (len(d["y"]),)
    assert res["feature_importance"].shape == (d["X"].shape[1],)
    assert res["method"] == method
    corr = np.corrcoef(res["cate"], d["tau"])[0, 1]
    assert corr > 0.6


def test_cate_invalid_method():
    d = make_dgp7(n=100, seed=1)
    with pytest.raises(ValueError, match="method"):
        cate_estimate(d["y"], d["treatment"], d["X"], method="foo")
