"""多角色协作 / 人在回路 / 成功经验记忆的回归测试。

不登录：本地模式允许匿名任务（user_id=0），这样测试不依赖“第一个注册是管理员”
这类全局顺序，也不会污染真实账号库。
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

import pytest

_TMP = Path(tempfile.mkdtemp(prefix="kunai_collab_test_"))
os.environ["KUNAI_VAR_DIR"] = str(_TMP)
os.environ["KUNAI_SANDBOX"] = "local"
os.environ.pop("KUNAI_REQUIRE_LOGIN", None)
os.environ.pop("KUNAI_ADMIN_USERS", None)
os.environ["KUNAI_AGENT_MEMORY"] = "true"
os.environ["KUNAI_AGENT_COLLAB"] = "true"
os.environ["KUNAI_AGENT_INTERACTIVE"] = "false"

WEBAPP = Path(__file__).resolve().parent.parent
if str(WEBAPP) not in sys.path:
    sys.path.insert(0, str(WEBAPP))

from app import config as _cfg  # noqa: E402

_cfg.VAR_DIR = _TMP
_cfg.UPLOADS_DIR = _TMP / "uploads"
_cfg.ANALYSIS_DIR = _TMP / "analysis"
_cfg.PROJECTS_DIR = _TMP / "projects"

from app import agent_store as _store  # noqa: E402

_store.AGENT_DIR = _TMP / "agent"
_store.DB_PATH = _TMP / "agent" / "agent.db"
_store.WORKSPACE_ROOT = _TMP / "agent" / "workspaces"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import create_app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    _store.init_db()
    return TestClient(create_app())


def _wait(client, tid, want=("done", "failed", "paused"), limit=180, skip_waiting=False):
    d = None
    for _ in range(limit):
        d = client.get(f"/api/agent/tasks/{tid}").json()
        status = d["task"]["status"]
        if status in want or (not skip_waiting and status == "waiting"):
            return d
        time.sleep(0.5)
    return d


def test_roles_endpoint(client):
    d = client.get("/api/agent/roles").json()
    assert d["ok"] and d["enabled"] is True
    ids = {r["id"] for r in d["roles"]}
    assert ids == {"planner", "coder", "executor"}
    for role in d["roles"]:
        assert role["duty"] and role["inputs"] and role["outputs"] and role["must_not"]


def test_memory_roundtrip_and_role_bias():
    from app import agent_memory

    agent_memory.init_db()
    mid = agent_memory.remember(
        user_id=0, task_id="unit", role="coder", phase="coder",
        goal="血透通路失功统计分析与图", step_name="编写执行规格：绘制期刊标准图",
        tool="figure", summary="dpi=300", payload={"params": {"dpi": 300}},
    )
    rows = agent_memory.retrieve("血透通路 统计 图", user_id=0, role="coder", tool="figure")
    assert rows and rows[0]["id"] == mid
    assert rows[0]["score"] > 0
    assert any(m["id"] == mid for m in agent_memory.list_memories(user_id=0))


def test_collab_task_has_roles_and_handoffs(client):
    r = client.post("/api/agent/tasks", json={"prompt": "做统计分析", "mode": "collab"})
    assert r.status_code == 200, r.text
    tid = r.json()["task"]["id"]
    d = _wait(client, tid)
    assert d["task"]["status"] == "done", (d["task"]["status"], d["task"]["error"])

    steps = d["steps"]
    roles = {s.get("role") for s in steps}
    assert {"planner", "coder", "executor"} <= roles, roles
    assert any(s["kind"] == "code" and s["status"] == "ok" for s in steps)
    # 每次交接都要有 from/to；executor 的结果要交回 planner。
    ho = [s.get("handoff") for s in steps if isinstance(s.get("handoff"), dict)]
    assert any(h.get("from") == "planner" and h.get("to") == "coder" for h in ho)
    assert any(h.get("from") == "coder" and h.get("to") == "executor" for h in ho)
    assert any(h.get("from") == "executor" and h.get("to") == "planner" for h in ho)

    collab = d["collaboration"]
    assert collab["enabled"] is True
    assert len(collab["roles"]) == 3
    assert collab["handoffs"]
    assert d["task"]["compute_spent"] == sum(s.get("compute") or 0 for s in steps)


def test_interactive_feedback_replans_and_resumes(client):
    r = client.post("/api/agent/tasks", json={
        "prompt": "做统计分析与图", "mode": "collab", "interactive": True})
    assert r.status_code == 200, r.text
    tid = r.json()["task"]["id"]

    d = _wait(client, tid, want=("waiting", "failed", "paused"))
    assert d["task"]["status"] == "waiting", (d["task"]["status"], d["task"]["error"])
    assert any(s["kind"] == "need_input" for s in d["steps"])

    fb = client.post(f"/api/agent/tasks/{tid}/feedback", json={
        "message": "先只做统计，不要图", "action": "replan", "auto_resume": True})
    assert fb.status_code == 200, fb.text
    assert fb.json()["feedback"]["status"] == "pending"

    d = _wait(client, tid, want=("done", "failed", "paused"), skip_waiting=True)
    assert d["task"]["status"] == "done", (d["task"]["status"], d["task"]["error"])
    assert any(s["kind"] == "plan" and "修订" in s["name"] for s in d["steps"])
    # 被跳过的计划步骤不会再生成 code/executor 步骤，但计划里必须留痕。
    plan_fig = [s for s in d["task"]["plan"]["steps"] if "绘制期刊标准图" in s["name"]]
    assert plan_fig and plan_fig[0]["status"] == "skipped"
    assert not [s for s in d["steps"] if "绘制期刊标准图" in s["name"]]
    # 等待确认步骤必须收口，不能永远 running。
    need = [s for s in d["steps"] if s["kind"] == "need_input"]
    assert need and need[0]["status"] == "ok"
    assert d["task"]["plan"]["revisions"][-1]["feedback"] == "先只做统计，不要图"


def test_memories_api_lists_success(client):
    d = client.get("/api/agent/memories?limit=20").json()
    assert d["ok"] and d["stats"]["count"] >= 1
    assert any(m["role"] in ("coder", "executor", "workflow") for m in d["items"])
    assert all("payload" in m for m in d["items"])


def test_loop_mode_is_unchanged(client):
    """旧模式仍走原分支：没有 coder 步骤，但产物与步骤协议不变。"""
    r = client.post("/api/agent/tasks", json={"prompt": "做统计分析", "mode": "loop"})
    tid = r.json()["task"]["id"]
    d = _wait(client, tid)
    assert d["task"]["status"] == "done"
    assert not any(s["kind"] == "code" for s in d["steps"])
    assert any(a["name"] == "stats_result.json" for a in d["artifacts"])
