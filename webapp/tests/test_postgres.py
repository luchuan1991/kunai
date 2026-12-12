"""PostgreSQL 后端联调测试。

需先设置 ``KUNAI_CLINICAL_DB_URL`` 指向可达的 PostgreSQL 实例，否则自动 skip。

用法（本地 Docker 起 PG 后）：:

    POSTGRES_PASSWORD='<强密码>' docker compose -f docker-compose.pg.yml up -d
    export KUNAI_CLINICAL_DB_URL=postgresql://kunai:<强密码>@localhost:5432/kunai_clinical
    export KUNAI_CLINICAL_PRINCIPALS='{"researcher-key":"researcher","clinician-key":"clinician","admin-key":"admin"}'
    pytest tests/test_postgres.py -v
"""

import json
import os

import pytest
from fastapi.testclient import TestClient

from app.main import create_app

pytestmark = pytest.mark.skipif(
    not os.getenv("KUNAI_CLINICAL_DB_URL"),
    reason="未设置 KUNAI_CLINICAL_DB_URL，跳过 PG 联调测试",
)


def _headers(role: str = "researcher") -> dict[str, str]:
    return {
        "X-Kunai-API-Key": f"{role}-key",
        "X-Kunai-Actor": "pg-tester@kunai",
    }


def test_postgres_clinical_flow(monkeypatch):
    """验证 ClinicalStore 在 PostgreSQL 后端下的完整闭环。"""
    monkeypatch.setenv("KUNAI_CLINICAL_PRINCIPALS", json.dumps({
        "researcher-key": "researcher", "clinician-key": "clinician", "admin-key": "admin",
    }))
    client = TestClient(create_app())

    registered = client.post("/api/v1/clinical/models", headers=_headers(), json={
        "name": "PG 联调模型",
        "version": "1.0.0",
        "intended_use": "验证 PostgreSQL 后端下的模型登记与任务闭环。",
        "lifecycle": "validated",
        "evidence_reference": "PG-2026-001",
        "approved_by": "clinical-governance",
        "model_digest": "b" * 64,
        "entrypoint": "clinical_workloads.probe:run",
    })
    assert registered.status_code == 201, registered.text
    model_id = registered.json()["id"]

    created = client.post("/api/v1/clinical/tasks", headers=_headers(), json={
        "case_token": "case_PGtest0001",
        "data_reference": "dicom://deidentified-study/pg-01",
        "model_id": model_id,
        "intent": "clinical_decision_support",
        "compute_target": "cpu_local",
    })
    assert created.status_code == 201, created.text
    task_id = created.json()["id"]

    claim = client.post("/api/v1/clinical/tasks/claim", headers=_headers(), json={
        "worker_id": "pg-worker-01", "allowed_model_ids": [model_id]
    })
    assert claim.status_code == 200
    assert claim.json()["task"]["status"] == "running"

    assert client.post(f"/api/v1/clinical/tasks/{task_id}/transition", headers=_headers(), json={
        "to_status": "awaiting_clinician_review", "note": "pg result ready"
    }).status_code == 200

    completed = client.post(f"/api/v1/clinical/tasks/{task_id}/transition", headers=_headers("clinician"), json={
        "to_status": "completed", "note": "clinician confirmed"
    })
    assert completed.status_code == 200

    audit = client.get("/api/v1/clinical/audit/verify", headers=_headers("admin"))
    assert audit.status_code == 200
    assert audit.json()["valid"] is True
