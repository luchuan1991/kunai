"""临床控制平面测试：不使用真实病人数据。含 RBAC 分级断言（角色由服务端按密钥判定）。"""

import json

from fastapi.testclient import TestClient

from app.main import create_app

# 服务端密钥→角色映射：角色由服务端判定，客户端 X-Kunai-Role 头被忽略。
# 业务逻辑测试，用匿名请求；鉴权中间件由 test_security.py 覆盖（见 conftest._security_mode）
KUNAI_TEST_SECURITY = "off"

PRINCIPALS = {
    "researcher-key": "researcher",
    "clinician-key": "clinician",
    "admin-key": "admin",
}


def _headers(role: str = "researcher", *, spoof_role: str | None = None) -> dict[str, str]:
    headers = {
        "X-Kunai-API-Key": f"{role}-key",
        "X-Kunai-Actor": "tester@kunai",
    }
    if spoof_role:
        # 客户端伪造的角色头，服务端必须忽略
        headers["X-Kunai-Role"] = spoof_role
    return headers


def _client(monkeypatch, tmp_path) -> TestClient:
    monkeypatch.setenv("KUNAI_CLINICAL_PRINCIPALS", json.dumps(PRINCIPALS))
    monkeypatch.setenv("KUNAI_CLINICAL_DB_PATH", str(tmp_path / "clinical.sqlite3"))
    return TestClient(create_app())


def test_client_cannot_self_escalate_role(monkeypatch, tmp_path):
    """安全回归：客户端伪造 X-Kunai-Role 头不能提权，角色由密钥决定。"""
    client = _client(monkeypatch, tmp_path)
    # researcher 密钥 + 伪造 admin 头 → 仍是 researcher，列出模型应 403
    resp = client.get("/api/v1/clinical/models", headers=_headers("researcher", spoof_role="admin"))
    assert resp.status_code == 403
    # 真正的 admin 密钥 → 200
    assert client.get("/api/v1/clinical/models", headers=_headers("admin")).status_code == 200


def test_clinical_tasks_are_guarded_and_auditable(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)

    # 未认证 → 401
    assert client.get("/api/v1/clinical/models").status_code == 401

    # researcher 注册模型（研究阶段）→ 201
    registered = client.post("/api/v1/clinical/models", headers=_headers(), json={
        "name": "Demo risk model",
        "version": "1.0.0",
        "intended_use": "辅助评估经过去标识化的研究队列风险。",
        "lifecycle": "validated",
        "evidence_reference": "VAL-2026-001",
        "approved_by": "clinical-governance",
        "model_digest": "a" * 64,
        "entrypoint": "clinical_workloads.probe:run",
    })
    assert registered.status_code == 201
    model_id = registered.json()["id"]

    # RBAC：researcher 不可列出模型清单（管理员专属）
    assert client.get("/api/v1/clinical/models", headers=_headers()).status_code == 403
    assert client.get("/api/v1/clinical/models", headers=_headers("admin")).status_code == 200

    created = client.post("/api/v1/clinical/tasks", headers=_headers(), json={
        "case_token": "case_N9aLk1mP22",
        "data_reference": "dicom://deidentified-study/series-01",
        "model_id": model_id,
        "intent": "clinical_decision_support",
        "compute_target": "gpu_remote",
        "priority": "routine",
    })
    assert created.status_code == 201
    task_id = created.json()["id"]
    assert created.json()["compute_target"] == "gpu_remote"

    claim = client.post("/api/v1/clinical/tasks/claim", headers=_headers(), json={
        "worker_id": "gpu-worker-02", "allowed_model_ids": [model_id]
    })
    assert claim.status_code == 200
    assert claim.json()["task"]["id"] == task_id
    assert claim.json()["task"]["status"] == "running"
    assert client.post(f"/api/v1/clinical/tasks/{task_id}/transition", headers=_headers(), json={
        "to_status": "awaiting_clinician_review", "note": "result ready for review"
    }).status_code == 200

    # RBAC：researcher 不可完成任务（需临床医师复核）
    denied = client.post(f"/api/v1/clinical/tasks/{task_id}/transition", headers=_headers(), json={
        "to_status": "completed", "note": "researcher 试图完成"
    })
    assert denied.status_code == 403

    completed = client.post(f"/api/v1/clinical/tasks/{task_id}/transition", headers=_headers("clinician"), json={
        "to_status": "completed", "note": "clinician confirmed result"
    })
    assert completed.status_code == 200
    assert completed.json()["clinician_reviewer"] == "tester@kunai"

    # RBAC：审计链校验为管理员专属
    assert client.get("/api/v1/clinical/audit/verify", headers=_headers()).status_code == 403
    audit = client.get("/api/v1/clinical/audit/verify", headers=_headers("admin"))
    assert audit.status_code == 200
    assert audit.json()["valid"] is True


def test_clinical_task_rejects_raw_identifier_shape(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)
    invalid = client.post("/api/v1/clinical/tasks", headers=_headers(), json={
        "case_token": "Zhang San 123456",
        "data_reference": "dicom://deidentified-study/series-01",
        "model_id": "mdl_" + "a" * 32,
        "intent": "research",
    })
    assert invalid.status_code == 422
