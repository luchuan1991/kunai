"""工单系统：用户提问 → 管理员回复 → 状态流转。

为什么重做而不是在 ``accounts.tickets`` 上加两列
------------------------------------------------
原来那张表只有 ``(user_id, title, body, status, created_at)``，能记"有这么一件事"，
但记不了**对话**：用户追问、客服答复、内部备注都在同一根线上，
只有一张正文表的话，三次来回就会把正文变成一个谁都不敢改的文本块。

所以拆成两张：
- ``tickets``   工单本身（类型、状态、优先级、最近一次谁回的、关闭时间）
- ``ticket_msgs`` 每一条消息（用户 / 客服 / 内部备注三种可见性）

设计口径
--------
1. **状态只有四个**：open（待处理）→ in_progress（处理中）→ resolved（已解决）
   → closed（已关闭）。用户能「关闭」和「重新打开」，管理员能推进到 resolved。
   不多设"待用户确认"这类中间态——本地版没有自动超时机制，设了就会卡在那里没人动。
2. **内部备注 user 永远看不到**。用 ``visibility`` 字段区分，
   而不是靠前端不显示——前端不显示的功能，接口一调就露。
3. **首条消息就是工单正文**。不在 tickets 表里重复存 body，
   否则用户改了正文、消息列表里还是旧的，两边打架。
"""

from __future__ import annotations

import time
from typing import Any

from . import accounts, notify

SCHEMA = """
-- 工单：类型 / 状态 / 优先级 / 谁在处理
CREATE TABLE IF NOT EXISTS tickets_v2 (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL,
    kind        TEXT NOT NULL DEFAULT 'usage',   -- usage | cooperation | feedback | billing | bug
    title       TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'open',    -- open | in_progress | resolved | closed
    priority    TEXT NOT NULL DEFAULT 'normal',  -- low | normal | high | urgent
    assignee    INTEGER NOT NULL DEFAULT 0,      -- 处理人 user_id（0 = 未分配）
    order_no    TEXT NOT NULL DEFAULT '',        -- 关联订单（账单类工单用）
    task_id     TEXT NOT NULL DEFAULT '',        -- 关联任务（问题上报用）
    unread_admin INTEGER NOT NULL DEFAULT 1,     -- 管理员视角未读（用户有新消息）
    unread_user  INTEGER NOT NULL DEFAULT 0,     -- 用户视角未读（客服有新回复）
    created_at  REAL NOT NULL,
    updated_at  REAL NOT NULL,
    closed_at   REAL
);
CREATE INDEX IF NOT EXISTS idx_tv2_user ON tickets_v2(user_id, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_tv2_status ON tickets_v2(status, updated_at DESC);

-- 消息：一条工单一条线，visibility 决定谁能看见
CREATE TABLE IF NOT EXISTS ticket_msgs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id   INTEGER NOT NULL,
    author_id   INTEGER NOT NULL,                -- 0 = 系统
    author_role TEXT NOT NULL DEFAULT 'user',    -- user | admin | system
    visibility  TEXT NOT NULL DEFAULT 'all',     -- all | internal
    body        TEXT NOT NULL,
    created_at  REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_tmsg_ticket ON ticket_msgs(ticket_id, created_at);
"""

#: 类型 → 中文名。放在后端而不是前端，是因为管理台、用户页、通知三处都要用，
#: 前端各写一份迟早出现「类型叫法不一致」。
KINDS = {
    "usage": "产品使用问题",
    "cooperation": "企业合作",
    "feedback": "功能建议 & 问题反馈",
    "billing": "账单与退款",
    "bug": "故障上报",
}

STATUS_TEXT = {"open": "待处理", "in_progress": "处理中",
               "resolved": "已解决", "closed": "已关闭"}
PRIORITY_TEXT = {"low": "低", "normal": "普通", "high": "高", "urgent": "紧急"}

#: 用户新建工单时，正文框预填的模板（对应参考产品那几行灰字提示）。
#: 预填在**正文里**而不是 placeholder：手机上 placeholder 一输入就消失，
#: 用户会忘记该写什么，最后交上来一句"不能用"。
BODY_TEMPLATE = """遇到的问题：
相关任务（可贴任务链接）：
发生时间：

补充说明（可直接粘贴截图）：
"""


def init_db() -> None:
    accounts.init_db()
    with accounts._conn() as conn:  # noqa: SLF001
        conn.executescript(SCHEMA)
        conn.commit()
        _migrate_legacy(conn)


