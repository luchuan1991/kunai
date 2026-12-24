"""订阅订单：月付 / 年付的计价、下单、支付核销。

为什么计价必须放在后端
----------------------
前端把「月付 × 12 × 0.6」算一遍再传上来，看起来省事，但会出两个问题：
1. 用户能在浏览器里改请求体，把金额改成 0.01；
2. 一改折扣策略，前端与历史订单就对不上。
所以**金额永远由后端按套餐代码 + 周期算**，前端只传 `plan_code` 与 `cycle`。

支付
----
本机版不做真实扣款：下单后生成一个订单号与收款二维码占位，
管理员在后台「核销」即视为已支付（线下转账/微信收款的实际场景就是这样）。
云端接支付时，只替换 `pay()` 的实现，`orders` 表结构不变。
"""

from __future__ import annotations

import secrets
import time
from typing import Any

from . import accounts, rewards

SCHEMA = """
CREATE TABLE IF NOT EXISTS orders (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    order_no    TEXT NOT NULL UNIQUE,
    user_id     INTEGER NOT NULL,
    plan_code   TEXT NOT NULL,
    cycle       TEXT NOT NULL,          -- month | year
    months      INTEGER NOT NULL,
    unit_price  REAL NOT NULL,          -- 折后每月单价
    list_total  REAL NOT NULL,          -- 未折扣总价（用于显示"原价"）
    amount      REAL NOT NULL,          -- 应付
    channel     TEXT NOT NULL DEFAULT '',  -- wechat | alipay | offline
    status      TEXT NOT NULL DEFAULT 'pending',  -- pending | paid | cancelled | refunded
    paid_at     REAL,
    invoice_no  TEXT NOT NULL DEFAULT '',
    created_at  REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS wechat_payments (
    order_no      TEXT PRIMARY KEY,
    code_url      TEXT NOT NULL DEFAULT '',
    transaction_id TEXT NOT NULL DEFAULT '',
    created_at    REAL NOT NULL DEFAULT 0,
    notified_at   REAL
);
CREATE TABLE IF NOT EXISTS wechat_refunds (
    order_no     TEXT PRIMARY KEY,
    refund_no    TEXT NOT NULL,
    refund_id    TEXT NOT NULL DEFAULT '',
    status       TEXT NOT NULL DEFAULT '',
    amount       REAL NOT NULL DEFAULT 0,
    reason       TEXT NOT NULL DEFAULT '',
    admin_id     INTEGER NOT NULL DEFAULT 0,
    created_at   REAL NOT NULL DEFAULT 0,
    updated_at   REAL NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS wechat_jsapi_openids (
    user_id    INTEGER NOT NULL,
    app_id     TEXT NOT NULL,
    openid     TEXT NOT NULL,
    created_at REAL NOT NULL DEFAULT 0,
    updated_at REAL NOT NULL DEFAULT 0,
    PRIMARY KEY (user_id, app_id)
);
CREATE TABLE IF NOT EXISTS wechat_oauth_states (
    state      TEXT PRIMARY KEY,
    user_id    INTEGER NOT NULL,
    next_path  TEXT NOT NULL DEFAULT '/',
    expires_at REAL NOT NULL
);
"""


def init_db() -> None:
    """订单表建在**账号库**，不是智能体库。

    踩过的坑：一开始建在 agent.db，查订单时 join users 直接报
    ``no such table: users`` —— SQLite 不能跨库 join，两个库文件之间没有视图。
    凡是要 join 用户表的，就必须和 users 同库。
    """
    accounts.init_db()
    with accounts._conn() as conn:  # noqa: SLF001
        conn.executescript(SCHEMA)
        conn.commit()


