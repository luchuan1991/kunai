"""可追溯复现（provenance）与数据流图测试。"""

import json
import uuid
from pathlib import Path

import pandas as pd

from app.config import ANALYSIS_DIR, PROVENANCE_SCHEMA
from app.provenance import (
    build_flow_graph,
    build_provenance,
    data_fingerprint,
    read_provenance,
    sha256_file,
    write_provenance,
)


def test_sha256_file(tmp_path):
    p = tmp_path / "a.txt"
    p.write_bytes(b"hello kunai")
    assert sha256_file(p) == sha256_file(p)
    assert len(sha256_file(p)) == 64


def test_data_fingerprint_deterministic(tmp_path):
    df = pd.DataFrame({"a": [1, 2, 3], "b": [4.0, 5.0, 6.0]})
    p = tmp_path / "x.csv"
    df.to_csv(p, index=False)
    f1 = data_fingerprint(p, df)
    f2 = data_fingerprint(p, df)
    assert f1 == f2
    assert len(f1) == 64


def test_build_provenance_and_graph(tmp_path):
    df = pd.DataFrame({"age": [50, 60, 70], "group": ["A", "B", "A"]})
    inp = tmp_path / "demo.csv"
    df.to_csv(inp, index=False)
    out_dir = tmp_path / "run"
    out_dir.mkdir()
    (out_dir / "roc_curve.png").write_bytes(b"fake-png-bytes")

    manifest = {"status": "completed",
                "artifacts": [{"name": "roc_curve.png", "kind": "image", "size": 14}]}
    spec = {"task_id": "logistic", "input_path": str(inp),
            "params": {"outcome": "group", "features": ["age"]},
            "out_dir": str(out_dir), "actor": "local"}

    prov = build_provenance(spec, manifest, df=df)
    assert prov["schema"] == PROVENANCE_SCHEMA
    assert prov["task_id"] == "logistic"
    assert prov["input"]["columns"] == ["age", "group"]
    assert prov["input"]["fingerprint"]
    assert prov["method"]["adapter"] == "run_logistic"
    assert prov["artifacts"][0]["sha256"] == sha256_file(out_dir / "roc_curve.png")

    graph = build_flow_graph(prov)
    node_ids = {n["id"] for n in graph["nodes"]}
    assert "input" in node_ids and "task" in node_ids
    assert "artifact:roc_curve.png" in node_ids
    for link in graph["links"]:
        assert link["source"] in node_ids
        assert link["target"] in node_ids


def test_write_and_read_provenance(tmp_path):
    out_dir = tmp_path / "run"
    out_dir.mkdir()
    snapshot = {"schema": PROVENANCE_SCHEMA, "run_id": out_dir.name}
    write_provenance(snapshot, out_dir)
    assert (out_dir / "provenance.json").is_file()
    loaded = json.loads((out_dir / "provenance.json").read_text(encoding="utf-8"))
    assert loaded["schema"] == PROVENANCE_SCHEMA


def test_provenance_never_stores_raw_data(tmp_path):
    df = pd.DataFrame({"age": [50, 60, 70], "note": ["患者A", "患者B", "患者C"]})
    inp = tmp_path / "d.csv"
    df.to_csv(inp, index=False)
    out_dir = tmp_path / "r"
    out_dir.mkdir()
    manifest = {"status": "completed", "artifacts": []}
    spec = {"task_id": "descriptive", "input_path": str(inp), "params": {},
            "out_dir": str(out_dir)}
    prov = build_provenance(spec, manifest, df=df)
    text = json.dumps(prov, ensure_ascii=False)
    # 原始单元格值不得出现
    assert "患者A" not in text
    # 数值也不要"整串搜索"：时间戳 2026-11-27T01:50:09 里就含 "50"，
    # 早先按子串断言会在每分钟的第 50 秒随机失败。改为断言 input 只留元信息。
    block = prov["input"]
    assert set(block) <= {"file_id", "filename", "sha256", "rows", "columns", "fingerprint"}
    assert block["rows"] == 3 and block["columns"] == ["age", "note"]
    assert "data" not in block and "preview" not in block


def test_read_provenance_missing_returns_none():
    assert read_provenance("nonexistent_run_id_xyz") is None
