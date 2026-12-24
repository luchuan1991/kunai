"""Platform-paid LLM usage controls.

Remote platform calls require an explicit model price and monthly spend cap.
User-owned keys and loopback endpoints bypass platform billing. Rates are
configured in yuan per million input/output tokens via
``KUNAI_LLM_PRICES_JSON``.
"""
from __future__ import annotations

import json
import math
import os
import sqlite3
import time
import urllib.error
import urllib.request
from datetime import datetime
from decimal import Decimal
from typing import Any
from urllib.parse import urlparse

from . import accounts, membership, registration, rewards
from kunai_std.llm import vault

SCHEMA = """
CREATE TABLE IF NOT EXISTS llm_usage (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    model TEXT NOT NULL,
    input_tokens INTEGER NOT NULL DEFAULT 0,
    output_tokens INTEGER NOT NULL DEFAULT 0,
    reserved_yuan REAL NOT NULL DEFAULT 0,
    charged_yuan REAL NOT NULL DEFAULT 0,
    status TEXT NOT NULL,
    created_at REAL NOT NULL,
    settled_at REAL
);
CREATE INDEX IF NOT EXISTS idx_llm_usage_created ON llm_usage(created_at, status);
CREATE TABLE IF NOT EXISTS llm_user_caps (
    user_id INTEGER PRIMARY KEY,
    yuan REAL NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    set_by INTEGER NOT NULL,
    set_at REAL NOT NULL
);
"""


class LLMUsageLimit(ValueError):
    """平台代付模型请求被计费闸门拦下。

    ``purchase=True`` 表示购买会员卡或积分后即可继续，接口层据此提示前端弹出购买页；
    未登录、站点预算耗尽、计价未配置等与个人购买无关的情况为 False。
    """

    def __init__(self, message: str, *, purchase: bool = False):
        super().__init__(message)
        self.purchase = purchase


def _prices() -> dict[str, dict[str, float]]:
    raw = os.getenv("KUNAI_LLM_PRICES_JSON", "").strip()
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise LLMUsageLimit("KUNAI_LLM_PRICES_JSON 不是有效 JSON") from exc
    if not isinstance(data, dict):
        raise LLMUsageLimit("KUNAI_LLM_PRICES_JSON 必须是模型价目对象")
    prices: dict[str, dict[str, float]] = {}
    try:
        overrides = json.loads(os.getenv("KUNAI_LLM_PRICE_MULTIPLIER_JSON", "").strip() or "{}")
    except json.JSONDecodeError as exc:
        raise LLMUsageLimit("KUNAI_LLM_PRICE_MULTIPLIER_JSON 不是有效 JSON") from exc
    if not isinstance(overrides, dict):
        raise LLMUsageLimit("KUNAI_LLM_PRICE_MULTIPLIER_JSON 必须是模型倍率对象")
    for model, row in data.items():
        if not isinstance(row, dict):
            continue
        try:
            input_rate = float(row.get("input_yuan_per_million", -1))
            output_rate = float(row.get("output_yuan_per_million", -1))
            # 没有厂商报价时按普通输入记账，避免把假设的折扣计入节省。
            cached_rate = float(row.get("cached_input_yuan_per_million",
                                       max(0.0, input_rate)))
            write_rate = float(row.get("cache_write_yuan_per_million",
                                       max(0.0, input_rate)))
            multiplier = float(overrides.get(str(model), row.get("price_multiplier", 1.0)))
        except (TypeError, ValueError) as exc:
            raise LLMUsageLimit(f"模型 {model} 的计价必须是数字") from exc
        if not (math.isfinite(multiplier) and multiplier > 0):
            raise LLMUsageLimit(f"模型 {model} 的价格倍率必须是正数")
        if (math.isfinite(input_rate) and math.isfinite(output_rate)
                and math.isfinite(cached_rate) and math.isfinite(write_rate)
                and input_rate >= 0 and output_rate >= 0
                and cached_rate >= 0 and write_rate >= 0):
            prices[str(model)] = {
                "input": input_rate, "output": output_rate,
                "cached": cached_rate, "cache_write": write_rate,
                "multiplier": multiplier,
                "custom_multiplier": str(model) in overrides or "price_multiplier" in row,
                "cache_control": ("cache_write_yuan_per_million" in row
                                  and "cached_input_yuan_per_million" in row),
            }
    return prices