def _migrate_legacy(conn) -> None:
    """把老 tickets 表里有、新表里没有的搬过来（幂等）。

    老表只有 title/body/status，没有 kind。统一归到 ``usage``——
    猜类型猜错了比丢失工单更糟，归到"使用问题"至少语义安全。
    """
    try:
        old = conn.execute("SELECT id, user_id, title, body, status, created_at"
                           " FROM tickets").fetchall()
    except Exception:  # noqa: BLE001 —— 老表可能已被删
        return
    if not old:
        return
    for r in old:
        exists = conn.execute("SELECT 1 FROM tickets_v2 WHERE id=? AND user_id=?",
                              (r["id"], r["user_id"])).fetchone()
        if exists:
            continue
        conn.execute(
            "INSERT INTO tickets_v2(id,user_id,kind,title,status,created_at,updated_at)"
            " VALUES(?,?,?,?,?,?,?)",
            (r["id"], r["user_id"], "usage", r["title"],
             "closed" if r["status"] == "closed" else "open",
             r["created_at"], r["created_at"]))
        if r["body"]:
            conn.execute(
                "INSERT INTO ticket_msgs(ticket_id,author_id,author_role,visibility,body,"
                "created_at) VALUES(?,?,?,?,?,?)",
                (r["id"], r["user_id"], "user", "all", r["body"], r["created_at"]))
    conn.commit()


# ---------------------------------------------------------------------------
# 读写
# ---------------------------------------------------------------------------
def _row(t, conn) -> dict[str, Any]:
    d = dict(t)
    d["kind_text"] = KINDS.get(d["kind"], d["kind"])
    d["status_text"] = STATUS_TEXT.get(d["status"], d["status"])
    d["priority_text"] = PRIORITY_TEXT.get(d["priority"], d["priority"])
    n = conn.execute("SELECT COUNT(*) c FROM ticket_msgs WHERE ticket_id=? AND visibility='all'",
                     (d["id"],)).fetchone()["c"]
    d["msg_count"] = int(n)
    return d


def create(user_id: int, kind: str, title: str, body: str,
           order_no: str = "", task_id: str = "", priority: str = "normal") -> dict:
    if kind not in KINDS:
        raise ValueError(f"未知工单类型：{kind}")
    title = (title or "").strip()
    if not title:
        raise ValueError("标题不能为空")
    if len(title) > 120:
        title = title[:120]
    now = time.time()
    with accounts._conn() as conn:  # noqa: SLF001
        cur = conn.execute(
            "INSERT INTO tickets_v2(user_id,kind,title,priority,order_no,task_id,"
            "created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",
            (user_id, kind, title, priority, order_no.strip(), task_id.strip(), now, now))
        tid = int(cur.lastrowid)
        conn.execute(
            "INSERT INTO ticket_msgs(ticket_id,author_id,author_role,visibility,body,created_at)"
            " VALUES(?,?,?,?,?,?)",
            (tid, user_id, "user", "all", (body or "").strip(), now))
        conn.commit()
    notify.notify_admins("ticket", "new", ref_type="ticket", ref_id=tid,
                         title=f"新工单：{title}",
                         body=f"{KINDS[kind]} · 来自用户 #{user_id}")
    return {"id": tid, "status": "open", "kind": kind, "title": title}


def reply(ticket_id: int, author_id: int, role: str, body: str,
          visibility: str = "all", set_status: str | None = None) -> dict:
    """追加一条消息。``role='admin'`` 时默认把工单推进到 in_progress。

    为什么管理员一回复就自动变「处理中」：不自动的话，管理员每次都得手动改状态，
    实际用起来十次有九次忘了改，列表里全是「待处理」但底下已经聊了三轮。
    """
    body = (body or "").strip()
    if not body:
        raise ValueError("内容不能为空")
    if visibility not in ("all", "internal"):
        raise ValueError("visibility 只能是 all / internal")
    now = time.time()
    with accounts._conn() as conn:  # noqa: SLF001
        t = conn.execute("SELECT * FROM tickets_v2 WHERE id=?", (ticket_id,)).fetchone()
        if not t:
            raise ValueError("工单不存在")
        conn.execute(
            "INSERT INTO ticket_msgs(ticket_id,author_id,author_role,visibility,body,created_at)"
            " VALUES(?,?,?,?,?,?)",
            (ticket_id, author_id, role, visibility, body, now))
        new_status = t["status"]
        if set_status and set_status in STATUS_TEXT:
            new_status = set_status
        elif role == "admin" and t["status"] == "open" and visibility == "all":
            new_status = "in_progress"
        # 未读标记：客服回复给 all 才算用户有未读；内部备注不算
        unread_user = 1 if (role == "admin" and visibility == "all") else t["unread_user"]
        unread_admin = 0 if role == "admin" else t["unread_admin"]
        conn.execute(
            "UPDATE tickets_v2 SET status=?, updated_at=?, assignee=?,"
            " unread_user=?, unread_admin=? WHERE id=?",
            (new_status, now, int(author_id) if role == "admin" else t["assignee"],
             unread_user, unread_admin, ticket_id))
        conn.commit()
        uid = int(t["user_id"])
        title = t["title"]

    # 客服的公开回复要推送给用户；内部备注不发
    if role == "admin" and visibility == "all":
        try:
            notify.notify(uid, "ticket", "reply", ref_type="ticket", ref_id=ticket_id,
                          title=f"工单有新回复：{title}", body=body[:300])
        except Exception:  # noqa: BLE001
            pass
    return {"ticket_id": ticket_id, "status": new_status}