def quote(plan_code: str, cycle: str = "month") -> dict:
    """报价：只读、无副作用。前端据此显示"原价/折后/省多少"。"""
    plan = accounts.plan_by_code(plan_code)
    if not plan:
        raise ValueError(f"未知套餐：{plan_code}")
    if cycle not in ("month", "year"):
        raise ValueError("计费周期只能是 month 或 year")
    months = 1 if cycle == "month" else 12
    list_total = round(plan["price_month"] * months, 2)
    discount = plan.get("year_discount", 1.0) if cycle == "year" else 1.0
    amount = round(list_total * discount, 2)
    return {
        "plan_code": plan["code"], "plan_name": plan["name"], "cycle": cycle,
        "months": months, "unit_price": plan["price_month"],
        "list_total": list_total, "amount": amount,
        "saved": round(list_total - amount, 2),
        "saved_pct": round((1 - discount) * 100),
        "monthly_effective": round(amount / months, 2),
        "benefits": {
            "compute_monthly": plan["compute_monthly"] * months,
            "gpu_hours": plan.get("gpu_hours", 0) * months,
            "model_calls": plan.get("model_calls", 0) * months,
            "parallel": plan["parallel"], "host_spec": plan["host_spec"],
            "disk_gb": plan.get("disk_gb"),
        },
        "tagline": plan.get("tagline", ""),
    }


def create_order(user_id: int, plan_code: str, cycle: str = "month",
                 channel: str = "") -> dict:
    q = quote(plan_code, cycle)
    order_no = "K" + time.strftime("%Y%m%d%H%M%S") + secrets.token_hex(2).upper()
    with accounts._conn() as conn:  # noqa: SLF001
        cur = conn.execute(
            "INSERT INTO orders(order_no,user_id,plan_code,cycle,months,unit_price,"
            "list_total,amount,channel,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (order_no, user_id, q["plan_code"], q["cycle"], q["months"],
             q["unit_price"], q["list_total"], q["amount"], channel, time.time()))
        conn.commit()
        oid = int(cur.lastrowid)
    return {"id": oid, "order_no": order_no, "status": "pending", **q,
            "pay_url": f"/api/billing/orders/{oid}/pay"}


def pay(order_id: int, channel: str = "wechat", admin_id: int = 0) -> dict:
    """标记已支付并**立即发放权益**。

    发放与置位放在同一个函数里：分两处写迟早出现"钱收了、额度没到"，
    而这种工单最难查（用户看不到额度，管理员看不出哪一步漏了）。
    """
    with accounts._conn() as conn:  # noqa: SLF001
        row = conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
        if not row:
            raise ValueError("订单不存在")
        if row["status"] != "pending":
            raise ValueError("订单已支付")
        now = time.time()
        if not conn.execute("UPDATE orders SET status='paid', paid_at=?, channel=?"
                            " WHERE id=? AND status='pending'", (now, channel, order_id)).rowcount:
            raise ValueError("订单状态已变更")
        if row["amount"] > 0:
            rewards.first_payment(conn, row["user_id"], row["order_no"])
        conn.commit()
        o = dict(row)

    days = 30 * o["months"]
    plan = accounts.plan_by_code(o["plan_code"]) or {}
    gpu = float(plan.get("gpu_hours", 0)) * o["months"]
    calls = int(plan.get("model_calls", 0)) * o["months"]
    compute = int(plan.get("compute_monthly", 0)) * o["months"]
    granted: list[dict] = []
    if gpu:
        granted.append(rewards.add_grant(o["user_id"], "gpu", gpu, days=days,
                                        note=f"{plan.get('name')} · {o['cycle']}付 GPU 时长",
                                        granted_by=admin_id, ref=f"order:{o['order_no']}"))
    if calls:
        granted.append(rewards.add_grant(o["user_id"], "model", calls, days=days,
                                        note=f"{plan.get('name')} · {o['cycle']}付 模型额度",
                                        granted_by=admin_id, ref=f"order:{o['order_no']}"))
    if compute:
        accounts.add_compute(o["user_id"], compute, "grant",
                             f"{plan.get('name')} · {o['cycle']}付 算力",
                             f"order:{o['order_no']}")
    with accounts._conn() as conn:  # noqa: SLF001
        conn.execute("UPDATE users SET plan=? WHERE id=?", (o["plan_code"], o["user_id"]))
        conn.commit()
    return {"ok": True, "order": {**o, "status": "paid"}, "granted": granted,
            "entitlements": rewards.entitlements(o["user_id"])}