def model_multiplier(model: str) -> float | None:
    """Explicit rates override the task selector's legacy model tiers."""
    price = _prices().get(model)
    return price["multiplier"] if price and price["custom_multiplier"] else None


def usage_tokens(usage: dict | None, protocol: str = "openai") -> dict[str, int]:
    """Normalize vendor totals. Only Anthropic excludes reads and writes from input."""
    u = usage if isinstance(usage, dict) else {}
    try:
        total = int(u.get("prompt_tokens", u.get("input_tokens")))
        output = int(u.get("completion_tokens", u.get("output_tokens")))
        if min(total, output) < 0:
            raise ValueError
        write = int(u.get("cache_creation_input_tokens") or 0)
        if protocol == "anthropic" or ("prompt_tokens" not in u and
                                       ("cache_read_input_tokens" in u or "cache_creation_input_tokens" in u)):
            cached = int(u.get("cache_read_input_tokens") or 0)
            total += cached + write
        else:
            details = u.get("prompt_tokens_details") or u.get("input_tokens_details") or {}
            cached = int(details.get("cached_tokens") or u.get("prompt_cache_hit_tokens") or 0)
        if min(cached, write) < 0 or cached + write > total:
            raise ValueError
    except (ValueError, TypeError, AttributeError, OverflowError):
        # Malformed or partial usage cannot establish a discount.
        return {"input": 0, "output": 0, "cached": 0, "cache_write": 0}
    return {"input": total, "output": output, "cached": cached, "cache_write": write}


def cache_prefix(payload: dict, base: str, route: str, *, anthropic: bool = False,
                 stable_system: str = "", price: dict | None = None, history: bool = False,
                 reference: str = "") -> None:
    """Platform requests only. Keys identify shared instructions, never user data."""
    if not anthropic:
        # Compatible servers (including DeepSeek) handle exact prefixes automatically.
        if urlparse(base).hostname == "api.openai.com":
            payload["prompt_cache_key"] = "kunai:" + route
        return
    if price is None:
        price = _prices().get(payload["model"])
    if not price or not price["cache_control"] or not stable_system:
        return
    system = payload["system"]
    if not system.startswith(stable_system):
        return
    blocks = [{"type": "text", "text": stable_system, "cache_control": {"type": "ephemeral"}}]
    if len(system) > len(stable_system):
        blocks.append({"type": "text", "text": system[len(stable_system):]})
    payload["system"] = blocks
    if reference:
        # Skill excerpts stay at user priority, separate from the task-specific suffix.
        payload["messages"][0]["content"] = [
            {"type": "text", "text": reference, "cache_control": {"type": "ephemeral"}},
            {"type": "text", "text": payload["messages"][0]["content"]},
        ]
    elif history and len(payload["messages"]) > 1:
        previous = payload["messages"][-2]
        if isinstance(previous["content"], str):
            previous["content"] = [{"type": "text", "text": previous["content"],
                                    "cache_control": {"type": "ephemeral"}}]


def is_loopback(base_url: str) -> bool:
    host = (urlparse(base_url).hostname or "").lower()
    return host in {"localhost", "127.0.0.1", "::1"}


def _ensure_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    if any(r[1] == "price_multiplier" for r in conn.execute("PRAGMA table_info(llm_usage)")):
        return
    # Serialize first-use migrations across workers before checking the columns.
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        cols = {r[1] for r in conn.execute("PRAGMA table_info(llm_usage)")}
        for name, decl in (("points", "INTEGER NOT NULL DEFAULT 0"),
                           ("cached_tokens", "INTEGER NOT NULL DEFAULT 0"),
                           ("cache_write_tokens", "INTEGER NOT NULL DEFAULT 0"),
                           ("cache_saved_yuan", "REAL NOT NULL DEFAULT 0"),
                           ("price_multiplier", "REAL")):
            if name not in cols:
                conn.execute(f"ALTER TABLE llm_usage ADD COLUMN {name} {decl}")


