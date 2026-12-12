"""中医药统一支撑能力：注册表一致性 + 不许虚标 + API 契约。

这个测试文件的核心目的不是"跑通"，而是**锁住一条不变式**：

    标了「可调」的必须有真实实现；标了「未实现」的必须说清缺什么。

虚标是最贵的错误。临床用户第一次点进去发现跑不出东西，后面所有功能他都不信了。
因此下面用断言把这条规则钉死——任何人想加一个漂亮的模型名，
必须先给出 ``impl`` 或写出 ``needs``。

运行：cd webapp && python -m pytest tests/test_tcm_platform.py -v
"""
from __future__ import annotations

import pytest
from app import tcm_governance, tcm_hub, tcm_models, tcm_outputs
from app.main import app
from fastapi.testclient import TestClient

client = TestClient(app)


# ---------------------------------------------------------------------------
# 一、结构一致性：八域与七类数据必须跨模块对齐
# ---------------------------------------------------------------------------
def test_eight_domains_exist() -> None:
    """用户要求的八个大模型，一域不能少。"""
    keys = [d["key"] for d in tcm_hub.DOMAINS]
    assert keys == ["drug", "herb", "clinic", "diagnosis",
                    "master", "hospital", "health", "global"]
    assert len(keys) == 8


def test_model_slots_cover_all_domains() -> None:
    """模型槽位的 domain 集合必须与 hub 的八域**完全一致**。

    多一个域 → 前端找不到标签；少一个域 → 该域在模型页凭空消失。
    """
    hub_keys = [d["key"] for d in tcm_hub.DOMAINS]
    slot_keys = list(dict.fromkeys(s["domain"] for s in tcm_models.MODEL_SLOTS))
    assert slot_keys == hub_keys


def test_governance_covers_all_data_types() -> None:
    """七类数据在 hub 与 governance 里的 key 必须一一对应且同序。"""
    data_keys = [m["key"] for m in tcm_hub.DATA_MATRIX]
    policy_keys = [p["key"] for p in tcm_governance.POLICIES]
    assert data_keys == policy_keys
    assert len(data_keys) == 7


# ---------------------------------------------------------------------------
# 二、不许虚标（本文件最重要的一组）
# ---------------------------------------------------------------------------
def test_ready_slot_must_have_impl() -> None:
    """标「可调」的槽位必须有站内真实实现路径。

    允许的实现形态：模块路径、页面入口说明、明确的组件名。
    不允许：``impl`` 为空却标 ready——那等于骗人。
    """
    offenders = [s["id"] for s in tcm_models.MODEL_SLOTS
                 if s["status"] == "ready" and not s["impl"]]
    assert offenders == [], f"以下槽位标了可用却没有实现：{offenders}"


def test_plan_slot_must_declare_needs() -> None:
    """标「未实现」的槽位必须写清缺什么。

    只说"规划中"而不说缺什么，等于把不确定性转移给用户。
    """
    offenders = [s["id"] for s in tcm_models.MODEL_SLOTS
                 if s["status"] == "plan" and not s["needs"]]
    assert offenders == [], f"以下槽位标了未实现却没说缺什么：{offenders}"


def test_every_slot_has_note() -> None:
    """每个槽位都要有说明——名称本身会误导（如"分子设计"听起来像生成模型）。"""
    offenders = [s["id"] for s in tcm_models.MODEL_SLOTS if not s["note"]]
    assert offenders == [], f"以下槽位缺说明：{offenders}"


def test_slot_ids_unique_and_namespaced() -> None:
    """槽位 id 必须唯一，且前缀等于所属域，便于前端按域联动。"""
    ids = [s["id"] for s in tcm_models.MODEL_SLOTS]
    assert len(ids) == len(set(ids)), "槽位 id 有重复"
    for s in tcm_models.MODEL_SLOTS:
        assert s["id"].split(".")[0] == s["domain"], f"{s['id']} 前缀与域不一致"


def test_no_fabricated_model_claims() -> None:
    """``callable`` 只在 ready 且有 impl 时为真。

    前端用它决定是否显示"调用"按钮；算错就会出现可点但报错的按钮。
    """
    for s in tcm_models.MODEL_SLOTS:
        assert s["callable"] == (s["status"] == "ready" and bool(s["impl"]))


# ---------------------------------------------------------------------------
# 三、摘要统计不能美化
# ---------------------------------------------------------------------------
def test_summary_counts_match_detail() -> None:
    """汇总数字必须能被明细复算出来——防止有人手改统计让它好看。"""
    s = tcm_models.summary()
    slots = tcm_models.MODEL_SLOTS
    assert s["total"] == len(slots)
    assert s["ready"] == sum(1 for x in slots if x["status"] == "ready")
    assert s["partial"] == sum(1 for x in slots if x["status"] == "partial")
    assert s["plan"] == sum(1 for x in slots if x["status"] == "plan")
    assert s["ready"] + s["partial"] + s["plan"] == s["total"]


