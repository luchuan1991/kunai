"""手机号短信验证注册、找回密码、阿里云短信通道与登录退出。

本地短信通道与邮件测试信箱同构：验证码写入 webapp/var/accounts/test-sms，
测试只通过接口与本地文件交互，不依赖真实阿里云账号。
"""
import base64
import hashlib
import hmac
import re
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import quote

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import accounts, registration, security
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
    registration.save(registration.Settings(mode="open", sms_signup=True), "", 0)
    app = FastAPI()
    app.middleware("http")(security.guard)
    app.include_router(router)
    app.include_router(admin)
    with TestClient(app, client=("127.0.0.1", 12345)) as browser:
        yield browser


def captcha(client):
    with patch.object(registration.secrets, "choice", side_effect=[*"ABCDE", *(["#12406a"] * 5)]):
        return client.get("/api/account/captcha").json()


def request_sms(client, phone, purpose="register", invite="", answer="ABCDE"):
    challenge = captcha(client)
    return client.post("/api/account/sms-code", json={
        "phone": phone, "challenge": challenge["challenge"], "answer": answer,
        "purpose": purpose, "invite": invite})


def latest_sms(phone):
    folder = accounts.ACCOUNTS_DIR / "test-sms"
    found = [p for p in folder.glob("*.txt") if phone in p.read_text(encoding="utf8")]
    assert found, "本地测试短信没有写入"
    return max(found, key=lambda p: p.stat().st_mtime_ns).read_text(encoding="utf8")


def payload(client, phone="13800001111", purpose="register", invite=""):
    response = request_sms(client, phone, purpose, invite)
    assert response.json() == {"ok": True}
    msg = latest_sms(phone)
    assert "Kunai 本地测试短信" in msg
    return {"phone": phone, "password": "fixture-password", "accepted": True, "invite": invite,
            "code": re.search(r"验证码为 (\d{6})", msg).group(1)}


def test_phone_signup_off_by_default_only_email_open(client):
    # 默认配置下只开放邮箱注册：手机号注册/找回隐藏且接口拒绝
    assert registration.Settings().sms_signup is False
    registration.save(registration.Settings(mode="open"), "", 0)
    policy = client.get("/api/account/signup-policy").json()
    assert policy["allow_self_signup"] is True
    assert policy["phone_signup"] is False and policy["phone_reset"] is False
    assert request_sms(client, "13800008888").status_code == 403
    result = client.post("/api/account/register", json={
        "phone": "13800008888", "password": "fixture-password", "accepted": True, "code": "123456"})
    assert result.status_code == 403
    assert client.post("/api/account/reset-password", json={
        "phone": "13800008888", "password": "new-fixture-password", "code": "123456"}).status_code == 403
    assert not accounts.list_users()


def test_phone_registration_login_and_logout(client):
    policy = client.get("/api/account/signup-policy").json()
    assert policy["phone_signup"] and policy["phone_reset"] and policy["local_sms"]
    assert request_sms(client, "13800001111", answer="").status_code == 400
    assert request_sms(client, "12345").status_code == 400
    data = payload(client)
    assert client.post("/api/account/register", json={**data, "accepted": False}).status_code == 400
    assert client.post("/api/account/register", json={**data, "email": "a@example.test"}).status_code == 400
    result = client.post("/api/account/register", json=data)
    assert result.status_code == 200
    user = result.json()["user"]
    assert user["role"] == "user" and user["compute"] == 300 and user["phone_tail"] == "1111"
    assert client.post("/api/account/register", json=data).status_code == 400
    assert request_sms(client, data["phone"]).status_code == 429
    # 登录态：注册时已写入 cookie；退出后会话失效，再登录可重新进入
    assert client.get("/api/account/me").json()["logged_in"] is True
    assert client.post("/api/account/logout").status_code == 200
    assert client.get("/api/account/me").json()["logged_in"] is False
    assert client.post("/api/account/logout").status_code == 401
    assert client.post("/api/account/login", json={
        "phone": data["phone"], "password": data["password"]}).status_code == 200
    assert client.get("/api/account/me").json()["logged_in"] is True


def test_phone_code_limits_expiry_and_closed_mode(client):
    phone = "13800002222"
    data = payload(client, phone)
    for _ in range(5):
        assert client.post("/api/account/register", json={**data, "code": "x"}).status_code == 400
    assert client.post("/api/account/register", json=data).status_code == 400
    expired = payload(client, "13800003333")
    with accounts._conn() as conn:
        conn.execute("UPDATE signup_codes SET expires=0")
    assert client.post("/api/account/register", json=expired).status_code == 400
    registration.save(registration.Settings(mode="open", sms_signup=True, daily_sms=2), "", 0)
    assert request_sms(client, "13800004444").status_code == 429
    registration.save(registration.Settings(mode="closed", sms_signup=True), "", 0)
    assert client.get("/api/account/signup-policy").json()["phone_signup"] is False
    assert request_sms(client, "13800005555").status_code == 403
    assert not accounts.list_users()


