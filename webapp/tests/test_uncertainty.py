"""LLM 不确定性与证据融合的口径测试。

盯六件事：
1) Dempster 规则合出的 mass 和为 1，Bel ≤ BetP ≤ Pl；
2) 完全冲突（两条证据指向互斥结论）要报错，不能硬给出一个数；
3) 高冲突要在 notes 里点出来（Zadeh 悖论的场景）；
4) 自一致性：同义改写能并簇，语义熵不高于精确匹配熵；
5) 校准：完美校准的 ECE 应接近 0，过度自信应显著大于 0；
6) 共形预测的覆盖率应接近 1-α（小样本允许偏差），集合大小 ≥1。
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import uncertainty as un  # noqa: E402


def test_fuse_mass_sums_to_one_and_bel_pl_order():
    r = un.run(un.demo("fuse"))
    assert abs(sum(x["m"] for x in r["combined"]) - 1) < 1e-3
    for c in r["classes"]:
        assert r["bel"][c] <= r["betp"][c] + 1e-6
        assert r["betp"][c] <= r["pl"][c] + 1e-6
    assert r["decision"] in r["classes"]


def test_fuse_detects_conflict():
    r = un.run(un.demo("fuse"))
    assert 0.3 < r["conflict"] < 1.0
    assert any("冲突" in x for x in r["notes"])


def test_fuse_rejects_total_conflict():
    cls = "A,B"
    # 两条证据各自把 mass 全给互斥的单元素 → K=1
    table = "来源,A,B\n模型1,1,0\n模型2,0,1"
    with pytest.raises(ValueError):
        un.run({"mode": "fuse", "classes": cls, "table": table})


def test_fuse_normalizes_and_notes():
    cls = "A,B"
    table = "来源,A,B,Θ\n模型1,0.6,0.2,0.1"       # 和为 0.9
    r = un.run({"mode": "fuse", "classes": cls, "table": table})
    assert abs(sum(x["m"] for x in r["combined"]) - 1) < 1e-6
    assert any("归一" in x for x in r["notes"])


def test_fuse_unknown_focal_label():
    with pytest.raises(ValueError):
        un.run({"mode": "fuse", "classes": "A,B", "table": "来源,A,B|C\n模型1,0.5,0.5"})


def test_consistency_merges_paraphrase():
    r = un.run({"mode": "consistency",
                "answers": "病毒性肺炎\n病毒性肺炎可能性大\n病毒性肺炎", "threshold": 0.6})
    assert r["n_clusters"] == 1
    assert r["top_share"] == 1.0
    assert r["consistent"] is True


def test_semantic_entropy_not_above_exact():
    r = un.run(un.demo("consistency"))
    assert r["entropy_sem"] <= r["entropy_exact"] + 1e-9
    assert 0 < r["top_share"] < 1
    assert r["consistent"] is False          # 75% < 80%


def test_consistency_needs_enough_samples():
    with pytest.raises(ValueError):
        un.run({"mode": "consistency", "answers": "a\nb"})


def test_calibration_perfect_is_low_ece():
    """每一箱的「预测均值」都等于「实际发生率」时，ECE 应为 0。

    前一版夹具我按「每箱大约对半」随手写的，实际每箱 5 例里 1 例阳性，
    对应 conf=0.1/acc=0.2，ECE 自然有 0.083 —— 那是夹具错，不是代码错。
    """
    rows = ["prob,label"]
    rows += ["0.1,1"] + ["0.1,0"] * 9            # conf 0.1，acc 0.1
    rows += ["0.9,1"] * 9 + ["0.9,0"]            # conf 0.9，acc 0.9
    rows += ["0.5,1", "0.5,1", "0.5,0", "0.5,0"]  # conf 0.5，acc 0.5
    r = un.run({"mode": "calibrate", "table": "\n".join(rows), "bins": 5})
    assert r["ece"] < 0.01, r["ece"]
    # Brier = [9×0.01 + 0.81]×2（0.1 与 0.9 两箱）+ 4×0.25（0.5 那箱）= 2.8/24
    assert r["brier"] == pytest.approx(2.8 / 24, abs=0.005)


def test_calibration_overconfident_is_flagged():
    r = un.run(un.demo("calibrate"))
    assert r["ece"] > 0.05
    assert any("校准" in x for x in r["notes"])


def test_conformal_coverage_near_target():
    r = un.run(un.demo("calibrate"))
    co = r["conformal"]
    assert 0.75 <= co["coverage"] <= 1.0
    assert co["avg_size"] >= 1
    assert co["n_cal"] + co["n_test"] == r["n"]


@pytest.mark.parametrize("bad", [
    {"mode": "calibrate", "table": "prob,label\n0.2,1\n"},
    {"mode": "calibrate", "table": "p,y\n" + "\n".join(f"0.3,{i % 2}" for i in range(12)), "alpha": 0.9},
    {"mode": "nope"},
    {"mode": "fuse", "classes": "A", "table": "来源,A\n模型1,1"},
])
def test_rejects_bad_input(bad):
    with pytest.raises(ValueError):
        un.run(bad)
