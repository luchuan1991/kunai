"""缺口补齐路径（gap_fix）的契约测试。

锁三条：
1. **每条缺口都能被补齐路径覆盖**——没有路径的缺口会让用户停滞
2. **每条缺口都有严重度与判定门槛**——只说"这有问题"不构成可执行建议
3. **不虚构公开数据**——标 ``public-data`` 的路径必须说明适用边界与确定性
4. **paper_plan 的每个 gap id 都能在目录里查到**——否则前端点开是空白
"""
from __future__ import annotations

import pytest

from app import gap_fix, paper_plan

PROFILES = {
    "survival": {"rows": 420, "n_cols": 14, "n_numeric": 9, "n_categorical": 4,
                 "has_duration": True, "has_event": True},
    "binary": {"rows": 260, "n_cols": 10, "n_numeric": 5, "n_categorical": 4,
               "has_binary_label": True},
    "group": {"rows": 180, "n_cols": 12, "n_numeric": 7, "n_categorical": 4,
              "has_group": True},
    "omics": {"rows": 90, "n_cols": 300, "n_numeric": 298, "n_categorical": 2,
              "has_group": True, "modality": "microbiome"},
    "tcm": {"rows": 400, "n_cols": 20, "n_numeric": 12, "n_categorical": 6,
            "has_group": True, "column_names": ["证候", "舌色", "苔质"]},
    "thin": {"rows": 12, "n_cols": 2, "n_numeric": 1, "n_categorical": 1},
    "multi": {"rows": 300, "n_cols": 12, "n_numeric": 8, "n_categorical": 4,
              "has_multiclass_label": True},
}


# ---------------------------------------------------------------------------
# 一、结构完整性
# ---------------------------------------------------------------------------
def test_every_gap_has_why_and_threshold() -> None:
    """每条缺口都要说明「为什么是硬伤」与「门槛是多少」。

    没有 why 的缺口只是情绪描述；没有 threshold 的缺口无法判断是否已补齐。
    """
    missing_why = [k for k, v in gap_fix.GAP.items() if not v.get("why")]
    missing_th = [k for k, v in gap_fix.GAP.items() if not v.get("threshold")]
    assert missing_why == [], f"缺 why：{missing_why}"
    assert missing_th == [], f"缺 threshold：{missing_th}"


def test_every_gap_has_at_least_two_routes() -> None:
    """至少两条出路——只有一条等于"别无选择"，用户没有决策空间。"""
    bad = [k for k, v in gap_fix.GAP.items() if len(v.get("routes", ())) < 2]
    assert bad == [], f"路径不足两条：{bad}"


def test_severity_values_are_valid() -> None:
    bad = [k for k, v in gap_fix.GAP.items()
           if v["severity"] not in ("blocker", "major", "minor")]
    assert bad == [], f"严重度非法：{bad}"


def test_route_kinds_are_valid() -> None:
    valid = {"public-data", "consortium", "prospective", "design-change"}
    bad = [(k, r["kind"]) for k, v in gap_fix.GAP.items()
           for r in v["routes"] if r["kind"] not in valid]
    assert bad == [], f"路径类型非法：{bad}"


def test_route_has_action_and_cost() -> None:
    """每条路径要有动作与代价（工作量或周期）。只写"建议补充数据"没有可操作性。"""
    bad = []
    for k, v in gap_fix.GAP.items():
        for r in v["routes"]:
            if not r.get("action"):
                bad.append((k, "no-action"))
            if not (r.get("effort") or r.get("lead_time")):
                bad.append((k, "no-cost"))
    assert bad == [], f"路径缺动作或代价：{bad}"


# ---------------------------------------------------------------------------
# 二、不虚构公开数据
# ---------------------------------------------------------------------------
def test_public_data_routes_declare_certainty() -> None:
    """标 public-data 的路径必须标注确定性，且说明适用边界。

    公开队列能否用于某个具体病种必须由用户自行核对；
    代码里写成"有公开数据可用"就是误导。
    """
    bad = []
    for k, v in gap_fix.GAP.items():
        for r in v["routes"]:
            if r["kind"] == "public-data":
                if not r.get("certainty"):
                    bad.append((k, "no-certainty"))
                if not r.get("note"):
                    bad.append((k, "no-boundary-note"))
    assert bad == [], f"公开数据路径缺确定性或边界说明：{bad}"


def test_design_change_fallback_always_exists() -> None:
    """blocker 级缺口必须提供"补不了时的降级设计"。

    否则用户被卡死——尤其是没有多中心资源的单人研究者。
    """
    bad = []
    for k, v in gap_fix.GAP.items():
        if v["severity"] == "blocker":
            kinds = {r["kind"] for r in v["routes"]}
            if "design-change" not in kinds:
                bad.append(k)
    assert bad == [], f"blocker 缺口缺降级路径：{bad}"


# ---------------------------------------------------------------------------
# 三、与 paper_plan 的联动
# ---------------------------------------------------------------------------
def test_all_plan_gap_ids_resolve() -> None:
    """paper_plan 产出的每个 gap id 都必须在目录里，否则前端点开是空白。"""
    bad = []
    for name, prof in PROFILES.items():
        for arch in paper_plan.ARCHETYPES:
            _fit, _why, gap_ids = paper_plan._fit_rule(arch["id"], prof)
            for gid in gap_ids:
                if gid not in gap_fix.GAP:
                    bad.append((name, arch["id"], gid))
    assert bad == [], f"未登记的 gap id：{bad}"


