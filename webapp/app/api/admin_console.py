"""管理后台 API：用户资产、资源分配、收款与退款、套餐变更、群发通知。

所有接口都在 ``admin_guard`` 之后——包括只读的列表。
不因为这个接口"只是看看"就放开：用户列表里有手机尾号、邮箱、付费金额，
这是全站最敏感的一张表。

写操作的三条约定
----------------
1. **动作与对象都要显式**：``POST /users/{id}/grant`` 带 kind/amount/note，
   不允许"发一笔默认 1000 算力"这种隐式缺省——事后没人知道那 1000 是谁发的、为什么发。
2. **每个写操作都要能解释**：发放写 grants、算力写 ledger、退款改订单并写通知。
   三张表都在，工单才对得上账。
3. **危险动作要二次确认**：退款、停用账号、降级套餐在前端弹确认框，
   后端不认"confirm 字段"——确认框是给人看的，后端只校验状态合法性。
"""

from __future__ import annotations

import re
import time

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from .. import accounts, admin_console, agent_files, billing, notify, payments, rewards
from ..auth_dep import admin_guard

router = APIRouter(prefix="/api/admin", tags=["admin-console"])


def _audit_view(admin: dict, kind: str, summary: str, detail: dict | None = None) -> None:
    """查看明文凭据留痕：谁、在什么时候、看了谁的哪一条。

    模型密钥必须先成功审计才能展示；记录中不包含密钥。
    """
    from .. import audit_log

    try:
        result = audit_log.record("credential_view", "", summary,
                                  detail={**(detail or {"kind": kind}), "admin_id": admin.get("id")},
                                  actor=str(admin.get("nickname") or admin.get("phone_tail")
                                            or admin.get("id") or "admin"))
    except Exception:
        result = {"ok": False}
    if kind == "llm" and not result.get("ok"):
        raise HTTPException(503, "审计暂不可用，无法显示密钥")


# ---------------------------------------------------------------------------
# 请求模型
# ---------------------------------------------------------------------------
class PlanReq(BaseModel):
    plan: str = Field(description="free / plus / pro / max / ultra")
    note: str = ""


class UserLookupReq(BaseModel):
    account: str = Field(max_length=254)


class CreateUserReq(BaseModel):
    """管理员建号。手机号与邮箱至少填一个。

    套餐与额度分开传，是因为它们的语义不同：
      * ``plan`` 决定**权限上限**（并发数、上传大小、磁盘配额、套餐身份）
      * ``compute`` 决定**这一次给多少算力余额**
    管理员给一个 Pro 用户发 5 万算力，和"把他升级成 Pro"是两件事。
    若只传 plan 不传额度，账号按套餐权限建好但余额为 0——用户能进来，
    但跑不了任务，会来问你。所以前端默认帮管理员带一个套餐建议值。
    """

    phone: str = ""
    email: str = ""
    password: str = Field(min_length=6, description="至少 6 位")
    nickname: str = ""
    plan: str = Field(default="free", description="free / plus / pro / max / ultra")
    compute: float = Field(default=0, ge=0, description="额外发放的算力余额")
    gpu_hours: float = Field(default=0, ge=0, description="额外发放的 GPU 小时")
    days: int = Field(default=30, ge=0, description="额度有效期天数，0=永久（仅算力）")
    note: str = ""


class GrantReq(BaseModel):
    kind: str = Field(default="compute", description="compute | gpu | model")
    amount: float
    days: int = 30
    note: str = ""


class RefundReq(BaseModel):
    reason: str = ""
    revoke: bool = True


class PayReq(BaseModel):
    channel: str = "wechat"


class PushReq(BaseModel):
    """群发。``targets`` 支持四种口径，避免"发给所有人"变成唯一选项。"""

    title: str
    body: str = ""
    expected_count: int | None = Field(default=None, ge=0)
    targets: list[str] = Field(default_factory=lambda: ["all"],
                               description="all | payers | free | active7d | low_compute | user:<id>")
    kind: str = "system"
    event: str = "notice"


# ---------------------------------------------------------------------------
# 概览与用户
# ---------------------------------------------------------------------------
@router.get("/console/overview")
def console_overview(admin: dict = Depends(admin_guard)):
    return {"ok": True, "overview": admin_console.overview(),
            "revenue": billing.revenue_summary(),
            "plans": accounts.PLANS, "free": accounts.FREE_TIER}


