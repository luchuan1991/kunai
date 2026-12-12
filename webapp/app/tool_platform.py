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

import json
import time
from typing import Any

from . import accounts

#: 状态与可见性的合法取值（路由层与前端都从这两个常量取，避免各写一份）
STATUSES = ("draft", "pending", "published", "rejected", "offline")
VISIBILITIES = ("public", "group", "users")
KINDS = ("tool", "skill", "database", "model", "pipeline")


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
    with accounts._conn() as conn:  # noqa: SLF001
        if conn.execute("SELECT 1 FROM tools WHERE slug=?", (slug,)).fetchone():
            raise ValueError(f"slug {slug} 已被占用")
        conn.execute(
            "INSERT INTO tools(" + ",".join(cols) + ") VALUES("
            + ",".join("?" * len(cols)) + ")", tuple(vals))
        conn.commit()
        tid = conn.execute("SELECT id FROM tools WHERE slug=?", (slug,)).fetchone()["id"]
    return get_tool(int(tid))  # type: ignore[return-value]


def update_tool(tool_id: int, data: dict) -> dict:
    """只更新白名单字段。**不允许**通过这里改 status/visibility——
    那两条必须走 approve/unpublish/set_visibility，否则审核与权限记录会被绕过。"""
    cur = get_tool(tool_id)
    if not cur:
        raise ValueError("工具不存在")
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
    with accounts._conn() as conn:  # noqa: SLF001
        conn.execute(f"UPDATE tools SET {', '.join(sets)} WHERE id=?", tuple(vals))
        conn.commit()
    return get_tool(tool_id)  # type: ignore[return-value]


def delete_tool(tool_id: int) -> dict:
    """真删（连同授权记录）。日常请用 unpublish——删了没法审计谁用过。"""
    with accounts._conn() as conn:  # noqa: SLF001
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
    """审核通过 → 立即发布。这是唯一能把 pending 推到 published 的入口。"""
    cur = get_tool(tool_id)
    if not cur:
        raise ValueError("工具不存在")
    # draft 也允许直接发布：管理员自己建的、或用户在"我的提交"里存草稿的，
    # 没有理由强迫他先"提交审核"再"审核通过"（那不是流程，是绕路）。
    if cur["status"] not in ("draft", "pending", "offline", "rejected"):
        raise ValueError(f"当前状态 {cur['status']} 不可发布")
    now = time.time()
    with accounts._conn() as conn:  # noqa: SLF001
        conn.execute(
            "UPDATE tools SET status='published', reviewer_id=?, review_note=?,"
            " reviewed_at=?, published_at=?, updated_at=? WHERE id=?",
            (reviewer_id, note, now, now, now, tool_id))
        conn.commit()
    return get_tool(tool_id)  # type: ignore[return-value]


def reject(tool_id: int, reviewer_id: int, note: str = "") -> dict:
    with accounts._conn() as conn:  # noqa: SLF001
        conn.execute(
            "UPDATE tools SET status='rejected', reviewer_id=?, review_note=?,"
            " reviewed_at=?, updated_at=? WHERE id=?",
            (reviewer_id, note, time.time(), time.time(), tool_id))
        conn.commit()
    return get_tool(tool_id)  # type: ignore[return-value]


def unpublish(tool_id: int, note: str = "") -> dict:
    with accounts._conn() as conn:  # noqa: SLF001
        conn.execute("UPDATE tools SET status='offline', review_note=?, updated_at=?"
                     " WHERE id=?", (note, time.time(), tool_id))
        conn.commit()
    return get_tool(tool_id)  # type: ignore[return-value]


