"""技能市场测试：三条引入路径、审核可见性、路径穿越防护、安装隔离。

**所有用例都把 skills 目录指到临时目录**——上一版直接往真实 `skills/` 里写了
一个测试技能，污染了 100 个真实技能库，靠手工发现才清理掉。
这类"测试写进了生产目录"的错误必须在测试层面根治。
"""

from __future__ import annotations

import io
import os
import sys
import tempfile
import zipfile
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

from app import accounts, skill_market as mk  # noqa: E402

_TMP = Path(tempfile.mkdtemp(prefix="kunai_market_test_"))
accounts.ACCOUNTS_DIR = _TMP / "accounts"
accounts.DB_PATH = _TMP / "accounts" / "account.db"
accounts._PHONE_SALT = None
# 关键隔离：市场读写都落临时目录
mk.SKILLS_DIR = _TMP / "skills"
mk.SKILLS_DIR.mkdir(parents=True, exist_ok=True)
os.environ["KUNAI_SECURITY"] = "normal"

from app.main import create_app  # noqa: E402


def _app() -> TestClient:
    accounts.init_db()
    mk.init_db()
    return TestClient(create_app())


def _reg(c, ident, nick):
    r = provision(c, json={"email": ident, "password": "kunai123", "nickname": nick})
    assert r.status_code == 200, r.text
    return {"token": r.json()["token"], "user": r.json()["user"]}


@pytest.fixture(scope="module")
def client():
    accounts._PHONE_SALT = None
    return _app()


def _h(u):
    return {"Authorization": "Bearer " + u["token"]}


@pytest.fixture(scope="module")
def admin(client):
    u = _reg(client, "mkadm@x.cn", "管理员")
    accounts.set_role(u["user"]["id"], "admin")
    u["user"] = accounts.get_user(u["user"]["id"])
    return u


@pytest.fixture(scope="module")
def alice(client):
    u = _reg(client, "mka@x.cn", "Alice")
    accounts.set_role(u["user"]["id"], "user")
    u["user"] = accounts.get_user(u["user"]["id"])
    return u


@pytest.fixture(scope="module")
def bob(client):
    u = _reg(client, "mkb@x.cn", "Bob")
    accounts.set_role(u["user"]["id"], "user")
    u["user"] = accounts.get_user(u["user"]["id"])
    return u


