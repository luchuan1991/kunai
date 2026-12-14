"""科研工具开放平台：提交 → 审核 → 发布 → 可见性 → 下架。

权限边界（这个模块最重要的部分，写死在这里而不是散在路由里）
------------------------------------------------------------
| 动作                       | 普通用户 | 管理员 |
|---------------------------|---------|-------|
| 浏览工具                    | ✅ 仅自己可见的 | ✅ 全部 |
| 提交新工具 / 提交维护申请     | ✅       | ✅     |
| 编辑工具内容                | ❌       | ✅     |
| 审核通过 / 驳回             | ❌       | ✅     |
| 改可见性（public/group/user）| ❌       | ✅     |
| 删除 / 下架                 | ❌       | ✅     |
| 管理用户组与成员            | ❌       | ✅     |

工具状态机（`status`）
--------------------
```
       提交(create)            审核通过(approve)
draft ──────────► pending ───────────────────► published
                    │                             │
                    │ 驳回(reject)                 │ 下架(unpublish)
                    ▼                             ▼
                rejected                        offline
                    │                             │
                    └──── 用户修改后重新提交 ──────┘
```
* ``draft``：仅创建者与管理员可见（还没提交）；
* ``pending``：待审核，**不对外生效**——这是"不能直接生效"的硬约束；
* ``published``：正式发布，按可见性规则对用户开放；
* ``rejected``：驳回，创建者可改后重提；
* ``offline``：已下架，不再对外，可重新上架。

可见性（`visibility`）——只对 ``published`` 生效
---------------------------------------------
* ``public``：所有登录用户可见（默认）；
* ``group``：仅 `tool_groups` 里指定组的成员可见（可多组）；
* ``users``：仅 `tool_grants` 里点名的用户可见。
**不可见的用户连详情都拿不到 404**，不是"列表里隐藏但详情能打开"——
后者等于把内容泄露给任何知道 ID 的人。

维护申请
--------
普通用户对已发布工具提修改，走 ``maintenance`` 申请：内容进 `tool_requests`，
审核通过后**才**合并进工具本体。不做"直接改再审核"，因为那会在审核期间
让线上工具处于半改动状态。
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from typing import Any

from . import accounts

#: 状态与可见性的合法取值（路由层与前端都从这两个常量取，避免各写一份）
STATUSES = ("draft", "pending", "published", "rejected", "offline")
VISIBILITIES = ("public", "group", "users")
KINDS = ("tool", "skill", "database", "model", "pipeline",
         "projects", "datasets", "stats", "figures", "figlab")


SCHEMA = """
CREATE TABLE IF NOT EXISTS tools (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    slug          TEXT NOT NULL UNIQUE,
    name          TEXT NOT NULL,
    kind          TEXT NOT NULL DEFAULT 'tool',
    summary       TEXT NOT NULL DEFAULT '',
    readme        TEXT NOT NULL DEFAULT '',
    entry         TEXT NOT NULL DEFAULT '',        -- 可调用入口（如 medstats:table1）
    category      TEXT NOT NULL DEFAULT '',
    discipline    TEXT NOT NULL DEFAULT '通用',
    tags          TEXT NOT NULL DEFAULT '',        -- 逗号分隔
    status        TEXT NOT NULL DEFAULT 'draft',
    visibility    TEXT NOT NULL DEFAULT 'public',
    owner_id      INTEGER NOT NULL DEFAULT 0,      -- 创建者
    version       TEXT NOT NULL DEFAULT '0.1.0',
    review_note   TEXT NOT NULL DEFAULT '',
    reviewer_id   INTEGER NOT NULL DEFAULT 0,
    reviewed_at   REAL NOT NULL DEFAULT 0,
    published_at  REAL NOT NULL DEFAULT 0,
    installs      INTEGER NOT NULL DEFAULT 0,
    created_at    REAL NOT NULL,
    updated_at    REAL NOT NULL
);
-- 按用户点名的可见性
CREATE TABLE IF NOT EXISTS tool_grants (
    tool_id  INTEGER NOT NULL,
    user_id  INTEGER NOT NULL,
    added_at REAL NOT NULL,
    PRIMARY KEY (tool_id, user_id)
);
-- 用户组（按用户 ID 建）
CREATE TABLE IF NOT EXISTS tool_groups (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL UNIQUE,
    note        TEXT NOT NULL DEFAULT '',
    created_by  INTEGER NOT NULL DEFAULT 0,
    created_at  REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS tool_group_members (
    group_id  INTEGER NOT NULL,
    user_id   INTEGER NOT NULL,
    added_at  REAL NOT NULL,
    PRIMARY KEY (group_id, user_id)
);
-- 工具 ↔ 用户组（visibility=group 时生效，可多组）
CREATE TABLE IF NOT EXISTS tool_group_links (
    tool_id   INTEGER NOT NULL,
    group_id  INTEGER NOT NULL,
    PRIMARY KEY (tool_id, group_id)
);
-- 提交申请：新工具 or 维护
CREATE TABLE IF NOT EXISTS tool_requests (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    kind         TEXT NOT NULL,           -- new | maintenance
    tool_id      INTEGER NOT NULL DEFAULT 0,   -- maintenance 时指向原工具
    user_id      INTEGER NOT NULL,
    payload_json TEXT NOT NULL DEFAULT '{}',
    note         TEXT NOT NULL DEFAULT '',
    status       TEXT NOT NULL DEFAULT 'pending',   -- pending | approved | rejected
    reviewer_id  INTEGER NOT NULL DEFAULT 0,
    review_note  TEXT NOT NULL DEFAULT '',
    reviewed_at  REAL NOT NULL DEFAULT 0,
    created_at   REAL NOT NULL
);
-- 原件随提交保留。审核发布只切换当前版本，撤回、驳回均不改旧版文件。
CREATE TABLE IF NOT EXISTS tool_files (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id INTEGER NOT NULL REFERENCES tool_requests(id) ON DELETE CASCADE,
    tool_id INTEGER NOT NULL REFERENCES tools(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    size INTEGER NOT NULL,
    sha256 TEXT NOT NULL,
    content BLOB NOT NULL,
    UNIQUE(request_id, name)
);
CREATE INDEX IF NOT EXISTS idx_tool_files_tool ON tool_files(tool_id);
CREATE TABLE IF NOT EXISTS tool_releases (
    tool_id INTEGER PRIMARY KEY REFERENCES tools(id) ON DELETE CASCADE,
    request_id INTEGER NOT NULL REFERENCES tool_requests(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_tools_status ON tools(status, visibility);
CREATE INDEX IF NOT EXISTS idx_req_status ON tool_requests(status, created_at DESC);
"""


def init_db() -> None:
    accounts.init_db()
    with accounts._conn() as conn:  # noqa: SLF001
        conn.executescript(SCHEMA)
        conn.commit()


# ---------------------------------------------------------------------------
# 可见性判定（唯一实现，任何地方都不要另写一套）
# ---------------------------------------------------------------------------
def visible_ids(user: dict) -> set[int]:
    """返回该用户**能看到**的工具 id 集合。

    规则：public 全开；group 看成员关系；users 看点名。
    管理员不过滤（返回空集表示"不过滤"，调用方需区分——所以用 None 表示全部）。
    这里返回 set 而不是布尔判定，是为了列表查询能一条 SQL 过滤掉不可见的，
    而不是把全部读出来再在 Python 里筛（那在数据量上来后会拖死）。
    """
    uid = int(user.get("id") or 0)
    if user.get("role") == "admin":
        raise ValueError("管理员不过滤，请用 admin_all()")
    with accounts._conn() as conn:  # noqa: SLF001
        rows = conn.execute(
            "SELECT t.id FROM tools t WHERE t.status='published' AND ("
            "  t.visibility='public'"
            "  OR (t.visibility='users' AND EXISTS(SELECT 1 FROM tool_grants g"
            "        WHERE g.tool_id=t.id AND g.user_id=?))"
            "  OR (t.visibility='group' AND EXISTS(SELECT 1 FROM tool_group_links l"
            "        JOIN tool_group_members m ON m.group_id=l.group_id"
            "        WHERE l.tool_id=t.id AND m.user_id=?)"
            "))", (uid, uid)).fetchall()
        own = conn.execute("SELECT id FROM tools WHERE owner_id=?", (uid,)).fetchall()
    return {r["id"] for r in rows} | {r["id"] for r in own}


def can_read(tool: dict, user: dict) -> bool:
    """单个工具的读权限。管理员、创建者、已发布且在看得到范围内。"""
    if user.get("role") == "admin":
        return True
    if int(tool.get("owner_id") or 0) == int(user.get("id") or 0):
        return True
    if tool.get("status") != "published":
        return False
    uid = int(user.get("id") or 0)
    vis = tool.get("visibility") or "public"
    if vis == "public":
        return True
    with accounts._conn() as conn:  # noqa: SLF001
        if vis == "users":
            return bool(conn.execute("SELECT 1 FROM tool_grants WHERE tool_id=? AND user_id=?",
                                     (tool["id"], uid)).fetchone())
        return bool(conn.execute(
            "SELECT 1 FROM tool_group_links l JOIN tool_group_members m"
            " ON m.group_id=l.group_id WHERE l.tool_id=? AND m.user_id=?",
            (tool["id"], uid)).fetchone())


# ---------------------------------------------------------------------------
# 工具 CRUD
# ---------------------------------------------------------------------------
FIELDS = ("slug", "name", "kind", "summary", "readme", "entry", "category",
          "discipline", "tags", "version")


def _row(r) -> dict:
    d = dict(r)
    d["tags"] = [t for t in (d.get("tags") or "").split(",") if t]
    return d


def get_tool(tool_id: int) -> dict | None:
    with accounts._conn() as conn:  # noqa: SLF001
        r = conn.execute("SELECT * FROM tools WHERE id=?", (tool_id,)).fetchone()
    return _row(r) if r else None


def get_by_slug(slug: str) -> dict | None:
    with accounts._conn() as conn:  # noqa: SLF001
        r = conn.execute("SELECT * FROM tools WHERE slug=?", (slug,)).fetchone()
    return _row(r) if r else None


def create_tool(data: dict, owner_id: int, status: str = "draft",
                visibility: str = "public") -> dict:
    with accounts._conn() as conn:
        return _insert_tool(conn, data, owner_id, status, visibility)


def _insert_tool(conn: sqlite3.Connection, data: dict, owner_id: int,
                 status: str, visibility: str = "public") -> dict:
    if status not in STATUSES:
        raise ValueError(f"非法状态 {status}")
    if visibility not in VISIBILITIES:
        raise ValueError(f"非法可见性 {visibility}")
    slug = (data.get("slug") or "").strip()
    if not slug:
        raise ValueError("缺少 slug")
    tags = data.get("tags") or ""
    if isinstance(tags, list):
        tags = ",".join(tags)
    # 显式逐字段取值，不用循环推导：NOT NULL 列一旦漏了就会抛 IntegrityError，
    # 而错误信息只说"某个列是 NULL"，不说是哪一步漏的（踩过 tools.readme）。
    row = {
        "slug": slug,
        "name": (data.get("name") or slug).strip(),
        "kind": data.get("kind") or "tool",
        "summary": data.get("summary") or "",
        "readme": data.get("readme") or "",
        "entry": data.get("entry") or "",
        "category": data.get("category") or "",
        "discipline": data.get("discipline") or "通用",
        "tags": tags,
        "version": data.get("version") or "0.1.0",
    }
    now = time.time()
    cols = list(row) + ["status", "visibility", "owner_id", "created_at", "updated_at"]
    vals = list(row.values()) + [status, visibility, owner_id, now, now]
    if conn.execute("SELECT 1 FROM tools WHERE slug=?", (slug,)).fetchone():
        raise ValueError(f"slug {slug} 已被占用")
    cursor = conn.execute(
        "INSERT INTO tools(" + ",".join(cols) + ") VALUES("
        + ",".join("?" * len(cols)) + ")", tuple(vals))
    return _tool_in(conn, cursor.lastrowid)


def _tool_in(conn: sqlite3.Connection, tool_id: int) -> dict:
    row = conn.execute("SELECT * FROM tools WHERE id=?", (tool_id,)).fetchone()
    if not row:
        raise ValueError("工具不存在")
    return _row(row)


def update_tool(tool_id: int, data: dict) -> dict:
    with accounts._conn() as conn:
        return _update_tool(conn, tool_id, data)


def _update_tool(conn: sqlite3.Connection, tool_id: int, data: dict) -> dict:
    """只更新白名单字段，状态和可见性走专用接口。"""
    cur = _tool_in(conn, tool_id)
    sets, vals = [], []
    for f in FIELDS:
        if f in data and data[f] is not None:
            v = data[f]
            if f == "tags" and isinstance(v, list):
                v = ",".join(v)
            sets.append(f"{f}=?")
            vals.append(v)
    if not sets:
        return cur
    sets.append("updated_at=?")
    vals.append(time.time())
    vals.append(tool_id)
    conn.execute(f"UPDATE tools SET {', '.join(sets)} WHERE id=?", tuple(vals))
    return _tool_in(conn, tool_id)


def delete_tool(tool_id: int) -> dict:
    """真删（连同授权记录）。日常请用 unpublish——删了没法审计谁用过。"""
    with accounts._conn() as conn:  # noqa: SLF001
        conn.execute("UPDATE tool_requests SET status='rejected',review_note='工具已删除',"
                     " reviewed_at=? WHERE tool_id=? AND status='pending'", (time.time(), tool_id))
        for t in ("tool_grants", "tool_group_links"):
            conn.execute(f"DELETE FROM {t} WHERE tool_id=?", (tool_id,))
        conn.execute("DELETE FROM tools WHERE id=?", (tool_id,))
        conn.commit()
    return {"ok": True, "deleted": tool_id}


def set_visibility(tool_id: int, visibility: str, user_ids: list[int] | None = None,
                   group_ids: list[int] | None = None) -> dict:
    """设定可见性。users / group 时必须给出对应名单，否则等于"谁都看不到"。

    这条校验很重要：设成 group 却没绑组，工具会静默消失，管理员只会觉得"发布失败"。
    """
    if visibility not in VISIBILITIES:
        raise ValueError(f"非法可见性 {visibility}")
    user_ids = user_ids or []
    group_ids = group_ids or []
    if visibility == "users" and not user_ids:
        raise ValueError("按用户可见时必须至少指定一个用户 ID")
    if visibility == "group" and not group_ids:
        raise ValueError("按用户组可见时必须至少指定一个组")
    now = time.time()
    with accounts._conn() as conn:  # noqa: SLF001
        conn.execute("UPDATE tools SET visibility=?, updated_at=? WHERE id=?",
                     (visibility, now, tool_id))
        conn.execute("DELETE FROM tool_grants WHERE tool_id=?", (tool_id,))
        conn.execute("DELETE FROM tool_group_links WHERE tool_id=?", (tool_id,))
        if visibility == "users":
            for uid in user_ids:
                conn.execute("INSERT OR IGNORE INTO tool_grants(tool_id,user_id,added_at)"
                             " VALUES(?,?,?)", (tool_id, int(uid), now))
        if visibility == "group":
            for gid in group_ids:
                conn.execute("INSERT OR IGNORE INTO tool_group_links(tool_id,group_id)"
                             " VALUES(?,?)", (tool_id, int(gid)))
        conn.commit()
    return get_tool(tool_id)  # type: ignore[return-value]


def approve(tool_id: int, reviewer_id: int, note: str = "") -> dict:
    with accounts._conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        request = conn.execute(
            "SELECT id FROM tool_requests WHERE tool_id=? AND kind='new' AND status='pending'",
            (tool_id,)).fetchone()
        if request:
            return _review(conn, request["id"], "approved", reviewer_id, note)["tool"]
        if _tool_in(conn, tool_id)["status"] == "rejected" and conn.execute(
            "SELECT 1 FROM tool_files WHERE tool_id=?", (tool_id,)
        ).fetchone():
            raise ValueError("该工具的文件已被驳回，请重新提交审核")
        return _publish(conn, tool_id, reviewer_id, note)


def _publish(conn: sqlite3.Connection, tool_id: int, reviewer_id: int, note: str) -> dict:
    cur = _tool_in(conn, tool_id)
    if cur["status"] not in ("draft", "pending", "offline", "rejected"):
        raise ValueError(f"当前状态 {cur['status']} 不可发布")
    now = time.time()
    conn.execute(
        "UPDATE tools SET status='published', reviewer_id=?, review_note=?,"
        " reviewed_at=?, published_at=?, updated_at=? WHERE id=?",
        (reviewer_id, note, now, now, now, tool_id))
    return _tool_in(conn, tool_id)


def reject(tool_id: int, reviewer_id: int, note: str = "") -> dict:
    with accounts._conn() as conn:
        conn.execute(
            "UPDATE tools SET status='rejected', reviewer_id=?, review_note=?,"
            " reviewed_at=?, updated_at=? WHERE id=?",
            (reviewer_id, note, time.time(), time.time(), tool_id))
        return _tool_in(conn, tool_id)


def unpublish(tool_id: int, note: str = "") -> dict:
    with accounts._conn() as conn:  # noqa: SLF001
        conn.execute("UPDATE tools SET status='offline', review_note=?, updated_at=?"
                     " WHERE id=?", (note, time.time(), tool_id))
        conn.commit()
    return get_tool(tool_id)  # type: ignore[return-value]


def list_tools(user: dict, status: str | None = None, kind: str | None = None,
               q: str = "", discipline: str | None = None) -> list[dict]:
    """列表：普通用户只看可见范围，管理员可全量（可带状态筛选）。"""
    sql = ["""SELECT tools.*,
              (SELECT nickname FROM users WHERE users.id=tools.owner_id) AS creator,
              (SELECT f.id FROM tool_releases v JOIN tool_files f ON f.request_id=v.request_id
               WHERE v.tool_id=tools.id AND f.name='figure.kunai.json' LIMIT 1) AS scene_file
              FROM tools WHERE 1=1"""]
    args: list = []
    if user.get("role") == "admin":
        if status:
            sql.append("AND status=?")
            args.append(status)
    else:
        ids = visible_ids(user)
        if not ids:
            return []
        sql.append("AND id IN (" + ",".join("?" * len(ids)) + ")")
        args += list(ids)
    if kind:
        sql.append("AND kind=?")
        args.append(kind)
    if discipline and discipline != "全部":
        sql.append("AND discipline=?")
        args.append(discipline)
    if q:
        sql.append("AND (name LIKE ? OR summary LIKE ? OR slug LIKE ? OR tags LIKE ?)")
        args += [f"%{q}%"] * 4
    sql.append("ORDER BY published_at DESC, id DESC")
    with accounts._conn() as conn:  # noqa: SLF001
        rows = conn.execute(" ".join(sql), tuple(args)).fetchall()
    return [_row(r) for r in rows]


# ---------------------------------------------------------------------------
# 提交申请
# ---------------------------------------------------------------------------
def submit_request(kind: str, user_id: int, payload: dict, tool_id: int = 0,
                   note: str = "", files: list[tuple[str, bytes]] | None = None) -> dict:
    """申请、待审工具和原件一起提交，任意一项失败都回滚。"""
    from .notify import notify

    if kind not in ("new", "maintenance"):
        raise ValueError("kind 只能是 new 或 maintenance")
    if kind == "maintenance" and not tool_id:
        raise ValueError("维护申请必须指定工具")
    tool = None
    with accounts._conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        cur = conn.execute(
            "INSERT INTO tool_requests(kind,tool_id,user_id,payload_json,note,created_at)"
            " VALUES(?,?,?,?,?,?)",
            (kind, tool_id, user_id, json.dumps(payload, ensure_ascii=False), note, time.time()))
        rid = int(cur.lastrowid)
        if kind == "new":
            base = _slugify(payload.get("slug") or payload.get("name")) or f"tool-{rid}"
            slug = base
            n = 1
            while conn.execute("SELECT 1 FROM tools WHERE slug=?", (slug,)).fetchone():
                n += 1
                slug = f"{base}-{n}"
            tool = _insert_tool(conn, {**payload, "slug": slug}, user_id, "pending")
            tool_id = tool["id"]
            conn.execute("UPDATE tool_requests SET tool_id=? WHERE id=?", (tool_id, rid))
            title = tool["name"]
        else:
            title = _tool_in(conn, tool_id)["name"]
        for name, content in files or []:
            conn.execute(
                "INSERT INTO tool_files(request_id,tool_id,name,size,sha256,content) VALUES(?,?,?,?,?,?)",
                (rid, tool_id, name, len(content), hashlib.sha256(content).hexdigest(), content))
        notify(user_id, "tool_request", "submitted", ref_type="tool_request", ref_id=rid,
               body=f"「{title}」已进入待审核队列。",
               payload={"tool_id": tool_id, "tool_name": title}, conn=conn)

    # 通知管理员有待审项。这一步失败不影响提交（提交本身已经成功），
    # 所以单独发、不放进上面的事务。
    try:
        from .notify import notify_admins as _na

        _na("tool_request", "submitted", ref_type="tool_request", ref_id=rid,
            title="有新的应用待审核",
            body=f"用户提交了「{title}」，请到创作中心审核。",
            payload={"tool_id": (tool or {}).get("id") or tool_id})
    except Exception:      # noqa: BLE001
        pass

    return {"request_id": rid, "kind": kind, "status": "pending",
            "tool": tool, "note": "已提交，等待管理员审核"}


def _slugify(name: str) -> str:
    """中文名转 slug：保留字母数字与汉字，其余折成短横。

    汉字保留是刻意的——用户看到 /api/open/detail/生存曲线比看到
    /api/open/detail/tool-17 更容易确认自己在看什么。
    """
    import re

    s = re.sub(r"[^0-9a-zA-Z\u4e00-\u9fa5]+", "-", str(name or "").strip()).strip("-")
    return s.lower()[:60]


def list_requests(status: str | None = None, user_id: int | None = None) -> list[dict]:
    sql = ("SELECT r.*, u.nickname submitter, t.name tool_name, t.status tool_status"
           " FROM tool_requests r LEFT JOIN users u ON u.id=r.user_id"
           " LEFT JOIN tools t ON t.id=r.tool_id WHERE 1=1")
    args: list = []
    if status:
        sql += " AND r.status=?"
        args.append(status)
    if user_id:
        sql += " AND r.user_id=?"
        args.append(user_id)
    sql += " ORDER BY r.id DESC"
    with accounts._conn() as conn:  # noqa: SLF001
        rows = conn.execute(sql, tuple(args)).fetchall()
        files = {}
        if rows:
            for file in conn.execute(
                "SELECT f.request_id, f.id, f.name, f.size, f.sha256 FROM tool_files f "
                "JOIN tool_requests r ON r.id=f.request_id "
                "WHERE (? IS NULL OR r.user_id=?) AND (? IS NULL OR r.status=?) ORDER BY f.id",
                (user_id, user_id, status or None, status or None)):
                files.setdefault(file["request_id"], []).append(dict(file))
    out = []
    for r in rows:
        d = dict(r)
        try:
            d["payload"] = json.loads(d.pop("payload_json") or "{}")
        except ValueError:
            d["payload"] = {}
        d["files"] = files.get(d["id"], [])
        out.append(d)
    return out


def release_files(tool_id: int) -> list[dict]:
    with accounts._conn() as conn:
        return [dict(row) for row in conn.execute(
            "SELECT f.id, f.name, f.size, f.sha256 FROM tool_files f "
            "JOIN tool_releases v ON v.tool_id=f.tool_id AND v.request_id=f.request_id "
            "WHERE f.tool_id=? ORDER BY f.id", (tool_id,))]


def download_file(file_id: int, user: dict) -> tuple[str, bytes] | None:
    """提交人及管理员可取原件，其他人只可取有权查看的已发布版本。"""
    with accounts._conn() as conn:
        conn.execute("BEGIN")
        row = conn.execute(
            "SELECT f.name, r.user_id, f.tool_id, v.request_id AS active_request "
            "FROM tool_files f JOIN tool_requests r ON r.id=f.request_id "
            "LEFT JOIN tool_releases v ON v.tool_id=f.tool_id AND v.request_id=f.request_id "
            "WHERE f.id=?", (file_id,)).fetchone()
        if not row:
            return None
        if user.get("role") != "admin" and user.get("id") != row["user_id"]:
            tool = _tool_in(conn, row["tool_id"])
            if not row["active_request"] or tool["status"] != "published" or not can_read(tool, user):
                return None
        data = conn.execute("SELECT content FROM tool_files WHERE id=?", (file_id,)).fetchone()
        return row["name"], data["content"]


def review_request(req_id: int, decision: str, reviewer_id: int, note: str = "") -> dict:
    """审核申请。通过 new → 工具发布；通过 maintenance → 把改动合并进工具。"""
    if decision not in ("approved", "rejected"):
        raise ValueError("decision 只能是 approved / rejected")
    with accounts._conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        return _review(conn, req_id, decision, reviewer_id, note)


def _review(conn: sqlite3.Connection, req_id: int, decision: str, reviewer_id: int, note: str) -> dict:
    from .notify import notify

    req = conn.execute("SELECT * FROM tool_requests WHERE id=?", (req_id,)).fetchone()
    if not req:
        raise ValueError("申请不存在")
    if req["status"] != "pending":
        raise ValueError("该申请已处理")
    try:
        payload = json.loads(req["payload_json"] or "{}")
    except ValueError:
        payload = {}
    tool_id = req["tool_id"]
    now = time.time()
    tool = None
    if decision == "approved":
        if req["kind"] == "maintenance":
            tool = _update_tool(conn, tool_id, payload)
        elif tool_id:
            tool = _publish(conn, tool_id, reviewer_id, note or "申请通过")
        else:
            tool = _insert_tool(conn, payload, req["user_id"], "published")
            tool_id = tool["id"]
        if conn.execute("SELECT 1 FROM tool_files WHERE request_id=?", (req_id,)).fetchone():
            conn.execute(
                "INSERT INTO tool_releases(tool_id,request_id) VALUES(?,?) "
                "ON CONFLICT(tool_id) DO UPDATE SET request_id=excluded.request_id",
                (tool_id, req_id))
    elif req["kind"] == "new" and tool_id:
        conn.execute(
            "UPDATE tools SET status='rejected', reviewer_id=?, review_note=?, "
            "reviewed_at=?, updated_at=? WHERE id=?",
            (reviewer_id, note or "申请未通过", now, now, tool_id))
    conn.execute("UPDATE tool_requests SET status=?, reviewer_id=?, review_note=?,"
                 " reviewed_at=?, tool_id=? WHERE id=?", (decision, reviewer_id, note, now, tool_id, req_id))
    notify(req["user_id"], "tool_request", decision, ref_type="tool_request", ref_id=req_id,
           body=note or ("你的申请已通过。" if decision == "approved" else "你的申请已被驳回。"),
           payload={"tool_id": tool_id, "tool_name": payload.get("name") or ""}, conn=conn)
    return {"ok": True, "request": req_id, "status": decision, "tool": tool}


# ---------------------------------------------------------------------------
# 用户组
# ---------------------------------------------------------------------------
def create_group(name: str, note: str, created_by: int) -> dict:
    name = (name or "").strip()
    if not name:
        raise ValueError("组名不能为空")
    now = time.time()
    with accounts._conn() as conn:  # noqa: SLF001
        try:
            cur = conn.execute("INSERT INTO tool_groups(name,note,created_by,created_at)"
                               " VALUES(?,?,?,?)", (name, note, created_by, now))
        except Exception as exc:  # noqa: BLE001 —— UNIQUE 冲突给一句人话
            raise ValueError(f"组名 {name} 已存在") from exc
        conn.commit()
        return {"id": int(cur.lastrowid), "name": name, "note": note, "members": []}


def list_groups() -> list[dict]:
    with accounts._conn() as conn:  # noqa: SLF001
        rows = conn.execute("SELECT * FROM tool_groups ORDER BY id").fetchall()
        out = []
        for r in rows:
            d = dict(r)
            mem = conn.execute(
                "SELECT m.user_id, u.nickname FROM tool_group_members m"
                " LEFT JOIN users u ON u.id=m.user_id WHERE m.group_id=? ORDER BY m.user_id",
                (r["id"],)).fetchall()
            d["members"] = [dict(x) for x in mem]
            d["member_ids"] = [x["user_id"] for x in mem]
            d["tools"] = [x["tool_id"] for x in conn.execute(
                "SELECT tool_id FROM tool_group_links WHERE group_id=?", (r["id"],)).fetchall()]
            out.append(d)
    return out


def update_group(group_id: int, name: str | None = None, note: str | None = None) -> dict:
    sets, vals = [], []
    if name:
        sets.append("name=?")
        vals.append(name.strip())
    if note is not None:
        sets.append("note=?")
        vals.append(note)
    if sets:
        vals.append(group_id)
        with accounts._conn() as conn:  # noqa: SLF001
            conn.execute(f"UPDATE tool_groups SET {', '.join(sets)} WHERE id=?", tuple(vals))
            conn.commit()
    return {"ok": True, "id": group_id}


def delete_group(group_id: int) -> dict:
    with accounts._conn() as conn:  # noqa: SLF001
        conn.execute("DELETE FROM tool_group_members WHERE group_id=?", (group_id,))
        conn.execute("DELETE FROM tool_group_links WHERE group_id=?", (group_id,))
        conn.execute("DELETE FROM tool_groups WHERE id=?", (group_id,))
        conn.commit()
    return {"ok": True, "deleted": group_id}


def set_group_members(group_id: int, user_ids: list[int]) -> dict:
    """整体替换成员（比逐个增删好对齐，前端一次提交即一份完整名单）。"""
    now = time.time()
    with accounts._conn() as conn:  # noqa: SLF001
        if not conn.execute("SELECT 1 FROM tool_groups WHERE id=?", (group_id,)).fetchone():
            raise ValueError("组不存在")
        conn.execute("DELETE FROM tool_group_members WHERE group_id=?", (group_id,))
        for uid in user_ids:
            conn.execute("INSERT OR IGNORE INTO tool_group_members(group_id,user_id,added_at)"
                         " VALUES(?,?,?)", (group_id, int(uid), now))
        conn.commit()
    return {"ok": True, "group_id": group_id, "count": len(set(user_ids))}


def group_by_name(name: str) -> dict | None:
    return next((g for g in list_groups() if g["name"] == name), None)


def stats() -> dict[str, Any]:
    with accounts._conn() as conn:  # noqa: SLF001
        by_status = {r["status"]: r["c"] for r in conn.execute(
            "SELECT status, COUNT(*) c FROM tools GROUP BY status").fetchall()}
        pend = conn.execute("SELECT COUNT(*) c FROM tool_requests WHERE status='pending'"
                            ).fetchone()["c"]
        groups = conn.execute("SELECT COUNT(*) c FROM tool_groups").fetchone()["c"]
    return {"by_status": by_status, "pending_requests": int(pend), "groups": int(groups)}