def set_status(ticket_id: int, status: str, by: int = 0) -> dict:
    if status not in STATUS_TEXT:
        raise ValueError(f"状态只能是 {' / '.join(STATUS_TEXT)}")
    now = time.time()
    with accounts._conn() as conn:  # noqa: SLF001
        t = conn.execute("SELECT user_id, title FROM tickets_v2 WHERE id=?",
                         (ticket_id,)).fetchone()
        if not t:
            raise ValueError("工单不存在")
        conn.execute("UPDATE tickets_v2 SET status=?, updated_at=?, closed_at=? WHERE id=?",
                     (status, now, now if status == "closed" else None, ticket_id))
        conn.commit()
    try:
        notify.notify(int(t["user_id"]), "ticket", "status", ref_type="ticket",
                      ref_id=ticket_id, title=f"工单状态更新：{t['title']}",
                      body=f"当前状态：{STATUS_TEXT[status]}")
    except Exception:  # noqa: BLE001
        pass
    return {"id": ticket_id, "status": status}


def messages(ticket_id: int, include_internal: bool = False) -> list[dict]:
    sql = ("SELECT m.*, u.nickname FROM ticket_msgs m LEFT JOIN users u ON u.id=m.author_id"
           " WHERE m.ticket_id=?"
           + ("" if include_internal else " AND m.visibility='all'")
           + " ORDER BY m.created_at, m.id")
    with accounts._conn() as conn:  # noqa: SLF001
        rows = conn.execute(sql, (ticket_id,)).fetchall()
    return [dict(r) for r in rows]


def get(ticket_id: int, include_internal: bool = False) -> dict:
    with accounts._conn() as conn:  # noqa: SLF001
        t = conn.execute(
            "SELECT t.*, u.nickname, a.nickname assignee_name FROM tickets_v2 t"
            " LEFT JOIN users u ON u.id=t.user_id LEFT JOIN users a ON a.id=t.assignee"
            " WHERE t.id=?", (ticket_id,)).fetchone()
        if not t:
            raise ValueError("工单不存在")
        d = _row(t, conn)
    d["messages"] = messages(ticket_id, include_internal)
    return d


def list_for_user(user_id: int, limit: int = 50) -> list[dict]:
    with accounts._conn() as conn:  # noqa: SLF001
        rows = conn.execute("SELECT * FROM tickets_v2 WHERE user_id=?"
                            " ORDER BY updated_at DESC LIMIT ?", (user_id, limit)).fetchall()
        out = [_row(r, conn) for r in rows]
    return out


def list_all(status: str = "", kind: str = "", q: str = "", limit: int = 200) -> list[dict]:
    where, args = [], []
    if status:
        where.append("t.status=?")
        args.append(status)
    if kind:
        where.append("t.kind=?")
        args.append(kind)
    if q:
        where.append("(t.title LIKE ? OR u.nickname LIKE ?)")
        args.extend([f"%{q}%", f"%{q}%"])
    sql = ("SELECT t.*, u.nickname FROM tickets_v2 t LEFT JOIN users u ON u.id=t.user_id"
           + (" WHERE " + " AND ".join(where) if where else "")
           + " ORDER BY CASE t.status WHEN 'open' THEN 0 WHEN 'in_progress' THEN 1"
             " WHEN 'resolved' THEN 2 ELSE 3 END, t.updated_at DESC LIMIT ?")
    args.append(limit)
    with accounts._conn() as conn:  # noqa: SLF001
        rows = conn.execute(sql, tuple(args)).fetchall()
        out = [_row(r, conn) for r in rows]
    return out


def stats() -> dict[str, Any]:
    with accounts._conn() as conn:  # noqa: SLF001
        by_status = {r["status"]: int(r["c"]) for r in conn.execute(
            "SELECT status, COUNT(*) c FROM tickets_v2 GROUP BY status").fetchall()}
        by_kind = {r["kind"]: int(r["c"]) for r in conn.execute(
            "SELECT kind, COUNT(*) c FROM tickets_v2 GROUP BY kind").fetchall()}
        unread = conn.execute("SELECT COUNT(*) c FROM tickets_v2 WHERE unread_admin=1"
                              " AND status!='closed'").fetchone()["c"]
    return {"by_status": by_status, "by_kind": by_kind, "unread_admin": int(unread),
            "total": sum(by_status.values())}


def mark_read(ticket_id: int, side: str = "admin") -> None:
    """清未读。``side='user'`` 是用户打开工单时清自己的那份。"""
    col = "unread_admin" if side == "admin" else "unread_user"
    with accounts._conn() as conn:  # noqa: SLF001
        conn.execute(f"UPDATE tickets_v2 SET {col}=0 WHERE id=?", (ticket_id,))
        conn.commit()
