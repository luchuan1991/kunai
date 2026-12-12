"""中医 P2（辨证论治 + 知识图谱问答）单元测试 + API 冒烟。

运行：cd webapp && python -m pytest tests/test_medtcm_p2.py -v
覆盖：① ontology tcm_p2 域实体/关系齐全且 P1 三域不回归 ② build_tcm_knowledge_graph
含 8 类边、kg.stats>0 ③ differentiate 肝郁气滞四诊 → 得分最高 + 证据链三元组
④ review_formula 十八反/剂量预警 + 炮制剥离 ⑤ qa.ask 5 类意图。
"""

from __future__ import annotations

import sys

import pytest

from app.config import package_paths

for _p in package_paths():
    if _p not in sys.path:
        sys.path.insert(0, _p)


# --------------------------------------------------------------------------- ① 本体
def test_ontology_tcm_p2_domain():
    from medkg import TCMOntology

    onto = TCMOntology("tcm_p2")
    for e in ["月经", "病性", "病位", "功效", "四气", "五味", "归经", "炮制"]:
        assert e in onto.entities, f"缺实体 {e}"
    for r in ["药-功效", "药-性味", "药-归经", "证-方"]:
        assert r in onto.relations, f"缺关系 {r}"

    # P1 三域不回归
    general = TCMOntology("general")
    assert general.entities == ["疾病", "证型", "症状", "舌象", "脉象", "方剂", "中药", "治则", "体质", "医家"]
    assert "四气" not in general.entities
    assert "证-方" not in general.relations

    gyn = TCMOntology("gynecology")
    assert "肾-天癸-冲任-子宫轴" in gyn.entities
    assert "证-月经周期" in gyn.relations

    nep = TCMOntology("nephrology")
    assert "eGFR分期" in nep.entities
    assert "证-并发症" in nep.relations


# --------------------------------------------------------------------------- ② 建图
def test_build_tcm_knowledge_graph():
    from medtcm import build_tcm_knowledge_graph

    kg, entity_types = build_tcm_knowledge_graph()
    stats = kg.stats
    assert stats["nodes"] > 0
    assert stats["edges"] > 0

    rels = {data.get("relation") for _, _, data in kg.graph.edges(data=True)}
    for r in ["证-症", "证-舌象", "证-脉象", "证-方", "方-药", "药-性味", "药-归经", "药-功效"]:
        assert r in rels, f"缺边类型 {r}"

    assert entity_types.get("肝郁气滞") == "证型"
    assert entity_types.get("逍遥散") == "方剂"
    assert entity_types.get("柴胡") == "中药"
    assert entity_types.get("甘") == "五味"


# --------------------------------------------------------------------------- ③ 辨证
def test_differentiate_liver_qi_stagnation():
    from medtcm import differentiate

    cands = differentiate(["胁肋胀痛"], ["苔薄白"], ["脉弦"])
    assert cands, "应至少产出一个候选证型"
    top = cands[0]
    assert top.syndrome == "肝郁气滞"

    triples = {tuple(t) for t in top.evidence_triples}
    assert ("肝郁气滞", "证-症", "胁肋胀痛") in triples
    assert ("肝郁气滞", "证-舌象", "苔薄白") in triples
    assert ("肝郁气滞", "证-脉象", "脉弦") in triples

    assert top.formulas and top.formulas[0].name == "逍遥散"
    assert top.formulas[0].herbs, "应下钻到组成药味"


def test_differentiate_no_match_returns_empty():
    from medtcm import differentiate

    assert differentiate(["不存在的症状xyz"], [], []) == []


# --------------------------------------------------------------------------- ④ 审查
def test_review_formula_incompatibility():
    from medtcm import review_formula

    r = review_formula([
        {"name": "甘草", "dose": "10", "unit": "g"},
        {"name": "甘遂", "dose": "3", "unit": "g"},
    ])
    assert r.safe is False
    assert any(t[2] == "十八反" for t in r.incompatibilities)


def test_review_formula_dose_alert():
    from medtcm import review_formula

    r = review_formula([{"name": "附子", "dose": "20", "unit": "g"}])
    assert any("附子" in a["herb"] for a in r.dose_alerts)
    assert r.safe is False


