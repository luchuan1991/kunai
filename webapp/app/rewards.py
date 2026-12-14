"""邀请码、每日签到、管理员发放（算力 + GPU + 大模型额度）。

为什么单独一个模块
------------------
这三件事共同点是「**给用户增加能力**」，而且都必须留痕、可审计、可回收：

* 邀请码：谁发的、发给谁、对方注册后有没有真的用起来；
* 签到：连续天数要算对，时区要算对（用户在国内，按 UTC+8 划天）；
* 发放：一次发放包含三样东西——算力（可消耗）、GPU 时长（限时）、
  模型额度（限时）。三样都有**有效期**，到期自动失效，不靠人去手工关。

三条纪律
--------
1. **发出去的额度不是余额**。算力进 wallet（永久，可累计）；GPU 与模型额度是
   「授权」——有起止时间，过期即无效。混在一起会出现"GPU 时长买完变成算力余额"的糊涂账。
2. **签到按北京时间的自然日**。用 UTC 会让用户在北京时间早上 7 点前签到算前一天，
   这类"明明签了却说没签"的工单最消耗信任。
3. **一切可查**。每笔发放写 `grants`，签到写 `checkins`，邀请写 `invites`。
   管理员能看"我给了谁什么、多久到期"，用户能在账户页看到同样的事实。
"""

from __future__ import annotations

import json
import secrets
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from typing import Any

from . import accounts

#: 北京时间。签到按这个时区划"今天"，不按服务器时区。
TZ_CN = timezone(timedelta(hours=8))

#: 签到奖励：基础 + 连续加成（第 7 天封顶）。按 1 元 = 50 积分，每天 2 积分约 0.04 元，
#: 一个月约够跑 1 个完整任务，避免多开账号刷积分。
CHECKIN_BASE = 2
CHECKIN_STREAK_BONUS = 0
CHECKIN_STREAK_MAX = 7

#: 邀请奖励：好友首次付费后双方各得。按 1 元 = 50 积分折合约 3 元，
#: 与改价前的价值一致（原 1500 积分按 1 元 = 500 积分也是 3 元）。
INVITE_BONUS_INVITER = 150
INVITE_BONUS_INVITEE = 150


SCHEMA = """
-- 邀请码（扩展：绑定角色/额度模板，便于"发一个带 30 天 GPU 的邀请"）
CREATE TABLE IF NOT EXISTS invites_v2 (
    code        TEXT PRIMARY KEY,
    created_by  INTEGER NOT NULL,
    role        TEXT NOT NULL DEFAULT 'user',       -- 用这个码注册后给什么角色
    compute     INTEGER NOT NULL DEFAULT 0,         -- 随码附赠算力
    gpu_hours   REAL NOT NULL DEFAULT 0,            -- 随码附赠 GPU 小时
    gpu_days    INTEGER NOT NULL DEFAULT 0,         -- 附赠额度的有效期（天）
    model_quota INTEGER NOT NULL DEFAULT 0,         -- 附赠大模型调用次数
    note        TEXT NOT NULL DEFAULT '',
    used_by     INTEGER,
    used_at     REAL,
    created_at  REAL NOT NULL
);
-- 每日签到
CREATE TABLE IF NOT EXISTS checkins (
    user_id    INTEGER NOT NULL,
    day        TEXT NOT NULL,                       -- YYYY-MM-DD（北京时间）
    streak     INTEGER NOT NULL DEFAULT 1,
    reward     INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL,
    PRIMARY KEY (user_id, day)
);
-- 管理员发放：算力 / GPU / 模型额度，统一起止时间
CREATE TABLE IF NOT EXISTS grants (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL,
    kind        TEXT NOT NULL,        -- compute | gpu | model
    amount      REAL NOT NULL,        -- 算力点 / GPU 小时 / 模型调用次数
    used        REAL NOT NULL DEFAULT 0,
    starts_at   REAL NOT NULL,
    expires_at  REAL NOT NULL,        -- 0 = 永久（仅 compute）
    note        TEXT NOT NULL DEFAULT '',
    granted_by  INTEGER NOT NULL DEFAULT 0,   -- 0 = 系统（签到/邀请）
    ref         TEXT NOT NULL DEFAULT '',
    created_at  REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_grants_user ON grants(user_id, kind, expires_at);
"""


