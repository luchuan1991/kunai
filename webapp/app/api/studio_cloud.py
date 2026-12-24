"""科研工作台云端同步 API：科研问答对话 + 研究任务对话流分组。

全部要求登录（``Depends(current_user)``），只读写当前用户自己的数据。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import studio_cloud
from ..auth_dep import current_user

router = APIRouter(prefix="/api/studio/cloud", tags=["studio-cloud"])


def _uid(user: dict) -> int:
    uid = int(user.get("id") or 0)
    if not uid:
        raise HTTPException(status_code=401, detail="请先登录")
    return uid


class QaConvReq(BaseModel):
    title: str = Field(default="", max_length=200)
    ts: float = 0
    rows: list[dict] = Field(default_factory=list)


class CurReq(BaseModel):
    cur: str = Field(default="", max_length=64)


class QaBulkReq(BaseModel):
    cur: str = Field(default="", max_length=64)
    convs: list[dict] = Field(default_factory=list)


class FlowItem(BaseModel):
    id: str = Field(max_length=64)
    title: str = Field(default="", max_length=200)
    ts: float = 0
    taskIds: list[str] = Field(default_factory=list)


class FlowsReq(BaseModel):
    cur: str = Field(default="", max_length=64)
    flows: list[FlowItem] = Field(default_factory=list)


@router.get("/qa")
def qa_list(user: dict = Depends(current_user)):
    return {"ok": True, **studio_cloud.qa_list(_uid(user))}


@router.put("/qa/{conv_id}")
def qa_save(conv_id: str, req: QaConvReq, user: dict = Depends(current_user)):
    try:
        studio_cloud.qa_save(_uid(user), conv_id, req.title, req.ts, req.rows)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True}


@router.delete("/qa/{conv_id}")
def qa_delete(conv_id: str, user: dict = Depends(current_user)):
    studio_cloud.qa_delete(_uid(user), conv_id)
    return {"ok": True}


@router.put("/qa-cur")
def qa_cur(req: CurReq, user: dict = Depends(current_user)):
    studio_cloud.qa_set_cur(_uid(user), req.cur)
    return {"ok": True}


@router.post("/qa/import")
def qa_import(req: QaBulkReq, user: dict = Depends(current_user)):
    """把本机 localStorage 里已有的对话补传到云端（只补服务器没有的 id）。"""
    n = studio_cloud.qa_import(_uid(user), req.cur, req.convs)
    return {"ok": True, "imported": n}


@router.get("/flows")
def flows_get(user: dict = Depends(current_user)):
    return {"ok": True, **studio_cloud.flows_get(_uid(user))}


@router.put("/flows")
def flows_put(req: FlowsReq, user: dict = Depends(current_user)):
    n = studio_cloud.flows_put(_uid(user), req.cur,
                               [f.model_dump() for f in req.flows])
    return {"ok": True, "count": n}
