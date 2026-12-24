"""No live provider, account, or runtime data is used by these tests."""
import io
import json
import os
import time
import urllib.error

import pytest
from fastapi.testclient import TestClient
from _isolation import fresh, provision  # noqa: F401

FAKE = "dummy-provider-token-A495Z9"
BASE = "https://test.invalid/v1"


@pytest.fixture
def cfg(fresh, monkeypatch):
    from app import llm_config
    for name in ("MODEL", "BASE_URL", "PROVIDER", "API_KEY"):
        monkeypatch.delenv("KUNAI_LLM_" + name, raising=False)
    monkeypatch.setattr(llm_config, "SETTINGS", fresh / "llm_settings.json")
    monkeypatch.setenv("KUNAI_AUDIT_DIR", str(fresh / "audit"))
    if os.name != "nt":
        from kunai_std.llm import vault
        vault.atomic_write(fresh / "master", os.urandom(32))
        monkeypatch.setenv("KUNAI_LLM_MASTER_FILE", str(fresh / "master"))
    return llm_config


@pytest.mark.parametrize("provider", ["codex", "deepseek", "dashscope"])
def test_settings_migration_and_binding(cfg, provider):
    from kunai_std.llm import vault
    cfg.SETTINGS.write_text(json.dumps({"api_key": FAKE, "base_url": BASE, "provider": provider}))
    assert cfg.public()["has_key"]
    stored = cfg.SETTINGS.read_text()
    assert FAKE not in stored and "api_key" not in stored
    assert FAKE[-4:] not in str(cfg.public()) and "path" not in cfg.public()
    cfg.save({"model": "demo"})
    assert cfg.connection()["api_key"] == FAKE
    with pytest.raises(ValueError):
        cfg.save({"base_url": "https://other.invalid/v1"})
    cfg.SETTINGS.write_text(stored.replace("test.invalid", "changed.invalid"))
    with pytest.raises(vault.KeyProtectionError):
        cfg.connection()


def test_model_tiers_gpt_costs_more_than_deepseek(monkeypatch):
    """分档倍率：DeepSeek 明显便宜，GPT 系每步消耗更高（按实际单价拉开档次）。"""
    from app import user_model
    monkeypatch.delenv("KUNAI_LLM_PRICE_MULTIPLIER_JSON", raising=False)
    monkeypatch.delenv("KUNAI_LLM_PRICES_JSON", raising=False)
    flash = user_model.factor("deepseek-flash")
    pro = user_model.factor("deepseek-v4-pro")
    sol = user_model.factor("gpt-6.1-sol")
    astra = user_model.factor("gpt-6.3-astra")
    assert flash < pro < sol < astra

    def step(model):  # 研究任务每步基础 2 积分（见 agent_runner._charge）
        return max(1, int(round(2 * user_model.factor(model))))

    assert step("deepseek-flash") == 1 and step("deepseek-v4-pro") <= 2
    assert step("gpt-6.1-sol") >= 3 and step("gpt-6.2-sol") >= 4 and step("gpt-6.3-astra") >= 6


def test_provider_choices_follow_platform(cfg):
    from app import user_model
    cfg.save({"provider": "dashscope", "base_url": BASE, "model": "demo", "api_key": FAKE})
    ids = {m["id"] for m in user_model.choices()}
    assert {"demo", "qwen-plus"} <= ids
    assert not any(m.startswith("gpt-") for m in ids)
    cfg.save({"provider": "deepseek", "api_key": FAKE, "model": "deepseek-flash"})
    assert "qwen-plus" not in {m["id"] for m in user_model.choices()}


