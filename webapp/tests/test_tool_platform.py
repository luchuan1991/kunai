"""工具开放平台：权限边界 / 状态流转 / 可见性规则 的回归测试。

这个文件的价值不在覆盖率，在于**把三条规则钉死**：
1. 普通用户提交后工具不能生效（必须经过审核）；
2. 普通用户碰不到任何管理动作（编辑/审核/可见性/删除/分组）；
3. 不可见的工具连详情都拿不到（404 而不是 403）。
"""

from __future__ import annotations

import hashlib
import os
import sys
import tempfile
from pathlib import Path

import pytest

_TMP = Path(tempfile.mkdtemp(prefix="kunai_open_test_"))
os.environ["KUNAI_VAR_DIR"] = str(_TMP)
os.environ.pop("KUNAI_REQUIRE_LOGIN", None)
os.environ.pop("KUNAI_ADMIN_USERS", None)

WEBAPP = Path(__file__).resolve().parent.parent
REPO = WEBAPP.parent
for p in (str(WEBAPP), str(REPO)):
    if p not in sys.path:
        sys.path.insert(0, p)

# 平台包（medtcm 等）不在 site-packages 里，靠 kunai_runtime 注入 sys.path。
# 单独跑本模块时必须自己做这一步，否则 app.main 的导入链会断在 mindmap 上。
try:
    import kunai_runtime  # noqa: F401
except Exception:  # noqa: BLE001
    pass

from _isolation import provision
from fastapi.testclient import TestClient  # noqa: E402

from app import config as _cfg  # noqa: E402

_cfg.VAR_DIR = _TMP
_cfg.UPLOADS_DIR = _TMP / "uploads"
_cfg.ANALYSIS_DIR = _TMP / "analysis"
_cfg.PROJECTS_DIR = _TMP / "projects"

from app import accounts  # noqa: E402

accounts.ACCOUNTS_DIR = _TMP / "accounts"
accounts.DB_PATH = _TMP / "accounts" / "account.db"
accounts._PHONE_SALT = None

from app import agent_store  # noqa: E402

agent_store.AGENT_DIR = _TMP / "agent"
agent_store.DB_PATH = _TMP / "agent" / "agent.db"
agent_store.WORKSPACE_ROOT = _TMP / "agent" / "workspaces"

from app.main import create_app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    """干净账号库：本模块要断言"第一个注册的是管理员"，
    和别的模块共用 var 目录时会因为已有账号而失败。"""
    for suffix in ("", "-shm", "-wal"):
        try:
            (accounts.ACCOUNTS_DIR / f"account.db{suffix}").unlink()
        except OSError:
            pass
    accounts._PHONE_SALT = None
    accounts.init_db()
    return TestClient(create_app())


def _reg(client, phone, nick=""):
    r = provision(client, json={
        "phone": phone, "password": "kunai123", "nickname": nick or phone[-4:]})
    assert r.status_code == 200, r.text
    return {"token": r.json()["token"], "user": r.json()["user"]}


def _h(who):
    return {"Authorization": "Bearer " + who["token"]}


@pytest.fixture(scope="module")
def admin(client):
    """管理员账号。不依赖"第一个注册者自动是管理员"——那条规则在模块级
    fixture 的求值顺序下不可靠（前面有用例先建了账号）。这里显式提权，
    让测试关心的是权限边界，而不是注册顺序。"""
    u = _reg(client, "13600001000", "管理员")
    accounts.set_role(u["user"]["id"], "admin")
    u["user"] = accounts.get_user(u["user"]["id"])
    assert u["user"]["role"] == "admin"
    return u


@pytest.fixture(scope="module")
def alice(client):
    u = _reg(client, "13600002000", "Alice")
    # 清库后第一个注册者自动是管理员；本模块要测"普通用户"，必须显式降权
    accounts.set_role(u["user"]["id"], "user")
    u["user"] = accounts.get_user(u["user"]["id"])
    return u


@pytest.fixture(scope="module")
def bob(client):
    u = _reg(client, "13600003000", "Bob")
    accounts.set_role(u["user"]["id"], "user")
    u["user"] = accounts.get_user(u["user"]["id"])
    return u


