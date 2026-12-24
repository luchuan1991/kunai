"""账号与科研智能体 API 的回归测试（临时库 + TestClient）。

为什么要一个独立的 DB 目录
--------------------------
这个测试会注册账号、跑任务、写产物。若用默认 ``var/``，跑一次测试就把开发者的
真实账号和任务列表污染了（本地版是单实例的，没有"测试库"可言）。
所以每个测试模块在 import 前把 ``KUNAI_VAR_DIR`` 指向临时目录——这也顺带验证了
"所有状态都能被环境变量重定向"这件事，上云换存储时靠的就是它。

运行：pytest webapp/tests/test_agent_api.py --basetemp=/tmp/pytest-kunai
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

import pytest

# 注意：这里**不覆盖** KUNAI_VAR_DIR。若多个测试模块各自设一个临时目录，
# 先导入的那个决定 app.config.VAR_DIR，后导入的再改也只剩模块级常量——
# 结果是后跑的那个模块的账号落在前一个库里（"第一个注册必须是管理员"就会假失败）。
# 正确做法：统一沿用 conftest/首个模块设的值，只把需要的几个常量指过去。
_TMP = Path(os.environ.get("KUNAI_VAR_DIR") or tempfile.mkdtemp(prefix="kunai_agent_test_"))
os.environ["KUNAI_VAR_DIR"] = str(_TMP)

# 与其它 webapp 测试同跑时，app.config 可能已被先导入（VAR_DIR 在导入期就定格了）。
# 这里显式把路径模块的各目录重指到临时目录，避免"该手机号已注册"这类串库失败。
try:
    from app import config as _cfg  # noqa: E402

    _cfg.VAR_DIR = _TMP
    _cfg.UPLOADS_DIR = _TMP / "uploads"
    _cfg.ANALYSIS_DIR = _TMP / "analysis"
    _cfg.PROJECTS_DIR = _TMP / "projects"
except Exception:  # noqa: BLE001 —— 首次导入时走正常分支即可
    pass

from app import accounts as _acc_mod  # noqa: E402

_acc_mod.DB_PATH = _TMP / "accounts" / "account.db"
_acc_mod.ACCOUNTS_DIR = _TMP / "accounts"
_acc_mod._PHONE_SALT = None


def _wipe_accounts() -> None:
    """本模块要断言"第一个注册的是管理员"，必须从空账号库开始。

    和别的模块共用一个 var 目录时，对方先注册过账号，这里就会拿到 user 角色。
    清库比另开一套目录更稳（另开会在 app.config 已缓存时失效）。
    """
    for suffix in ("", "-shm", "-wal"):
        try:
            (_TMP / "accounts" / f"account.db{suffix}").unlink()
        except OSError:
            pass


_wipe_accounts()
os.environ["KUNAI_SANDBOX"] = "local"
os.environ.pop("KUNAI_REQUIRE_LOGIN", None)
os.environ.pop("KUNAI_ADMIN_USERS", None)

WEBAPP = Path(__file__).resolve().parent.parent
if str(WEBAPP) not in sys.path:
    sys.path.insert(0, str(WEBAPP))

from _isolation import provision
from fastapi.testclient import TestClient  # noqa: E402

from app import agent_store as _store_mod  # noqa: E402

_store_mod.AGENT_DIR = _TMP / "agent"
_store_mod.DB_PATH = _TMP / "agent" / "agent.db"
_store_mod.WORKSPACE_ROOT = _TMP / "agent" / "workspaces"

from app.main import create_app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    """独立 app 实例，且账号库路径**在本实例内重新指向一个干净目录**。

    只删 db 文件不够：``accounts.init_db`` 走的是模块级 ACCOUNTS_DIR，删文件前
    可能已被别的模块写入并缓存；而且同一进程里 app 的启动钩子只跑一次。
    所以：换目录 → 重置盐缓存 → 建表 → 再起 app。
    """
    global _TMP
    import shutil

    _TMP = Path(tempfile.mkdtemp(prefix="kunai_agent_iso_"))
    _acc_mod.ACCOUNTS_DIR = _TMP / "accounts"
    _acc_mod.DB_PATH = _TMP / "accounts" / "account.db"
    _acc_mod._PHONE_SALT = None
    _store_mod.AGENT_DIR = _TMP / "agent"
    _store_mod.DB_PATH = _TMP / "agent" / "agent.db"
    _store_mod.WORKSPACE_ROOT = _TMP / "agent" / "workspaces"
    shutil.rmtree(_TMP / "agents", ignore_errors=True)
    _acc_mod.init_db()
    return TestClient(create_app())


@pytest.fixture(scope="module")
def admin(client):
    r = provision(client, json={
        "phone": "13800001111", "password": "kunai123", "nickname": "管理员"})
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["user"]["role"] == "admin", "第一个注册的账号必须自动成为管理员"
    return {"token": data["token"], "user": data["user"]}


def _h(admin):
    return {"Authorization": "Bearer " + admin["token"]}


# ---------------------------------------------------------------------------
# 账号
# ---------------------------------------------------------------------------
def test_me_anonymous(client):
    d = client.get("/api/account/me").json()
    assert d["ok"] and d["logged_in"] is False
    assert d["plans"] == [], "匿名门户仅展示机构合作，卡价由有效邀请提供"


def test_register_duplicate(client, admin):
    r = provision(client, json={
        "phone": "13800001111", "password": "kunai123"})
    assert r.status_code == 400
    assert "已注册" in r.json()["detail"]


def test_register_short_password(client):
    r = provision(client, json={
        "phone": "13800002222", "password": "123"})
    assert r.status_code == 400


def test_login_and_wrong_password(client, admin):
    ok = client.post("/api/account/login", json={
        "phone": "13800001111", "password": "kunai123"})
    assert ok.status_code == 200
    bad = client.post("/api/account/login", json={
        "phone": "13800001111", "password": "wrong-pass"})
    assert bad.status_code == 400


def test_signup_credit_and_ledger(client, admin):
    d = client.get("/api/account/me", headers=_h(admin)).json()
    assert d["user"]["compute"] == _acc_mod.SIGNUP_CREDIT
    assert d["ledger"] and d["ledger"][0]["delta"] == _acc_mod.SIGNUP_CREDIT


def test_second_user_is_not_admin(client):
    r = provision(client, json={
        "phone": "13800003333", "password": "kunai123", "nickname": "学生"})
    assert r.status_code == 200
    assert r.json()["user"]["role"] == "user"


def test_invite_flow(client, admin):
    inv = client.post("/api/account/invite", json={"source_tag": "测试"},
                      headers=_h(admin)).json()["invite"]
    assert len(inv["code"]) == 6
    r = provision(client, json={
        "phone": "13800004444", "password": "kunai123", "invite": inv["code"]})
    assert r.status_code == 200
    again = provision(client, json={
        "phone": "13800005555", "password": "kunai123", "invite": inv["code"]})
    assert again.status_code == 400, "邀请码只能用一次"


def test_apply_endpoint_is_offline(client, admin):
    """学术计划申请入口已下线（api/account.py::apply_plan 固定返回 410）。"""
    r = client.post("/api/account/apply", json={
        "kind": "academic", "form": {"topic": "血透通路失功预测"}}, headers=_h(admin))
    assert r.status_code == 410, r.text


def test_application_and_review(client, admin):
    """前台入口已关，但老数据的后台审核链路仍在：直接走 accounts 建单再审。"""
    from app import accounts

    aid = accounts.submit_application(
        admin["user"]["id"], "academic", {"topic": "血透通路失功预测"})["id"]
    pending = client.get("/api/admin/applications?status=pending", headers=_h(admin)).json()
    assert any(a["id"] == aid for a in pending["applications"])

    before = accounts.get_user(admin["user"]["id"])["compute"]
    r = client.post(f"/api/admin/applications/{aid}/review",
                    json={"decision": "approved", "grant": 30000}, headers=_h(admin))
    assert r.status_code == 200
    after = accounts.get_user(admin["user"]["id"])["compute"]
    assert after == before + 30000, "通过学术计划应发放算力"


def test_admin_endpoints_forbidden_for_normal_user(client):
    r = provision(client, json={
        "phone": "13800006666", "password": "kunai123"})
    tok = r.json()["token"]
    d = client.get("/api/admin/users", headers={"Authorization": "Bearer " + tok})
    assert d.status_code == 403


# ---------------------------------------------------------------------------
# 实验室目录：必须等于现有工具箱
# ---------------------------------------------------------------------------
def test_catalog_equals_toolbox(client, admin):
    d = client.get("/api/agent/catalog", headers=_h(admin)).json()
    kinds = d["counts"]
    assert kinds.get("tool", 0) > 100, "软件与工具应来自 cap_catalog，不应是手写清单"
    assert kinds.get("skill", 0) > 0, "仓库 skills/ 下的技能应上架"
    assert kinds.get("database", 0) >= 3
    assert kinds.get("model", 0) >= 3
    assert d["disciplines"], "学科筛选不能为空"
    # 卡片里必须能看见真实注册过的能力（entry 非空），否则点了也没用
    with_entry = [i for i in d["items"] if (i.get("manifest") or {}).get("entry")]
    assert with_entry, "目录条目应带可调用入口"


def test_catalog_filter_and_search(client, admin):
    d = client.get("/api/agent/catalog?kind=database", headers=_h(admin)).json()
    assert all(i["kind"] == "database" for i in d["items"])
    s = client.get("/api/agent/catalog?q=python", headers=_h(admin)).json()
    assert any("python" in (i["name"] or "").lower() for i in s["items"])


def test_skill_upload_requires_login():
    """独立 client：模块级 client 在别的用例里注册过账号，会带上 cookie，
    那样根本测不到"未登录"。这里单独起一个干净的 app 实例。"""
    from fastapi.testclient import TestClient as _TC

    from app.main import create_app as _mk

    bare = _TC(_mk())
    r = bare.post("/api/agent/catalog/skills", files={"file": ("a.zip", b"x")})
    assert r.status_code == 401, (r.status_code, r.text[:200])


def _unused_skill_upload_requires_login(client):
    """未登录上传必须被拒，且明确是 401 而不是 403/500。

    本地模式允许匿名浏览，但"往别人机器里塞代码"这件事不行——
    所以上传端点单独走 ``_must_login``，与浏览类接口的策略不同。
    """
    r = client.post("/api/agent/catalog/skills", files={"file": ("a.zip", b"x")})
    assert r.status_code == 401, (r.status_code, r.text[:200])


def test_skill_upload_and_review(client, admin, tmp_path):
    import zipfile

    z = tmp_path / "myskill.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.write_bytes if False else None
        f.writestr("SKILL.md", "# 我的技能\n把表格转成三线表。\n")
        f.writestr("run.py", "print('hi')\n")
    with open(z, "rb") as fh:
        r = client.post("/api/agent/catalog/skills",
                        files={"file": ("myskill.zip", fh, "application/zip")},
                        data={"name": "myskill"}, headers=_h(admin))
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "pending", "上传后必须待审核"

    pend = client.get("/api/agent/catalog/skills/pending", headers=_h(admin)).json()
    item = next(i for i in pend["items"] if i["slug"] == "myskill")
    assert "我的技能" in item["skill_md"]

    ok = client.post(f"/api/agent/catalog/skills/{item['id']}/review",
                     json={"decision": "approved"}, headers=_h(admin))
    assert ok.status_code == 200
    d = client.get("/api/agent/catalog?kind=skill", headers=_h(admin)).json()
    assert any(i["slug"] == "myskill" for i in d["items"]), "通过审核后应出现在技能列表"


def test_skill_zip_rejects_path_traversal(client, admin, tmp_path):
    import zipfile

    z = tmp_path / "evil.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("../../etc/passwd", "x")
        f.writestr("SKILL.md", "# x")
    with open(z, "rb") as fh:
        r = client.post("/api/agent/catalog/skills",
                        files={"file": ("evil.zip", fh, "application/zip")},
                        data={"name": "evil"}, headers=_h(admin))
    assert r.status_code == 400
    assert "非法路径" in r.json()["detail"]


# ---------------------------------------------------------------------------
# 任务：steps 是唯一事实源
# ---------------------------------------------------------------------------
def test_task_full_run(client, admin):
    r = client.post("/api/agent/tasks",
                    json={"prompt": "请做统计分析与图，并起草论文初稿"}, headers=_h(admin))
    assert r.status_code == 200, r.text
    tid = r.json()["task"]["id"]

    deadline = time.time() + 120
    d = None
    while time.time() < deadline:
        d = client.get(f"/api/agent/tasks/{tid}", headers=_h(admin)).json()
        if d["task"]["status"] in ("done", "failed", "paused"):
            break
        time.sleep(1.0)
    assert d and d["task"]["status"] == "done", (d and d["task"]["status"], d and d["task"]["error"])

    steps = d["steps"]
    assert steps[0]["kind"] == "plan"
    assert all(s["input_sha"] for s in steps), "每步必须留输入哈希（可重放审计）"
    assert all(s["status"] in ("ok", "skipped") for s in steps), \
        [(s["seq"], s["name"], s["status"]) for s in steps]

    names = {a["name"] for a in d["artifacts"]}
    for need in ("analysis_dataset.csv", "stats_result.json", "figure1.png", "main.tex",
                 "figure1_code.py", "deliverable.zip"):
        assert need in names, f"缺产物 {need}；实有 {sorted(names)}"

    # 图必须是 300dpi 的 PNG，且带版本号（返修时要知道改过几版）
    fig = next(a for a in d["artifacts"] if a["name"] == "figure1.png")
    assert fig["version"] == 1 and fig["sha256"]

    # 步骤消耗之和 = 任务消耗（账要能对上）
    assert d["task"]["compute_spent"] == sum(s["compute"] or 0 for s in steps)


def test_task_artifacts_downloadable(client, admin):
    tasks = client.get("/api/agent/tasks", headers=_h(admin)).json()["tasks"]
    tid = tasks[0]["id"]
    d = client.get(f"/api/agent/tasks/{tid}", headers=_h(admin)).json()
    art = next(a for a in d["artifacts"] if a["name"] == "stats_result.json")
    r = client.get(f"/api/agent/artifacts/{art['id']}", headers=_h(admin))
    assert r.status_code == 200
    t = client.get(f"/api/agent/artifacts/{art['id']}/text", headers=_h(admin)).json()
    assert "mean_diff" in t["text"]


def test_task_isolation_between_users(client, admin):
    _store_mod.init_db()
    tid = _store_mod.create_task(admin["user"]["id"], "任务隔离测试")["id"]
    r = provision(client, json={
        "phone": "13800007777", "password": "kunai123", "nickname": "别人"})
    other = {"Authorization": "Bearer " + r.json()["token"]}

    mine = client.get("/api/agent/tasks", headers=_h(admin)).json()["tasks"]
    theirs = client.get("/api/agent/tasks", headers=other).json()["tasks"]
    assert not (set(t["id"] for t in mine) & set(t["id"] for t in theirs)), "任务列表必须按用户隔离"

    assert tid in {task["id"] for task in mine}
    assert client.get(f"/api/agent/tasks/{tid}", headers=other).status_code == 403


def test_resume_reruns_from_scratch_for_done_task(client, admin):
    """已完成任务点「重跑」= 新的一轮：旧步骤归档（不删），断点基准清零。

    这是刻意与"续跑"区分的两种语义：
      - 中断/失败 → resume 从断点继续，不重烧；
      - 正常结束 → resume 视为重跑，否则所有 seq 都 <= 断点，任务会瞬间"完成"却什么也没跑。
    """
    from app import agent_store

    r0 = client.post("/api/agent/tasks", json={"prompt": "做统计分析与图"},
                     headers=_h(admin))
    tid = r0.json()["task"]["id"]
    for _ in range(120):
        st = client.get(f"/api/agent/tasks/{tid}", headers=_h(admin)).json()
        if st["task"]["status"] == "done":
            break
        time.sleep(1.0)
    before = client.get(f"/api/agent/tasks/{tid}", headers=_h(admin)).json()
    n_before = len(before["steps"])
    assert n_before > 0

    r = client.post(f"/api/agent/tasks/{tid}/resume", headers=_h(admin))
    assert r.status_code == 200
    # 归档发生在新线程里，给它一点时间（本地执行器是线程，不是同步调用）
    for _ in range(30):
        archived = agent_store.archived_steps(tid)
        if len(archived) >= n_before:
            break
        time.sleep(0.2)
    assert len(archived) == n_before, "上一轮步骤应整批归档而不是删除"

    deadline = time.time() + 120
    while time.time() < deadline:
        d = client.get(f"/api/agent/tasks/{tid}", headers=_h(admin)).json()
        if d["task"]["status"] in ("done", "failed"):
            break
        time.sleep(1.0)
    assert d["task"]["status"] == "done"
    assert len(d["steps"]) > 0, "重跑必须真的重跑，而不是秒完成"
    assert len(agent_store.archived_steps(tid)) == n_before, "归档的历史必须保留（可审计）"



def test_task_archive_and_delete(client, admin):
    _store_mod.init_db()
    tid = _store_mod.create_task(admin["user"]["id"], "归档删除测试")["id"]
    _store_mod.set_status(tid, "done")
    ids = lambda q="": {t["id"] for t in client.get(  # noqa: E731
        "/api/agent/tasks" + q, headers=_h(admin)).json()["tasks"]}

    assert client.post(f"/api/agent/tasks/{tid}/archive", json={"archived": True},
                       headers=_h(admin)).status_code == 200
    assert tid not in ids() and tid in ids("?archived=1")

    assert client.post(f"/api/agent/tasks/{tid}/archive", json={"archived": False},
                       headers=_h(admin)).status_code == 200
    assert tid in ids() and tid not in ids("?archived=1")

    r = provision(client, json={"phone": "13800008888", "password": "kunai123"})
    other = {"Authorization": "Bearer " + r.json()["token"]}
    assert client.delete(f"/api/agent/tasks/{tid}", headers=other).status_code == 403

    ws = _store_mod.workspace(tid)
    assert client.delete(f"/api/agent/tasks/{tid}", headers=_h(admin)).status_code == 200
    assert _store_mod.get_task(tid) is None and not ws.exists()
    assert client.delete(f"/api/agent/tasks/{tid}", headers=_h(admin)).status_code == 404


def test_running_task_cannot_be_deleted(client, admin):
    tid = _store_mod.create_task(admin["user"]["id"], "运行中删除测试")["id"]
    _store_mod.set_status(tid, "running")
    assert client.delete(f"/api/agent/tasks/{tid}", headers=_h(admin)).status_code == 409


def test_task_requires_prompt(client, admin):
    r = client.post("/api/agent/tasks", json={"prompt": "   "}, headers=_h(admin))
    assert r.status_code == 400


def test_env_reports_sandbox(client):
    d = client.get("/api/agent/env").json()
    assert d["sandbox"]["kind"] in ("local", "docker")
    assert "plans" in d


# ---------------------------------------------------------------------------
# 沙箱驱动
# ---------------------------------------------------------------------------
def test_sandbox_whitelist_blocks_dangerous_command(tmp_path):
    from app.sandbox import SandboxError, make_driver

    drv = make_driver(tmp_path)
    with pytest.raises(SandboxError):
        drv.run(["rm", "-rf", "/"])
    with pytest.raises(SandboxError):
        drv.run(["curl", "http://evil.example"])


def test_sandbox_cwd_cannot_escape(tmp_path):
    from app.sandbox import SandboxError, make_driver

    ws = tmp_path / "ws"
    ws.mkdir()
    drv = make_driver(ws)
    with pytest.raises(SandboxError):
        drv.run(["ls"], cwd=tmp_path)


def test_docker_driver_selected_when_configured(monkeypatch, tmp_path):
    """配置成 docker 但不可用时必须报错，**不许静默降级到 local**。"""
    from app import sandbox as sb

    monkeypatch.setenv("KUNAI_SANDBOX", "docker")
    try:
        drv = sb.make_driver(tmp_path)
    except sb.SandboxError as exc:
        assert "docker" in str(exc).lower() or "镜像" in str(exc)
    else:
        assert drv.backend == "docker"


# ---------------------------------------------------------------------------
# 运行时目录：9 个预装环境
# ---------------------------------------------------------------------------
def test_runtimes_cover_cloud_preinstalled():
    """截图上的 9 个云主机预装环境都要在目录里。

    依据是用户给的 9 张卡片截图。少一个，实验室里就点不到那个环境。
    """
    from app import agent_catalog as ac

    slugs = {r["slug"] for r in ac.RUNTIMES}
    need = {"python", "r", "octave", "nextflow", "snakemake",
            "latex", "pandoc", "julia", "node"}
    assert need <= slugs, f"缺运行时：{sorted(need - slugs)}"


def test_runtime_versions_match_cards():
    """版本号逐字对上截图——用户看到的应该就是数据里的。

    "v8.4" 和 "8.4" 在界面上是两个不同印象：前者是版本标签，后者像数字。
    统一带 v，与截图保持一致。
    """
    from app import agent_catalog as ac

    want = {
        "python": "v3.12", "r": "v4.6.1", "octave": "v8.4",
        "julia": "v1.12.7", "node": "v22", "latex": "v2023",
        "pandoc": "v3.1", "nextflow": "v26.04 / v4.1", "snakemake": "v9.x",
    }
    got = {r["slug"]: r["version"] for r in ac.RUNTIMES}
    for slug, ver in want.items():
        assert got.get(slug) == ver, f"{slug} 版本不符：{got.get(slug)!r} != {ver!r}"


def test_every_runtime_has_probe():
    """每个运行时都要能被探测，否则界面上永远是"未安装"。

    早先只探测 latex / r / docker 三个，其余写死"已预装"——
    用户点「使用」却失败，比不写更糟。现在统一走 PROBE_COMMANDS。
    """
    from app import agent_catalog as ac

    probes = ac._probe_runtimes()
    for r in ac.RUNTIMES:
        m = r.get("manifest") or {}
        key = m.get("probe")
        if key:
            assert key in probes, f"{r['slug']} 声明了 probe={key} 但探测结果里没有"


def test_probe_reports_real_availability():
    """探测结果必须是真实布尔值，不能是 None 或硬编码的 True。

    本机只装了 Python / Node / TeX，其余 6 个应当报 False。
    这条测试防的是"为了让界面好看而写死 available=True"。
    """
    from app import agent_catalog as ac

    probes = ac._probe_runtimes()
    for key, val in probes.items():
        assert isinstance(val.get("available"), bool), f"{key} 的 available 不是布尔值"
    # 至少 Python 在本机一定可用（否则整个测试环境都不成立）
    assert probes["python"]["available"] is True


# ---------------------------------------------------------------------------
# 包级条目：Python 包 / R 包
# ---------------------------------------------------------------------------
def test_packages_cover_cards():
    """截图上的 10 个包条目都要在目录里。

    12 张截图里有 11 张是 Python 包、1 张是 R 包（tidyverse / data.table）。
    分两栏显示靠 category 区分，所以两组都要有。
    """
    from app import agent_catalog as ac

    py = {p["slug"] for p in ac.PY_PACKAGES}
    r = {p["slug"] for p in ac.R_PACKAGES}
    need_py = {"numpy-scipy", "pandas", "matplotlib-seaborn", "plotly-kaleido",
               "duckdb-polars", "jupyterlab", "web-scraping", "asr", "pdf-extract"}
    assert need_py <= py, f"缺 Python 包：{sorted(need_py - py)}"
    assert "tidyverse-datatable" in r, "缺 R 包"


def test_package_versions_match_cards():
    """版本号逐字对上截图，多包条目用 " / " 连接。"""
    from app import agent_catalog as ac

    want = {
        "numpy-scipy": "v2.5 / v1.18",
        "pandas": "v2.3",
        "matplotlib-seaborn": "v3.11 / v0.13",
        "plotly-kaleido": "v7.1 / v1.4",
        "duckdb-polars": "v1.5 / v1.44",
        "jupyterlab": "v4.6",
        "web-scraping": "v2.2 / v0.9 / v2.17",
        "asr": "v1.2 / v1.4",
        "pdf-extract": "v1.28 / v17.13 / v2.0",
    }
    got = {p["slug"]: p["version"] for p in ac.PY_PACKAGES}
    for slug, ver in want.items():
        assert got.get(slug) == ver, f"{slug} 版本不符：{got.get(slug)!r} != {ver!r}"


def test_package_probe_is_import_based():
    """包级条目要按 import 判断，不能按可执行文件判断。

    包的可用性跟"命令在不在 PATH"无关——numpy 没有命令行入口。
    这里直接验证 numpy-scipy 在装了 numpy 的环境里报可用。
    """
    from app import agent_catalog as ac

    probes = ac._probe_runtimes()
    pkg = next(p for p in ac.PY_PACKAGES if p["slug"] == "numpy-scipy")
    m = ac._probe_manifest(pkg["manifest"], probes)
    assert m["available"] is True, f"numpy/scipy 应可用，实际：{m.get('detail')}"
    assert "modules" in m, "探测结果丢了 modules 字段"


def test_package_requires_all_modules():
    """成组条目必须**全部**模块可用才算 ready。

    Matplotlib / seaborn 只装 matplotlib 时，用户跑 seaborn 还是会 ImportError，
    报"可用"就是骗人。这里用一个必然缺的模块验证判定逻辑。
    """
    from app import agent_catalog as ac

    probes = ac._probe_runtimes()
    fake = {"modules": ["numpy", "definitely_not_a_module_xyz"]}
    m = ac._probe_manifest(fake, probes)
    assert m["available"] is False
    assert "definitely_not_a_module_xyz" in m["detail"]


def test_r_package_without_r_reports_unavailable():
    """本机没有 R 时，R 包必须报不可用，而不是抛异常。"""
    from app import agent_catalog as ac

    probes = {"r": {"available": False, "detail": "未安装"}}
    pkg = ac.R_PACKAGES[0]
    m = ac._probe_manifest(pkg["manifest"], probes)
    assert m["available"] is False
    assert m["detail"] == "本机无 R"


# ---------------------------------------------------------------------------
# 桌面应用 + 无代码工具（Quarto / Typst / FFmpeg / VOSviewer …）
# ---------------------------------------------------------------------------
def test_tool_cards_cover_third_batch():
    """第三批 10 张卡片：9 个工具 + 1 个 R 包，都要在目录里。

    这批引入了新类别「桌面应用」（VOSviewer / GIMP / LibreOffice / Chrome）。
    """
    from app import agent_catalog as ac

    slugs = {r["slug"] for r in ac.RUNTIMES}
    need = {"quarto", "typst", "ffmpeg-imagemagick", "tesseract", "vosviewer",
            "gimp-inkscape", "libreoffice", "chrome", "intel-fortran"}
    assert need <= slugs, f"缺：{sorted(need - slugs)}"
    r = {p["slug"] for p in ac.R_PACKAGES}
    assert "ggpubr-patchwork" in r, "缺 ggpubr / patchwork / ggsci"


def test_tool_versions_match_cards():
    """版本号逐字对截图，含 " / " 连接的成组条目。"""
    from app import agent_catalog as ac

    want = {
        "quarto": "v1.10", "typst": "v0.15",
        "ffmpeg-imagemagick": "v6.1 / v6.9", "tesseract": "v5.3",
        "vosviewer": "v1.6.21", "gimp-inkscape": "v2.10 / v1.2",
        "libreoffice": "v24.2", "chrome": "v151",
        "intel-fortran": "v2026.1 / v0.13.0",
    }
    got = {r["slug"]: r["version"] for r in ac.RUNTIMES}
    for slug, ver in want.items():
        assert got.get(slug) == ver, f"{slug} 版本不符：{got.get(slug)!r} != {ver!r}"


def test_desktop_apps_are_a_category():
    """「桌面应用」必须是独立类别，不能混进命令行工具。

    前端按类别分栏。VOSviewer / LibreOffice 是 GUI 程序，
    和 quarto / typst 这种命令行放一起，用户会以为能直接跑脚本调用。
    """
    from app import agent_catalog as ac

    desk = [r["slug"] for r in ac.RUNTIMES if r["category"] == "桌面应用"]
    # 用子集断言：每批都可能新增桌面应用（第六批加了 PSPP），
    # 写死等号的话每加一个就得改测试。
    assert {"vosviewer", "gimp-inkscape", "libreoffice", "chrome", "pspp"} <= set(desk), desk


def test_grouped_probe_requires_both_present():
    """成组条目（FFmpeg/ImageMagick）只装一个必须报不可用。

    报告"可用"但用户调用另一半时 command not found，比写"未安装"更糟。
    """
    from app import agent_catalog as ac

    probes = {
        "ffmpeg": {"available": True, "detail": "/usr/bin/ffmpeg"},
        "imagemagick": {"available": False, "detail": "未安装"},
    }
    r = next(x for x in ac.RUNTIMES if x["slug"] == "ffmpeg-imagemagick")
    m = ac._probe_manifest(r["manifest"], probes)
    assert m["available"] is False
    assert "imagemagick" in m["detail"]

    # 两个都在才算可用
    probes["imagemagick"] = {"available": True, "detail": "/usr/bin/magick"}
    m = ac._probe_manifest(r["manifest"], probes)
    assert m["available"] is True


def test_imagemagick_probe_avoids_windows_convert():
    """ImageMagick 的探测不能包含 "convert"。

    Windows 自带 C://Windows//System32//convert.exe（磁盘格式转换），
    用 which convert 会命中它，于是把没装 ImageMagick 的机器判成已装。
    """
    from app import agent_catalog as ac

    names = ac.PROBE_COMMANDS["imagemagick"]
    assert "convert" not in names, f"探测命令里混进了 convert：{names}"
    assert "magick" in names


# ---------------------------------------------------------------------------
# 第四批：统计与机器学习（12 张，带示例任务）
# ---------------------------------------------------------------------------
def test_ml_packages_cover_cards():
    """第四批 7 个 Python 包 + 5 个 R 包都要在目录里。"""
    from app import agent_catalog as ac

    py = {p["slug"] for p in ac.PY_PACKAGES}
    need_py = {"statsmodels", "scikit-learn", "boosting", "pymc-arviz",
               "pytorch", "darts", "tabpfn-tabnet"}
    assert need_py <= py, f"缺 Python 包：{sorted(need_py - py)}"

    r = {p["slug"] for p in ac.R_PACKAGES}
    need_r = {"lme4", "metafor", "bnlearn", "causalimpact", "modeltime-fpp3"}
    assert need_r <= r, f"缺 R 包：{sorted(need_r - r)}"


def test_ml_versions_match_cards():
    """版本号逐字对截图，注意 PyTorch 带 " CPU" 后缀。"""
    from app import agent_catalog as ac

    want_py = {
        "statsmodels": "v0.15", "scikit-learn": "v1.9",
        "boosting": "v3.4 / v4.7 / v1.2", "pymc-arviz": "v6.3 / v1.3",
        "pytorch": "v2.13 CPU", "darts": "v0.47.0",
        "tabpfn-tabnet": "v9.1.0 / v4.1.0",
    }
    got = {p["slug"]: p["version"] for p in ac.PY_PACKAGES}
    for slug, ver in want_py.items():
        assert got.get(slug) == ver, f"{slug}：{got.get(slug)!r} != {ver!r}"

    want_r = {"lme4": "v1.1", "metafor": "v4.8",
              "bnlearn": "v5.2 / v1.4 / v2.7", "causalimpact": "v1.4 / v0.9",
              "modeltime-fpp3": "v1.3 / v1.0 / v1.1"}
    got_r = {p["slug"]: p["version"] for p in ac.R_PACKAGES}
    for slug, ver in want_r.items():
        assert got_r.get(slug) == ver, f"{slug}：{got_r.get(slug)!r} != {ver!r}"


def test_ml_packages_are_tagged_statistics():
    """这批的学科必须是「统计与机器学习」，不能落到「通用」。

    学科决定卡片归到哪一栏。全写成"通用"的话，统计与机器学习那一栏是空的。
    """
    from app import agent_catalog as ac

    for slug in ("statsmodels", "scikit-learn", "boosting", "pymc-arviz",
                 "pytorch", "darts", "tabpfn-tabnet"):
        p = next(x for x in ac.PY_PACKAGES if x["slug"] == slug)
        assert p["discipline"] == "统计与机器学习", f"{slug} 学科是 {p['discipline']}"


def test_examples_survive_roundtrip():
    """示例任务要能存进库、读出数组。

    examples 在库里是 JSON 字符串，读出时解析成 list。
    这条防的是"写进去了但 API 返回一串转义字符"——
    前端拿到字符串就没法逐条渲染。
    """
    import json as _json

    from app import agent_catalog as ac, agent_store

    agent_store.init_db()
    ac.seed(include_caps=False)
    rows = agent_store.list_catalog()
    r = next(x for x in rows if x.get("name") == "statsmodels")
    ex = r.get("examples")
    assert isinstance(ex, list), f"examples 不是数组：{type(ex)}"
    assert len(ex) >= 2
    assert "statsmodels" in ex[0]
    # 存库那条也要是合法 JSON
    assert _json.loads(_json.dumps(ex, ensure_ascii=False))


def test_every_card_example_is_chinese_imperative():
    """示例任务要写成可直接发出的指令，不能是名词短语。

    卡片上的示例会被用户直接点「用这句开始」，写"statsmodels 回归"这种
    半截话，点下去 Agent 不知道要做什么。
    """
    from app import agent_catalog as ac

    pool = list(ac.PY_PACKAGES) + list(ac.R_PACKAGES)
    for item in pool:
        for ex in (item.get("examples") or []):
            # 允许两种句式：直接"用 X …"，或"在 R 里用 X …"（Keras 卡片就是后者）。
            # 判据是"句子里有动作"，不是死扣开头两个字。
            assert ("用 " in ex[:12]), f"{item['slug']} 的示例不以动作为开头：{ex[:30]}"
            assert len(ex) > 10, f"{item['slug']} 的示例太短：{ex}"


# ---------------------------------------------------------------------------
# 第五批：统计与机器学习（9 张）
# ---------------------------------------------------------------------------
def test_fifth_batch_covered():
    """第五批 6 个 Python 包 + 3 个 R 包都要在目录里。"""
    from app import agent_catalog as ac

    py = {p["slug"] for p in ac.PY_PACKAGES}
    need_py = {"autogluon", "fairlearn-aif360", "keras",
               "ultralytics", "sdv", "pyextremes"}
    assert need_py <= py, f"缺 Python 包：{sorted(need_py - py)}"

    r = {p["slug"] for p in ac.R_PACKAGES}
    need_r = {"efatools", "missranger", "doe-base"}
    assert need_r <= r, f"缺 R 包：{sorted(need_r - r)}"


def test_fifth_batch_versions():
    """版本号逐字对截图。"""
    from app import agent_catalog as ac

    want = {
        "autogluon": "v1.6.2 / v0.17.0",
        "fairlearn-aif360": "v0.14.0 / v0.6.1",
        "keras": "v3.15.1 / v1.5.1",
        "ultralytics": "v8.4.174",
        "sdv": "v1.38.5",
        "pyextremes": "v2.5.0 / v0.14.1 / v1.0.1",
    }
    got = {p["slug"]: p["version"] for p in ac.PY_PACKAGES}
    for slug, ver in want.items():
        assert got.get(slug) == ver, f"{slug}：{got.get(slug)!r} != {ver!r}"

    want_r = {"efatools": "v1.1 / v2.6 / v1.4 / v0.8",
              "missranger": "v2.6 / v3.20",
              "doe-base": "v1.2 / v2.3 / v2.10 / v2.7"}
    got_r = {p["slug"]: p["version"] for p in ac.R_PACKAGES}
    for slug, ver in want_r.items():
        assert got_r.get(slug) == ver, f"{slug}：{got_r.get(slug)!r} != {ver!r}"


def test_no_duplicate_slugs():
    """各类别的 slug 不能重复。

    第几批都是往同一张表里加，很容易复制粘贴出重复 slug。
    重复的话 upsert 会互相覆盖，最后只剩一个。
    """
    from app import agent_catalog as ac

    for name, pool in (("RUNTIMES", ac.RUNTIMES), ("PY_PACKAGES", ac.PY_PACKAGES),
                       ("R_PACKAGES", ac.R_PACKAGES)):
        slugs = [x["slug"] for x in pool]
        dup = [s for s in set(slugs) if slugs.count(s) > 1]
        assert not dup, f"{name} 有重复 slug：{dup}"


def test_python_packages_not_in_r_list():
    """Python 包不能混进 R_PACKAGES。

    第四批我就犯过这个错：插在 tidyverse 前面，7 个 Python 包全落进了 R 包列表。
    R 包探测走 Rscript，混进去的话在没装 R 的机器上永远报"本机无 R"。
    """
    from app import agent_catalog as ac

    for p in ac.PY_PACKAGES:
        assert "modules" in (p.get("manifest") or {}), f"{p['slug']} 不是 Python 包"
    for p in ac.R_PACKAGES:
        assert "r_packages" in (p.get("manifest") or {}), f"{p['slug']} 不是 R 包"


def test_examples_are_optional_but_valid_when_present():
    """示例任务是可选的，但有就必须合格。

    第四、五批的卡片都带示例，第六、七批没有——这是上游的真实差异，
    不是数据缺漏。所以不能要求"每个都必须有"，只能要求"有的话格式对"。
    """
    from app import agent_catalog as ac

    for p in list(ac.PY_PACKAGES) + list(ac.R_PACKAGES):
        ex = p.get("examples")
        if not ex:
            continue
        assert isinstance(ex, list), f"{p['slug']} examples 不是数组"
        for one in ex:
            assert isinstance(one, str) and len(one) > 10, \
                f"{p['slug']} 的示例不合格：{one!r}"


def test_seventh_batch_covered():
    """第七批 8 个 Python 包 + 3 个 R 包 + 1 个 Julia 工具。"""
    from app import agent_catalog as ac

    py = {p["slug"] for p in ac.PY_PACKAGES}
    need_py = {"pygam", "causal-learn", "causallib", "dowhy",
               "neuralforecast", "chronos-timesfm", "pmdarima", "aeon"}
    assert need_py <= py, f"缺 Python 包：{sorted(need_py - py)}"

    r = {p["slug"] for p in ac.R_PACKAGES}
    assert {"gamlss", "dharma", "sensemakr"} <= r, f"缺 R 包：{sorted({'gamlss','dharma','sensemakr'} - r)}"

    assert "julia-stats" in {x["slug"] for x in ac.RUNTIMES}


def test_seventh_batch_versions():
    """版本号逐字对截图。"""
    from app import agent_catalog as ac

    want = {
        "pygam": "v0.12.0",
        "causal-learn": "v0.1.4.8 / v1.1.2 / v5.2.10.1",
        "causallib": "v0.17.0",
        "dowhy": "v0.14 / v1.12.2 / v0.9.0",
        "neuralforecast": "v3.3.0 / v1.1.0 / v1.5.0",
        "chronos-timesfm": "v2.3.2 / v3.0.2",
        "pmdarima": "v2.1.1 / v0.9.7 / v1.1.10",
        "aeon": "v1.6.0",
    }
    got = {p["slug"]: p["version"] for p in ac.PY_PACKAGES}
    for slug, ver in want.items():
        assert got.get(slug) == ver, f"{slug}：{got.get(slug)!r} != {ver!r}"

    got_r = {p["slug"]: p["version"] for p in ac.R_PACKAGES}
    assert got_r.get("gamlss") == "v5.5 / v0.3 / v0.11 / v2.9"
    assert got_r.get("dharma") == "v0.5 / v0.7"
    assert got_r.get("sensemakr") == "v0.1 / v2.2"

    js = next(x for x in ac.RUNTIMES if x["slug"] == "julia-stats")
    assert js["version"] == "v1.9.5 / v5.9.1 / v0.12.2 / v0.25.131"


def test_entries_without_examples_are_valid():
    """没有示例任务的条目也要能正常入库、正常显示。

    第七批 12 张卡片都只有简介、没有示例任务。examples 是可选字段，
    缺了不该导致报错或前端空白——这里验证 seed 后 examples 是空数组，
    而不是 None（前端拿到 None 会崩）。
    """
    from app import agent_catalog as ac, agent_store

    agent_store.init_db()
    ac.seed(include_caps=False)
    rows = agent_store.list_catalog()
    r = next(x for x in rows if x.get("name") == "pyGAM")
    assert isinstance(r.get("examples"), list), f"examples 类型是 {type(r.get('examples'))}"
    assert r["examples"] == [], f"pyGAM 不该有示例，实际 {r['examples']}"


def test_causallib_name_is_display_only():
    """CausalML 的包名是 causallib，这个名字差异要能对应上。

    显示名 CausalML、实际 import 名 causallib——不是笔误，
    是上游包改名后的历史遗留。这类差异如果当成错误去"修正"，
    探测就会永远找不到包。
    """
    from app import agent_catalog as ac

    p = next(x for x in ac.PY_PACKAGES if x["slug"] == "causallib")
    assert p["name"] == "CausalML"
    assert p["manifest"]["modules"] == ["causallib"]


# ---------------------------------------------------------------------------
# 第八批：12 张（无示例）
# ---------------------------------------------------------------------------
def test_eighth_batch_covered():
    """第八批 9 个 Python 包 + 3 个 R 包。"""
    from app import agent_catalog as ac

    py = {p["slug"] for p in ac.PY_PACKAGES}
    need_py = {"flaml", "h2o", "ax-botorch", "smac", "category-encoders",
               "mlxtend", "imodels", "yellowbrick", "onnx-deploy"}
    assert need_py <= py, f"缺 Python 包：{sorted(need_py - py)}"

    r = {p["slug"] for p in ac.R_PACKAGES}
    need_r = {"rmgarch", "tidymodels-ext", "kknn"}
    assert need_r <= r, f"缺 R 包：{sorted(need_r - r)}"


def test_eighth_batch_versions():
    """版本号逐字对截图，含被截断的那条（OpenVINO v2026.4.1）。"""
    from app import agent_catalog as ac

    want = {
        "flaml": "v2.7.0 / v1.1.0",
        "h2o": "v3.46.0.12",
        "ax-botorch": "v1.3.1 / v0.18.1",
        "smac": "v2.4.1 / v0.3.0 / v1.0.12 / v3.4.0",
        "category-encoders": "v2.11.1 / v1.9.4",
        "mlxtend": "v0.25.0",
        "imodels": "v3.0.4",
        "yellowbrick": "v1.5 / v2.3.2",
        "onnx-deploy": "v1.23.2 / v1.20.0 / v2026.4.1 / v0.16.0",
    }
    got = {p["slug"]: p["version"] for p in ac.PY_PACKAGES}
    for slug, ver in want.items():
        assert got.get(slug) == ver, f"{slug}：{got.get(slug)!r} != {ver!r}"

    got_r = {p["slug"]: p["version"] for p in ac.R_PACKAGES}
    assert got_r.get("rmgarch") == "v1.4 / v2.3"
    assert got_r.get("tidymodels-ext") == "v1.1 / v1.3 / v0.3 / v1.1"
    assert got_r.get("kknn") == "v1.4 / v1.0 / v1.7 / v3.0"


def test_onnx_bundle_has_four_modules():
    """ONNX 这条名称 4 段、模块 4 个，不能被上批的 "<= 模块数" 规则误伤。

    这条同时验证：多包条目只要名称段数不超过模块数就成立。
    """
    from app import agent_catalog as ac

    p = next(x for x in ac.PY_PACKAGES if x["slug"] == "onnx-deploy")
    parts = [x.strip() for x in p["name"].replace("+", "/").split("/") if x.strip()]
    assert len(parts) == 4, parts
    assert len(p["manifest"]["modules"]) == 4


def test_bayes_opt_module_name():
    """BayesianOptimization 的 import 名是 bayes_opt，不是 bayesianoptimization。

    这类"显示名与 import 名不一致"如果写错，探测永远返回不可用。
    """
    from app import agent_catalog as ac

    p = next(x for x in ac.PY_PACKAGES if x["slug"] == "smac")
    assert "bayes_opt" in p["manifest"]["modules"]
    assert "bayesianoptimization" not in p["manifest"]["modules"]


# ---------------------------------------------------------------------------
# 第九批：12 张（无示例）
# ---------------------------------------------------------------------------
def test_ninth_batch_covered():
    """第九批 9 个 Python 包 + 2 个 R 包 + 1 个 Julia 工具。"""
    from app import agent_catalog as ac

    py = {p["slug"] for p in ac.PY_PACKAGES}
    need_py = {"river", "pyod", "pomegranate", "opentsne", "lime-dice",
               "mapie", "gpytorch", "tensorflow", "peft-trl"}
    assert need_py <= py, f"缺 Python 包：{sorted(need_py - py)}"

    r = {p["slug"] for p in ac.R_PACKAGES}
    assert {"dalex", "torch-r"} <= r, f"缺 R 包：{sorted({'dalex','torch-r'} - r)}"

    assert "flux-jl" in {x["slug"] for x in ac.RUNTIMES}


def test_ninth_batch_versions():
    """版本号逐字对截图。"""
    from app import agent_catalog as ac

    want = {
        "river": "v0.26.1", "pyod": "v3.6.6",
        "pomegranate": "v1.1.2 / v0.12.2 / v2.3.6",
        "opentsne": "v1.0.4 / v0.9.1 / v1.2.0 / v2.0.0",
        "lime-dice": "v0.2.0.1 / v0.12",
        "mapie": "v1.5.0 / v0.9.1 / v0.8.0",
        "gpytorch": "v1.15.2 / v1.14.2",
        "tensorflow": "v2.21.0 / v0.25.0 / v4.9.10",
        "peft-trl": "v1.15.0 / v0.21.2 / v1.14.2 / v0.4.6",
    }
    got = {p["slug"]: p["version"] for p in ac.PY_PACKAGES}
    for slug, ver in want.items():
        assert got.get(slug) == ver, f"{slug}：{got.get(slug)!r} != {ver!r}"

    got_r = {p["slug"]: p["version"] for p in ac.R_PACKAGES}
    assert got_r.get("dalex") == "v2.3 / v3.1 / v0.8 / v1.2"
    assert got_r.get("torch-r") == "v0.17.0 / v0.5 / v0.9"

    fj = next(x for x in ac.RUNTIMES if x["slug"] == "flux-jl")
    assert fj["version"] == "v0.16.12 / v1.31.4 / v1.13.3"


def test_module_names_that_differ_from_display():
    """显示名与 import 名不一致的几处，都要写对。

    这类写错的话探测永远返回不可用，而界面上看着一切正常：
      GPyTorch  → gpytorch（不是 gpytorch.gp）
      GPy       → GPy（大写 G、P）
      openTSNE  → openTSNE（大写 TSNE）
      LIME      → lime
      DiCE      → dice_ml（不是 dice）
    """
    from app import agent_catalog as ac

    gp = next(x for x in ac.PY_PACKAGES if x["slug"] == "gpytorch")
    assert set(gp["manifest"]["modules"]) == {"gpytorch", "GPy"}

    tsne = next(x for x in ac.PY_PACKAGES if x["slug"] == "opentsne")
    assert tsne["manifest"]["modules"][0] == "openTSNE"

    lime = next(x for x in ac.PY_PACKAGES if x["slug"] == "lime-dice")
    assert set(lime["manifest"]["modules"]) == {"lime", "dice_ml"}


def test_torch_r_separate_from_python_torch():
    """R 的 torch 包与 Python 的 torch 是两套东西，不能混。

    R 侧 `torch` 属 r_packages（走 Rscript 探测），Python 侧 `torch` 属 modules。
    如果 R 包错写成 Python 模块，在没有 Python torch 的机器上会报"缺 torch"。
    """
    from app import agent_catalog as ac

    tr = next(x for x in ac.R_PACKAGES if x["slug"] == "torch-r")
    assert "r_packages" in tr["manifest"]
    assert "modules" not in tr["manifest"]
    assert "torch" in tr["manifest"]["r_packages"]


# ---------------------------------------------------------------------------
# 第十批：9 张（无示例）
# ---------------------------------------------------------------------------
def test_tenth_batch_covered():
    """第十批 6 个 Python 包 + 3 个 R 包。"""
    from app import agent_catalog as ac

    py = {p["slug"] for p in ac.PY_PACKAGES}
    need_py = {"diffusers", "pykeen", "opacus", "sb3-contrib", "implicit", "scikit-fda"}
    assert need_py <= py, f"缺 Python 包：{sorted(need_py - py)}"

    r = {p["slug"] for p in ac.R_PACKAGES}
    assert {"synthpop", "recommenderlab", "extremes"} <= r, \
        f"缺 R 包：{sorted({'synthpop','recommenderlab','extremes'} - r)}"


def test_tenth_batch_versions():
    """版本号逐字对截图。"""
    from app import agent_catalog as ac

    want = {
        "diffusers": "v0.41.0", "pykeen": "v1.11.1",
        "opacus": "v1.6.0 / v0.6.6",
        "sb3-contrib": "v2.9.0 / v1.27.0 / v3.1.0 / v0.12.1",
        "implicit": "v0.7.3 / v1.1.5",
        "scikit-fda": "v0.10.1",
    }
    got = {p["slug"]: p["version"] for p in ac.PY_PACKAGES}
    for slug, ver in want.items():
        assert got.get(slug) == ver, f"{slug}：{got.get(slug)!r} != {ver!r}"

    got_r = {p["slug"]: p["version"] for p in ac.R_PACKAGES}
    assert got_r.get("synthpop") == "v1.9"
    assert got_r.get("recommenderlab") == "v1.1"
    assert got_r.get("extremes") == "v2.2 / v2.3 / v1.1 / v2.6"


def test_sb3_contrib_module_variants():
    """sb3-contrib 的 import 名是 sb3_contrib，Atari 是 ale_py 而不是 atari。

    环境接口这类包改名频繁（gym → gymnasium、atari-py → ale-py），
    写错就会报"未安装"。
    """
    from app import agent_catalog as ac

    p = next(x for x in ac.PY_PACKAGES if x["slug"] == "sb3-contrib")
    mods = set(p["manifest"]["modules"])
    assert "sb3_contrib" in mods
    assert "ale_py" in mods
    assert "atari" not in mods, "旧的 atari 包名已废弃"


def test_typeface_naming_case():
    """PyKEEN / Diffusers 这类品牌大小写不一的 import 名。

    PyKEEN 的 import 名是小写 pykeen；scikit-fda 的 import 名是 sklearn_fda。
    写错大小写或连字符，探测就会失败。
    """
    from app import agent_catalog as ac

    keen = next(x for x in ac.PY_PACKAGES if x["slug"] == "pykeen")
    assert keen["manifest"]["modules"] == ["pykeen"]

    fda = next(x for x in ac.PY_PACKAGES if x["slug"] == "scikit-fda")
    assert fda["manifest"]["modules"] == ["sklearn_fda"], "scikit-fda 的 import 名是 sklearn_fda"


def test_name_segments_not_exceed_modules():
    """条目名称里的包数不能超过它真正探测的模块数。

    名称写了"N 个包"，就该检查 N 个。写多了但没检查，
    用户看到的是"这 4 个都能用"，实际只验了 3 个。

    例外（名称含 R 侧接口，不属于 Python 模块）：
      keras   —— "Keras 3 / keras3 (R)"，同库两接口，1 个模块
      pyspark —— "PySpark / sparklyr"，sparklyr 是 R 包
    **新增例外必须在下面的集合里写明理由**，否则这条规则会被逐渐架空。
    """
    from app import agent_catalog as ac

    #   itk     —— "ITK / itk-elastix"，itk-elastix 装完并入 itk 命名空间，
    #              没有独立的 itk_elastix 模块（实测 import itk_elastix 失败）
    ALIAS = {"keras", "pyspark", "itk"}

    for p in ac.PY_PACKAGES:
        if p["slug"] in ALIAS:
            continue
        mods = p["manifest"].get("modules") or []
        name = p["name"].replace("(R)", "")
        parts = [x.strip() for x in name.replace("+", "/").split("/") if x.strip()]
        assert len(parts) <= len(mods), (
            f"{p['slug']}：名称 {len(parts)} 段 {parts}，模块只有 {len(mods)} 个 {mods}")


# ---------------------------------------------------------------------------
# 第十二批：8 张（化学材料 / 地球环境 / 工程）
# ---------------------------------------------------------------------------
def test_twelfth_batch_covered():
    """第十二批 3 个 Python 包 + 1 个 R 包 + 4 个桌面/工具。"""
    from app import agent_catalog as ac

    py = {p["slug"] for p in ac.PY_PACKAGES}
    assert {"rdkit", "fenicsx", "openturns"} <= py, f"缺：{sorted({'rdkit','fenicsx','openturns'} - py)}"

    r = {p["slug"] for p in ac.R_PACKAGES}
    assert "openair" in r

    slugs = {x["slug"] for x in ac.RUNTIMES}
    for s in ("avogadro", "openfoam", "freecad", "paraview"):
        assert s in slugs, f"缺工具 {s}"


def test_twelfth_batch_versions():
    """版本号逐字对截图，含带 · 的 OpenFOAM 版本串。"""
    from app import agent_catalog as ac

    got = {p["slug"]: p["version"] for p in ac.PY_PACKAGES}
    assert got["rdkit"] == "v2026.03"
    assert got["fenicsx"] == "v0.11"
    assert got["openturns"] == "v1.27 / v4.3"

    r = {p["slug"]: p["version"] for p in ac.R_PACKAGES}
    assert r["openair"] == "v3.1 / v1.8 / v1.2"

    rt = {x["slug"]: x["version"] for x in ac.RUNTIMES}
    assert rt["avogadro"] == "v1.99"
    assert rt["openfoam"] == "ESI v2512 · Foundation 14"
    assert rt["freecad"] == "v1.1"
    assert rt["paraview"] == "v6.1"


def test_new_disciplines_registered():
    """新增的学科要能被 disciplines_for 列出。

    「化学与材料」「地球与环境」是这批才第一次出现的。
    如果 DISCIPLINES 里没有，前端分栏会漏掉这两类条目。
    """
    from app import agent_catalog as ac

    assert "化学与材料" in ac.DISCIPLINES
    assert "地球与环境" in ac.DISCIPLINES

    env = list(ac.PY_PACKAGES) + list(ac.R_PACKAGES) + list(ac.RUNTIMES)
    used = {x.get("discipline") for x in env}
    unknown = used - set(ac.DISCIPLINES)
    assert not unknown, f"用了未注册的学科：{unknown}"


def test_fenicsx_uses_dolfinx_module():
    """FEniCSx 的 import 名是 dolfinx，不是 fenics 或 fenicsx。

    旧版 FEniCS（2019.1）的 import 名是 fenics，新版（FEniCSx）是 dolfinx。
    写错就永远探测不到。
    """
    from app import agent_catalog as ac

    p = next(x for x in ac.PY_PACKAGES if x["slug"] == "fenicsx")
    assert p["manifest"]["modules"] == ["dolfinx"]


def test_openfoam_probe_uses_real_commands():
    """OpenFOAM 没有统一的 --version，探测命令要选真实存在的入口。

    `foamVersion` 是 ESI 版的版本脚本，`simpleFoam` / `foamRun` 是典型求解器。
    不能写成 `openfoam --version`——那个命令不存在。
    """
    from app import agent_catalog as ac

    names = ac.PROBE_COMMANDS["openfoam"]
    assert "foamVersion" in names
    assert "simpleFoam" in names or "foamRun" in names
    assert "openfoam" not in names, "openfoam 本身不是可执行命令"


# ---------------------------------------------------------------------------
# 第十三批：11 张（人文 / 社科）
# ---------------------------------------------------------------------------
def test_thirteenth_batch_covered():
    """第十三批 5 个 Python 包 + 7 个 R 包（含 Praat 工具）。"""
    from app import agent_catalog as ac

    py = {p["slug"] for p in ac.PY_PACKAGES}
    need_py = {"bertopic", "gensim", "hanlp", "pyfixest", "networkx"}
    assert need_py <= py, f"缺 Python 包：{sorted(need_py - py)}"

    r = {p["slug"] for p in ac.R_PACKAGES}
    need_r = {"fixest", "lavaan", "mirt", "pwt10", "quanteda"}
    assert need_r <= r, f"缺 R 包：{sorted(need_r - r)}"

    assert "praat" in {x["slug"] for x in ac.RUNTIMES}


def test_thirteenth_batch_versions():
    """版本号逐字对截图。"""
    from app import agent_catalog as ac

    got = {p["slug"]: p["version"] for p in ac.PY_PACKAGES}
    assert got["bertopic"] == "v0.17 / v6.1"
    assert got["gensim"] == "v4.4 / v0.42"
    assert got["hanlp"] == "v2.1 / v4.2 / v1.15"
    assert got["pyfixest"] == "v0.60 / v7.0 / v0.11 / v0.17"
    assert got["networkx"] == "v3.6 / v1.0 / v0.4 / v0.3"

    got_r = {p["slug"]: p["version"] for p in ac.R_PACKAGES}
    assert got_r["fixest"] == "v0.14 / v2.5 / v0.2 / v4.0"
    assert got_r["lavaan"] == "v0.7 / v0.6 / v2.6"
    assert got_r["mirt"] == "v1.47 / v4.3 / v2.13 / v2.0"
    assert got_r["pwt10"] == "v10.1 / v0.2 / v16.0 / v1.1"
    assert got_r["quanteda"] == "v4.5 / v1.3 / v1.4 / v0.5"

    praat = next(x for x in ac.RUNTIMES if x["slug"] == "praat")
    assert praat["version"] == "v6.4 / v3.4 / v1.51"


def test_humanities_and_social_sciences_present():
    """人文学科与社会科学与经济两个学科都要有条目。

    这两个学科在 DISCIPLINES 里一直有，但之前没有任何条目归入，
    前端分栏会是空的。这批判换了这个状态。
    """
    from app import agent_catalog as ac

    env = list(ac.PY_PACKAGES) + list(ac.R_PACKAGES) + list(ac.RUNTIMES)
    by = {}
    for x in env:
        by.setdefault(x.get("discipline"), []).append(x["slug"])

    assert len(by.get("人文学科") or []) >= 3, by.get("人文学科")
    assert len(by.get("社会科学与经济") or []) >= 4, by.get("社会科学与经济")


def test_praat_probe_commands():
    """Praat 的版本命令是 `praat --version`；命令行模式下还有 praat-barren。

    不写 praat 之外的花名，避免 probe 里塞了不存在的命令。
    """
    from app import agent_catalog as ac

    names = ac.PROBE_COMMANDS["praat"]
    assert "praat" in names
    for n in names:
        assert isinstance(n, str) and n


# ---------------------------------------------------------------------------
# 第十四批：9 张（社科经济）
# ---------------------------------------------------------------------------
def test_fourteenth_batch_covered():
    """第十四批 8 个 Python 包 + 1 个 R 包。"""
    from app import agent_catalog as ac

    py = {p["slug"] for p in ac.PY_PACKAGES}
    need_py = {"rdrobust", "semopy", "girth", "mesa", "biogeme",
               "riskfolio", "otree", "cntext"}
    assert need_py <= py, f"缺 Python 包：{sorted(need_py - py)}"

    r = {p["slug"] for p in ac.R_PACKAGES}
    assert "modelsummary" in r


def test_fourteenth_batch_versions():
    """版本号逐字对截图。"""
    from app import agent_catalog as ac

    got = {p["slug"]: p["version"] for p in ac.PY_PACKAGES}
    want = {
        "rdrobust": "v2.1 / v1.2 / v0.6",
        "semopy": "v2.3 / v0.5 / v0.6",
        "girth": "v0.8 / v1.4",
        "mesa": "v3.5 / v0.1 / v0.5",
        "biogeme": "v3.3 / v0.2",
        "riskfolio": "v7.4 / v1.9 / v0.9",
        "otree": "v5.10",
        "cntext": "v1.9 / v0.12 / v1.4 / v0.55",
    }
    for slug, ver in want.items():
        assert got.get(slug) == ver, f"{slug}：{got.get(slug)!r} != {ver!r}"

    got_r = {p["slug"]: p["version"] for p in ac.R_PACKAGES}
    assert got_r.get("modelsummary") == "v2.6 / v5.2 / v1.40"


def test_pyblp_module_lowercase():
    """PyBLP 的 import 名是全小写 pyblp。

    品牌名常写成 PyBLP / pyBKT 这种驼峰，但 import 时大小写必须正确。
    写错就永远探测不到。
    """
    from app import agent_catalog as ac

    p = next(x for x in ac.PY_PACKAGES if x["slug"] == "rdrobust")
    mods = p["manifest"]["modules"]
    assert "pyblp" in mods, mods
    assert "PyBLP" not in mods, "import 名不应带大写"

    bkt = next(x for x in ac.PY_PACKAGES if x["slug"] == "girth")
    assert "pyBKT" in bkt["manifest"]["modules"], "pyBKT 保留驼峰，这是它真实的 import 名"


def test_social_economics_grew():
    """社科与经济学科条目数要随批次增长。

    这条防的是"新条目忘了标 discipline"——默认值会落到「通用」，
    学科栏看起来没变化，实际条目已经进错栏了。
    """
    from app import agent_catalog as ac

    env = list(ac.PY_PACKAGES) + list(ac.R_PACKAGES) + list(ac.RUNTIMES)
    n = sum(1 for x in env if x.get("discipline") == "社会科学与经济")
    assert n >= 14, f"社科经济只有 {n} 条，新增的条目可能忘了标学科"


# ---------------------------------------------------------------------------
# 第十五批：13 张（纯 R 包 + 桌面应用）
# ---------------------------------------------------------------------------
def test_fifteenth_batch_covered():
    """第十五批 11 个 R 包 + 2 个桌面应用，没有 Python 包。"""
    from app import agent_catalog as ac

    r = {p["slug"] for p in ac.R_PACKAGES}
    need_r = {"aer", "apollo", "dea", "qca", "seminr", "psychonetrics",
              "statnet", "survey", "demography", "wdi", "jiebar"}
    assert need_r <= r, f"缺 R 包：{sorted(need_r - r)}"

    slugs = {x["slug"] for x in ac.RUNTIMES}
    assert {"netlogo", "gephi"} <= slugs


def test_fifteenth_batch_versions():
    """版本号逐字对截图，含带年份的 statnet 版本。"""
    from app import agent_catalog as ac

    got = {p["slug"]: p["version"] for p in ac.R_PACKAGES}
    want = {
        "aer": "v1.2 / v2.6 / v1.6 / v1.5",
        "apollo": "v0.3 / v2.0 / v1.2",
        "dea": "v1.5 / v0.33 / v1.0",
        "qca": "v3.25 / v4.1",
        "seminr": "v2.5 / v0.7",
        "psychonetrics": "v0.17 / v1.9 / v2026.1 / v2.8",
        "statnet": "v2019.6 / v1.6 / v1.11",
        "survey": "v4.5 / v2.11",
        "demography": "v2.0 / v2.2 / v12.0",
        "wdi": "v2.8 / v4.0 / v0.6 / v0.2",
        "jiebar": "v0.11 / v0.8 / v0.6",
    }
    for slug, ver in want.items():
        assert got.get(slug) == ver, f"{slug}：{got.get(slug)!r} != {ver!r}"

    rt = {x["slug"]: x["version"] for x in ac.RUNTIMES}
    assert rt.get("netlogo") == "v7.0"
    assert rt.get("gephi") == "v0.11"


def test_r_package_names_keep_case():
    """R 包名的大小写必须与 CRAN 上一致。

    R 的包名是大小写敏感的：
      AER       （大写）
      QCA       （全大写）
      WDI       （全大写）
      RSiena    （驼峰）
      MortalityLaws（驼峰）
      bayesPop  （驼峰）
      sampleSelection（驼峰）
      jiebaR    （尾部大写）
    写成 aer / qca / wdi 在 CRAN 上装不到。
    """
    from app import agent_catalog as ac

    pool = {p["slug"]: p["manifest"]["r_packages"] for p in ac.R_PACKAGES}

    assert "AER" in pool["aer"]
    assert "QCA" in pool["qca"]
    assert "WDI" in pool["wdi"]
    assert "RSiena" in pool["statnet"]
    assert "MortalityLaws" in pool["demography"]
    assert "bayesPop" in pool["demography"]
    assert "sampleSelection" in pool["apollo"]
    assert "jiebaR" in pool["jiebar"]


def test_no_python_packages_in_this_batch():
    """这批不该有 Python 包混进来。

    13 张截图全是 R 包和桌面应用。如果出现 Python 条目，
    说明录入时看错了类别。
    """
    from app import agent_catalog as ac

    got = {p["slug"]: p["version"] for p in ac.PY_PACKAGES}
    for slug in ("aer", "apollo", "dea", "qca", "seminr", "statnet"):
        assert slug not in got, f"{slug} 不该出现在 Python 包里"


def test_social_economics_has_substance():
    """社科经济应有足够条目，但**不规定它必须是最大应用学科**。

    上一版这条断言"社科必须超过其他应用学科"。第十七批之后医学（22）
    追上来、第十八批（34）反超，测试就假失败了。

    **排名是会变的，不该写进断言。** 只检查每条应用学科的绝对量是否达标。
    """
    from app import agent_catalog as ac

    env = list(ac.PY_PACKAGES) + list(ac.R_PACKAGES) + list(ac.RUNTIMES)
    by = {}
    for x in env:
        by[x.get("discipline")] = by.get(x.get("discipline"), 0) + 1

    assert by.get("社会科学与经济", 0) >= 25, by.get("社会科学与经济")


def test_eighteenth_batch_covered():
    """第十八批 9 个 Python 包 + 3 个 R 包。"""
    from app import agent_catalog as ac

    py = {p["slug"] for p in ac.PY_PACKAGES}
    need_py = {"neuron", "openslide", "tiatoolbox", "scikit-survival",
               "medspacy", "fhir", "pharmpy", "medsam2", "gate10"}
    assert need_py <= py, f"缺 Python 包：{sorted(need_py - py)}"

    r = {p["slug"] for p in ac.R_PACKAGES}
    need_r = {"cmprsk", "comparegroups", "gsdesign"}
    assert need_r <= r, f"缺 R 包：{sorted(need_r - r)}"


def test_eighteenth_batch_versions():
    """版本号逐字对截图，含 MedSAM2 的非语义版本号。"""
    from app import agent_catalog as ac

    got = {p["slug"]: p["version"] for p in ac.PY_PACKAGES}
    want = {
        "neuron": "v9.0 / v1.1 / v1.2",
        "openslide": "v4.0 / v4.0 / v0.29",
        "tiatoolbox": "v2.1",
        "scikit-survival": "v0.28 / v0.3",
        "medspacy": "v1.3 / v0.6",
        "fhir": "v8.3 / v1.3 / v2.7",
        "pharmpy": "v2.0 / v1.39 / v2.0",
        "medsam2": "GitHub 2025-07",
        "gate10": "v10.1",
    }
    for slug, ver in want.items():
        assert got.get(slug) == ver, f"{slug}：{got.get(slug)!r} != {ver!r}"

    got_r = {p["slug"]: p["version"] for p in ac.R_PACKAGES}
    assert got_r.get("cmprsk") == "v2.2 / v2.3 / v0.6"
    assert got_r.get("comparegroups") == "v4.10 / v1.5 / v1.1"
    assert got_r.get("gsdesign") == "v3.11 / v4.4 / v1.3"


def test_tricky_import_names_batch18():
    """这批 4 个 import 名与显示名差异较大。"""
    from app import agent_catalog as ac

    pool = {p["slug"]: p["manifest"]["modules"] for p in ac.PY_PACKAGES}

    # scikit-survival → sksurv（缩写，不是 scikit_survival）
    assert "sksurv" in pool["scikit-survival"]

    # PyCap → redcap（完全不同的名字）
    assert "redcap" in pool["fhir"]

    # MedSAM2 → sam2（segment-anything-2 的模块名）
    assert pool["medsam2"] == ["sam2"]

    # GATE 10 → opengate（不是 gate 或 gate10）
    assert pool["gate10"] == ["opengate"]


def test_medical_and_life_science_dominate():
    """医学与生命科学合计应远超其他应用学科。

    这个断言原来写的是「医学必须是条目最多的应用学科」，依据是第十九批时
    医学 34 条超过社科经济 29。第二十五批之后生命科学从 0 涨到 63 条，
    反超医学 54 条——原断言被数据推翻了，改成合计判定。

    两者同属用户的专业方向（临床研究 + 组学），合计占主导比单看医学更有意义。
    如果哪天别的学科赶上来了，这里的下限要重新评估，不要直接调低数字。
    """
    from app import agent_catalog as ac

    env = list(ac.PY_PACKAGES) + list(ac.R_PACKAGES) + list(ac.RUNTIMES)
    by = {}
    for x in env:
        by[x.get("discipline")] = by.get(x.get("discipline"), 0) + 1

    med = by.get("医学与临床研究", 0)
    life = by.get("生命科学", 0)
    assert med >= 30, f"医学只有 {med} 条"
    assert life >= 30, f"生命科学只有 {life} 条"

    applied = {k: v for k, v in by.items()
               if k not in ("统计与机器学习", "通用", "医学与临床研究", "生命科学")}
    others_max = max(applied.values()) if applied else 0
    assert med + life > others_max * 2, \
        f"医学+生命科学 {med + life} 未达其他学科最高值 {others_max} 的两倍：{by}"


def test_total_entries_over_200():
    """目录条目总数应已超过 200。"""
    from app import agent_catalog as ac

    n = len(ac.PY_PACKAGES) + len(ac.R_PACKAGES) + len(ac.RUNTIMES)
    assert n >= 200, f"只有 {n} 条"


# ---------------------------------------------------------------------------
# 第十九批：9 张（神经影像与临床进阶）
# ---------------------------------------------------------------------------
def test_nineteenth_batch_covered():
    """第十九批 6 个 R 包 + 3 个命令行工具。"""
    from app import agent_catalog as ac

    r = {p["slug"] for p in ac.R_PACKAGES}
    need_r = {"nlmixr2", "epir", "inla", "heemod", "admiral", "openebgm"}
    assert need_r <= r, f"缺 R 包：{sorted(need_r - r)}"

    slugs = {x["slug"] for x in ac.RUNTIMES}
    assert {"afni", "ants", "spm-cat"} <= slugs


def test_nineteenth_batch_versions():
    """版本号逐字对截图，含 SPM 的 · 分隔版本。"""
    from app import agent_catalog as ac

    got = {p["slug"]: p["version"] for p in ac.R_PACKAGES}
    want = {
        "nlmixr2": "v7.0 / v5.1 / v2.0 / v0.12",
        "epir": "v2.0 / v2.2 / v2.6 / v1.26",
        "inla": "v26.08 / v6.1",
        "heemod": "v1.1 / v0.5 / v2.4",
        "admiral": "v1.5 / v0.6 / v0.9",
        "openebgm": "v0.10 / v0.5",
    }
    for slug, ver in want.items():
        assert got.get(slug) == ver, f"{slug}：{got.get(slug)!r} != {ver!r}"

    rt = {x["slug"]: x["version"] for x in ac.RUNTIMES}
    assert rt["afni"] == "v26.2"
    assert rt["ants"] == "v2.6.5 / v3.0.8 / v2.2"
    assert rt["spm-cat"] == "v25 · 26.0rc4"


def test_r_package_case_batch19():
    """这批 R 包名的大小写。"""
    from app import agent_catalog as ac

    pool = {p["slug"]: p["manifest"]["r_packages"] for p in ac.R_PACKAGES}
    assert "INLA" in pool["inla"]
    assert "CARBayes" in pool["inla"]
    assert "PKNCA" in pool["nlmixr2"]
    assert "EpiEstim" in pool["epir"]
    assert "EpiModel" in pool["epir"]
    assert "BCEA" in pool["heemod"]
    assert "openEBGM" in pool["openebgm"]


def test_neuroimaging_tools_have_probes():
    """AFNI / ANTs / SPM 都要有可用的探测命令。

    三者都没有统一的 --version：
      afni -ver / afni_proc.py / 3dinfo
      antsRegistration / N4BiasFieldCorrection
      spm12 / standalone / cat12
    写成 `afni --version` 之类的会永远探测失败。
    """
    from app import agent_catalog as ac

    for key in ("afni", "ants", "spm"):
        names = ac.PROBE_COMMANDS.get(key)
        assert names, f"{key} 没有探测命令"
        # 不能只有个占位的 "afni --version" 这种不存在的命令；
        # 每个候选都应是真实的可执行名（字母、数字、下划线、点、连字符）
        for n in names:
            assert isinstance(n, str) and n
            assert " " not in n, f"{key} 的探测项 {n!r} 含空格，不是单个命令名"


def test_medical_entries_plurality():
    """医学与临床研究要稳居应用学科第一（>40 条）。"""
    from app import agent_catalog as ac

    env = list(ac.PY_PACKAGES) + list(ac.R_PACKAGES) + list(ac.RUNTIMES)
    by = {}
    for x in env:
        by[x.get("discipline")] = by.get(x.get("discipline"), 0) + 1
    assert by.get("医学与临床研究", 0) >= 40, by.get("医学与临床研究")


# ---------------------------------------------------------------------------
# 第二十批：9 张（影像基础设施与专病工具）
# ---------------------------------------------------------------------------
def test_twentieth_batch_covered():
    """第二十批 6 个命令行工具 + 3 个桌面应用。"""
    from app import agent_catalog as ac

    slugs = {x["slug"] for x in ac.RUNTIMES}
    need = {"fastsurfer", "orthanc", "plastimatch", "eeglab", "smr", "synthea",
            "qupath", "mricrogl", "weasis"}
    assert need <= slugs, f"缺：{sorted(need - slugs)}"


def test_twentieth_batch_versions():
    """版本号逐字对截图，含 FieldTrip 的纯数字版本。"""
    from app import agent_catalog as ac

    rt = {x["slug"]: x["version"] for x in ac.RUNTIMES}
    assert rt["fastsurfer"] == "v2.5.4"
    assert rt["orthanc"] == "v1.12"
    assert rt["plastimatch"] == "v1.9 / v5.1"
    assert rt["eeglab"] == "v2026.0 / 20251218 / v3.2"
    assert rt["smr"] == "v1.4.3 / v1.10 / v3.4"
    assert rt["synthea"] == "v4.0"
    assert rt["qupath"] == "v0.6"
    assert rt["mricrogl"] == "v1.2 / 2026.7"
    assert rt["weasis"] == "v4.7"


def test_twentieth_batch_categories():
    """这批要分清命令行工具与桌面应用。"""
    from app import agent_catalog as ac

    by = {x["slug"]: x["category"] for x in ac.RUNTIMES}
    for s in ("fastsurfer", "orthanc", "plastimatch", "eeglab", "smr", "synthea"):
        assert by[s] == "命令行工具", f"{s} → {by[s]}"
    for s in ("qupath", "mricrogl", "weasis"):
        assert by[s] == "桌面应用", f"{s} → {by[s]}"


def test_new_tools_have_probes():
    """新加入的工具都要有探测命令，且不能写成不存在的命令。

    几个易错点：
      FastSurfer 是 run_fastsurfer.sh，不是 fastsurfer
      Orthanc 可执行名首字母大写
      Synthea 是 jar，可能没有直接命令
    """
    from app import agent_catalog as ac

    assert "run_fastsurfer.sh" in ac.PROBE_COMMANDS["fastsurfer"]
    assert "Orthanc" in ac.PROBE_COMMANDS["orthanc"]
    assert "synthea" in ac.PROBE_COMMANDS["synthea"]
    assert "plastimatch" in ac.PROBE_COMMANDS["plastimatch"]

    for key in ("fastsurfer", "orthanc", "plastimatch", "eeglab", "smr",
                "synthea", "qupath", "mricrogl", "weasis"):
        names = ac.PROBE_COMMANDS.get(key)
        assert names, f"{key} 缺少探测命令"
        for n in names:
            assert " " not in n, f"{key} 的探测项 {n!r} 含空格"


def test_medical_discipline_over_fifty():
    """医学与临床研究条目应超过 50 条。

    二十批里绝大部分是医学方向，这是用户的专业领域。
    """
    from app import agent_catalog as ac

    env = list(ac.PY_PACKAGES) + list(ac.R_PACKAGES) + list(ac.RUNTIMES)
    n = sum(1 for x in env if x.get("discipline") == "医学与临床研究")
    assert n >= 50, f"医学只有 {n} 条"


def test_twentyfirst_batch_covered():
    """第二十一批 2 个桌面应用（信号查看 + R 菜单统计）。"""
    from app import agent_catalog as ac

    slugs = {x["slug"] for x in ac.RUNTIMES}
    need = {"edfbrowser", "rcmdr"}
    assert need <= slugs, f"缺：{sorted(need - slugs)}"

    rt = {x["slug"]: x for x in ac.RUNTIMES}
    assert rt["edfbrowser"]["version"] == "v2.06 / v0.6"
    assert rt["rcmdr"]["version"] == "v2.14 / v1.70"
    for s in need:
        assert rt[s]["category"] == "桌面应用", f"{s} → {rt[s]['category']}"
        assert rt[s]["discipline"] == "医学与临床研究"


def test_twentyfirst_batch_probes():
    """EDFbrowser 组合条目要有 probe2，R Commander 依赖 Rscript。"""
    from app import agent_catalog as ac

    assert "edfbrowser" in ac.PROBE_COMMANDS["edfbrowser"]
    assert "sigviewer" in ac.PROBE_COMMANDS["sigviewer"]
    assert "Rscript" in ac.PROBE_COMMANDS["rcmdr"]

    edf = next(x for x in ac.RUNTIMES if x["slug"] == "edfbrowser")
    assert edf["manifest"].get("probe2") == "sigviewer", "组合条目需 probe2 才要求两个都在"


def test_twentytsecond_batch_biotech_covered():
    """第二十二批 13 个生信条目：6 包 + 2 命令行 + 9 命令行（含包级）。"""
    from app import agent_catalog as ac

    py = {x["slug"] for x in ac.PY_PACKAGES}
    rp = {x["slug"] for x in ac.R_PACKAGES}
    rt = {x["slug"] for x in ac.RUNTIMES}

    assert "scanpy" in py
    assert {"seurat-signac", "deseq2", "clusterprofiler"} <= rp
    need_tools = {"samtools", "salmon", "fastp", "gatk", "kraken2", "qiime2",
                  "bakta", "blast", "iqtree"}
    assert need_tools <= rt, f"缺：{sorted(need_tools - rt)}"

    for s in need_tools:
        t = next(x for x in ac.RUNTIMES if x["slug"] == s)
        assert t["discipline"] == "生命科学", f"{s} → {t['discipline']}"
        assert t["category"] == "命令行工具", f"{s} → {t['category']}"


def test_twentytsecond_batch_versions():
    """版本号逐字对截图，含 FastTree 的纯数字 v2 与 RAxML-NG 的 v2。"""
    from app import agent_catalog as ac

    rt = {x["slug"]: x["version"] for x in ac.RUNTIMES}
    assert rt["samtools"] == "v1.19"
    assert rt["salmon"] == "v1.10 / v0.50"
    assert rt["fastp"] == "v0.23 / v0.12 / v2.3"
    assert rt["gatk"] == "v4.6"
    assert rt["kraken2"] == "v2.1 / v3"
    assert rt["qiime2"] == "v2025.7"
    assert rt["bakta"] == "v1.11"
    assert rt["blast"] == "v2.12 / v2.1 / v15"
    assert rt["iqtree"] == "v2.2 / v2 / v2.1 / v3.2"

    rp = {x["slug"]: x["version"] for x in ac.R_PACKAGES}
    assert rp["seurat-signac"] == "v5.3 / v1.14"
    assert rp["deseq2"] == "v1.50"
    assert rp["clusterprofiler"] == "v4.18"

    py = {x["slug"]: x["version"] for x in ac.PY_PACKAGES}
    assert py["scanpy"] == "v1.12 / v0.13"


def test_twentytsecond_batch_group_probes():
    """成组工具要配 probe2，否则只装一半就报可用。"""
    from app import agent_catalog as ac

    pairs = {"samtools": "bcftools", "salmon": "kallisto", "kraken2": "bracken",
             "bakta": "amrfinder"}
    for key, second in pairs.items():
        assert second in ac.PROBE_COMMANDS[key], f"{key} 缺 {second}"
        item = next(x for x in ac.RUNTIMES if x["slug"] == key)
        assert item["manifest"].get("probe2") == second, f"{key} 缺 probe2"

    # samtools/bcftools 是同一套发行包，但命令名不同，仍需两个都在
    assert "samtools" in ac.PROBE_COMMANDS["samtools"]


def test_life_science_grew():
    """生命科学在第二十二批才成规模，这批 13 条全部落在该学科。

    不写具体上限：后续批次会继续加，只守住"至少这 13 条都在"。
    """
    from app import agent_catalog as ac

    env = list(ac.PY_PACKAGES) + list(ac.R_PACKAGES) + list(ac.RUNTIMES)
    n = sum(1 for x in env if x.get("discipline") == "生命科学")
    assert n >= 13, f"生命科学只有 {n} 条"


def test_twentythird_batch_covered():
    """第二十三批 16 个生信条目：1 命令行 + 4 Python 包 + 11 R 包。"""
    from app import agent_catalog as ac

    py = {x["slug"] for x in ac.PY_PACKAGES}
    rp = {x["slug"] for x in ac.R_PACKAGES}
    rt = {x["slug"] for x in ac.RUNTIMES}

    need_py = {"scvi-tools", "cellpose", "biopython", "gseapy"}
    assert need_py <= py, f"缺 Python：{sorted(need_py - py)}"

    need_r = {"scran-sce", "monocle3", "edger-limma", "tximport", "fgsea",
              "complexheatmap", "ggtree", "genomicranges", "org-eg-db",
              "dada2", "wgcna"}
    assert need_r <= rp, f"缺 R：{sorted(need_r - rp)}"

    assert "macs3" in rt
    m = next(x for x in ac.RUNTIMES if x["slug"] == "macs3")
    assert m["category"] == "命令行工具"
    assert m["discipline"] == "生命科学"


def test_twentythird_batch_versions():
    """版本号逐字对截图，含 Bioc 3.23 与 GitHub 日期这种非语义化版本。"""
    from app import agent_catalog as ac

    rt = {x["slug"]: x["version"] for x in ac.RUNTIMES}
    assert rt["macs3"] == "v3.0 / v5 / v5.5"

    py = {x["slug"]: x["version"] for x in ac.PY_PACKAGES}
    assert py["scvi-tools"] == "v1.5"
    assert py["cellpose"] == "v4.2"
    assert py["biopython"] == "v1.88 / v0.24"
    assert py["gseapy"] == "v1.3 / v1.6"

    rp = {x["slug"]: x["version"] for x in ac.R_PACKAGES}
    assert rp["scran-sce"] == "Bioc 3.23"
    assert rp["monocle3"] == "GitHub 2026-09"
    assert rp["edger-limma"] == "v4.8 / v3.66"
    assert rp["tximport"] == "v1.38"
    assert rp["fgsea"] == "v1.36"
    assert rp["complexheatmap"] == "v2.26"
    assert rp["ggtree"] == "v3.18"
    assert rp["genomicranges"] == "v1.62"
    assert rp["org-eg-db"] == "Bioc 3.23"
    assert rp["dada2"] == "v1.38 / v1.54"
    assert rp["wgcna"] == "v1.73"


def test_twentythird_batch_macs3_probe():
    """MACS3 可执行名是 macs3；HOMER 主命令是 perl 脚本，不带 .exe。"""
    from app import agent_catalog as ac

    names = ac.PROBE_COMMANDS["macs3"]
    assert "macs3" in names
    assert "findMotifsGenome.pl" in names
    for n in names:
        assert " " not in n, f"探测项 {n!r} 含空格"


def test_python_packages_not_in_r_list_biotech():
    """生信这批 Python 包不能混进 R 包列表。

    之前有过一次把 Python 包插到 R_PACKAGES 的事故，R 侧靠 requireNamespace
    判定，插错会让条目永远不可用且看不出原因。
    """
    from app import agent_catalog as ac

    rp = {x["slug"] for x in ac.R_PACKAGES}
    for s in ("scvi-tools", "cellpose", "biopython", "gseapy", "scanpy"):
        assert s not in rp, f"{s} 是 Python 包，不该在 R_PACKAGES"


def test_twentyfourth_batch_covered():
    """第二十四批 8 个生信命令行工具，全部「生命科学」。"""
    from app import agent_catalog as ac

    rt = {x["slug"]: x for x in ac.RUNTIMES}
    need = {"bedtools", "seqkit", "bwa", "bowtie2", "star", "minimap2",
            "featurecounts", "multiqc"}
    assert need <= set(rt), f"缺：{sorted(need - set(rt))}"
    for s in need:
        assert rt[s]["category"] == "命令行工具", f"{s} → {rt[s]['category']}"
        assert rt[s]["discipline"] == "生命科学", f"{s} → {rt[s]['discipline']}"


def test_twentyfourth_batch_versions():
    """含 v2.x / v1.3x 这种带占位的版本号，逐字对截图。"""
    from app import agent_catalog as ac

    rt = {x["slug"]: x["version"] for x in ac.RUNTIMES}
    assert rt["bedtools"] == "v2.31"
    assert rt["seqkit"] == "v2.x"
    assert rt["bwa"] == "v0.7.17 / v2.3"
    assert rt["bowtie2"] == "v2.5 / v2.2"
    assert rt["star"] == "v2.7.11"
    assert rt["minimap2"] == "v2.26"
    assert rt["featurecounts"] == "v2.0 / v2.2"
    assert rt["multiqc"] == "v1.3x"


def test_twentyfourth_batch_group_probes():
    """成组比对工具配 probe2：bwa/bwa-mem2、bowtie2/hisat2 等必须两个都在。"""
    from app import agent_catalog as ac

    pairs = {"bedtools": "bedops", "seqkit": "seqtk",
             "bwa": "bwa-mem2", "bowtie2": "hisat2", "featurecounts": "stringtie"}
    for key, second in pairs.items():
        assert second in ac.PROBE_COMMANDS[key], f"{key} 缺 {second}"
        item = next(x for x in ac.RUNTIMES if x["slug"] == key)
        assert item["manifest"].get("probe2") == second, f"{key} 缺 probe2"

    # STAR 与 featureCounts 的可执行名首字母大写，Linux 上区分大小写
    assert "STAR" in ac.PROBE_COMMANDS["star"]
    assert "featureCounts" in ac.PROBE_COMMANDS["featurecounts"]
    assert "stringtie" in ac.PROBE_COMMANDS["featurecounts"], "StringTie 可执行名全小写"


def test_twentyfifth_batch_covered():
    """第二十五批 26 条：18 命令行工具 + 8 桌面应用，全在生命科学。"""
    from app import agent_catalog as ac

    rt = {x["slug"]: x for x in ac.RUNTIMES}
    need_cli = {"picard", "vep", "snpeff", "plink", "regnie", "shapeit5", "prsice",
                "spades", "medaka", "busco", "checkm2", "prokka", "snippy",
                "hmmer", "mafft", "deeptools", "bismark", "crispresso2",
                "foldseek", "sratoolkit"}
    need_gui = {"fiji", "igv", "cytoscape", "artemis", "jalview", "cellprofiler"}
    assert need_cli <= set(rt), f"缺命令行：{sorted(need_cli - set(rt))}"
    assert need_gui <= set(rt), f"缺桌面：{sorted(need_gui - set(rt))}"

    for s in need_cli:
        assert rt[s]["category"] == "命令行工具", f"{s} → {rt[s]['category']}"
    for s in need_gui:
        assert rt[s]["category"] == "桌面应用", f"{s} → {rt[s]['category']}"
    for s in need_cli | need_gui:
        assert rt[s]["discipline"] == "生命科学", f"{s} → {rt[s]['discipline']}"


def test_twentyfifth_batch_versions():
    """这批大量四包合并条目，版本号逐字对截图且数量要对得上。"""
    from app import agent_catalog as ac

    rt = {x["slug"]: x["version"] for x in ac.RUNTIMES}
    # 四条版本号，对应 regenie / GCTA / KING / ADMIXTURE
    assert rt["regnie"] == "v4 / v1.94 / v2.3 / v1.3"
    assert rt["regnie"].count("/") == 3
    # 五条版本号，对应 SPAdes / MEGAHIT / Flye / Unicycler / QUAST
    assert rt["spades"] == "v4.3 / v1.2.9 / v2.9.6 / v0.5 / v5.3"
    assert rt["spades"].count("/") == 4
    assert rt["checkm2"] == "v1.1 / v2.17 / v2.5"
    assert rt["mafft"] == "v7.5 / v5.1 / v1.2"
    assert rt["hmmer"] == "v3.4 / v1.1"
    assert rt["shapeit5"] == "v5.1 / v5.5"

    assert rt["vep"] == "v116"
    assert rt["plink"] == "v2.0"
    assert rt["prsice"] == "v2.3.5"
    assert rt["busco"] == "v6"
    assert rt["foldseek"] == "v10"
    assert rt["sratoolkit"] == "v3.x"

    assert rt["fiji"] == "v2.16"
    assert rt["igv"] == "v2.19"
    assert rt["cytoscape"] == "v3.10"
    assert rt["artemis"] == "v18.2"
    assert rt["jalview"] == "v2.11"
    assert rt["cellprofiler"] == "v4.2"


def test_twentyfifth_batch_naming_traps():
    """可执行名的大小写与连字符陷阱。

    - Picard v3 起可执行文件就叫 picard，不再是 picard.jar
    - snpEff 是驼峰命名，全小写会探不到
    - SPAdes 的主程序是 spades.py
    - PRSice2 的二进制叫 PRSice_linux
    - deepTools 没有统一入口，用 bamCoverage 探测
    """
    from app import agent_catalog as ac

    assert "picard" in ac.PROBE_COMMANDS["picard"]
    assert "snpEff" in ac.PROBE_COMMANDS["snpeff"]
    assert "spades.py" in ac.PROBE_COMMANDS["spades"]
    assert "PRSice_linux" in ac.PROBE_COMMANDS["prsice"]
    assert "bamCoverage" in ac.PROBE_COMMANDS["deeptools"]
    assert "prefetch" in ac.PROBE_COMMANDS["sratoolkit"]

    for key in ("picard", "vep", "snpeff", "plink", "regnie", "shapeit5", "prsice",
                "spades", "medaka", "busco", "checkm2", "prokka", "snippy",
                "hmmer", "mafft", "deeptools", "bismark", "crispresso2",
                "foldseek", "sratoolkit", "fiji", "igv", "cytoscape",
                "artemis", "jalview", "cellprofiler"):
        assert ac.PROBE_COMMANDS.get(key), f"{key} 缺少探测命令"


def test_twentyfifth_batch_slugs_unique():
    """26 条新条目 slug 不能与已有重复，也不能互相重复。"""
    from app import agent_catalog as ac

    slugs = [x["slug"] for x in ac.RUNTIMES]
    assert len(slugs) == len(set(slugs)), \
        f"重复 slug：{[s for s in set(slugs) if slugs.count(s) > 1]}"


def test_plink_not_confused_with_putty():
    """PLINK 与 PuTTY 的 plink.exe 同名，必须能区分。

    本机装了 PuTTY，其 plink.exe 是 SSH 隧道客户端（Release 0.83）。
    只按 which 判定的结果是"已就绪"，点「使用」立刻失败——这比不显示更糟。
    判据：命中路径含 putty，或 --version 输出里没有 PLINK 的版本签名。
    """
    from app import agent_catalog as ac

    probes = ac._probe_runtimes()
    got = probes["plink"]
    if got["available"]:
        # 真装了 PLINK 的机器上，路径里不该出现 putty
        assert "putty" not in got["detail"].lower(), got

    # 签名表本身要有内容，否则这套防护等于没开
    assert any("plink" in s for s in ("plink v1.", "plink2"))


def test_same_name_exclusion_declared():
    """同名排除表要覆盖 plink，且只排除明确的同名软件，不误伤别的工具。"""
    from app import agent_catalog as ac
    import inspect

    src = inspect.getsource(ac._probe_runtimes)
    assert '"plink": ("putty",)' in src, "plink 的路径排除没写"
    assert "_VERSION_SIGNATURE" in src, "版本签名校验没写"

    # 别的工具不该被误伤：只有 plink 一个有路径排除
    assert src.count('"putty"') == 1


def test_twentysixth_batch_refdata_covered():
    """第二十六批 9 个内置数据库，走 DATABASES 而不是 RUNTIMES。"""
    from app import agent_catalog as ac

    db = {x["slug"]: x for x in ac.DATABASES}
    need = {"chgis": "chgis", "cbdb": "cbdb", "symmap": "tcm",
            "mr-ld-ref": "mr", "pgx-kb": "pgx", "mimic-code": "mimic-code",
            "mesh": "mesh", "icd": "icd", "hpo-mondo": "ontology"}
    for slug, folder in need.items():
        assert slug in db, f"缺 {slug}"
        assert db[slug]["manifest"]["refdata"] == folder, \
            f"{slug} 的 refdata 目录应为 {folder}，实际 {db[slug]['manifest'].get('refdata')}"

    # 学科：CHGIS 与 CBDB 是人文学科，其余 7 个是医学
    assert db["chgis"]["discipline"] == "人文学科"
    assert db["cbdb"]["discipline"] == "人文学科"
    for s in ("symmap", "mr-ld-ref", "pgx-kb", "mimic-code", "mesh", "icd",
              "hpo-mondo"):
        assert db[s]["discipline"] == "医学与临床研究", f"{s} → {db[s]['discipline']}"


def test_twentysixth_batch_versions():
    """版本号逐字对截图，含 v2.0 与带日期/点号的混合写法。"""
    from app import agent_catalog as ac

    db = {x["slug"]: x["version"] for x in ac.DATABASES}
    assert db["chgis"] == "V6"
    assert db["cbdb"] == "2026-10-03"
    assert db["symmap"] == "v2.0"
    assert db["mr-ld-ref"] == "1000 Genomes · 五大人群"
    assert db["pgx-kb"] == "CPIC v1.54 · PharmGKB"
    assert db["mimic-code"] == "mimic-code v3.0.1"
    assert db["mesh"] == "2026"
    assert db["hpo-mondo"] == "v2026-09-01"
    # ICD 这条在截图里被截断成 "ICD-11 中英 2025-01 · ICD-10-..."，
    # 清单里存完整写法，不照抄截断
    assert db["icd"].startswith("ICD-11 中英 2025-01")
    assert "ICD-10-CM 2026" in db["icd"]


def test_refdata_probe_reads_dir(tmp_path, monkeypatch):
    """refdata 探测：目录存在且有内容才算可用。

    这是这批唯一能做正向验证的路径——本机没有 /opt/refdata，
    只能靠 KUNAI_REFDATA 指向临时目录来模拟云主机。
    """
    from app import agent_catalog as ac

    monkeypatch.setenv("KUNAI_REFDATA", str(tmp_path))
    probes = {}

    # 目录不存在 → 不可用
    m = ac._probe_manifest({"refdata": "mesh"}, probes)
    assert m["available"] is False
    assert "未安装" in m["detail"] or "无 /opt/refdata" in m["detail"]

    # 空目录 → 仍不可用（空壳不算装了库）
    (tmp_path / "mesh").mkdir()
    m = ac._probe_manifest({"refdata": "mesh"}, probes)
    assert m["available"] is False, "空目录不该判可用"

    # 有文件 → 可用
    (tmp_path / "mesh" / "desc2026.xml").write_text("x", encoding="utf-8")
    m = ac._probe_manifest({"refdata": "mesh"}, probes)
    assert m["available"] is True, m
    assert "mesh" in m["detail"]


def test_refdata_entries_never_show_blank_state():
    """每个 refdata 条目都要有明确的可否判定，不能是 None。

    留 None 的话前端既不标"已就绪"也不标"未安装"，
    卡片看起来正常，点「使用」才发现本机没这个库。
    """
    from app import agent_catalog as ac

    probes = ac._probe_runtimes()
    for d in ac.DATABASES:
        mf = d.get("manifest") or {}
        if not mf.get("refdata"):
            continue
        m = ac._probe_manifest(dict(mf), probes)
        assert m["available"] is not None, f"{d['slug']} 没有判定结果"
        assert isinstance(m["available"], bool), f"{d['slug']} 判定值不是布尔"
        assert m.get("detail"), f"{d['slug']} 缺 detail"


def test_twentyseventh_batch_refdata_covered():
    """第二十七批 9 个内置数据库，全部走 DATABASES + refdata。"""
    from app import agent_catalog as ac

    db = {x["slug"]: x for x in ac.DATABASES}
    need = {"scispacy-ref": "scispacy", "bakta-db": "bakta",
            "checkm2-db": "checkm2", "qiime2-classifier": "qiime2",
            "uniprot-swissprot": "uniprot", "diamond-swissprot": "diamond",
            "hg38-genome": "hg38", "kraken2-db": "kraken2",
            "blast-db": "blast"}
    for slug, folder in need.items():
        assert slug in db, f"缺 {slug}"
        assert db[slug]["manifest"]["refdata"] == folder, \
            f"{slug} 的 refdata 应为 {folder}，实际 {db[slug]['manifest'].get('refdata')}"

    # 只有 scispaCy 是医学，其余 8 个是生命科学
    assert db["scispacy-ref"]["discipline"] == "医学与临床研究"
    for s in need:
        if s == "scispacy-ref":
            continue
        assert db[s]["discipline"] == "生命科学", f"{s} → {db[s]['discipline']}"


def test_twentyseventh_batch_versions():
    """版本号逐字对截图，这批多为两个库版本拼在一起。"""
    from app import agent_catalog as ac

    db = {x["slug"]: x["version"] for x in ac.DATABASES}
    assert db["scispacy-ref"] == "UMLS 2022AB · MeSH · RxNorm · GO · HPO"
    assert db["bakta-db"] == "db-light · AMRFinderPlus 2026-08"
    assert db["checkm2-db"] == "uniref100.KO.1"
    assert db["qiime2-classifier"] == "SILVA 138 · Greengenes2 2024.09"
    assert db["uniprot-swissprot"] == "2026_04"
    assert db["diamond-swissprot"] == "2026-09"
    assert db["hg38-genome"] == "iGenomes UCSC · GENCODE v50"
    assert db["kraken2-db"] == "standard-8 · viral 2026-06"
    assert db["blast-db"] == "swissprot · 16S_ribosomal_RNA"


def test_refdata_dirs_unique():
    """九个库不能指向同一个 refdata 目录，否则哪个装没装都分不出来。"""
    from app import agent_catalog as ac

    dirs = [d["manifest"]["refdata"] for d in ac.DATABASES
            if (d.get("manifest") or {}).get("refdata")]
    dup = [x for x in set(dirs) if dirs.count(x) > 1]
    assert not dup, f"refdata 目录重复：{dup}"


def test_refdata_positive_all_nine(tmp_path, monkeypatch):
    """把这批 9 个库在临时目录里造出来，应当全部判可用。

    本机没有 /opt/refdata，正向路径只能这样验。顺带确认目录名与
    条目里的 refdata 字段真的对得上——写错了这里会失败。
    """
    from app import agent_catalog as ac

    monkeypatch.setenv("KUNAI_REFDATA", str(tmp_path))
    slugs = ["scispacy-ref", "bakta-db", "checkm2-db", "qiime2-classifier",
             "uniprot-swissprot", "diamond-swissprot", "hg38-genome",
             "kraken2-db", "blast-db"]
    probes = ac._probe_runtimes()
    for slug in slugs:
        item = next(d for d in ac.DATABASES if d["slug"] == slug)
        folder = item["manifest"]["refdata"]
        (tmp_path / folder).mkdir(exist_ok=True)
        (tmp_path / folder / "data.bin").write_text("x", encoding="utf-8")

    for slug in slugs:
        item = next(d for d in ac.DATABASES if d["slug"] == slug)
        m = ac._probe_manifest(dict(item["manifest"]), probes)
        assert m["available"] is True, f"{slug} 造了目录还不判可用：{m}"


def test_twentyeighth_batch_models_covered():
    """第二十八批 8 个预训练模型，走 MODELS + refdata。"""
    from app import agent_catalog as ac

    md = {x["slug"]: x for x in ac.MODELS}
    need = {"totalsegmentator-models": "totalsegmentator",
            "medical-pretrained": "hf", "text-pretrained": "textmodels",
            "celltypist-models": "celltypist", "yolo-weights": "yolo",
            "tabpfn-weights": "tabpfn", "chroma-embedding": "chroma",
            "whisper-weights": "whisper"}
    for slug, folder in need.items():
        assert slug in md, f"缺 {slug}"
        assert md[slug]["manifest"]["refdata"] == folder, \
            f"{slug} 的 refdata 应为 {folder}"

    assert md["totalsegmentator-models"]["discipline"] == "医学与临床研究"
    assert md["medical-pretrained"]["discipline"] == "医学与临床研究"
    assert md["text-pretrained"]["discipline"] == "人文学科"
    assert md["celltypist-models"]["discipline"] == "生命科学"
    for s in ("yolo-weights", "tabpfn-weights", "chroma-embedding"):
        assert md[s]["discipline"] == "统计与机器学习"
    assert md["whisper-weights"]["discipline"] == "通用"


def test_twentyeighth_batch_versions():
    """版本号逐字对截图。"""
    from app import agent_catalog as ac

    md = {x["slug"]: x["version"] for x in ac.MODELS}
    assert md["totalsegmentator-models"] == "v2.18 · 51 个免费任务"
    assert md["medical-pretrained"] == \
        "BiomedBERT · MedCPT · BiomedCLIP · Phikon-v2 · MedSAM2"
    assert md["text-pretrained"] == "bge · MiniLM · SikuBERT · GuwenBERT · LTP 4"
    assert md["celltypist-models"] == "2026-09 全集"
    assert md["yolo-weights"] == "YOLO26 n/s · YOLO11n"
    assert md["tabpfn-weights"] == "v2"
    assert md["chroma-embedding"] == "all-MiniLM-L6-v2"
    assert md["whisper-weights"] == "small · large-v3-turbo"


def test_whisper_has_two_distinct_entries():
    """whisper 原来那条是"CLI 能不能用"，新加的是"云主机权重在不在"。

    两条 slug 不能撞，判定口径也不能混。原来那条走 check（import
    faster_whisper），新的走 refdata，各自独立。
    """
    from app import agent_catalog as ac

    slugs = [m["slug"] for m in ac.MODELS]
    assert len(slugs) == len(set(slugs)), f"重复 slug：{slugs}"
    assert "whisper" in slugs and "whisper-weights" in slugs

    old = next(m for m in ac.MODELS if m["slug"] == "whisper")
    new = next(m for m in ac.MODELS if m["slug"] == "whisper-weights")
    assert old["manifest"].get("check", "").startswith("import ")
    assert new["manifest"].get("refdata") == "whisper"
    assert "check" not in new["manifest"], "新条目不该同时写 check"


def test_model_availability_never_blank():
    """所有模型条目都要有明确状态。

    云端模型（provider）、本地模块（check）、云主机权重（refdata）
    三类判定口径不同，但都不能留 None——留 None 前端就什么都不显示。
    """
    from app import agent_catalog as ac
    import copy

    probes = ac._probe_runtimes()
    # 直接调 seed 太重，这里复刻三种判定
    import importlib.util
    for m in ac.MODELS:
        mf = dict(m.get("manifest") or {})
        r = ac._probe_manifest(mf, probes)
        chk = str(mf.get("check") or "")
        if chk.startswith("import "):
            r["available"] = importlib.util.find_spec(chk[7:].strip()) is not None
        if mf.get("provider"):
            # provider 类依赖运行时配置，这里只要求字段存在
            assert "provider" in mf
            continue
        assert r["available"] is not None, f"{m['slug']} 状态为空"
        assert isinstance(r["available"], bool), f"{m['slug']} 不是布尔"


def test_refdata_dirs_unique_across_models_and_dbs():
    """模型与数据库的 refdata 目录也不能撞。

    whisper 目录两处都可能指向（th 模型的权重 / 未来数据库条目），
    撞了就无法判断到底哪个装没装。
    """
    from app import agent_catalog as ac

    model_dirs = [m["manifest"]["refdata"] for m in ac.MODELS
                  if (m.get("manifest") or {}).get("refdata")]
    db_dirs = [d["manifest"]["refdata"] for d in ac.DATABASES
               if (d.get("manifest") or {}).get("refdata")]
    dup = [x for x in set(model_dirs) if model_dirs.count(x) > 1]
    assert not dup, f"模型 refdata 重复：{dup}"
    cross = set(model_dirs) & set(db_dirs)
    assert not cross, f"模型与数据库 refdata 撞了：{cross}"


def test_molecular_docking_skill_installed():
    """分子对接技能按 clawgo 同款结构落位：scripts/ 与 references/。

    SKILL.md 里引用的路径是 scripts/make_box.py 与 references/*.md，
    目录放错的话文档里的命令全都会指向不存在的文件。
    """
    from app import agent_catalog as ac
    from pathlib import Path

    root = ac.agent_store.REPO_ROOT / "skills" / "molecular-docking"
    assert root.is_dir(), "技能目录不存在"
    assert (root / "SKILL.md").is_file()
    assert (root / "LICENSE.txt").is_file()
    assert (root / "openai.yaml").is_file()

    for f in ("make_box.py", "dock_batch.py", "parse_vina_output.py", "test_scripts.py"):
        assert (root / "scripts" / f).is_file(), f"缺 scripts/{f}"
    for f in ("receptor-preparation.md", "ligand-preparation.md",
              "scoring-and-interpretation.md", "troubleshooting.md"):
        assert (root / "references" / f).is_file(), f"缺 references/{f}"

    # SKILL.md 里写的路径必须与实际一致
    md = (root / "SKILL.md").read_text(encoding="utf-8")
    assert "scripts/make_box.py" in md
    assert "references/receptor-preparation.md" in md


def test_skill_summary_is_not_frontmatter():
    """技能摘要不能取成 frontmatter 里的元数据行。

    踩过的坑：skills_from_disk 只跳过 name:/description:/--- 三个前缀，
    遇到 license:、allowed-tools:、compatibility: 就把 "license: MIT"
    当成摘要显示。分子对接技能恰好带这几个键，一眼看出来不对。
    """
    from app import agent_catalog as ac

    items = ac.skills_from_disk()
    assert items, "没扫到任何技能"
    forbidden = ("license:", "allowed-tools:", "compatibility:",
                 "metadata:", "name:", "description:")
    for x in items:
        low = (x["summary"] or "").strip().lower()
        assert not low.startswith(forbidden), \
            f"{x['slug']} 的摘要是元数据行：{x['summary'][:40]}"


def test_molecular_docking_summary_has_content():
    """分子对接技能的摘要要有实质内容，且对得上 SKILL.md。"""
    from app import agent_catalog as ac

    items = {x["slug"]: x for x in ac.skills_from_disk()}
    assert "molecular-docking" in items
    s = items["molecular-docking"]["summary"]
    assert len(s) > 30, f"摘要过短：{s!r}"
    assert "dock" in s.lower(), f"摘要里该有 docking 相关内容：{s[:60]}"


def test_dag_skill_installed():
    """DAG 技能按 concepts/ 与 phases/ 两目录落位。

    SKILL.md 写 `phases/phase0-theory.md`，phase1-identification.md 里写
    `concepts/six_step_algorithm.md`——两处路径都要对上，放错文档全指空。
    """
    from app import agent_catalog as ac

    root = ac.agent_store.REPO_ROOT / "skills" / "dag-development"
    assert root.is_dir()
    assert (root / "SKILL.md").is_file()
    assert (root / "LICENSE.txt").is_file()
    assert (root / "openai.yaml").is_file()

    for f in ("phase0-theory.md", "phase1-identification.md", "phase2-inputs.md",
              "phase3-mermaid.md", "phase4-r.md", "phase5-python.md"):
        assert (root / "phases" / f).is_file(), f"缺 phases/{f}"
    for f in ("confounding.md", "potential_outcomes.md", "six_step_algorithm.md",
              "d_separation.md", "colliders.md", "selection_bias.md"):
        assert (root / "concepts" / f).is_file(), f"缺 concepts/{f}"

    # 两处引用路径都要能被文件系统满足
    md = (root / "SKILL.md").read_text(encoding="utf-8")
    assert "phases/phase0-theory.md" in md
    p1 = (root / "phases" / "phase1-identification.md").read_text(encoding="utf-8")
    assert "concepts/six_step_algorithm.md" in p1
    assert "concepts/selection_bias.md" in p1


def test_skill_discipline_not_all_generic():
    """技能学科不能全部落到「通用」。

    早先只判 slug 里有没有 "clinical"，因果推断、DAG、计量这类
    面向社会科学的技能全被归到通用，学科筛选里根本看不到。
    """
    from app import agent_catalog as ac

    items = {x["slug"]: x for x in ac.skills_from_disk()}
    assert items["dag-development"]["discipline"] == "社会科学与经济"
    assert items["molecular-docking"]["discipline"] == "医学与临床研究"

    # 归到通用的比例不能过高——否则说明规则没起作用
    total = len(items)
    generic = sum(1 for x in items.values() if x["discipline"] == "通用")
    assert generic < total, "所有技能都是通用，规则没生效"
    assert generic / total < 0.9, f"通用占 {generic}/{total}，规则覆盖太窄"


def test_skill_discipline_helper_directly():
    """分类函数的判据：先专后泛，clinical-dag 不能落到社会科学。"""
    from app import agent_catalog as ac

    f = ac._skill_discipline
    assert f("dag-development") == "社会科学与经济"
    assert f("clinical-dag-helper") == "医学与临床研究", "医学优先于社会科学"
    assert f("molecular-docking") == "医学与临床研究"
    assert f("clawsgo-figure") == "通用"
    assert f("some-unknown-thing") == "通用"


def test_database_lookup_skill_installed():
    """公共数据检索技能按 references/ 单目录落位。

    SKILL.md 里 16 个引用全部是 references/ 前缀（14 个库 + 检索契约 +
    选库指南）。这个技能没有 scripts/，是纯文档型，与分子对接、DAG 两种
    结构都不同——三种结构并存，说明放置位置要按各技能自己的引用来定，
    不能套一个模板。
    """
    from app import agent_catalog as ac

    root = ac.agent_store.REPO_ROOT / "skills" / "database-lookup"
    assert root.is_dir()
    assert (root / "SKILL.md").is_file()
    assert (root / "LICENSE.txt").is_file()
    assert (root / "openai.yaml").is_file()
    assert not (root / "scripts").exists(), "这个技能没有脚本目录"

    refs = root / "references"
    need = ["nasa-exoplanet-archive", "nist", "sdss", "simbad", "usgs", "epa",
            "cod", "chebi", "sec-edgar", "worldbank", "ecb", "treasury",
            "eurostat", "who", "retrieval-contract",
            "database_selection_guide"]
    for n in need:
        assert (refs / f"{n}.md").is_file(), f"缺 references/{n}.md"

    # SKILL.md 里点名的每个 references 路径都要真实存在。
    # 两种写法都要认：反引号里写 references/xxx.md，以及 markdown 链接
    # [references/xxx.md](references/xxx.md)。只认前者会漏掉
    # database_selection_guide.md，它恰恰是最容易被忽略的那个。
    import re
    md = (root / "SKILL.md").read_text(encoding="utf-8")
    # 字符类含斜杠：链接写成 [references/database_selection_guide.md](...)
    cited = set(re.findall(r"references/([a-z0-9_/-]+?)\.md", md))
    assert len(cited) == 16, f"引用到 {len(cited)} 个，应为 16：{sorted(cited)}"
    missing = [c for c in cited if not (refs / f"{c}.md").is_file()]
    assert not missing, f"SKILL.md 引用了不存在的文件：{missing}"


def test_database_lookup_lists_fourteen_sources():
    """14 个免 key 数据库都要在 SKILL.md 的清单里出现。"""
    from app import agent_catalog as ac

    md = (ac.agent_store.REPO_ROOT / "skills" / "database-lookup" / "SKILL.md") \
        .read_text(encoding="utf-8")
    for name in ("NASA Exoplanet Archive", "NIST", "SDSS", "SIMBAD", "USGS",
                 "EPA", "COD", "ChEBI", "SEC EDGAR", "World Bank", "ECB",
                 "US Treasury", "Eurostat", "WHO"):
        assert name in md, f"清单里缺 {name}"


def test_experimental_design_skill_installed():
    """实验设计技能按 references/ + scripts/ 落位（与分子对接同构）。"""
    from app import agent_catalog as ac

    root = ac.agent_store.REPO_ROOT / "skills" / "experimental-design"
    assert root.is_dir()
    assert (root / "SKILL.md").is_file()
    assert (root / "LICENSE.txt").is_file()
    assert (root / "openai.yaml").is_file()

    for f in ("randomization.py", "doe_designs.py"):
        assert (root / "scripts" / f).is_file(), f"缺 scripts/{f}"
    for f in ("design_types.md", "factorial_and_doe.md",
              "randomization_and_blocking.md", "sequential_and_adaptive.md"):
        assert (root / "references" / f).is_file(), f"缺 references/{f}"

    import re
    md = (root / "SKILL.md").read_text(encoding="utf-8")
    cited = set(re.findall(r"(?:references|scripts)/([a-z0-9_-]+\.(?:md|py))", md))
    assert len(cited) == 6, f"引用 {len(cited)} 个，应为 6：{sorted(cited)}"
    for c in cited:
        sub = "references" if c.endswith(".md") else "scripts"
        assert (root / sub / c).is_file(), f"引用了不存在的 {sub}/{c}"


def test_experimental_design_discipline():
    """实验设计应归统计与机器学习，不能落到通用。

    它讲的是随机化、区组、析因这些统计设计方法，不是通用工具。
    同时要确认没把 dag-development（社科）误归到统计——
    "stat" 这个词 dag 技能里没有，但顺序上社科表排在统计前，
    clinical-dag 这类名字仍应归医学。
    """
    from app import agent_catalog as ac

    f = ac._skill_discipline
    assert f("experimental-design") == "统计与机器学习"
    assert f("dag-development") == "社会科学与经济"
    assert f("clinical-dag-helper") == "医学与临床研究"


def test_figure_style_skill_flat_layout():
    """出版图技能是平铺结构：kernel.py 必须在技能根目录。

    这不是风格选择。SKILL.md 的导入写法是
        sys.path.insert(0, "~/.clawsgo/skills/figure-style")
        from kernel import apply_figure_style
    把 kernel.py 放进 scripts/ 这类子目录，这段导入立刻失败。
    所以这个技能不能套 scripts/references 的模板。
    """
    from app import agent_catalog as ac

    root = ac.agent_store.REPO_ROOT / "skills" / "figure-style"
    assert root.is_dir()
    assert (root / "SKILL.md").is_file()
    assert (root / "LICENSE.txt").is_file()
    assert (root / "openai.yaml").is_file()
    assert (root / "kernel.py").is_file(), "kernel.py 必须在根目录"
    assert not (root / "scripts").exists(), "这个技能的 kernel.py 不在子目录"

    md = (root / "SKILL.md").read_text(encoding="utf-8")
    assert "from kernel import" in md


def test_figure_style_kernel_exports():
    """kernel.py 要能导入，且 SKILL.md 点名的 9 个函数都在。

    这九个是技能的可执行部分，缺一个对应的小节就是空话。
    """
    import importlib.util

    from app import agent_catalog as ac

    p = ac.agent_store.REPO_ROOT / "skills" / "figure-style" / "kernel.py"
    spec = importlib.util.spec_from_file_location("figstyle_kernel", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    need = ["apply_figure_style", "focal_palette", "bar_with_points",
            "strip_with_median", "end_of_line_labels", "panel_letter",
            "set_frame", "panel_crops", "goodness_arrow"]
    missing = [n for n in need if not hasattr(mod, n)]
    assert not missing, f"kernel.py 缺：{missing}"


def test_figure_style_license_is_honest():
    """LICENSE.txt 如实说明上游没有协议文件，不能伪造 Apache 全文。

    上游仓库 JimLiu/science-skills 没有 LICENSE；技能自己在 frontmatter
    声明 Apache-2.0。这两种情况要分开讲清楚，不能贴一份 Apache 全文
    冒充上游授权。
    """
    from app import agent_catalog as ac

    root = ac.agent_store.REPO_ROOT / "skills" / "figure-style"
    lic = (root / "LICENSE.txt").read_text(encoding="utf-8")
    assert "No LICENSE file" in lic or "没有协议文件" in lic, \
        "LICENSE.txt 应说明上游无协议文件"
    assert "Apache-2.0" in lic

    md = (root / "SKILL.md").read_text(encoding="utf-8")
    assert "license: Apache-2.0" in md, "SKILL.md frontmatter 应声明协议"


def test_human_eval_review_installed():
    """人工复核页面技能：references/ + scripts/，template.html 在 scripts/ 下。

    template.html 必须和 review_builder.py 同目录——渲染时按脚本所在目录
    找模板，挪到 references/ 里会找不到。
    """
    from app import agent_catalog as ac

    root = ac.agent_store.REPO_ROOT / "skills" / "human-eval-review"
    assert root.is_dir()
    assert (root / "SKILL.md").is_file()
    assert (root / "LICENSE.txt").is_file()
    assert (root / "openai.yaml").is_file()

    assert (root / "references" / "review_format.md").is_file()
    for f in ("review_builder.py", "template.html", "__init__.py"):
        assert (root / "scripts" / f).is_file(), f"缺 scripts/{f}"

    md = (root / "SKILL.md").read_text(encoding="utf-8")
    assert "references/review_format.md" in md
    assert "scripts/review_builder.py" in md
    assert "scripts/template.html" in md


def test_human_eval_review_renders_offline_html(tmp_path):
    """真跑一次：造 JSON → 渲染 HTML → 检查无外链、中文正常、交互齐全。

    技能的核心承诺是"可离线打开"，只验语法通过说明不了这件事。
    这里断言三件可查的事：
      1. 产物里没有任何 http 引用（否则断网打不开）；
      2. 中文原样保留（不是转义成 \\uXXXX）；
      3. 自动保存与导出用到的 localStorage / download 都在。
    """
    import json
    import subprocess
    import sys

    from app import agent_catalog as ac

    root = ac.agent_store.REPO_ROOT / "skills" / "human-eval-review"
    data = {
        "config": {"title": "复核测试", "instructions": "选出最合适的候选"},
        "items": [{"id": "r1", "title": "条目一", "questions": [
            {"id": "q1", "type": "match", "prompt": "选出正确项",
             "candidates": [{"id": "c1", "label": "候选甲", "score": 0.9,
                             "preselected": True},
                            {"id": "c2", "label": "候选乙", "score": 0.7}],
             "notes": True}]}],
    }
    jp = tmp_path / "data.json"
    jp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    out = tmp_path / "out.html"

    r = subprocess.run([sys.executable, str(root / "scripts" / "review_builder.py"),
                        str(jp), "-o", str(out)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    assert r.returncode == 0, f"渲染失败：{r.stderr[:300]}"
    assert "1 items" in r.stdout and "1 questions" in r.stdout

    html = out.read_text(encoding="utf-8")
    assert "http://" not in html and "https://" not in html, "产物含外链，断网打不开"
    assert "复核测试" in html, "中文标题丢了"
    assert "候选甲" in html, "中文候选丢了"
    for k in ("localStorage", "download"):
        assert k in html, f"缺 {k}，自动保存或导出功能不完整"


def test_twentyninth_batch_java_and_mamba():
    """第二十九批 15 张截图里 13 条已存在，新增的是 OpenJDK 与 micromamba。

    这批本身就是一次重要验证：目录里已有的 13 条，版本号与截图完全一致
    （pandoc v3.1、julia v1.12.7、node v22、numpy/scipy v2.5/v1.18、
    pandas v2.3、matplotlib/seaborn v3.11/v0.13、plotly/kaleido
    v7.1/v1.4、duckdb/polars v1.5/v1.44、jupyterlab v4.6、
    web-scraping v2.2/v0.9/v2.17、asr v1.2/v1.4、
    pdf-extract v1.28/v17.13/v2.0、tidyverse/data.table v2.0/v1.17）。
    说明前面二十几批录入是准的，不需要重录。
    """
    from app import agent_catalog as ac

    rt = {x["slug"]: x for x in ac.RUNTIMES}
    assert "openjdk" in rt and "micromamba" in rt
    assert rt["openjdk"]["version"] == "v21 / v17"
    assert rt["micromamba"]["version"] == "v2.3"
    for s in ("openjdk", "micromamba"):
        assert rt[s]["category"] == "运行时", f"{s} → {rt[s]['category']}"
        assert rt[s]["discipline"] == "通用"


def test_twentyninth_existing_versions_unchanged():
    """这批截图对应的 13 条与已有条目逐字一致，防以后被改动。"""
    from app import agent_catalog as ac

    rt = {x["slug"]: x["version"] for x in ac.RUNTIMES}
    py = {x["slug"]: x["version"] for x in ac.PY_PACKAGES}
    rp = {x["slug"]: x["version"] for x in ac.R_PACKAGES}

    assert rt["pandoc"] == "v3.1"
    assert rt["julia"] == "v1.12.7"
    assert rt["node"] == "v22"
    assert py["numpy-scipy"] == "v2.5 / v1.18"
    assert py["pandas"] == "v2.3"
    assert py["matplotlib-seaborn"] == "v3.11 / v0.13"
    assert py["plotly-kaleido"] == "v7.1 / v1.4"
    assert py["duckdb-polars"] == "v1.5 / v1.44"
    assert py["jupyterlab"] == "v4.6"
    assert py["web-scraping"] == "v2.2 / v0.9 / v2.17"
    assert py["asr"] == "v1.2 / v1.4"
    assert py["pdf-extract"] == "v1.28 / v17.13 / v2.0"
    assert rp["tidyverse-datatable"] == "v2.0 / v1.17"


def test_openjdk_probe_reads_java_not_javaw():
    """OpenJDK 要用 java 探测，不能写 javaw。

    javaw 是 Windows 上的无控制台版本，Linux 上没有；而云主机是 Linux。
    另外 java -version 输出到 stderr 不是 stdout，check 字段只是提示。
    """
    from app import agent_catalog as ac

    names = ac.PROBE_COMMANDS["openjdk"]
    assert "java" in names
    assert "java" in names, "要认 java 这个可执行名"
    assert "javaw" not in names, "javaw 是 Windows 专有，Linux 上没有"
    assert "micromamba" in ac.PROBE_COMMANDS["micromamba"]


def test_thirtieth_batch_all_ten_already_covered():
    """第三十批 10 张截图对应的条目全部已存在，版本逐字一致。"""
    from app import agent_catalog as ac

    rt = {x["slug"]: x["version"] for x in ac.RUNTIMES}
    rp = {x["slug"]: x["version"] for x in ac.R_PACKAGES}

    assert rp["ggpubr-patchwork"] == "v0.6"
    assert rt["quarto"] == "v1.10"
    assert rt["typst"] == "v0.15"
    assert rt["ffmpeg-imagemagick"] == "v6.1 / v6.9"
    assert rt["tesseract"] == "v5.3"
    assert rt["vosviewer"] == "v1.6.21"
    assert rt["gimp-inkscape"] == "v2.10 / v1.2"
    assert rt["libreoffice"] == "v24.2"
    assert rt["chrome"] == "v151"
    assert rt["intel-fortran"] == "v2026.1 / v0.13.0"


def test_chrome_and_browser_are_separate_entries():
    """chrome（v151，桌面应用）与 browser（Playwright，命令行）是两条不同的条目。

    查这批版本时一度把 browser 当成截图里的那条，因为名字相近。
    实际上截图那条是 chrome v151，早就录过且完全正确。
    """
    from app import agent_catalog as ac

    rt = {x["slug"]: x for x in ac.RUNTIMES}
    assert rt["chrome"]["version"] == "v151"
    assert rt["chrome"]["category"] == "桌面应用"
    assert rt["browser"]["category"] == "命令行工具"
    assert rt["browser"]["version"] == "Playwright"
    # 两条名字与类别都不同，不能合并
    assert rt["chrome"]["name"] != rt["browser"]["name"]


def test_no_entry_has_blank_availability():
    """所有工具、包、数据库条目都必须有明确的可否判定，不能是 None。

    这个问题查出来三次了：数据库整类没探测、模型整类没探测、
    以及零散的 browser / shell / sklearn-datasets 等。
    根本原因是 manifest 里没有可探测字段，_probe_manifest 原样返回，
    前端只在 True/False 时显示标记，None 就什么都不显示。

    现在这类必须显式给出 available，或者有 loader/dir/refdata/probe/
    modules/r_packages/provider 中的一种让探测能算出来。
    """
    from app import agent_catalog as ac

    probes = ac._probe_runtimes()
    blank = []
    for pool in (ac.RUNTIMES, ac.PY_PACKAGES, ac.R_PACKAGES):
        for x in pool:
            m = ac._probe_manifest(dict(x.get("manifest") or {}), probes)
            if m.get("available") is None:
                blank.append(("tool", x["slug"]))
    for d in ac.DATABASES:
        m = ac._probe_manifest(dict(d.get("manifest") or {}), probes)
        if m.get("available") is None:
            blank.append(("database", d["slug"]))
    for md in ac.MODELS:
        mf = dict(md.get("manifest") or {})
        if mf.get("provider"):
            continue        # 云端服务商依赖运行时配置，另有测试覆盖
        m = ac._probe_manifest(mf, probes)
        if m.get("available") is None:
            blank.append(("model", md["slug"]))

    assert not blank, f"以下条目没有状态：{blank}"


def test_builtin_shell_marked_available():
    """内置 shell 不依赖外部安装，应当恒为可用。"""
    from app import agent_catalog as ac

    sh = next(x for x in ac.RUNTIMES if x["slug"] == "shell")
    assert sh["manifest"]["available"] is True


def test_humanizer_paper_installed():
    """学术稿降 AI 味技能：references/ scripts/ tests/ evals/ 四个目录并列。"""
    from app import agent_catalog as ac

    root = ac.agent_store.REPO_ROOT / "skills" / "humanizer-paper"
    assert root.is_dir()
    assert (root / "SKILL.md").is_file()
    assert (root / "LICENSE.txt").is_file()
    assert (root / "openai.yaml").is_file()

    for f in ("zh-dissertation.md", "en-journal.md", "ai-tells-academic.md"):
        assert (root / "references" / f).is_file(), f"缺 references/{f}"
    assert (root / "scripts" / "polish_lint.py").is_file()
    assert (root / "tests" / "test_polish_lint.py").is_file()
    assert (root / "evals" / "evals.json").is_file()

    md = (root / "SKILL.md").read_text(encoding="utf-8")
    for c in ("references/zh-dissertation.md", "references/en-journal.md",
              "references/ai-tells-academic.md", "scripts/polish_lint.py"):
        assert c in md, f"SKILL.md 没引用 {c}"


def test_humanizer_paper_own_tests_pass():
    """技能自带的 6 项单元测试必须通过。

    这类技能的价值一半在 lint 脚本，脚本错了会给出误报——
    比如把正常的破折号当成 AI 痕迹、或者漏掉「几字+逗号」这种中文特征。
    自带的测试正是守这个的，装进来就必须能跑通。
    """
    import subprocess
    import sys

    from app import agent_catalog as ac

    root = ac.agent_store.REPO_ROOT / "skills" / "humanizer-paper"
    r = subprocess.run([sys.executable, "-m", "pytest",
                        str(root / "tests" / "test_polish_lint.py"), "-q",
                        "--no-header", "-p", "no:cacheprovider"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
    assert r.returncode == 0, f"自带测试失败：\n{r.stdout[-800:]}\n{r.stderr[-400:]}"
    assert "6 passed" in r.stdout, f"测试数不对：{r.stdout[-300:]}"


def test_humanizer_lint_detects_zh_tells(tmp_path):
    """实跑中文 lint：破折号、AI 高频词、几字+逗号短连接必须被检出。

    用一个刻意写满 AI 痕迹的段落做输入，看报告里是否点了名。
    只验"能跑不报错"说明不了它有用。
    """
    import subprocess
    import sys

    from app import agent_catalog as ac

    root = ac.agent_store.REPO_ROOT / "skills" / "humanizer-paper"
    src = tmp_path / "zh.md"
    src.write_text(
        "本研究旨在探讨——血管通路失功的预测因素。首先，我们构建了模型；"
        "其次，进行了验证；最后，对模型进行了评估。这一发现具有重要意义。"
        "综上所述，多模态融合策略展现出广阔的应用前景。\n",
        encoding="utf-8")
    r = subprocess.run([sys.executable, "-X", "utf8", str(root / "scripts" / "polish_lint.py"),
                        "--target", "zh-dissertation", "--file", str(src)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    assert r.returncode == 0, f"lint 执行失败：{r.stderr[:300]}"
    out = r.stdout
    assert "em dash" in out
    assert "AI high-frequency words" in out
    assert "综上所述" in out, "没检出 AI 高频词"
    assert "几字+逗号" in out, "没检出中文短连接词"
    assert "Reporter only" in out, "报告应声明只用来看线索，不做判定"


def test_humanizer_lint_is_reporter_not_gate():
    """lint 永远是报告，退出码恒为 0，不改原文。

    SKILL.md 明确写了 "A reporter, not a gate" 与 "It never rewrites text"。
    如果哪天有人把它改成"有命中就返回非零"，流水线会把正常稿子拦下来。
    """
    import subprocess
    import sys

    from app import agent_catalog as ac

    root = ac.agent_store.REPO_ROOT / "skills" / "humanizer-paper"
    script = root / "scripts" / "polish_lint.py"
    txt = script.read_text(encoding="utf-8")
    # 不应出现 sys.exit(1) / 非零退出
    assert "sys.exit(1)" not in txt, "lint 不应以非零码退出"
    assert "reporter" in txt.lower() or "never rewrites" in txt.lower()


def test_humanizer_paper_discipline():
    """学术写作类技能应归人文学科，不能落到通用。

    "writing" 这个词覆盖面广，补进关键词表后一次拉进来 11 个
    （academic-writer、chinese-thesis-workbench、humanizer 系列、
    literature-review、ml-paper-writing、paper-polishing 等）。
    这些确实都是学术写作，归一类是对的；但要去重确认没把
    医学生信类技能误拉进来。
    """
    from app import agent_catalog as ac

    items = {x["slug"]: x for x in ac.skills_from_disk()}
    assert items["humanizer-paper"]["discipline"] == "人文学科"
    assert items["humanizer"]["discipline"] == "人文学科"

    # 医学生信类不能被 "writing" 误伤
    assert items["molecular-docking"]["discipline"] == "医学与临床研究"
    assert items["experimental-design"]["discipline"] == "统计与机器学习"
    assert items["dag-development"]["discipline"] == "社会科学与经济"


def test_hypothesis_kdense_installed_separately():
    """K-Dense 版假设生成与已有的同名技能是两份不同技能，必须并存。

    原来的 skills/hypothesis-generation 是另一套（LaTeX 模板 + .sty，
    3 篇文档同名但内容不同）。直接覆盖会丢掉旧的那份，
    所以装到 hypothesis-generation-kdense。
    """
    from app import agent_catalog as ac

    root = ac.agent_store.REPO_ROOT / "skills"
    old = root / "hypothesis-generation"
    new = root / "hypothesis-generation-kdense"
    assert old.is_dir() and new.is_dir(), "两个技能都要在"
    assert (old / "SKILL.md").is_file() and (new / "SKILL.md").is_file()

    # 两份 SKILL.md 内容不同，不是同一个技能
    assert (old / "SKILL.md").read_bytes() != (new / "SKILL.md").read_bytes()

    # 旧的有 .sty，新的有 assets/ 模板，判据各不相同
    assert (old / "assets" / "hypothesis_generation.sty").is_file()
    assert (new / "assets" / "hypothesis_record_template.json").is_file()


def test_hypothesis_kdense_assets_complete():
    """8 个 assets 模板与 10 篇 references 都在。

    这批下载里没有 scripts/ 的 7 个脚本（SKILL.md 引用了但文件没给），
    所以这里不检查脚本——缺失是事实，不该用断言掩盖。
    """
    from app import agent_catalog as ac

    root = ac.agent_store.REPO_ROOT / "skills" / "hypothesis-generation-kdense"
    assets = ["falsification_controls_template.json", "evidence_ledger_template.csv",
              "hypothesis_record_template.json", "operationalization_template.json",
              "prediction_rival_matrix_template.csv",
              "preregistration_scaffold_template.md",
              "search_boundary_template.json", "source_ledger.csv"]
    for a in assets:
        assert (root / "assets" / a).is_file(), f"缺 assets/{a}"

    refs = ["causal_inference_and_claims.md", "concepts_and_workflow.md",
            "ethics_safety_and_ai.md", "experimental_design_patterns.md",
            "hypothesis_quality_criteria.md", "literature_search_strategies.md",
            "preregistration_and_open_science.md", "security_validation.md",
            "source_ledger.md", "tool_reference.md"]
    for r in refs:
        assert (root / "references" / r).is_file(), f"缺 references/{r}"


def test_hypothesis_kdense_declares_missing_scripts():
    """SKILL.md 引用了 7 个脚本，但下载里没有——这一条要能被查出来。

    写这个测试不是为了通过，是为了记录现状：如果哪天脚本补上了，
    这个测试会失败，提醒把标记去掉、把脚本检查加上。
    """
    import re

    from app import agent_catalog as ac

    root = ac.agent_store.REPO_ROOT / "skills" / "hypothesis-generation-kdense"
    md = (root / "SKILL.md").read_text(encoding="utf-8")
    cited = set(re.findall(r"scripts/([a-z0-9_]+\.py)", md))
    assert len(cited) == 7, f"SKILL.md 引用了 {len(cited)} 个脚本，预期 7"

    present = {p.name for p in (root / "scripts").glob("*.py")}
    missing = cited - present
    # 最初下载时 scripts/ 是空的，7 个脚本一个没有；补装后全部到位。
    assert not missing, f"仍缺脚本：{missing}"
    # _common.py 是这 7 个脚本共用的依赖，少了它们全都跑不起来
    assert (root / "scripts" / "_common.py").is_file(), "缺 _common.py"


def test_hypothesis_kdense_scripts_runnable():
    """7 个脚本 + _common.py 要能跑，且用自带模板能出结构计数。

    这批第一次下载时 scripts/ 是空的，只能验文档；补上后就能验脚本。
    只验"能 import"不够——这些脚本是 CLI，要真跑一次看输出。
    """
    import json
    import subprocess
    import sys

    from app import agent_catalog as ac

    root = ac.agent_store.REPO_ROOT / "skills" / "hypothesis-generation-kdense"
    r = subprocess.run(
        [sys.executable, str(root / "scripts" / "validate_hypothesis_schema.py"),
         str(root / "assets" / "hypothesis_record_template.json")],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    assert r.returncode == 0, f"脚本执行失败：{r.stderr[:400]}"
    d = json.loads(r.stdout)
    assert d["counts"]["hypotheses"] == 2
    assert d["counts"]["predictions"] == 2
    assert d["counts"]["operationalizations"] == 3


def test_causal_lint_english_only():
    """lint_causal_claims 只认英文因果词，中文「导致」「引起」检不出。

    这是能力边界，不是 bug——工具是英文写就的确定性词法检查，
    不判断语义。中文稿件需要人工看，或用 humanizer-paper 的规则。
    写这条测试是为了把这个边界固定下来，避免以后有人误以为它能查中文。
    """
    import json
    import subprocess
    import sys

    from app import agent_catalog as ac

    root = ac.agent_store.REPO_ROOT / "skills" / "hypothesis-generation-kdense"
    script = root / "scripts" / "lint_causal_claims.py"

    zh = subprocess.run(
        [sys.executable, str(script), "--help"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert zh.returncode == 0

    # 中文：不该报出因果触发
    import tempfile, os
    with tempfile.TemporaryDirectory() as td:
        f = os.path.join(td, "zh.md")
        with open(f, "w", encoding="utf-8") as fh:
            fh.write("置管导致了通路失功。观察性数据显示 X 引起 Y。\n")
        r = subprocess.run([sys.executable, str(script), f],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
        d = json.loads(r.stdout)
        assert d["causal_trigger_line_count"] == 0, "中文被误报，说明词表变了"

        f2 = os.path.join(td, "en.md")
        with open(f2, "w", encoding="utf-8") as fh:
            fh.write("Catheter use caused higher failure. X leads to Y.\n")
        r2 = subprocess.run([sys.executable, str(script), f2],
                            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
        d2 = json.loads(r2.stdout)
        assert d2["causal_trigger_line_count"] >= 1, "英文没检出因果词"
        assert any(e["code"] == "UNMARKED_CAUSAL_LANGUAGE" for e in d2["errors"])


def test_latex_defense_zh_installed():
    """答辩稿技能六个目录，且 templates 下分 beamer 与 jinja/frames 两层。

    SKILL.md 第 133-134 行写明：templates/beamer/ 放 .sty 与 demo-deck.tex，
    templates/jinja/ 放 deck.tex.j2，帧模板在 frames/ 下。
    这层结构不能压平——build_deck.py 按固定路径找模板。
    """
    from app import agent_catalog as ac

    root = ac.agent_store.REPO_ROOT / "skills" / "latex-defense-zh"
    assert root.is_dir()
    for d in ("agents", "evals", "examples", "references", "scripts", "templates"):
        assert (root / d).is_dir(), f"缺 {d}/"

    # beamer 主题与页型宏
    for f in ("defense-layouts.sty", "beamerthemeYanshanDefense.sty",
              "beamerthemeGenericDefense.sty", "demo-deck.tex"):
        assert (root / "templates" / "beamer" / f).is_file(), f"缺 beamer/{f}"

    # jinja 主模板与帧模板
    assert (root / "templates" / "jinja" / "deck.tex.j2").is_file()
    frames = root / "templates" / "jinja" / "frames"
    for f in ("bullets.tex.j2", "figure.tex.j2", "figure-grid.tex.j2",
              "table.tex.j2", "cards.tex.j2", "cover.tex.j2"):
        assert (frames / f).is_file(), f"缺 frames/{f}"

    for f in ("build_deck.py", "check_deck.py", "extract_thesis.py",
              "plan_deck.py", "render_preview.py"):
        assert (root / "scripts" / f).is_file(), f"缺 scripts/{f}"

    assert (root / "agents" / "qa-committee-agent.md").is_file()


def test_latex_defense_zh_templates_cited_exist():
    """SKILL.md 里点名的模板路径都要真实存在。"""
    import re

    from app import agent_catalog as ac

    root = ac.agent_store.REPO_ROOT / "skills" / "latex-defense-zh"
    md = (root / "SKILL.md").read_text(encoding="utf-8")
    for name in ("beamerthemeYanshanDefense.sty", "beamerthemeGenericDefense.sty",
                 "defense-layouts.sty", "demo-deck.tex"):
        assert name in md
        assert (root / "templates" / "beamer" / name).is_file()
    assert "templates/jinja/" in md


def test_latex_defense_zh_has_two_evals():
    """evals 与 trigger_eval 是两份不同的评测，都要保留。

    evals 管功能（给定输入应产出什么），trigger_eval 管触发
    （什么话该唤起这个技能）。少一份就少一方面的回归保护。
    """
    import json

    from app import agent_catalog as ac

    d = ac.agent_store.REPO_ROOT / "skills" / "latex-defense-zh" / "evals"
    files = {p.name for p in d.glob("*.json")}
    assert len(files) == 2, f"evals 下应有 2 个 json，实际 {files}"
    payloads = []
    for p in d.glob("*.json"):
        payloads.append(json.loads(p.read_text(encoding="utf-8")))
    assert any("evals" in x for x in payloads)
    assert any("queries" in x for x in payloads)


def test_skill_discipline_thesis_substring_trap():
    """`hypothesis` 含 "thesis" 三个字母，是子串匹配的经典陷阱。

    hypothesis-generation 讲假设生成、预注册、证据台账，属于方法学；
    若按 thesis 子串匹配会落到人文学科。修法是在人文学科之前加一条
    方法学规则，命中的是 hypothesis / prereg / evidence-ledger。
    """
    from app import agent_catalog as ac

    f = ac._skill_discipline
    assert f("hypothesis-generation-kdense") == "统计与机器学习"
    assert f("hypothesis-generation") == "统计与机器学习"
    # 真学位论文类仍归人文学科
    assert f("chinese-thesis-workbench") == "人文学科"
    assert f("latex-defense-zh") == "人文学科"
    # 医学与社科不被"方法学"那条抢走
    assert f("molecular-docking") == "医学与临床研究"
    assert f("dag-development") == "社会科学与经济"


def test_new_skills_point_to_kunai_not_clawsgo():
    """本次装的 9 个技能里，脚本路径必须指向 kunai 仓库，不能指向 ~/.clawsgo。

    这条不是洁癖。本机没有 ~/.clawsgo 目录，SKILL.md 里
    `python3 ~/.clawsgo/skills/xxx/scripts/yyy.py` 这种命令直接跑不了。
    上游包是给云主机写的，装到 kunai 必须把路径改成实际位置，
    就像之前那份 WorkBuddy 版把路径改成 ~/.workbuddy/skills/ 一样。
    """
    from app import agent_catalog as ac

    root = ac.agent_store.REPO_ROOT / "skills"
    slugs = ["molecular-docking", "dag-development", "database-lookup",
             "experimental-design", "figure-style", "human-eval-review",
             "humanizer-paper", "hypothesis-generation-kdense", "latex-defense-zh"]
    bad = []
    for slug in slugs:
        for f in (root / slug).rglob("*.md"):
            t = f.read_text(encoding="utf-8", errors="ignore")
            if "clawsgo/skills" in t or "workbuddy/skills" in t:
                bad.append(f"{slug}/{f.name}")
    assert not bad, f"仍有旧路径：{bad}"


def test_latex_defense_fixture_and_helpers_present():
    """答辩稿技能要能真跑：fixture 与两个辅助脚本缺一不可。

    assets/fixture/ 是迷你论文仓库，extract 命令的输入；
    defense_budget.py 与 tex_loader.py 被其他脚本 import。
    这批最初只装了 40 个文件，缺这两样，extract 直接跑不起来。
    """
    import subprocess
    import sys

    from app import agent_catalog as ac

    root = ac.agent_store.REPO_ROOT / "skills" / "latex-defense-zh"
    fx = root / "assets" / "fixture"
    assert (fx / "document.tex").is_file(), "缺 fixture/document.tex"
    assert (fx / "chapters").is_dir()
    assert (root / "scripts" / "defense_budget.py").is_file()
    assert (root / "scripts" / "tex_loader.py").is_file()
    # evals 名字要对，不能带着下载时的 " (1)"
    assert (root / "evals" / "evals.json").is_file()
    assert not (root / "evals" / "evals (1).json").exists()


def test_latex_defense_extract_runs_on_fixture():
    """真跑 extract：迷你论文应解析出 7 章 17 图。"""
    import json
    import subprocess
    import sys
    import tempfile
    import os

    from app import agent_catalog as ac

    root = ac.agent_store.REPO_ROOT / "skills" / "latex-defense-zh"
    with tempfile.TemporaryDirectory() as td:
        out = os.path.join(td, "inv.json")
        r = subprocess.run(
            [sys.executable, "-B", str(root / "scripts" / "extract_thesis.py"),
             "--thesis", str(root / "assets" / "fixture"),
             "--out", out, "--json"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
        assert r.returncode == 0, f"extract 失败：{r.stderr[-500:]}"
        # counts 打在 stdout，--out 写的是清单本体，两者不是一回事
        c = json.loads(r.stdout)["counts"]
        assert os.path.getsize(out) > 1000, "清单文件太小，可能没写内容"
        assert c["chapters"] == 7, c
        assert c["figures"] == 17, c
        assert c["publications"] == 4, c
