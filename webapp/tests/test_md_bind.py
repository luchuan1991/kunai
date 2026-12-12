"""MM-PBSA 解读模块的口径测试（不经过 HTTP）。

盯五件事：
1) 分项求和 + 熵罚 = ΔG，别把熵罚当能量项加两遍；
2) 不确定度的取舍：有重复模拟就用重复之间的 SEM，没有才退到分块；
3) ΔG→Kd 的换算量级对（-11 kcal/mol ≈ 10 nM）；
4) 收敛诊断能识别「还在漂移」的轨迹；
5) 温度、帧数、非数字列这些输入要挡住。
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import md_bind as mb  # noqa: E402


def _demo():
    return mb.demo()


def test_demo_totals_match_hand_sum():
    r = mb.run({"csv": _demo()["csv"], "heavy_atoms": 32})
    terms = {x["name"]: x["mean"] for x in r["rows"]}
    assert terms["VDWAALS"] == pytest.approx(-34.2, abs=0.15)
    # ΔG = 能量项之和 + 熵罚
    hand = terms["VDWAALS"] + terms["EEL"] + terms["EGB"] + terms["ESURF"] + terms["TdS"]
    assert r["dg"] == pytest.approx(hand, abs=0.02)
    assert any(x["kind"] == "熵罚" for x in r["rows"])


def test_uncertainty_prefers_replicas():
    r = mb.run({"csv": _demo()["csv"]})
    assert r["n_reps"] == 3
    assert r["uncertainty"]["kind"] == "replica"
    # 重复之间的 SEM 必须远大于逐帧 SEM（否则「自相关」这件事就没被处理）
    assert r["uncertainty"]["sem"] > 5 * r["sem_frame"]
    assert len(r["uncertainty"]["replica_means"]) == 3


def test_block_sem_used_without_replica_column():
    csv = _demo()["csv"]
    lines = csv.split("\n")
    head = lines[0].split(",")
    keep = [i for i, h in enumerate(head) if h != "rep"]
    stripped = "\n".join(",".join(ln.split(",")[i] for i in keep) for ln in lines)
    r = mb.run({"csv": stripped})
    assert r["uncertainty"]["kind"] == "block"
    assert 0 < r["uncertainty"]["sem"] < 2.0


def test_kd_magnitude():
    r = mb.run({"csv": _demo()["csv"]})
    assert -12.0 < r["dg"] < -10.0
    assert 3.0 < r["kd"]["pKd"] < 9.5
    assert "nM" in r["kd"]["kd_label"]
    # 手算一遍：Kd = exp(ΔG/RT)
    kd = math.exp(r["dg"] / (1.98720425864083e-3 * 298.15))
    # dg 传出去时保留三位小数，反算会有 1e-3 的相对差
    assert r["kd"]["kd_m"] == pytest.approx(kd, rel=5e-3)


def test_le_is_reported_positive():
    r = mb.run({"csv": _demo()["csv"], "heavy_atoms": 32})
    assert r["le"] == pytest.approx(-r["dg"] / 32, abs=1e-3)
    assert r["le"] > 0


def test_compare_two_ligands():
    csv = _demo()["csv"]
    lines = csv.split("\n")
    out = [lines[0]]
    for ln in lines[1:]:
        p = ln.split(",")
        p[2] = f"{float(p[2]) - 1.4:.2f}"      # B 的 VDW 更负
        p[6] = f"{float(p[6]) + 0.6:.2f}"      # 熵罚更大
        out.append(",".join(p))
    r = mb.run({"csv": csv, "csv_b": "\n".join(out)})
    c = r["compare"]
    assert c["ddg"] == pytest.approx(-0.8, abs=0.05)
    assert c["better"] == "B"
    assert 3.0 < c["fold"] < 5.0               # 0.8 kcal/mol ≈ 4 倍


def test_drifting_trajectory_is_flagged():
    """后半段整体上移 4 kcal/mol → 累计均值不可能走平。"""
    lines = ["frame,VDWAALS,EEL,ESURF"]
    for i in range(400):
        shift = 0 if i < 200 else 4.0
        lines.append(f"{i},{-30 + shift:.2f},-40,{-4:.2f}")
    r = mb.run({"csv": "\n".join(lines)})
    assert r["convergence"]["plateau"] is False
    assert r["convergence"]["drift"] > 2.0


def test_rejects_bad_input():
    with pytest.raises(ValueError):
        mb.run({"csv": "frame,a\n0,1\n"})                       # 只有 1 帧
    with pytest.raises(ValueError):
        mb.run({"csv": "frame,note\n0,x\n1,y\n"})               # 没有数值列
    d = _demo()
    with pytest.raises(ValueError):
        mb.run({"csv": d["csv"], "temp": 37})                   # 摄氏当开尔文
    with pytest.raises(ValueError):
        mb.run({"csv": d["csv"], "heavy_atoms": 0})
