"""会员卡与积分：月卡 / 季卡 / 年卡 + 管理员充值。

两个额度池
----------
* **会员额度**（grants.kind = ``member``）：开卡时按 30 天一期预排，每期只在本期内有效，
  过期作废。未到生效时间的期次不计入、不可扣。
* **积分**（``users.compute``）：注册体验积分限时 7 天，优先扣除，其余积分永久有效。

扣费顺序：先扣会员额度，再扣积分。两池都不够时**不扣成负数**，由调用方提示充值。

什么会扣
--------
只有平台智能体任务（工作台「跑任务」）调用 :func:`charge`。左侧工具页手工作图、
做表不经过这里，不扣任何东西。用户用自己的大模型 Key 跑任务时，调用方传
``own_key=True``，同样不扣。

用户不能自己充值：本模块所有写操作只由 ``api/membership.py`` 的管理员路由调用。
"""
from __future__ import annotations

import secrets
import time
from typing import Any

from . import accounts, rewards

DAY = 86400
PERIOD_DAYS = 30

#: 管理员微信：额度用完时提示用户去充值
ADMIN_WECHAT = "tcmenglish"

#: 三种卡。价格单位：人民币元。每期 = 30 天。
#: ``days`` 是卡的总天数；``periods`` 期按整天均分（年卡 365 天 = 12 期，每期 30 或 31 天）。
#: 一个完整科研任务（拆解、检索、统计、成稿、打包）约扣 54 积分，按 1 元 = 50 积分约合 1 元。
#: 每期 6000 额度约合 110 个完整任务。``model`` 次数为 0：持卡用户改按 ``ai_yuan`` 每月的
#: 平台模型费用上限计，超出后按积分扣（见 llm_costing）。上限按每月收入的一半左右定：
#: 月卡 ¥99 → ¥30、季卡 ¥269（约 ¥90/月）→ ¥30、年卡 ¥999（约 ¥83/月）→ ¥30。
#: 年卡不再额外抬高平台模型上限：再叠加每期 10 GPU 标准时（¥2/时，满额成本 ¥20/月），
#: 年卡满额直接成本约 ¥50/月，占收入约 60%，留出服务器、支付手续费和毛利空间。
CARDS: dict[str, dict[str, Any]] = {
    "month": {"code": "month", "name": "月卡", "price": 99, "periods": 1, "days": 30,
              "plan": "member", "per_period": {"member": 6000, "gpu": 10, "model": 0},
              "bonus": {}, "ai_yuan": 30, "tagline": "先用一个月，跑通一个课题"},
    "quarter": {"code": "quarter", "name": "季卡", "price": 269, "periods": 3, "days": 90,
                "plan": "member", "per_period": {"member": 6000, "gpu": 10, "model": 0},
                "bonus": {"member": 2000}, "ai_yuan": 30, "tagline": "一个季度做完一篇论文的分析"},
    "year": {"code": "year", "name": "年卡", "price": 999, "periods": 12, "days": 365,
             "plan": "member_y", "per_period": {"member": 6000, "gpu": 10, "model": 0},
             "bonus": {"member": 12000}, "ai_yuan": 30, "tagline": "长期课题组，单价最低"},
}

#: 积分充值价格：1 元 = 50 积分。达到档位金额后按比例赠送，赠送部分同样永久有效。
#: 卡的额度按月清零，折合每元 61～93 积分；充值积分永久有效，所以每元给得比卡少。
POINTS_PER_YUAN = 50
#: 持卡用户超出本月平台模型上限后，每 1 元模型成本扣多少积分（成本 × 积分单价 × 2 倍）。
LLM_POINTS_PER_YUAN = POINTS_PER_YUAN * 2
#: (最低金额, 赠送比例, 档位名)。按金额从高到低匹配。
POINT_TIERS: list[tuple[int, float, str]] = [
    (30000, 0.20, "3 万元档"),
    (10000, 0.15, "1 万元档"),
    (5000, 0.10, "5000 元档"),
    (1000, 0.05, "1000 元档"),
]
#: 超过这两个金额时，建议改走合同。只是建议，不阻止充值。
CONTRACT_YUAN = 30000
COOPERATION_YUAN = 100000


