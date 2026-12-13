"""临时账号库 + 模拟微信服务器，覆盖门户授权、注册、登录、绑定。"""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from urllib.parse import parse_qs, urlsplit

import pytest
import requests
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import accounts, security, signup_guard, wechat_login as wx
from app.api.account import router

ORIGIN = "https://research.example.com"
START = "/api/account/wechat/start"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(accounts, "ACCOUNTS_DIR", tmp_path)
    monkeypatch.setattr(accounts, "DB_PATH", tmp_path / "account.db")
    monkeypatch.setattr(accounts, "_PHONE_SALT", None)
    monkeypatch.setattr(signup_guard, "ADMIN_ONLY_SIGNUP", True)
    monkeypatch.setattr(signup_guard, "_hits", defaultdict(list))
    monkeypatch.setenv("KUNAI_SECURITY", "strict")
    monkeypatch.setenv("KUNAI_REQUIRE_LOGIN", "1")
    monkeypatch.delenv("KUNAI_ADMIN_USERS", raising=False)
    monkeypatch.setenv("KUNAI_WECHAT_WEB_APP_ID", "wx_test_site")
    monkeypatch.setenv("KUNAI_WECHAT_WEB_SECRET", "test-only-secret")
    monkeypatch.setenv("KUNAI_WECHAT_WEB_ORIGIN", ORIGIN)
    accounts.init_db()

    def provider(url, *, params, timeout, allow_redirects):
        assert url == "https://api.weixin.qq.com/sns/oauth2/access_token"
        assert params["appid"] == "wx_test_site" and params["secret"] == "test-only-secret"
        assert params["grant_type"] == "authorization_code"
        assert timeout and not allow_redirects
        code = params["code"]
        if code == "timeout":
            raise requests.Timeout("test-only-secret")
        response = requests.Response()
        response.status_code = 200
        if code == "invalid":
            response._content = b'{"errcode":40029}'
        else:
            response._content = b'{"access_token":"test-access","openid":"mock-open-id"}'
        return response

    monkeypatch.setattr(wx.requests, "get", provider)
    app = FastAPI()
    app.middleware("http")(security.guard)
    app.include_router(router)
    with TestClient(app, base_url=ORIGIN, follow_redirects=False) as browser:
        yield browser


def start(client, bind=False):
    response = client.post(START, params={"bind": bind}, headers={"Origin": ORIGIN})
    assert response.status_code == 303
    url = urlsplit(response.headers["location"])
    assert url.scheme == "https" and url.netloc == "open.weixin.qq.com"
    assert url.path == "/connect/qrconnect" and url.fragment == "wechat_redirect"
    query = parse_qs(url.query)
    assert query["scope"] == ["snsapi_login"] and query["response_type"] == ["code"]
    assert query["redirect_uri"] == [ORIGIN + wx.CALLBACK]
    assert "test-only-secret" not in response.headers["location"]
    return query["state"][0]


def callback(client, state, code="valid"):
    return client.get(wx.CALLBACK, params={"state": state, "code": code})


def test_website_configuration_required(client, monkeypatch):
    monkeypatch.setenv("KUNAI_WX_APPID", "public-account")
    monkeypatch.delenv("KUNAI_WECHAT_WEB_SECRET")
    assert not client.get("/api/account/signup-policy").json()["wechat_signup"]
    assert "unavailable" in client.post(START).headers["location"]
    assert "unavailable" in callback(client, "anything").headers["location"]
    monkeypatch.setenv("KUNAI_WECHAT_WEB_SECRET", "test-only-secret")
    assert not wx.website("https://different.example.com")
    assert client.post(START, headers={"Origin": "https://other.example.com"}).status_code == 403
    assert "expired" in client.post(START + "?bind=true", headers={"Origin": ORIGIN}).headers["location"]


