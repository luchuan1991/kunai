"""科研工具开放平台 API。

权限边界见 ``tool_platform`` 模块头部的表格。这里只做三件事：
参数校验、身份取自 token、把业务逻辑转给 ``tool_platform``。
所有写操作（编辑/审核/可见性/删除/分组）都挂 ``admin_guard``——
**普通用户的写入口只有 ``/tools/requests``（提交申请）一处**。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import accounts, tool_platform as tp
from ..auth_dep import admin_guard, current_user, optional_user

# 前缀用 /api/open —— 不要用 /api/tools：那个前缀已被「科研工具箱」
# (app/api/tools.py) 占用，撞上去会让新接口被老路由先吃掉（实测返回的是影像工具目录）。
router = APIRouter(prefix="/api/open", tags=["open-platform"])


# ---------------------------------------------------------------------------
# 浏览（普通用户可见范围内的）
# ---------------------------------------------------------------------------
@router.get("/catalog")
def browse(q: str = "", kind: str | None = None, discipline: str | None = None,
           status: str | None = None, user: dict = Depends(optional_user)):
    uid = int(user.get("id") or 0)
    if not uid and user.get("role") != "admin":
        # 未登录也能看公开工具（门户展示用），但只给 public 且已发布的
        items = [t for t in _public_only() if _match(t, q, kind, discipline)]
        return {"ok": True, "items": items, "mine": [], "stats": tp.stats(),
                "can_manage": False, "logged_in": False}
    items = tp.list_tools(user, status=status, kind=kind, q=q, discipline=discipline)
    mine = [t for t in tp.list_tools(user) if int(t["owner_id"]) == uid]
    return {"ok": True, "items": items, "mine": mine, "stats": tp.stats(),
            "can_manage": user.get("role") == "admin", "logged_in": True}


def _public_only() -> list[dict]:
    guest = {"id": 0, "role": "guest"}
    return [t for t in tp.list_tools(guest) if t["visibility"] == "public"]


def _match(t: dict, q: str, kind: str | None, discipline: str | None) -> bool:
    if kind and t["kind"] != kind:
        return False
    if discipline and discipline != "全部" and t["discipline"] != discipline:
        return False
    if q:
        blob = (t["name"] + t["summary"] + t["slug"] + ",".join(t["tags"])).lower()
        return q.lower() in blob
    return True


@router.get("/detail/{tool_id}")
def detail(tool_id: int, user: dict = Depends(optional_user)):
    t = tp.get_tool(tool_id)
    # 不可见一律 404，不返回 403：403 等于告诉对方"这里有个东西你看不到"
    if not t or not tp.can_read(t, user):
        raise HTTPException(status_code=404, detail="工具不存在")
    with accounts._conn() as conn:  # noqa: SLF001
        groups = [dict(r) for r in conn.execute(
            "SELECT g.id, g.name FROM tool_group_links l JOIN tool_groups g"
            " ON g.id=l.group_id WHERE l.tool_id=?", (tool_id,)).fetchall()]
        users = [dict(r) for r in conn.execute(
            "SELECT g.user_id, u.nickname FROM tool_grants g LEFT JOIN users u"
            " ON u.id=g.user_id WHERE g.tool_id=?", (tool_id,)).fetchall()]
    t["visible_groups"] = groups
    t["visible_users"] = users
    return {"ok": True, "tool": t}


# ---------------------------------------------------------------------------
# 普通用户：提交申请
# ---------------------------------------------------------------------------
class SubmitReq(BaseModel):
    kind: str = Field(default="new", description="new | maintenance")
    tool_id: int = 0
    payload: dict = Field(default_factory=dict)
    note: str = ""


@router.post("/requests")
def submit(req: SubmitReq, user: dict = Depends(current_user)):
    uid = int(user.get("id") or 0)
    if not uid:
        raise HTTPException(status_code=401, detail="请先登录后再提交")
    if req.kind == "maintenance":
        t = tp.get_tool(req.tool_id)
        if not t or not tp.can_read(t, user):
            raise HTTPException(status_code=404, detail="工具不存在")
    if req.kind == "new" and not (req.payload.get("name") or "").strip():
        raise HTTPException(status_code=400, detail="请填写工具名称")
    try:
        return {"ok": True, **tp.submit_request(req.kind, uid, req.payload,
                                                req.tool_id, req.note)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/requests/mine")
def my_requests(user: dict = Depends(current_user)):
    uid = int(user.get("id") or 0)
    if not uid:
        return {"ok": True, "requests": []}
    return {"ok": True, "requests": tp.list_requests(user_id=uid)}


# ---------------------------------------------------------------------------
# 管理员：工具 CRUD
# ---------------------------------------------------------------------------
class ToolReq(BaseModel):
    name: str = ""
    slug: str = ""
    kind: str = "tool"
    summary: str = ""
    readme: str = ""
    entry: str = ""
    category: str = ""
    discipline: str = "通用"
    tags: list[str] = Field(default_factory=list)
    version: str = "0.1.0"


@router.post("/admin/create")
def admin_create(req: ToolReq, admin: dict = Depends(admin_guard)):
    """管理员直接建工具：默认 draft，需显式发布（走 publish）。"""
    data = req.model_dump()
    if not data["name"].strip():
        raise HTTPException(status_code=400, detail="请填写工具名称")
    data["slug"] = data["slug"] or _slugify(data["name"])
    try:
        t = tp.create_tool(data, int(admin["id"]), status="draft")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "tool": t}


def _slugify(name: str) -> str:
    import re

    s = re.sub(r"[^0-9a-zA-Z\u4e00-\u9fa5]+", "-", name.strip()).strip("-").lower()
    return s or "tool"


@router.put("/admin/{tool_id}")
def admin_update(tool_id: int, req: ToolReq, admin: dict = Depends(admin_guard)):
    try:
        return {"ok": True, "tool": tp.update_tool(tool_id, req.model_dump())}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


class VisibilityReq(BaseModel):
    visibility: str
    user_ids: list[int] = Field(default_factory=list)
    group_ids: list[int] = Field(default_factory=list)


@router.post("/admin/{tool_id}/visibility")
def admin_visibility(tool_id: int, req: VisibilityReq, admin: dict = Depends(admin_guard)):
    try:
        return {"ok": True, "tool": tp.set_visibility(tool_id, req.visibility,
                                                      req.user_ids, req.group_ids)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/admin/{tool_id}/publish")
def admin_publish(tool_id: int, note: str = "", admin: dict = Depends(admin_guard)):
    try:
        return {"ok": True, "tool": tp.approve(tool_id, int(admin["id"]), note)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/admin/{tool_id}/unpublish")
def admin_unpublish(tool_id: int, note: str = "", admin: dict = Depends(admin_guard)):
    return {"ok": True, "tool": tp.unpublish(tool_id, note)}


@router.delete("/admin/{tool_id}")
def admin_delete(tool_id: int, admin: dict = Depends(admin_guard)):
    return {"ok": True, **tp.delete_tool(tool_id)}


# ---------------------------------------------------------------------------
# 管理员：审核申请
# ---------------------------------------------------------------------------
class ReviewReq(BaseModel):
    decision: str
    note: str = ""


@router.get("/admin/requests")
def admin_requests(status: str | None = None, admin: dict = Depends(admin_guard)):
    return {"ok": True, "requests": tp.list_requests(status=status), "stats": tp.stats()}


@router.post("/admin/requests/{req_id}/review")
def admin_review(req_id: int, req: ReviewReq, admin: dict = Depends(admin_guard)):
    try:
        return tp.review_request(req_id, req.decision, int(admin["id"]), req.note)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ---------------------------------------------------------------------------
# 管理员：用户组
# ---------------------------------------------------------------------------
class GroupReq(BaseModel):
    name: str
    note: str = ""


class MembersReq(BaseModel):
    user_ids: list[int] = Field(default_factory=list)


@router.get("/admin/groups")
def admin_groups(admin: dict = Depends(admin_guard)):
    return {"ok": True, "groups": tp.list_groups()}


@router.post("/admin/groups")
def admin_group_create(req: GroupReq, admin: dict = Depends(admin_guard)):
    try:
        return {"ok": True, "group": tp.create_group(req.name, req.note, int(admin["id"]))}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/admin/groups/{group_id}")
def admin_group_update(group_id: int, req: GroupReq, admin: dict = Depends(admin_guard)):
    return {"ok": True, **tp.update_group(group_id, req.name, req.note)}


@router.delete("/admin/groups/{group_id}")
def admin_group_delete(group_id: int, admin: dict = Depends(admin_guard)):
    return tp.delete_group(group_id)


@router.post("/admin/groups/{group_id}/members")
def admin_group_members(group_id: int, req: MembersReq, admin: dict = Depends(admin_guard)):
    try:
        return tp.set_group_members(group_id, req.user_ids)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/admin/users")
def admin_users(admin: dict = Depends(admin_guard)):
    """给"按用户 ID 建组"用的用户选择列表（只给 ID 与昵称，不泄露手机号）。"""
    return {"ok": True, "users": [{"id": u["id"], "nickname": u["nickname"],
                                  "role": u["role"]} for u in accounts.list_users(500)]}
