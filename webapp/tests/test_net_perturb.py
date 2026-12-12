"""症状网络虚拟扰动的引擎口径测试（不经过 HTTP，直接调函数）。

盯四件事：
1) 扰动方向不能反（敲降必须降低负荷）；
2) 剂量曲线两端要分开（不然「剂量-反应」等于没做）；
3) 序贯排序非空且每步都在降（贪心的定义）；
4) 边表解析要挡掉脏输入。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import net_perturb  # noqa: E402


def test_example_network_shape():
    ex = net_perturb.example()
    n = len(ex["nodes"])
    assert n == 12
    assert len(ex["weights"]) == n and all(len(r) == n for r in ex["weights"])
    # 对称 + 无自环
    for i in range(n):
        assert ex["weights"][i][i] == 0
        for j in range(n):
            assert abs(ex["weights"][i][j] - ex["weights"][j][i]) < 1e-9


@pytest.mark.parametrize("model", ["linear", "ising"])
def test_knockout_lowers_burden(model):
    r = net_perturb.run({"model": model, "mode": "ko", "targets": ["疲乏"]})
    assert r["delta"] < 0
    assert r["pert"]["burden"] < r["base"]["burden"]
    assert r["delta_pct"] < -1.0          # 至少要有一点可见的效应


def test_knockdown_direction_matters():
    down = net_perturb.run({"model": "linear", "mode": "kd", "targets": ["抑郁"],
                            "k": 1.0, "direction": -1})
    up = net_perturb.run({"model": "linear", "mode": "kd", "targets": ["抑郁"],
                          "k": 1.0, "direction": 1})
    assert down["delta"] < 0 < up["delta"]


def test_dose_curve_spans_both_directions():
    r = net_perturb.run({"model": "linear", "mode": "dose", "targets": ["焦虑"],
                         "kmin": -2, "kmax": 2, "step": 1})
    curve = r["curve"]
    assert len(curve) >= 4
    assert curve[0]["burden"] < r["base"]["burden"] < curve[-1]["burden"]


def test_edge_blockade_reduces_burden():
    r = net_perturb.run({"model": "linear", "mode": "edge",
                         "edges": [["疲乏", "睡眠障碍", 1.0]]})
    assert r["delta"] < 0


def test_sequential_order_is_greedy_and_nonempty():
    r = net_perturb.run({"model": "linear", "mode": "seq", "k": 1})
    assert r["seq"], "序贯应至少给出一步"
    steps = r["seq"]
    assert steps[0]["step"] == 1
    burdens = [s["burden"] for s in steps]
    assert burdens == sorted(burdens, reverse=True), "累计负荷必须单调下降"
    assert len({s["node"] for s in steps}) == len(steps), "同一节点不应重复出现"


def test_combo_reports_additivity():
    r = net_perturb.run({"model": "linear", "mode": "combo",
                         "groups": [{"node": "疲乏", "k": -1}, {"node": "抑郁", "k": -1}]})
    add = r["additivity"]
    assert add["joint"] > 0
    assert 0.3 < add["ratio"] < 3.0


def test_parse_edges_builds_symmetric_matrix():
    net = net_perturb.parse_edges("A,B,0.4\nB,C,0.2\nfrom,to,weight")
    assert net["nodes"] == ["A", "B", "C"]
    W = net["weights"]
    assert W[0][1] == W[1][0] == pytest.approx(0.4)
    assert W[1][2] == pytest.approx(0.2)


@pytest.mark.parametrize("bad", ["", "A", "A,B,x", "A,B,0.3"])
def test_parse_edges_rejects_garbage(bad):
    with pytest.raises(ValueError):
        net_perturb.parse_edges(bad)


def test_unstable_weights_are_scaled():
    """谱半径 > 1 的权重会被压到 0.85，并在 notes 里说明。"""
    n = 3
    W = [[0, 2.0, 0], [2.0, 0, 2.0], [0, 2.0, 0]]
    r = net_perturb.run({"model": "linear", "mode": "ko", "targets": ["a"],
                         "nodes": ["a", "b", "c"], "weights": W})
    assert any("谱半径" in x for x in r["notes"])