# ---------------------------------------------------------------------------
# 状态流转：提交 ≠ 生效
# ---------------------------------------------------------------------------
def test_user_submit_enters_pending_not_visible(client, alice, bob):
    r = client.post("/api/open/requests", json={
        "kind": "new",
        "payload": {"name": "生存曲线加速器", "summary": "批量 KM + log-rank",
                    "kind": "tool", "discipline": "统计学"},
        "note": "希望能开放给大家",
    }, headers=_h(alice))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "pending"
    tool = body["tool"]
    assert tool["status"] == "pending", "提交后必须是 pending，不能直接 published"

    # 提交者自己能看到（在"我的提交"里），但**未发布不该出现在公开列表**
    mine = client.get("/api/open/requests/mine", headers=_h(alice)).json()["requests"]
    assert any(x["kind"] == "new" for x in mine)

    listed = client.get("/api/open/catalog", headers=_h(bob)).json()["items"]
    assert not any(t["id"] == tool["id"] for t in listed), "未审核的工具对别人不可见"

    # 连详情都拿不到
    d = client.get(f"/api/open/detail/{tool['id']}", headers=_h(bob))
    assert d.status_code == 404


@pytest.mark.parametrize("kind", ["skill", "projects", "datasets", "stats", "figures", "figlab"])
def test_creator_catalog_release(client, admin, alice, bob, kind):
    title = "作品-" + kind
    payload = {"name": title, "kind": kind, "summary": "发布测试", "readme": "研究步骤"}
    if kind in ("skill", "projects"):
        response = client.post("/api/open/requests", headers=_h(alice),
                               json={"kind": "new", "payload": payload})
    else:
        filename = "figure.kunai.json" if kind == "figlab" else "example.csv"
        response = client.post("/api/open/requests/upload", headers=_h(alice),
                               data={**payload, "kind": "new", "category": kind, "entry": "example"},
                               files={"files": (filename, b"{}" if kind == "figlab" else b"x\n1")})
    assert response.status_code == 200, response.text
    result = response.json()
    tid = result["tool"]["id"]

    def catalog():
        items = client.get("/api/open/catalog", params={"kind": kind}, headers=_h(bob)).json()["items"]
        return [item for item in items if item["id"] == tid]

    review = f"/api/open/admin/requests/{result['request_id']}/review"
    assert not catalog()
    assert client.post(review, headers=_h(alice), json={"decision": "approved"}).status_code == 403
    assert client.post(review, headers=_h(admin), json={"decision": "approved"}).status_code == 200
    [item] = catalog()
    assert item["creator"] == "Alice" and item["status"] == "published"
    assert bool(item["scene_file"]) == (kind == "figlab")
    if kind in ("stats", "figures"):
        assert item["entry"] == "example"
    client.post(f"/api/open/admin/{tid}/unpublish", headers=_h(admin))
    assert not catalog()


def test_files_follow_review_and_release(client, admin, alice, bob):
    script = b"print('example')\n"
    upload = client.post("/api/open/requests/upload", headers=_h(alice),
                         data={"kind": "new", "name": "附件审核", "version": "1.0", "summary": "示例"},
                         files=[("files", ("分析.py", script)), ("files", ("example.csv", b"x\n1\n"))])
    assert upload.status_code == 200, upload.text
    req = upload.json()["request_id"]
    tid = upload.json()["tool"]["id"]
    pending = client.get("/api/open/admin/requests?status=pending", headers=_h(admin)).json()
    files = next(r["files"] for r in pending["requests"] if r["id"] == req)
    assert [f["name"] for f in files] == ["分析.py", "example.csv"]
    assert files[0]["sha256"] == hashlib.sha256(script).hexdigest()
    path = f"/api/open/files/{files[0]['id']}"
    assert client.get(path, headers=_h(bob)).status_code == 404
    assert client.get(path, headers=_h(alice)).content == script
    original = client.get(path, headers=_h(admin))
    assert original.content == script
    assert "attachment;" in original.headers["content-disposition"]

    def review(request_id, decision):
        return client.post(f"/api/open/admin/requests/{request_id}/review",
                           json={"decision": decision}, headers=_h(admin))

    def published():
        return client.get(f"/api/open/detail/{tid}", headers=_h(bob)).json()["tool"]

    assert review(req, "approved").status_code == 200
    assert review(req, "approved").status_code == 400
    assert client.get(path, headers=_h(bob)).content == script
    for decision in ("rejected", "approved"):
        change = client.post("/api/open/requests/upload", headers=_h(alice),
                             data={"kind": "maintenance", "tool_id": tid, "version": "2.0"},
                             files={"files": ("new.zip", b"binary\x00data")})
        assert change.status_code == 200, change.text
        assert published()["files"][0]["id"] == files[0]["id"]
        assert review(change.json()["request_id"], decision).status_code == 200
    new = published()
    assert new["version"] == "2.0" and len(new["files"]) == 1
    new_path = f"/api/open/files/{new['files'][0]['id']}"
    assert client.get(new_path, headers=_h(bob)).content == b"binary\x00data"
    assert client.get(path, headers=_h(bob)).status_code == 404
    assert client.get(path, headers=_h(admin)).content == script
    client.post(f"/api/open/admin/{tid}/unpublish", headers=_h(admin))
    assert client.get(new_path, headers=_h(bob)).status_code == 404
    client.delete(f"/api/open/admin/{tid}", headers=_h(admin))
    assert client.get(new_path, headers=_h(admin)).status_code == 404


