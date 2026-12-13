"""会员卡与积分：开卡 / 续费 / 用完转积分 / 过期作废 / 自带 Key 不扣。

这些规则对应用户能看到的钱：任何一条放松，都会出现
"卡到期了额度还能用"或"预排的 12 期一天就到账"。
"""

from __future__ import annotations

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


def test_open_month_card_only_current_period_counts():
    uid = _user()
    base = _points(uid)
    r = membership.open_card(uid, "month", admin_id=1)
    b = r["balance"]
    assert b["member"] == 50000
    assert b["points"] == base, "会员额度不进积分池"
    assert _acc.get_user(uid)["plan"] == "member"
    assert rewards.entitlements(uid)["gpu_hours"] == 10


def test_year_card_schedules_periods_not_all_at_once():
    uid = _user()
    membership.open_card(uid, "year", admin_id=1)
    b = membership.balance(uid)
    # 本期 5 万 + 赠送 10 万；后面 11 期只是预排，不可用
    assert b["member"] == 150000
    assert b["member_upcoming"] == 50000 * 11
    assert _acc.get_user(uid)["plan"] == "member_y"
    assert rewards.entitlements(uid)["gpu_hours"] == 10 + 30
    assert abs(membership.card_until(uid) - time.time() - 365 * DAY) < 60, "年卡 365 天"


def test_renew_extends_from_current_expiry():
    uid = _user()
    first = membership.open_card(uid, "month", admin_id=1)
    second = membership.open_card(uid, "month", admin_id=1)
    assert abs(second["starts_at"] - first["until"]) < 1, "续费从到期日往后接"
    assert membership.balance(uid)["member"] == 50000, "续费的期次还没开始"


def test_charge_member_first_then_points():
    uid = _user()
    membership.recharge(uid, 1000, admin_id=1, paid=10)
    pts = _points(uid)
    membership.open_card(uid, "month", admin_id=1)
    r = membership.charge(uid, 49800, "t1")
    assert r == {"member": 49800, "points": 0, "short": 0}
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


def test_card_invite_offer_only_for_card_codes():
    inv = membership.create_card_invite(1, "quarter")
    offer = membership.invite_offer(inv["code"])
    assert offer and offer["card"] == "quarter"
    assert {c["code"] for c in offer["cards"]} == {"month", "quarter", "year"}
    plain = rewards.create_invite(1)
    assert membership.invite_offer(plain["code"]) is None, "普通邀请码不显示价格"
    assert membership.invite_offer("NOPE") is None


def test_future_grant_not_consumable():
    uid = _user()
    rewards.add_grant(uid, "gpu", 5, days=30, starts_at=time.time() + 10 * DAY)
    assert rewards.entitlements(uid)["gpu_hours"] == 0
    assert rewards.consume(uid, "gpu", 1) == 0