# ---------------------------------------------------------------------------
# 单人上限：持卡用户每月平台模型费用。管理员可以给单个用户改上限。
# ---------------------------------------------------------------------------
def _card_cap(conn: sqlite3.Connection, user_id: int, now: float) -> float:
    def _cap_for(uid: int) -> float:
        rows = conn.execute(
            "SELECT DISTINCT ref FROM grants WHERE user_id=? AND kind='member' AND ref LIKE 'card:%'"
            " AND starts_at<=? AND expires_at>?", (uid, now, now)).fetchall()
        caps = [float(membership.CARDS.get(r["ref"].split(":")[1], {}).get("ai_yuan") or 0)
                for r in rows]
        return max(caps, default=0.0)

    own = _cap_for(user_id)
    if own > 0:
        return own
    # 课题组成员共享组长会员卡的平台模型月度额度
    try:
        row = conn.execute(
            "SELECT t.owner_id FROM team_members m JOIN teams t ON t.id=m.team_id"
            " WHERE m.user_id=? LIMIT 1", (user_id,)).fetchone()
    except Exception:  # noqa: BLE001 老库没有 teams 表
        row = None
    if row and int(row["owner_id"]) != user_id:
        return _cap_for(int(row["owner_id"]))
    return 0.0


def _override(conn: sqlite3.Connection, user_id: int) -> float | None:
    row = conn.execute("SELECT yuan FROM llm_user_caps WHERE user_id=?", (user_id,)).fetchone()
    return float(row["yuan"]) if row else None


def _user_spent(conn: sqlite3.Connection, user_id: int, now: float) -> float:
    """本月这个用户由平台额度承担的模型费用，不含已改扣积分的调用。"""
    row = conn.execute(
        "SELECT COALESCE(SUM(CASE WHEN status='reserved' THEN reserved_yuan ELSE charged_yuan END),0) s"
        " FROM llm_usage WHERE user_id=? AND created_at>=? AND points=0"
        " AND status IN ('reserved','settled','estimated')", (user_id, _month_start(now))).fetchone()
    return float(row["s"] or 0)


def user_cap(user_id: int) -> dict[str, Any]:
    """单人上限与本月用量，给管理后台和用户自己看。"""
    now = time.time()
    with accounts._conn() as conn:  # noqa: SLF001
        _ensure_schema(conn)
        card = _card_cap(conn, user_id, now)
        override = _override(conn, user_id)
        spent = _user_spent(conn, user_id, now)
        points = conn.execute(
            "SELECT COALESCE(SUM(points),0) p FROM llm_usage WHERE user_id=? AND created_at>=?"
            " AND status IN ('reserved','settled','estimated')", (user_id, _month_start(now))).fetchone()["p"]
    cap = override if override is not None else card
    return {"card_yuan": card, "override_yuan": override, "cap_yuan": cap,
            "month_spent_yuan": round(spent, 4), "month_points": int(points or 0),
            "left_yuan": round(max(0.0, cap - spent), 4)}


def set_user_cap(user_id: int, yuan: float | None, admin_id: int, note: str = "") -> dict[str, Any]:
    """yuan=None 恢复按卡种默认；0 表示该用户不能用平台额度，只能扣积分。"""
    if not accounts.get_user(user_id):
        raise ValueError("用户不存在")
    with accounts._conn() as conn:  # noqa: SLF001
        _ensure_schema(conn)
        if yuan is None:
            conn.execute("DELETE FROM llm_user_caps WHERE user_id=?", (user_id,))
        else:
            yuan = float(yuan)
            if not math.isfinite(yuan) or yuan < 0 or yuan > 100000:
                raise ValueError("单人上限需在 0 到 100000 元之间")
            conn.execute(
                "INSERT INTO llm_user_caps(user_id,yuan,note,set_by,set_at) VALUES(?,?,?,?,?)"
                " ON CONFLICT(user_id) DO UPDATE SET yuan=excluded.yuan,note=excluded.note,"
                " set_by=excluded.set_by,set_at=excluded.set_at",
                (user_id, yuan, (note or "")[:200], int(admin_id), time.time()))
        conn.commit()
    return user_cap(user_id)


def _points_for(cost: float, standard: float, price: dict) -> int:
    # Optional retail quote against the non-cached reference. Never discount
    # below the existing cost-based funding rate on a miss or an expensive write.
    # Avoid an extra point for amounts like 0.07 * 100 = 7.000000000000001.
    billable = Decimal(str(cost))
    if price["custom_multiplier"]:
        billable = max(billable, Decimal(str(standard)) * Decimal(str(price["multiplier"])))
    return max(1, math.ceil(billable * membership.LLM_POINTS_PER_YUAN))