def points_quote(yuan: float) -> dict:
    """按充值金额算积分：基础积分 + 档位赠送。金额按分取整，积分向下取整。"""
    yuan = round(float(yuan or 0), 2)
    if yuan <= 0:
        raise ValueError("充值金额必须大于 0")
    base = int(yuan * POINTS_PER_YUAN)
    tier = next(((m, r, n) for m, r, n in POINT_TIERS if yuan >= m), None)
    bonus = int(base * tier[1]) if tier else 0
    advice = ""
    if yuan > COOPERATION_YUAN:
        advice = "超过 10 万元，建议签订横向合作协议"
    elif yuan > CONTRACT_YUAN:
        advice = "超过 3 万元，建议签订普通合同"
    return {"yuan": yuan, "base": base, "bonus": bonus, "points": base + bonus,
            "rate": tier[1] if tier else 0.0, "tier": tier[2] if tier else "", "advice": advice}


def points_pricing() -> dict:
    """给邀请页和管理后台展示的价目表。"""
    tiers = [{"yuan": m, "rate": r, "name": n, **{k: v for k, v in points_quote(m).items()
                                                 if k in ("base", "bonus", "points")}}
             for m, r, n in reversed(POINT_TIERS)]
    return {"points_per_yuan": POINTS_PER_YUAN, "tiers": tiers,
            "contract_yuan": CONTRACT_YUAN, "cooperation_yuan": COOPERATION_YUAN}


#: 会员套餐（权限上限）。不放进 accounts.PLANS：那份是旧的美元订阅档，界面已不展示。
MEMBER_PLANS: list[dict[str, Any]] = [
    {"code": "member", "name": "会员", "price_month": 0.0, "year_discount": 1.0,
     "tagline": "月卡 / 季卡会员", "compute_monthly": 0, "gpu_hours": 0, "model_calls": 0,
     "parallel": 3, "host_spec": "", "upload_mb": 500, "disk_gb": 30},
    {"code": "member_y", "name": "年卡会员", "price_month": 0.0, "year_discount": 1.0,
     "tagline": "年卡会员", "compute_monthly": 0, "gpu_hours": 0, "model_calls": 0,
     "parallel": 5, "host_spec": "", "upload_mb": 1024, "disk_gb": 50},
]


def card_public(code: str) -> dict:
    """给邀请页看的卡片信息（不含内部字段）。"""
    c = CARDS[code]
    pp = c["per_period"]
    days = c["days"]
    plan = next(p for p in MEMBER_PLANS if p["code"] == c["plan"])
    return {
        "code": c["code"], "name": c["name"], "price": c["price"], "days": days,
        "per_month": round(c["price"] / c["periods"], 1), "tagline": c["tagline"],
        "member_per_month": pp["member"], "gpu_per_month": pp["gpu"],
        "model_per_month": pp["model"], "ai_yuan_per_month": c.get("ai_yuan", 0),
        "bonus_member": c["bonus"].get("member", 0), "bonus_gpu": c["bonus"].get("gpu", 0),
        "parallel": plan["parallel"], "upload_mb": plan["upload_mb"], "disk_gb": plan["disk_gb"],
    }


def period_bounds(card: str) -> list[tuple[int, int]]:
    """各期的起止（距开卡的天数）。总天数按整天均分，最后一期正好落在 ``days``。"""
    c = CARDS[card]
    n, days = c["periods"], c["days"]
    cuts = [round(i * days / n) for i in range(n + 1)]
    return [(cuts[i], cuts[i + 1]) for i in range(n)]


def cards_public() -> list[dict]:
    return [card_public(k) for k in CARDS]


# ---------------------------------------------------------------------------
# 余额
# ---------------------------------------------------------------------------
def _ledger_note(conn, user_id: int, kind: str, delta: int, note: str, ref: str) -> None:
    """写一条不改积分余额的流水（会员额度的扣减、开卡记录）。"""
    bal = int(conn.execute("SELECT compute FROM users WHERE id=?", (user_id,)).fetchone()["compute"])
    conn.execute(
        "INSERT INTO ledger(user_id,kind,delta,balance_after,note,ref,created_at)"
        " VALUES(?,?,?,?,?,?,?)", (user_id, kind, int(delta), bal, note, ref, time.time()))


def card_until(user_id: int) -> float:
    """当前会员卡的到期时间（所有开卡期次里最晚的一个），没有卡返回 0。"""
    with accounts._conn() as conn:
        return _card_until(conn, user_id, time.time())


