"""发票：用户对已付款订单申请开票，管理员开具后回填发票号。

为什么不做"自动开电子发票"
--------------------------
开电子发票需要税务 UKey / 第三方开票服务（百望、航信等）与纳税人资质，
本地部署版没有这些东西。硬做一个"看起来能开票"的按钮，用户拿到的是
一张自己画的 PDF——报销时财务不认，反而耽误事。

所以这里的做法是**流程闭环、票据线下开**：
用户提交抬头与税号 → 管理员在后台看到 → 线下开票后回填发票号 →
用户在自己的订单里能看到「已开票 · 发票号 XXXX」。这是真实的操作路径，
也是多数小型 SaaS 在接入正式开票服务前的做法。

三条口径
--------
1. **只有已付款的订单能申请**。pending 与 refunded 一律拒绝——
   给未付款订单开票是财务事故，给已退款订单开票要先红冲。
2. **一张订单只能开一次票**。重复申请会让财务开两张，退起来很麻烦。
3. **发票号与开票时间由管理员填**，不由系统生成。系统生成的编号对税务没有意义。
"""

from __future__ import annotations

import time
from typing import Any

from . import accounts, notify

SCHEMA = """
CREATE TABLE IF NOT EXISTS invoices (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id    INTEGER NOT NULL,
    order_no    TEXT NOT NULL DEFAULT '',
    user_id     INTEGER NOT NULL,
    amount      REAL NOT NULL,
    title       TEXT NOT NULL,              -- 发票抬头（个人姓名 / 单位名称）
    tax_no      TEXT NOT NULL DEFAULT '',   -- 纳税人识别号（个人可为空）
    email       TEXT NOT NULL DEFAULT '',   -- 接收邮箱
    kind        TEXT NOT NULL DEFAULT 'normal',  -- normal（普票） | special（专票）
    remark      TEXT NOT NULL DEFAULT '',
    status      TEXT NOT NULL DEFAULT 'pending', -- pending | issued | rejected
    invoice_no  TEXT NOT NULL DEFAULT '',   -- 管理员回填的发票号
    issued_at   REAL,
    reject_reason TEXT NOT NULL DEFAULT '',
    created_at  REAL NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_inv_order ON invoices(order_id);
CREATE INDEX IF NOT EXISTS idx_inv_user ON invoices(user_id, created_at DESC);
"""

KIND_TEXT = {"normal": "增值税普通发票", "special": "增值税专用发票"}
STATUS_TEXT = {"pending": "待开票", "issued": "已开票", "rejected": "已驳回"}


def init_db() -> None:
    accounts.init_db()
    with accounts._conn() as conn:  # noqa: SLF001
        conn.executescript(SCHEMA)
        conn.commit()


def _row(r) -> dict[str, Any]:
    d = dict(r)
    d["kind_text"] = KIND_TEXT.get(d["kind"], d["kind"])
    d["status_text"] = STATUS_TEXT.get(d["status"], d["status"])
    return d


def apply(user_id: int, order_id: int, title: str, tax_no: str = "",
          email: str = "", kind: str = "normal", remark: str = "") -> dict:
    title = (title or "").strip()
    if not title:
        raise ValueError("发票抬头不能为空")
    if kind not in KIND_TEXT:
        raise ValueError("发票类型只能是 normal / special")
    # 专票必须有税号：没有税号的专票开不出来，与其让财务退回，不如在这里拦住
    if kind == "special" and not (tax_no or "").strip():
        raise ValueError("增值税专用发票必须填写纳税人识别号")

    with accounts._conn() as conn:  # noqa: SLF001
        o = conn.execute("SELECT * FROM orders WHERE id=? AND user_id=?",
                         (order_id, user_id)).fetchone()
        if not o:
            raise ValueError("订单不存在")
        if o["status"] != "paid":
            raise ValueError(f"只有已支付的订单可以开票（当前状态：{o['status']}）")
        dup = conn.execute("SELECT status, invoice_no FROM invoices WHERE order_id=?",
                           (order_id,)).fetchone()
        if dup:
            if dup["status"] == "issued":
                raise ValueError("该订单已开票，如需改开请先联系客服红冲")
            raise ValueError("该订单已提交开票申请，请等待处理")
        now = time.time()
        cur = conn.execute(
            "INSERT INTO invoices(order_id,order_no,user_id,amount,title,tax_no,email,"
            "kind,remark,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (order_id, o["order_no"], user_id, float(o["amount"]), title,
             (tax_no or "").strip(), (email or "").strip(), kind,
             (remark or "").strip()[:200], now))
        conn.commit()
        iid = int(cur.lastrowid)
    try:
        notify.notify_admins("invoice", "new", ref_type="invoice", ref_id=iid,
                             title=f"新的开票申请：{title}",
                             body=f"订单 {o['order_no']} · ¥{o['amount']:.2f}")
    except Exception:  # noqa: BLE001
        pass
    return {"id": iid, "order_id": order_id, "status": "pending"}