def test_review_formula_strips_paozhi():
    """炙甘草 → 甘草（炮制剥离）后再查十八反，仍命中与甘遂的禁忌。"""
    from medtcm import review_formula

    r = review_formula([
        {"name": "炙甘草", "dose": "10", "unit": "g"},
        {"name": "甘遂", "dose": "3", "unit": "g"},
    ])
    assert any(t[2] == "十八反" for t in r.incompatibilities)


# --------------------------------------------------------------------------- ⑤ 问答
def test_qa_five_query_types():
    from medtcm import ask

    cases = [
        ("肝郁气滞常用哪些方剂？", "证→方", "逍遥散"),
        ("逍遥散由哪些药组成？", "方→药", "柴胡"),
        ("甘草的归经？", "药→归经", "心"),
        ("甘草的功效？", "药→功效", "补脾益气"),
        ("甘草的性味？", "药→性味", "甘"),
    ]
    for q, intent, expect in cases:
        r = ask(q)
        assert r["intent"] == intent, f"{q} -> intent={r['intent']}"
        assert expect in r["answer"], f"{q} -> answer={r['answer']}"
        assert r["evidence"]["documents"], "应返回文档来源"


# --------------------------------------------------------------------------- ⑥ 多跳 + 归经过滤
def test_qa_multi_hop_intent_parsing():
    """「证→方」裸关键词不再短路「证→方→药」多跳。"""
    from medtcm import TCMQA

    assert TCMQA().parse_intent("肝郁气滞的方剂里有哪些药？") == ("多跳", "肝郁气滞")
    # 纯问方仍命中「证→方」
    assert TCMQA().parse_intent("肝郁气滞常用哪些方剂？") == ("证→方", "肝郁气滞")


def test_qa_three_hop_meridian_filter():
    """3 跳 证→方→药→归经 + 按归经值过滤。"""
    from medtcm import TCMQA, build_tcm_knowledge_graph

    kg, _ = build_tcm_knowledge_graph()
    formula_herbs = set(kg.query_neighbors("逍遥散", "方-药"))

    r = TCMQA().ask("肝郁气滞的方剂里有哪些药归肝经？")
    assert r["intent"] == "多跳"
    herbs = {h for h in r["answer"].split("、") if h}
    assert herbs, "应返回归肝经的药味"
    assert herbs.issubset(formula_herbs), f"{herbs} 应 ⊆ 逍遥散组成"
    for h in herbs:
        assert "肝" in set(kg.query_neighbors(h, "药-归经")), f"{h} 应归肝经"


def test_differentiate_kidney_yang_deficiency():
    """肾阳虚术语命中：腰膝酸软+夜尿多+脉沉细 → 肾阳虚 而非肝肾阴虚/肾阳虚兼血瘀。"""
    from medtcm import differentiate

    cands = differentiate(["腰膝酸软", "夜尿多"], pulse=["脉沉细"])
    assert cands, "应产出候选证型"
    assert cands[0].syndrome == "肾阳虚"


# --------------------------------------------------------------------------- API 冒烟
def test_syndrome_api():
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    resp = client.post("/api/syndrome/differentiate", json={
        "symptoms": ["胁肋胀痛"], "tongue": ["苔薄白"], "pulse": ["脉弦"],
    })
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["ok"] is True
    assert body["candidates"]
    assert body["candidates"][0]["syndrome"] == "肝郁气滞"

    rev = client.post("/api/syndrome/review", json={
        "herbs": [{"name": "甘草", "dose": "10", "unit": "g"}, {"name": "甘遂", "dose": "3", "unit": "g"}],
    })
    assert rev.status_code == 200
    assert rev.json()["safe"] is False

    meta = client.get("/api/syndrome/meta")
    assert meta.status_code == 200
    assert meta.json()["syndrome_count"] >= 20


def test_qa_api():
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    resp = client.post("/api/qa/ask", json={"question": "甘草的归经？"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["ok"] is True
    assert body["intent"] == "药→归经"
    assert "心" in body["answer"]
