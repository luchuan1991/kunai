"""签到 / 邀请额度 / 发放 / 订阅计费 的回归测试。

每个用例都带一句"为什么这样断言"——这些规则一旦放松，就会出现
"钱收了额度不到"或"邀请码被人刷"的事故。
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

import pytest

_TMP = Path(tempfile.mkdtemp(prefix="kunai_rewards_test_"))
os.environ["KUNAI_VAR_DIR"] = str(_TMP)
os.environ["KUNAI_SANDBOX"] = "local"
os.environ.pop("KUNAI_REQUIRE_LOGIN", None)
os.environ.pop("KUNAI_ADMIN_USERS", None)

WEBAPP = Path(__file__).resolve().parent.parent
if str(WEBAPP) not in sys.path:
    sys.path.insert(0, str(WEBAPP))

from _isolation import provision
from fastapi.testclient import TestClient  # noqa: E402

from app import config as _cfg  # noqa: E402

_cfg.VAR_DIR = _TMP
_cfg.UPLOADS_DIR = _TMP / "uploads"
_cfg.ANALYSIS_DIR = _TMP / "analysis"
_cfg.PROJECTS_DIR = _TMP / "projects"

from app import accounts as _acc  # noqa: E402

_acc.ACCOUNTS_DIR = _TMP / "accounts"
_acc.DB_PATH = _TMP / "accounts" / "account.db"
_acc._PHONE_SALT = None

from app import agent_store as _store  # noqa: E402

_store.AGENT_DIR = _TMP / "agent"
_store.DB_PATH = _TMP / "agent" / "agent.db"
_store.WORKSPACE_ROOT = _TMP / "agent" / "workspaces"

from app.main import create_app  # noqa: E402
from app import accounts  # noqa: E402


@pytest.fixture(scope="module")
def client():
    """独立一份账号库：本模块要断言"第一个注册的是管理员"，
    与别的模块共用库时会因为已有账号而失败。"""
    # 不写 tests._isolation：webapp/tests 没有 __init__.py，全量跑时别的 tests 包
    # 会先占住这个名字。pytest prepend 模式已把本目录放进 sys.path。
    from _isolation import isolate

    isolate(_TMP)
    _acc.init_db()
    return TestClient(create_app())


@pytest.fixture(scope="module")
def admin(client):
    r = provision(client, json={
        "phone": "13900001000", "password": "kunai123", "nickname": "管理员"})
    assert r.status_code == 200, r.text
    _acc.set_role(r.json()["user"]["id"], "admin")
    return {"token": r.json()["token"], "user": _acc.get_user(r.json()["user"]["id"])}


def _h(who):
    return {"Authorization": "Bearer " + who["token"]}


def _new_user(client, phone):
    r = provision(client, json={
        "phone": phone, "password": "kunai123", "nickname": phone[-4:]})
    assert r.status_code == 200, r.text
    return {"token": r.json()["token"], "user": r.json()["user"]}


# ---------------------------------------------------------------------------
# 订阅：四档 + 月付/年付
# ---------------------------------------------------------------------------
def test_card_catalog_is_admin_only(client, admin):
    assert client.get("/api/billing/plans").json()["plans"] == []
    assert TestClient(create_app()).get("/api/membership/cards").status_code in (401, 403)
    cards = client.get("/api/membership/cards", headers=_h(admin)).json()["cards"]
    assert [c["code"] for c in cards] == ["month", "quarter", "year"]
    assert [c["days"] for c in cards] == [30, 90, 365]


def test_year_cycle_is_cheaper_per_month(client, admin):
    month, quarter, year = client.get("/api/membership/cards", headers=_h(admin)).json()["cards"]
    assert year["price"] / 12 < quarter["price"] / 3 < month["price"]


def test_quote_rejects_unknown_plan(client):
    assert client.get("/api/billing/quote?plan=gold").status_code == 400
    assert client.get("/api/billing/quote?plan=pro&cycle=week").status_code == 400


def test_order_requires_login(client):
    bare = TestClient(create_app())
    r = bare.post("/api/billing/orders", json={"plan": "pro", "cycle": "month"})
    assert r.status_code == 401


def test_order_and_pay_grants_quota(client, admin):
    """管理员收款开卡，仅当前期和赠送生效，订单不能重复核销。"""
    from app import billing, membership, rewards

    uid = _new_user(client, "13900002999")["user"]["id"]
    result = client.post(f"/api/membership/users/{uid}/card", json={"card": "year"},
                         headers=_h(admin)).json()["result"]
    order = billing.list_orders(uid)[0]
    card = membership.CARDS["year"]
    assert order["order_no"] == result["order_no"] and order["amount"] == card["price"]
    assert order["status"] == "paid" and result["plan"] == card["plan"]
    ent = rewards.entitlements(uid)
    assert ent["gpu_hours"] == card["per_period"]["gpu"] + card["bonus"].get("gpu", 0)
    assert ent["model_calls"] == card["per_period"]["model"]
    assert result["balance"]["member_upcoming"] == 11 * card["per_period"]["member"]
    again = client.post(f"/api/billing/orders/{order['id']}/pay", json={}, headers=_h(admin))
    assert again.status_code == 400


def test_gpu_grant_expires(client, admin):
    from app import rewards

    uid = admin["user"]["id"]
    g = rewards.add_grant(uid, "gpu", 5, days=1, note="测试 1 天后到期")
    got = [x for x in rewards.list_grants(uid) if x["id"] == g["id"]][0]
    assert got["expires_at"] > time.time()
    assert got["days_left"] == 1
    # 人为把它推到过去，确认不再出现在有效额度里
    import sqlite3

    with sqlite3.connect(_TMP / "accounts" / "account.db") as c:
        c.execute("UPDATE grants SET expires_at=? WHERE id=?", (time.time() - 10, g["id"]))
        c.commit()
    assert not any(x["id"] == g["id"] for x in rewards.list_grants(uid))
    assert all(x["id"] != g["id"] for x in rewards.entitlements(uid)["gpu_items"])


# ---------------------------------------------------------------------------
# 签到
# ---------------------------------------------------------------------------
def test_checkin_once_per_day_and_streak(client):
    from app import rewards

    u = _new_user(client, "13900002000")
    h = _h(u)
    first = client.post("/api/rewards/checkin", headers=h)
    assert first.status_code == 200
    assert first.json()["result"]["reward"] == rewards.CHECKIN_BASE

    dup = client.post("/api/rewards/checkin", headers=h)
    assert dup.status_code == 400, "同一自然日只能签一次"

    # 伪造"昨天签过，连续 3 天" → 今天应得 100 + 20*3
    from app import rewards

    yesterday = rewards.today_cn(time.time() - 86400)
    with accounts._conn() as conn:  # noqa: SLF001
        conn.execute("UPDATE checkins SET day=? WHERE user_id=?", (yesterday, u["user"]["id"]))
        conn.execute("UPDATE checkins SET streak=3 WHERE user_id=?", (u["user"]["id"],))
        conn.commit()
    nxt = client.get("/api/rewards/checkin", headers=h).json()["status"]["next_reward"]
    assert nxt == rewards.CHECKIN_BASE


def test_checkin_bonus_capped(client):
    from app import rewards

    u = _new_user(client, "13900003000")
    h = _h(u)
    from app import accounts

    yesterday = rewards.today_cn(time.time() - 86400)
    with accounts._conn() as conn:  # noqa: SLF001
        conn.execute("INSERT INTO checkins(user_id,day,streak,reward,created_at)"
                     " VALUES(?,?,?,?,?)", (u["user"]["id"], yesterday, 30, 220, time.time()))
        conn.commit()
    r = client.post("/api/rewards/checkin", headers=h).json()["result"]
    assert r["reward"] == rewards.CHECKIN_BASE, "连续签到也只发放基础积分"


# ---------------------------------------------------------------------------
# 邀请码：带 GPU 与模型额度
# ---------------------------------------------------------------------------
def test_invite_requires_admin(client):
    u = _new_user(client, "13900004000")
    r = client.post("/api/rewards/invites", json={"gpu_hours": 30}, headers=_h(u))
    assert r.status_code == 403, "普通用户不能发码"


def test_invite_with_quota_bundle(client, admin):
    inv = client.post("/api/rewards/invites", json={
        "role": "user", "compute": 20000, "gpu_hours": 30, "gpu_days": 30,
        "model_quota": 5000, "note": "试点课题组"}, headers=_h(admin)).json()["invite"]
    assert len(inv["code"]) == 8

    u = _new_user(client, "13900005000")
    r = client.post("/api/rewards/redeem", json={"code": inv["code"]}, headers=_h(u))
    assert r.status_code == 200, r.text
    ent = client.get("/api/rewards/quota", headers=_h(u)).json()["entitlements"]
    assert ent["gpu_hours"] == 30
    assert ent["model_calls"] == 5000
    # 兑换后额度必须带到期时间，不是永久
    assert ent["gpu_until"] > time.time()

    again = client.post("/api/rewards/redeem", json={"code": inv["code"]}, headers=_h(u))
    assert again.status_code == 400, "邀请码只能用一次"


def test_invite_admin_role_promotes(client, admin):
    inv = client.post("/api/rewards/invites",
                      json={"role": "admin", "note": "给合作 PI"},
                      headers=_h(admin)).json()["invite"]
    u = _new_user(client, "13900006000")
    client.post("/api/rewards/redeem", json={"code": inv["code"]}, headers=_h(u))
    assert accounts.get_user(u["user"]["id"])["role"] == "admin"


# ---------------------------------------------------------------------------
# 管理员发放
# ---------------------------------------------------------------------------
def test_admin_grant_compute_gpu_model(client, admin):
    u = _new_user(client, "13900007000")
    uid = u["user"]["id"]
    base = accounts.get_user(uid)["compute"]

    client.post("/api/rewards/grants", json={
        "user_id": uid, "kind": "compute", "amount": 5000, "days": 0,
        "note": "算力补助"}, headers=_h(admin))
    assert accounts.get_user(uid)["compute"] == base + 5000

    client.post("/api/rewards/grants", json={
        "user_id": uid, "kind": "gpu", "amount": 50, "days": 14,
        "note": "两周 GPU"}, headers=_h(admin))
    client.post("/api/rewards/grants", json={
        "user_id": uid, "kind": "model", "amount": 8000, "days": 14,
        "note": "模型额度"}, headers=_h(admin))

    ent = client.get("/api/rewards/quota", headers=_h(u)).json()["entitlements"]
    assert ent["gpu_hours"] == 50
    assert ent["model_calls"] == 8000


def test_grant_requires_admin_and_valid_kind(client, admin):
    u = _new_user(client, "13900008000")
    assert client.post("/api/rewards/grants", json={
        "user_id": u["user"]["id"], "kind": "compute", "amount": 100},
        headers=_h(u)).status_code == 403
    assert client.post("/api/rewards/grants", json={
        "user_id": u["user"]["id"], "kind": "bitcoin", "amount": 1},
        headers=_h(admin)).status_code == 400


def test_consume_uses_soonest_expiry_first(client, admin):
    """扣减先花快过期的，否则临期额度总是白放过期。"""
    from app import rewards

    uid = admin["user"]["id"]
    g_far = rewards.add_grant(uid, "gpu", 10, days=90, note="远期")
    g_near = rewards.add_grant(uid, "gpu", 10, days=1, note="临期")
    before = {g["id"]: g["remaining"] for g in rewards.list_grants(uid)}
    rewards.consume(uid, "gpu", 6)
    after = {g["id"]: g["remaining"] for g in rewards.list_grants(uid)}
    assert after[g_near["id"]] == before[g_near["id"]] - 6
    assert after[g_far["id"]] == before[g_far["id"]], "远期额度不该被动"


def test_revoke_grant(client, admin):
    from app import rewards

    uid = admin["user"]["id"]
    g = rewards.add_grant(uid, "model", 100, days=30, note="待回收")
    r = client.delete(f"/api/rewards/grants/{g['id']}", headers=_h(admin))
    assert r.status_code == 200
    left = [x for x in rewards.list_grants(uid) if x["id"] == g["id"]]
    assert not left or left[0]["remaining"] == 0


# ---------------------------------------------------------------------------
# 账户汇总
# ---------------------------------------------------------------------------
def test_me_summary_shape(client, admin):
    d = client.get("/api/billing/me/summary", headers=_h(admin)).json()
    for k in ("user", "plan", "plans", "entitlements", "grants", "checkin", "orders"):
        assert k in d, f"缺字段 {k}"
    assert d["entitlements"]["gpu_hours"] >= 0


def test_admin_overview(client, admin):
    from app import membership
    membership.recharge(admin["user"]["id"], 100, admin["user"]["id"], paid=1)
    d = client.get("/api/billing/admin/overview", headers=_h(admin)).json()
    assert d["ok"]
    assert d["revenue"]["paid_amount"] > 0, "前面有已支付订单"
    assert "checkins_today" in d