def list_for_user(user_id: int) -> list[dict]:
    with accounts._conn() as conn:  # noqa: SLF001
        rows = conn.execute("SELECT * FROM invoices WHERE user_id=? ORDER BY id DESC",
                            (user_id,)).fetchall()
    return [_row(r) for r in rows]


def list_all(status: str = "", q: str = "") -> list[dict]:
    where, args = [], []
    if status:
        where.append("i.status=?")
        args.append(status)
    if q:
        where.append("(i.title LIKE ? OR i.order_no LIKE ? OR u.nickname LIKE ?)")
        args.extend([f"%{q}%"] * 3)
    sql = ("SELECT i.*, u.nickname FROM invoices i LEFT JOIN users u ON u.id=i.user_id"
           + (" WHERE " + " AND ".join(where) if where else "")
           + " ORDER BY CASE i.status WHEN 'pending' THEN 0 ELSE 1 END, i.id DESC")
    with accounts._conn() as conn:  # noqa: SLF001
        rows = conn.execute(sql, tuple(args)).fetchall()
    return [_row(r) for r in rows]


def issue(invoice_id: int, invoice_no: str, admin_id: int = 0) -> dict:
    invoice_no = (invoice_no or "").strip()
    if not invoice_no:
        raise ValueError("请填写发票号（线下开票后回填）")
    now = time.time()
    with accounts._conn() as conn:  # noqa: SLF001
        row = conn.execute("SELECT * FROM invoices WHERE id=?", (invoice_id,)).fetchone()
        if not row:
            raise ValueError("开票申请不存在")
        if row["status"] == "issued":
            raise ValueError("该申请已开过票")
        conn.execute("UPDATE invoices SET status='issued', invoice_no=?, issued_at=?"
                     " WHERE id=?", (invoice_no, now, invoice_id))
        conn.commit()
        uid = int(row["user_id"])
        order_no = row["order_no"]
        amount = float(row["amount"])
    try:
        notify.notify(uid, "invoice", "issued", ref_type="invoice", ref_id=invoice_id,
                      title="发票已开具",
                      body=f"订单 {order_no}（¥{amount:.2f}）的发票已开具，发票号 {invoice_no}。",
                      payload={"invoice_no": invoice_no})
    except Exception:  # noqa: BLE001
        pass
    return {"id": invoice_id, "status": "issued", "invoice_no": invoice_no}


def reject(invoice_id: int, reason: str, admin_id: int = 0) -> dict:
    with accounts._conn() as conn:  # noqa: SLF001
        row = conn.execute("SELECT * FROM invoices WHERE id=?", (invoice_id,)).fetchone()
        if not row:
            raise ValueError("开票申请不存在")
        if row["status"] == "issued":
            raise ValueError("已开票的申请不能驳回")
        conn.execute("UPDATE invoices SET status='rejected', reject_reason=? WHERE id=?",
                     (reason or "资料不完整", invoice_id))
        conn.commit()
        uid = int(row["user_id"])
    try:
        notify.notify(uid, "invoice", "rejected", ref_type="invoice", ref_id=invoice_id,
                      title="开票申请未通过",
                      body=f"原因：{reason or '资料不完整'}。可在订单页重新提交。")
    except Exception:  # noqa: BLE001
        pass
    return {"id": invoice_id, "status": "rejected"}


def stats() -> dict[str, Any]:
    with accounts._conn() as conn:  # noqa: SLF001
        rows = conn.execute("SELECT status, COUNT(*) c, COALESCE(SUM(amount),0) s"
                            " FROM invoices GROUP BY status").fetchall()
    return {r["status"]: {"count": int(r["c"]), "amount": round(float(r["s"]), 2)}
            for r in rows}