def test_plans_expose_gaps_detail() -> None:
    """每条路线都要带结构化缺口，且文本与目录一致（单点来源，不许漂移）。"""
    for p in paper_plan.plans(PROFILES["survival"]):
        assert "gaps" in p and "gaps_detail" in p
        assert len(p["gaps"]) == len(p["gaps_detail"])
        for d in p["gaps_detail"]:
            assert d["text"] == gap_fix.text(d["id"])
            assert d["routes"], d["id"]


def test_blocker_count_matches_detail() -> None:
    for p in paper_plan.plans(PROFILES["survival"]):
        expect = sum(1 for d in p["gaps_detail"] if d["severity"] == "blocker")
        assert p["blockers"] == expect


def test_no_unregistered_gap_text_leaks() -> None:
    """``gaps`` 里的文本必须来自目录，不能出现硬编码的散装句子。

    防止有人图省事在 _fit_rule 里直接 append 一句话，绕开补齐路径。
    """
    known = {gap_fix.text(k) for k in gap_fix.GAP}
    for name, prof in PROFILES.items():
        for p in paper_plan.plans(prof):
            for g in p["gaps"]:
                assert g in known, f"{name}/{p['id']} 出现未登记缺口文本：{g[:40]}"


# ---------------------------------------------------------------------------
# 四、API
# ---------------------------------------------------------------------------
def test_gap_catalog_endpoint() -> None:
    from fastapi.testclient import TestClient

    from app.main import app as fastapi_app
    r = TestClient(fastapi_app).get("/api/workbench/gaps")
    assert r.status_code == 200
    d = r.json()
    assert d["ok"] is True
    assert d["stats"]["total"] == len(gap_fix.GAP)
    assert d["stats"]["blocker"] > 0
    # 每条都要带 routes，且不能是空列表
    for g in d["gaps"]:
        assert g["routes"], g["id"]
        assert g["severity_label"] in ("必补", "需大修", "会被问")


def test_catalog_severity_sums() -> None:
    c = gap_fix.catalog()
    s = c["stats"]
    assert s["blocker"] + s["major"] + s["minor"] == s["total"]


# ---------------------------------------------------------------------------
# 补齐供给：数据集 / 样本量 / 变量 / 真实引用
# ---------------------------------------------------------------------------
def test_supply_keys_exist_in_gap_catalog() -> None:
    for gid in gap_fix.SUPPLY:
        assert gid in gap_fix.GAP, f"SUPPLY 里的 {gid} 不是真实缺口"


def test_every_citation_resolves_to_a_record() -> None:
    """引用必须能在文献库里查到；缺记录要显式报出来，不能静默变空。"""
    for gid, spec in gap_fix.SUPPLY.items():
        sup = gap_fix._supply(gid, None)
        assert sup is not None
        assert not sup["citations_missing"], f"{gid} 的引用缺记录：{sup['citations_missing']}"
        for c in sup["citations"]:
            assert c["pmid"] and c["doi"], f"{gid} 的引用缺 PMID/DOI：{c}"
            assert c["record_verified"] is True


def test_citations_are_recent_and_high_tier() -> None:
    """以 2022 年以后为主；指南类允许更早（2019/2020），但要单独标注 tier。"""
    for pmid, r in gap_fix.refs().items():
        year, tier = int(r.get("year") or 0), r.get("tier", "")
        if tier in ("guideline", "guideline_update"):
            assert year >= 2019, f"{pmid} 指南年份过早：{year}"
        else:
            assert year >= 2022, f"{pmid} 不是近 3–5 年的文献：{year}（tier={tier}）"
        assert r.get("journal") and r.get("title")


def test_datasets_must_state_limits_and_fit() -> None:
    """只列库名不给边界＝给假希望。每个数据源必须写「限」与「能补什么」。"""
    for gid, spec in gap_fix.SUPPLY.items():
        for d in spec.get("public_data", ()):
            assert d.get("limits"), f"{gid} 的 {d.get('name')} 没写限制"
            assert d.get("fit"), f"{gid} 的 {d.get('name')} 没写能补什么"
            assert d.get("has"), f"{gid} 的 {d.get('name')} 没写有什么"


def test_supply_gives_variables_or_reality_check() -> None:
    """要么说清要哪些变量，要么明说为什么补不了——不能两样都没有。"""
    for gid in gap_fix.SUPPLY:
        sup = gap_fix._supply(gid, None)
        assert sup["variables"] or sup["reality_check"], f"{gid} 既没变量也没实话"


def test_n_needed_scales_with_profile() -> None:
    sup = gap_fix._supply("epv", {"rows": 400, "n_numeric": 6})
    n = sup["n_needed"]
    assert n["predictors_assumed"] == 6
    assert n["events_min"] == 60
    # 没有画像时只给规则，不编数字
    bare = gap_fix._supply("epv", None)["n_needed"]
    assert "events_min" not in bare and bare["rule"]


def test_external_validation_has_event_floor() -> None:
    """外部验证的事件数下限是 100，不能被 EPV 的 10×k 顶掉。"""
    n = gap_fix._supply("external_validation", {"rows": 400, "n_numeric": 3})["n_needed"]
    assert n["events_min"] == 100
    assert "下限 100" in n["basis"]


def test_detail_includes_supply_and_routes() -> None:
    d = gap_fix.detail("batch_effect", {"rows": 300, "n_numeric": 40})
    assert d["supply"]["citations"], "批次效应应有文献依据"
    assert any("16S" in c["title"] or "microbiome" in c["title"].lower()
               for c in d["supply"]["citations"])
    assert d["routes"], "原有补齐路径不能被供给覆盖掉"
    assert gap_fix.detail("没有这个缺口") is None
