"""T02：mediation.py 与 evalue.py 单元测试（R-12 / R-13）。"""

from __future__ import annotations

import numpy as np
import pytest

from medcausal.evalue import (
    evalue,
    evalue_from_ci,
    evalue_hr,
    evalue_smd,
    interpret,
)
from medcausal.mediation import mediation_analysis
from _simdata import make_dgp3


def test_mediation_old_four_keys_preserved(dgp3):
    res = mediation_analysis(dgp3["treatment"], dgp3["mediator"], dgp3["outcome"],
                             n_bootstrap=300, random_state=42)
    for key in ["total_effect", "NDE", "NIE", "prop_mediated"]:
        assert key in res
    assert res["NIE"] == pytest.approx(dgp3["nie"], abs=0.15)
    assert res["NDE"] == pytest.approx(dgp3["nde"], abs=0.15)
    assert res["total_effect"] == pytest.approx(dgp3["te"], abs=0.2)
    assert res["prop_mediated"] == pytest.approx(dgp3["nie"] / dgp3["te"], abs=0.05)


def test_mediation_new_keys_present(dgp3):
    res = mediation_analysis(dgp3["treatment"], dgp3["mediator"], dgp3["outcome"],
                             n_bootstrap=300, random_state=42)
    for key in ["se_te", "se_nde", "se_nie", "se_prop",
                "ci_low_nde", "ci_high_nde", "ci_low_nie", "ci_high_nie",
                "p_nde", "p_nie", "p_prop"]:
        assert key in res


def test_mediation_bootstrap_ci_covers_point(dgp3):
    res = mediation_analysis(dgp3["treatment"], dgp3["mediator"], dgp3["outcome"],
                             n_bootstrap=500, random_state=42)
    # 百分位 CI 必然包含点估计
    assert res["ci_low_nie"] <= res["NIE"] <= res["ci_high_nie"]
    assert res["ci_low_nde"] <= res["NDE"] <= res["ci_high_nde"]
    # CI 宽度合理（非退化）
    assert res["ci_high_nie"] - res["ci_low_nie"] > 0
    assert res["ci_high_nde"] - res["ci_low_nde"] > 0


def test_mediation_with_covariates(dgp3):
    rng = np.random.default_rng(0)
    cov = rng.normal(0, 1, (len(dgp3["treatment"]), 2))
    res = mediation_analysis(dgp3["treatment"], dgp3["mediator"], dgp3["outcome"],
                             covariates=cov, n_bootstrap=200, random_state=42)
    assert res["NIE"] == pytest.approx(dgp3["nie"], abs=0.2)


def test_mediation_binary_outcome():
    rng = np.random.default_rng(42)
    n = 2000
    T = (rng.random(n) < 0.5).astype(float)
    M = 1.0 * T + rng.normal(0, 0.5, n)
    logit = 0.5 * T + 0.7 * M
    Y = (rng.random(n) < 1 / (1 + np.exp(-logit))).astype(float)
    res = mediation_analysis(T, M, Y, binary_outcome=True,
                             n_bootstrap=200, random_state=42)
    assert "NIE" in res and "NDE" in res
    assert res["NIE"] > 0


def test_evalue_risk_ratio_alias_returns_float():
    with pytest.warns(FutureWarning):
        ev = evalue(risk_ratio=1.5)
    assert isinstance(ev, float)
    assert ev == pytest.approx(2.37, abs=0.01)


def test_evalue_with_ci_returns_dict():
    res = evalue(1.5, ci_lower=1.2)
    assert isinstance(res, dict)
    assert set(res.keys()) == {"evalue", "evalue_ci"}
    assert res["evalue_ci"] == pytest.approx(evalue_from_ci(1.2))


def test_evalue_inverse():
    # RR<1 自动取倒数
    assert evalue(1 / 1.5) == pytest.approx(evalue(1.5))


def test_evalue_smd():
    ev = evalue_smd(0.5)
    assert ev > 1.0


def test_evalue_hr():
    ev = evalue_hr(2.0)
    assert isinstance(ev, float)
    assert ev > 1.0


def test_evalue_from_ci():
    assert evalue_from_ci(1.2) == pytest.approx(1.2 + np.sqrt(1.2 * 0.2))


def test_interpret():
    assert "稳健" in interpret(3.0)
    assert "中等" in interpret(1.6)
    assert "脆弱" in interpret(1.2)


def test_evalue_invalid_scale():
    with pytest.raises(ValueError, match="scale"):
        evalue(1.5, scale="foo")
