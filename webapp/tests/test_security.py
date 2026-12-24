"""安全层测试：鉴权中间件、用户隔离、审计、以及「未鉴权写接口数必须为 0」。

最后这一条是全局约束，不是某个功能点：它扫全部路由，任何一个新增的写接口
忘了鉴权，CI 就红。这条测试的价值在于它**会失效**——失效就是发现漏洞。
"""

from __future__ import annotations

import json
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
from _isolation import provision
from fastapi.testclient import TestClient  # noqa: E402

from app import accounts, security  # noqa: E402
from app.main import create_app  # noqa: E402

_TMP = Path(tempfile.mkdtemp(prefix="kunai_sec_test_"))
accounts.ACCOUNTS_DIR = _TMP / "accounts"
accounts.DB_PATH = _TMP / "accounts" / "account.db"
accounts._PHONE_SALT = None


def _app(mode: str) -> TestClient:
    """每个用例一个干净 client。

    不能复用：``TestClient`` 会持有 cookie jar，上一个用例登录过，
    下一个用例请求会自动带上会话，"匿名测试"就永远测不到匿名。
    """
    os.environ["KUNAI_SECURITY"] = mode
    os.environ.pop("KUNAI_REQUIRE_LOGIN", None)
    accounts.init_db()
    return TestClient(create_app())


def _reg(c: TestClient, ident: str, nick: str) -> dict:
    r = provision(c, json={"email": ident, "password": "kunai123", "nickname": nick})
    assert r.status_code == 200, r.text
    return {"token": r.json()["token"], "user": r.json()["user"]}


def _h(u: dict) -> dict:
    return {"Authorization": "Bearer " + u["token"]}


# ---------------------------------------------------------------------------
# 核心约束：未鉴权写接口数必须为 0
# ---------------------------------------------------------------------------
def test_no_unauthenticated_write_endpoints():
    """**全部**写接口必须挂鉴权依赖，或明确列入公开白名单。

    这条测试跑起来会把当前缺口全列出来。修法只有两种：
      1. 该接口确实要登录 → 加 `Depends(current_user)` 或 `Depends(admin_guard)`；
      2. 该接口确实该匿名 → 加进 `security.PUBLIC`（或 `LOCAL_ONLY`）并写理由。
    不允许"先留着以后再说"——那正是这个数字从 0 涨到 153 的过程。
    """
    from app.api import _auth_scan

    s = _auth_scan.summary()
    if s["unauth"]:
        lines = ["未鉴权写接口 %d 个（必须为 0）：" % s["unauth"]]
        for r in s["unauth_list"][:25]:
            lines.append(f"  {r['file']:22s} {r['method']:6s} {r['path']:52s} {r['fn']}")
        if s["unauth"] > 25:
            lines.append(f"  …共 {s['unauth']} 个，只列前 25")
        pytest.fail("\n".join(lines))


def test_public_allowlist_has_reasons():
    """白名单里每一条都必须写清理由。

    没有理由的白名单就是"当年有人为了让它跑通随手加的"，
    半年后没人敢删，也没人知道它是不是安全洞。
    """
    for path, why in security.PUBLIC.items():
        assert why and len(why) >= 6, f"{path} 的白名单理由太短：{why!r}"
    for path, why in security.LOCAL_ONLY.items():
        assert why and len(why) >= 6, f"{path} 的本地白名单理由太短：{why!r}"


def test_public_and_local_only_do_not_overlap():
    """同一路径不能同时出现在两个清单里——否则 strict 模式的行为会取决于查找顺序。"""
    dup = set(security.PUBLIC) & set(security.LOCAL_ONLY)
    assert not dup, f"重复登记：{dup}"


def test_desktop_download_is_public_in_strict_mode():
    """门户匿名可点桌面端下载：安装包下载子路径在 strict 模式下也必须放行。"""
    for path, why in security.PUBLIC_PREFIXES.items():
        assert why and len(why) >= 6, f"{path} 的白名单理由太短：{why!r}"
        assert security._is_public(path + "win-x64", "strict")
    assert not security._is_public("/api/desktop/downloads", "strict")


# ---------------------------------------------------------------------------
# 三档模式
# ---------------------------------------------------------------------------
def test_normal_mode_blocks_anonymous_write():
    """normal 模式：匿名写必须 401。"""
    c = _app("normal")
    r = c.post("/api/rewards/grants", json={"user_id": 1, "kind": "compute", "amount": 1})
    assert r.status_code == 401
    assert r.json()["detail"]["code"] == "login_required"


