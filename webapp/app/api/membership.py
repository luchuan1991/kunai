"""会员卡与积分 API。

写操作（开卡、充值、调整、发卡种邀请）一律 ``admin_guard``：用户不能自己充值。
公开接口只有两个：
  * ``GET /api/membership/me``      自己的会员额度 / 积分 / 到期时间
  * ``GET /api/membership/offer``   带邀请码时返回卡种与价格；码无效返回 ``offer: null``，
                                    独立邀请页据此决定是否展示套餐。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response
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
    from .. import llm_costing, user_llm
    return {"ok": True, "logged_in": True, "balance": membership.balance(uid),
            "own_key": user_llm.has_own_key(uid), "llm_cap": llm_costing.user_cap(uid)}


@router.get("/offer")
def offer(response: Response, invite: str = ""):
    response.headers["Cache-Control"] = "no-store"
    return {"ok": True, "offer": membership.invite_offer(invite) if invite else None}


@router.post("/users/{user_id}/card")
def open_card(user_id: int, req: CardReq, admin: dict = Depends(admin_guard)):
    return {"ok": True, "result": _run(membership.open_card, user_id, req.card,
                                       int(admin["id"]), req.paid, req.note)}


@router.post("/users/{user_id}/recharge")
def recharge(user_id: int, req: RechargeReq, admin: dict = Depends(admin_guard)):
    return {"ok": True, "result": _run(membership.recharge, user_id, req.points,
                                       int(admin["id"]), req.paid, req.note)}


class YuanReq(BaseModel):
    yuan: float = Field(gt=0, le=10_000_000)
    note: str = Field(default="", max_length=200)


@router.get("/points-pricing")
def points_pricing():
    """积分价目表：1 元多少积分、各档赠送比例。公开，邀请页和后台都读这里。"""
    return {"ok": True, **membership.points_pricing()}


@router.get("/points-quote")
def points_quote(yuan: float, admin: dict = Depends(admin_guard)):
    return {"ok": True, "quote": _run(membership.points_quote, yuan)}


@router.post("/users/{user_id}/recharge-yuan")
def recharge_yuan(user_id: int, req: YuanReq, admin: dict = Depends(admin_guard)):
    """按实收金额充值：积分由服务端按价目表计算，前端算出的数字不作数。"""
    q = _run(membership.points_quote, req.yuan)
    note = (req.note.strip() + " " if req.note.strip() else "") + (
        f"{q['tier']}赠送 {q['bonus']}" if q["bonus"] else "")
    result = _run(membership.recharge, user_id, q["points"], int(admin["id"]), q["yuan"], note.strip())
    return {"ok": True, "quote": q, "result": result}


@router.post("/users/{user_id}/adjust")
def adjust(user_id: int, req: AdjustReq, admin: dict = Depends(admin_guard)):
    return {"ok": True, "result": _run(membership.adjust, user_id, req.delta,
                                       int(admin["id"]), req.reason)}


class CapReq(BaseModel):
    yuan: float | None = Field(default=None, ge=0, le=100000, description="不填表示恢复按卡种默认")
    note: str = Field(default="", max_length=200)


@router.get("/users/{user_id}/llm-cap")
def get_llm_cap(user_id: int, admin: dict = Depends(admin_guard)):
    from .. import llm_costing
    return {"ok": True, "cap": llm_costing.user_cap(user_id)}


@router.post("/users/{user_id}/llm-cap")
def set_llm_cap(user_id: int, req: CapReq, admin: dict = Depends(admin_guard)):
    """单人每月平台模型费用上限。超出后按积分扣，积分不足时拒绝调用。"""
    from .. import llm_costing
    return {"ok": True, "cap": _run(llm_costing.set_user_cap, user_id, req.yuan,
                                    int(admin["id"]), req.note)}


@router.get("/users/{user_id}")
def user_balance(user_id: int, admin: dict = Depends(admin_guard)):
    return {"ok": True, "balance": membership.balance(user_id)}


@router.post("/invites")
def card_invite(req: InviteReq, admin: dict = Depends(admin_guard)):
    return {"ok": True, "invite": _run(membership.create_card_invite, int(admin["id"]),
                                       req.card, req.note)}