def init_db() -> None:
    with accounts._conn() as conn:  # noqa: SLF001 —— 同域模块，共用连接工厂
        conn.executescript(SCHEMA)
        conn.commit()


# ---------------------------------------------------------------------------
# 时间
# ---------------------------------------------------------------------------
def today_cn(ts: float | None = None) -> str:
    return datetime.fromtimestamp(ts or time.time(), TZ_CN).strftime("%Y-%m-%d")


def _prev_day(day: str) -> str:
    d = datetime.strptime(day, "%Y-%m-%d")
    return (d - timedelta(days=1)).strftime("%Y-%m-%d")


# ---------------------------------------------------------------------------
# 每日签到
# ---------------------------------------------------------------------------
def checkin_status(user_id: int) -> dict:
    day = today_cn()
    with accounts._conn() as conn:  # noqa: SLF001
        row = conn.execute("SELECT * FROM checkins WHERE user_id=? AND day=?",
                           (user_id, day)).fetchone()
        last = conn.execute("SELECT * FROM checkins WHERE user_id=? ORDER BY day DESC LIMIT 1",
                            (user_id,)).fetchone()
        total = conn.execute("SELECT COUNT(*) c FROM checkins WHERE user_id=?",
                             (user_id,)).fetchone()["c"]
    done = bool(row)
    streak = int(row["streak"]) if done else (
        int(last["streak"]) if last and last["day"] == _prev_day(day) else 0)
    nxt = (CHECKIN_BASE
           + CHECKIN_STREAK_BONUS * min(max(streak, 0), CHECKIN_STREAK_MAX - 1))
    return {"done": done, "day": day, "streak": streak, "total": int(total),
            "next_reward": 0 if done else nxt,
            "reward_today": int(row["reward"]) if done else 0,
            "base": CHECKIN_BASE, "bonus_per_day": CHECKIN_STREAK_BONUS,
            "streak_cap": CHECKIN_STREAK_MAX}


def checkin(user_id: int) -> dict:
    """签到。同一北京日只能一次；连续天数在断签后归 1。"""
    day = today_cn()
    with accounts._conn() as conn:  # noqa: SLF001
        conn.execute("BEGIN IMMEDIATE")
        dup = conn.execute("SELECT 1 FROM checkins WHERE user_id=? AND day=?",
                           (user_id, day)).fetchone()
        if dup:
            raise ValueError("今天已经签到过了")
        last = conn.execute("SELECT day, streak FROM checkins WHERE user_id=?"
                            " ORDER BY day DESC LIMIT 1", (user_id,)).fetchone()
        streak = (int(last["streak"]) + 1) if last and last["day"] == _prev_day(day) else 1
        reward = CHECKIN_BASE + CHECKIN_STREAK_BONUS * min(streak - 1, CHECKIN_STREAK_MAX - 1)
        now = time.time()
        conn.execute("INSERT INTO checkins(user_id,day,streak,reward,created_at)"
                     " VALUES(?,?,?,?,?)", (user_id, day, streak, reward, now))
        accounts.change_points(conn, user_id, reward, "grant", f"每日签到（连续 {streak} 天）", f"checkin:{day}")
    return {"reward": reward, "streak": streak, "day": day, **checkin_status(user_id)}


