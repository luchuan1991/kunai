"""微信开放平台网站应用。只使用授权返回的 OpenID，公众号消息绑定独立管理。"""
from __future__ import annotations

import hashlib
import os
import re
import secrets
import time
from contextlib import closing
from dataclasses import dataclass, field
from urllib.parse import urlencode

import requests

from . import accounts, signup_guard

CALLBACK = "/api/account/wechat/callback"
STATE_TTL = 300
COOKIE = "__Host-kunai-wx"


@dataclass(frozen=True)
class Website:
    app_id: str
    secret: str = field(repr=False)
    origin: str


def website(origin: str) -> Website | None:
    app_id = os.getenv("KUNAI_WECHAT_WEB_APP_ID", "").strip()
    secret = os.getenv("KUNAI_WECHAT_WEB_SECRET", "").strip()
    site = os.getenv("KUNAI_WECHAT_WEB_ORIGIN", "").strip().rstrip("/").lower()
    if not app_id or not secret or site != origin.lower():
        return None
    if not re.fullmatch(r"https://[a-z0-9.-]+(?::\d{1,5})?", site):
        return None
    return Website(app_id, secret, site)


class LoginError(Exception):
    """错误标识供门户选择本地提示，不向浏览器转发上游响应。"""


def _digest(site: Website, state: str, nonce: str) -> str:
    return hashlib.sha256(f"{site.app_id}:{state}:{nonce}".encode()).hexdigest()


def start(site: Website, bind_token: str) -> tuple[str, str]:
    state = secrets.token_hex(16)
    nonce = secrets.token_urlsafe(32)
    now = time.time()
    with closing(accounts._conn()) as conn, conn:
        conn.execute("DELETE FROM wechat_login_states WHERE expires_at <= ?", (now,))
        conn.execute("INSERT INTO wechat_login_states(digest,bind_session,expires_at) VALUES(?,?,?)",
                     (_digest(site, state, nonce), accounts._token_hash(bind_token) if bind_token else "",
                      now + STATE_TTL))
    params = urlencode({
        "appid": site.app_id, "redirect_uri": site.origin + CALLBACK,
        "response_type": "code", "scope": "snsapi_login", "state": state,
    })
    return f"https://open.weixin.qq.com/connect/qrconnect?{params}#wechat_redirect", nonce


def consume(site: Website, state: str, nonce: str) -> str:
    """在向微信换取身份之前原子消费，跨进程也只允许一次回调。"""
    if not nonce or not re.fullmatch("[0-9a-f]{32}", state):
        raise LoginError("expired")
    digest = _digest(site, state, nonce)
    with closing(accounts._conn()) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT bind_session FROM wechat_login_states"
                           " WHERE digest=? AND expires_at>?", (digest, time.time())).fetchone()
        if not row:
            raise LoginError("expired")
        conn.execute("DELETE FROM wechat_login_states WHERE digest=?", (digest,))
        return row["bind_session"]


def exchange(site: Website, code: str) -> str:
    if not code:
        raise LoginError("cancelled")
    if len(code) > 512:
        raise LoginError("failed")
    try:
        response = requests.get(
            "https://api.weixin.qq.com/sns/oauth2/access_token",
            params={"appid": site.app_id, "secret": site.secret, "code": code,
                    "grant_type": "authorization_code"},
            timeout=(4, 8), allow_redirects=False,
        )
        data = response.json() if response.status_code == 200 else None
    except (requests.RequestException, ValueError):
        raise LoginError("failed") from None
    if not isinstance(data, dict) or data.get("errcode") or not data.get("access_token"):
        raise LoginError("failed")
    openid = data.get("openid")
    if not isinstance(openid, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", openid):
        raise LoginError("failed")
    return accounts.wechat_hash(site.app_id, openid)


def finish(ident: str, ip: str, bind_session: str, user_agent: str = "") -> str:
    """绑定只接受发起时的有效会话。新建用户、积分、身份及会话在同一事务提交。"""
    with closing(accounts._conn()) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        now = time.time()
        identity = conn.execute(
            "SELECT user_id FROM identities WHERE provider='wechat' AND ident=?", (ident,),
        ).fetchone()
        if bind_session:
            session = conn.execute(
                "SELECT user_id FROM sessions WHERE token_hash=? AND revoked=0 AND expires_at>?",
                (bind_session, now),
            ).fetchone()
            if not session:
                raise LoginError("expired")
            uid = session["user_id"]
            if identity and identity["user_id"] != uid:
                raise LoginError("conflict")
            if not identity and conn.execute(
                "SELECT 1 FROM identities WHERE provider='wechat' AND user_id=?", (uid,),
            ).fetchone():
                raise LoginError("conflict")
        elif identity:
            uid = identity["user_id"]
        else:
            if signup_guard.check_signup_rate(ip):
                raise LoginError("limited")
            uid = accounts._insert_user(conn, "微信用户" + ident[:6], "user", now)

        user = conn.execute("SELECT status FROM users WHERE id=?", (uid,)).fetchone()
        if not user or user["status"] != "active":
            raise LoginError("disabled")
        if not identity:
            conn.execute("INSERT INTO identities(provider,ident,user_id,created_at)"
                         " VALUES('wechat',?,?,?)", (ident, uid, now))
        if bind_session:
            return ""
        token = accounts._insert_session(conn, uid, "wechat-web", ip, user_agent)
    if not identity:
        signup_guard.note_signup(ip)
    return token
