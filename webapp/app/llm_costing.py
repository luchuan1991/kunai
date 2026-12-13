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
from typing import Any
from urllib.parse import urlparse

from . import accounts, registration, rewards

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
"""


class LLMUsageLimit(ValueError):
    """A platform-funded model request cannot be safely priced or budgeted."""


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
    for model, row in data.items():
        if not isinstance(row, dict):
            continue
        try:
            input_rate = float(row.get("input_yuan_per_million", -1))
            output_rate = float(row.get("output_yuan_per_million", -1))
        except (TypeError, ValueError) as exc:
            raise LLMUsageLimit(f"模型 {model} 的计价必须是数字") from exc
        if (math.isfinite(input_rate) and math.isfinite(output_rate)
                and input_rate >= 0 and output_rate >= 0):
            prices[str(model)] = {"input": input_rate, "output": output_rate}
    return prices


def is_loopback(base_url: str) -> bool:
    host = (urlparse(base_url).hostname or "").lower()
    return host in {"localhost", "127.0.0.1", "::1"}


def _ensure_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)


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
    estimate = (input_tokens * price["input"] + output_tokens * price["output"]) / 1_000_000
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

        debits = rewards.debit_grants(conn, user_id, "model", 1)
        if sum(value for _, value in debits) < 1:
            raise LLMUsageLimit("大模型调用额度不足，请使用自己的模型 Key 或联系管理员")
        trial = any(conn.execute("SELECT ref FROM grants WHERE id=?", (gid,)).fetchone()[0]
                    == "signup:trial" for gid, _ in debits)
        if trial:
            cap = registration.settings(conn).daily_yuan
            if cap <= 0 or registration.trial_cost(conn, now) + estimate > cap:
                raise LLMUsageLimit("今日免费模型预算不足，请明天再试或使用自有 Key")
        cur = conn.execute(
            "INSERT INTO llm_usage(user_id,model,input_tokens,output_tokens,reserved_yuan,"
            "status,created_at) VALUES(?,?,?,?,?,'reserved',?)",
            (user_id, model, input_tokens, output_tokens, estimate, now),
        )
        if trial:
            conn.execute("INSERT INTO trial_calls VALUES(?)", (cur.lastrowid,))
        conn.commit()
        return {"id": int(cur.lastrowid), "reserved_yuan": estimate,
                "debits": debits, "prices": price, "input_tokens": input_tokens,
                "output_tokens": output_tokens, "user_id": user_id}


def settle_call(reservation: dict[str, Any] | None, input_tokens: int | None,
                output_tokens: int | None) -> None:
    """Settle reported usage, or charge the reserved maximum if usage is missing."""
    if not reservation:
        return
    try:
        used_input, used_output = int(input_tokens), int(output_tokens)
        has_usage = used_input >= 0 and used_output >= 0 and used_input + used_output > 0
    except (TypeError, ValueError, OverflowError):
        has_usage = False
    if not has_usage:
        used_input, used_output = reservation["input_tokens"], reservation["output_tokens"]
    rates = reservation["prices"]
    actual = ((used_input * rates["input"] + used_output * rates["output"]) / 1_000_000
              if has_usage else reservation["reserved_yuan"])
    with accounts._conn() as conn:  # noqa: SLF001
        _ensure_schema(conn)
        conn.execute(
            "UPDATE llm_usage SET input_tokens=?,output_tokens=?,charged_yuan=?,"
            "status=?,settled_at=? WHERE id=? AND status='reserved'",
            (used_input, used_output, actual, "settled" if has_usage else "estimated",
             time.time(), reservation["id"]),
        )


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


def request_json(req: urllib.request.Request, *, user_id: int, model: str,
                 max_tokens: int, timeout: int, own_key: bool = False,
                 has_images: bool = False) -> dict:
    """统一处理非流式请求。超时或上游未回传用量时保留预估成本。"""
    reservation = reserve_call(user_id, model, req.full_url, own_key=own_key,
                               input_bytes=len(req.data or b""), max_output_tokens=max_tokens,
                               has_images=has_images)
    usage = {}
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
        if isinstance(data.get("usage"), dict):
            usage = data["usage"]
        return data
    except urllib.error.HTTPError:
        cancel_call(reservation)
        reservation = None
        raise
    finally:
        settle_call(reservation, usage.get("prompt_tokens"), usage.get("completion_tokens"))


def usage_summary() -> dict[str, Any]:
    now = time.time()
    with accounts._conn() as conn:  # noqa: SLF001
        _ensure_schema(conn)
        rows = conn.execute(
            "SELECT model,COUNT(*) calls,SUM(charged_yuan) charged_yuan, "
            "SUM(status='estimated') estimated_calls, SUM(status='reserved') pending_calls, "
            "SUM(CASE WHEN status='settled' THEN input_tokens ELSE 0 END) input_tokens, "
            "SUM(CASE WHEN status='settled' THEN output_tokens ELSE 0 END) output_tokens "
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
    return {"month_spent_yuan": round(float(totals["charged_yuan"] or 0), 6),
            "month_reserved_yuan": round(float(totals["reserved_yuan"] or 0), 6),
            "month_budget_yuan": budget if math.isfinite(budget) else 0,
            "models": [dict(row) for row in rows]}