# ---------------------------------------------------------------------------
# 邀请码
# ---------------------------------------------------------------------------
def create_invite(created_by: int, role: str = "user", compute: int = 0,
                  gpu_hours: float = 0, gpu_days: int = 30, model_quota: int = 0,
                  note: str = "") -> dict:
    """生成邀请码。只有管理员能调（路由层保证）。

    ``gpu_days`` 是"被邀请人拿到额度后多少天内有效"，默认 30 天——
    这正是"给一段时间 GPU 算力支持"的落地方式：限时，不是永久。
    """
    if role not in ("user", "admin"):
        raise ValueError("角色只能是 user 或 admin")
    code = "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(8))
    now = time.time()
    with accounts._conn() as conn:  # noqa: SLF001
        conn.execute(
            "INSERT INTO invites_v2(code,created_by,role,compute,gpu_hours,gpu_days,"
            "model_quota,note,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
            (code, created_by, role, int(compute), float(gpu_hours), int(gpu_days),
             int(model_quota), note.strip()[:120], now))
        conn.commit()
    return {"code": code, "role": role, "compute": compute, "gpu_hours": gpu_hours,
            "gpu_days": gpu_days, "model_quota": model_quota, "note": note}


def list_invites(created_by: int | None = None) -> list[dict]:
    sql = ("SELECT i.*, u.nickname FROM invites_v2 i LEFT JOIN users u ON u.id=i.used_by"
           + (" WHERE i.created_by=?" if created_by else "") + " ORDER BY i.created_at DESC")
    with accounts._conn() as conn:  # noqa: SLF001
        rows = conn.execute(sql, ((created_by,) if created_by else ())).fetchall()
    return [dict(r) for r in rows]


def redeem_invite(code: str, user_id: int) -> dict:
    """旧账号兑换管理员附赠额度，推荐关系只在注册时建立。"""
    now = time.time()
    with accounts._conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        inv = conn.execute("SELECT * FROM invites_v2 WHERE code=?", (code.strip(),)).fetchone()
        if not inv or inv["used_by"] or inv["created_by"] == user_id:
            raise ValueError("邀请码无效或已使用")
        conn.execute("UPDATE invites_v2 SET used_by=?, used_at=? WHERE code=?",
                     (user_id, now, inv["code"]))
        if inv["role"] == "admin":
            conn.execute("UPDATE users SET role='admin' WHERE id=?", (user_id,))
        grant_invite_bundle(conn, inv, user_id, now)
    return {"code": inv["code"], "compute": inv["compute"], "gpu_hours": inv["gpu_hours"],
            "model_quota": inv["model_quota"], "bonus": {"inviter": 0, "invitee": 0}}


def grant_invite_bundle(conn, inv, user_id: int, now: float) -> None:
    """管理员指定的随码额度与首付奖励独立结算。"""
    ref = f"invite:{inv['code']}"
    for kind, column in (("compute", "compute"), ("model", "model_quota"), ("gpu", "gpu_hours")):
        amount = inv[column]
        if amount <= 0:
            continue
        end = 0 if kind == "compute" else now + max(1, inv["gpu_days"]) * 86400
        insert_grant(conn, user_id, kind, amount, now, end, "邀请码附赠", inv["created_by"], ref)
        if kind == "compute":
            accounts.change_points(conn, user_id, int(amount), "grant", "邀请码附赠", ref)


def first_payment(conn, user_id: int, order_no: str) -> None:
    row = conn.execute("UPDATE referral_rewards SET order_no=? WHERE invitee=? AND order_no IS NULL"
                       " RETURNING inviter", (order_no, user_id)).fetchone()
    if row:
        ref = "referral:" + order_no
        accounts.change_points(conn, row[0], INVITE_BONUS_INVITER, "grant", "好友首次付费", ref)
        accounts.change_points(conn, user_id, INVITE_BONUS_INVITEE, "grant", "受邀首次付费", ref)