def _card_until(conn, user_id: int, now: float) -> float:
    row = conn.execute(
        "SELECT MAX(expires_at) m FROM grants WHERE user_id=? AND kind='member'"
        " AND ref LIKE 'card:%' AND expires_at>?", (user_id, now)).fetchone()
    return float(row["m"] or 0)


def _has_active_card(conn, user_id: int, now: float) -> bool:
    return bool(conn.execute(
        "SELECT 1 FROM grants WHERE user_id=? AND kind='member' AND ref LIKE 'card:%'"
        " AND starts_at<=? AND expires_at>? LIMIT 1", (user_id, now, now)).fetchone())


def _team_owner_id(conn, user_id: int) -> int:
    """用户所在课题组的组长 id（不在任何组返回 0）。老库没有 teams 表时安全返回 0。"""
    try:
        row = conn.execute(
            "SELECT t.owner_id FROM team_members m JOIN teams t ON t.id=m.team_id"
            " WHERE m.user_id=? LIMIT 1", (user_id,)).fetchone()
    except Exception:  # noqa: BLE001
        return 0
    return int(row["owner_id"]) if row else 0


def has_platform_ai(conn, user_id: int, now: float) -> bool:
    """持卡用户，或所在课题组的组长持卡，即享有平台 AI 额度。

    会员权益随席位走：导师开卡后，组内成员共享平台 AI 月度额度（见 teams）。
    """
    if _has_active_card(conn, user_id, now):
        return True
    owner = _team_owner_id(conn, user_id)
    return bool(owner and owner != user_id and _has_active_card(conn, owner, now))


def _active_card_plan(user_id: int) -> str:
    """当前生效期次对应的套餐；年卡期次在生效时优先。"""
    now = time.time()
    with accounts._conn() as conn:  # noqa: SLF001
        rows = conn.execute(
            "SELECT DISTINCT ref FROM grants WHERE user_id=? AND kind='member'"
            " AND ref LIKE 'card:%' AND starts_at<=? AND expires_at>?",
            (user_id, now, now)).fetchall()
    cards = {r["ref"].split(":")[1] for r in rows}
    if "year" in cards:
        return "member_y"
    return "member" if cards else "free"


def sync_plan(user_id: int) -> str:
    """让 users.plan 跟随卡的状态：卡到期回到 free，年卡生效升 member_y。

    只在会员套餐与 free 之间切换；管理员手工设的其他套餐不动。
    """
    u = accounts.get_user(user_id)
    if not u:
        return "free"
    want = _active_card_plan(user_id)
    cur = u["plan"]
    if cur == want:
        return cur
    if cur in ("free", "member", "member_y"):
        with accounts._conn() as conn:  # noqa: SLF001
            conn.execute("UPDATE users SET plan=? WHERE id=?", (want, user_id))
            conn.commit()
        return want
    return cur


def balance(user_id: int) -> dict:
    """会员额度（本期剩余）+ 积分 + 卡到期时间。"""
    now = time.time()
    with accounts._conn() as conn:  # noqa: SLF001
        row = conn.execute(
            "SELECT COALESCE(SUM(amount-used),0) s, MAX(expires_at) e FROM grants"
            " WHERE user_id=? AND kind='member' AND starts_at<=? AND expires_at>?",
            (user_id, now, now)).fetchone()
        vip_ai = has_platform_ai(conn, user_id, now)
        upcoming = conn.execute(
            "SELECT COALESCE(SUM(amount-used),0) s FROM grants"
            " WHERE user_id=? AND kind='member' AND starts_at>?", (user_id, now)).fetchone()["s"]
        trial = conn.execute("SELECT remaining,expires FROM signup_trials WHERE user_id=?", (user_id,)).fetchone()
        if trial and trial["remaining"] and trial["expires"] <= now:
            conn.execute("BEGIN IMMEDIATE")
            accounts.expire_trial(conn, user_id)
            trial = None
        pts = conn.execute("SELECT compute FROM users WHERE id=?", (user_id,)).fetchone()
    member = max(0, int(row["s"] or 0))
    points = int(pts["compute"]) if pts else 0
    until = card_until(user_id)
    return {
        "trial": trial["remaining"] if trial else 0, "trial_until": trial["expires"] if trial else 0,
        "vip_ai": vip_ai, "member": member, "member_period_end": float(row["e"] or 0),
        "member_upcoming": int(upcoming or 0), "points": points, "total": member + points,
        "card_until": until, "card_days_left": int((until - now) / DAY) + 1 if until else 0,
        "plan": sync_plan(user_id), "admin_wechat": ADMIN_WECHAT,
    }


