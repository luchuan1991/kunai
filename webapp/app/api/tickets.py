"""工单 API：用户侧（提交 / 追问 / 关闭）与管理侧（分派 / 回复 / 内部备注 / 结单）。

权限口径
--------
- 用户侧所有接口都用 ``current_user``，并且**每个查询都带 user_id 条件**。
  不是"先查工单再比对 user_id"——那样漏一次判断就是越权读别人的工单。
- 管理侧统一 ``admin_guard``。内部备注只有管理侧能写，用户侧接口
  调 ``tickets.get(..., include_internal=False)``，接口层再兜一道。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .. import accounts, ticket_files, tickets
from ..auth_dep import admin_guard, current_user

# ---------------------------------------------------------------------------
# 用户侧
# ---------------------------------------------------------------------------
router = APIRouter(prefix="/api/tickets", tags=["tickets"])


class NewTicketReq(BaseModel):
    kind: str = "usage"
    title: str
    body: str = ""
    order_no: str = ""
    task_id: str = ""


class ReplyReq(BaseModel):
    body: str


@router.get("/meta")
def meta():
    """类型 / 状态 / 模板。前端不写死这些字符串，改一处全站生效。"""
    return {"ok": True, "kinds": [{"code": k, "name": v} for k, v in tickets.KINDS.items()],
            "status": tickets.STATUS_TEXT, "priority": tickets.PRIORITY_TEXT,
            "body_template": tickets.BODY_TEMPLATE}


@router.get("")
def my_tickets(user: dict = Depends(current_user)):
    uid = int(user.get("id") or 0)
    if not uid:
        raise HTTPException(401, detail="请先登录后提交工单")
    return {"ok": True, "tickets": tickets.list_for_user(uid)}


@router.post("")
def create(req: NewTicketReq, user: dict = Depends(current_user)):
    uid = int(user.get("id") or 0)
    if not uid:
        raise HTTPException(401, detail="请先登录后提交工单")
    try:
        t = tickets.create(uid, req.kind, req.title, req.body, req.order_no, req.task_id)
    except ValueError as exc:
        raise HTTPException(400, detail=str(exc)) from exc
    return {"ok": True, "ticket": t}


@router.get("/{ticket_id}")
def detail(ticket_id: int, user: dict = Depends(current_user)):
    uid = int(user.get("id") or 0)
    try:
        t = tickets.get(ticket_id, include_internal=False)
    except ValueError as exc:
        raise HTTPException(404, detail=str(exc)) from exc
    # 越权：既不是本人、也不是管理员 → 一律 404（不是 403，避免探测他人工单是否存在）
    if int(t["user_id"]) != uid and user.get("role") != "admin":
        raise HTTPException(404, detail="工单不存在")
    tickets.mark_read(ticket_id, "user")
    return {"ok": True, "ticket": t}


@router.post("/{ticket_id}/reply")
def reply(ticket_id: int, req: ReplyReq, user: dict = Depends(current_user)):
    uid = int(user.get("id") or 0)
    t = _own(ticket_id, uid, user)
    if t["status"] == "closed":
        # 关闭后用户仍可追问，但要先把状态拉回待处理，否则消息进去了、
        # 列表里还是「已关闭」，客服不会再点开它
        tickets.set_status(ticket_id, "open")
    try:
        r = tickets.reply(ticket_id, uid, "user", req.body)
    except ValueError as exc:
        raise HTTPException(400, detail=str(exc)) from exc
    return {"ok": True, **r}


@router.post("/{ticket_id}/close")
def close(ticket_id: int, user: dict = Depends(current_user)):
    uid = int(user.get("id") or 0)
    _own(ticket_id, uid, user)
    return {"ok": True, **tickets.set_status(ticket_id, "closed")}


def _own(ticket_id: int, uid: int, user: dict) -> dict:
    try:
        t = tickets.get(ticket_id)
    except ValueError as exc:
        raise HTTPException(404, detail=str(exc)) from exc
    if int(t["user_id"]) != uid and user.get("role") != "admin":
        raise HTTPException(404, detail="工单不存在")
    return t


# ---------------------------------------------------------------------------
# 管理侧
# ---------------------------------------------------------------------------
admin = APIRouter(prefix="/api/admin/tickets", tags=["tickets-admin"])


class AdminReplyReq(BaseModel):
    body: str
    internal: bool = False
    status: str = ""


class TicketStatusReq(BaseModel):
    status: str


class AssignReq(BaseModel):
    assignee: int = 0
    priority: str = Field(default="normal")


@admin.get("")
def admin_list(status: str = "", kind: str = "", q: str = "", admin_user: dict = Depends(admin_guard)):
    return {"ok": True, "tickets": tickets.list_all(status, kind, q), "stats": tickets.stats()}


@admin.get("/{ticket_id}")
def admin_detail(ticket_id: int, admin_user: dict = Depends(admin_guard)):
    try:
        t = tickets.get(ticket_id, include_internal=True)
    except ValueError as exc:
        raise HTTPException(404, detail=str(exc)) from exc
    tickets.mark_read(ticket_id, "admin")
    u = accounts.get_user(int(t["user_id"])) or {}
    return {"ok": True, "ticket": t, "user": u}


@admin.post("/{ticket_id}/reply")
def admin_reply(ticket_id: int, req: AdminReplyReq, admin_user: dict = Depends(admin_guard)):
    try:
        r = tickets.reply(ticket_id, int(admin_user["id"]), "admin", req.body,
                          visibility="internal" if req.internal else "all",
                          set_status=req.status or None)
    except ValueError as exc:
        raise HTTPException(400, detail=str(exc)) from exc
    return {"ok": True, **r}


@admin.post("/{ticket_id}/status")
def admin_status(ticket_id: int, req: TicketStatusReq, admin_user: dict = Depends(admin_guard)):
    try:
        return {"ok": True, **tickets.set_status(ticket_id, req.status)}
    except ValueError as exc:
        raise HTTPException(400, detail=str(exc)) from exc


@admin.post("/{ticket_id}/assign")
def admin_assign(ticket_id: int, req: AssignReq, admin_user: dict = Depends(admin_guard)):
    if req.priority not in tickets.PRIORITY_TEXT:
        raise HTTPException(400, detail="优先级不合法")
    with accounts._conn() as conn:  # noqa: SLF001
        conn.execute("UPDATE tickets_v2 SET assignee=?, priority=? WHERE id=?",
                     (int(req.assignee), req.priority, ticket_id))
        conn.commit()
    return {"ok": True, "id": ticket_id, "assignee": req.assignee, "priority": req.priority}


# ---------------------------------------------------------------------------
# 邀请码（用户侧）
# ---------------------------------------------------------------------------
# 为什么放在这个文件而不是 rewards 里
# ----------------------------------
# rewards 的邀请接口是**管理员**用的（能指定角色、附赠 GPU 与模型额度）。
# 用户自助邀请只有一件事：生成一个码、分享出去、看有几个人用上了。
# 两套权限混在同一个 router 前缀下，很容易把管理员能力漏给普通用户。
inv = APIRouter(prefix="/api/my/invites", tags=["invites"])


class InviteNewReq(BaseModel):
    source_tag: str = ""


@inv.get("")
def my_invites(user: dict = Depends(current_user)):
    uid = int(user.get("id") or 0)
    if not uid:
        raise HTTPException(401, detail="请先登录")
    from .. import rewards as rw

    rows = [r for r in rw.list_invites(uid)]
    invited = len(rows)
    # 「已激活」不是"码被用了"，而是"用这个码的人真的开始用了"。
    # 口径差别很大：码发出去被别人注册就算 used，但对方可能一次都没登录。
    # 这里按 last_seen 与注册时间差 > 0 判定为激活，比"used_by 非空"更接近真实价值。
    activated = 0
    for r in rows:
        if not r.get("used_by"):
            continue
        u2 = accounts.get_user(int(r["used_by"])) or {}
        if (u2.get("last_seen") or 0) > (u2.get("created_at") or 0):
            activated += 1
    return {"ok": True, "invites": rows, "invited": invited, "activated": activated,
            "bonus": {"inviter": rw.INVITE_BONUS_INVITER, "invitee": rw.INVITE_BONUS_INVITEE}}


@inv.post("")
def new_invite(req: InviteNewReq, user: dict = Depends(current_user)):
    uid = int(user.get("id") or 0)
    if not uid:
        raise HTTPException(401, detail="请先登录")
    from .. import rewards as rw

    # 普通用户自助邀请：角色固定 user、不附赠 GPU/模型额度（那是管理员才有的手牌）
    return {"ok": True, "invite": rw.create_invite(uid, role="user", compute=0,
                                                   note=req.source_tag.strip()[:40])}


@inv.patch("/{code}")
def edit_invite_tag(code: str, req: InviteNewReq, user: dict = Depends(current_user)):
    """改来源标签。只能改自己建的码——否则任何人都能去改别人邀请记录的分类。"""
    uid = int(user.get("id") or 0)
    if not uid:
        raise HTTPException(401, detail="请先登录")
    with accounts._conn() as conn:  # noqa: SLF001
        row = conn.execute("SELECT created_by FROM invites_v2 WHERE code=?", (code,)).fetchone()
        if not row or int(row["created_by"]) != uid:
            raise HTTPException(404, detail="邀请码不存在")
        conn.execute("UPDATE invites_v2 SET note=? WHERE code=?",
                     (req.source_tag.strip()[:40], code))
        conn.commit()
    return {"ok": True, "code": code, "source_tag": req.source_tag.strip()[:40]}


# ---------------------------------------------------------------------------
# 附件
# ---------------------------------------------------------------------------
@router.post("/{ticket_id}/attachments")
async def upload_attachment(ticket_id: int, file: UploadFile = File(...),
                            user: dict = Depends(current_user)):
    """上传工单附件。

    分块读、边读边判大小：``await file.read()`` 一次性读进内存的话，
    用户传一个 2GB 的文件会直接把服务撑爆（本地版没有反向代理挡在前面）。
    """
    uid = int(user.get("id") or 0)
    t = _own(ticket_id, uid, user)
    if t["status"] == "closed":
        raise HTTPException(400, detail="工单已关闭，不能再上传附件")

    # 先按后缀拒一批，避免把明显不合规的文件整个读进来
    try:
        ticket_files.check_name(file.filename or "")
    except ValueError as exc:
        raise HTTPException(400, detail=str(exc)) from exc

    buf = bytearray()
    while True:
        chunk = await file.read(1 << 20)
        if not chunk:
            break
        buf.extend(chunk)
        if len(buf) > ticket_files.MAX_FILE:
            raise HTTPException(413, detail=(
                f"单个附件不能超过 {ticket_files.MAX_FILE // 1024 // 1024} MB"))
    if not buf:
        raise HTTPException(400, detail="空文件")

    try:
        d = ticket_files.save(ticket_id, uid, file.filename or "", bytes(buf),
                              file.content_type or "")
    except ValueError as exc:
        raise HTTPException(400, detail=str(exc)) from exc
    return {"ok": True, "file": d}


@router.get("/{ticket_id}/attachments")
def list_attachments(ticket_id: int, user: dict = Depends(current_user)):
    _own(ticket_id, int(user.get("id") or 0), user)
    return {"ok": True, "files": ticket_files.list_for(ticket_id)}


@router.get("/attachments/{file_id}")
def download_attachment(file_id: int, user: dict = Depends(current_user)):
    """下载附件。

    鉴权口径与工单一致：本人或管理员。不能只凭 file_id 就给文件 ——
    id 是自增的，猜一串数字就能把别人的截图全下下来。
    """
    owner = ticket_files.owner_of(file_id)
    uid = int(user.get("id") or 0)
    if owner != uid and user.get("role") != "admin":
        raise HTTPException(404, detail="附件不存在")
    try:
        p, orig = ticket_files.path_of(file_id)
    except ValueError as exc:
        raise HTTPException(404, detail=str(exc)) from exc
    return FileResponse(p, filename=orig, media_type="application/octet-stream")
