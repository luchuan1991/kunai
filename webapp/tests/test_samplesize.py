"""核对样本量边界、非等比分配、反算把握度及输入校验。"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import samplesize as ss  # noqa: E402


def test_two_means_known_answer():
    r = ss.run({"design": "means2", "delta": 5, "sd": 12})
    assert r["n1"] == 92 and r["total"] == 184
    assert r["power"] == pytest.approx(0.80263428424)
    assert ss.run(dict(ss.demo("means2"), mode="power", n1=91))["power"] < 0.8
    assert 0.79 <= r["power"] <= 0.81


def test_two_props_known_answer():
    r = ss.run({"design": "props2", "p1": 0.40, "p2": 0.25})
    assert r["n1"] == 152


def test_auc_uses_null_variance():
    """Hanley–McNeil 的完整方差包含有限样本项。"""
    r = ss.run({"design": "auc", "auc": 0.75})
    assert r["n1"] == r["n2"] == 20
    assert 0.78 <= r["power"] <= 0.82


def test_cox_counts_events_not_people():
    r = ss.run({"design": "cox", "hr": 0.70, "event_rate": 0.35})
    assert 340 <= r["n1"] <= 365
    assert r["events"] == 247 and r["expected_events"] == pytest.approx(247.1)
    assert 0.79 <= r["power"] <= 0.81


@pytest.mark.parametrize("design,extra", [
    ("means2", {"delta": 5, "sd": 12}),
    ("props2", {"p1": 0.40, "p2": 0.25}),
    ("auc", {"auc": 0.72}),
    ("cox", {"hr": 0.75, "event_rate": 0.4}),
])
def test_n_and_power_are_consistent(design, extra):
    a = ss.run(dict({"design": design}, **extra))
    b = ss.run(dict({"design": design, "mode": "power", "n1": a["n1"]}, **extra))
    assert abs(b["power"] - a["power"]) < 1e-9


def test_ratio_and_loss_directions():
    base = ss.run({"design": "means2", "delta": 5, "sd": 12})
    r2 = ss.run({"design": "means2", "delta": 5, "sd": 12, "ratio": 2})
    assert r2["n2"] == 2 * r2["n1"]
    lost = ss.run({"design": "means2", "delta": 5, "sd": 12, "loss": 0.2})
    assert lost["n1_adj"] > lost["n1"]
    one = ss.run({"design": "means2", "delta": 5, "sd": 12, "sided": 1})
    assert one["n1"] < base["n1"]


def test_power_increases_with_n():
    r = ss.run({"design": "means2", "delta": 5, "sd": 12})
    pw = [c["power"] for c in r["curve"]]
    assert pw == sorted(pw)
    assert pw[0] < 0.5 < pw[-1]


@pytest.mark.parametrize("payload", [
    {"design": "means2", "delta": 0, "sd": 12},
    {"design": "means2", "delta": 5, "sd": 0},
    {"design": "props2", "p1": 0.4, "p2": 1.0},
    {"design": "props2", "p1": 0.4, "p2": 0.4},
    {"design": "auc", "auc": 0.4},
    {"design": "cox", "hr": 1.0, "event_rate": 0.3},
    {"design": "cox", "hr": 0.7, "event_rate": 0},
    {"design": "nope"},
    {"design": "means2", "delta": 5, "sd": 12, "alpha": 0.9},
])
def test_rejects_bad_input(payload):
    with pytest.raises(ValueError):
        ss.run(payload)


@pytest.mark.parametrize("sided", [1, 2])
def test_unequal_groups_against_statsmodels(sided):
    from statsmodels.stats.power import TTestIndPower
    from statsmodels.stats.proportion import power_proportions_2indep

    args = dict(mode="power", n1=37, n2=55, sided=sided)
    alternative = "two-sided" if sided == 2 else "larger"
    means = ss.run(dict(ss.demo("means2"), **args))
    assert means["power"] == pytest.approx(TTestIndPower().power(
        5 / 12, 37, .05, ratio=55 / 37, alternative=alternative))
    props = ss.run(dict(ss.demo("props2"), **args))
    assert props["power"] == pytest.approx(power_proportions_2indep(
        .15, .25, 37, ratio=55 / 37, alternative=alternative, return_results=False))


@pytest.mark.parametrize("design", ss.DESIGNS)
def test_integer_allocation_and_custom_target(design):
    params = dict(ss.demo(design), power=0.91, ratio=1.25, loss=0.1)
    result = ss.run(params)
    assert result["power"] >= 0.91
    assert result["n2"] == (result["n1"] * 5 + 3) // 4
    assert result["total_adj"] == result["n1_adj"] + result["n2_adj"]
    assert any(p["n1"] == result["n1"] and p["power"] == result["power"] for p in result["curve"])
    back = ss.run(dict(params, mode="power", n1=result["n1"], n2=result["n2"]))
    assert back["power"] == result["power"]


@pytest.mark.parametrize("values", [
    {"alpha": 0}, {"ratio": 0}, {"sd": 0}, {"power": 0}, {"loss": float("nan")},
    {"n1": 2.2}, {"sided": 1.5}, {"n2": 1}, {"sd": float("inf")},
])
def test_reverse_rejects_invalid_parameters(values):
    params = dict(ss.demo("means2"), mode="power", n1=10)
    params.update(values)
    with pytest.raises(ValueError):
        ss.run(params)
