"""用户资产视图：谁用了多少、钱交了没、额度还剩什么。

为什么单独一个模块而不是塞进 accounts
--------------------------------------
``accounts`` 是「身份与余额」的内核，它要保证登录、会话、算力加减的正确性；
而这里要回答的是**运营问题**：这个月谁在花钱、谁把钱交了但额度没到账、
哪个用户的算力快见底了。这类问题要跨 4 张表 join（users / ledger / grants / orders），
还要带上「任务跑了多少步、消耗多少算力、产出多少文件」——把它塞进 accounts 会让
那个模块从 500 行涨到 900 行，而它现在每个函数都能一眼看完。

三条口径（写在这里，免得各处算法漂移）
--------------------------------------
1. **"用过"以 ledger 为准，不以余额为准**。余额 = 赠送 + 充值 − 消耗，
   余额高不代表没用过（可能是刚发了 2 万算力）。消耗看 ``SUM(delta<0)``。
2. **"交钱"只认 status='paid'**。pending 是意向、cancelled 是放弃、refunded 是退过。
   把 pending 算进营收是最常见的自我欺骗。
3. **任务用量按 user_id 聚合，失败的任务也计入**。失败照样烧了算力和时间，
   把它排除会让人误以为这个用户很省。
"""

from __future__ import annotations

import time
from typing import Any

from . import accounts, rewards
from .agent_store import DB_PATH as AGENT_DB


def record_cloud_access(admin_id: int, owner_id: int, file_id: str = "") -> None:
    """空文件 ID 表示读取列表。仅记录账号与文件标识，避免将资料名称写进日志。"""
    with accounts._conn() as conn:
        conn.execute(
            "INSERT INTO admin_cloud_access(admin_id, owner_id, file_id, created_at) VALUES(?,?,?,?)",
            (admin_id, owner_id, file_id, time.time()),
        )


def cloud_access_history(limit: int) -> list[dict]:
    with accounts._conn() as conn:
        rows = conn.execute(
            "SELECT * FROM admin_cloud_access ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [
        {"at": row["created_at"], "kind": "cloud", "who": f"管理员 #{row['admin_id']}",
         "to": f"用户 #{row['owner_id']}", "ref": row["file_id"],
         "text": "请求下载云空间文件" if row["file_id"] else "查看云空间列表"}
        for row in rows
    ]


