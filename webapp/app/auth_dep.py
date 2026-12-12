"""鉴权依赖：给各路由用的 ``Depends``。

设计口径（照 docs/arch/云端科研智能体_前后端方案.md §10.1）
------------------------------------------------------------
* 身份**只从** ``Authorization: Bearer <token>`` 或 cookie ``kunai_session`` 取；
  请求体里的任何 user_id / actor 一律忽略。这是多人环境唯一安全的做法。
* 本地单人使用时允许匿名：未登录时返回 ``ANON``（id=0, role='guest'），
  这样「不登录也能用本机平台」的既有习惯不被打破；
  云端部署（``KUNAI_REQUIRE_LOGIN=1``）则强制 401。
* 管理员接口用 ``require_admin``，非管理员一律 403，不做静默降级。
"""

from __future__ import annotations

import os

from fastapi import Cookie, Header, HTTPException

from . import accounts

ANON = {"id": 0, "nickname": "本机用户", "role": "guest", "is_admin": False,
        "plan": "free", "compute": 0, "status": "active", "phone_tail": "",
        "created_at": 0, "last_seen": 0}


def require_login() -> bool:
    return os.getenv("KUNAI_REQUIRE_LOGIN", "0").strip() in ("1", "true", "yes")


def _token_from(authorization: str | None, cookie: str | None) -> str | None:
    if authorization:
        parts = authorization.split(None, 1)
        if len(parts) == 2 and parts[0].lower() == "bearer":
            return parts[1].strip()
    return cookie


def current_user(authorization: str | None = Header(default=None),
                 kunai_session: str | None = Cookie(default=None)) -> dict:
    """已登录 → 用户字典；未登录 → 匿名（除非强制登录）。"""
    user = accounts.resolve_session(_token_from(authorization, kunai_session))
    if user:
        return user
    if require_login():
        raise HTTPException(status_code=401, detail="请先登录")
    return dict(ANON)


def optional_user(authorization: str | None = Header(default=None),
                  kunai_session: str | None = Cookie(default=None)) -> dict:
    """永远返回字典，不抛 401：给「登录了看自己的、没登录看演示」这类接口用。"""
    return accounts.resolve_session(_token_from(authorization, kunai_session)) or dict(ANON)


def public_user(authorization: str | None = Header(default=None),
                kunai_session: str | None = Cookie(default=None)) -> dict:
    """公共接口用：**带 token/cookie 就认身份，没有就给匿名，永不 401**。

    给门户这类"登录前就要可用"的接口。踩过的坑：把 ``current_user`` 用在
    ``/api/account/me`` 上，一旦开了 ``KUNAI_REQUIRE_LOGIN``，未登录访问会 401，
    门户拿不到方案卡与「未登录」状态，登录按钮变成空白。
    反过来也不能一律返回匿名——那样登录后查 me 也只会得到"未登录"。
    正确口径：**能认出是谁就认，认不出也别报错**。
    """
    return accounts.resolve_session(_token_from(authorization, kunai_session)) or dict(ANON)


def admin_guard(authorization: str | None = Header(default=None),
                kunai_session: str | None = Cookie(default=None)) -> dict:
    user = accounts.resolve_session(_token_from(authorization, kunai_session))
    if not user:
        if require_login():
            raise HTTPException(status_code=401, detail="请先登录")
        raise HTTPException(status_code=403, detail="需要管理员身份（当前未登录）")
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="需要管理员身份")
    return user
