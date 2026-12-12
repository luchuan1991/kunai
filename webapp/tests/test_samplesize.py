"""样本量与把握度的口径测试。

盯四件事：
1) 四个公式在教科书参数上给出可核对的数（两均数 91、两率 152、AUC 19、Cox 353）；
2) 求 n 与求 power 是同一套公式的两个方向，必须自洽（把 n 代回去应回到 0.8）；
3) 分配比、单双侧、失访校正的方向要对；
4) 退化输入要报错，别悄悄返回一个数。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import samplesize as ss  # noqa: E402


def test_two_means_known_answer():
    r = ss.run({"design": "means2", "delta": 5, "sd": 12})
    assert r["n1"] == 91 and r["total"] == 182
    assert 0.79 <= r["power"] <= 0.81


def test_two_props_known_answer():
    r = ss.run({"design": "props2", "p1": 0.40, "p2": 0.25})
    assert r["n1"] == 152


def test_auc_uses_null_variance():
    """AUC=0.75 对 0.5：按零假设计算约 19 例/组；若只用备择方差会明显偏小。"""
    r = ss.run({"design": "auc", "auc": 0.75})
    assert 17 <= r["n1"] <= 21
    assert 0.78 <= r["power"] <= 0.82


def test_cox_counts_events_not_people():
    r = ss.run({"design": "cox", "hr": 0.70, "event_rate": 0.35})
    assert 340 <= r["n1"] <= 365
    assert 240 <= r["events"] <= 255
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