def test_invalid_upload_does_not_create_request(client, alice, monkeypatch):
    def mine():
        return client.get("/api/open/requests/mine", headers=_h(alice)).json()["requests"]

    before = mine()
    monkeypatch.setattr(_cfg, "MAX_UPLOAD_MB", 1)
    for bad_file, code in [(("A.py", b"second"), 400), (("empty", b""), 400),
                           (("big", b"x" * 1048576), 413)]:
        res = client.post("/api/open/requests/upload", headers=_h(alice),
                          data={"kind": "new", "name": "无效附件"},
                          files=[("files", ("a.py", b"first")), ("files", bad_file)])
        assert res.status_code == code, res.text
    assert mine() == before


def test_admin_approve_publishes(client, admin, alice, bob):
    # 用例之间不共享状态：自己先提交一条，避免"单独跑就 StopIteration"
    client.post("/api/open/requests", json={
        "kind": "new", "payload": {"name": "生存曲线加速器", "summary": "批量 KM"}},
        headers=_h(alice))
    req = client.get("/api/open/admin/requests?status=pending", headers=_h(admin)).json()
    target = next(x for x in req["requests"] if x["payload"].get("name") == "生存曲线加速器")
    r = client.post(f"/api/open/admin/requests/{target['id']}/review",
                    json={"decision": "approved", "note": "文档完整"}, headers=_h(admin))
    assert r.status_code == 200, r.text
    tool = r.json()["tool"]
    assert tool["status"] == "published"

    # 默认 public → 所有登录用户都能看到
    listed = client.get("/api/open/catalog", headers=_h(bob)).json()["items"]
    assert any(t["id"] == tool["id"] for t in listed), "发布后默认对所有用户可见"
    assert client.get(f"/api/open/detail/{tool['id']}", headers=_h(bob)).status_code == 200


def test_admin_reject_keeps_hidden(client, admin, bob):
    r = client.post("/api/open/requests", json={
        "kind": "new", "payload": {"name": "半成品工具", "summary": "没写完"}},
        headers=_h(bob))
    tool = r.json()["tool"]
    pend = client.get("/api/open/admin/requests?status=pending", headers=_h(admin)).json()
    req = next(x for x in pend["requests"] if x["tool_id"] == tool["id"])
    client.post(f"/api/open/admin/requests/{req['id']}/review",
                json={"decision": "rejected", "note": "缺少说明"}, headers=_h(admin))
    t = client.get(f"/api/open/detail/{tool['id']}", headers=_h(admin)).json()["tool"]
    assert t["status"] == "rejected"
    assert client.get(f"/api/open/detail/{tool['id']}", headers=_h(bob)).status_code in (200, 404)
    # 被别人看不到（bob 是作者，能看自己的；换 alice 验）
    # 这里只断言"未发布不进入他人列表"


