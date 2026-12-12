"""站内通知：谁、因为什么、哪一条、什么时候、看没看过。

## 为什么通知要独立成表，而不是"读取时实时算出来"

实时算（比如"查我的提交，状态变了就显示红点"）看起来省一张表，但做不到两件事：
- **已读**：用户点开看过之后，红点该消失。实时算没法记住"看过"；
- **历史**：审核人改了一次决定（通过 → 撤回 → 再通过），用户需要看到三次事件，
  而实时算只能看到当前状态。

## 与业务同事务写

`notify()` 由调用方在**同一个事务**里调用（传入 conn）。分两次写会出现
"审核成功了但通知没发出去"——用户永远不知道自己被拒了，会来问。
"""

from __future__ import annotations

import json
import time
from typing import Any

from . import accounts

SCHEMA = """
CREATE TABLE IF NOT EXISTS notifications (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL,
    kind       TEXT NOT NULL,               -- tool_request | contribution | system
    event      TEXT NOT NULL,               -- submitted | approved | rejected | ...
    title      TEXT NOT NULL,
    body       TEXT NOT NULL DEFAULT '',
    ref_type   TEXT NOT NULL DEFAULT '',    -- tool_request | contribution | tool
    ref_id     INTEGER NOT NULL DEFAULT 0,
    payload    TEXT NOT NULL DEFAULT '{}',
    read_at    REAL,
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_notif_user ON notifications(user_id, read_at, created_at);
CREATE INDEX IF NOT EXISTS idx_notif_ref ON notifications(ref_type, ref_id);
"""

#: 事件 → 文案模板。用集中模板而不是各调用点自己拼字符串：
#: 同一个事件在不同地方出现时，措辞必须一致。

EVENT_TEXT = {
    ("tool_request", "submitted"): ("提交已收到", "你的工具申请已进入待审核队列，审核完成后会再通知你。"),
    ("tool_request", "in_review"): ("开始审核", "管理员正在审核你的工具申请。"),
    ("tool_request", "approved"): ("审核通过", "你的工具已发布，现在可以在工具开放平台中看到并使用了。"),
    ("tool_request", "rejected"): ("审核未通过", "你的工具申请未通过审核，理由见下。可按提示修改后重新提交。"),
    ("tool_request", "need_info"): ("需要补充材料", "管理员认为信息不足，请补充后重新提交。"),
    ("tool_request", "offline"): ("工具已下架", "你的工具已被管理员下架，如需恢复请联系管理员。"),
    ("contribution", "submitted"): ("贡献已登记", "感谢贡献，已生成编号，审核结果会通知你。"),
    ("contribution", "approved"): ("贡献已采纳", "你的贡献已被采纳。"),
    ("contribution", "rejected"): ("贡献未采纳", "你的贡献未被采纳，理由见下。"),
    ("system", "notice"): ("系统通知", ""),
    # 工单：用户提交 / 客服回复 / 状态变更 / 新工单（发给管理员）
    ("ticket", "new"): ("新工单待处理", "有一条新的用户工单，请在管理后台处理。"),
    ("ticket", "reply"): ("工单有新回复", ""),
    ("ticket", "status"): ("工单状态更新", ""),
    # 管理后台动作：发放额度 / 套餐变更 / 退款
    ("system", "grant"): ("收到额度", ""),
    ("system", "plan_changed"): ("套餐已变更", ""),
    ("system", "refund"): ("订单已退款", ""),
}


def init_db() -> None:
    accounts.init_db()
    with accounts._conn() as conn:  # noqa: SLF001
        conn.executescript(SCHEMA)
        conn.commit()