@router.get("/console/users")
def console_users(q: str = "", limit: int = 200, admin: dict = Depends(admin_guard)):
    rows = admin_console.user_rows(q, max(1, min(int(limit), 2000)))
    return {"ok": True, "users": rows, "count": len(rows)}


@router.post("/console/users/lookup")
def console_lookup_user(req: UserLookupReq, admin: dict = Depends(admin_guard)):
    account = req.account.strip()
    if re.fullmatch(r"#[1-9][0-9]{0,17}", account):
        user = accounts.get_user(int(account[1:]))
    elif accounts.is_email(account):
        user = accounts.find_by_identity("email", account)
    elif (re.fullmatch(r"\+?[0-9][0-9 ()-]*", account)
          and 8 <= len(accounts.normalize_phone(account).lstrip("+")) <= 15):
        user = accounts.find_by_phone(account)
    else:
        raise HTTPException(400, detail="请输入 #账号ID、完整注册手机号或邮箱")
    if not user:
        raise HTTPException(404, detail="没有找到对应的账号")
    return {"ok": True, "user_id": user["id"]}


@router.get("/console/integrations")
def console_integrations(admin: dict = Depends(admin_guard)):
    """每个用户接入了什么：大模型 API 与 GPU 节点。

    模型 Key 默认脱敏；仅在管理员单独查看时短暂显示。
    """
    from .. import gpu_nodes

    with accounts._conn() as conn:  # noqa: SLF001
        llm = [dict(r) for r in conn.execute(
            "SELECT c.user_id, u.nickname, u.phone_tail, c.provider, c.model, c.base_url,"
            " CASE WHEN length(c.key_tail)=4 THEN c.key_tail ELSE '' END AS key_tail,"
            " (c.key_enc <> '') AS has_key, c.active, c.updated_at FROM user_llm c"
            " LEFT JOIN users u ON u.id=c.user_id ORDER BY c.user_id, c.provider"
        ).fetchall()]
    nodes = gpu_nodes.list_nodes(0, True, "all")
    return {"ok": True, "llm": llm, "gpu": nodes}


@router.get("/console/reveal/llm")
def console_reveal_llm(uid: int, provider: str, admin: dict = Depends(admin_guard)):
    """管理员显式查看某个用户的模型 Key。"""
    from .. import user_llm

    try:
        key = user_llm.reveal_key(uid, provider)
    except ValueError as exc:
        raise HTTPException(400, detail=str(exc)) from exc
    if key is None:
        raise HTTPException(404, detail="没有这条配置")
    _audit_view(admin, "llm", f"查看用户 {uid} 的 {provider} Key",
                {"kind": "llm", "target_uid": uid, "provider": provider})
    return JSONResponse({"ok": True, "key": key}, headers={
        "Cache-Control": "private, no-store", "Pragma": "no-cache",
        "X-Content-Type-Options": "nosniff",
    })


@router.get("/console/reveal/gpu/{nid}")
def console_reveal_gpu(nid: int, admin: dict = Depends(admin_guard)):
    """管理员显式查看某台 GPU 节点的密码/私钥与口令。"""
    from .. import gpu_nodes

    try:
        out = gpu_nodes.reveal(nid)
    except gpu_nodes.NodeError as exc:
        raise HTTPException(getattr(exc, "status", 400), detail=str(exc)) from exc
    _audit_view(admin, "gpu", f"查看 GPU 节点 {nid}（{out.get('name', '')}）的凭据",
                {"kind": "gpu", "node_id": nid})
    return {"ok": True, **out}


