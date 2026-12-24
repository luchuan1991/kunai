"""多厂商模型配置接口（仅管理员）。

平台级配置对所有用户生效，所以全部挂在 ``admin_guard`` 后面——包括只读的列表：
profile 列表里有端点地址与用途分配，属于平台运维信息，不该对普通用户公开。

密钥永不回传：接口只回 ``has_key`` 与 ``key_hint``，明文只存在于服务进程内。

写操作的约定与 ``api/chat.py`` 的平台密钥接口一致：
动作与对象都显式（``POST /profiles/{id}`` 带 provider/base_url/api_key），
不做隐式缺省——事后没人知道那个缺省值是谁定的。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import llm_profiles, user_llm
from ..auth_dep import admin_guard

router = APIRouter(prefix="/api/platform/profiles", tags=["llm-profiles"])


class ProfileBody(BaseModel):
    provider: str = Field(min_length=1, max_length=64)
    base_url: str = Field(default="", max_length=500)
    model: str = Field(default="", max_length=200)
    api_key: str = Field(default="", max_length=4000)
    purposes: list[str] | None = None
    enabled: bool = True
    label: str = Field(default="", max_length=120)


class RouteBody(BaseModel):
    profile_id: str | None = None


class EnabledBody(BaseModel):
    enabled: bool


def _run(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("")
def list_profiles(user: dict = Depends(admin_guard)):
    """全部 profile、路由表、用途说明与可选服务商。**不含任何密钥。**"""
    return llm_profiles.public()


@router.post("/{profile_id}")
def save_profile(profile_id: str, body: ProfileBody, user: dict = Depends(admin_guard)):
    return {"ok": True, **_run(llm_profiles.save_profile, profile_id,
                               provider=body.provider, base_url=body.base_url,
                               model=body.model, api_key=body.api_key,
                               purposes=body.purposes, enabled=body.enabled,
                               label=body.label)}


@router.delete("/{profile_id}")
def remove_profile(profile_id: str, user: dict = Depends(admin_guard)):
    _run(llm_profiles.remove_profile, profile_id)
    return {"ok": True, **llm_profiles.public()}


@router.post("/{profile_id}/enabled")
def toggle_profile(profile_id: str, body: EnabledBody, user: dict = Depends(admin_guard)):
    return {"ok": True, **_run(llm_profiles.set_enabled, profile_id, body.enabled)}


@router.post("/routes/{purpose}")
def set_route(purpose: str, body: RouteBody, user: dict = Depends(admin_guard)):
    return _run(llm_profiles.set_route, purpose, body.profile_id)


@router.post("/{profile_id}/test")
def test_profile(profile_id: str, user: dict = Depends(admin_guard)):
    """探测这个 profile 的端点是否可用、返回哪些模型。不发生计费调用。"""
    resolved = llm_profiles.resolve("reasoning", profile_id=profile_id)
    if not resolved.get("ok"):
        raise HTTPException(status_code=400, detail=resolved.get("reason") or "profile 不可用")
    return {"ok": True, "result": user_llm.probe(resolved["base_url"], resolved["api_key"],
                                                 resolved["protocol"])}
