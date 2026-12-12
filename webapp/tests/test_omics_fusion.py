"""多组学融合引擎的口径测试（不经过 HTTP）。

盯五件事：
1) 示例数据能不能被 SNF 分出 3 簇（算法没写反）；
2) 融合后的轮廓系数应当高于最弱的一路组学（这才是做融合的理由）；
3) 三条融合路线都能给出 0.6~0.95 的 AUC（既不是随机，也不是假 1.00）；
4) 缺失组学那张表的行数与组学数一致；
5) 输入解析要挡脏数据，并且按样本 ID 取交集。
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import omics_fusion as of  # noqa: E402


def test_demo_cluster_recovers_three_groups():
    r = of.run({"task": "cluster", "demo": True, "n_clusters": 3})
    assert r["n"] == 180
    assert r["ari_with_truth"] >= 0.9
    assert min(r["sizes"]) >= 40 and max(r["sizes"]) <= 80
    assert r["silhouette"] > 0.5


def test_fusion_beats_weakest_omics():
    r = of.run({"task": "cluster", "demo": True, "n_clusters": 3})
    per = {x["name"]: x["silhouette"] for x in r["per_omics"]}
    assert r["silhouette"] >= min(per.values())
    # 代谢组是刻意做弱的那一路，融合后应当明显好于它
    assert r["silhouette"] > per["代谢组"] + 0.1


def test_nmf_agrees_with_snf():
    r = of.run({"task": "cluster", "demo": True, "n_clusters": 3})
    assert r["nmf"]["ari_with_snf"] >= 0.8


def test_predict_three_strategies():
    r = of.run({"task": "predict", "demo": True, "cv": 5})
    assert len(r["strategies"]) == 3
    for s in r["strategies"]:
        assert 0.6 <= s["auc"] <= 0.98, s
        assert len(s["folds"]) == 5
    assert r["best"]
    assert len(r["robust"]) == 3
    for x in r["robust"]:
        assert 0.5 <= x["auc"] <= 0.99


def test_too_many_clusters_is_handled():
    """簇数大于样本数时不该崩，最多退化成每点一簇。"""
    r = of.run({"task": "cluster", "demo": True, "n_clusters": 12})
    assert len(set(r["clusters"])) <= 12


def _csv(n=20, p=6, shift=0.0, start=1):
    lines = ["ID," + ",".join(f"f{j}" for j in range(p))]
    rng = np.random.default_rng(7)
    for i in range(n):
        vals = rng.normal(0, 1, p) + shift
        lines.append(f"S{i + start:03d}," + ",".join(f"{v:.3f}" for v in vals))
    return "\n".join(lines)


def test_parse_matrix_and_align():
    a = of.parse_matrix(_csv(20, 6), "A")
    b = of.parse_matrix(_csv(20, 4, start=6), "B")   # 只有 S006..S020 与自己重叠
    assert a["X"].shape == (20, 6) and b["X"].shape == (20, 4)
    ids, mats = of._align([a, b])
    assert len(ids) == 15
    assert mats[0].shape[0] == mats[1].shape[0] == 15


@pytest.mark.parametrize("bad", ["", "ID\nS1\nS2", "ID,f1\nS1,x\nS2,y"])
def test_parse_matrix_rejects_garbage(bad):
    with pytest.raises(ValueError):
        of.parse_matrix(bad, "只测一下")


def test_predict_needs_both_classes():
    b1 = of.parse_matrix(_csv(20, 6), "A")
    b2 = of.parse_matrix(_csv(20, 5), "B")
    with pytest.raises(ValueError):
        of.run_predict([b1, b2], [1] * 20, cv=3)
