"""课题项目管理（P1）服务与 API 测试。

覆盖：CRUD / 状态机非法迁移拦截 / 阶段挂载 / run mount / 进度汇总 /
路径安全（id 拒绝目录穿越）/ skill 挂载指令生成。
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.projects import ProjectStore

# 业务逻辑测试，用匿名请求；鉴权中间件由 test_security.py 覆盖（见 conftest._security_mode）
KUNAI_TEST_SECURITY = "off"

client = TestClient(app)


@pytest.fixture()
def store(tmp_path, monkeypatch):
    """把课题存储目录隔离到临时目录，避免污染真实 var/projects。"""
    monkeypatch.setattr("app.projects.PROJECTS_DIR", tmp_path / "projects")
    return ProjectStore()


def _create(store: ProjectStore, name: str = "某肿瘤预后预测模型研究") -> dict:
    return store.create({
        "name": name,
        "goal": "构建并验证 1 年生存预测模型",
        "cohort": {"description": "回顾性队列", "n": 300, "source": "去标识化临床表"},
        "members": [{"name": "张三", "role": "PI"}, {"name": "李四", "role": "统计"}],
    })


# ---------------------------------------------------------------------------
# CRUD
# ---------------------------------------------------------------------------
def test_create_and_get(store):
    p = _create(store)
    assert p["id"].startswith("prj_")
    assert p["status"] == "preparation"
    assert p["schema"] == "kunai.project.v1"
    got = store.get(p["id"])
    assert got["name"] == "某肿瘤预后预测模型研究"
    assert got["members"][0]["role"] == "PI"


def test_create_requires_name(store):
    with pytest.raises(ValueError):
        store.create({"name": "   "})


def test_list_summary(store):
    _create(store, "课题 A")
    _create(store, "课题 B")
    items = store.list()
    assert len(items) == 2
    # 摘要不应包含全量 stages
    assert all("stages" not in it for it in items)
    assert all(it["progress"] == 0.0 for it in items)


def test_update_fields(store):
    p = _create(store)
    updated = store.update(p["id"], {"name": "新名称", "goal": "新目标", "status": "data_preparation"})
    assert updated["name"] == "新名称"
    assert updated["status"] == "data_preparation"


def test_delete(store):
    p = _create(store)
    store.delete(p["id"])
    with pytest.raises(LookupError):
        store.get(p["id"])


def test_get_missing(store):
    with pytest.raises(LookupError):
        store.get("prj_000000000000")


# ---------------------------------------------------------------------------
# 状态机：非法迁移拦截
# ---------------------------------------------------------------------------
def test_project_illegal_transition_blocked(store):
    p = _create(store)  # preparation
    # preparation -> analyzing 非法（中间必须经过 data_preparation）
    with pytest.raises(ValueError):
        store.update(p["id"], {"status": "analyzing"})
    # completed 是终态
    p2 = _create(store, "课题终态")
    store.update(p2["id"], {"status": "cancelled"})
    with pytest.raises(ValueError):
        store.update(p2["id"], {"status": "writing"})


def test_stage_illegal_transition_blocked(store):
    p = _create(store)
    p = store.add_stage(p["id"], {"name": "统计分析", "order": 1})
    sid = p["stages"][0]["id"]
    # pending -> done 非法（必须经过 running）
    with pytest.raises(ValueError):
        store.update_stage(p["id"], sid, {"status": "done"})
    store.update_stage(p["id"], sid, {"status": "running"})
    store.update_stage(p["id"], sid, {"status": "done"})
    # done 只允许复位到 pending（重跑），其余迁移非法（如 done -> skipped）
    with pytest.raises(ValueError):
        store.update_stage(p["id"], sid, {"status": "skipped"})
    # skipped 仍为终态：不可再迁移
    p2 = _create(store, "课题B")
    p2 = store.add_stage(p2["id"], {"name": "跳过阶段", "order": 1})
    sid2 = p2["stages"][0]["id"]
    store.update_stage(p2["id"], sid2, {"status": "skipped"})
    with pytest.raises(ValueError):
        store.update_stage(p2["id"], sid2, {"status": "pending"})


# ---------------------------------------------------------------------------
# 阶段挂载 + run mount + 进度
# ---------------------------------------------------------------------------
def test_add_stage_with_analysis_mount(store):
    p = _create(store)
    p = store.add_stage(p["id"], {
        "name": "统计分析", "order": 1,
        "mounts": [{"kind": "analysis", "task_id": "logistic", "file_id": "abc123", "params": {"outcome": "label"}}],
    })
    mount = p["stages"][0]["mounts"][0]
    assert mount["kind"] == "analysis"
    assert mount["run_id"] is None


def test_invalid_mount_kind_rejected(store):
    p = _create(store)
    with pytest.raises(ValueError):
        store.add_stage(p["id"], {"name": "x", "mounts": [{"kind": "bogus"}]})


def test_invalid_task_id_rejected(store):
    p = _create(store)
    with pytest.raises(ValueError):
        store.add_stage(p["id"], {"name": "x", "mounts": [{"kind": "analysis", "task_id": "nope", "file_id": "abc123"}]})


def test_run_analysis_mount(store, monkeypatch):
    p = _create(store)
    p = store.add_stage(p["id"], {
        "name": "统计分析", "order": 1,
        "mounts": [{"kind": "analysis", "task_id": "logistic", "file_id": "abc123", "params": {"outcome": "label"}}],
    })
    sid = p["stages"][0]["id"]

    captured: dict = {}

    def fake_run_analysis(file_id, task_id, params, actor="local"):
        captured.update({"file_id": file_id, "task_id": task_id, "params": params, "actor": actor})
        return {"task_id": "run0001", "status": "completed", "artifacts": []}

    monkeypatch.setattr("app.projects.run_analysis", fake_run_analysis)

    manifest = store.run_analysis_mount(p["id"], sid, mount_index=0)
    assert manifest["task_id"] == "run0001"
    assert captured["actor"] == "project"
    assert captured["task_id"] == "logistic"

    # 阶段 done、挂载回写 run_id、进度推进
    project = store.get(p["id"])
    stage = project["stages"][0]
    assert stage["status"] == "done"
    assert stage["mounts"][0]["run_id"] == "run0001"
    assert "var/analysis/run0001" in stage["outputs"]

    prog = store.progress(p["id"])
    assert prog["done"] == 1
    assert prog["total"] == 1
    assert prog["ratio"] == 1.0
    assert prog["runs"][0]["run_id"] == "run0001"


def test_run_analysis_mount_rerun_done_and_failed(store, monkeypatch):
    """done 阶段与 failed 阶段均可重跑（done/failed → pending → running → done）。"""
    p = _create(store)
    p = store.add_stage(p["id"], {
        "name": "统计分析", "order": 1,
        "mounts": [{"kind": "analysis", "task_id": "logistic", "file_id": "abc123", "params": {"outcome": "label"}}],
    })
    sid = p["stages"][0]["id"]

    run_counter = {"n": 0}

    def fake_run_analysis(file_id, task_id, params, actor="local"):
        run_counter["n"] += 1
        return {"task_id": f"run{run_counter['n']:04d}", "status": "completed", "artifacts": []}

    monkeypatch.setattr("app.projects.run_analysis", fake_run_analysis)

    # 首次运行 → done（run_id=run0001）
    store.run_analysis_mount(p["id"], sid, mount_index=0)
    assert store.get(p["id"])["stages"][0]["status"] == "done"

    # done 阶段重跑：不抛 409，run_id 更新为 run0002，阶段仍 done
    manifest = store.run_analysis_mount(p["id"], sid, mount_index=0)
    assert manifest["task_id"] == "run0002"
    stage = store.get(p["id"])["stages"][0]
    assert stage["status"] == "done"
    assert stage["mounts"][0]["run_id"] == "run0002"

    # 模拟失败：failed 阶段可重跑（先让运行抛错 → failed，再重跑 → done）
    def fail_then_run(file_id, task_id, params, actor="local"):
        raise RuntimeError("模拟运行失败")

    monkeypatch.setattr("app.projects.run_analysis", fail_then_run)
    with pytest.raises(RuntimeError):
        store.run_analysis_mount(p["id"], sid, mount_index=0)
    assert store.get(p["id"])["stages"][0]["status"] == "failed"

    monkeypatch.setattr("app.projects.run_analysis", fake_run_analysis)
    store.run_analysis_mount(p["id"], sid, mount_index=0)
    stage = store.get(p["id"])["stages"][0]
    assert stage["status"] == "done"


def test_stage_done_allows_reset_to_pending(store):
    """done 状态白名单迁移新增 pending 入口（供重跑复位）。"""
    p = _create(store)
    p = store.add_stage(p["id"], {"name": "统计分析", "order": 1})
    sid = p["stages"][0]["id"]
    store.update_stage(p["id"], sid, {"status": "running"})
    store.update_stage(p["id"], sid, {"status": "done"})
    # done → pending 现在合法
    store.update_stage(p["id"], sid, {"status": "pending"})
    assert store.get(p["id"])["stages"][0]["status"] == "pending"


def test_run_skill_mount_rejected(store):
    p = _create(store)
    p = store.add_stage(p["id"], {
        "name": "论文写作", "order": 1,
        "mounts": [{"kind": "skill", "skill_path": "kunai/clinical-research-manuscript-writing"}],
    })
    sid = p["stages"][0]["id"]
    with pytest.raises(ValueError):
        store.run_analysis_mount(p["id"], sid, mount_index=0)


def test_skill_command(store):
    # 2026-11-23 技能库整合：原 clinical-research-{stats,manuscript,topic,...}-workbench
    # 已合并为 skills/clinical-research-workbench（旧目录在 _archive/skills_backup_20261123/）。
    p = _create(store)
    p = store.add_stage(p["id"], {
        "name": "论文写作", "order": 1,
        "mounts": [{"kind": "skill", "skill_path": "kunai/clinical-research-workbench"}],
    })
    sid = p["stages"][0]["id"]
    cmd = store.skill_command(p["id"], sid, mount_index=0, goal="做基线表")
    assert cmd["skill_path"] == "kunai/clinical-research-workbench"
    assert cmd["command"].startswith("/")
    assert cmd["deep_link"].startswith("workbuddy://")


# ---------------------------------------------------------------------------
# 路径安全：id 拒绝目录穿越
# ---------------------------------------------------------------------------
def test_project_id_traversal_blocked(store):
    with pytest.raises(LookupError):
        store.get("../config.yaml")
    with pytest.raises(LookupError):
        store.get("prj_../../etc/passwd")


def test_stage_id_traversal_blocked(store):
    p = _create(store)
    with pytest.raises(LookupError):
        store.update_stage(p["id"], "../config.yaml", {"status": "done"})


# ---------------------------------------------------------------------------
# API 冒烟
# ---------------------------------------------------------------------------
def test_api_create_list_get(tmp_path, monkeypatch):
    monkeypatch.setattr("app.projects.PROJECTS_DIR", tmp_path / "projects")
    resp = client.post("/api/projects", json={"name": "课题 API", "goal": "g"})
    assert resp.status_code == 201
    pid = resp.json()["project"]["id"]

    lst = client.get("/api/projects")
    assert lst.status_code == 200
    assert lst.json()["total"] == 1

    detail = client.get(f"/api/projects/{pid}")
    assert detail.status_code == 200
    assert detail.json()["progress"]["total"] == 0


def test_api_project_status_transition_409(tmp_path, monkeypatch):
    monkeypatch.setattr("app.projects.PROJECTS_DIR", tmp_path / "projects")
    resp = client.post("/api/projects", json={"name": "x"})
    pid = resp.json()["project"]["id"]
    resp2 = client.patch(f"/api/projects/{pid}", json={"status": "analyzing"})
    assert resp2.status_code == 409
