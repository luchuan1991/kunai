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


@pytest.mark.parametrize("row", ["0.5,0.5", "0.5,1.1", "1.01,1", "-0.01,0", "nan,0"])
def test_calibration_rejects_invalid_prob_or_label(row):
    with pytest.raises(ValueError, match="第 2 行"):
        un.calibrate({"table": "prob,label\n" + row + "\n" + "1,1\n0,0\n" * 5})


def test_conformal_uses_exact_order_statistic():
    # 20 例分成 14 + 6，α=0.2 时 k=12，旧版高分位插值会误取第 13 项。
    p = [i / 100 for i in range(20)]
    rows = ["prob,label"] + [f"{x},{i % 2}" for i, x in enumerate(p)]
    result = un.calibrate({"table": "\n".join(rows), "alpha": .2, "seed": 0})
    co = result["conformal"]
    order = np.random.default_rng(0).permutation(len(p))
    scores = [1 - p[i] if i % 2 else p[i] for i in order]
    expected = sorted(scores[:14])[11]
    assert co["rank"] == 12 and co["q"] == expected
    assert co["coverage"] == round(sum(x <= expected for x in scores[14:]) / 6, 4)


def test_conformal_rank_exceeds_calibration_size():
    result = un.calibrate({"table": "prob,label\n" + "0,0\n1,1\n" * 5, "alpha": .01})
    co = result["conformal"]
    assert co["rank"] == 8 and co["n_cal"] == 7
    assert co["q"] == 1 and co["avg_size"] == 2 and co["coverage"] == 1
    assert result["brier"] == 0


def test_fuse_unrounded_cumulative_conflict():
    rows = ["来源,A,B", "1,0.127,0.873", "2,0.234,0.766", "3,0.014,0.986"]
    r = un.fuse({"classes": "A,B", "table": "\n".join(rows)})
    expected = 1 - .127 * .234 * .014 - .873 * .766 * .986
    assert r["conflict"] == round(expected, 4)


def test_fuse_ties_and_close_results():
    tied = un.fuse({"classes": "A,B", "table": "来源,Θ\n1,1"})
    assert tied["decision"] is None and tied["leaders"] == ["A", "B"]
    close = un.fuse({"classes": "A,B", "table": "来源,A,B\n1,.49999,.50001"})
    assert close["decision"] == "B" and close["margin"] == .00002


@pytest.mark.parametrize("value", ["nan", "inf"])
def test_fuse_invalid_mass(value):
    with pytest.raises(ValueError, match="有限数值"):
        un.fuse({"classes": "A,B", "table": f"来源,A,B\n1,{value},0"})


def test_consistency_tie_has_no_preferred_answer():
    r = un.consistency({"answers": "甲\n乙\n甲\n乙", "agree_threshold": .5})
    assert r["answer"] is None and not r["consistent"]


@pytest.mark.parametrize("param", [{"threshold": 0}, {"agree_threshold": 0}, {"agree_threshold": 1.1}])
def test_consistency_invalid_thresholds(param):
    with pytest.raises(ValueError):
        un.consistency({"answers": "甲\n乙\n甲", **param})