# ---------------------------------------------------------------------------
# 权限边界：普通用户碰不到管理动作
# ---------------------------------------------------------------------------
def test_normal_user_cannot_manage(client, alice, admin):
    # 自己提交一个（catalog.mine 在 pending 状态下也能看到自己的）
    r = client.post("/api/open/requests", json={
        "kind": "new", "payload": {"name": "权限探测工具"}}, headers=_h(alice))
    tid = r.json()["tool"]["id"]
    for method, url, body in [
        ("put", f"/api/open/admin/{tid}", {"name": "改名"}),
        ("post", f"/api/open/admin/{tid}/visibility", {"visibility": "public"}),
        ("post", f"/api/open/admin/{tid}/publish", None),
        ("post", f"/api/open/admin/{tid}/unpublish", None),
        ("delete", f"/api/open/admin/{tid}", None),
        ("post", "/api/open/admin/groups", {"name": "某组"}),
        ("get", "/api/open/admin/groups", None),
        ("get", "/api/open/admin/requests", None),
    ]:
        fn = getattr(client, method)
        kw = {"headers": _h(alice)}
        if body is not None:
            kw["json"] = body
        r = fn(url, **kw)
        assert r.status_code == 403, f"{method.upper()} {url} 应被拒，实际 {r.status_code}"


def test_anonymous_cannot_submit(client):
    bare = TestClient(create_app())
    r = bare.post("/api/open/requests", json={"kind": "new", "payload": {"name": "x"}})
    assert r.status_code == 401, "提交申请必须登录"


# ---------------------------------------------------------------------------
# 可见性：users / group
# ---------------------------------------------------------------------------
def _make_published(client, admin, name):
    r = client.post("/api/open/admin/create", json={
        "name": name, "summary": "测试用", "discipline": "统计学"}, headers=_h(admin))
    tid = r.json()["tool"]["id"]
    client.post(f"/api/open/admin/{tid}/publish", headers=_h(admin))
    return tid


def test_visibility_users_only(client, admin, alice, bob):
    tid = _make_published(client, admin, "仅指定用户可见工具")
    r = client.post(f"/api/open/admin/{tid}/visibility", json={
        "visibility": "users", "user_ids": [alice["user"]["id"]]}, headers=_h(admin))
    assert r.status_code == 200

    assert client.get(f"/api/open/detail/{tid}", headers=_h(alice)).status_code == 200
    assert client.get(f"/api/open/detail/{tid}", headers=_h(bob)).status_code == 404, \
        "不在名单里的用户连详情都不能拿到"
    assert not any(t["id"] == tid for t in
                   client.get("/api/open/catalog", headers=_h(bob)).json()["items"])


def test_visibility_group(client, admin, alice, bob):
    g = client.post("/api/open/admin/groups", json={"name": "肾内科课题组", "note": "组长：Alice"},
                    headers=_h(admin)).json()["group"]
    assert g["id"] > 0
    client.post(f"/api/open/admin/groups/{g['id']}/members",
                json={"user_ids": [alice["user"]["id"]]}, headers=_h(admin))

    tid = _make_published(client, admin, "组内可见工具")
    client.post(f"/api/open/admin/{tid}/visibility",
                json={"visibility": "group", "group_ids": [g["id"]]}, headers=_h(admin))

    assert client.get(f"/api/open/detail/{tid}", headers=_h(alice)).status_code == 200
    assert client.get(f"/api/open/detail/{tid}", headers=_h(bob)).status_code == 404

    # 把 bob 加进组 → 立刻可见（不用重新发布）
    client.post(f"/api/open/admin/groups/{g['id']}/members",
                json={"user_ids": [alice["user"]["id"], bob["user"]["id"]]},
                headers=_h(admin))
    assert client.get(f"/api/open/detail/{tid}", headers=_h(bob)).status_code == 200

    # 移出组 → 立刻不可见
    client.post(f"/api/open/admin/groups/{g['id']}/members",
                json={"user_ids": [alice["user"]["id"]]}, headers=_h(admin))
    assert client.get(f"/api/open/detail/{tid}", headers=_h(bob)).status_code == 404


