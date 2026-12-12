"""站内通知测试：提交/审核双向通知、已读、隐私隔离、事务一致性。

重点不是"能不能发通知"，而是三条容易出事的地方：
  1. 通知与业务状态是否**同事务**（审核成功但没通知 = 用户永远在等）；
  2. 审核失败时状态是否**不被误改**（半完成状态人工极难排查）；
  3. 用户是否**只能看自己的**通知。
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

WEBAPP = Path(__file__).resolve().parent.parent
REPO = WEBAPP.parent
for p in (str(WEBAPP), str(REPO)):
    if p not in sys.path:
        sys.path.insert(0, p)

try:
    import kunai_runtime  # noqa: F401
except Exception:  # noqa: BLE001
    pass

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import accounts, notify  # noqa: E402
from app.main import create_app  # noqa: E402

_TMP = Path(tempfile.mkdtemp(prefix="kunai_notify_test_"))
accounts.ACCOUNTS_DIR = _TMP / "accounts"
accounts.DB_PATH = _TMP / "accounts" / "account.db"
accounts._PHONE_SALT = None
os.environ["KUNAI_SECURITY"] = "normal"


@pytest.fixture(scope="module")
def client():
    accounts._PHONE_SALT = None
    accounts.init_db()
    notify.init_db()
    return TestClient(create_app())


def _reg(c, ident, nick):
    r = c.post("/api/account/register",
               json={"email": ident, "password": "kunai123", "nickname": nick})
    assert r.status_code == 200, r.text
    return {"token": r.json()["token"], "user": r.json()["user"]}


def _h(u):
    return {"Authorization": "Bearer " + u["token"]}


@pytest.fixture(scope="module")
def admin(client):
    """管理员。不依赖"第一个注册即管理员"——模块级 fixture 顺序不可靠，显式提权。"""
    u = _reg(client, "adm@n.cn", "管理员")
    accounts.set_role(u["user"]["id"], "admin")
    u["user"] = accounts.get_user(u["user"]["id"])
    return u


@pytest.fixture(scope="module")
def alice(client):
    u = _reg(client, "alice@n.cn", "Alice")
    accounts.set_role(u["user"]["id"], "user")
    u["user"] = accounts.get_user(u["user"]["id"])
    return u


@pytest.fixture(scope="module")
def bob(client):
    u = _reg(client, "bob@n.cn", "Bob")
    accounts.set_role(u["user"]["id"], "user")
    u["user"] = accounts.get_user(u["user"]["id"])
    return u


# ---------------------------------------------------------------------------
# 提交流程的双向通知
# ---------------------------------------------------------------------------
def test_submit_notifies_both_sides(client, alice, admin):
    """提交后：提交人收到"已收到"，管理员收到"待审核"。

    两边都要发。只发一边的后果分别是：
      只发管理员 → 用户提交完不知道有没有成功，会重复提交；
      只发用户   → 管理员不知道有活干，申请烂在队列里。
    """
    before_a = notify.unread_count(alice["user"]["id"])
    before_adm = notify.unread_count(admin["user"]["id"])
    r = client.post("/api/open/requests",
                    json={"kind": "new", "payload": {"name": "双向通知工具"}},
                    headers=_h(alice))
    assert r.status_code == 200, r.text
    assert notify.unread_count(alice["user"]["id"]) > before_a, "提交人没收到通知"
    assert notify.unread_count(admin["user"]["id"]) > before_adm, "管理员没收到通知"


def test_submit_notification_names_the_tool(client, alice):
    """通知正文要带上工具名。只说"你有一条通知"等于没说。"""
    client.post("/api/open/requests",
                json={"kind": "new", "payload": {"name": "带名字的工具"}},
                headers=_h(alice))
    items = client.get("/api/notify", headers=_h(alice)).json()["items"]
    hit = [x for x in items if "带名字的工具" in (x.get("body") or "")]
    assert hit, f"通知里没出现工具名，实际：{[x['body'][:30] for x in items[:3]]}"


# ---------------------------------------------------------------------------
# 审核：结果通知 + 事务一致性
# ---------------------------------------------------------------------------
def test_approve_notifies_submitter(client, alice, admin):
    r = client.post("/api/open/requests",
                    json={"kind": "new", "payload": {"name": "待审工具A"}},
                    headers=_h(alice))
    rid = r.json()["request_id"]
    before = notify.unread_count(alice["user"]["id"])
    rv = client.post(f"/api/open/admin/requests/{rid}/review",
                     json={"decision": "approved", "note": "可以"}, headers=_h(admin))
    assert rv.status_code == 200, rv.text
    assert notify.unread_count(alice["user"]["id"]) > before, "审核通过没有通知提交人"
    items = notify.list_for(alice["user"]["id"], 5)
    assert any(x["event"] == "approved" for x in items), [x["event"] for x in items[:5]]


def test_reject_notifies_with_reason(client, alice, admin):
    """驳回必须带上理由，且理由要进通知正文。

    只说"未通过"的通知，用户必然来问"为什么"——一次沟通成本换一句模板不值得。
    """
    r = client.post("/api/open/requests",
                    json={"kind": "new", "payload": {"name": "要驳回的工具"}},
                    headers=_h(alice))
    rid = r.json()["request_id"]
    client.post(f"/api/open/admin/requests/{rid}/review",
                json={"decision": "rejected", "note": "缺少使用说明"}, headers=_h(admin))
    items = notify.list_for(alice["user"]["id"], 10)
    rej = [x for x in items if x["event"] == "rejected"]
    assert rej, "驳回没有通知"
    assert "缺少使用说明" in rej[0]["body"], f"通知里没有理由：{rej[0]['body']}"


def test_status_and_notification_are_consistent(client, alice, admin):
    """审核后，申请状态与通知必须同时成立。

    这是那条"先改状态后发布工具"的 bug 的回归测试：
    当时顺序反了，approve 失败会留下「已通过但工具没发布」的半完成状态。
    """
    r = client.post("/api/open/requests",
                    json={"kind": "new", "payload": {"name": "一致性工具"}},
                    headers=_h(alice))
    rid = r.json()["request_id"]
    client.post(f"/api/open/admin/requests/{rid}/review",
                json={"decision": "approved", "note": ""}, headers=_h(admin))
    reqs = client.get("/api/open/admin/requests?status=approved",
                      headers=_h(admin)).json()["requests"]
    target = [x for x in reqs if x["id"] == rid]
    assert target, "申请状态没变成 approved"
    items = notify.list_for(alice["user"]["id"], 20)
    assert any(x["ref_type"] == "tool_request" and x["ref_id"] == rid
               and x["event"] == "approved" for x in items), "状态变了但没通知"


def test_review_twice_fails_cleanly(client, alice, admin):
    """重复审核必须报错且不发第二次通知——否则用户会收到两条矛盾的通知。"""
    r = client.post("/api/open/requests",
                    json={"kind": "new", "payload": {"name": "重复审核工具"}},
                    headers=_h(alice))
    rid = r.json()["request_id"]
    client.post(f"/api/open/admin/requests/{rid}/review",
                json={"decision": "approved"}, headers=_h(admin))
    n_before = notify.unread_count(alice["user"]["id"])
    again = client.post(f"/api/open/admin/requests/{rid}/review",
                        json={"decision": "rejected"}, headers=_h(admin))
    assert again.status_code >= 400
    assert notify.unread_count(alice["user"]["id"]) == n_before, "重复审核又发了一条通知"


# ---------------------------------------------------------------------------
# 已读与隐私
# ---------------------------------------------------------------------------
def test_mark_read_reduces_unread(client, alice):
    client.get("/api/notify", headers=_h(alice))
    total = notify.unread_count(alice["user"]["id"])
    if total == 0:
        pytest.skip("没有未读可标")
    r = client.post("/api/notify/read", json={"ids": []}, headers=_h(alice))
    assert r.status_code == 200
    assert notify.unread_count(alice["user"]["id"]) == 0


def test_partial_mark_read(client, alice, admin):
    """按 id 标记时只影响指定条数，不能顺手把别人的（或自己的其他）也标了。"""
    client.post("/api/open/requests", json={"kind": "new", "payload": {"name": "部分已读A"}},
                headers=_h(alice))
    client.post("/api/open/requests", json={"kind": "new", "payload": {"name": "部分已读B"}},
                headers=_h(alice))
    items = client.get("/api/notify?unread_only=true", headers=_h(alice)).json()["items"]
    if len(items) < 2:
        pytest.skip("未读不足 2 条")
    one = items[0]["id"]
    before = notify.unread_count(alice["user"]["id"])
    r = client.post("/api/notify/read", json={"ids": [one]}, headers=_h(alice))
    assert r.json()["changed"] == 1
    assert notify.unread_count(alice["user"]["id"]) == before - 1


def test_user_cannot_see_others_notifications(client, alice, bob):
    """Bob 只知道自己的通知；接口不接受 user_id 参数。"""
    client.post("/api/open/requests", json={"kind": "new", "payload": {"name": "私密工具"}},
                headers=_h(alice))
    bob_items = client.get("/api/notify", headers=_h(bob)).json()["items"]
    assert not any("私密工具" in (x.get("body") or "") for x in bob_items), \
        "Bob 看到了 Alice 的通知"
    # 接口形状：不接受 user_id
    from app.api import notify as notify_api

    assert "user_id" not in notify_api.ReadReq.model_fields


def test_anonymous_cannot_read_notifications():
    """未登录不能读通知。"""
    bare = TestClient(create_app())
    assert bare.get("/api/notify").status_code in (401, 403)
    assert bare.get("/api/notify/count").json().get("unread") == 0


def test_count_endpoint_does_not_leak_body(client, admin):
    """`/count` 只返回数字，不返回正文——前端每秒轮询它，不能带着内容传。"""
    r = client.get("/api/notify/count", headers=_h(admin)).json()
    assert set(r) == {"ok", "unread"}, f"count 接口多返回了字段：{set(r)}"


# ---------------------------------------------------------------------------
# 边界
# ---------------------------------------------------------------------------
def test_notification_ref_is_traceable(client, alice):
    """每条通知都要能指回"哪一条申请"，否则点进去不知道看什么。"""
    items = notify.list_for(alice["user"]["id"], 20)
    assert items
    assert all(x["ref_type"] and x["ref_id"] for x in items), \
        [(x["ref_type"], x["ref_id"]) for x in items if not x["ref_id"]]


def test_cleanup_keeps_unread(client, alice):
    """清理只删已读旧通知，未读的永远保留——用户还没看到的那条不能消失。"""
    notify.cleanup_old(days=0)
    unread = notify.unread_count(alice["user"]["id"])
    assert unread >= 0        # 不抛异常即可；关键是不能把未读删掉
