"""环境自检测试。"""

from fastapi.testclient import TestClient

from app.env_check import run_env_check
from app.main import app

client = TestClient(app)


def test_env_check_items_nonempty():
    report = run_env_check()
    assert "items" in report
    assert len(report["items"]) >= 6
    for item in report["items"]:
        assert item["status"] in ("ok", "warn", "error")
        assert item["name"]
        assert "detail" in item
    # 必须包含核心检测项
    names = {i["name"] for i in report["items"]}
    assert {"python", "core_deps", "optional_deps", "port", "dirs"} <= names


def test_env_check_api():
    resp = client.get("/api/env/check")
    assert resp.status_code == 200
    data = resp.json()
    assert "items" in data and data["items"]
    assert "summary" in data
    assert set(data["summary"]) == {"ok", "warn", "error"}
