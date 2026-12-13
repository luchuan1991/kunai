"""订阅与订单 API：报价 / 下单 / 支付 / 核销 / 发票。

金额一律由后端算（见 billing.quote），前端只传套餐代码与周期。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import accounts, billing, rewards
from ..auth_dep import admin_guard, current_user, public_user

router = APIRouter(prefix="/api/billing", tags=["billing"])


@router.get("/plans")
def plans():
    """套餐表 + 两种周期的报价。门户与订阅弹窗共用这一份数据。"""
    out = []
    for p in accounts.PLANS:
        m = billing.quote(p["code"], "month")
        y = billing.quote(p["code"], "year")
        out.append({"plan": p, "month": m, "year": y})
    return {"ok": True, "plans": out, "free": accounts.FREE_TIER}


@router.get("/quote")
def quote(plan: str, cycle: str = "month"):
    try:
        return {"ok": True, "quote": billing.quote(plan, cycle)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


class OrderReq(BaseModel):
    plan: str
    cycle: str = Field(default="month", description="month | year")
    channel: str = ""


@router.post("/orders")
def create_order(req: OrderReq, user: dict = Depends(current_user)):
    """下单。用户不能自助充值：只有管理员能调（开卡/充值走 /api/admin/membership）。"""
    uid = int(user.get("id") or 0)
    if not uid:
        raise HTTPException(status_code=401, detail="请先登录")
    if user.get("role") != "admin":
        raise HTTPException(status_code=403,
                            detail="本站不支持自助充值，请联系管理员开通（微信 tcmenglish）")
    try:
        o = billing.create_order(uid, req.plan, req.cycle, req.channel)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "order": o}


@router.get("/orders")
def my_orders(user: dict = Depends(current_user)):
    uid = int(user.get("id") or 0)
    if not uid:
        return {"ok": True, "orders": []}
    return {"ok": True, "orders": billing.list_orders(uid),
            "summary": billing.revenue_summary() if user.get("is_admin") else None}


@router.post("/orders/{order_id}/cancel")
def cancel(order_id: int, user: dict = Depends(current_user)):
    uid = int(user.get("id") or 0)
    orders = billing.list_orders(uid) if uid else []
    if not any(o["id"] == order_id for o in orders):
        raise HTTPException(status_code=404, detail="订单不存在")
    return billing.cancel(order_id)


class PayReq(BaseModel):
    channel: str = "wechat"


@router.post("/orders/{order_id}/pay")
def pay(order_id: int, req: PayReq, admin: dict = Depends(admin_guard)):
    """核销订单（线下收款/管理员代付）。云端接支付网关时这里改成回调校验。"""
    try:
        return billing.pay(order_id, req.channel, int(admin["id"]))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/admin/orders")
def admin_orders(admin: dict = Depends(admin_guard)):
    return {"ok": True, "orders": billing.list_orders(None, 200),
            "summary": billing.revenue_summary()}


@router.get("/admin/overview")
def admin_overview(admin: dict = Depends(admin_guard)):
    """管理台一屏看全：订单、发放、邀请、签到活跃度。"""
    import time as _t

    from .. import rewards as _rw

    users = accounts.list_users(500)
    today = _rw.today_cn()
    with accounts._conn() as conn:  # noqa: SLF001
        ci = conn.execute("SELECT COUNT(*) c FROM checkins WHERE day=?", (today,)).fetchone()["c"]
        active = conn.execute("SELECT COUNT(*) c FROM users WHERE last_seen>?",
                              (_t.time() - 7 * 86400,)).fetchone()["c"]
    return {"ok": True, "revenue": billing.revenue_summary(),
            "users": len(users), "active_7d": int(active),
            "checkins_today": int(ci),
            "grants": _rw.grant_ledger(50),
            "invites": _rw.list_invites()[:50]}


@router.get("/me/summary")
def me_summary(user: dict = Depends(public_user)):
    """账户页一屏看全：套餐、算力、GPU 与模型额度、签到、订单。"""
    uid = int(user.get("id") or 0)
    if not uid:
        return {"ok": True, "logged_in": False, "plans": accounts.PLANS,
                "free": accounts.FREE_TIER}
    u = accounts.get_user(uid)
    plan = accounts.plan_by_code(u["plan"]) or accounts.FREE_TIER
    return {"ok": True, "logged_in": True, "user": u, "plan": plan,
            "plans": accounts.PLANS, "free": accounts.FREE_TIER,
            "entitlements": rewards.entitlements(uid),
            "grants": rewards.list_grants(uid),
            "checkin": rewards.checkin_status(uid),
            "orders": billing.list_orders(uid, 20),
            "invites": rewards.list_invites(uid)}