def test_per_domain_counts_sum_to_total() -> None:
    s = tcm_models.summary()
    assert sum(d["slots"] for d in s["by_domain"]) == s["total"]


# ---------------------------------------------------------------------------
# 四、数据治理：高敏感类必须给全三件套
# ---------------------------------------------------------------------------
def test_high_risk_policy_declares_phi_and_deid() -> None:
    """高敏感数据（舌面图像、医案、音视频）必须同时列出标识符与脱敏手段。

    只写"注意隐私"不算治理——必须说清去什么、怎么去。
    """
    for p in tcm_governance.POLICIES:
        if p["risk"] == "high":
            assert p["phi"], f"{p['key']} 未列必须去掉的标识"
            assert p["deid"], f"{p['key']} 未列脱敏手段"


def test_every_policy_declares_required_metadata() -> None:
    """没有必填元数据的数据，入库后既不可复现也不可追溯。"""
    for p in tcm_governance.POLICIES:
        assert p["metadata_required"], f"{p['key']} 缺必填元数据"
        assert p["qc_checks"], f"{p['key']} 缺入库质控项"


def test_governance_cross_checks_cover_four_gates() -> None:
    """四道通用关卡：伦理、知情、脱敏、留痕。缺一道就是治理漏洞。"""
    gates = [x["k"] for x in tcm_governance.governance()["cross_checks"]["items"]]
    for must in ("伦理", "知情", "脱敏", "留痕"):
        assert must in gates


def test_governance_does_not_claim_auto_deidentification() -> None:
    """治理模块只给规范，不做自动脱敏——免责声明必须写明这点。

    否则用户会以为上传即合规，那是真实的法律风险。
    """
    d = tcm_governance.governance()["disclaimer"]
    assert "不是自动化脱敏工具" in d


# ---------------------------------------------------------------------------
# 五、论文产出：每条路线必须四件齐
# ---------------------------------------------------------------------------
def test_paper_track_completeness() -> None:
    for t in tcm_outputs.PAPER_TRACKS:
        assert t["guidelines"], f"{t['key']} 缺报告规范"
        assert t["journals"], f"{t['key']} 缺目标期刊"
        assert len(t["checklist"]) >= 5, f"{t['key']} 自查清单太短"
        assert t["pitfall"], f"{t['key']} 未写最容易踩的坑"


def test_tcm_specific_guidelines_present() -> None:
    """中医药特有规范必须在场，缺了就说明只是套了通用模板。"""
    names = {g["name"] for t in tcm_outputs.PAPER_TRACKS for g in t["guidelines"]}
    for must in ("CARE", "CONSORT-CHM", "STRICTA", "TRIPOD+AI", "PRISMA 2020"):
        assert must in names, f"缺规范：{must}"


def test_no_impact_factor_in_journals() -> None:
    """期刊只给名称，不给影响因子与分区。

    影响因子每年变，写死在代码里就是制造错误信息。这里断言没有编造数字。
    """
    for t in tcm_outputs.PAPER_TRACKS:
        for j in t["journals"]:
            assert not any(ch.isdigit() for ch in j), f"期刊名不应含数字：{j}"
    assert "不给影响因子" in tcm_outputs.outputs()["disclaimer"]


def test_asset_types_cover_all_deliverables() -> None:
    keys = {a["key"] for a in tcm_outputs.ASSET_TYPES}
    for must in ("model", "dataset", "paper", "patent", "software",
                 "guideline", "report"):
        assert must in keys, f"缺成果类型：{must}"


def test_patent_requires_publication_timing() -> None:
    """专利必须登记与论文的公开时序——论文先公开会毁掉新颖性。"""
    patent = next(a for a in tcm_outputs.ASSET_TYPES if a["key"] == "patent")
    assert any("时序" in f for f in patent["required"])


# ---------------------------------------------------------------------------
# 六、API 契约
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("path", [
    "/api/tcm/hub", "/api/tcm/models",
    "/api/tcm/governance", "/api/tcm/outputs",
])
def test_endpoints_return_ok(path: str) -> None:
    r = client.get(path)
    assert r.status_code == 200
    assert r.json()["ok"] is True


def test_models_filter_by_domain() -> None:
    r = client.get("/api/tcm/models", params={"domain": "diagnosis"})
    data = r.json()
    assert len(data["slots"]) == 5
    assert all(s["domain"] == "diagnosis" for s in data["slots"])


def test_models_bad_domain_returns_404_not_empty() -> None:
    """非法域必须 404。静默返回空列表会让前端显示「该域无模型」，
    而真实原因是参数拼错——这类 bug 排查成本极高。"""
    r = client.get("/api/tcm/models", params={"domain": "not-a-domain"})
    assert r.status_code == 404
    assert "可用" in r.json()["detail"]


def test_scene_and_slot_detail() -> None:
    assert client.get("/api/tcm/scene/tongue").status_code == 200
    assert client.get("/api/tcm/scene/nope").status_code == 404
    assert client.get("/api/tcm/models/drug.admet").status_code == 200
    assert client.get("/api/tcm/models/drug.nope").status_code == 404