def charge(user_id: int, amount: int, note: str, ref: str = "", own_key: bool = False) -> dict:
    """扣费：先会员额度，后积分。不够时扣完为止，不扣成负数。

    返回 ``{"member": 扣了多少会员额度, "points": 扣了多少积分, "short": 差多少}``。
    """
    amount = max(0, int(amount))
    if user_id <= 0 or amount == 0 or own_key:
        return {"member": 0, "points": 0, "short": 0, "skipped": own_key}
    with accounts._conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        accounts.expire_trial(conn, user_id)
        user = conn.execute("SELECT compute FROM users WHERE id=?", (user_id,)).fetchone()
        if not user:
            raise ValueError("用户不存在")
        debits = rewards.debit_grants(conn, user_id, "member", amount)
        took_m = int(round(sum(value for _, value in debits)))
        if took_m:
            _ledger_note(conn, user_id, "spend_member", -took_m, f"会员额度 · {note}", ref)
        took_p = min(user["compute"], amount - took_m)
        if took_p:
            accounts.change_points(conn, user_id, -took_p, "spend", f"积分 · {note}", ref)
    return {"member": took_m, "points": took_p, "short": amount - took_m - took_p}


def exhausted_message() -> str:
    return (f"会员额度和积分都已用完，请单独购买积分后继续使用"
            f"（或接入自己的模型 Key / 联系管理员微信 {ADMIN_WECHAT}）。")


# ---------------------------------------------------------------------------
# 管理员操作
# ---------------------------------------------------------------------------
def _order(conn, user_id: int, plan_code: str, cycle: str, months: int, amount: float,
           channel: str) -> str:
    order_no = "K" + time.strftime("%Y%m%d%H%M%S") + secrets.token_hex(2).upper()
    now = time.time()
    unit = round(amount / months, 2) if months else float(amount)
    conn.execute(
        "INSERT INTO orders(order_no,user_id,plan_code,cycle,months,unit_price,list_total,"
        "amount,channel,status,paid_at,created_at) VALUES(?,?,?,?,?,?,?,?,?,'paid',?,?)",
        (order_no, user_id, plan_code, cycle, months, unit, float(amount), float(amount),
         channel or "offline", now, now))
    if amount > 0:
        rewards.first_payment(conn, user_id, order_no)
    return order_no


def grant_card(conn, user_id: int, card: str, price: float, start: float, order_no: str,
               granted_by: int = 0, note: str = "") -> None:
    """在调用方事务里发放一张会员卡的全部期次与赠送额度（后台开卡与微信支付共用）。"""
    c = CARDS[card]
    ref = f"card:{card}:{order_no}"
    tag = f"{c['name']}（订单 {order_no}）"
    for i, (d0, d1) in enumerate(period_bounds(card), 1):
        for kind, amt in c["per_period"].items():
            if amt:
                rewards.insert_grant(conn, user_id, kind, amt, start + d0 * DAY,
                                     start + d1 * DAY, f"{tag} 第 {i}/{c['periods']} 期",
                                     granted_by, ref)
    for kind, amt in c["bonus"].items():
        if amt:
            rewards.insert_grant(conn, user_id, kind, amt, start, start + c["days"] * DAY,
                                 f"{tag} 赠送", granted_by, ref)
    _ledger_note(conn, user_id, "card", 0,
                 f"开通{c['name']} ¥{price:g}" + (f"（{note}）" if note else "")
                 + (f" · admin#{granted_by}" if granted_by else " · 微信支付"), ref)


