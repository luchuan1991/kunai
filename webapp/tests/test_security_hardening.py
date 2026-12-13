"""安全加固：沙箱环境白名单、工作区边界、SSRF 拦截、凭据查看留痕。

这几条都是「默认就该成立」的不变量，任何一条失效都不报错、只静默泄漏，
所以必须由测试钉住，而不是靠 code review。
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

import pytest

_TMP = Path(tempfile.mkdtemp(prefix="kunai_sec_test_"))
os.environ["KUNAI_VAR_DIR"] = str(_TMP)
os.environ["KUNAI_SANDBOX"] = "local"
os.environ.pop("KUNAI_REQUIRE_LOGIN", None)

WEBAPP = Path(__file__).resolve().parent.parent
if str(WEBAPP) not in sys.path:
    sys.path.insert(0, str(WEBAPP))

from _isolation import provision
from fastapi.testclient import TestClient  # noqa: E402

from app import config as _cfg  # noqa: E402

_cfg.VAR_DIR = _TMP
_cfg.UPLOADS_DIR = _TMP / "uploads"
_cfg.ANALYSIS_DIR = _TMP / "analysis"
_cfg.PROJECTS_DIR = _TMP / "projects"

from app import accounts as _acc  # noqa: E402
from app import gpu_nodes, sandbox  # noqa: E402
from app.main import create_app  # noqa: E402
from app.repro import link_parser  # noqa: E402


# ---------------------------------------------------------------------------
# 沙箱：不给密钥，不越界
# ---------------------------------------------------------------------------
def test_env_never_inherits_secrets(monkeypatch):
    monkeypatch.setenv("KUNAI_LLM_KEY", "leak-me")
    monkeypatch.setenv("KUNAI_DB_DSN", "postgres://leak")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-leak")
    monkeypatch.setenv("SOME_SESSION", "sess-leak")
    monkeypatch.setenv("MPLBACKEND", "Agg")
    env = sandbox.safe_env({"HOME": "C:/w"})
    assert "KUNAI_LLM_KEY" not in env and "KUNAI_DB_DSN" not in env
    assert "OPENAI_API_KEY" not in env and "SOME_SESSION" not in env
    # 白名单外的普通变量也不继承；只有显式传入的才在
    assert env.get("HOME") == "C:/w"


def test_policy_env_cannot_smuggle_secrets(monkeypatch, tmp_path):
    ws = tmp_path / "ws"
    ws.mkdir()
    drv = sandbox.LocalSubprocessSandbox(ws)
    pol = sandbox.SandboxPolicy(env={"KUNAI_TOKEN": "x", "OK_VAR": "1"}, timeout=20)
    res = drv.run([sys.executable, "-c",
                   "import os;print(repr(os.getenv('KUNAI_TOKEN')),os.getenv('OK_VAR'))"],
                  policy=pol)
    assert "x" not in res.stdout
    assert "OK_VAR" in res.stdout or "1" in res.stdout


def test_cwd_cannot_escape_workspace(tmp_path):
    ws = tmp_path / "ws"
    ws.mkdir()
    sibling = tmp_path / "ws-evil"
    sibling.mkdir()
    drv = sandbox.LocalSubprocessSandbox(ws)
    # 前缀相同但不在工作区内：老实现用 startswith 会放行
    with pytest.raises(sandbox.SandboxError):
        drv.run([sys.executable, "-c", "print(1)"], cwd=sibling, timeout=10)
    # 正常子目录仍然可用
    sub = ws / "out"
    sub.mkdir()
    assert drv.run([sys.executable, "-c", "print('ok')"], cwd=sub,
                   timeout=20).stdout.strip() == "ok"


def test_args_cannot_reach_outside_workspace(tmp_path):
    ws = tmp_path / "ws"
    ws.mkdir()
    outside = tmp_path / "repo"
    outside.mkdir()
    drv = sandbox.LocalSubprocessSandbox(ws)
    # git -C 仓库路径 能把平台源码改掉；参数里出现外部绝对路径一律拒绝
    with pytest.raises(sandbox.SandboxError):
        drv.run(["git", "-C", str(outside), "status"], timeout=10)
    inner = ws / "data.csv"
    inner.write_text("a,b\n", encoding="utf-8")
    res = drv.run([sys.executable, "-c",
                   "import sys;print(open(sys.argv[1]).read())", str(inner)], timeout=20)
    assert res.returncode == 0 and "a,b" in res.stdout


# ---------------------------------------------------------------------------
# 抓取：SSRF
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("url", [
    "http://127.0.0.1:8011/api/admin/console/integrations",
    "http://localhost/admin",
    "http://169.254.169.254/latest/meta-data/",
    "http://10.0.0.5/x",
    "http://192.168.1.1/",
    "file:///etc/passwd",
    "ftp://example.com/a",
])
def test_fetch_blocks_internal_targets(url):
    ok, why = link_parser.check_url(url)
    assert not ok and why
    body, err = link_parser.fetch(url, max_bytes=16)
    assert body is None and err


def test_redirect_to_internal_is_blocked(monkeypatch):
    import urllib.error

    handler = link_parser._GuardedRedirect()  # noqa: SLF001
    with pytest.raises(urllib.error.URLError):
        handler.redirect_request(None, None, 302, "Found", {}, "http://169.254.169.254/x")


# ---------------------------------------------------------------------------
# 管理员查看凭据必须留痕
# ---------------------------------------------------------------------------
@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("KUNAI_AUDIT_DIR", str(tmp_path / "audit"))
    from _isolation import isolate

    isolate(tmp_path)
    gpu_nodes.init_db()
    return TestClient(create_app()), tmp_path / "audit"


def _reg(client, phone):
    r = provision(client, json={"phone": phone, "password": "kunai123"})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["token"]}, r.json()["user"]["id"]


def test_reveal_is_audited_without_value(client):
    c, audit_dir = client
    h_admin, admin_id = _reg(c, "13800000001")
    _acc.set_role(admin_id, "admin")
    h_user, uid = _reg(c, "13800000002")
    c.post("/api/my/llm", json={"provider": "deepseek", "api_key": "sk-audit-SECRET99"},
           headers=h_user)

    r = c.get(f"/api/admin/console/reveal/llm?uid={uid}&provider=deepseek", headers=h_admin)
    assert r.status_code == 200
    files = list(audit_dir.glob("*.jsonl"))
    assert files, "查看明文必须写审计"
    text = files[0].read_text(encoding="utf-8")
    events = [json.loads(x) for x in text.splitlines() if x.strip()]
    views = [e for e in events if e.get("event") == "credential_view"]
    assert views and views[-1]["detail"]["provider"] == "deepseek"
    assert "sk-audit-SECRET99" not in text, "日志里不能出现凭据值"
