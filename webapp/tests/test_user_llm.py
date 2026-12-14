"""用户自带大模型 Key：加密落库、不回传明文、按用户隔离、平台设置只许管理员改。"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import pytest

_TMP = Path(tempfile.mkdtemp(prefix="kunai_userllm_test_"))
os.environ["KUNAI_VAR_DIR"] = str(_TMP)
os.environ["KUNAI_SANDBOX"] = "local"
os.environ.pop("KUNAI_REQUIRE_LOGIN", None)
os.environ.pop("KUNAI_ADMIN_USERS", None)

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

_acc.ACCOUNTS_DIR = _TMP / "accounts"
_acc.DB_PATH = _TMP / "accounts" / "account.db"
_acc._PHONE_SALT = None

from app import agent_store as _store  # noqa: E402

_store.AGENT_DIR = _TMP / "agent"
_store.DB_PATH = _TMP / "agent" / "agent.db"
_store.WORKSPACE_ROOT = _TMP / "agent" / "workspaces"

from app import agent_llm, user_llm  # noqa: E402
from app.main import create_app  # noqa: E402

KEY = "sk-test-1234567890abcdWXYZ"


@pytest.fixture(scope="module")
def client():
    from _isolation import isolate

    isolate(_TMP)
    _acc.init_db()
    return TestClient(create_app())


def _reg(client, phone):
    r = provision(client, json={"phone": phone, "password": "kunai123"})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["token"]}, r.json()["user"]["id"]


def test_save_encrypts_and_hides_key(client):
    h, uid = _reg(client, "13600000001")
    r = client.post("/api/my/llm", json={"provider": "deepseek", "api_key": KEY,
                                        "model": "deepseek-flash"}, headers=h)
    assert r.status_code == 200, r.text
    body = r.text
    assert KEY not in body, "接口不能回传明文 Key"
    cfg = r.json()["configs"][0]
    assert cfg["key_hint"] == "****WXYZ" and cfg["active"]
    with _acc._conn() as conn:
        enc = conn.execute("SELECT key_enc FROM user_llm WHERE user_id=?", (uid,)).fetchone()[0]
    assert KEY not in enc, "库里不能存明文"
    assert user_llm.active_config(uid)["key"] == KEY
    assert user_llm.has_own_key(uid)


def test_agent_llm_prefers_own_key(client):
    _, uid = _reg(client, "13600000002")
    user_llm.save(uid, "openai", KEY, model="gpt-x")
    e = agent_llm.effective(uid)
    assert e["own"] and e["key"] == KEY and e["model"] == "gpt-x"
    assert not agent_llm.effective(0)["own"]


def test_keys_are_per_user(client):
    h1, u1 = _reg(client, "13600000003")
    h2, u2 = _reg(client, "13600000004")
    client.post("/api/my/llm", json={"provider": "zhipu", "api_key": KEY}, headers=h1)
    assert user_llm.has_own_key(u1) and not user_llm.has_own_key(u2)
    assert client.get("/api/my/llm", headers=h2).json()["configs"] == []


def test_deactivate_and_delete(client):
    h, uid = _reg(client, "13600000005")
    client.post("/api/my/llm", json={"provider": "moonshot", "api_key": KEY}, headers=h)
    client.post("/api/my/llm/active", json={"provider": None}, headers=h)
    assert not user_llm.has_own_key(uid), "停用后回到平台 Key，照常扣额度"
    client.delete("/api/my/llm/moonshot", headers=h)
    assert client.get("/api/my/llm", headers=h).json()["configs"] == []


def test_tampered_blob_does_not_use_platform_key(client):
    _, uid = _reg(client, "13600000006")
    user_llm.save(uid, "deepseek", KEY)
    with _acc._conn() as conn:
        conn.execute("UPDATE user_llm SET key_enc='AAAA' || substr(key_enc,5) WHERE user_id=?", (uid,))
        conn.commit()
    from kunai_std.llm.vault import KeyProtectionError
    with pytest.raises(KeyProtectionError):
        agent_llm.effective(uid)


def test_requires_login(client):
    bare = TestClient(create_app())
    assert bare.get("/api/my/llm").status_code == 401


def test_platform_settings_admin_only(client):
    h, uid = _reg(client, "13600000007")
    r = client.post("/api/chat/settings", json={"api_key": "x"}, headers=h)
    assert r.status_code == 403, "普通用户不能改全平台的模型 Key"
    _acc.set_role(uid, "admin")
    r = client.post("/api/chat/settings", json={"model": "deepseek-flash"}, headers=h)
    assert r.status_code == 200


def test_providers_cover_cn_and_intl(client):
    from app import llm_providers

    ids = {p["id"] for p in llm_providers.list_providers()}
    assert {"deepseek", "dashscope", "zhipu", "openai", "gemini", "anthropic", "openrouter"} <= ids