def test_env_key_bound_and_seal_failure(cfg, monkeypatch):
    from kunai_std.llm import vault
    monkeypatch.setenv("KUNAI_LLM_API_KEY", FAKE)
    assert not cfg.public()["has_key"]
    monkeypatch.setenv("KUNAI_LLM_BASE_URL", BASE)
    cfg.save({"model": "demo"})
    assert FAKE not in cfg.SETTINGS.read_text()
    with pytest.raises(ValueError):
        cfg.save({"base_url": "https://other.invalid"})
    def fail(*args):
        raise vault.KeyProtectionError()
    monkeypatch.setattr(vault, "seal", fail)
    with pytest.raises(vault.KeyProtectionError):
        cfg.save({"api_key": FAKE})
    assert FAKE not in cfg.SETTINGS.read_text()


def test_legacy_personal_key_and_admin_access(cfg, monkeypatch):
    from app import accounts, audit_log, secretbox, user_llm
    from app.main import create_app
    from kunai_std.llm import vault

    c = TestClient(create_app())
    admin, admin_id = login(c, "13600000990")
    accounts.set_role(admin_id, "admin")
    user, uid = login(c, "13600000991")
    old = os.urandom(32)
    path = accounts.ACCOUNTS_DIR / "llm.key"
    path.write_bytes(old)
    with accounts._conn() as conn:
        conn.execute("INSERT INTO user_llm VALUES(?,?,?,?,?,?,1,0)",
                     (uid, "deepseek", BASE, "demo", secretbox.encrypt(old, uid, FAKE), FAKE[-4:]))
    user_llm.init_db()
    user_llm.init_db()
    assert old not in path.read_bytes()
    assert user_llm.active_config(uid)["key"] == FAKE
    assert FAKE not in c.get("/api/my/llm", headers=user).text
    with pytest.raises(ValueError):
        user_llm.save(uid, "deepseek", base_url="https://other.invalid")
    url = f"/api/admin/console/reveal/llm?uid={uid}&provider=deepseek"
    assert c.get(url, headers=user).status_code == 403
    r = c.get(url, headers=admin)
    assert r.json()["key"] == FAKE and "no-store" in r.headers["Cache-Control"]
    monkeypatch.setattr(audit_log, "record", lambda *a, **kw: {"ok": False})
    denied = c.get(url, headers=admin)
    assert denied.status_code == 503 and FAKE not in denied.text
    with accounts._conn() as conn:
        conn.execute("UPDATE user_llm SET base_url='https://changed.invalid'")
    with pytest.raises(vault.KeyProtectionError):
        user_llm.active_config(uid)


def login(c, phone):
    result = provision(c, json={"phone": phone, "password": "test-user-126"})
    assert result.status_code == 200
    return {"Authorization": "Bearer " + result.json()["token"]}, result.json()["user"]["id"]


def test_desktop_vip_and_expiry(cfg, monkeypatch):
    from app import accounts, membership, agent_llm
    from app.main import create_app
    from kunai_std.llm import vault

    cfg.save({"provider": "deepseek", "api_key": FAKE, "base_url": BASE, "model": "demo"})
    monkeypatch.setenv("KUNAI_LLM_MONTHLY_BUDGET_YUAN", "10")
    monkeypatch.setenv("KUNAI_LLM_MAX_CALL_YUAN", "1")
    monkeypatch.setenv("KUNAI_LLM_PRICES_JSON",
                       '{"demo":{"input_yuan_per_million":1,"output_yuan_per_million":1}}')
    c = TestClient(create_app())
    h, uid = login(c, "13600000992")
    membership.open_card(uid, "month", 1)
    with accounts._conn() as conn:
        conn.execute("UPDATE grants SET used=amount WHERE user_id=?", (uid,))
        conn.execute("UPDATE users SET compute=0 WHERE id=?", (uid,))
    seen = []
    def mock_service(req, timeout):
        assert req.full_url == BASE + "/chat/completions"
        assert req.get_header("Authorization") == "Bearer " + FAKE
        seen.append(req.full_url)
        if json.loads(req.data).get("stream"):
            return io.BytesIO(b'data: {"choices":[{"delta":{"content":"VIP_OK"}}]}\n\ndata: [DONE]\n\n')
        return io.BytesIO(b'{"choices":[{"message":{"content":"VIP_OK"}}]}')
    monkeypatch.setattr(vault, "open_model", mock_service)
    assert c.get("/api/my/llm", headers=h).json()["vip_ai"]
    assert c.get("/api/agent/env", headers=h).json()["llm"]["vip_ai"]
    body = {"model": "demo", "messages": [{"role": "user", "content": "hello"}]}
    r = c.post("/api/chat/stream", headers=h, json=body)
    assert "VIP_OK" in r.text and FAKE not in r.text
    assert agent_llm.chat("hello", user_id=uid)[0] == "VIP_OK"
    with accounts._conn() as conn:
        conn.execute("UPDATE grants SET expires_at=? WHERE user_id=?", (time.time(), uid))
    assert not c.get("/api/my/llm", headers=h).json()["vip_ai"]
    assert c.post("/api/chat/stream", headers=h, json=body).status_code == 402
    assert len(seen) == 2
    r = c.post("/api/my/llm", json={"api_key": FAKE}, headers=h)
    assert r.status_code == 422 and FAKE not in r.text


