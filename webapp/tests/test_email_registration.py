"""独立账号库和本地测试信箱，覆盖开放注册、限流、退款、预算与旧会话。"""
import re
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import accounts, billing, llm_costing, membership, registration, rewards, security
from app.api.account import admin, router


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(accounts, "ACCOUNTS_DIR", tmp_path)
    monkeypatch.setattr(accounts, "DB_PATH", tmp_path / "account.db")
    monkeypatch.setattr(accounts, "_PHONE_SALT", None)
    monkeypatch.setenv("KUNAI_SECURITY", "strict")
    monkeypatch.setenv("KUNAI_REQUIRE_LOGIN", "1")
    monkeypatch.delenv("KUNAI_ADMIN_USERS", raising=False)
    accounts.init_db()
    rewards.init_db()
    billing.init_db()
    registration.save(registration.Settings(mode="open"), "", 0)
    app = FastAPI()
    app.middleware("http")(security.guard)
    app.include_router(router)
    app.include_router(admin)
    with TestClient(app, client=("127.0.0.1", 12345)) as browser:
        yield browser


def request_code(client, address, purpose="register", invite="", answer="ABCDE"):
    with patch.object(registration.secrets, "choice", side_effect=[*"ABCDE", *(["#12406a"] * 5)]):
        challenge = client.get("/api/account/captcha").json()
    assert challenge["image"].startswith("data:image/png;base64,")
    return client.post("/api/account/email-code", json={
        "email": address, "challenge": challenge["challenge"], "answer": answer,
        "purpose": purpose, "invite": invite})


def payload(client, email="person@example.test", purpose="register", invite=""):
    response = request_code(client, email, purpose, invite)
    assert response.json() == {"ok": True}
    msg = max((accounts.ACCOUNTS_DIR / "test-mail").glob("*.txt")).read_text(encoding="utf8")
    assert email in msg
    return {"email": email, "password": "fixture-password", "accepted": True, "invite": invite,
            "code": re.search(r"\d{6}", msg).group()}


def test_registration_reset_and_session(client):
    assert client.get("/api/account/signup-policy").json()["allow_self_signup"]
    data = payload(client)
    assert client.post("/api/account/register", json={**data, "phone": "13800001111"}).status_code == 400
    assert client.post("/api/account/register", json={**data, "accepted": False}).status_code == 400
    assert client.post("/api/account/reset-password", json=data).status_code == 400
    result = client.post("/api/account/register", json=data).json()
    assert result["user"]["role"] == "user" and result["user"]["compute"] == 300
    accounts.ensure_admin_seed()
    assert client.get("/api/admin/signup").status_code == 403
    assert client.post("/api/account/register", json=data).status_code == 400
    assert request_code(client, data["email"], "reset").status_code == 429
    with accounts._conn() as conn:
        conn.execute("UPDATE signup_events SET at=at-61")
    reset = payload(client, data["email"], "reset")
    reset["password"] = "new-fixture-password"
    assert client.post("/api/account/reset-password", json=reset).status_code == 200
    assert accounts.resolve_session(result["token"]) is None
    assert client.post("/api/account/login", json=data).status_code == 400
    assert client.post("/api/account/login", json=reset).status_code == 200
    assert client.post("/api/account/reset-password", json=reset).status_code == 400


def test_limits_and_expiry(client):
    email = "sample@example.test"
    assert request_code(client, email, answer="").status_code == 400
    data = payload(client, email)
    for _ in range(5):
        assert client.post("/api/account/register", json={**data, "code": "x"}).status_code == 400
    assert client.post("/api/account/register", json=data).status_code == 400
    expired = payload(client, "other@example.test")
    with accounts._conn() as conn:
        conn.execute("UPDATE signup_codes SET expires=0")
    assert client.post("/api/account/register", json=expired).status_code == 400
    registration.save(registration.Settings(mode="open", daily_mail=2), "", 0)
    assert request_code(client, "another@example.test").status_code == 429
    registration.save(registration.Settings(mode="closed"), "", 0)
    assert client.post("/api/account/register", json=data).status_code == 403
    assert not accounts.list_users()


