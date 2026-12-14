"""内置内容的隐藏与恢复。

``GET /api/hidden`` 所有人可读：各模块按它过滤卡片，未登录的门户也要一致。
其余接口只给管理员。前端删除前弹确认框，后端只校验身份和参数。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import hidden_items
from ..auth_dep import admin_guard

router = APIRouter(tags=["hidden-items"])


class HideReq(BaseModel):
    scope: str = Field(max_length=32)
    ids: list[str] = Field(max_length=hidden_items.MAX_BATCH)
    titles: dict[str, str] = Field(default_factory=dict, max_length=hidden_items.MAX_BATCH)


@router.get("/api/hidden")
def list_hidden():
    return {"ok": True, "hidden": hidden_items.hidden_ids(), "scopes": hidden_items.SCOPES}


@router.get("/api/admin/hidden")
def hidden_records(admin: dict = Depends(admin_guard)):
    return {"ok": True, "items": hidden_items.records(), "scopes": hidden_items.SCOPES}


@router.post("/api/admin/hidden")
def hide_items(req: HideReq, admin: dict = Depends(admin_guard)):
    try:
        n = hidden_items.hide(req.scope, req.ids, req.titles, int(admin["id"]))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    return {"ok": True, "hidden": n}


@router.post("/api/admin/hidden/restore")
def restore_items(req: HideReq, admin: dict = Depends(admin_guard)):
    try:
        n = hidden_items.restore(req.scope, req.ids)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    return {"ok": True, "restored": n}