def _month_start(now: float) -> float:
    current = datetime.fromtimestamp(now, rewards.TZ_CN)
    month = current.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return month.timestamp()


def reserve_call(user_id: int, model: str, base_url: str, *, own_key: bool,
                 input_bytes: int, max_output_tokens: int,
                 has_images: bool = False) -> dict[str, Any] | None:
    """Reserve a worst-case monthly budget amount before calling a remote API."""
    if own_key or is_loopback(base_url):
        return None
    if user_id <= 0:
        raise LLMUsageLimit("平台远程模型调用需要登录并使用有额度的会员账号")
    if has_images:
        raise LLMUsageLimit("平台代付的图片模型尚未配置图像计价，请改用自己的模型 Key")

    price = _prices().get(model)
    if price is None:
        raise LLMUsageLimit(f"模型 {model} 没有配置计价，平台代付调用已暂停")
    try:
        monthly_cap = float(os.getenv("KUNAI_LLM_MONTHLY_BUDGET_YUAN", "0"))
        call_cap = float(os.getenv("KUNAI_LLM_MAX_CALL_YUAN", "0"))
    except ValueError as exc:
        raise LLMUsageLimit("平台模型预算配置必须是数字") from exc
    if (not math.isfinite(monthly_cap) or not math.isfinite(call_cap)
            or monthly_cap <= 0 or call_cap <= 0):
        raise LLMUsageLimit("平台模型月预算和单次预算尚未配置")

    # 按序列化后的 UTF-8 字节数预留，额外计入协议控制符。
    input_tokens = max(0, input_bytes) + 128
    output_tokens = max(1, int(max_output_tokens))
    standard = (input_tokens * price["input"] + output_tokens * price["output"]) / 1_000_000
    worst_input = max(price["input"], price["cached"], price["cache_write"])
    estimate = (input_tokens * worst_input + output_tokens * price["output"]) / 1_000_000
    if estimate > call_cap:
        raise LLMUsageLimit(f"本次模型调用预估 ¥{estimate:.4f}，超过单次上限 ¥{call_cap:.4f}")

    rewards.init_db()
    now = time.time()
    with accounts._conn() as conn:  # noqa: SLF001
        _ensure_schema(conn)
        conn.execute("BEGIN IMMEDIATE")
        spent = conn.execute(
            "SELECT COALESCE(SUM(reserved_yuan),0) total FROM llm_usage "
            "WHERE created_at>=? AND status='reserved'", (_month_start(now),),
        ).fetchone()["total"]
        settled = conn.execute(
            "SELECT COALESCE(SUM(charged_yuan),0) total FROM llm_usage "
            "WHERE created_at>=? AND status IN ('settled','estimated')", (_month_start(now),),
        ).fetchone()["total"]
        if float(spent or 0) + float(settled or 0) + estimate > monthly_cap:
            raise LLMUsageLimit("平台模型本月预算已用完或不足以预留本次调用")

        vip_ai = membership.has_platform_ai(conn, user_id, now)
        override = _override(conn, user_id)
        points = 0
        cap = None
        if vip_ai or override is not None:
            # 持卡或被单独设了上限：先用本月单人额度，用完后按积分扣
            cap = override if override is not None else _card_cap(conn, user_id, now)
            if _user_spent(conn, user_id, now) + estimate > cap:
                points = _points_for(estimate, standard, price)
                have = int(conn.execute("SELECT compute FROM users WHERE id=?",
                                        (user_id,)).fetchone()["compute"])
                if have < points:
                    raise LLMUsageLimit(
                        f"本月平台模型额度 ¥{cap:g} 已用完，积分不足 {points} 积分，"
                        "请单独购买积分后继续使用（也可使用自己的模型 Key）", purchase=True)
                accounts.change_points(conn, user_id, -points, "spend",
                                       f"大模型调用（超出本月 ¥{cap:g} 上限）", f"llm:{model}")
            debits = []
        else:
            # 没有卡：先用注册体验等赠送的调用次数，没有次数时按费用扣积分
            debits = rewards.debit_grants(conn, user_id, "model", 1)
            if sum(value for _, value in debits) < 1:
                rewards.release_grants(conn, debits, 1)
                debits = []
                points = _points_for(estimate, standard, price)
                have = int(conn.execute("SELECT compute FROM users WHERE id=?",
                                        (user_id,)).fetchone()["compute"])
                if have < points:
                    raise LLMUsageLimit(f"大模型调用需要 {points} 积分，当前积分不足，"
                                        "请单独购买积分或开通会员后继续使用（也可使用自己的模型 Key）",
                                        purchase=True)
                accounts.change_points(conn, user_id, -points, "spend", "大模型调用", f"llm:{model}")
        trial = any(conn.execute("SELECT ref FROM grants WHERE id=?", (gid,)).fetchone()[0]
                    == "signup:trial" for gid, _ in debits)
        if trial:
            trial_cap = registration.settings(conn).daily_yuan
            if trial_cap <= 0 or registration.trial_cost(conn, now) + estimate > trial_cap:
                raise LLMUsageLimit("今日免费模型预算不足，请明天再试、单独购买积分或使用自有 Key",
                                    purchase=True)
        cur = conn.execute(
            "INSERT INTO llm_usage(user_id,model,input_tokens,output_tokens,reserved_yuan,"
            "status,created_at,points,price_multiplier) VALUES(?,?,?,?,?,'reserved',?,?,?)",
            (user_id, model, input_tokens, output_tokens, estimate, now, points,
             price["multiplier"] if price["custom_multiplier"] else None),
        )
        if trial:
            conn.execute("INSERT INTO trial_calls VALUES(?)", (cur.lastrowid,))
        conn.commit()
        return {"id": int(cur.lastrowid), "reserved_yuan": estimate,
                "cap": cap,
                "vip_ai": vip_ai, "debits": debits, "prices": price, "input_tokens": input_tokens,
                "output_tokens": output_tokens, "user_id": user_id, "points": points}