# ---------------------------------------------------------------------------
# 发放（算力 / GPU / 模型额度）
# ---------------------------------------------------------------------------
def add_grant(user_id: int, kind: str, amount: float, days: int = 30,
              note: str = "", granted_by: int = 0, ref: str = "",
              starts_at: float | None = None) -> dict:
    """发放。``kind=compute`` 且 ``days=0`` 表示永久；其余一律带到期时间。

    ``kind=member`` 是会员卡的期次额度（见 membership.py）：只记在 grants，
    **不进** ``users.compute``，到期作废；``starts_at`` 在未来时，到点才可用。
    """
    if kind not in ("compute", "gpu", "model", "member"):
        raise ValueError("kind 只能是 compute / gpu / model / member")
    if amount <= 0:
        raise ValueError("发放数量必须大于 0")
    now = starts_at or time.time()
    expires = 0.0 if (kind == "compute" and days <= 0) else now + max(1, days) * 86400
    with accounts._conn() as conn:  # noqa: SLF001
        gid = insert_grant(conn, user_id, kind, amount, now, expires, note, granted_by, ref)
        if kind == "compute":
            accounts.change_points(conn, user_id, int(amount), "grant",
                                   note or "管理员发放", ref or f"grant:{gid}")
    return {"id": gid, "kind": kind, "amount": amount, "expires_at": expires, "note": note}


def insert_grant(conn: sqlite3.Connection, user_id: int, kind: str, amount: float,
                 now: float, expires: float, note: str, granted_by: int, ref: str) -> int:
    cur = conn.execute(
        "INSERT INTO grants(user_id,kind,amount,used,starts_at,expires_at,note,"
        "granted_by,ref,created_at) VALUES(?,?,?,0,?,?,?,?,?,?)",
        (user_id, kind, float(amount), now, expires, note, int(granted_by), ref, time.time()))
    return int(cur.lastrowid)


def list_grants(user_id: int, include_expired: bool = False) -> list[dict]:
    now = time.time()
    sql = ("SELECT * FROM grants WHERE user_id=?"
           + ("" if include_expired else " AND (expires_at=0 OR expires_at>?)")
           + " ORDER BY kind, id DESC")
    args: tuple = (user_id,) if include_expired else (user_id, now)
    with accounts._conn() as conn:  # noqa: SLF001
        rows = conn.execute(sql, args).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["remaining"] = round(float(d["amount"]) - float(d["used"]), 3)
        d["expired"] = bool(d["expires_at"] and d["expires_at"] < now)
        d["pending"] = float(d["starts_at"] or 0) > now
        d["days_left"] = (int((d["expires_at"] - now) / 86400) + 1) if d["expires_at"] else None
        out.append(d)
    return out


def entitlements(user_id: int) -> dict:
    """当前有效的 GPU 时长与大模型额度（把所有未过期 grant 汇总）。"""
    # 未到生效时间的期次（会员卡按月预排）不计入当前可用额度
    grants = [g for g in list_grants(user_id) if not g["pending"]]
    gpu = [g for g in grants if g["kind"] == "gpu" and not g["expired"]]
    model = [g for g in grants if g["kind"] == "model" and not g["expired"]]
    return {
        "gpu_hours": round(sum(g["remaining"] for g in gpu), 2),
        "gpu_until": max([g["expires_at"] for g in gpu], default=0),
        "model_calls": int(sum(g["remaining"] for g in model)),
        "model_until": max([g["expires_at"] for g in model], default=0),
        "gpu_items": gpu,
        "model_items": model,
    }


def debit_grants(conn: sqlite3.Connection, user_id: int, kind: str,
                 amount: float) -> list[tuple[int, float]]:
    """在调用方的写事务中按到期顺序扣减，保留原批次供结算时退回。"""
    now = time.time()
    rows = conn.execute(
        "SELECT id, amount-used AS available FROM grants WHERE user_id=? AND kind=?"
        " AND used<amount AND starts_at<=? AND (expires_at=0 OR expires_at>?)"
        " ORDER BY ref='signup:trial', expires_at=0, expires_at, id", (user_id, kind, now, now))
    debits = []
    for row in rows:
        if amount <= 0:
            break
        take = min(row["available"], amount)
        conn.execute("UPDATE grants SET used=used+? WHERE id=?", (take, row["id"]))
        debits.append((row["id"], take))
        amount -= take
    return debits


