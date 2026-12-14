"""模型公平性体检的口径测试。

盯五件事：
1) 示例里 C 组的敏感度显著低于 A 组，且 bootstrap 区间不含 0；
2) 各指标与手算一致（TPR/FPR/PPV/阳性率）；
3) 整体指标是合并算的，不是各组的平均；
4) 小组要被打上样本量预警；
5) 脏输入（缺列、概率越界、单组、结局全 0）要报错。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import fairness as fa  # noqa: E402


def test_demo_flags_minority_group():
    r = fa.run({"table": fa.demo()["table"], "boot": 200})
    g = {x["name"]: x for x in r["groups"]}
    assert g["C"]["sens"] < g["A"]["sens"] - 0.15
    gap = next(x for x in r["gaps"] if x["name"] == "C")
    assert gap["ci_sens"] is not None
    assert gap["ci_sens"][1] < 0          # 不含 0
    assert any(f["level"] == "high" for f in r["flags"])


def test_metrics_match_manual():
    # 4 例：A 组 2/2 正确阳性 + 1 个误报 + 1 个真阴
    rows = ["group,prob,label", "A,0.9,1", "A,0.8,1", "A,0.7,0", "A,0.2,0",
            "B,0.9,1", "B,0.8,1", "B,0.7,1", "B,0.2,0"]
    r = fa.run({"table": "\n".join(rows), "threshold": 0.5, "boot": 20})
    a = next(x for x in r["groups"] if x["name"] == "A")
    assert (a["tp"], a["fp"], a["tn"], a["fn"]) == (2, 1, 1, 0)
    assert a["sens"] == pytest.approx(1.0)
    assert a["fpr"] == pytest.approx(0.5)
    assert a["ppv"] == pytest.approx(2 / 3, abs=1e-3)


def test_overall_is_pooled_not_averaged():
    rows = ["group,prob,label"] + ["A,0.9,1"] * 4 + ["A,0.1,0"] * 4 + ["B,0.9,1", "B,0.1,0"]
    r = fa.run({"table": "\n".join(rows), "boot": 10})
    assert r["overall"]["n"] == 10
    assert r["overall"]["sens"] == pytest.approx(1.0)


def test_small_group_warning():
    rows = ["group,prob,label"] + [f"A,{0.9 if i % 2 else 0.1},{i % 2}" for i in range(60)] \
        + [f"C,{0.9 if i % 2 else 0.1},{i % 2}" for i in range(12)]
    r = fa.run({"table": "\n".join(rows), "boot": 20})
    assert any("噪声" in f["msg"] for f in r["flags"])


@pytest.mark.parametrize("bad", [
    "group,prob\nA,0.5\nA,0.4\nA,0.3\nA,0.2\nA,0.1",              # 缺结局列
    "group,prob,label\nA,1.5,1\nA,0.2,0\nB,0.3,1\nB,0.4,0\nB,0.5,1",  # 概率越界
    "group,prob,label\nA,0.5,1\nA,0.2,0\nA,0.3,1\nA,0.4,0\nA,0.6,1",  # 只有一个分组
])
def test_rejects_bad_input(bad):
    with pytest.raises(ValueError):
        fa.run({"table": bad})


@pytest.mark.parametrize("row", ["A,0.1,0.5", "A,0.1,1.2", "A,nan,1", " ,0.3,0", "B,0.8,0,1"])
def test_no_silent_coercion(row):
    with pytest.raises(ValueError, match="第 2 行"):
        fa.run({"table": "\n".join(["group,prob,label", row] + ["A,1,1", "B,0,0"] * 4)})


@pytest.mark.parametrize("param", [{"threshold": 0}, {"boot": 0}, {"boot": 2.5}, {"seed": -1}])
def test_no_silent_defaults(param):
    with pytest.raises(ValueError):
        fa.run({"table": fa.demo()["table"], **param})


def test_zero_denominators_are_json_null():
    table = "\n".join(['\ufeff"group",prob,label'] + ['"A,1",0,0', 'B,0.5,1'] * 12)
    r = fa.run({"table": table, "boot": 40})
    json.dumps(r, allow_nan=False)
    a, b = r["groups"]
    assert a["name"] == "A,1"
    assert a["auc"] is a["sens"] is a["ppv"] is None
    assert b["auc"] is b["spec"] is b["npv"] is None
    assert b["sens"] == 1 and r["overall"]["auc"] == 1
    gap = r["gaps"][0]
    assert gap["auc"] is gap["ci_auc"] is None and gap["valid_auc"] == 0
    assert gap["pos_rate"] == 1 and gap["ci_pos_rate"] == [1, 1]


def test_single_outcome_overall():
    with pytest.raises(ValueError, match="两种结局"):
        fa.run({"table": "group,prob,label\n" + "A,0,0\nB,0,0\n" * 5})


def test_reverse_reference_flips_differences_and_intervals():
    payload = {"table": fa.demo()["table"], "boot": 100, "seed": 0}
    forward = fa.run(payload)
    reverse = fa.run({**payload, "reference": "C"})
    assert reverse["seed"] == 0
    assert any(f["group"] == "A" and "敏感度比参照组高" in f["msg"] for f in reverse["flags"])
    a = next(x for x in reverse["gaps"] if x["name"] == "A")
    c = next(x for x in forward["gaps"] if x["name"] == "C")
    for k in fa.GAP_KEYS:
        assert a[k] == -c[k]
        assert a["valid_" + k] == 100
        assert a["ci_" + k] == [-x for x in reversed(c["ci_" + k])]


def test_tied_auc_and_ece_boundaries():
    from sklearn.metrics import roc_auc_score

    y = np.array([1, 0, 1, 0, 1, 0, 0, 1])
    p = np.array([1, 0, .5, .5, .125, .125, .25, .25])
    result = fa._metrics(p, y, .5)
    assert result["auc"] == pytest.approx(roc_auc_score(y, p))
    assert result["ece"] == pytest.approx((.75 + .5) / 8)
