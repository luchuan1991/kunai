"""模型选择：工作台输入区的下拉。

GET  /api/my/model  当前选择与可选列表
POST /api/my/model  改选某个模型（空串表示跟随服务商默认）

``profile_id`` 与 ``model`` 成对提交：多厂商下同名模型可能分属两家，
只提交模型名服务端无法判断该走哪个端点。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .. import agent_llm, user_llm, user_model
from ..auth_dep import current_user, public_user

router = APIRouter(prefix="/api/my/model", tags=["model-pref"])


class PickReq(BaseModel):
    model: str = ""
    profile_id: str = ""


def _payload(uid: int) -> dict:
    own = user_llm.has_own_key(uid) if uid else False
    cur = user_model.get(uid) if uid else ""
    cur_profile = user_model.get_profile(uid) if uid else ""
    eff = agent_llm.effective(uid)
    return {"ok": True, "model": cur, "profile_id": cur_profile,
            "effective": eff["model"], "effective_profile": eff.get("profile_id", ""),
            "provider": eff.get("provider", ""), "source": eff.get("source", ""),
            "own_key": own, "ready": eff["ready"], "choices": user_model.choices(uid)}


@router.get("")
def get_model(user: dict = Depends(public_user)):
    return _payload(int(user.get("id") or 0))


@router.post("")
def pick(req: PickReq, user: dict = Depends(current_user)):
    uid = int(user.get("id") or 0)
    if not uid:
        raise HTTPException(status_code=401, detail="请先登录")
    try:
        user_model.set(uid, req.model, req.profile_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _payload(uid)
