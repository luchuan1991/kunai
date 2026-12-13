"""会员卡与积分 API。

写操作（开卡、充值、调整、发卡种邀请）一律 ``admin_guard``：用户不能自己充值。
公开接口只有两个：
  * ``GET /api/membership/me``      自己的会员额度 / 积分 / 到期时间
  * ``GET /api/membership/offer``   带邀请码时返回卡种与价格；码无效返回 ``offer: null``，
                                    门户据此决定显示与否，平时不出现任何价格。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import membership
from ..auth_dep import admin_guard, public_user

router = APIRouter(prefix="/api/membership", tags=["membership"])


class CardReq(BaseModel):
    card: str = Field(description="month | quarter | year")
    paid: float | None = Field(default=None, ge=0, description="实收金额；不填按标价")
    note: str = ""


class RechargeReq(BaseModel):
    points: int = Field(gt=0)
    paid: float = Field(default=0, ge=0)
    note: str = ""


class AdjustReq(BaseModel):
    delta: int
    reason: str


class InviteReq(BaseModel):
    card: str
    note: str = ""


def _run(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/cards")
def cards(admin: dict = Depends(admin_guard)):
    """管理后台选卡用。只给管理员，门户平时拿不到价格。"""
    return {"ok": True, "cards": membership.cards_public()}


@router.get("/model-usage")
def model_usage(admin: dict = Depends(admin_guard)):
    from .. import llm_costing

    return {"ok": True, **llm_costing.usage_summary()}


@router.get("/me")
def me(user: dict = Depends(public_user)):
    uid = int(user.get("id") or 0)
    if not uid:
        return {"ok": True, "logged_in": False}
    from .. import user_llm
    return {"ok": True, "logged_in": True, "balance": membership.balance(uid),
            "own_key": user_llm.has_own_key(uid)}


@router.get("/offer")
def offer(invite: str = ""):
    return {"ok": True, "offer": membership.invite_offer(invite) if invite else None}


@router.post("/users/{user_id}/card")
def open_card(user_id: int, req: CardReq, admin: dict = Depends(admin_guard)):
    return {"ok": True, "result": _run(membership.open_card, user_id, req.card,
                                       int(admin["id"]), req.paid, req.note)}


@router.post("/users/{user_id}/recharge")
def recharge(user_id: int, req: RechargeReq, admin: dict = Depends(admin_guard)):
    return {"ok": True, "result": _run(membership.recharge, user_id, req.points,
                                       int(admin["id"]), req.paid, req.note)}


@router.post("/users/{user_id}/adjust")
def adjust(user_id: int, req: AdjustReq, admin: dict = Depends(admin_guard)):
    return {"ok": True, "result": _run(membership.adjust, user_id, req.delta,
                                       int(admin["id"]), req.reason)}


@router.get("/users/{user_id}")
def user_balance(user_id: int, admin: dict = Depends(admin_guard)):
    return {"ok": True, "balance": membership.balance(user_id)}


@router.post("/invites")
def card_invite(req: InviteReq, admin: dict = Depends(admin_guard)):
    return {"ok": True, "invite": _run(membership.create_card_invite, int(admin["id"]),
                                       req.card, req.note)}
