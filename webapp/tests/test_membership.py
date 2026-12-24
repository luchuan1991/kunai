"""会员卡与积分：开卡 / 续费 / 用完转积分 / 过期作废 / 自带 Key 不扣。

这些规则对应用户能看到的钱：任何一条放松，都会出现
"卡到期了额度还能用"或"预排的 12 期一天就到账"。
"""

from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import time
from pathlib import Path

import pytest

_TMP = Path(tempfile.mkdtemp(prefix="kunai_member_test_"))
os.environ["KUNAI_VAR_DIR"] = str(_TMP)
os.environ["KUNAI_SANDBOX"] = "local"
os.environ.pop("KUNAI_REQUIRE_LOGIN", None)
os.environ.pop("KUNAI_ADMIN_USERS", None)

WEBAPP = Path(__file__).resolve().parent.parent
if str(WEBAPP) not in sys.path:
    sys.path.insert(0, str(WEBAPP))

from app import config as _cfg  # noqa: E402

_cfg.VAR_DIR = _TMP

from app import accounts as _acc  # noqa: E402

_acc.ACCOUNTS_DIR = _TMP / "accounts"
_acc.DB_PATH = _TMP / "accounts" / "account.db"
_acc._PHONE_SALT = None

from app import billing, membership, rewards, user_llm  # noqa: E402

DAY = 86400


@pytest.fixture(scope="module", autouse=True)
def _db():
    from _isolation import isolate

    isolate(_TMP)
    _acc.init_db()
    rewards.init_db()
    billing.init_db()
    membership.ensure_schema()
    user_llm.init_db()


_n = [0]


def _user() -> int:
    _n[0] += 1
    u = _acc.create_user(phone=f"1370000{_n[0]:04d}", nickname="", password="kunai123")
    return int(u["id"])


def _points(uid: int) -> int:
    return int(_acc.get_user(uid)["compute"])


MONTH = membership.CARDS["month"]["per_period"]["member"]


def test_open_month_card_only_current_period_counts():
    uid = _user()
    base = _points(uid)
    r = membership.open_card(uid, "month", admin_id=1)
    b = r["balance"]
    assert b["member"] == MONTH
    assert b["points"] == base, "会员额度不进积分池"
    assert _acc.get_user(uid)["plan"] == "member"
    assert rewards.entitlements(uid)["gpu_hours"] == 10


def test_year_card_schedules_periods_not_all_at_once():
    uid = _user()
    membership.open_card(uid, "year", admin_id=1)
    b = membership.balance(uid)
    # 本期额度 + 开卡赠送；后面 11 期只是预排，不可用
    year = membership.CARDS["year"]
    assert b["member"] == year["per_period"]["member"] + year["bonus"]["member"]
    assert b["member_upcoming"] == year["per_period"]["member"] * 11
    assert _acc.get_user(uid)["plan"] == "member_y"
    assert rewards.entitlements(uid)["gpu_hours"] == 10
    assert abs(membership.card_until(uid) - time.time() - 365 * DAY) < 60, "年卡 365 天"


def test_renew_extends_from_current_expiry():
    uid = _user()
    first = membership.open_card(uid, "month", admin_id=1)
    second = membership.open_card(uid, "month", admin_id=1)
    assert abs(second["starts_at"] - first["until"]) < 1, "续费从到期日往后接"
    assert membership.balance(uid)["member"] == MONTH, "续费的期次还没开始"


def test_charge_member_first_then_points():
    uid = _user()
    membership.recharge(uid, 1000, admin_id=1, paid=10)
    pts = _points(uid)
    membership.open_card(uid, "month", admin_id=1)
    r = membership.charge(uid, MONTH - 200, "t1")
    assert r == {"member": MONTH - 200, "points": 0, "short": 0}
    r = membership.charge(uid, 500, "t2")
    assert r["member"] == 200 and r["points"] == 300 and r["short"] == 0
    assert _points(uid) == pts - 300


def test_charge_never_goes_negative():
    uid = _user()
    left = _points(uid)
    r = membership.charge(uid, left + 50, "big")
    assert r["points"] == left and r["short"] == 50
    assert _points(uid) == 0
    assert membership.balance(uid)["total"] == 0