def list_orders(user_id: int | None = None, limit: int = 50) -> list[dict]:
    sql = ("SELECT o.*, u.nickname FROM orders o LEFT JOIN users u ON u.id=o.user_id"
           + (" WHERE o.user_id=?" if user_id else "") + " ORDER BY o.id DESC LIMIT ?")
    args: tuple = ((user_id, limit) if user_id else (limit,))
    with accounts._conn() as conn:  # noqa: SLF001
        rows = conn.execute(sql, args).fetchall()
    return [dict(r) for r in rows]


def cancel(order_id: int) -> dict:
    with accounts._conn() as conn:  # noqa: SLF001
        conn.execute("UPDATE orders SET status='cancelled' WHERE id=? AND status='pending'",
                     (order_id,))
        conn.commit()
    return {"ok": True, "id": order_id, "status": "cancelled"}


def refund(order_id: int, admin_id: int = 0, reason: str = "",
           revoke: bool = True) -> dict:
    """退款：置 ``refunded`` 并**回收当初发放的权益**。

    为什么必须回收，而不只是改个状态
    --------------------------------
    用户付了 59.90，系统发了 12 万算力 + 40 小时 GPU。退款后如果只把订单标为
    refunded，那 12 万算力仍然在他账上，等于白送——而且账面上"收入 −59.90、
    用户资产 +12 万"，一个月做几单财务就对不平。

    回收的做法是给每一笔关联发放写一条**反向记录**，而不是删掉原记录：
    删了就没法解释"他为什么突然少了 12 万算力"，反过来还会被当成系统故障。
    反向记录在流水里可见，工单能对上。

    ``revoke=False`` 用于"退款但保留权益"的补偿场景（比如用户投诉但确实是我们的问题，
    钱退了、额度也留着）。这个开关必须显式传，默认回收。
    """
    with accounts._conn() as conn:  # noqa: SLF001
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
        if not row:
            raise ValueError("订单不存在")
        if row["status"] == "refunded":
            raise ValueError("该订单已退款")
        if row["status"] != "paid":
            raise ValueError(f"只有已支付的订单能退款（当前状态：{row['status']}）")
        now = time.time()
        # 退到哪个字段：原付费金额原样退回，不做部分退款（部分退款要么按天折算、
        # 要么按用量折算，两种口径都要和财务对齐，不该在这个接口里悄悄决定）
        conn.execute("UPDATE orders SET status='refunded' WHERE id=?", (order_id,))
        o = dict(row)
        reclaimed = []
        uid, code = o["user_id"], o["plan_code"]
        if revoke:
            ref = f"order:{o['order_no']}"
            card_ref = f"card:{o['cycle']}:{o['order_no']}"
            bonus_ref = "referral:" + o["order_no"]
            for bonus in conn.execute("SELECT user_id,delta FROM ledger WHERE ref=? AND delta>0",
                                      (bonus_ref,)).fetchall():
                accounts.change_points(conn, bonus["user_id"], -bonus["delta"], "refund",
                                       "首付退款回收邀请奖励", bonus_ref)
            credit = conn.execute(
                "SELECT SUM(delta) FROM ledger WHERE user_id=? AND ref=? AND delta>0",
                (uid, ref)).fetchone()[0]
            if credit:
                before = conn.execute("SELECT compute FROM users WHERE id=?", (uid,)).fetchone()[0]
                bal = accounts.change_points(conn, uid, -credit, "refund",
                                             f"退款回收积分（订单 {o['order_no']}）", ref)
                reclaimed.append({"kind": "compute", "amount": bal - before, "balance": bal})
            grants = conn.execute("SELECT * FROM grants WHERE user_id=? AND ref IN (?,?)",
                                  (uid, ref, card_ref)).fetchall()
            for g in grants:
                conn.execute("UPDATE grants SET used=amount, expires_at=? WHERE id=?", (now, g["id"]))
                reclaimed.append({"kind": g["kind"], "amount": g["used"] - g["amount"],
                                  "grant_id": g["id"]})
            if conn.execute("UPDATE users SET plan='free' WHERE id=? AND plan=?", (uid, code)).rowcount:
                reclaimed.append({"kind": "plan", "plan": "free"})
    if revoke and code.startswith("card_"):
        from . import membership
        membership.sync_plan(uid)

    from . import notify

    try:
        notify.notify(
            o["user_id"], "system", "refund",
            title="订单已退款",
            body=(f"订单 {o['order_no']}（{o['plan_code']}，¥{o['amount']:.2f}）已退款。"
                  + ("相应额度已回收。" if revoke else "额度保留。")
                  + (f"说明：{reason}" if reason else "")),
            payload={"order_no": o["order_no"], "amount": o["amount"], "revoke": revoke},
        )
    except Exception:  # noqa: BLE001
        pass

    return {"ok": True, "order_no": o["order_no"], "refunded": o["amount"],
            "revoke": revoke, "reclaimed": reclaimed, "admin_id": admin_id}


