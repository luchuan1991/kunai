"""工作区写入边界：智能体只能改副本，平台本身与密钥永远不进工作区。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

WEBAPP = Path(__file__).resolve().parent.parent
if str(WEBAPP) not in sys.path:
    sys.path.insert(0, str(WEBAPP))

from app import agent_store, sandbox, workspace_io  # noqa: E402


@pytest.fixture()
def repo(tmp_path, monkeypatch):
    """搭一个迷你仓库：skills/ 可复制，webapp/ 与 var/ 不可复制。"""
    root = tmp_path / "repo"
    (root / "skills" / "demo" / "scripts").mkdir(parents=True)
    (root / "skills" / "demo" / "SKILL.md").write_text("# demo\n", encoding="utf-8")
    (root / "skills" / "demo" / "scripts" / "run.py").write_text("print('hi')\n",
                                                                 encoding="utf-8")
    (root / "skills" / "demo" / ".env").write_text("TOKEN=leak\n", encoding="utf-8")
    (root / "skills" / "demo" / "secret.key").write_text("k", encoding="utf-8")
    (root / "webapp" / "app").mkdir(parents=True)
    (root / "webapp" / "app" / "main.py").write_text("# platform\n", encoding="utf-8")
    (root / "var").mkdir()
    (root / "var" / "accounts.db").write_text("db", encoding="utf-8")

    monkeypatch.setattr(agent_store, "REPO_ROOT", root)
    monkeypatch.setattr(agent_store, "AGENT_DIR", tmp_path / "agent")
    monkeypatch.setattr(agent_store, "WORKSPACE_ROOT", tmp_path / "agent" / "workspaces")
    return root


def test_copy_skill_into_workspace_then_edit_copy_only(repo):
    out = workspace_io.copy_to_workspace("t1", "skills/demo")
    ws = agent_store.workspace("t1")
    assert "demo/scripts/run.py" in out["copied"]
    copy = ws / "demo" / "scripts" / "run.py"
    copy.write_text("print('changed')\n", encoding="utf-8")
    # 原件不动：改的只是副本
    assert (repo / "skills" / "demo" / "scripts" / "run.py").read_text(
        encoding="utf-8") == "print('hi')\n"


def test_sensitive_files_are_skipped_in_dir_copy(repo):
    out = workspace_io.copy_to_workspace("t2", "skills/demo")
    assert not any(p.endswith(".env") or p.endswith(".key") for p in out["copied"])


def test_single_sensitive_file_is_rejected(repo):
    with pytest.raises(workspace_io.WorkspaceError):
        workspace_io.copy_to_workspace("t3", "skills/demo/secret.key")


@pytest.mark.parametrize("src", ["webapp/app/main.py", "var/accounts.db", "../outside.txt"])
def test_platform_and_data_cannot_be_copied(repo, src):
    (repo.parent / "outside.txt").write_text("x", encoding="utf-8")
    with pytest.raises(workspace_io.WorkspaceError):
        workspace_io.copy_to_workspace("t4", src)


def test_dest_cannot_escape_workspace(repo):
    with pytest.raises(workspace_io.WorkspaceError):
        workspace_io.copy_to_workspace("t5", "skills/demo/SKILL.md", "../../webapp/app/main.py")
    with pytest.raises(workspace_io.WorkspaceError):
        workspace_io.copy_to_workspace("t5", "skills/demo/SKILL.md",
                                       str(repo / "webapp" / "app" / "x.py"))


def test_auto_driver_reports_real_backend(monkeypatch, tmp_path):
    """auto 模式没有 Docker 时回退本地，但状态里必须写明是本地，不能假装隔离。"""
    monkeypatch.setenv("KUNAI_SANDBOX", "auto")
    monkeypatch.setattr(sandbox.DockerSandbox, "available",
                        lambda self: (False, "未找到 docker"))
    drv = sandbox.make_driver(tmp_path)
    assert drv.backend == "local-subprocess"
    st = sandbox.driver_status()
    assert st["configured"] == "auto" and st["kind"] == "local-subprocess"
    assert "回退" in st["detail"]


def test_explicit_docker_still_fails_loudly(monkeypatch, tmp_path):
    monkeypatch.setattr(sandbox.DockerSandbox, "available",
                        lambda self: (False, "未找到 docker"))
    with pytest.raises(sandbox.SandboxError):
        sandbox.make_driver(tmp_path, "docker")


def test_auto_prefers_docker_when_available(monkeypatch, tmp_path):
    monkeypatch.setattr(sandbox.DockerSandbox, "available", lambda self: (True, "ok"))
    assert sandbox.make_driver(tmp_path, "auto").backend == "docker"
    os.environ.pop("KUNAI_SANDBOX_FORCE", None)