def test_expired_period_is_void():
    uid = _user()
    membership.open_card(uid, "month", admin_id=1)
    with _acc._conn() as conn:
        conn.execute("UPDATE grants SET starts_at=starts_at-?, expires_at=expires_at-?"
                     " WHERE user_id=?", (31 * DAY, 31 * DAY, uid))
        conn.commit()
    assert membership.balance(uid)["member"] == 0
    assert membership.charge(uid, 100, "after")["member"] == 0
    assert membership.sync_plan(uid) == "free", "卡到期回到 free"


def test_own_key_skips_charge():
    uid = _user()
    pts = _points(uid)
    r = membership.charge(uid, 500, "own", own_key=True)
    assert r["member"] == 0 and r["points"] == 0
    assert _points(uid) == pts


def test_recharge_and_adjust_require_valid_input():
    uid = _user()
    with pytest.raises(ValueError):
        membership.recharge(uid, 0, admin_id=1)
    with pytest.raises(ValueError):
        membership.adjust(uid, 100, admin_id=1, reason="")
    pts = _points(uid)
    membership.adjust(uid, -100, admin_id=1, reason="纠错")
    assert _points(uid) == max(0, pts - 100)


def test_every_valid_invite_shows_three_cards_for_visitor_to_pick():
    inv = membership.create_card_invite(1, "quarter")
    offer = membership.invite_offer(inv["code"])
    assert offer and offer["card"] == "quarter"
    assert {c["code"] for c in offer["cards"]} == {"month", "quarter", "year"}
    assert all(c["bonus_gpu"] == 0 and c["gpu_per_month"] == 10 for c in offer["cards"])
    plain = rewards.create_invite(1)
    plain_offer = membership.invite_offer(plain["code"])
    assert plain_offer and plain_offer["card"] == "", "普通邀请码也展示三档卡，不预选卡种"
    assert {c["code"] for c in plain_offer["cards"]} == {"month", "quarter", "year"}
    assert membership.invite_offer("NOPE") is None


def test_future_grant_not_consumable():
    uid = _user()
    rewards.add_grant(uid, "gpu", 5, days=30, starts_at=time.time() + 10 * DAY)
    assert rewards.entitlements(uid)["gpu_hours"] == 0
    assert rewards.consume(uid, "gpu", 1) == 0


def test_refunds_reclaim_only_purchased_grants_and_points():
    uid = _user()
    initial = _points(uid)
    membership.open_card(uid, "year", admin_id=1)
    order = billing.list_orders(uid)[0]
    billing.refund(order["id"], admin_id=1)
    assert membership.balance(uid)["member_upcoming"] == 0
    assert membership.balance(uid)["plan"] == "free"
    assert rewards.entitlements(uid)["model_calls"] == 0
    assert rewards.entitlements(uid)["gpu_hours"] == 0
    membership.recharge(uid, 500, admin_id=1, paid=5)
    order = billing.list_orders(uid)[0]
    billing.refund(order["id"], admin_id=1)
    assert _points(uid) == initial
    with pytest.raises(ValueError):
        billing.refund(order["id"], admin_id=1)