@router.post("/console/users")
def console_create_user(req: CreateUserReq, admin: dict = Depends(admin_guard)):
    """管理员创建账号。这是关闭自助注册后**唯一的建号入口**。

    三步写库，顺序不能乱：

    1. ``accounts.create_user`` —— 建人。不传邀请码，因为邀请码是"自助注册"的
       凭证，管理员建号不该消耗它，也不该被邀请码的有效性拦住。
    2. ``accounts.set_plan`` —— 定套餐。它刻意**不发额度**（见其 docstring 三条纪律），
       所以套餐与额度必须分两步。
    3. ``rewards.add_grant`` —— 发额度。只有管理员显式填了数量才发，
       避免"建个号顺手送 5000 算力"这种事后说不清的操作。

    失败处置：第 1 步成功、第 2 步失败时，把刚建的用户置为 disabled 而不是删除。
    删除会连带清掉 identities / ledger 等关联表，若外键不全可能留下孤儿记录；
    置 disabled 至少状态可查、可人工补救。第 3 步失败只记 warning 不打断——
    人已经建好了，额度可以再补发。
    """
    ident = (req.phone or req.email or "").strip()
    if not ident:
        raise HTTPException(400, detail="手机号与邮箱至少填一个")

    # 套餐先校验，避免建完人再发现套餐写错
    if req.plan != "free" and not accounts.plan_by_code(req.plan):
        raise HTTPException(400, detail=f"未知套餐：{req.plan}")

    try:
        user = accounts.create_user(
            phone=req.phone, nickname=req.nickname, password=req.password,
            invite="", role="user", email=req.email,
        )
    except ValueError as exc:
        raise HTTPException(400, detail=str(exc)) from exc

    uid = int(user["id"])
    warnings: list[str] = []

    # 2. 套餐（只改身份，不发额度）
    if req.plan and req.plan != "free":
        try:
            accounts.set_plan(uid, req.plan, int(admin["id"]),
                              req.note or f"管理员建号时设定（{admin['nickname']}）")
        except ValueError as exc:
            accounts.set_role(uid, "disabled")
            raise HTTPException(500, detail=f"账号已建但套餐设置失败：{exc}") from exc

    # 3. 额度（显式填了才发）
    granted: list[dict] = []
    for kind, amount in (("compute", req.compute), ("gpu", req.gpu_hours)):
        if amount <= 0:
            continue
        try:
            g = rewards.add_grant(
                uid, kind, float(amount), days=max(0, int(req.days)),
                note=req.note or f"管理员建号发放（{admin['nickname']}）",
                granted_by=int(admin["id"]),
            )
            granted.append(g)
        except (ValueError, TypeError) as exc:
            warnings.append(f"{kind} 发放失败：{exc}")

    plan_info = accounts.plan_by_code(req.plan) or accounts.FREE_TIER

    # 告知本人账号已开通。通知挂了不能挡住建号，所以吞掉异常。
    try:
        tip = f"管理员为你开通了账号，当前套餐 {plan_info.get('name', req.plan)}。"
        if req.compute > 0:
            tip += f"赠送 {req.compute:g} 算力。"
        notify.notify(uid, "system", "account",
                      title="账号已开通", body=tip,
                      payload={"plan": req.plan, "compute": req.compute})
    except Exception:  # noqa: BLE001
        pass

    return {"ok": True, "user": accounts.get_user(uid) or user,
            "grants": granted, "plan": plan_info, "warnings": warnings,
            "entitlements": rewards.entitlements(uid)}


@router.get("/console/users/{user_id}")
def console_user(user_id: int, admin: dict = Depends(admin_guard)):
    try:
        d = admin_console.user_detail(user_id)
        # 操作记录单列一个字段：它可能有 200 条，混在 user_detail 里会让
        # 前端每次打开抽屉都要渲染一大堆时间线，而用户可能只是想看余额
        d["activity"] = admin_console.activity(user_id, 200)
        return {"ok": True, **d}
    except ValueError as exc:
        raise HTTPException(404, detail=str(exc)) from exc


@router.get("/console/users/{user_id}/cloud")
def console_cloud(user_id: int, admin: dict = Depends(admin_guard)):
    if not accounts.get_user(user_id):
        raise HTTPException(404, detail="用户不存在")
    fields = ("file_id", "name", "size", "kind", "created_at", "rows", "columns")
    items = [{key: item[key] for key in fields if key in item}
             for item in agent_files.list_items(user_id)]
    admin_console.record_cloud_access(admin["id"], user_id)
    return JSONResponse({"ok": True, "items": items}, headers={"Cache-Control": "private, no-store"})


