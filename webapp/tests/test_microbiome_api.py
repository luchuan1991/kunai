"""微生物生信后端接口测试：SPIEC-EASI-MB 网络 + LinDA。

运行：cd webapp && python -m pytest tests/test_microbiome_api.py -q

测的是「错了会静默出错」的地方：方向（富集 vs 缺失）、FDR 单调性、
网络对称性与节点映射、以及非法输入的报错方式。
"""
from __future__ import annotations

import math

import numpy as np
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _toy():
    """两组各 12 例、30 个特征：A 组前 5 个特征富集 6 倍，其余相同。"""
    rng = np.random.default_rng(20261123)
    p, n = 30, 24
    counts = rng.negative_binomial(8, 0.15, size=(p, n)).astype(float) + 1.0
    counts[:5, :12] *= 6.0
    samples = [f"S{i:02d}" for i in range(n)]
    groups = {s: ("A" if i < 12 else "B") for i, s in enumerate(samples)}
    ids = [f"OTU{i + 1:03d}" for i in range(p)]
    taxa = [f"Bacteria;Firmicutes;Genus{i}" if i < 10 else f"Bacteria;Bacteroidetes;Genus{i}" for i in range(p)]
    return {
        "samples": samples, "ids": ids, "groups": groups, "taxa": taxa,
        "mat": counts.tolist(),
    }


def test_status_lists_methods():
    r = client.get("/api/microbiome/status")
    assert r.status_code == 200
    data = r.json()
    assert data["ok"] is True
    ids = {m["id"] for m in data["methods"]}
    assert {"spieceasi_mb", "linda"} <= ids


def test_linda_finds_planted_signal():
    payload = _toy()
    payload.update({"reference": "B", "minPrev": 0.1, "minRel": 1e-5})
    r = client.post("/api/microbiome/linda", json=payload)
    assert r.status_code == 200
    data = r.json()
    assert data["ok"] is True, data
    rows = data["rows"]
    assert data["reference"] == "B"
    # 富集发生在 A 组，参照 B → 前 5 个特征的 log2FC 应为正且显著
    top = sorted(rows, key=lambda x: -x["log2fc"])[:5]
    assert all(x["group"] == "A" for x in top)
    assert all(x["log2fc"] > 1.5 for x in top), [round(x["log2fc"], 2) for x in top]
    assert all(x["q"] < 0.01 for x in top), [x["q"] for x in top]
    # q 必须 ≥ p（BH 只会放大）
    assert all(x["q"] + 1e-12 >= x["p"] for x in rows)
    assert all(0 <= x["q"] <= 1 for x in rows)
    assert data["n_features_tested"] <= 30


def test_linda_reference_switch_flips_sign():
    payload = _toy()
    a = client.post("/api/microbiome/linda", json={**payload, "reference": "B"}).json()
    b = client.post("/api/microbiome/linda", json={**payload, "reference": "A"}).json()
    fa = {r["id"]: r["log2fc"] for r in a["rows"] if r["group"] == "A"}
    fb = {r["id"]: r["log2fc"] for r in b["rows"] if r["group"] == "B"}
    shared = set(fa) & set(fb)
    assert shared
    for k in list(shared)[:5]:
        assert math.isclose(fa[k], -fb[k], rel_tol=0.05, abs_tol=0.05), (k, fa[k], fb[k])


def test_network_shape_and_symmetry():
    payload = _toy()
    r = client.post("/api/microbiome/network", json={**payload, "topN": 15, "subsamples": 6, "threshold": 0.6})
    assert r.status_code == 200
    data = r.json()
    assert data["ok"] is True, data
    nodes, edges = data["nodes"], data["edges"]
    assert 3 <= len(nodes) <= 15
    assert all("index" in n and "degree" in n for n in nodes)
    # 边必须是无向且不重复、不含自环
    seen = set()
    for e in edges:
        assert e["a"] != e["b"]
        key = (min(e["a"], e["b"]), max(e["a"], e["b"]))
        assert key not in seen
        seen.add(key)
        assert -1 <= e["weight"] <= 1
        assert 0 <= e["stability"] <= 1
    # 度数要能和边对上
    deg = {i: 0 for i in range(len(nodes))}
    for e in edges:
        deg[e["a"]] += 1
        deg[e["b"]] += 1
    assert [n["degree"] for n in nodes] == [deg[i] for i in range(len(nodes))]
    assert data["method"].startswith("SPIEC-EASI-MB")


def test_network_rejects_bad_matrix():
    payload = _toy()
    bad = {**payload, "mat": payload["mat"][:-1]}   # 少一行 → 形状不符
    r = client.post("/api/microbiome/network", json=bad)
    assert r.status_code == 200
    data = r.json()
    assert data["ok"] is False
    assert "不一致" in data["error"]


def test_linda_single_group_reports_error():
    payload = _toy()
    payload["groups"] = {s: "A" for s in payload["samples"]}
    r = client.post("/api/microbiome/linda", json=payload)
    assert r.status_code == 200
    data = r.json()
    assert data["ok"] is False
    assert "2 个分组" in data["error"]


def test_negative_counts_rejected():
    payload = _toy()
    mat = [row[:] for row in payload["mat"]]
    mat[0][0] = -1
    r = client.post("/api/microbiome/linda", json={**payload, "mat": mat})
    assert r.status_code == 200
    assert r.json()["ok"] is False
    assert "负数" in r.json()["error"]
