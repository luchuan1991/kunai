"""CFD 数值校核引擎的口径测试（不经过 HTTP）。

盯五件事：
1) GCI 能在已知答案上复现：示例数据按 φ=1.32+0.008h² 构造，反推阶数必须 ≈2；
2) 圆管层流用 Cf=16/Re（不是 64/Re），y+ 与首层高度必须能来回换算；
3) 振荡收敛不能被当成单调收敛放过；
4) POD/DMD 要能从合成行波里把频率和增长率捞回来；
5) 脏输入（两套网格、方向不对、Δt 为负）要报错而不是算出个数。
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import cfd_num as cf  # noqa: E402


def test_gci_recovers_known_order():
    r = cf.run({"mode": "gci", "grids": cf.demo("gci")["grids"], "dim": 3})
    assert 1.85 <= r["order"] <= 2.15, r["order"]
    assert r["gci_fine_pct"] < 1.0
    assert abs(r["asymptotic_ratio"] - 1.0) < 0.1
    assert abs(r["extrapolated"] - 1.32) < 0.005
    assert r["passed"] is True


def test_gci_needs_three_grids():
    with pytest.raises(ValueError):
        cf.run({"mode": "gci", "grids": cf.demo("gci")["grids"][:2]})


def test_gci_rejects_identical_values():
    grids = [{"label": "a", "cells": 1e6, "value": 1.2}, {"label": "b", "cells": 3e5, "value": 1.2},
             {"label": "c", "cells": 1e5, "value": 1.2}]
    with pytest.raises(ValueError):
        cf.run({"mode": "gci", "grids": grids})


def test_gci_flags_oscillatory_convergence():
    grids = [{"label": "细", "cells": 1e6, "value": 1.300}, {"label": "中", "cells": 3e5, "value": 1.240},
             {"label": "粗", "cells": 1e5, "value": 1.310}]
    r = cf.run({"mode": "gci", "grids": grids})
    assert r["state"] != "monotone"
    assert r["passed"] is False


def test_gci_warns_on_uneven_refinement():
    # r21≈1.71、r32≈1.26 的乱加密：三条提示里必须有一条点出来
    grids = [{"label": "细", "cells": 1e6, "value": 1.3282}, {"label": "中", "cells": 2e5, "value": 1.3364},
             {"label": "粗", "cells": 1e5, "value": 1.3528}]
    r = cf.run({"mode": "gci", "grids": grids})
    assert any("加密比不齐" in x for x in r["notes"])


def test_yplus_pipe_laminar_uses_fanning_cf():
    r = cf.run({"mode": "yplus", "rho": 1050, "mu": 3.5e-3, "u": 0.35, "L": 0.006,
                "geom": "pipe", "yplus": 1.0, "growth": 1.2, "layers": 10})
    Re = 1050 * 0.35 * 0.006 / 3.5e-3
    assert r["Re"] == pytest.approx(Re, rel=1e-3)
    assert r["cf"] == pytest.approx(16.0 / Re, rel=2e-3)
    # 用算出来的首层高度反算，y+ 必须回到目标值
    back = cf.run({"mode": "yplus", "rho": 1050, "mu": 3.5e-3, "u": 0.35, "L": 0.006,
                   "geom": "pipe", "yplus": 1.0, "growth": 1.2, "layers": 10,
                   "first_layer": r["first_layer_mm"] / 1000.0})
    assert 0.95 <= back["actual_yplus"] <= 1.05


def test_yplus_marks_buffer_layer_as_bad():
    r = cf.run({"mode": "yplus", "rho": 1.225, "mu": 1.789e-5, "u": 30, "L": 1.0,
                "geom": "plate", "yplus": 10.0})
    assert r["target_ok"] is False
    assert "缓冲层" in r["treatment"]


def test_yplus_rejects_bad_growth():
    with pytest.raises(ValueError):
        cf.run({"mode": "yplus", "u": 1, "L": 1, "growth": 0.9})


def test_modal_recovers_wave_frequency_and_decay():
    d = cf.demo("modal")
    r = cf.run({"mode": "modal", "csv": d["csv"], "dt": d["dt"], "modes": 4, "rank": 6})
    assert r["pod"]["k99"] <= 3
    assert abs(r["dmd"]["dominant_freq"] - 1.0) < 0.05
    dec = [m for m in r["dmd"]["modes"] if m["freq"] < 1e-6 and abs(m["growth"] + 0.5) < 0.15]
    assert dec, r["dmd"]["modes"]
    # 共轭对只报一支：同一频率不该在表里出现两次
    freqs = [m["freq"] for m in r["dmd"]["modes"] if m["freq"] > 1e-6]
    assert len(freqs) == len(set(freqs))


def test_modal_transpose_equivalent():
    d = cf.demo("modal")
    lines = [ln.split(",") for ln in d["csv"].split("\n")]
    head, body = lines[0][1:], [r[1:] for r in lines[1:]]
    # 转置成「行=时刻、列=测点」
    t = ["t," + ",".join(lines[1 + i][0] for i in range(len(body)))]
    for j in range(len(head)):
        t.append(head[j] + "," + ",".join(body[i][j] for i in range(len(body))))
    a = cf.run({"mode": "modal", "csv": d["csv"], "dt": d["dt"]})
    b = cf.run({"mode": "modal", "csv": "\n".join(t), "dt": d["dt"], "transpose": True})
    assert abs(a["dmd"]["dominant_freq"] - b["dmd"]["dominant_freq"]) < 1e-6


def test_modal_rejects_bad_input():
    with pytest.raises(ValueError):
        cf.run({"mode": "modal", "csv": "a,b,c\n1,2,3\n4,5,6\n"})      # 方向不对
    d = cf.demo("modal")
    with pytest.raises(ValueError):
        cf.run({"mode": "modal", "csv": d["csv"], "dt": 0})