def test_platform_keeps_several_providers(cfg):
    other = "dummy-provider-token-B771Q2"
    cfg.save({"provider": "deepseek", "base_url": BASE, "model": "demo", "api_key": FAKE})
    cfg.save_profile("openai", {"base_url": "https://intl.invalid/v1", "model": "m2", "api_key": other})
    assert cfg.public()["provider"] == "deepseek" and cfg.connection()["api_key"] == FAKE
    rows = cfg.saved_list()
    assert rows["deepseek"]["active"] and rows["openai"]["has_key"] and not rows["openai"]["active"]
    stored = cfg.SETTINGS.read_text()
    assert FAKE not in stored and other not in stored
    assert cfg.credentials("openai")["api_key"] == other
    cfg.activate("openai")
    assert cfg.connection()["api_key"] == other and cfg.connection()["base_url"] == "https://intl.invalid/v1"
    assert cfg.credentials("deepseek")["api_key"] == FAKE
    cfg.activate("deepseek")
    assert cfg.connection()["api_key"] == FAKE
    with pytest.raises(ValueError):
        cfg.remove("deepseek")
    cfg.remove("openai")
    assert "openai" not in cfg.saved_list()
    with pytest.raises(ValueError):
        cfg.activate("openai")


def test_platform_key_api_is_admin_only(cfg):
    from app import accounts
    from app.main import create_app

    c = TestClient(create_app())
    admin, admin_id = login(c, "13600000993")
    accounts.set_role(admin_id, "admin")
    user, _ = login(c, "13600000994")
    assert c.get("/api/chat/platform/keys", headers=user).status_code == 403
    body = {"api_key": FAKE, "base_url": BASE, "model": "demo"}
    assert c.post("/api/chat/platform/keys/deepseek", headers=user, json=body).status_code == 403
    r = c.post("/api/chat/platform/keys/deepseek", headers=admin, json={**body, "activate": True})
    assert r.status_code == 200 and FAKE not in r.text
    r = c.post("/api/chat/platform/keys/anthropic", headers=admin,
               json={"api_key": FAKE, "model": "demo"})
    assert r.status_code == 200 and FAKE not in r.text
    rows = {p["id"]: p for p in c.get("/api/chat/platform/keys", headers=admin).json()["providers"]}
    assert rows["deepseek"]["active"] and rows["anthropic"]["has_key"] and not rows["anthropic"]["active"]
    assert rows["anthropic"]["region"] == "intl" and rows["deepseek"]["region"] == "cn"
    assert c.post("/api/chat/platform/keys/nope", headers=admin, json=body).status_code == 404
    assert c.post("/api/chat/platform/keys/anthropic/activate", headers=user).status_code == 403
    r = c.post("/api/chat/platform/keys/anthropic/activate", headers=admin)
    assert r.json()["current"]["provider"] == "anthropic"
    assert c.delete("/api/chat/platform/keys/anthropic", headers=admin).status_code == 400
    assert c.delete("/api/chat/platform/keys/deepseek", headers=user).status_code == 403
    assert c.delete("/api/chat/platform/keys/deepseek", headers=admin).status_code == 200