@router.get("/console/users/{user_id}/cloud/{file_id}")
def console_cloud_download(user_id: int, file_id: str, admin: dict = Depends(admin_guard)):
    if not accounts.get_user(user_id):
        raise HTTPException(404, detail="用户不存在")
    item, path = agent_files.get(user_id, file_id)
    admin_console.record_cloud_access(admin["id"], user_id, file_id)
    return FileResponse(path, filename=item["name"], media_type="application/octet-stream",
                        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


@router.get("/console/users/{user_id}/activity")
def console_activity(user_id: int, limit: int = 200, admin: dict = Depends(admin_guard)):
    """只取时间线，供抽屉里"加载更多"用。"""
    if not admin_console.accounts.get_user(user_id):
        raise HTTPException(404, detail="用户不存在")
    return {"ok": True, "items": admin_console.activity(user_id, max(1, min(limit, 1000)))}


# ---------------------------------------------------------------------------
# 资源分配
# ---------------------------------------------------------------------------
@router.post("/console/users/{user_id}/grant")
def console_grant(user_id: int, req: GrantReq, admin: dict = Depends(admin_guard)):
    """发放算力 / GPU 小时 / 模型调用次数。

    ``compute`` 走两条写入是刻意的：
    - grants 表留一条"谁发的、多久有效"；
    - ledger 表留一条余额变动。
    只写 ledger 会让「发放记录」页看不到这次操作（那是从 grants 读的），
    ``rewards.add_grant`` 内部已经同时处理了这两件事，所以这里调它。
    """
    if not admin_console.accounts.get_user(user_id):
        raise HTTPException(404, detail="用户不存在")
    if req.amount <= 0:
        raise HTTPException(400, detail="数量必须大于 0")
    if req.kind not in ("compute", "gpu", "model"):
        raise HTTPException(400, detail="kind 只能是 compute / gpu / model")
    try:
        g = rewards.add_grant(user_id, req.kind, float(req.amount),
                              days=max(0, int(req.days)),
                              note=req.note or f"管理员发放（{admin['nickname']}）",
                              granted_by=int(admin["id"]))
    except ValueError as exc:
        raise HTTPException(400, detail=str(exc)) from exc
    unit = {"compute": "算力", "gpu": "GPU 小时", "model": "模型调用"}[req.kind]
    try:
        notify.notify(user_id, "system", "grant",
                      title=f"收到{unit}额度",
                      body=f"管理员发放 {req.amount:g} {unit}。"
                           + (f"有效期 {req.days} 天。" if req.days else "长期有效。")
                           + (f"说明：{req.note}" if req.note else ""),
                      payload={"kind": req.kind, "amount": req.amount, "days": req.days})
    except Exception:  # noqa: BLE001
        pass
    return {"ok": True, "grant": g, "user": accounts.get_user(user_id)}


@router.post("/console/users/{user_id}/plan")
def console_set_plan(user_id: int, req: PlanReq, admin: dict = Depends(admin_guard)):
    """改 VIP 权限。只改身份，不动额度——见 ``accounts.set_plan`` 的三条纪律。"""
    try:
        r = accounts.set_plan(user_id, req.plan, int(admin["id"]), req.note)
    except ValueError as exc:
        raise HTTPException(400, detail=str(exc)) from exc
    return {"ok": True, **r, "user": accounts.get_user(user_id)}


@router.post("/console/users/{user_id}/status")
def console_set_status(user_id: int, status: str, admin: dict = Depends(admin_guard)):
    """启用 / 停用。停用要**同时吊销会话**，否则"停用"得等 cookie 7 天后过期才生效。"""
    if status not in ("active", "disabled"):
        raise HTTPException(400, detail="status 只能是 active / disabled")
    if int(user_id) == int(admin["id"]) and status == "disabled":
        # 把自己停用 = 把自己锁在门外；如果只有一个管理员，就再也没人能开了
        raise HTTPException(400, detail="不能停用自己的账号")
    # set_role 的语义：'disabled' 走 status 分支，其余走 role 分支并同时置 active。
    # 启用时不能把角色改成 user——那会把管理员降级成普通用户。
    if status == "disabled":
        u = accounts.set_role(user_id, "disabled")
        accounts.revoke_all(user_id)
    else:
        with accounts._conn() as conn:  # noqa: SLF001
            conn.execute("UPDATE users SET status='active' WHERE id=?", (user_id,))
            conn.commit()
        u = accounts.get_user(user_id)
    return {"ok": True, "user": u}


@router.post("/console/users/{user_id}/notify")
def console_notify(user_id: int, req: PushReq, admin: dict = Depends(admin_guard)):
    nid = notify.notify(user_id, req.kind or "system", req.event or "notice",
                        title=req.title, body=req.body,
                        payload={"from_admin": admin["id"]})
    return {"ok": True, "id": nid}


# ---------------------------------------------------------------------------
# 收款
# ---------------------------------------------------------------------------
@router.get("/console/orders")
def console_orders(status: str = "", limit: int = 200, admin: dict = Depends(admin_guard)):
    rows = billing.list_orders(None, max(1, min(int(limit), 500)))
    if status:
        rows = [r for r in rows if r.get("status") == status]
    return {"ok": True, "orders": rows, "summary": billing.revenue_summary()}


@router.post("/console/orders/{order_id}/pay")
def console_pay(order_id: int, req: PayReq, admin: dict = Depends(admin_guard)):
    """线下收款后核销（微信转账、对公汇款的实际场景）。"""
    try:
        return {"ok": True, "result": billing.pay(order_id, req.channel, int(admin["id"]))}
    except ValueError as exc:
        raise HTTPException(400, detail=str(exc)) from exc


@router.post("/console/orders/{order_id}/refund")
def console_refund(order_id: int, req: RefundReq, admin: dict = Depends(admin_guard)):
    """退款：微信支付的订单原路退回微信，其余订单走离线退款；成功后才回收权益。"""
    try:
        return {"ok": True, "result": payments.refund_order(
            order_id, int(admin["id"]), req.reason, req.revoke)}
    except ValueError as exc:
        raise HTTPException(400, detail=str(exc)) from exc


# ---------------------------------------------------------------------------
# 群发通知
# ---------------------------------------------------------------------------
def _push_audience():
    """按同一时点统计预览与实际发送使用的各人群，保留原有用户范围。"""
    users = admin_console.user_rows(limit=5000, include_balances=False)
    cutoff = time.time() - 7 * 86400
    groups = {"all": [], "payers": [], "free": [], "active7d": [], "low_compute": []}
    for row in users:
        uid = int(row["id"])
        groups["all"].append(uid)
        if row["payer"]:
            groups["payers"].append(uid)
        if row["plan"] == "free":
            groups["free"].append(uid)
        if row["last_active"] > cutoff:
            groups["active7d"].append(uid)
        if row["compute"] < 500:
            groups["low_compute"].append(uid)
    return users, groups


@router.get("/console/push/audience")
def console_push_audience(admin: dict = Depends(admin_guard)):
    _, groups = _push_audience()
    return {"ok": True, "groups": groups}


@router.post("/console/push")
def console_push(req: PushReq, admin: dict = Depends(admin_guard)):
    users, groups = _push_audience()
    ids = set()
    for target in req.targets:
        key = target.strip()
        if key.startswith("user:"):
            try:
                ids.add(int(key.split(":", 1)[1]))
            except ValueError:
                continue
        else:
            ids.update(groups.get(key, ()))
    picked = {int(r["id"]): r["nickname"] for r in users if int(r["id"]) in ids}
    if req.expected_count is not None and len(picked) != req.expected_count:
        raise HTTPException(409, detail="接收人数已变化，请更新数据后重新确认。")
    if not picked:
        raise HTTPException(400, detail="没有命中任何用户，检查下发对象")
    sent = 0
    for uid in picked:
        try:
            notify.notify(uid, req.kind or "system", req.event or "notice",
                          title=req.title, body=req.body,
                          payload={"broadcast": True, "from_admin": admin["id"]})
            sent += 1
        except Exception:  # noqa: BLE001
            pass
    return {"ok": True, "sent": sent, "targeted": len(picked),
            "recipients": [{"id": k, "nickname": v} for k, v in picked.items()][:50]}


# ---------------------------------------------------------------------------
# 审计：谁改了什么
# ---------------------------------------------------------------------------
@router.get("/console/audit")
def console_audit(limit: int = 100, admin: dict = Depends(admin_guard)):
    """合并额度发放、订单和管理员访问云空间的时间线。"""
    items = admin_console.cloud_access_history(max(1, min(limit, 300)))
    for g in rewards.grant_ledger(max(1, min(int(limit), 300))):
        items.append({
            "at": g["created_at"], "kind": "grant",
            "who": g.get("admin_name") or "系统", "to": g.get("nickname") or f"#{g['user_id']}",
            "text": f"发放 {g['amount']:g} {g['kind']}（{g['note'] or '无说明'}）",
            "ref": g.get("ref", ""),
        })
    for o in billing.list_orders(None, max(1, min(int(limit), 300))):
        if o["status"] == "pending":
            continue
        items.append({
            "at": o.get("paid_at") or o["created_at"],
            "kind": "order",
            "who": "支付" if o["status"] == "paid" else o["status"],
            "to": o.get("nickname") or f"#{o['user_id']}",
            "text": f"{o['plan_code']} {o['cycle']}付 ¥{o['amount']:.2f}（{o['order_no']}）",
            "ref": o["order_no"],
        })
    items.sort(key=lambda x: x["at"] or 0, reverse=True)
    return {"ok": True, "items": items[: max(1, min(int(limit), 300))]}
