"""会员卡 API 的权限口径：写操作只给管理员，价格只在卡种邀请码下可见。"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import pytest

_TMP = Path(tempfile.mkdtemp(prefix="kunai_member_api_"))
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


@pytest.fixture(scope="module")
def client():
    from _isolation import isolate

    isolate(_TMP)
    _acc.init_db()
    return TestClient(create_app())


def _reg(client, phone):
    r = provision(client, json={"phone": phone, "password": "kunai123"})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["token"]}, int(r.json()["user"]["id"])


@pytest.fixture(scope="module")
def admin(client):
    h, uid = _reg(client, "13900002000")
    _acc.set_role(uid, "admin")
    return h


@pytest.fixture(scope="module")
def user(client, admin):
    return _reg(client, "13900002001")


def test_user_cannot_open_card_or_recharge(client, user):
    h, uid = user
    for path, body in ((f"/api/membership/users/{uid}/card", {"card": "month"}),
                       (f"/api/membership/users/{uid}/recharge", {"points": 1000}),
                       (f"/api/membership/users/{uid}/adjust", {"delta": 1000, "reason": "x"}),
                       ("/api/membership/invites", {"card": "year"})):
        assert client.post(path, json=body, headers=h).status_code == 403, path


def test_user_cannot_self_order(client, user):
    h, _ = user
    r = client.post("/api/billing/orders", json={"plan": "pro", "cycle": "month"}, headers=h)
    assert r.status_code == 403


def test_admin_open_card_and_recharge(client, admin, user):
    _, uid = user
    r = client.post(f"/api/membership/users/{uid}/card", json={"card": "quarter", "note": "微信收款"},
                    headers=admin)
    assert r.status_code == 200, r.text
    assert r.json()["result"]["balance"]["member"] == 50000 + 15000
    before = _acc.get_user(uid)["compute"]
    r = client.post(f"/api/membership/users/{uid}/recharge", json={"points": 2000, "paid": 20},
                    headers=admin)
    assert r.status_code == 200
    assert _acc.get_user(uid)["compute"] == before + 2000


def test_offer_visible_only_with_card_invite(client, admin):
    assert client.get("/api/membership/offer").json()["offer"] is None
    assert client.get("/api/membership/offer?invite=NOPE").json()["offer"] is None
    inv = client.post("/api/membership/invites", json={"card": "year"}, headers=admin).json()["invite"]
    assert inv["link"].endswith("?invite=" + inv["code"])
    offer = client.get("/api/membership/offer?invite=" + inv["code"]).json()["offer"]
    assert offer["card"] == "year" and len(offer["cards"]) == 3
    assert client.get("/api/membership/cards").status_code in (401, 403), "卡价表不对匿名开放"


def test_me_shows_balance(client, user):
    h, _ = user
    d = client.get("/api/membership/me", headers=h).json()
    assert d["logged_in"] and d["balance"]["total"] > 0 and d["own_key"] is False