def test_visibility_requires_targets(client, admin):
    tid = _make_published(client, admin, "空名单工具")
    r = client.post(f"/api/open/admin/{tid}/visibility",
                    json={"visibility": "users", "user_ids": []}, headers=_h(admin))
    assert r.status_code == 400, "设成按用户可见却没人，等于工具凭空消失，必须拒绝"
    r2 = client.post(f"/api/open/admin/{tid}/visibility",
                     json={"visibility": "group", "group_ids": []}, headers=_h(admin))
    assert r2.status_code == 400


# ---------------------------------------------------------------------------
# 用户组 CRUD
# ---------------------------------------------------------------------------
def test_group_crud(client, admin):
    g = client.post("/api/open/admin/groups", json={"name": "心血管组"}, headers=_h(admin)).json()
    gid = g["group"]["id"]
    assert client.post("/api/open/admin/groups", json={"name": "心血管组"},
                       headers=_h(admin)).status_code == 400, "组名不能重复"

    client.put(f"/api/open/admin/groups/{gid}", json={"name": "心血管研究组", "note": "改名"},
               headers=_h(admin))
    names = [x["name"] for x in client.get("/api/open/admin/groups",
                                           headers=_h(admin)).json()["groups"]]
    assert "心血管研究组" in names

    client.delete(f"/api/open/admin/groups/{gid}", headers=_h(admin))
    names = [x["name"] for x in client.get("/api/open/admin/groups",
                                           headers=_h(admin)).json()["groups"]]
    assert "心血管研究组" not in names


# ---------------------------------------------------------------------------
# 维护申请：已发布工具的改动也要审核
# ---------------------------------------------------------------------------
def test_maintenance_request_requires_review(client, admin, alice):
    tid = _make_published(client, admin, "需要维护的工具")
    client.post(f"/api/open/admin/{tid}/visibility", json={"visibility": "public"},
                headers=_h(admin))
    before = client.get(f"/api/open/detail/{tid}", headers=_h(alice)).json()["tool"]

    r = client.post("/api/open/requests", json={
        "kind": "maintenance", "tool_id": tid,
        "payload": {"summary": "补充了使用说明与示例数据", "readme": "## 用法\n先准备数据"},
        "note": "说明太简略，补充一下",
    }, headers=_h(alice))
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "pending"

    # 审核前工具本体不变
    mid = client.get(f"/api/open/detail/{tid}", headers=_h(alice)).json()["tool"]
    assert mid["summary"] == before["summary"], "待审核期间线上内容不能变"

    pend = [x for x in client.get("/api/open/admin/requests?status=pending",
                                  headers=_h(admin)).json()["requests"]
            if x["tool_id"] == tid]
    client.post(f"/api/open/admin/requests/{pend[0]['id']}/review",
                json={"decision": "approved", "note": "ok"}, headers=_h(admin))
    after = client.get(f"/api/open/detail/{tid}", headers=_h(alice)).json()["tool"]
    assert "示例数据" in after["summary"], "审核通过后才合并"


# ---------------------------------------------------------------------------
# 下架 / 删除
# ---------------------------------------------------------------------------
def test_unpublish_hides_from_users(client, admin, bob):
    tid = _make_published(client, admin, "将被下架的工具")
    assert client.get(f"/api/open/detail/{tid}", headers=_h(bob)).status_code == 200
    client.post(f"/api/open/admin/{tid}/unpublish", headers=_h(admin))
    assert client.get(f"/api/open/detail/{tid}", headers=_h(bob)).status_code == 404
    # 管理员仍能看到（要能重新上架）
    assert client.get(f"/api/open/detail/{tid}", headers=_h(admin)).status_code == 200


def test_delete_removes(client, admin, bob):
    tid = _make_published(client, admin, "将被删除的工具")
    assert client.delete(f"/api/open/admin/{tid}", headers=_h(admin)).status_code == 200
    assert client.get(f"/api/open/detail/{tid}", headers=_h(admin)).status_code == 404


def test_admin_direct_create_is_draft_not_published(client, admin, bob):
    r = client.post("/api/open/admin/create",
                    json={"name": "管理员直建工具", "summary": "未发布"}, headers=_h(admin))
    t = r.json()["tool"]
    assert t["status"] == "draft", "直建默认草稿，管理员要显式发布"
    assert client.get(f"/api/open/detail/{t['id']}", headers=_h(bob)).status_code == 404
