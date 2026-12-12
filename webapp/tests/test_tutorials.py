"""教学教程服务与 API 测试。

覆盖：列表 12 条 / 单篇含 html+references / 404 / md→HTML XSS 转义 /
manifest 与 registry 一一对应 / 教程文件齐全且编号 = task_id。
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import STATIC_DIR, TUTORIALS_DIR
from app.main import app
from app.tutorials import TutorialService

client = TestClient(app)

EXPECTED_IDS = {
    "descriptive", "table1", "hypothesis", "logistic", "cox", "km", "psm",
    "subgroup", "ml_feature_select", "ml_model", "ml_evaluate", "ml_interpretability",
    "tcm_freq", "tcm_property", "tcm_effect", "tcm_assoc", "tcm_cluster",
}


def test_list_returns_17():
    svc = TutorialService()
    items = svc.list()
    assert len(items) == 17
    ids = {t["task_id"] for t in items}
    assert ids == EXPECTED_IDS
    # stat/ml 示例用 demo_clinical.csv；tcm 示例用 demo_formula_herb.csv
    for t in items:
        expected = "demo_formula_herb.csv" if t["track"] == "tcm" else "demo_clinical.csv"
        assert t["sample"] == expected


def test_get_returns_html_and_references():
    svc = TutorialService()
    tut = svc.get("logistic")
    assert tut["task_id"] == "logistic"
    assert "html" in tut and "<h2>" in tut["html"]
    assert tut["references"], "logistic 应有扩展阅读引用"
    assert tut["references"][0]["course"] == "01-clinical-statistics"
    assert "params" in tut and tut["params"].get("outcome") == "label"


def test_get_unknown_404():
    svc = TutorialService()
    with pytest.raises(LookupError):
        svc.get("nonexistent")


def test_get_traversal_blocked():
    svc = TutorialService()
    with pytest.raises(LookupError):
        svc.get("../config")
    with pytest.raises(LookupError):
        svc.get("a/b")


def test_md_to_html_escapes_xss():
    svc = TutorialService()
    html = svc._md_to_html("## 标题\n\n<script>alert(1)</script>\n\n`<img src=x onerror=1>`\n\n**<b>bold</b>**")
    assert "<script>" not in html
    assert "<img" not in html
    assert "&lt;script&gt;" in html
    assert "&lt;b&gt;bold&lt;/b&gt;" in html


def test_manifest_matches_registry():
    import json

    from app.analysis_registry import list_tasks as registry_list_tasks

    manifest = json.loads((STATIC_DIR / "sample" / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["schema"] == "kunai.sample.v1"
    task_ids = {t["id"] for t in registry_list_tasks()}
    manifest_ids = set(manifest["tasks"].keys())
    assert manifest_ids == task_ids
    for entry in manifest["tasks"].values():
        assert entry["sample"] in ("demo_clinical.csv", "demo_formula_herb.csv")
        assert entry["tutorial"] in task_ids


def test_tutorial_files_complete():
    """17 篇教程文件齐全，且文件名 = task_id。"""
    from app.analysis_registry import list_tasks as registry_list_tasks

    ids = {t["id"] for t in registry_list_tasks()}
    present = {p.stem for p in TUTORIALS_DIR.glob("*.md") if p.name != "README.md"}
    assert ids.issubset(present)
    assert (TUTORIALS_DIR / "README.md").is_file()


# ---------------------------------------------------------------------------
# API 冒烟
# ---------------------------------------------------------------------------
def test_api_list():
    resp = client.get("/api/tutorials")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 17


def test_api_get_logistic():
    resp = client.get("/api/tutorials/logistic")
    assert resp.status_code == 200
    data = resp.json()
    assert "html" in data["tutorial"]
    assert data["tutorial"]["references"]


def test_api_get_404():
    resp = client.get("/api/tutorials/nonexistent")
    assert resp.status_code == 404
