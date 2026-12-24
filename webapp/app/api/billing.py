"""订阅与订单 API：报价 / 下单 / 支付 / 核销 / 发票。

金额一律由后端算（见 billing.quote），前端只传套餐代码与周期。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field

from .. import accounts, billing, payments, rewards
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


# ---------------------------------------------------------------------------
# 在线购买（微信支付 Native 扫码）：会员卡 / 积分充值
# ---------------------------------------------------------------------------
@router.get("/purchase-options")
def purchase_options():
    """购买页价目：会员卡与积分档位是公开信息；wechat_pay 为 False 时门户不展示在线支付。"""
    return {"ok": True, **payments.options()}


class PurchaseReq(BaseModel):
    item: str = Field(description="card:month | card:quarter | card:year | points")
    yuan: float | None = Field(default=None, description="仅积分充值需要：充值金额（元）")
    channel: str = Field(default="native", description="native（桌面扫码）| jsapi（微信内支付）")
    next: str = Field(default="/", description="微信授权完成后跳回的站内路径")


@router.post("/purchase-orders")
def purchase_order(req: PurchaseReq, user: dict = Depends(current_user)):
    uid = int(user.get("id") or 0)
    if not uid:
        raise HTTPException(status_code=401, detail="请先登录再购买")
    try:
        order = payments.create_order(uid, req.item, req.yuan, req.channel, req.next)
    except payments.OAuthRequired as exc:
        # 微信内首次支付：前端拿到 oauth_url 后跳公众号静默授权，回来再自动下单
        return JSONResponse(status_code=409, content={"detail": {
            "message": str(exc), "code": "wechat_oauth_required", "oauth_url": exc.oauth_url}})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "order": order}


@router.get("/wechat/oauth/start")
def wechat_oauth_start(next: str = "/", user: dict = Depends(current_user)):
    """微信内支付前的公众号网页授权入口（snsapi_base 静默授权，只拿 openid）。"""
    uid = int(user.get("id") or 0)
    if not uid:
        raise HTTPException(status_code=401, detail="请先登录")
    try:
        url = payments.oauth_start(uid, next)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return RedirectResponse(url, status_code=302,
                            headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})


@router.get("/wechat/oauth/callback", include_in_schema=False)
def wechat_oauth_callback(state: str = "", code: str = ""):
    """公众号网页授权回调：state 对应发起时的登录用户，code 换 openid 后跳回站内。"""
    try:
        nxt = payments.oauth_finish(state, code)
        flag = "1"
    except payments.OAuthError as exc:
        nxt, flag = exc.next_path, "error"
    sep = "&" if "?" in nxt else "?"
    return RedirectResponse(f"{nxt}{sep}wxpay_oauth={flag}", status_code=302,
                            headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})


@router.get("/purchase-orders/{order_no}")
def purchase_status(order_no: str, user: dict = Depends(current_user)):
    uid = int(user.get("id") or 0)
    if not uid:
        raise HTTPException(status_code=401, detail="请先登录")
    try:
        return {"ok": True, "order": payments.order_status(uid, order_no)}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/wechat/notify")
async def wechat_notify(request: Request):
    """微信支付结果回调：验签 + 解密 + 幂等核销。返回非 2xx 时微信会按策略重试。"""
    raw = await request.body()
    try:
        result = payments.handle_notify(request.headers, raw)
    except ValueError as exc:
        return JSONResponse(status_code=400, content={"code": "FAIL", "message": str(exc)})
    return {"code": "SUCCESS", "message": "成功", "order_no": result.get("order_no", "")}