def settle_usage(reservation: dict | None, usage: dict, protocol: str = "openai") -> None:
    counts = usage_tokens(usage, protocol)
    settle_call(reservation, counts["input"], counts["output"],
                cached=counts["cached"], cache_write=counts["cache_write"])


def settle_call(reservation: dict[str, Any] | None, input_tokens: int | None,
                output_tokens: int | None, *, cached: int = 0, cache_write: int = 0) -> None:
    """Settle reported usage, or charge the reserved maximum if usage is missing."""
    if not reservation:
        return
    try:
        used_input, used_output = int(input_tokens), int(output_tokens)
        has_usage = used_input >= 0 and used_output >= 0 and used_input + used_output > 0
    except (TypeError, ValueError, OverflowError):
        has_usage = False
    if not has_usage or min(cached, cache_write) < 0 or cached + cache_write > used_input:
        has_usage = False
        used_input, used_output = reservation["input_tokens"], reservation["output_tokens"]
    rates = reservation["prices"]
    if has_usage:
        standard = (used_input * rates["input"] + used_output * rates["output"]) / 1_000_000
        actual = ((used_input - cached - cache_write) * rates["input"] + cached * rates["cached"]
                  + cache_write * rates["cache_write"] + used_output * rates["output"]) / 1_000_000
    else:
        cached = cache_write = 0
        standard = actual = reservation["reserved_yuan"]
    taken = int(reservation.get("points") or 0)
    with accounts._conn() as conn:  # noqa: SLF001
        _ensure_schema(conn)
        conn.execute("BEGIN IMMEDIATE")
        due = min(taken, _points_for(actual, standard, rates)) if has_usage else taken
        # A cache hit may bring an over-cap reservation back inside the monthly allowance.
        if due and has_usage and reservation.get("cap"):
            row = conn.execute("SELECT created_at FROM llm_usage WHERE id=?", (reservation["id"],)).fetchone()
            if row and _month_start(row["created_at"]) == _month_start(time.time()):
                spent = _user_spent(conn, reservation["user_id"], time.time())
                if spent + actual <= reservation["cap"]:
                    due = 0
        cur = conn.execute(
            "UPDATE llm_usage SET input_tokens=?,output_tokens=?,charged_yuan=?,"
            "cached_tokens=?,cache_write_tokens=?,cache_saved_yuan=?,"
            "status=?,settled_at=?,points=? WHERE id=? AND status='reserved'",
            (used_input, used_output, actual, cached, cache_write, standard - actual,
             "settled" if has_usage else "estimated",
             time.time(), due, reservation["id"]),
        )
        # 预留时按最坏情况扣积分，实际用得少就退回差额
        if cur.rowcount and taken > due:
            accounts.change_points(conn, reservation["user_id"], taken - due, "refund",
                                   "大模型调用结算退回", f"llm_usage:{reservation['id']}")
        conn.commit()