def test_normal_mode_allows_anonymous_read():
    """normal 模式：本地单机要能直接浏览数据，读接口匿名可访问。"""
    c = _app("normal")
    assert c.get("/api/tools/local/cases").status_code == 200


def test_strict_mode_blocks_anonymous_read():
    """strict 模式：连读都要登录——云端不能让人匿名翻数据。"""
    c = _app("strict")
    assert c.get("/api/tools/local/cases").status_code == 401


def test_strict_mode_blocks_local_only_paths():
    """`LOCAL_ONLY` 在 strict 下失效：匿名建任务必须被拦。

    这是从本地版切到云端时最容易漏的一条——本地测试全绿，
    上云后任何人都能匿名跑任务烧算力。
    """
    c = _app("strict")
    r = c.post("/api/agent/tasks", json={"prompt": "test"})
    assert r.status_code == 401


def test_off_mode_restores_previous_behaviour():
    """off 是紧急回退开关：必须真的回到改造前，否则出事时救不回来。"""
    c = _app("off")
    # 随便一个写接口，匿名时不该再被中间件拦（可能因业务逻辑报 4xx，但不是 401）
    r = c.post("/api/rewards/grants", json={"user_id": 1, "kind": "compute", "amount": 1})
    assert r.status_code != 401, "off 模式下不应再返回 401"


def test_public_paths_work_in_strict_mode():
    """白名单在 strict 下照样能匿名访问——不然登录页都打不开。"""
    c = _app("strict")
    for path in ("/api/health", "/api/account/me", "/api/billing/plans"):
        assert c.get(path).status_code == 200, f"{path} 应可匿名访问"


def test_authenticated_request_passes_in_strict():
    c = _app("strict")
    u = _reg(c, "s1@x.cn", "S1")
    accounts.set_role(u["user"]["id"], "admin")
    assert c.get("/api/tools/local/cases", headers=_h(u)).status_code == 200


# ---------------------------------------------------------------------------
# 审计
# ---------------------------------------------------------------------------
def test_denied_request_is_audited():
    """被拒的请求要留痕：有人反复试探时能查出来。"""
    c = _app("strict")
    log = security.AUDIT
    before = 0
    if log.exists():
        before = len(log.read_text(encoding="utf-8").splitlines())
    c.get("/api/tools/local/cases")
    assert log.exists(), "审计文件没生成"
    lines = log.read_text(encoding="utf-8").splitlines()
    assert len(lines) > before
    rec = json.loads(lines[-1])
    assert rec["result"] == "denied"
    assert rec["path"] == "/api/tools/local/cases"
    assert rec["why"] == "no_session"


def test_successful_request_not_audited():
    """成功的请求不记，否则日志一天几十万行，真出事时翻不出来。"""
    c = _app("strict")
    u = _reg(c, "s2@x.cn", "S2")
    log = security.AUDIT
    n0 = len(log.read_text(encoding="utf-8").splitlines()) if log.exists() else 0
    c.get("/api/health", headers=_h(u))
    n1 = len(log.read_text(encoding="utf-8").splitlines()) if log.exists() else 0
    assert n1 == n0


# ---------------------------------------------------------------------------
# 数据隔离（用户能看到什么）
# ---------------------------------------------------------------------------
def test_export_cannot_reach_other_users_data():
    """导出接口只按资源取数，不接受"别的用户 ID"这类参数。

    这条测的是接口形状：如果哪天有人给 `/api/export` 加了 `user_id` 参数，
    这里就会失败——因为那意味着一个人可以导走另一个人的东西。
    """
    from app.api import export as export_api

    fields = set(export_api.ExportReq.model_fields)
    assert "user_id" not in fields, "导出请求里出现了 user_id，可能被用来跨用户取数"
    assert fields == {"resources", "format", "ids", "query"}


def test_task_list_is_scoped_to_owner():
    """任务列表必须按当前用户过滤；管理员能看全部，但那是显式分支。"""
    c = _app("normal")
    a = _reg(c, "iso_a@x.cn", "A")
    b = _reg(c, "iso_b@x.cn", "B")
    # 两个普通用户各自建任务
    for u, p in ((a, "任务A"), (b, "任务B")):
        c.post("/api/agent/tasks", json={"prompt": p}, headers=_h(u))
    la = c.get("/api/agent/tasks", headers=_h(a)).json()["tasks"]
    prompts = [t.get("prompt") or t.get("title") or "" for t in la]
    assert not any("任务B" in x for x in prompts), "A 看到了 B 的任务"