def _agent_conn():
    """智能体库是**另一个文件**（agent.db），不能和账号库 join。

    所以这里只做「按 user_id 取数 → 在 Python 里合并」，
    不做跨库 SQL。踩过一次坑：想在 SQL 里 join users，直接
    ``no such table: users``。
    """
    import sqlite3

    conn = sqlite3.connect(AGENT_DB, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def task_usage(user_id: int | None = None) -> dict[int, dict[str, Any]]:
    """按用户统计任务量：任务数、成功数、步数、算力消耗、产物数、最近活跃时间。

    ``user_id=None`` 时统计全部用户（管理台列表用）。
    """
    where = "WHERE t.user_id=?" if user_id is not None else ""
    args: tuple = (user_id,) if user_id is not None else ()
    out: dict[int, dict[str, Any]] = {}
    try:
        conn = _agent_conn()
    except Exception:  # noqa: BLE001 —— 库还没建好时不该让管理台整体 500
        return out
    try:
        rows = conn.execute(
            f"SELECT t.user_id, COUNT(*) n,"
            f" SUM(CASE WHEN t.status='done' THEN 1 ELSE 0 END) done,"
            f" SUM(CASE WHEN t.status='failed' THEN 1 ELSE 0 END) failed,"
            f" COALESCE(SUM(t.compute_spent),0) compute,"
            f" MAX(t.created_at) last_task"
            f" FROM tasks t {where} GROUP BY t.user_id", args).fetchall()
        for r in rows:
            out[int(r["user_id"])] = {
                "tasks": int(r["n"]), "tasks_done": int(r["done"]),
                "tasks_failed": int(r["failed"]), "task_compute": int(r["compute"]),
                "last_task": r["last_task"] or 0, "steps": 0, "artifacts": 0,
            }
        # 步数与产物数另外查：一次 join 三张表在小库上没问题，但 tasks 可能上千行，
        # 分开查更容易在慢的时候判断是哪张表的问题。
        step_rows = conn.execute(
            "SELECT t.user_id, COUNT(*) n, COALESCE(SUM(s.compute),0) c FROM steps s"
            " JOIN tasks t ON t.id=s.task_id"
            + (" WHERE t.user_id=?" if user_id is not None else "")
            + " GROUP BY t.user_id", args).fetchall()
        for r in step_rows:
            uid = int(r["user_id"])
            if uid in out:
                out[uid]["steps"] = int(r["n"])
                out[uid]["step_compute"] = int(r["c"])
        art_rows = conn.execute(
            "SELECT t.user_id, COUNT(*) n FROM artifacts a JOIN tasks t ON t.id=a.task_id"
            + (" WHERE t.user_id=?" if user_id is not None else "")
            + " GROUP BY t.user_id", args).fetchall()
        for r in art_rows:
            uid = int(r["user_id"])
            if uid in out:
                out[uid]["artifacts"] = int(r["n"])
    except Exception:  # noqa: BLE001
        pass
    finally:
        conn.close()
    return out


def spend_summary(user_id: int | None = None) -> dict[int, dict[str, Any]]:
    """算力消耗（按 ledger 的负向流水汇总）。这才是"用了多少"的硬证据。"""
    sql = ("SELECT user_id, COALESCE(SUM(CASE WHEN delta<0 THEN -delta ELSE 0 END),0) spent,"
           " COALESCE(SUM(CASE WHEN delta>0 THEN delta ELSE 0 END),0) gained,"
           " COUNT(*) entries FROM ledger"
           + (" WHERE user_id=?" if user_id is not None else "")
           + " GROUP BY user_id")
    args: tuple = (user_id,) if user_id is not None else ()
    with accounts._conn() as conn:  # noqa: SLF001
        rows = conn.execute(sql, args).fetchall()
    return {int(r["user_id"]): {"compute_spent": int(r["spent"]),
                                "compute_gained": int(r["gained"]),
                                "ledger_entries": int(r["entries"])} for r in rows}


def order_summary(user_id: int | None = None) -> dict[int, dict[str, Any]]:
    """按用户汇总订单：已付金额、已付笔数、待付金额、最近付款时间。"""
    sql = ("SELECT user_id,"
           " COALESCE(SUM(CASE WHEN status='paid' THEN amount ELSE 0 END),0) paid_amount,"
           " SUM(CASE WHEN status='paid' THEN 1 ELSE 0 END) paid_orders,"
           " COALESCE(SUM(CASE WHEN status='pending' THEN amount ELSE 0 END),0) pending_amount,"
           " SUM(CASE WHEN status='pending' THEN 1 ELSE 0 END) pending_orders,"
           " SUM(CASE WHEN status='refunded' THEN 1 ELSE 0 END) refunded_orders,"
           " MAX(CASE WHEN status='paid' THEN paid_at ELSE 0 END) last_paid_at"
           " FROM orders" + (" WHERE user_id=?" if user_id is not None else "")
           + " GROUP BY user_id")
    args: tuple = (user_id,) if user_id is not None else ()
    with accounts._conn() as conn:  # noqa: SLF001
        rows = conn.execute(sql, args).fetchall()
    return {int(r["user_id"]): dict(r) for r in rows}


def grant_summary(user_id: int | None = None) -> dict[int, dict[str, Any]]:
    """额度汇总：有效 GPU 小时、有效模型调用、即将过期（7 天内）的额度数。"""
    now = time.time()
    sql = ("SELECT user_id, kind,"
           " COALESCE(SUM(amount-used),0) remaining,"
           " SUM(CASE WHEN expires_at>0 AND expires_at<? THEN 1 ELSE 0 END) expiring"
           " FROM grants WHERE (expires_at=0 OR expires_at>?) AND amount>used"
           + (" AND user_id=?" if user_id is not None else "")
           + " GROUP BY user_id, kind")
    args: tuple = (now + 7 * 86400, now) + ((user_id,) if user_id is not None else ())
    with accounts._conn() as conn:  # noqa: SLF001
        rows = conn.execute(sql, args).fetchall()
    out: dict[int, dict[str, Any]] = {}
    for r in rows:
        uid = int(r["user_id"])
        d = out.setdefault(uid, {"gpu_hours": 0.0, "model_calls": 0, "expiring_grants": 0})
        if r["kind"] == "gpu":
            d["gpu_hours"] = round(float(r["remaining"]), 2)
        elif r["kind"] == "model":
            d["model_calls"] = int(r["remaining"])
        d["expiring_grants"] += int(r["expiring"] or 0)
    return out


def user_rows(keyword: str = "", limit: int = 200, *, include_balances: bool = True) -> list[dict[str, Any]]:
    """管理台主表：一个用户一行，把四类事实拼在一起。

    为什么在这里拼而不让前端连调 4 个接口
    --------------------------------------
    前端要画的是「一个用户一张卡」，字段天然属于一行。拆成 4 个接口后
    前端得自己按 user_id 归并，任何一边查空都要补默认值，反而更容易出 bug。
    """
    users = accounts.list_users(limit)
    tasks = task_usage()
    spends = spend_summary()
    orders = order_summary()
    grants = grant_summary()
    kw = (keyword or "").strip().lower()

    rows = []
    for u in users:
        uid = int(u["id"])
        t = tasks.get(uid, {})
        s = spends.get(uid, {})
        o = orders.get(uid, {})
        g = grants.get(uid, {})
        row = {
            **u,
            "tasks": t.get("tasks", 0),
            "tasks_done": t.get("tasks_done", 0),
            "tasks_failed": t.get("tasks_failed", 0),
            "steps": t.get("steps", 0),
            "artifacts": t.get("artifacts", 0),
            "task_compute": t.get("task_compute", 0),
            "compute_spent": s.get("compute_spent", 0),
            "compute_gained": s.get("compute_gained", 0),
            "paid_amount": round(float(o.get("paid_amount") or 0), 2),
            "paid_orders": int(o.get("paid_orders") or 0),
            "pending_amount": round(float(o.get("pending_amount") or 0), 2),
            "pending_orders": int(o.get("pending_orders") or 0),
            "refunded_orders": int(o.get("refunded_orders") or 0),
            "last_paid_at": o.get("last_paid_at") or 0,
            "gpu_hours": g.get("gpu_hours", 0.0),
            "model_calls": g.get("model_calls", 0),
            "expiring_grants": g.get("expiring_grants", 0),
            "last_active": max(u.get("last_seen") or 0, t.get("last_task") or 0),
        }
        # 付费状态是运营最关心的一列，先算好，免得前端自己判断口径不一致
        if row["paid_amount"] > 0:
            row["payer"] = True
            row["payer_state"] = "已付费"
        elif row["pending_orders"] > 0:
            row["payer"] = False
            row["payer_state"] = "待付款"
        else:
            row["payer"] = False
            row["payer_state"] = "未付费"
        if kw:
            hay = f"{row['nickname']} {row.get('phone_tail','')} {row.get('email','')} {row['plan']}".lower()
            if kw not in hay:
                continue
        if not include_balances:
            rows.append(row)
            continue
        # 头像与会员余额：列表直接显示，不让前端每行再发两个请求
        try:
            from . import avatars, membership

            row["avatar"] = avatars.url(int(row["id"]))
            b = membership.balance(int(row["id"]))
            row["member"] = b["member"]
            row["points"] = b["points"]
            row["card_until"] = b["card_until"]
            row["card_days_left"] = b["card_days_left"]
        except Exception:  # noqa: BLE001 附加信息失败不影响主表
            row.setdefault("avatar", "")
        rows.append(row)
    rows.sort(key=lambda r: (-r["paid_amount"], -r["last_active"]))
    return rows


def overview() -> dict[str, Any]:
    """管理台顶部那排数字。"""
    rows = user_rows(limit=2000)
    now = time.time()
    paid = [r for r in rows if r["paid_amount"] > 0]
    return {
        "users": len(rows),
        "active_7d": sum(1 for r in rows if r["last_active"] > now - 7 * 86400),
        "active_30d": sum(1 for r in rows if r["last_active"] > now - 30 * 86400),
        "payers": len(paid),
        "paying_rate": round(len(paid) / len(rows) * 100, 1) if rows else 0.0,
        "revenue": round(sum(r["paid_amount"] for r in rows), 2),
        "pending_revenue": round(sum(r["pending_amount"] for r in rows), 2),
        "refunds": sum(r["refunded_orders"] for r in rows),
        "tasks": sum(r["tasks"] for r in rows),
        "compute_spent": sum(r["compute_spent"] for r in rows),
        "gpu_hours": round(sum(r["gpu_hours"] for r in rows), 2),
        "low_compute": sum(1 for r in rows if 0 < r["compute"] < 500),
        "zero_compute": sum(1 for r in rows if r["compute"] <= 0),
        "expiring_grants": sum(r["expiring_grants"] for r in rows),
    }


def user_detail(user_id: int) -> dict[str, Any]:
    """单个用户的完整画像：资料 + 用量 + 订单 + 发放 + 流水 + 通知。"""
    u = accounts.get_user(user_id)
    if not u:
        raise ValueError("用户不存在")
    tasks = task_usage(user_id).get(user_id, {})
    spends = spend_summary(user_id).get(user_id, {})
    orders = order_summary(user_id).get(user_id, {})
    from . import billing, notify

    return {
        "user": u,
        "usage": {**tasks, **spends},
        "orders_summary": {k: (round(v, 2) if isinstance(v, float) else v)
                           for k, v in orders.items()},
        "orders": billing.list_orders(user_id, 50),
        "grants": rewards.list_grants(user_id, include_expired=True),
        "entitlements": rewards.entitlements(user_id),
        "ledger": accounts.ledger(user_id, 50),
        "notifications": notify.list_for(user_id, 20),
        "plan": accounts.plan_by_code(u["plan"]) or accounts.FREE_TIER,
    }


def activity(user_id: int, limit: int = 200) -> list[dict]:
    """该用户的**全部**操作记录，合成一条时间线。

    为什么要把七类事件拼在一起
    --------------------------
    排查一个用户的问题时，真正有用的是时序：「他 10:02 登录 → 10:05 提交任务 →
    10:07 失败 → 10:09 提交工单」。分七个接口各看一段，人是拼不出来的。

    数据来源：sessions（登录）、tasks/steps（任务）、orders（付款退款）、
    ledger（算力增减）、grants（额度发放）、tickets_v2 + ticket_msgs（工单）、
    invoices（开票）、notifications（系统通知）。

    失败不影响整体：某一类查不到（表没建、库损坏）只跳过那一段，
    不能因为一个子查询报错就让整页空白。
    """
    from .agent_store import DB_PATH as AGENT_DB
    from . import billing, invoices as inv_mod, tickets as tk_mod

    items: list[dict] = []

    def add(at, kind, text, ref="", extra=None):
        if not at:
            return
        items.append({"at": float(at), "kind": kind, "text": text,
                      "ref": ref or "", "extra": extra or {}})

    # 1) 登录（只取最近 20 次，登录次数很多，全列会淹没其它事件）
    try:
        with accounts._conn() as conn:  # noqa: SLF001
            rows = conn.execute("SELECT created_at, device, revoked FROM sessions"
                                " WHERE user_id=? ORDER BY created_at DESC LIMIT 20",
                                (user_id,)).fetchall()
        for r in rows:
            add(r["created_at"], "login",
                f"登录（{r['device'] or '未知设备'}）" + ("，会话已吊销" if r["revoked"] else ""))
    except Exception:  # noqa: BLE001
        pass

    # 2) 任务
    try:
        import sqlite3

        conn = sqlite3.connect(AGENT_DB, timeout=10)
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT id, title, status, created_at, ended_at, compute_spent,"
                            " error FROM tasks WHERE user_id=? ORDER BY created_at DESC LIMIT 60",
                            (user_id,)).fetchall()
        conn.close()
        for r in rows:
            st = {"done": "完成", "failed": "失败", "running": "运行中",
                  "queued": "排队中"}.get(r["status"], r["status"])
            add(r["created_at"], "task",
                f"提交任务「{(r['title'] or '')[:30]}」· {st}"
                + (f"，消耗 {r['compute_spent']} 算力" if r["compute_spent"] else "")
                + (f"，错误：{(r['error'] or '')[:40]}" if r["error"] else ""),
                ref=r["id"])
    except Exception:  # noqa: BLE001
        pass

    # 3) 订单
    try:
        for o in billing.list_orders(user_id, 40):
            st = {"paid": "支付成功", "pending": "下单", "cancelled": "取消",
                  "refunded": "已退款"}.get(o["status"], o["status"])
            add(o["paid_at"] or o["created_at"], "order",
                f"{st}：{o['plan_code']} {o['cycle']}付 ¥{o['amount']:.2f}",
                ref=o["order_no"])
    except Exception:  # noqa: BLE001
        pass

    # 4) 算力流水（正负都记，这是"钱和额度去哪了"的原始凭证）
    try:
        for l in accounts.ledger(user_id, 60):
            sign = "+" if l["delta"] > 0 else ""
            add(l["created_at"], "compute",
                f"算力 {sign}{l['delta']}（{l['note'] or l['kind']}）→ 余额 {l['balance_after']}",
                ref=l.get("ref") or "")
    except Exception:  # noqa: BLE001
        pass

    # 5) 额度发放 / 作废
    try:
        from . import rewards as rw

        for g in rw.list_grants(user_id, include_expired=True)[:30]:
            unit = {"compute": "算力", "gpu": "GPU h", "model": "模型调用"}.get(g["kind"], g["kind"])
            add(g["created_at"], "grant",
                f"发放 {g['amount']:g} {unit}（{g['note'] or '无说明'}）", ref=f"grant:{g['id']}")
    except Exception:  # noqa: BLE001
        pass

    # 6) 工单
    try:
        for t in tk_mod.list_for_user(user_id, 30):
            add(t["created_at"], "ticket", f"提交工单「{t['title']}」· {t['status_text']}",
                ref=f"ticket:{t['id']}")
            if t["status"] in ("resolved", "closed"):
                add(t["updated_at"], "ticket", f"工单「{t['title']}」已{t['status_text']}",
                    ref=f"ticket:{t['id']}")
    except Exception:  # noqa: BLE001
        pass

    # 7) 发票
    try:
        for i in inv_mod.list_for_user(user_id):
            add(i["created_at"], "invoice", f"申请开票「{i['title']}」¥{i['amount']:.2f}",
                ref=i["order_no"])
            if i["issued_at"]:
                add(i["issued_at"], "invoice", f"发票已开具，发票号 {i['invoice_no']}",
                    ref=i["order_no"])
    except Exception:  # noqa: BLE001
        pass

    items.sort(key=lambda x: x["at"], reverse=True)
    return items[:limit]
