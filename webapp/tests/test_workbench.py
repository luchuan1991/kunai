"""分析工作台 API 冒烟测试。

运行：cd webapp && python -m pytest tests/test_workbench.py -v
覆盖：示例数据 -> 上传 -> 预览 -> 任务列表(12) -> 运行（受开关约束）-> 产物下载。
"""

from fastapi.testclient import TestClient

from app.config import ALLOW_SCRIPT_EXECUTION, STATIC_DIR
from app.main import app

# 业务逻辑测试，用匿名请求；鉴权中间件由 test_security.py 覆盖（见 conftest._security_mode）
KUNAI_TEST_SECURITY = "off"

client = TestClient(app)
SAMPLE = STATIC_DIR / "sample" / "demo_clinical.csv"


def _upload() -> dict:
    with open(SAMPLE, "rb") as fh:
        content = fh.read()
    resp = client.post(
        "/api/workbench/upload",
        files={"file": ("demo_clinical.csv", content, "text/csv")},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_sample_endpoint():
    resp = client.get("/api/workbench/sample")
    assert resp.status_code == 200
    assert "text/csv" in (resp.headers.get("content-type") or "")


def test_sample_named_endpoint():
    resp = client.get("/api/workbench/sample/demo_clinical.csv")
    assert resp.status_code == 200
    assert "text/csv" in (resp.headers.get("content-type") or "")
    manifest = client.get("/api/workbench/sample/manifest.json")
    assert manifest.status_code == 200
    assert manifest.json()["schema"] == "kunai.sample.v1"


def test_sample_named_traversal_blocked():
    assert client.get("/api/workbench/sample/../config.yaml").status_code == 404
    assert client.get("/api/workbench/sample/..%2F..%2Fconfig.yaml").status_code == 404
    assert client.get("/api/workbench/sample/nonexistent.csv").status_code == 404


def test_upload_preview():
    data = _upload()
    assert data["ok"] is True
    assert data["rows"] == 200
    assert len(data["columns"]) == 17
    by_name = {c["name"]: c for c in data["columns"]}
    assert by_name["age"]["dtype"] == "numeric"
    assert by_name["sex"]["dtype"] == "categorical"
    assert by_name["group"]["n_unique"] == 2
    # 增强列 treatment（0/1 数值，与 group 同源）
    assert by_name["treatment"]["dtype"] == "numeric"
    assert by_name["treatment"]["n_unique"] == 2
    assert len(data["preview_rows"]) == 10


def test_list_tasks():
    resp = client.get("/api/workbench/tasks")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 17
    ids = {t["id"] for t in data["tasks"]}
    for expected in ("table1", "km", "cox", "psm", "logistic", "subgroup",
                     "ml_feature_select", "ml_model", "ml_evaluate", "ml_interpretability"):
        assert expected in ids
    for expected in ("tcm_freq", "tcm_property", "tcm_effect", "tcm_assoc", "tcm_cluster"):
        assert expected in ids
    assert sum(1 for t in data["tasks"] if t["track"] == "stat") == 8
    assert sum(1 for t in data["tasks"] if t["track"] == "ml") == 4
    assert sum(1 for t in data["tasks"] if t["track"] == "tcm") == 5


def test_param_validation_422():
    import pytest
    from fastapi import HTTPException

    from app.analysis_registry import get_task
    from app.analysis_service import _validate_params

    data = _upload()
    task = get_task("table1")

    # 缺必填 group_col
    with pytest.raises(HTTPException) as ei:
        _validate_params(data["file_id"], task, {"continuous_cols": ["age"]})
    assert ei.value.status_code == 422

    # group_col 传高基数数值列 -> 类型不符
    with pytest.raises(HTTPException) as ei2:
        _validate_params(data["file_id"], task, {"group_col": "age"})
    assert ei2.value.status_code == 422

    # 合法参数不抛错
    _validate_params(data["file_id"], task,
                     {"group_col": "group", "continuous_cols": ["age", "bmi"]})


def test_run_respects_execution_switch():
    data = _upload()
    resp = client.post(
        "/api/workbench/run",
        json={
            "file_id": data["file_id"],
            "task_id": "table1",
            "params": {
                "group_col": "group",
                "continuous_cols": ["age", "bmi"],
                "categorical_cols": ["sex"],
            },
        },
    )
    if not ALLOW_SCRIPT_EXECUTION:
        assert resp.status_code == 403
    else:
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["status"] == "completed"
        names = [a["name"] for a in body["artifacts"]]
        assert any(n.endswith(".xlsx") for n in names)
        assert any(n.endswith(".png") for n in names)
        art = body["artifacts"][0]
        dl = client.get(f"/api/workbench/artifact/{body['task_id']}/{art['name']}")
        assert dl.status_code == 200


def test_artifact_404():
    resp = client.get("/api/workbench/artifact/nonexistent/foo.png")
    assert resp.status_code == 404


def test_resolve_artifact_blocks_traversal():
    from app.analysis_artifacts import resolve_artifact

    assert resolve_artifact("abc", "../config.yaml") is None
    assert resolve_artifact("abc", "..\\config.yaml") is None
    assert resolve_artifact("abc", "sub/../../etc/passwd") is None