def test_first_scan_then_repeat(client, monkeypatch):
    policy = client.get("/api/account/signup-policy").json()
    assert policy["wechat_signup"] and not policy["allow_self_signup"]
    assert client.post("/api/account/register", json={"phone": "13800001111", "password": "fixture"}).status_code == 403
    monkeypatch.setattr(signup_guard, "MAX_SIGNUP_PER_IP_HOUR", 1)
    state = start(client)
    nonce = client.cookies[wx.COOKIE]
    response = callback(client, state)
    assert response.headers["location"] == "/"
    cookie = response.headers["set-cookie"]
    assert "HttpOnly" in cookie and "Secure" in cookie and "SameSite=lax" in cookie
    assert wx.COOKIE not in client.cookies
    accounts.ensure_admin_seed()
    me = client.get("/api/account/me").json()
    user = me["user"]
    assert user["wechat_bound"] and user["role"] == "user" and user["plan"] == "free"
    assert not user["phone_tail"] and not user["email"]
    assert user["compute"] == accounts.SIGNUP_CREDIT
    assert "mock-open-id" not in str(me) and "test-access" not in str(me)
    with pytest.raises(wx.LoginError, match="expired"):
        wx.consume(wx.website(ORIGIN), state, nonce)
    previous = client.cookies["kunai_session"]
    client.post("/api/account/logout")
    assert accounts.resolve_session(previous) is None
    assert callback(client, start(client)).headers["location"] == "/"
    assert client.get("/api/account/me").json()["user"]["id"] == user["id"]
    assert len(accounts.ledger(user["id"])) == 1
    client.post("/api/account/logout")
    accounts.set_role(user["id"], "disabled")
    assert "disabled" in callback(client, start(client)).headers["location"]
    assert "kunai_session" not in client.cookies


def test_bind_and_conflict(client):
    user = accounts.create_user("13800001111", "已有账号", "fixture-password")
    accounts.add_compute(user["id"], 11, "grant", "test")
    for number in ("13800001111", "13800002222"):
        if number.endswith("2222"):
            accounts.create_user(number, "另一个账号", "fixture-password")
        response = client.post("/api/account/login", json={"phone": number, "password": "fixture-password"})
        assert response.status_code == 200
        result = callback(client, start(client, bind=True)).headers["location"]
        assert result.endswith("bound" if number.endswith("1111") else "conflict")
        client.post("/api/account/logout")
    assert callback(client, start(client)).headers["location"] == "/"
    me = client.get("/api/account/me").json()
    assert me["user"]["id"] == user["id"] and me["user"]["compute"] == user["compute"] + 11
    assert len(me["ledger"]) == 2


def test_binding_requires_original_session(client):
    user = accounts.create_user("13800001111", "现有用户", "fixture-password")
    client.post("/api/account/login", json={"phone": "13800001111", "password": "fixture-password"})
    state = start(client, bind=True)
    accounts.revoke_all(user["id"])
    assert "expired" in callback(client, state).headers["location"]
    assert len(accounts.list_users()) == 1
    assert not accounts.find_by_identity("wechat", accounts.wechat_hash("wx_test_site", "mock-open-id"))


@pytest.mark.parametrize("code,error", [("", "cancelled"), ("invalid", "failed"), ("timeout", "failed")])
def test_invalid_callback(client, code, error):
    state = start(client)
    assert "expired" in callback(client, "bad-state").headers["location"]
    result = callback(client, state, code)
    assert result.headers["location"] == f"/portal.html?wechat_error={error}#login"
    assert "test-only-secret" not in result.text
    assert not accounts.list_users()


def test_expiry_and_browser_binding(client):
    state = start(client)
    with TestClient(client.app, base_url=ORIGIN, follow_redirects=False) as other:
        assert "expired" in callback(other, state).headers["location"]
    with closing(accounts._conn()) as conn, conn:
        conn.execute("UPDATE wechat_login_states SET expires_at=0")
    assert "expired" in callback(client, state).headers["location"]
    assert not accounts.list_users()


def test_concurrent_signups(client, monkeypatch):
    monkeypatch.setattr(signup_guard, "MAX_SIGNUP_PER_IP_HOUR", 1)
    ident = accounts.wechat_hash("wx_test_site", "first")
    with ThreadPoolExecutor(max_workers=4) as pool:
        tokens = list(pool.map(lambda _: wx.finish(ident, "local", ""), range(5)))
    assert len({accounts.resolve_session(t)["id"] for t in tokens}) == 1
    with pytest.raises(wx.LoginError, match="limited"):
        wx.finish(accounts.wechat_hash("wx_test_site", "second"), "local", "")
    assert len(accounts.list_users()) == 1
    assert len(accounts.ledger(accounts.list_users()[0]["id"])) == 1
