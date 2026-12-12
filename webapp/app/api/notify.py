"""站内通知接口：列表、未读数、标记已读。

权限口径：**每个人只能看自己的**。管理员没有"看别人通知"的接口——
那是隐私，不是运营数据。管理员要看的是"待审核队列"，走工具平台的接口。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import notify
from ..auth_dep import current_user

router = APIRouter(prefix="/api/notify", tags=["notify"])


@router.get("")
def list_notifications(limit: int = 30, unread_only: bool = False,
                       user: dict = Depends(current_user)):
    uid = int(user.get("id") or 0)
    if not uid:
        raise HTTPException(401, "请先登录")
    return {"ok": True, "items": notify.list_for(uid, limit, unread_only),
            "stats": notify.stats(uid)}


@router.get("/count")
def count_only(user: dict = Depends(current_user)):
    """只取未读数。前端轮询用这个，不要轮询完整列表——那会把正文一起传。"""
    uid = int(user.get("id") or 0)
    if not uid:
        return {"ok": True, "unread": 0}
    return {"ok": True, "unread": notify.unread_count(uid)}


class ReadReq(BaseModel):
    ids: list[int] = Field(default_factory=list)     # 空 = 全部已读


@router.post("/read")
def mark_read(req: ReadReq, user: dict = Depends(current_user)):
    uid = int(user.get("id") or 0)
    if not uid:
        raise HTTPException(401, "请先登录")
    n = notify.mark_read(uid, req.ids or None)
    return {"ok": True, "changed": n, "unread": notify.unread_count(uid)}