def release_grants(conn: sqlite3.Connection, debits: list, amount: float) -> None:
    for grant_id, taken in reversed(debits):
        if amount <= 0:
            break
        give = min(amount, taken)
        conn.execute("UPDATE grants SET used=MAX(0,used-?) WHERE id=?"
                     " AND (expires_at=0 OR expires_at>?)", (give, grant_id, time.time()))
        amount -= give


def consume(user_id: int, kind: str, amount: float, note: str = "") -> float:
    """先用即将到期的额度，返回实际扣到的数量。"""
    with accounts._conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        debits = debit_grants(conn, user_id, kind, amount)
        return round(sum(value for _, value in debits), 3)


def refund(user_id: int, kind: str, amount: float, note: str = "") -> float:
    """退还额度（预扣后任务失败、或实际用时少于预估时调用）。

    ``consume`` 只做正向扣减，传负数会被 ``left <= 0`` 的跳过逻辑吃掉，
    所以必须单独实现：按**后扣的先退**（id 倒序）把 used 减回去，且不允许
    减到 amount 以上（防止凭空造额度）。
    """
    back = float(amount)
    if back <= 0:
        return 0.0
    done = 0.0
    with accounts._conn() as conn:  # noqa: SLF001
        rows = conn.execute(
            "SELECT id, amount, used FROM grants WHERE user_id=? AND kind=? AND used>0"
            " ORDER BY id DESC", (user_id, kind)).fetchall()
        for r in rows:
            if done >= back:
                break
            give = min(float(r["used"]), back - done)
            if give <= 0:
                continue
            conn.execute("UPDATE grants SET used=used-? WHERE id=?", (give, r["id"]))
            done += give
        conn.commit()
    return round(done, 3)


def revoke_grant(grant_id: int) -> dict:
    """回收/作废一笔发放（把 used 直接拉到 amount）。"""
    now = time.time()
    with accounts._conn() as conn:  # noqa: SLF001
        row = conn.execute("SELECT * FROM grants WHERE id=?", (grant_id,)).fetchone()
        if not row:
            raise ValueError("发放记录不存在")
        conn.execute("UPDATE grants SET used=amount, expires_at=? WHERE id=?",
                     (now, grant_id))
        conn.commit()
    return {"id": grant_id, "revoked": True}


def grant_ledger(limit: int = 100) -> list[dict]:
    """管理员视角：最近的发放记录（含操作人）。"""
    with accounts._conn() as conn:  # noqa: SLF001
        rows = conn.execute(
            "SELECT g.*, u.nickname, a.nickname admin_name FROM grants g"
            " LEFT JOIN users u ON u.id=g.user_id LEFT JOIN users a ON a.id=g.granted_by"
            " ORDER BY g.id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


def apply_plan_grants(user_id: int, plan_code: str, days: int = 30) -> dict:
    """按套餐发放 GPU/模型额度（订阅生效时调用）。"""
    plan = accounts.plan_by_code(plan_code) or accounts.FREE_TIER
    gpu_hours = float(plan.get("gpu_hours") or 0)
    model_calls = int(plan.get("model_calls") or 0)
    out: dict[str, Any] = {"plan": plan_code, "granted": []}
    if gpu_hours:
        out["granted"].append(add_grant(user_id, "gpu", gpu_hours, days=days,
                                       note=f"{plan['name']} 套餐 GPU 时长",
                                       ref=f"plan:{plan_code}"))
    if model_calls:
        out["granted"].append(add_grant(user_id, "model", model_calls, days=days,
                                       note=f"{plan['name']} 套餐大模型额度",
                                       ref=f"plan:{plan_code}"))
    if plan.get("compute_monthly"):
        accounts.add_compute(user_id, int(plan["compute_monthly"]), "grant",
                             f"{plan['name']} 套餐月度算力", f"plan:{plan_code}")
    return out


def dumps(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, default=str)


def _conn_ok(conn: sqlite3.Connection) -> bool:  # pragma: no cover - 仅调试用
    return conn is not None
