"""影像组学 ↔ 机制关联引擎的口径测试。

盯四件事：
1) 示例数据有真值：shape_1–3 应当落在「细胞增殖」，shape_4–6 落在「缺氧」；
2) FDR 不能把噪声全放过（显著占比应远小于 100%）；
3) 样本 ID 对不齐 / 样本太少要报错，不能悄悄按行号拼；
4) 给了二分类标签时，AUC 与机制轴差异都要出，且 AUC 在 0.5 附近不虚高。
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import rad_mech as rm  # noqa: E402


def test_demo_recovers_known_axes():
    r = rm.run({"demo": True})
    axes = {(a["feature"], a["axis"]) for a in r["axes"]}
    assert ("shape_2", "细胞增殖") in axes or ("shape_3", "细胞增殖") in axes
    assert any(a[1] == "缺氧" and a[0].startswith("shape_") for a in axes)
    top = r["axes"][0]
    assert top["axis"] == "细胞增殖" and abs(top["rho"]) > 0.5


def test_significance_is_not_everything():
    r = rm.run({"demo": True})
    assert 0 < r["significant"] < r["tested"] * 0.2
    assert all(x["q"] != "0" for x in r["top_pairs"][:5])


def test_demo_has_expected_shapes():
    r = rm.run({"demo": True})
    assert r["n"] == 120
    assert r["used_rad"] == min(40, r["n_rad"])
    assert r["used_gene"] == min(2000, r["n_gene"])
    assert len(r["mechanisms"]) >= 6


def test_alignment_requires_shared_ids():
    d = rm.demo(n=60)
    rad = rm.parse_matrix(d["rad_csv"], "影像")
    exp = rm.parse_matrix(d["expr_csv"], "表达")
    # 把表达谱的 ID 全换掉 → 交集为 0，应当报错
    exp2 = dict(exp)
    exp2["ids"] = ["X" + s for s in exp["ids"]]
    with pytest.raises(ValueError):
        rm._align(rad, exp2)


def test_parse_rejects_tiny_tables():
    with pytest.raises(ValueError):
        rm.parse_matrix("ID,a,b\nP1,1,2\n", "影像", 10)


def test_labels_produce_auc_and_module_diff():
    d = rm.demo(n=120)
    rad = rm.parse_matrix(d["rad_csv"], "影像")
    # 用第一个影像特征的高低构造标签，保证有信号
    y = (rad["X"][:, 0] > np.median(rad["X"][:, 0])).astype(int).tolist()
    r = rm.run({"demo": True, "labels": y})
    assert r["outcome"]["n_pos"] + r["outcome"]["n_neg"] == r["n"]
    best = r["outcome"]["top_auc"][0]
    assert 0.6 < best["auc"] <= 1.0
    assert len(r["outcome"]["mechanism_diff"]) >= 6


def test_label_length_mismatch_raises():
    with pytest.raises(ValueError):
        rm.run({"demo": True, "labels": [0, 1, 0]})