def cancel_call(reservation: dict[str, Any] | None) -> None:
    """上游拒绝请求时在同一事务内退回原批次，重复取消无效。"""
    if not reservation:
        return
    with accounts._conn() as conn:
        cur = conn.execute(
            "UPDATE llm_usage SET charged_yuan=0,status='cancelled',settled_at=? "
            "WHERE id=? AND status='reserved'", (time.time(), reservation["id"]),
        )
        if cur.rowcount:
            rewards.release_grants(conn, reservation["debits"], 1)
            if reservation.get("points"):
                accounts.change_points(conn, reservation["user_id"], int(reservation["points"]),
                                       "refund", "大模型调用失败退回", f"llm_usage:{reservation['id']}")


def request_json(req: urllib.request.Request, *, user_id: int, model: str,
                 max_tokens: int, timeout: int, own_key: bool = False,
                 has_images: bool = False) -> dict:
    """统一处理非流式请求。超时或上游未回传用量时保留预估成本。"""
    reservation = reserve_call(user_id, model, req.full_url, own_key=own_key,
                               input_bytes=len(req.data or b""), max_output_tokens=max_tokens,
                               has_images=has_images)
    usage = {}
    try:
        with vault.open_model(req, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
        if isinstance(data.get("usage"), dict):
            usage = data["usage"]
        return data
    except urllib.error.HTTPError:
        cancel_call(reservation)
        reservation = None
        raise
    finally:
        settle_usage(reservation, usage)


def usage_summary() -> dict[str, Any]:
    now = time.time()
    with accounts._conn() as conn:  # noqa: SLF001
        _ensure_schema(conn)
        rows = conn.execute(
            "SELECT model,COUNT(*) calls,SUM(charged_yuan) charged_yuan, "
            "SUM(status='estimated') estimated_calls, SUM(status='reserved') pending_calls, "
            "SUM(CASE WHEN status='settled' THEN input_tokens ELSE 0 END) input_tokens, "
            "SUM(CASE WHEN status='settled' THEN output_tokens ELSE 0 END) output_tokens, "
            "SUM(cached_tokens) cached_tokens, SUM(cache_write_tokens) cache_write_tokens, "
            "SUM(cache_saved_yuan) cache_saved_yuan, "
            "SUM(CASE WHEN status IN ('settled','estimated') THEN points ELSE 0 END) points "
            "FROM llm_usage WHERE created_at>=? AND status IN ('reserved','settled','estimated') "
            "GROUP BY model ORDER BY model",
            (_month_start(now),),
        ).fetchall()
        totals = conn.execute(
            "SELECT COALESCE(SUM(charged_yuan),0) charged_yuan,"
            "COALESCE(SUM(CASE WHEN status='reserved' THEN reserved_yuan ELSE 0 END),0) reserved_yuan "
            "FROM llm_usage WHERE created_at>=? AND status IN ('reserved','settled','estimated')",
            (_month_start(now),),
        ).fetchone()
    try:
        budget = float(os.getenv("KUNAI_LLM_MONTHLY_BUDGET_YUAN", "0"))
    except ValueError:
        budget = 0
    inputs = sum(r["input_tokens"] for r in rows)
    cached = sum(r["cached_tokens"] for r in rows)
    return {"input_tokens": inputs, "cached_tokens": cached,
            "cache_hit_ratio": cached / inputs if inputs else None,
            "cache_write_tokens": sum(r["cache_write_tokens"] for r in rows),
            "cache_saved_yuan": round(sum(r["cache_saved_yuan"] for r in rows), 8),
            "estimated_calls": sum(r["estimated_calls"] for r in rows),
            "month_spent_yuan": round(float(totals["charged_yuan"] or 0), 6),
            "month_reserved_yuan": round(float(totals["reserved_yuan"] or 0), 6),
            "month_budget_yuan": budget if math.isfinite(budget) else 0,
            "models": [dict(row) for row in rows]}