def list_tools(user: dict, status: str | None = None, kind: str | None = None,
               q: str = "", discipline: str | None = None) -> list[dict]:
    """列表：普通用户只看可见范围，管理员可全量（可带状态筛选）。"""
    sql = ["SELECT * FROM tools WHERE 1=1"]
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
                   note: str = "") -> dict:
    """普通用户提交。``kind=new`` 会同时建一条 draft/pending 的工具占位，
    这样用户能在"我的提交"里看到进度，而不是提交完就消失了。"""
    if kind not in ("new", "maintenance"):
        raise ValueError("kind 只能是 new 或 maintenance")
    now = time.time()
    if kind == "maintenance" and not tool_id:
        raise ValueError("维护申请必须指定工具")
    with accounts._conn() as conn:  # noqa: SLF001
        cur = conn.execute(
            "INSERT INTO tool_requests(kind,tool_id,user_id,payload_json,note,created_at)"
            " VALUES(?,?,?,?,?,?)",
            (kind, tool_id, user_id, json.dumps(payload, ensure_ascii=False), note, now))
        conn.commit()
        rid = int(cur.lastrowid)
    tool = None
    if kind == "new":
        data = dict(payload)
        base = (data.get("slug") or data.get("name") or f"tool-{rid}").strip()
        # 用户提交时通常只填中文名，slug 由后端生成：
        # 中文名直接当 slug 在 URL 里会被转义得很长，且重名概率高，
        # 所以统一 slugify + 去重后缀。
        base = _slugify(base) or f"tool-{rid}"
        slug = base
        n = 1
        while get_by_slug(slug):
            n += 1
            slug = f"{base}-{n}"
        data["slug"] = slug
        # 提交即进入 pending：**不生效**，只有管理员 approve 才会进 published
        tool = create_tool(data, user_id, status="pending")
        # 必须把 tool_id 回写到申请上：否则审核通过时找不到"要发布哪个工具"，
        # 会退化成用 payload 重新建一个（slug 已占 → 报"缺少 slug"，很难查）。
        # 顺带把"已收到"通知写在同一事务里，让"申请存在"与"用户知道申请存在"一致。
        from .notify import notify

        with accounts._conn() as conn:  # noqa: SLF001
            conn.execute("UPDATE tool_requests SET tool_id=? WHERE id=?",
                         (tool["id"], rid))
            notify(user_id, "tool_request", "submitted", ref_type="tool_request",
                   ref_id=rid, body=f"「{data.get('name') or '未命名工具'}」已进入待审核队列。",
                   payload={"tool_id": tool["id"], "tool_name": data.get("name") or ""},
                   conn=conn)
            conn.commit()
    else:
        from .notify import notify

        notify(user_id, "tool_request", "submitted", ref_type="tool_request", ref_id=rid,
               body=f"对「{payload.get('name') or '工具'}」的维护申请已提交，等待审核。",
               payload={"tool_id": tool_id, "tool_name": payload.get("name") or ""})

    # 通知管理员有待审项。这一步失败不影响提交（提交本身已经成功），
    # 所以单独发、不放进上面的事务。
    try:
        from .notify import notify_admins as _na

        _na("tool_request", "submitted", ref_type="tool_request", ref_id=rid,
            title="有新的工具申请待审核",
            body=f"用户提交了「{payload.get('name') or '未命名工具'}」，请到工具开放平台的管理台处理。",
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
    out = []
    for r in rows:
        d = dict(r)
        try:
            d["payload"] = json.loads(d.pop("payload_json") or "{}")
        except ValueError:
            d["payload"] = {}
        out.append(d)
    return out


def review_request(req_id: int, decision: str, reviewer_id: int, note: str = "") -> dict:
    """审核申请。通过 new → 工具发布；通过 maintenance → 把改动合并进工具。"""
    if decision not in ("approved", "rejected"):
        raise ValueError("decision 只能是 approved / rejected")
    now = time.time()
    with accounts._conn() as conn:  # noqa: SLF001
        r = conn.execute("SELECT * FROM tool_requests WHERE id=?", (req_id,)).fetchone()
        if not r:
            raise ValueError("申请不存在")
        if r["status"] != "pending":
            raise ValueError("该申请已处理")
        req = dict(r)

    try:
        payload = json.loads(req["payload_json"] or "{}")
    except ValueError:
        payload = {}

    # **先做业务动作，再改申请状态**。
    # 之前的顺序反了（先 commit 状态、后 approve 工具）：一旦 approve 抛错，
    # 申请已经是"已通过"，工具却没发布——用户会永远等一个不存在的工具，
    # 而管理员重试会被告知"该申请已处理"。这类半完成状态人工排查极难。
    tool = None
    if decision == "approved":
        if req["kind"] == "new" and req["tool_id"]:
            tool = approve(int(req["tool_id"]), reviewer_id, note or "申请通过")
        elif req["kind"] == "new":
            tool = create_tool(payload, int(req["user_id"]), status="published")
        elif req["tool_id"]:
            tool = update_tool(int(req["tool_id"]), payload)
    elif req["kind"] == "new" and req["tool_id"]:
        reject(int(req["tool_id"]), reviewer_id, note or "申请未通过")

    with accounts._conn() as conn:  # noqa: SLF001
        conn.execute("UPDATE tool_requests SET status=?, reviewer_id=?, review_note=?,"
                     " reviewed_at=? WHERE id=?", (decision, reviewer_id, note, now, req_id))
        # 通知与状态变更**同一个事务**：分开写会出现"审核成功但没通知"，
        # 用户永远不知道自己被拒，会跑来问。
        from .notify import notify

        notify(int(req["user_id"]), "tool_request", decision,
               ref_type="tool_request", ref_id=req_id,
               body=(note or ("你的申请已通过，工具已发布。"
                              if decision == "approved" else "你的申请未通过。")),
               payload={"tool_id": (tool or {}).get("id") or req["tool_id"],
                        "tool_name": payload.get("name") or ""},
               conn=conn)
        conn.commit()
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
