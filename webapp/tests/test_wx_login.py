"""微信网页登录：state 防重放、未绑定不建号、绑定与解绑。

守的三条：
1. **state 一次性**——重放必须失败（否则就是 CSRF 登录劫持）；
2. **未绑定的 openid 不自动建号**——必须先确认身份，否则一个人两个账号；
3. 未配置 APPID/SECRET 时接口明确 503，而不是给个坏链接。
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

import pytest

_TMP = Path(tempfile.mkdtemp(prefix="kunai_wxlogin_"))
os.environ["KUNAI_VAR_DIR"] = str(_TMP)
os.environ.pop("KUNAI_WX_APPID", None)
os.environ.pop("KUNAI_WX_SECRET", None)

WEBAPP = Path(__file__).resolve().parent.parent
REPO = WEBAPP.parent
for p in (str(WEBAPP), str(REPO)):
    if p not in sys.path:
        sys.path.insert(0, p)
try:
    import kunai_runtime  # noqa: F401
except Exception:  # noqa: BLE001
    pass

from fastapi.testclient import TestClient  # noqa: E402

from app import config as _cfg  # noqa: E402

_cfg.VAR_DIR = _TMP
_cfg.UPLOADS_DIR = _TMP / "uploads"
_cfg.ANALYSIS_DIR = _TMP / "analysis"
_cfg.PROJECTS_DIR = _TMP / "projects"

from app import accounts, agent_store  # noqa: E402

accounts.ACCOUNTS_DIR = _TMP / "accounts"
accounts.DB_PATH = _TMP / "accounts" / "account.db"
accounts._PHONE_SALT = None
agent_store.AGENT_DIR = _TMP / "agent"
agent_store.DB_PATH = _TMP / "agent" / "agent.db"
agent_store.WORKSPACE_ROOT = _TMP / "agent" / "workspaces"

from app.main import create_app  # noqa: E402
from app import wx_login  # noqa: E402
from app.api import wx_login as wx_api  # noqa: E402


@pytest.fixture(scope="module")
def client():
    accounts.init_db()
    agent_store.init_db()
    wx_login.init_db()
    return TestClient(create_app())


# ---------------------------------------------------------------------------
# state：一次性
# ---------------------------------------------------------------------------
def test_state_is_one_time():
    st = wx_login.new_state("/#/feed", 0)
    assert wx_login.consume_state(st)["redirect"] == "/#/feed"
    assert wx_login.consume_state(st) is None, "state 用过必须失效（防 CSRF 重放）"


def test_state_expires(client):
    st = wx_login.new_state("/", 0)
    with accounts._conn() as conn:  # noqa: SLF001
        conn.execute("UPDATE wx_oauth_states SET created_at=? WHERE state=?",
                     (time.time() - wx_login.STATE_TTL - 10, st))
        conn.commit()
    assert wx_login.consume_state(st) is None, "过期 state 必须拒绝"


def test_bad_state_redirects_with_reason(client):
    r = client.get("/api/wx/login/callback?code=abc&state=forged",
                   follow_redirects=False)
    assert r.status_code == 302
    assert "bad_state" in r.headers["location"]


# ---------------------------------------------------------------------------
# 未配置时的行为
# ---------------------------------------------------------------------------
def test_unconfigured_returns_503(client):
    d = client.get("/api/wx/login/health").json()
    assert d["ready"] is False
    r = client.get("/api/wx/login/start")
    assert r.status_code == 503
    assert "KUNAI_WX_APPID" in r.json()["detail"]


def test_authorize_url_shape(monkeypatch):
    monkeypatch.setenv("KUNAI_WX_APPID", "wx1234567890")
    monkeypatch.setenv("KUNAI_WX_SECRET", "secret")
    import importlib

    importlib.reload(wx_login)
    url = wx_login.authorize_url("st-1", "https://a.cn/api/wx/login/callback")
    assert url.startswith("https://open.weixin.qq.com/connect/oauth2/authorize?")
    assert "snsapi_base" in url, "登录只要 openid，不该索要用户信息"
    assert "wx1234567890" in url and "st-1" in url
    importlib.reload(wx_login)


# ---------------------------------------------------------------------------
# 绑定流程：不自动建号
# ---------------------------------------------------------------------------
def test_unbound_openid_goes_to_bind_not_create(client):
    """未绑定的 openid 回调后，应跳到「请确认身份」而不是静默建号。"""
    st = wx_login.new_state("/", 0)
    # 直接模拟"换码成功"，绕过真实微信接口
    orig = wx_login.exchange_code
    wx_login.exchange_code = lambda code: {"openid": "o-test-unbound"}
    wx_api.wx_login.exchange_code = wx_api.wx_login.exchange_code  # 同模块引用
    try:
        r = client.get(f"/api/wx/login/callback?code=c&state={st}",
                       follow_redirects=False)
    finally:
        wx_login.exchange_code = orig
    assert r.status_code == 302
    loc = r.headers["location"]
    assert "wx=bind" in loc and "wxst=" in loc
    # 关键：没有自动建账号
    assert wx_login.user_for_openid("o-test-unbound") == 0


def test_bind_existing_account(client):
    # 先注册一个账号
    reg = client.post("/api/account/register", json={
        "email": "wxbind@x.cn", "password": "kunai123", "nickname": "老用户"})
    uid = reg.json()["user"]["id"]

    st = wx_login.new_state("/", 0)
    orig = wx_login.exchange_code
    wx_login.exchange_code = lambda code: {"openid": "o-bind-existing"}
    try:
        r = client.get(f"/api/wx/login/callback?code=c&state={st}",
                       follow_redirects=False)
    finally:
        wx_login.exchange_code = orig
    ticket = r.headers["location"].split("wxst=")[-1]

    ok = client.post("/api/wx/login/bind", json={
        "ticket": ticket, "phone": "wxbind@x.cn", "password": "kunai123",
        "mode": "existing"})
    assert ok.status_code == 200, ok.text
    assert ok.json()["user"]["id"] == uid
    assert wx_login.user_for_openid("o-bind-existing") == uid


def test_bind_wrong_password_rejected(client):
    client.post("/api/account/register", json={
        "email": "wxbad@x.cn", "password": "kunai123"})
    st = wx_login.new_state("/", 0)
    orig = wx_login.exchange_code
    wx_login.exchange_code = lambda code: {"openid": "o-bind-badpw"}
    try:
        r = client.get(f"/api/wx/login/callback?code=c&state={st}",
                       follow_redirects=False)
    finally:
        wx_login.exchange_code = orig
    ticket = r.headers["location"].split("wxst=")[-1]
    d = client.post("/api/wx/login/bind", json={
        "ticket": ticket, "phone": "wxbad@x.cn", "password": "wrong",
        "mode": "existing"})
    assert d.status_code == 400
    assert "口令" in d.json()["detail"]


def test_bind_new_account(client):
    st = wx_login.new_state("/", 0)
    orig = wx_login.exchange_code
    wx_login.exchange_code = lambda code: {"openid": "o-bind-new"}
    try:
        r = client.get(f"/api/wx/login/callback?code=c&state={st}",
                       follow_redirects=False)
    finally:
        wx_login.exchange_code = orig
    ticket = r.headers["location"].split("wxst=")[-1]
    d = client.post("/api/wx/login/bind", json={
        "ticket": ticket, "phone": "13500007777", "password": "kunai123",
        "nickname": "微信新用户", "mode": "new"})
    assert d.status_code == 200, d.text
    uid = d.json()["user"]["id"]
    assert wx_login.user_for_openid("o-bind-new") == uid


def test_ticket_is_one_time(client):
    st = wx_login.new_state("/", 0)
    orig = wx_login.exchange_code
    wx_login.exchange_code = lambda code: {"openid": "o-ticket-once"}
    try:
        r = client.get(f"/api/wx/login/callback?code=c&state={st}",
                       follow_redirects=False)
    finally:
        wx_login.exchange_code = orig
    ticket = r.headers["location"].split("wxst=")[-1]
    d1 = client.post("/api/wx/login/bind", json={
        "ticket": ticket, "phone": "13500008888", "password": "kunai123",
        "mode": "new"})
    assert d1.status_code == 200
    d2 = client.post("/api/wx/login/bind", json={
        "ticket": ticket, "phone": "13500008888", "password": "kunai123",
        "mode": "new"})
    assert d2.status_code == 400, "同一票据不能重复使用"
    assert "过期" in d2.json()["detail"]


# ---------------------------------------------------------------------------
# 已绑定后直接登录
# ---------------------------------------------------------------------------
def test_bound_openid_logs_in_directly(client):
    reg = client.post("/api/account/register", json={
        "email": "direct@x.cn", "password": "kunai123", "nickname": "直登"})
    uid = reg.json()["user"]["id"]
    wx_login.bind("o-direct", uid)

    st = wx_login.new_state("/#/feed", 0)
    orig = wx_login.exchange_code
    wx_login.exchange_code = lambda code: {"openid": "o-direct"}
    try:
        r = client.get(f"/api/wx/login/callback?code=c&state={st}",
                       follow_redirects=False)
    finally:
        wx_login.exchange_code = orig
    assert r.status_code == 302
    assert r.headers["location"] == "/#/feed", "应回到发起登录时的页面"
    assert "kunai_session" in r.cookies or "kunai_session" in str(r.headers.get("set-cookie", ""))


def test_me_works_after_wx_login(client):
    reg = client.post("/api/account/register", json={
        "email": "mesession@x.cn", "password": "kunai123", "nickname": "会话"})
    uid = reg.json()["user"]["id"]
    wx_login.bind("o-mesess", uid)
    st = wx_login.new_state("/", 0)
    orig = wx_login.exchange_code
    wx_login.exchange_code = lambda code: {"openid": "o-mesess"}
    try:
        r = client.get(f"/api/wx/login/callback?code=c&state={st}", follow_redirects=False)
    finally:
        wx_login.exchange_code = orig
    token = r.cookies.get("kunai_session")
    assert token, "回调必须种下会话 cookie"
    me = client.get("/api/account/me", headers={"Authorization": "Bearer " + token}).json()
    assert me["logged_in"] and me["user"]["id"] == uid


def test_cancel_redirects(client):
    r = client.get("/api/wx/login/callback?errcode=40029&errmsg=cancel",
                   follow_redirects=False)
    assert "wx=cancel" in r.headers["location"]


def test_exchange_error_surfaces(client):
    st = wx_login.new_state("/", 0)
    orig = wx_login.exchange_code
    wx_login.exchange_code = lambda code: {"err": "微信返回 errcode=40029 code 无效"}
    try:
        r = client.get(f"/api/wx/login/callback?code=c&state={st}",
                       follow_redirects=False)
    finally:
        wx_login.exchange_code = orig
    assert "wx=error" in r.headers["location"]


# ---------------------------------------------------------------------------
# 已登录用户绑定 / 解绑
# ---------------------------------------------------------------------------
def test_bind_while_logged_in(client):
    reg = client.post("/api/account/register", json={
        "email": "bindin@x.cn", "password": "kunai123"})
    tok = reg.json()["token"]
    uid = reg.json()["user"]["id"]
    st = wx_login.new_state("/#/account", uid)   # bind_uid > 0
    orig = wx_login.exchange_code
    wx_login.exchange_code = lambda code: {"openid": "o-bind-while-in"}
    try:
        r = client.get(f"/api/wx/login/callback?code=c&state={st}",
                       follow_redirects=False)
    finally:
        wx_login.exchange_code = orig
    assert r.headers["location"] == "/#/account"
    assert wx_login.user_for_openid("o-bind-while-in") == uid
    mine = client.get("/api/wx/login/mine", headers={"Authorization": "Bearer " + tok}).json()
    assert mine["bindings"], "账户页应能看到已绑定的微信"
