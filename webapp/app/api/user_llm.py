"""用户自己的大模型 Key：列出 / 保存 / 启用 / 删除 / 测试连接。

所有接口只操作**当前登录用户自己的**配置，接口永不回传明文 Key（只回末四位）。
平台级的模型设置（/api/chat/settings 的写操作）只有管理员能改，见 api/chat.py。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .. import llm_providers, membership, user_llm
from kunai_std.llm import vault
from ..auth_dep import current_user

router = APIRouter(prefix="/api/my/llm", tags=["user-llm"])


def _uid(user: dict) -> int:
    uid = int(user.get("id") or 0)
    if not uid:
        raise HTTPException(status_code=401, detail="请先登录")
    return uid


def _run(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


class SaveReq(BaseModel):
    provider: str
    api_key: str = ""
    base_url: str = ""
    model: str = ""
    activate: bool = True


class ActiveReq(BaseModel):
    provider: str | None = None


class ProbeReq(BaseModel):
    provider: str
    api_key: str
    base_url: str = ""


@router.get("")
def list_mine(user: dict = Depends(current_user)):
    uid = _uid(user)
    balance = membership.balance(uid)
    return {"ok": True, "configs": user_llm.list_configs(uid),
            "vip_ai": balance["vip_ai"], "card_until": balance["card_until"],
            "own_key": user_llm.has_own_key(uid),
            "providers": llm_providers.list_providers()}


@router.post("")
def save_mine(req: SaveReq, user: dict = Depends(current_user)):
    uid = _uid(user)
    out = _run(user_llm.save, uid, req.provider, req.api_key, req.base_url, req.model, req.activate)
    return {"ok": True, **out, "own_key": user_llm.has_own_key(uid)}


@router.post("/active")
def set_active(req: ActiveReq, user: dict = Depends(current_user)):
    uid = _uid(user)
    out = _run(user_llm.set_active, uid, req.provider)
    return {"ok": True, **out, "own_key": user_llm.has_own_key(uid)}


@router.delete("/{provider}")
def delete_mine(provider: str, user: dict = Depends(current_user)):
    uid = _uid(user)
    out = user_llm.delete(uid, provider)
    return {"ok": True, **out, "own_key": user_llm.has_own_key(uid)}


@router.post("/{provider}/test")
def test_mine(provider: str, user: dict = Depends(current_user)):
    return {"ok": True, "result": _run(user_llm.test_saved, _uid(user), provider)}


@router.post("/probe")
def probe(req: ProbeReq, user: dict = Depends(current_user)):
    """保存前先试一下：用填入的 Key 调 /models，不落库。"""
    _uid(user)
    p = llm_providers.get(req.provider)
    if not p:
        raise HTTPException(status_code=400, detail=f"未知服务商：{req.provider}")
    base = (req.base_url or p.get("base_url") or "").strip()
    base = _run(vault.endpoint, base)
    return {"ok": True, "result": user_llm.probe(base, req.api_key.strip(), p.get("protocol", "openai"))}