def test_model_budget_and_quota_reserve_atomically(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor

    from app import llm_costing as costs

    uid = _user()
    rewards.add_grant(uid, "model", 2)

    def reserve(base="https://example.invalid/v1"):
        return costs.reserve_call(uid, "demo", base, own_key=False, input_bytes=200,
                                  max_output_tokens=100)

    monkeypatch.delenv("KUNAI_LLM_PRICES_JSON", raising=False)
    assert reserve("http://127.0.0.1:11434") is None
    with pytest.raises(costs.LLMUsageLimit):
        reserve()
    monkeypatch.setenv("KUNAI_LLM_MONTHLY_BUDGET_YUAN", "0.06")
    monkeypatch.setenv("KUNAI_LLM_MAX_CALL_YUAN", "0.05")
    monkeypatch.setenv("KUNAI_LLM_PRICES_JSON",
                       '{"demo":{"input_yuan_per_million":100,"output_yuan_per_million":100}}')
    with ThreadPoolExecutor(2) as pool:
        calls = [pool.submit(reserve) for _ in range(2)]
    assert sum(isinstance(c.exception(), costs.LLMUsageLimit) for c in calls) == 1
    held = next(c.result() for c in calls if not c.exception())
    assert rewards.entitlements(uid)["model_calls"] == 1
    costs.cancel_call(held)
    costs.cancel_call(held)
    assert rewards.entitlements(uid)["model_calls"] == 2
    costs.settle_call(reserve(), 20, 10)
    costs.settle_call(reserve(), None, None)
    summary = costs.usage_summary()
    assert summary["month_reserved_yuan"] == 0
    assert summary["month_spent_yuan"] == pytest.approx(0.0458)
    assert summary["models"][0]["estimated_calls"] == 1
    assert rewards.entitlements(uid)["model_calls"] == 0


@pytest.mark.parametrize("card", ["month", "quarter", "year"])
def test_active_vip_ai_independent_of_model_grants(monkeypatch, card):
    from app import llm_costing as costs

    uid = _user()
    monkeypatch.setenv("KUNAI_LLM_MONTHLY_BUDGET_YUAN", "10")
    monkeypatch.setenv("KUNAI_LLM_MAX_CALL_YUAN", "1")
    monkeypatch.setenv("KUNAI_LLM_PRICES_JSON",
                       '{"demo":{"input_yuan_per_million":1,"output_yuan_per_million":1}}')

    def reserve():
        return costs.reserve_call(uid, "demo", "https://example.invalid/v1", own_key=False,
                                  input_bytes=200, max_output_tokens=100)

    membership.open_card(uid, card, 1)
    with _acc._conn() as conn:
        conn.execute("UPDATE grants SET used=amount WHERE user_id=?", (uid,))
        conn.execute("UPDATE users SET compute=0 WHERE id=?", (uid,))
    assert membership.balance(uid)["vip_ai"]
    held = reserve()
    assert held["vip_ai"] and not held["debits"]
    costs.settle_call(held, 20, 10)
    rewards.add_grant(uid, "model", 1)
    costs.cancel_call(reserve())
    assert rewards.entitlements(uid)["model_calls"] == 1
    with _acc._conn() as conn:
        conn.execute("UPDATE grants SET starts_at=? WHERE user_id=? AND kind='member'",
                     (time.time() + 60, uid))
    assert not membership.balance(uid)["vip_ai"]
    assert not (normal := reserve())["vip_ai"]
    costs.settle_call(normal, 20, 10)
    with _acc._conn() as conn:
        conn.execute("UPDATE grants SET starts_at=0,expires_at=? WHERE user_id=? AND kind='member'",
                     (time.time(), uid))
    # 没有卡、没有赠送次数时改按积分扣，积分为 0 就拒绝
    with pytest.raises(costs.LLMUsageLimit, match="积分不足"):
        reserve()
    membership.open_card(uid, "month", 1)
    costs.cancel_call(reserve())
    monkeypatch.setenv("KUNAI_LLM_MAX_CALL_YUAN", "0")
    with pytest.raises(costs.LLMUsageLimit, match="预算"):
        reserve()


@pytest.fixture
def cache_account(monkeypatch):
    from app import llm_costing as costs

    uid = _user()
    _acc.add_compute(uid, 2000, "adjust", "test", "cache")
    costs.set_user_cap(uid, 0, 1)
    monkeypatch.setenv("KUNAI_LLM_MONTHLY_BUDGET_YUAN", "200")
    monkeypatch.setenv("KUNAI_LLM_MAX_CALL_YUAN", "20")
    monkeypatch.setenv("KUNAI_LLM_PRICES_JSON", json.dumps({"sample": {
        "input_yuan_per_million": 1000, "output_yuan_per_million": 2000,
        "cached_input_yuan_per_million": 50, "cache_write_yuan_per_million": 1250,
    }}))
    monkeypatch.setenv("KUNAI_LLM_PRICE_MULTIPLIER_JSON", '{"sample":0.69}')

    def reserve():
        return costs.reserve_call(uid, "sample", "https://example.invalid", own_key=False,
                                  input_bytes=2000, max_output_tokens=200)
    return uid, reserve


def test_cache_settlement_and_cost_floor(cache_account, monkeypatch):
    from app import llm_costing as costs, user_model

    uid, reserve = cache_account
    initial = _points(uid)
    assert user_model.factor("sample") == 0.69
    held = reserve()
    assert held["reserved_yuan"] == pytest.approx(3.06)
    monkeypatch.setenv("KUNAI_LLM_PRICE_MULTIPLIER_JSON", '{"sample":0.11}')
    usage = {"prompt_tokens": 1000, "prompt_cache_hit_tokens": 960, "completion_tokens": 0}
    costs.settle_usage(held, usage)
    costs.settle_usage(held, usage)
    costs.cancel_call(held)
    assert _points(uid) == initial - 69
    costs.settle_usage(reserve(), usage)
    assert _points(uid) == initial - 80
    costs.settle_usage(reserve(), {"prompt_tokens": 1000, "completion_tokens": 0})
    assert _points(uid) == initial - 180
    with _acc._conn() as conn:
        row = conn.execute("SELECT * FROM llm_usage WHERE id=?", (held["id"],)).fetchone()
    assert row["charged_yuan"] == pytest.approx(0.088)
    assert row["cache_saved_yuan"] == pytest.approx(0.912)
    assert row["price_multiplier"] == 0.69


def test_cache_unknown_price_and_partial_usage(cache_account, monkeypatch):
    from app import llm_costing as costs

    uid, reserve = cache_account
    monkeypatch.setenv("KUNAI_LLM_PRICES_JSON", json.dumps({"sample": {
        "input_yuan_per_million": 1000, "output_yuan_per_million": 2000}}))
    initial = _points(uid)
    costs.settle_usage(reserve(), {"prompt_tokens": 70, "prompt_cache_hit_tokens": 70,
                                   "completion_tokens": 0})
    assert _points(uid) == initial - 7
    held = reserve()
    costs.settle_usage(held, {"input_tokens": 55, "cache_read_input_tokens": 100})
    with _acc._conn() as conn:
        rows = conn.execute("SELECT * FROM llm_usage WHERE user_id=? ORDER BY id", (uid,)).fetchall()
    assert rows[0]["cache_saved_yuan"] == 0
    assert rows[1]["status"] == "estimated"
    assert rows[1]["charged_yuan"] == held["reserved_yuan"]
    assert rows[1]["cached_tokens"] == 0


def test_cache_prefix_routes():
    from app import llm_costing as costs

    payload = {"model": "sample", "messages": [{"role": "user", "content": "private"}]}
    costs.cache_prefix(payload, "https://api.deepseek.com", "agent")
    assert "prompt_cache_key" not in payload
    costs.cache_prefix(payload, "https://api.openai.com/v1", "agent")
    assert payload["prompt_cache_key"] == "kunai:agent"
    body = {"model": "sample", "system": "stable\nvariable",
            "messages": [{"role": "assistant", "content": "context"},
                         {"role": "user", "content": "new"}]}
    costs.cache_prefix(body, "https://example.invalid", "chat", anthropic=True,
                       stable_system="stable", price={"cache_control": True}, history=True)
    assert body["system"][0]["text"] == "stable"
    assert "cache_control" not in body["system"][1]
    assert "cache_control" in body["messages"][0]["content"][0]
    assert body["messages"][-1]["content"] == "new"


def test_cache_restores_allowance(cache_account):
    from app import llm_costing as costs

    uid, reserve = cache_account
    costs.set_user_cap(uid, 0.20, 1)
    initial = _points(uid)
    held = reserve()
    assert _points(uid) < initial
    costs.settle_usage(held, {"input_tokens": 1000, "input_tokens_details": {"cached_tokens": 1000},
                              "output_tokens": 10})
    assert _points(uid) == initial
    assert costs.user_cap(uid)["month_spent_yuan"] == pytest.approx(0.07)


def test_stream_cache_accounting(cache_account, monkeypatch):
    from app import llm_costing as costs
    from app.api import chat

    uid, reserve = cache_account
    events = [{"type": "message_start", "message": {"usage": {
        "input_tokens": 50, "output_tokens": 1, "cache_creation_input_tokens": 200,
        "cache_read_input_tokens": 750}}},
        {"type": "message_delta", "usage": {"output_tokens": 10}}, {"type": "message_stop"}]

    def stream(*args, **kwargs):
        return io.BytesIO("".join("data: " + json.dumps(e) + "\n" for e in events).encode())

    monkeypatch.setattr(costs.vault, "open_model", stream)
    base = "https://example.invalid"
    list(chat._iter_anthropic({}, base, "", reserve()))
    events[:] = [{"choices": [], "usage": {"prompt_tokens": 1000, "completion_tokens": 10,
                 "prompt_tokens_details": {"cached_tokens": 750}}}]
    list(chat._iter_completion({}, base, "", reserve()))
    with _acc._conn() as conn:
        rows = conn.execute("SELECT * FROM llm_usage WHERE user_id=? ORDER BY id", (uid,)).fetchall()
    assert [r["input_tokens"] for r in rows] == [1000, 1000]
    assert [r["charged_yuan"] for r in rows] == pytest.approx([0.3575, 0.3075])
    assert rows[0]["cache_write_tokens"] == 200
    assert rows[0]["cache_saved_yuan"] == pytest.approx(0.6625)
    assert costs.usage_summary()["cache_hit_ratio"] > 0


def test_agent_cache_prefix_and_write_cost(cache_account, monkeypatch):
    from app import agent_llm, llm_costing as costs

    uid, _ = cache_account
    seen = []
    monkeypatch.setattr(agent_llm, "effective", lambda *a: {
        "model": "sample", "own": False, "ready": True, "key": "dummy",
        "base_url": "https://example.invalid", "protocol": "anthropic"})

    def response(req, timeout):
        seen.append(json.loads(req.data))
        return io.BytesIO(json.dumps({"content": [{"type": "text", "text": "ok"}],
            "usage": {"input_tokens": 10, "cache_creation_input_tokens": 100,
                      "cache_read_input_tokens": 0, "output_tokens": 1}}).encode())

    monkeypatch.setattr(costs.vault, "open_model", response)
    for prompt in ("first", "second"):
        assert agent_llm.chat(prompt, system="stable", reference="shared", user_id=uid,
                              max_tokens=5) == ("ok", 110, 1)
    assert seen[0]["system"] == seen[1]["system"]
    assert seen[0]["messages"][0]["content"][0]["cache_control"] == {"type": "ephemeral"}
    assert seen[1]["messages"][0]["content"][1]["text"] == "second"
    with _acc._conn() as conn:
        row = conn.execute("SELECT * FROM llm_usage WHERE user_id=?", (uid,)).fetchone()
    assert row["cache_saved_yuan"] == pytest.approx(-0.025)
    assert row["charged_yuan"] == pytest.approx(0.137)


def test_gpu_reservation_rolls_back_and_settles_once():
    from app import compute_jobs

    uid = _user()
    rewards.add_grant(uid, "gpu", 1)
    with pytest.raises(ValueError):
        compute_jobs.reserve_gpu(uid, 2)
    ref = compute_jobs.reserve_gpu(uid, 1)
    assert rewards.entitlements(uid)["gpu_hours"] == 0
    assert compute_jobs.settle_hold(ref, 0.25) == (0.25, 0)
    assert compute_jobs.settle_hold(ref, 0) == (0.25, 0)
    assert rewards.entitlements(uid)["gpu_hours"] == 0.75


def test_exhaustion_pauses_and_resumes_at_next_step(monkeypatch):
    from app import agent_runner, agent_store, user_model

    agent_store.init_db()
    user_model.init_db()
    uid = _user()
    membership.adjust(uid, 5 - _points(uid), 1, "测试断点")
    task = agent_store.create_task(uid, "做统计")
    ran = []

    def dispatch(task, ws, spec):
        ran.append(spec["tool"])
        return {}, 3

    monkeypatch.setattr(agent_runner, "_dispatch", dispatch)
    agent_runner._run_inner(task["id"])
    paused = agent_store.get_task(task["id"])
    assert paused["status"] == "paused" and "购买积分" in paused["error"]
    planned = [step["tool"] for step in paused["plan"]["steps"]]
    assert len(planned) > 1
    assert ran == planned[:1]
    agent_runner._run_inner(task["id"])
    assert ran == planned[:1]
    membership.recharge(uid, 100, 1)
    agent_runner._run_inner(task["id"])
    assert ran == planned
    assert agent_store.get_task(task["id"])["status"] == "done"