def test_per_user_cap_then_points(cfg, monkeypatch):
    from app import accounts, llm_costing, membership
    from app.main import create_app

    monkeypatch.setenv("KUNAI_LLM_MONTHLY_BUDGET_YUAN", "100")
    monkeypatch.setenv("KUNAI_LLM_MAX_CALL_YUAN", "5")
    monkeypatch.setenv("KUNAI_LLM_PRICES_JSON",
                       '{"demo":{"input_yuan_per_million":0,"output_yuan_per_million":1000000}}')
    c = TestClient(create_app())
    _, uid = login(c, "13600000993")
    membership.open_card(uid, "month", 1)
    assert llm_costing.user_cap(uid)["cap_yuan"] == membership.CARDS["month"]["ai_yuan"]
    with accounts._conn() as conn:
        conn.execute("UPDATE users SET compute=0 WHERE id=?", (uid,))
    llm_costing.set_user_cap(uid, 2, 1)
    call = lambda: llm_costing.reserve_call(uid, "demo", BASE, own_key=False,
                                            input_bytes=0, max_output_tokens=1)
    first = call()                      # 预估 ¥1，在 ¥2 上限内，不扣积分
    assert first["points"] == 0
    llm_costing.settle_call(first, 0, 1)
    llm_costing.settle_call(call(), 0, 1)
    with pytest.raises(llm_costing.LLMUsageLimit):
        call()                          # 上限用完、积分为 0 时拒绝
    accounts.add_compute(uid, 1000, "adjust", "test", "test")
    over = call()
    assert over["points"] == membership.LLM_POINTS_PER_YUAN
    llm_costing.cancel_call(over)       # 调用失败退回积分
    assert membership.balance(uid)["points"] == 1000
    assert llm_costing.set_user_cap(uid, None, 1)["override_yuan"] is None


def test_stream_errors_hide_provider_response(cfg, monkeypatch):
    from app.api import chat
    from kunai_std.llm import vault

    def reject(*a, **kw):
        raise urllib.error.HTTPError(BASE, 401, FAKE, {}, io.BytesIO(FAKE.encode()))
    monkeypatch.setattr(vault, "open_model", reject)
    for fn in (chat._iter_completion, chat._iter_anthropic):
        message = b"".join(fn({}, BASE, FAKE)).decode()
        assert "401" in message and FAKE not in message
    for address in ("http://example.invalid", "https://user:pwd@example.invalid", BASE + "?key=value"):
        with pytest.raises(ValueError):
            vault.endpoint(address)
    assert vault.endpoint("http://127.0.0.1:8080/v1")
    assert vault._NoRedirect().redirect_request(None, None, 302, "", {}, BASE) is None


def test_compute_and_release(cfg, tmp_path, monkeypatch):
    from packages.medcompute.config import ComputeConfig
    from packages.medprotect.build import audit
    path = tmp_path / "compute.json"
    monkeypatch.setenv("DEEPSEEK_API_KEY", FAKE)
    ComputeConfig().save(path)
    ComputeConfig.load(path).save()
    assert "key_enc" not in path.read_text() and FAKE not in path.read_text()
    ComputeConfig(llm={"provider": "custom", "custom": {"api_key": FAKE, "base_url": BASE}}).save(path)
    assert FAKE not in path.read_text() and ComputeConfig.load(path).llm["custom"]["api_key"] == FAKE
    package = tmp_path / "stage"
    package.mkdir()
    (package / "Kunai.exe").write_bytes(("sk-" + FAKE).encode("utf-16le"))
    report = audit(package)
    assert not report["passed"] and FAKE not in str(report)
    (package / "Kunai.exe").write_bytes(b"mock")
    assert audit(package)["passed"]
    (package / "llm.key").write_bytes(b"mock")
    assert not audit(package)["passed"]