def test_phone_reset_password_and_invite_mode(client):
    phone = "13800006666"
    data = payload(client, phone)
    result = client.post("/api/account/register", json=data).json()
    # 找回密码：验证码重发受 60 秒冷却限制
    assert request_sms(client, phone, "reset").status_code == 429
    with accounts._conn() as conn:
        conn.execute("UPDATE signup_events SET at=at-61")
    reset = payload(client, phone, "reset")
    reset["password"] = "new-fixture-password"
    assert client.post("/api/account/reset-password", json=reset).status_code == 200
    assert accounts.resolve_session(result["token"]) is None
    assert client.post("/api/account/login", json=data).status_code == 400
    assert client.post("/api/account/login", json=reset).status_code == 200
    assert client.post("/api/account/reset-password", json=reset).status_code == 400

    owner = accounts.create_user("13800000001", "host", "fixture-password")
    invite = accounts.create_invite(owner["id"])["code"]
    registration.save(registration.Settings(mode="invite", sms_signup=True), "", owner["id"])
    assert request_sms(client, "13800007777").status_code == 400
    invited = payload(client, "13800007777", invite=invite)
    assert client.post("/api/account/register", json=invited).status_code == 200


def _expected_signature(params, secret):
    enc = lambda v: quote(str(v), safe="-_.~")
    canonical = "&".join(f"{enc(k)}={enc(params[k])}" for k in sorted(params))
    to_sign = "POST&" + enc("/") + "&" + enc(canonical)
    digest = hmac.new((secret + "&").encode(), to_sign.encode(), hashlib.sha1).digest()
    return base64.b64encode(digest).decode()


def test_aliyun_sms_settings_delivery_and_failure(client, monkeypatch):
    accounts.create_user("13800000001", "host", "fixture-password")
    assert client.post("/api/account/login", json={
        "phone": "13800000001", "password": "fixture-password"}).status_code == 200
    cfg = client.get("/api/admin/signup").json()["config"]
    cfg.update(sms_transport="aliyun", sms_sign_name="国医科研", sms_template_code="SMS_123456",
               sms_access_key_id="LTAI-test-id")
    # 未填 Secret 不能保存
    assert client.post("/api/admin/signup", json={"config": cfg, "password": "x"}).status_code == 400
    saved = client.post("/api/admin/signup", json={
        "config": cfg, "password": "", "sms_password": "test-sms-secret"})
    assert saved.status_code == 200
    stats = client.get("/api/admin/signup")
    assert stats.json()["sms_password_saved"] is True
    assert "test-sms-secret" not in stats.text
    calls = []

    def fake_post(url, data, timeout):
        calls.append((url, dict(data), timeout))
        return SimpleNamespace(status_code=200, content=b'{"Code":"OK"}',
                               json=lambda: {"Code": "OK", "RequestId": "r1"})

    monkeypatch.setattr(registration, "requests", SimpleNamespace(
        post=fake_post, RequestException=registration._SMS_ERRORS[2]))
    assert request_sms(client, "13900001111").status_code == 200
    url, sent, timeout = calls[0]
    assert url == registration.ALIYUN_SMS_ENDPOINT and timeout == (4, 8)
    assert sent["Action"] == "SendSms" and sent["PhoneNumbers"] == "13900001111"
    assert sent["SignName"] == "国医科研" and sent["TemplateCode"] == "SMS_123456"
    assert re.fullmatch(r"\d{6}", eval(sent["TemplateParam"])["code"])
    signature = sent.pop("Signature")
    assert signature == _expected_signature(sent, "test-sms-secret")
    # 阿里云返回非 OK：注册接口报 503，验证码不残留，实际未发出的短信不计费
    def rejected(url, data, timeout):
        return SimpleNamespace(status_code=200, content=b'{"Code":"isv.BUSINESS_LIMIT_CONTROL"}',
                               json=lambda: {"Code": "isv.BUSINESS_LIMIT_CONTROL"})

    monkeypatch.setattr(registration, "requests", SimpleNamespace(post=rejected))
    failed = request_sms(client, "13900002222")
    assert failed.status_code == 503
    with accounts._conn() as conn:
        assert not conn.execute("SELECT 1 FROM signup_codes WHERE ident=?",
                                (accounts.phone_hash("13900002222"),)).fetchone()
        assert conn.execute("SELECT 1 FROM signup_codes WHERE ident=?",
                            (accounts.phone_hash("13900001111"),)).fetchone()
    dashboard = registration.dashboard()
    assert dashboard["sms_sent"] == 1 and dashboard["sms_cost"] == 0.045
    assert dashboard["mail_cost"] == 0