def make_zip(entries: dict[str, str | bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, content in entries.items():
            z.writestr(name, content)
    return buf.getvalue()


def upload(c, u, data: bytes, filename="s.zip", **form):
    return c.post("/api/market/upload", files={"file": (filename, data)},
                  data={k: v for k, v in form.items()}, headers=_h(u))


# ---------------------------------------------------------------------------
# 路径一：上传 zip
# ---------------------------------------------------------------------------
def test_card_preview_is_scoped_before_slicing(client, alice, bob, admin, monkeypatch):
    for i in range(16):
        mk.register(f"progress-{i}", "progress", "market test", status="approved")
    mk.register("progress-private", "progress", "private", status="uploaded",
                submitted_by=alice["user"]["id"])
    checked = []
    monkeypatch.setattr(mk, "_listed_path", lambda row: checked.append(row["name"]))
    url = "/api/market/skills?q=progress&status=all&cards="
    for actor, total, mine in ((bob, 16, 0), (alice, 17, 1), (admin, 17, 0)):
        checked.clear()
        preview = client.get(url + "preview", headers=_h(actor)).json()
        assert len(checked) == len(preview["rows"]) == 12
        assert preview["total"] == total == sum(c["n"] for c in preview["categories_cn"])
        assert preview["tab_counts"]["mine"] == mine
        full = client.get(url + "all", headers=_h(actor)).json()
        assert full["rows"][:12] == preview["rows"]
        assert len(full["rows"]) == total
        assert any(r["name"] == "progress-private" for r in full["rows"]) == (actor != bob)
        assert all("submitted_by" not in r and "source_ref" not in r for r in full["rows"])


def test_listed_path_uses_registered_directory_and_checks_changes(tmp_path, monkeypatch):
    from app.api import skills

    monkeypatch.setattr(skills, "OPENSCIENCE_SKILLS_DIR", tmp_path)
    package = tmp_path / "category" / "folder"
    package.mkdir(parents=True)
    md = package / "SKILL.md"
    md.touch()
    calls = []
    monkeypatch.setattr(mk, "md_path", lambda name: calls.append(name))
    row = {"name": "alias", "source": "openscience", "source_ref": "category/folder"}
    assert mk._listed_path(row) == md
    assert not calls
    md.unlink()
    assert mk._listed_path(row) is None
    assert calls == ["alias"]


def test_upload_creates_pending_entry(client, alice):
    raw = make_zip({"s/SKILL.md": "---\nname: 上传测试技能\ndescription: 测\n---\n# 用法",
                    "s/run.py": "print(1)"})
    r = upload(client, alice, raw, "upload.zip", title="上传测试技能", category="统计")
    assert r.status_code == 200, r.text
    sk = r.json()["skill"]
    assert sk["status"] == "uploaded"
    assert (mk.SKILLS_DIR / sk["name"] / "SKILL.md").exists(), "文件没落到技能目录"


def test_unreviewed_not_visible_to_others(client, alice, bob):
    """未审核的技能，别人看不到——否则一个恶意 SKILL.md 会被所有人装。"""
    raw = make_zip({"s/SKILL.md": "---\nname: 未审核技能\n---"})
    sk = upload(client, alice, raw, "u.zip").json()["skill"]
    names_bob = [x["name"] for x in client.get("/api/market/skills", headers=_h(bob))
                 .json()["rows"]]
    assert sk["name"] not in names_bob, "未审核技能对他人可见"


def test_submitter_can_see_own_pending(client, alice):
    """提交者自己要能看到——否则提交完就消失了，不知道进度。"""
    raw = make_zip({"s/SKILL.md": "---\nname: 自己的待审\n---"})
    sk = upload(client, alice, raw, "own.zip").json()["skill"]
    names = [x["name"] for x in client.get("/api/market/skills", headers=_h(alice))
             .json()["rows"]]
    assert sk["name"] in names, "提交者看不到自己的待审技能"


def test_zip_path_traversal_rejected(client, alice):
    """包内含 `../` 必须整包拒绝。

    不做"跳过坏文件继续装"：一个包里混进 `../../etc/passwd`，
    说明来源本身可疑，其它文件也不该信。
    """
    raw = make_zip({"SKILL.md": "---\nname: evil\n---",
                    "../../../etc/passwd": "x"})
    r = upload(client, alice, raw, "evil.zip")
    assert r.status_code == 400
    assert "路径穿越" in r.text


def test_zip_disallowed_type_rejected(client, alice):
    """可执行/二进制类型不在白名单里。"""
    raw = make_zip({"SKILL.md": "---\nname: b\n---", "evil.exe": b"MZ"})
    r = upload(client, alice, raw, "b.zip")
    assert r.status_code == 400
    assert "不允许的类型" in r.text


def test_zip_without_skill_md_rejected(client, alice):
    raw = make_zip({"readme.txt": "no skill here"})
    r = upload(client, alice, raw, "x.zip")
    assert r.status_code == 400
    assert "SKILL.md" in r.text


def test_zip_with_two_skills_rejected(client, alice):
    """一个包只能装一个技能，否则不知道该用哪个名字入库。"""
    raw = make_zip({"a/SKILL.md": "---\nname: a\n---", "b/SKILL.md": "---\nname: b\n---"})
    r = upload(client, alice, raw, "two.zip")
    assert r.status_code == 400
    assert "多个 SKILL.md" in r.text


def test_non_zip_rejected(client, alice):
    r = upload(client, alice, b"not a zip at all", "x.zip")
    assert r.status_code == 400


def test_duplicate_name_rejected(client, alice):
    """同名技能不能覆盖已存在的——那等于让人用同名包顶掉别人的技能。"""
    raw = make_zip({"s/SKILL.md": "---\nname: 重名技能\n---"})
    assert upload(client, alice, raw, "a.zip").status_code == 200
    r2 = upload(client, alice, raw, "b.zip")
    assert r2.status_code == 400
    assert "已存在" in r2.text


# ---------------------------------------------------------------------------
# 审核
# ---------------------------------------------------------------------------
def test_review_makes_visible(client, alice, bob, admin):
    raw = make_zip({"s/SKILL.md": "---\nname: 待上架技能\ndescription: 上架后可装\n---"})
    sk = upload(client, alice, raw, "pub.zip").json()["skill"]
    r = client.post(f"/api/market/admin/{sk['name']}/review",
                    json={"decision": "approved", "note": "可以"}, headers=_h(admin))
    assert r.status_code == 200, r.text
    names = [x["name"] for x in client.get("/api/market/skills", headers=_h(bob))
             .json()["rows"]]
    assert sk["name"] in names, "审核通过后仍对他人不可见"


def test_normal_user_cannot_review(client, alice, bob):
    raw = make_zip({"s/SKILL.md": "---\nname: 越权测试\n---"})
    sk = upload(client, alice, raw, "p.zip").json()["skill"]
    r = client.post(f"/api/market/admin/{sk['name']}/review",
                    json={"decision": "approved"}, headers=_h(bob))
    assert r.status_code in (401, 403), r.status_code


def test_reject_keeps_hidden(client, alice, bob, admin):
    raw = make_zip({"s/SKILL.md": "---\nname: 被驳回技能\n---"})
    sk = upload(client, alice, raw, "r.zip").json()["skill"]
    client.post(f"/api/market/admin/{sk['name']}/review",
                json={"decision": "rejected", "note": "缺少说明"}, headers=_h(admin))
    names = [x["name"] for x in client.get("/api/market/skills", headers=_h(bob))
             .json()["rows"]]
    assert sk["name"] not in names


# ---------------------------------------------------------------------------
# 安装隔离
# ---------------------------------------------------------------------------
def test_install_is_per_user(client, alice, bob, admin):
    """A 安装了不代表 B 也安装了。每个人的"已安装"是各自的。"""
    raw = make_zip({"s/SKILL.md": "---\nname: 隔离安装技能\n---"})
    sk = upload(client, alice, raw, "i.zip").json()["skill"]
    client.post(f"/api/market/admin/{sk['name']}/review",
                json={"decision": "approved"}, headers=_h(admin))
    assert client.post(f"/api/market/install/{sk['name']}",
                       headers=_h(alice)).status_code == 200
    a_list = [x["name"] for x in client.get("/api/market/installed", headers=_h(alice))
              .json()["rows"]]
    b_list = [x["name"] for x in client.get("/api/market/installed", headers=_h(bob))
              .json()["rows"]]
    assert sk["name"] in a_list
    assert sk["name"] not in b_list, "A 安装后 B 也显示已安装"


def test_cannot_install_unreviewed(client, alice, bob):
    """未上架的技能不能装——否则审核形同虚设。"""
    raw = make_zip({"s/SKILL.md": "---\nname: 未上架不可装\n---"})
    sk = upload(client, alice, raw, "n.zip").json()["skill"]
    r = client.post(f"/api/market/install/{sk['name']}", headers=_h(bob))
    assert r.status_code == 403


def test_install_count_not_inflated_by_repeat(client, alice, admin):
    """同一用户重复安装不该把安装数刷上去。"""
    raw = make_zip({"s/SKILL.md": "---\nname: 计数技能\n---"})
    sk = upload(client, alice, raw, "c.zip").json()["skill"]
    client.post(f"/api/market/admin/{sk['name']}/review",
                json={"decision": "approved"}, headers=_h(admin))
    for _ in range(3):
        client.post(f"/api/market/install/{sk['name']}", headers=_h(alice))
    rec = mk.get(sk["name"])
    assert rec["installs"] == 1, f"安装数被刷到 {rec['installs']}"


def test_uninstall_keeps_files(client, alice, admin):
    """卸载只撤"我用它"，不删技能文件——别人可能还在用。"""
    raw = make_zip({"s/SKILL.md": "---\nname: 卸载技能\n---"})
    sk = upload(client, alice, raw, "u2.zip").json()["skill"]
    client.post(f"/api/market/admin/{sk['name']}/review",
                json={"decision": "approved"}, headers=_h(admin))
    client.post(f"/api/market/install/{sk['name']}", headers=_h(alice))
    client.post(f"/api/market/uninstall/{sk['name']}", headers=_h(alice))
    assert (mk.SKILLS_DIR / sk["name"] / "SKILL.md").exists(), "卸载把文件删了"


# ---------------------------------------------------------------------------
# 详情与权限
# ---------------------------------------------------------------------------
def test_detail_hides_unreviewed_from_others(client, alice, bob):
    raw = make_zip({"s/SKILL.md": "---\nname: 详情隐藏技能\n---"})
    sk = upload(client, alice, raw, "d.zip").json()["skill"]
    r = client.post(f"/api/market/detail/{sk['name']}", headers=_h(bob))
    # 用 GET
    r = client.get(f"/api/market/detail/{sk['name']}", headers=_h(bob))
    assert r.status_code == 404, "未审核技能详情可被他人读取"


def test_anonymous_cannot_list(client):
    """市场列表要登录。匿名浏览技能清单等于泄露内部能力布局。"""
    bare = TestClient(create_app())
    assert bare.get("/api/market/skills").status_code == 401


def test_admin_delete_removes_files(client, alice, admin):
    raw = make_zip({"s/SKILL.md": "---\nname: 待删除技能\n---"})
    sk = upload(client, alice, raw, "del.zip").json()["skill"]
    assert (mk.SKILLS_DIR / sk["name"]).exists()
    r = client.delete(f"/api/market/admin/{sk['name']}", headers=_h(admin))
    assert r.status_code == 200
    assert not (mk.SKILLS_DIR / sk["name"]).exists(), "市场删了但磁盘还在（两者会不一致）"


def test_normal_user_cannot_delete(client, alice, bob):
    r = client.delete("/api/market/admin/whatever", headers=_h(bob))
    assert r.status_code in (401, 403)


# ---------------------------------------------------------------------------
# slug 与 frontmatter
# ---------------------------------------------------------------------------
def test_chinese_name_keeps_readable_slug():
    """中文名保留汉字：用户要在文件管理器里认得出来。"""
    assert mk._slug("论文降重助手") == "论文降重助手"
    assert mk._slug("Odd Name!") == "odd-name"


def test_frontmatter_parsed():
    fm = mk.parse_frontmatter("---\nname: 甲\ndescription: 乙\ncategory: 写作\n---\n正文")
    assert fm["name"] == "甲" and fm["description"] == "乙" and fm["category"] == "写作"


def test_github_url_parsing():
    assert mk.parse_github("https://github.com/owner/repo") == ("owner", "repo", "")
    assert mk.parse_github("https://github.com/o/r/tree/main/skills/a") == \
        ("o", "r", "skills/a")
    with pytest.raises(ValueError):
        mk.parse_github("https://example.com/not-github")


# ---------------------------------------------------------------------------
# 详情页展示字段：examples / invoke / license
# ---------------------------------------------------------------------------
def test_detail_returns_display_fields(client, alice, admin):
    """详情接口要带作者、协议、版本、唤起命令、示例任务。

    少了这些，用户看完详情也不知道"谁做的、能不能公开用、怎么调"——
    这几个字段是对齐技能发布平台详情页的。
    """
    raw = make_zip({"s/SKILL.md": "---\nname: disp-test\ndescription: 展示字段\n---"})
    sk = upload(client, alice, raw, "disp.zip").json()["skill"]
    client.post(f"/api/market/admin/{sk['name']}/review",
                json={"decision": "approved"}, headers=_h(admin))
    d = client.get(f"/api/market/detail/{sk['name']}", headers=_h(admin)).json()["skill"]
    assert d["invoke"] == "/" + sk["name"], f"唤起命令不对：{d.get('invoke')}"
    assert "examples" in d, "缺少 examples 字段"
    assert "license" in d, "缺少 license 字段"


def test_ingest_generates_invoke(client, alice):
    """入库自动生成 /技能名 的唤起命令，不用人工填。"""
    raw = make_zip({"s/SKILL.md": "---\nname: inv-test\n---"})
    sk = upload(client, alice, raw, "inv.zip").json()["skill"]
    assert sk["invoke"] == "/" + sk["name"], f"唤起命令没生成：{sk.get('invoke')}"


# ---------------------------------------------------------------------------
# 风险自动评级
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("members,md,want", [
    (["SKILL.md", "LICENSE.txt"], "---\nname: a\n---", "low"),
    (["SKILL.md", "scripts/x.py"], "---\nname: a\n---", "medium"),
    (["SKILL.md", "run.sh"], "---\nname: a\n---", "high"),
    (["SKILL.md", "setup.bat"], "---\nname: a\n---", "high"),
])
def test_assess_risk_by_content(members, md, want):
    """按包内容判定风险：纯文档 low / 带 py medium / 带 sh high。

    这个字段原来只声明不写入，103 个技能一律显示 low——
    包括带 4 个可执行脚本、会 subprocess 调 latexmk 的那种。
    标签说 low 给用户虚假的安全感，比不标更糟。
    """
    from app.skill_market import assess_risk

    assert assess_risk(members, md) == want


def test_assess_risk_reads_allowed_tools_multiline():
    """allowed-tools 的 YAML 列表写法要认出来。

    第一版在 "allowed-tools:" 后用了包含换行的空白匹配，把后面的列表整个吃掉，
    导致多行写法永远判成 low。已改为只跳过空格与制表符。
    """
    from app.skill_market import assess_risk

    md = """---
name: a
allowed-tools:
- Read
- Bash
- Write
---"""
    assert assess_risk(["SKILL.md"], md) == "medium"


def test_assess_risk_reads_allowed_tools_inline():
    from app.skill_market import assess_risk

    md = "---\nname: a\nallowed-tools: Read, Write, Grep\n---"
    assert assess_risk(["SKILL.md"], md) == "medium"


def test_ingest_sets_risk_for_script_skill(client, alice):
    """带脚本的技能入库后 risk 必须是 medium，不能停在默认 low。"""
    raw = make_zip({
        "s/SKILL.md": "---\nname: risk-test\n---",
        "s/scripts/run.py": "print(1)",
    })
    sk = upload(client, alice, raw, "risk.zip").json()["skill"]
    assert sk["risk"] == "medium", f"风险等级不对：{sk['risk']}"


@pytest.mark.parametrize("ext", [".bib", ".drawio", ".mjs"])
def test_package_accepts_text_asset_types(client, alice, ext):
    """文献库测试样本、draw.io 图模板、ES module 脚本都要收。

    这三类都是纯文本，跟 .csv 同级。逐一撞出来过：
      .bib   → bib-search-citation 的 5 个测试样本被拒
      .drawio → chinese-thesis-workbench 的 6 个图模板被拒
      .mjs   → 同上的 Playwright 截图脚本被拒
    白名单收窄的初衷是挡二进制，不该把文本资源一起挡掉。
    """
    raw = make_zip({
        # 每次用不同的技能名：同名第二次上传会被判"已存在"，
        # 那是正确行为，但会让这个测试假失败（踩过）。
        "s/SKILL.md": "---\nname: ext-test-" + ext.lstrip(".") + "\n---",
        f"s/assets/sample{ext}": "x" * 20,
    })
    r = upload(client, alice, raw, "ext.zip")
    assert r.status_code == 200, r.text[:200]


def test_allowed_ext_consistent_between_tool_and_server():
    """工具侧与服务端的扩展名白名单必须一致。

    这是两处**独立维护**的常量：
      scripts/ingest_skill.py::ALLOWED_EXT      （打包时校验）
      webapp/app/skill_market.py::ALLOWED_EXT   （入库时校验）
    只改一处的结果是"打包成功、入库被拒"——这个坑我踩了两次
    （.drawio 一次，.tex 一次），每次都要重跑一遍才知道。
    这条测试把它变成一秒就能发现的错误。
    """
    import sys
    from pathlib import Path as _P

    sys.path.insert(0, str(_P(__file__).resolve().parents[2] / "scripts"))
    import ingest_skill as ist

    from app import skill_market as mk

    tool, server = set(ist.ALLOWED_EXT), set(mk.ALLOWED_EXT)
    assert tool == server, (
        f"白名单不一致。仅工具侧有：{sorted(tool - server)}；"
        f"仅服务端有：{sorted(server - tool)}")
