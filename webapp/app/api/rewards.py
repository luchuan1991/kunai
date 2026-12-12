"""签到 / 邀请码 / 发放 / GPU 与大模型额度 的 API。

权限口径（与方案文档一致）
--------------------------
* 签到、查自己的额度：登录即可，接口幂等、可重复调用；
* 生成邀请码、发放额度、回收：**仅管理员**；
* 邀请码兑换：登录后进行（注册时填码也行，走 /api/account/register 的 invite 字段）。

额度语义
--------
``compute``（算力）是余额，永久、可累计；``gpu``（GPU 小时）与 ``model``（模型调用次数）
是**限时授权**，过期即失效。两者不混算——混了就会出现"GPU 没用完却变成算力余额"。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import accounts, rewards
from ..auth_dep import admin_guard, current_user, public_user

router = APIRouter(prefix="/api/rewards", tags=["rewards"])


# ---------------------------------------------------------------------------
# 签到
# ---------------------------------------------------------------------------
@router.get("/checkin")
def checkin_status(user: dict = Depends(public_user)):
    uid = int(user.get("id") or 0)
    if not uid:
        return {"ok": True, "logged_in": False, "status": None,
                "base": rewards.CHECKIN_BASE,
                "bonus_per_day": rewards.CHECKIN_STREAK_BONUS,
                "streak_cap": rewards.CHECKIN_STREAK_MAX}
    return {"ok": True, "logged_in": True, "status": rewards.checkin_status(uid)}


@router.post("/checkin")
def do_checkin(user: dict = Depends(current_user)):
    uid = int(user.get("id") or 0)
    if not uid:
        raise HTTPException(status_code=401, detail="请先登录再签到")
    try:
        res = rewards.checkin(uid)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "result": res, "compute": accounts.get_user(uid)["compute"]}


# ---------------------------------------------------------------------------
# 我的额度
# ---------------------------------------------------------------------------
@router.get("/quota")
def my_quota(user: dict = Depends(public_user)):
    uid = int(user.get("id") or 0)
    if not uid:
        return {"ok": True, "logged_in": False}
    ent = rewards.entitlements(uid)
    return {"ok": True, "logged_in": True, "entitlements": ent,
            "grants": rewards.list_grants(uid),
            "compute": accounts.get_user(uid)["compute"],
            "checkin": rewards.checkin_status(uid),
            "invites": rewards.list_invites(uid)}


class RedeemReq(BaseModel):
    code: str


@router.post("/redeem")
def redeem(req: RedeemReq, user: dict = Depends(current_user)):
    uid = int(user.get("id") or 0)
    if not uid:
        raise HTTPException(status_code=401, detail="请先登录")
    try:
        res = rewards.redeem_invite(req.code, uid)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "result": res, "compute": accounts.get_user(uid)["compute"]}


# ---------------------------------------------------------------------------
# 管理员：邀请码
# ---------------------------------------------------------------------------
class InviteReq(BaseModel):
    role: str = "user"
    compute: int = 0
    gpu_hours: float = 0
    gpu_days: int = Field(default=30, description="附赠额度有效期（天）")
    model_quota: int = 0
    note: str = ""


@router.post("/invites")
def create_invite(req: InviteReq, admin: dict = Depends(admin_guard)):
    """生成邀请码。可以随码附带「角色 + 算力 + GPU 时长 + 模型额度」。

    这是"发一个带 30 天 GPU 的邀请"的唯一入口——**不要**让管理员先建码再单独补额度，
    两条路径迟早会漏掉一条（比如只发了码没发额度，对方注册后发现什么都没有）。
    """
    try:
        inv = rewards.create_invite(int(admin["id"]), req.role, req.compute,
                                    req.gpu_hours, req.gpu_days, req.model_quota,
                                    req.note)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    inv["link"] = f"/portal.html?invite={inv['code']}"
    return {"ok": True, "invite": inv}


@router.get("/invites")
def list_invites(admin: dict = Depends(admin_guard)):
    return {"ok": True, "invites": rewards.list_invites()}


# ---------------------------------------------------------------------------
# 管理员：发放 / 回收
# ---------------------------------------------------------------------------
class GrantReq(BaseModel):
    user_id: int
    kind: str = Field(description="compute | gpu | model")
    amount: float
    days: int = Field(default=30, description="有效期（天）；算力填 0 表示永久")
    note: str = ""


@router.post("/grants")
def create_grant(req: GrantReq, admin: dict = Depends(admin_guard)):
    if not accounts.get_user(req.user_id):
        raise HTTPException(status_code=400, detail="用户不存在")
    try:
        g = rewards.add_grant(req.user_id, req.kind, req.amount, req.days,
                              req.note or f"管理员 {admin['nickname']} 发放",
                              granted_by=int(admin["id"]))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "grant": g,
            "entitlements": rewards.entitlements(req.user_id)}


@router.get("/grants")
def list_grants_admin(user_id: int | None = None, admin: dict = Depends(admin_guard)):
    if user_id:
        return {"ok": True, "grants": rewards.list_grants(user_id, include_expired=True),
                "entitlements": rewards.entitlements(user_id)}
    return {"ok": True, "ledger": rewards.grant_ledger(200)}


@router.delete("/grants/{grant_id}")
def revoke(grant_id: int, admin: dict = Depends(admin_guard)):
    try:
        return {"ok": True, "result": rewards.revoke_grant(grant_id)}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/plan/{user_id}")
def apply_plan(user_id: int, plan: str = "plus", days: int = 30,
               admin: dict = Depends(admin_guard)):
    """给某个用户开通套餐（发对应 GPU/模型额度）。演示与线下付款后核销都用它。"""
    if not accounts.get_user(user_id):
        raise HTTPException(status_code=400, detail="用户不存在")
    res = rewards.apply_plan_grants(user_id, plan, days)
    with accounts._conn() as conn:  # noqa: SLF001
        conn.execute("UPDATE users SET plan=? WHERE id=?", (plan, user_id))
        conn.commit()
    return {"ok": True, "result": res, "entitlements": rewards.entitlements(user_id)}


# ---------------------------------------------------------------------------
# 模型网关：扣额度（供 agent_llm 调用）
# ---------------------------------------------------------------------------
@router.get("/model/quota")
def model_quota(user: dict = Depends(public_user)):
    uid = int(user.get("id") or 0)
    if not uid:
        return {"ok": True, "logged_in": False, "model_calls": 0}
    ent = rewards.entitlements(uid)
    return {"ok": True, "logged_in": True, "model_calls": ent["model_calls"],
            "model_until": ent["model_until"]}