def test_invite_first_payment_refund_and_trial_expiry(client):
    host = accounts.create_user("13800000001", "host", "fixture-password")
    invite = rewards.create_invite(host["id"])["code"]
    registration.save(registration.Settings(mode="invite", per_hour=1), "", host["id"])
    assert request_code(client, "person@example.test").status_code == 400
    data = payload(client, invite=invite)
    result = client.post("/api/account/register", json=data).json()
    uid = result["user"]["id"]
    assert accounts.get_user(host["id"])["compute"] == host["compute"]
    assert request_code(client, "again@example.test", invite=invite).status_code == 429
    membership.charge(uid, 100, "test")
    membership.recharge(uid, 50, host["id"], paid=0)
    assert membership.balance(uid)["trial"] == 200
    membership.recharge(uid, 100, host["id"], paid=10)
    membership.recharge(uid, 100, host["id"], paid=10)
    assert accounts.get_user(host["id"])["compute"] == host["compute"] + rewards.INVITE_BONUS_INVITER
    with accounts._conn() as conn:
        conn.execute("UPDATE signup_trials SET expires=0")
        order = conn.execute("SELECT id FROM orders WHERE amount>0 ORDER BY id LIMIT 1").fetchone()
    assert membership.balance(uid)["points"] == 250 + rewards.INVITE_BONUS_INVITEE
    billing.refund(order[0])
    assert accounts.get_user(uid)["compute"] == 150
    assert accounts.get_user(host["id"])["compute"] == host["compute"]


def test_reserve_before_trial_calls(client, monkeypatch):
    registration.save(registration.Settings(mode="open", daily_yuan=0.05), "", 0)
    uid = client.post("/api/account/register", json=payload(client)).json()["user"]["id"]
    monkeypatch.setenv("KUNAI_LLM_MONTHLY_BUDGET_YUAN", "10")
    monkeypatch.setenv("KUNAI_LLM_MAX_CALL_YUAN", "1")
    monkeypatch.setenv("KUNAI_LLM_PRICES_JSON",
                       '{"demo":{"input_yuan_per_million":100,"output_yuan_per_million":100}}')

    def reserve():
        return llm_costing.reserve_call(uid, "demo", "https://example.invalid", own_key=False,
                                        input_bytes=200, max_output_tokens=100)

    with ThreadPoolExecutor(2) as pool:
        calls = [pool.submit(reserve) for _ in range(2)]
    assert sum(isinstance(c.exception(), llm_costing.LLMUsageLimit) for c in calls) == 1
    held = next(c.result() for c in calls if not c.exception())
    llm_costing.cancel_call(held)
    assert registration.dashboard()["trial_cost"] == 0
    llm_costing.settle_call(reserve(), 10, 20)
    assert registration.dashboard()["trial_cost"] == pytest.approx(0.003)
    assert rewards.entitlements(uid)["model_calls"] == 2
    assert rewards.entitlements(uid)["gpu_hours"] == 0


def test_smtp_admin_and_blocklist(client):
    accounts.create_user("13800000001", "host", "fixture-password")
    assert client.post("/api/account/login", json={
        "phone": "13800000001", "password": "fixture-password"}).status_code == 200
    cfg = client.get("/api/admin/signup").json()["config"]
    cfg.update(transport="smtp", sender="team@example.org")
    assert client.post("/api/admin/signup", json={"config": cfg, "password": "test-only"}).status_code == 200
    assert "test-only" not in client.get("/api/admin/signup").text
    assert request_code(client, "new@sub.mailinator.com").status_code == 400
    with patch("app.registration.smtplib.SMTP_SSL") as smtp:
        assert client.post("/api/admin/signup/test", json={"email": "test@example.org"}).status_code == 200
        smtp.return_value.__enter__.return_value.send_message.assert_called_once()
        assert request_code(client, "new@example.org").status_code == 200
    assert registration.dashboard()["mail_cost"] == 0.004


def test_registration_invites_and_mail_delivery(client):
    owner = accounts.create_user("13800000001", "host", "fixture-password")
    email = "guest@example.test"
    admin_code = rewards.create_invite(owner["id"], role="admin")["code"]
    assert request_code(client, email, invite=admin_code).status_code == 400
    assert request_code(client, "a..b@example.test").status_code == 400
    assert registration.dashboard()["requests"] == 0
    bundle = rewards.create_invite(owner["id"], compute=40, model_quota=2)["code"]
    data = payload(client, email, invite=bundle)
    user = client.post("/api/account/register", json=data).json()["user"]
    assert user["role"] == "user"
    assert membership.balance(user["id"])["points"] == 340
    assert rewards.entitlements(user["id"])["model_calls"] == 5
    assert request_code(client, "other@example.test", invite=bundle).status_code == 400
    assert accounts.get_user(owner["id"])["compute"] == owner["compute"]
    with patch("app.registration._deliver", side_effect=OSError):
        failed = request_code(client, "failed@example.test")
    assert failed.status_code == 503
    with accounts._conn() as conn:
        assert not conn.execute("SELECT 1 FROM signup_codes").fetchone()