def test_governance_policy_detail() -> None:
    r = client.get("/api/tcm/governance/tongue_face")
    assert r.status_code == 200
    assert r.json()["policy"]["risk"] == "high"
    assert client.get("/api/tcm/governance/nope").status_code == 404


def test_paper_track_detail() -> None:
    r = client.get("/api/tcm/outputs/track/case-series")
    assert r.status_code == 200
    assert r.json()["track"]["label"].startswith("医案")
    assert client.get("/api/tcm/outputs/track/nope").status_code == 404


# ---------------------------------------------------------------------------
# 五、工具拆分：中医药工作台 → 一条条科研工具
#
# 这一组锁的是「点得开」。原来能力域里的场景卡写着「可用」，点进去却是
# 「未知页面：＃/formuladb」——因为它指的地址拼错了（真实路由是 formula-db）。
# 所以断言不是「有 entry 就算」，而是**entry 必须在前端路由表里真实存在**。
# ---------------------------------------------------------------------------
import pathlib
import re

APP_JS = pathlib.Path(__file__).resolve().parents[1] / "static" / "assets" / "app.js"
INDEX_HTML = pathlib.Path(__file__).resolve().parents[1] / "static" / "index.html"


def _frontend_routes() -> set[str]:
    src = APP_JS.read_text(encoding="utf-8")
    routes = set(re.findall(r"head === '([\w-]+)'", src))
    routes.add("")          # 首页（#/）
    return routes


def _route_of(entry: str) -> str:
    return entry.replace("#/", "").split("?")[0].split("/")[0]


def test_tools_cover_all_scenes_plus_method_tools() -> None:
    """摊平不能漏项：37 个场景 + 证候测量（它不是场景，是一条完整方法学）。"""
    t = tcm_hub.tools()
    total_scenes = sum(len(d["scenes"]) for d in tcm_hub.DOMAINS)
    assert t["counts"]["total"] == total_scenes + len(tcm_hub.EXTRA_TOOLS)
    assert t["counts"]["runnable"] + t["counts"]["pending"] == t["counts"]["total"]


def test_grouping_is_by_entry_not_by_status() -> None:
    """分「可启动 / 待建」只看有没有入口。按 status 分会把「部分可用但没页面」也算进可启动。"""
    t = tcm_hub.tools()
    assert all(x["entry"] for x in t["runnable"])
    assert all(not x["entry"] for x in t["pending"])


def test_every_runnable_tool_points_at_a_real_route() -> None:
    """这次拆分的核心不变式：**点了能打开**。

    死链比没有入口更伤：用户点一次看到「未知页面」，后面这一整栏他都不点了。
    """
    routes = _frontend_routes()
    bad = [(x["domain_label"], x["label"], x["entry"])
           for x in tcm_hub.tools()["runnable"] if _route_of(x["entry"]) not in routes]
    assert bad == [], f"入口指向不存在的前端路由：{bad}"


def test_every_pending_tool_declares_what_is_missing() -> None:
    """「待建」必须说缺什么，否则读者只能猜，或者以为只是没做入口。"""
    for x in tcm_hub.tools()["pending"]:
        assert x["needs"], f"{x['label']} 标了待建却没写缺什么"


def test_syndrome_measure_is_a_first_class_tool() -> None:
    """证候测量原来藏在第五个页签里。拆工具时漏掉它，等于把最硬的那件藏起来。"""
    t = tcm_hub.tools()
    tool = next((x for x in t["runnable"] if x["id"] == "syd-measure"), None)
    assert tool is not None, "证候测量必须是可启动工具"
    assert tool["entry"] == "#/syndrome"
    assert "syndrome" in _frontend_routes(), "独立路由 #/syndrome 没注册"


def test_nav_no_longer_lists_tcm_or_hd() -> None:
    """侧栏不再挂「中医药工作台」与「透析知识库」：它们已变成工作台里的工具卡。

    路由保留（旧书签不 404），但**入口不该再占一级导航**——那会让用户以为
    它们是两个独立子系统，而实际是一批工具的集合。
    """
    html = INDEX_HTML.read_text(encoding="utf-8")
    assert 'href="#/tcm"' not in html
    assert 'href="#/hd"' not in html
    app_src = APP_JS.read_text(encoding="utf-8")
    nav = re.search(r"const NAV_LINES = \[([^\]]*)\]", app_src)
    assert nav is not None
    assert "'tcm'" not in nav.group(1)


def test_tools_api_returns_split_payload() -> None:
    d = client.get("/api/tcm/tools").json()
    assert d["ok"] is True
    assert {"runnable", "pending", "groups", "counts"} <= set(d)
    assert d["counts"]["runnable"] == len(d["runnable"])
    # 分组只含可启动工具，且每个域的顺序保持原注册表顺序
    for g in d["groups"]:
        assert all(x["entry"] for x in g["tools"])