def open_card(user_id: int, card: str, admin_id: int, paid: float | None = None,
              note: str = "") -> dict:
    """开卡或续费。续费从当前卡的到期日往后接，不覆盖剩余天数。"""
    if card not in CARDS:
        raise ValueError("卡种只能是 month / quarter / year")
    if not accounts.get_user(user_id):
        raise ValueError("用户不存在")
    c = CARDS[card]
    price = float(c["price"] if paid is None else paid)
    if price < 0:
        raise ValueError("实收金额不能为负")
    total_days = c["days"]
    with accounts._conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        now = time.time()
        start = max(now, _card_until(conn, user_id, now))
        order_no = _order(conn, user_id, f"card_{card}", card, c["periods"], price, "offline")
        grant_card(conn, user_id, card, price, start, order_no, admin_id, note)
        conn.commit()
    plan = sync_plan(user_id)
    _notify(user_id, "会员已开通",
            f"{c['name']}已开通，有效期至 {time.strftime('%Y-%m-%d', time.localtime(start + total_days * DAY))}。")
    return {"order_no": order_no, "card": card, "starts_at": start,
            "until": start + total_days * DAY, "plan": plan, "balance": balance(user_id)}


def recharge(user_id: int, points: int, admin_id: int, paid: float = 0, note: str = "") -> dict:
    """充值积分（永久有效）。金额自定义。"""
    points = int(points)
    if points <= 0:
        raise ValueError("充值积分必须大于 0")
    if not accounts.get_user(user_id):
        raise ValueError("用户不存在")
    with accounts._conn() as conn:  # noqa: SLF001
        order_no = _order(conn, user_id, "points", "points", 0, float(paid or 0), "offline")
        description = (f"管理员充值 {points} 积分" + (f" ¥{paid:g}" if paid else "")
                       + (f"（{note}）" if note else "") + f" · admin#{admin_id}")
        bal = accounts.change_points(conn, user_id, points, "recharge", description, f"order:{order_no}")
    _notify(user_id, "积分已到账", f"管理员为你充值了 {points} 积分，当前积分 {bal}。")
    return {"order_no": order_no, "points": points, "balance": balance(user_id)}


def adjust(user_id: int, delta: int, admin_id: int, reason: str) -> dict:
    """调整积分（可加可减），必须写原因。减到 0 为止。"""
    delta = int(delta)
    reason = (reason or "").strip()
    if not delta:
        raise ValueError("调整数额不能为 0")
    if not reason:
        raise ValueError("调整积分必须填写原因")
    if not accounts.get_user(user_id):
        raise ValueError("用户不存在")
    accounts.add_compute(user_id, delta, "adjust", f"管理员调整：{reason} · admin#{admin_id}",
                         f"adjust:admin#{admin_id}")
    return {"delta": delta, "balance": balance(user_id)}


def _notify(user_id: int, title: str, body: str) -> None:
    try:
        from . import notify

        notify.notify(user_id, "system", "membership", title=title, body=body, payload={})
    except Exception:  # noqa: BLE001 通知失败不影响开卡
        pass


# ---------------------------------------------------------------------------
# 邀请链接
# ---------------------------------------------------------------------------
def ensure_schema() -> None:
    """invites_v2 加一列 card：管理员发的是哪种卡的邀请。"""
    with accounts._conn() as conn:  # noqa: SLF001
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(invites_v2)")}
        if cols and "card" not in cols:
            conn.execute("ALTER TABLE invites_v2 ADD COLUMN card TEXT NOT NULL DEFAULT ''")
            conn.commit()


def create_card_invite(admin_id: int, card: str, note: str = "") -> dict:
    if card not in CARDS:
        raise ValueError("卡种只能是 month / quarter / year")
    ensure_schema()
    inv = rewards.create_invite(admin_id, role="user", note=note or CARDS[card]["name"])
    with accounts._conn() as conn:  # noqa: SLF001
        conn.execute("UPDATE invites_v2 SET card=? WHERE code=?", (card, inv["code"]))
        conn.commit()
    return {**inv, "card": card, "link": f"/invite.html?invite={inv['code']}"}


def invite_offer(code: str) -> dict | None:
    """邀请页用：任意有效邀请码都返回月/季/年三档卡，由访客自己选。
    card 只是发码时登记的卡种（记账用），不再作为推荐项；无效码返回 None。"""
    ensure_schema()
    with accounts._conn() as conn:  # noqa: SLF001
        row = conn.execute("SELECT code, card, used_by FROM invites_v2 WHERE code=?",
                           ((code or "").strip().upper(),)).fetchone()
    if not row:
        return None
    return {"code": row["code"], "card": row["card"] or "", "used": bool(row["used_by"]),
            "cards": cards_public(), "points": points_pricing(), "admin_wechat": ADMIN_WECHAT,
            "qr": "/assets/img/admin_wechat_qr.png"}