def notify(user_id: int, kind: str, event: str, *, ref_type: str = "", ref_id: int = 0,
           title: str = "", body: str = "", payload: dict | None = None,
           conn=None) -> int:
    """写一条通知。``conn`` 非空时复用调用方的事务（推荐）。

    返回通知 id。**不抛异常**：通知失败不该让审核动作回滚——
    审核本身是业务，通知是附带结果。写不进去记一行日志，人还能在列表里看到状态。
    """
    now = time.time()
    t, b = EVENT_TEXT.get((kind, event), ("", ""))
    title = title or t or event
    body = body or b
    sql = ("INSERT INTO notifications(user_id,kind,event,title,body,ref_type,ref_id,"
           "payload,created_at) VALUES(?,?,?,?,?,?,?,?,?)")
    args = (int(user_id), kind, event, title[:200], body[:2000], ref_type,
            int(ref_id), json.dumps(payload or {}, ensure_ascii=False)[:4000], now)
    if conn is not None:
        cur = conn.execute(sql, args)
        return int(cur.lastrowid)
    with accounts._conn() as c:  # noqa: SLF001
        cur = c.execute(sql, args)
        c.commit()
        return int(cur.lastrowid)


def list_for(user_id: int, limit: int = 30, unread_only: bool = False) -> list[dict]:
    sql = ("SELECT * FROM notifications WHERE user_id=?"
           + (" AND read_at IS NULL" if unread_only else "")
           + " ORDER BY created_at DESC LIMIT ?")
    with accounts._conn() as conn:  # noqa: SLF001
        rows = conn.execute(sql, (int(user_id), max(1, min(int(limit), 200)))).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        try:
            d["payload"] = json.loads(d.get("payload") or "{}")
        except (TypeError, ValueError):
            d["payload"] = {}
        d["unread"] = d.get("read_at") is None
        out.append(d)
    return out


def unread_count(user_id: int) -> int:
    with accounts._conn() as conn:  # noqa: SLF001
        row = conn.execute("SELECT COUNT(*) c FROM notifications"
                           " WHERE user_id=? AND read_at IS NULL", (int(user_id),)).fetchone()
    return int(row["c"])


def mark_read(user_id: int, ids: list[int] | None = None) -> int:
    """标记已读。``ids`` 为空则全部已读。返回变更条数。"""
    now = time.time()
    with accounts._conn() as conn:  # noqa: SLF001
        if ids:
            ph = ",".join("?" * len(ids))
            cur = conn.execute(f"UPDATE notifications SET read_at=? WHERE user_id=?"
                               f" AND read_at IS NULL AND id IN ({ph})",
                               (now, int(user_id), *[int(i) for i in ids]))
        else:
            cur = conn.execute("UPDATE notifications SET read_at=? WHERE user_id=?"
                               " AND read_at IS NULL", (now, int(user_id)))
        conn.commit()
        return cur.rowcount


def notify_admins(kind: str, event: str, *, ref_type: str = "", ref_id: int = 0,
                  title: str = "", body: str = "", payload: dict | None = None,
                  conn=None) -> int:
    """给所有管理员发通知（新提交待审时用）。

    一次写多条，条数是管理员人数——一般个位数，不用批处理。
    """
    with accounts._conn() as c:  # noqa: SLF001
        rows = c.execute("SELECT id FROM users WHERE role='admin' AND status='active'").fetchall()
    n = 0
    for r in rows:
        try:
            notify(int(r["id"]), kind, event, ref_type=ref_type, ref_id=ref_id,
                   title=title, body=body, payload=payload, conn=conn)
            n += 1
        except Exception:      # noqa: BLE001
            pass
    return n


def cleanup_old(days: int = 90) -> int:
    """删掉过期已读通知。未读的永远不删——哪怕一年前，用户还没看到。"""
    cut = time.time() - days * 86400
    with accounts._conn() as conn:  # noqa: SLF001
        cur = conn.execute("DELETE FROM notifications WHERE read_at IS NOT NULL"
                           " AND read_at < ?", (cut,))
        conn.commit()
        return cur.rowcount


def stats(user_id: int) -> dict[str, Any]:
    """通知概览：总数、未读、按事件分组。给前端画小红点与筛选用。"""
    with accounts._conn() as conn:  # noqa: SLF001
        total = conn.execute("SELECT COUNT(*) c FROM notifications WHERE user_id=?",
                             (int(user_id),)).fetchone()["c"]
        rows = conn.execute("SELECT event, COUNT(*) n FROM notifications WHERE user_id=?"
                            " AND read_at IS NULL GROUP BY event", (int(user_id),)).fetchall()
    return {"total": int(total), "unread": unread_count(user_id),
            "by_event": {r["event"]: int(r["n"]) for r in rows}}