def revoke_order_grants(order_no: str) -> int:
    """作废某订单关联的 GPU / 模型额度（退款与改套餐都用它）。返回条数。

    抽成函数是因为两处调用：退款要收回，改套餐也要收回旧套餐的额度。
    两处各写一遍迟早出现一处漏了 ``expires_at``，于是额度该失效却不失效。
    """
    now = time.time()
    ref = f"order:{order_no}"
    with accounts._conn() as conn:  # noqa: SLF001
        rows = conn.execute("SELECT id FROM grants WHERE ref=?", (ref,)).fetchall()
        ids = [int(r["id"]) for r in rows]
        for gid in ids:
            conn.execute("UPDATE grants SET used=amount, expires_at=? WHERE id=?", (now, gid))
        conn.commit()
    return len(ids)


def revenue_summary() -> dict[str, Any]:
    """营收口径：**毛收入含已退款订单**，净收入另算。

    踩过的坑：一开始 ``paid_amount`` 只统计 ``status='paid'``，退款后订单变成
    ``refunded`` 就从毛收入里消失了，再减一次退款额，净收入直接变成负数
    （实测一笔 59.90 的订单退掉后 net_amount = −59.90）。正确口径是：
    毛收入 = 所有曾经付过钱的单（paid + refunded），退款额单独列出，
    净收入 = 毛 − 退。这样中间任何一步都能对上账。
    """
    with accounts._conn() as conn:  # noqa: SLF001
        gross = conn.execute(
            "SELECT COUNT(*) n, COALESCE(SUM(amount),0) s FROM orders"
            " WHERE status IN ('paid','refunded')").fetchone()
        live = conn.execute(
            "SELECT COUNT(*) n, COALESCE(SUM(amount),0) s FROM orders"
            " WHERE status='paid'").fetchone()
        pend = conn.execute("SELECT COUNT(*) n, COALESCE(SUM(amount),0) s FROM orders"
                            " WHERE status='pending'").fetchone()
        ref = conn.execute("SELECT COUNT(*) n, COALESCE(SUM(amount),0) s FROM orders"
                           " WHERE status='refunded'").fetchone()
    net = round(gross["s"] - ref["s"], 2)
    return {"paid_orders": live["n"], "paid_amount": round(live["s"], 2),
            "gross_orders": gross["n"], "gross_amount": round(gross["s"], 2),
            "pending_orders": pend["n"], "pending_amount": round(pend["s"], 2),
            "refund_orders": ref["n"], "refund_amount": round(ref["s"], 2),
            "net_amount": net}
