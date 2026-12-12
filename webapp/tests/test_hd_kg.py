"""血液透析知识库（hd_kg）的契约测试。

这套测试守的不是「能不能跑」，而是**能不能信**。知识库一旦把错的边、编的出处
放进去，后面的问答、选题、初稿全都会带着它一路走到投稿。

五类必须钉死的不变式：

1. **本体自洽**：关系定义域/值域里的类型必须存在；每个类型有中文名与定义。
2. **类型合法**：每条三元组的头尾类型落在该关系的 domain/range 里。
   这条抓的是「糖尿病 是 通路失功 的危险因素」被写成反方向这类**语义翻转**，
   它不会报错，只会让问答给出与事实相反的句子。
3. **出处可查**：每条边都有 source，且 source 在 sources 表里；等级在 evidence_levels 里。
4. **不编数字**：草稿里不得出现结果数值（P/AUC/HR/n=…），问答里出现的数字
   必须能在证据文本中找到（数字守卫）。
5. **权限与 PHI**：写入要么有密钥要么本机；带患者标识符的文本一律拒收。
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from app import hd_kg


@pytest.fixture()
def user_layer(tmp_path, monkeypatch):
    """把用户层指到临时目录，测完还原——绝不把测试数据留在 var/kg/。"""
    target = tmp_path / "hd_user.json"
    monkeypatch.setattr(hd_kg, "USER_FILE", target)
    yield target
    hd_kg.load(force=True)


# ---------------------------------------------------------------------------
# 一、本体自洽
# ---------------------------------------------------------------------------
def test_ontology_declares_types_and_labels() -> None:
    g = hd_kg.load()
    assert len(g.node_types) >= 10
    for key, t in g.node_types.items():
        assert t.get("cn"), f"{key} 缺中文名"
        assert t.get("definition"), f"{key} 缺定义（定义会直接进 LLM 上下文）"
        assert re.fullmatch(r"#[0-9a-fA-F]{6}", t.get("color") or ""), f"{key} 颜色不合法"


def test_relation_domain_range_types_exist() -> None:
    g = hd_kg.load()
    for key, r in g.rel_types.items():
        for side in ("domain", "range"):
            for t in r.get(side) or []:
                assert t in g.node_types, f"{key}.{side} 引用了不存在的类型 {t}"
        assert r.get("cn"), f"{key} 缺中文谓词"


def test_evidence_levels_are_ranked() -> None:
    g = hd_kg.load()
    levels = g.onto["evidence_levels"]
    assert levels["guideline"]["rank"] > levels["cohort"]["rank"] > levels["expert"]["rank"]


# ---------------------------------------------------------------------------
# 二、三元组：类型合法 + 有出处 + 无重复
# ---------------------------------------------------------------------------
def test_every_triple_has_valid_source_and_level() -> None:
    g = hd_kg.load()
    assert g.edges, "知识库为空"
    for e in g.edges:
        assert e["source"] in g.sources, f"{e['head']}-[{e['rel']}]->{e['tail']} 的出处不存在"
        assert e["level"] in g.onto["evidence_levels"], f"未定义的证据等级 {e['level']}"
        assert g.sources[e["source"]].get("title"), "出处缺标题，无法引用"


def test_no_type_violations() -> None:
    """头尾类型必须落在 domain/range 内。这条是语义翻转的守门人。"""
    g = hd_kg.load()
    bad = []
    for e in g.edges:
        r = g.rel_types[e["rel"]]
        ht, tt = g.nodes[e["head"]]["type"], g.nodes[e["tail"]]["type"]
        if r.get("domain") and ht not in r["domain"]:
            bad.append(f"{g.nodes[e['head']]['name']} -[{e['rel']}]-> {g.nodes[e['tail']]['name']}"
                       f"（头类型 {ht} 不在 domain）")
        if r.get("range") and tt not in r["range"]:
            bad.append(f"{g.nodes[e['head']]['name']} -[{e['rel']}]-> {g.nodes[e['tail']]['name']}"
                       f"（尾类型 {tt} 不在 range）")
    assert not bad, "类型不合法：" + "；".join(bad[:5])


def test_no_isolated_nodes_or_self_loops() -> None:
    g = hd_kg.load()
    isolated = [n["name"] for n in g.nodes.values() if g.degree(n["id"]) == 0]
    assert not isolated, f"这些实体没有任何关系，检索到也没内容：{isolated}"
    for e in g.edges:
        assert e["head"] != e["tail"], "自环边没有信息量"


def test_no_duplicate_triples() -> None:
    """去重键是「头+关系+尾+出处」。

    同一结论被两部指南支持属于证据叠加，应当并存；同出处重复登记才是脏数据。
    """
    g = hd_kg.load()
    keys = [(e["head"], e["rel"], e["tail"], e["source"]) for e in g.edges]
    dup = {k for k in keys if keys.count(k) > 1}
    assert not dup, f"重复三元组：{list(dup)[:3]}"


def test_seed_has_no_placeholder_entities() -> None:
    """种子库不得出现「某某/待补/TBD」这类占位实体——它们会被当成真实证据。"""
    raw = json.loads(Path(hd_kg.SEED_FILE).read_text(encoding="utf-8"))
    for e in raw["entities"]:
        bad = [w for w in ("待补", "TBD", "xxx", "示例研究") if w in str(e.get("name"))]
        assert not bad, f"实体「{e.get('name')}」是占位项"


# ---------------------------------------------------------------------------
# 三、问答：证据可追溯、方向正确、不编数字
# ---------------------------------------------------------------------------
def test_answer_cites_every_used_source() -> None:
    r = hd_kg.ask("内瘘狭窄怎么治疗？", use_llm=False)
    assert r["mode"] == "evidence_only"
    assert r["triples"], "应检索到证据"
    used = {t["source"] for t in r["triples"]}
    cited = {c["id"] for c in r["citations"]}
    assert used <= cited, "有证据没列出来源"
    for t in r["triples"]:
        assert t["sentence"] and t["source"]


def test_unknown_question_says_so_instead_of_guessing() -> None:
    r = hd_kg.ask("量子纠缠对股票市场的影响", use_llm=False)
    assert r["mode"] == "no_evidence"
    assert "没有匹配" in r["answer"]
    assert r["triples"] == [] and r["citations"] == []


def test_risk_factor_direction_is_not_reversed() -> None:
    """「低血压是血栓形成的危险因素」不能读成「血栓形成是低血压的危险因素」。

    这类翻转在语法上完全通顺，只有对照临床事实才能发现，所以必须写成断言。
    """
    forward = hd_kg.ask("内瘘血栓形成的原因是什么？", use_llm=False)["answer"]
    assert "内瘘血栓形成的危险因素包括透析中低血压" in forward
    backward = hd_kg.ask("透析中低血压会怎样？", use_llm=False)["answer"]
    assert "透析中低血压是内瘘血栓形成的危险因素" in backward
    assert "内瘘血栓形成是透析中低血压" not in backward


def test_llm_failure_degrades_instead_of_erroring(monkeypatch) -> None:
    """模型挂了不是错误：降级为证据原文，并说明原因。"""
    monkeypatch.setattr(hd_kg, "_llm", lambda *a, **k: (None, "未配置大模型"))
    r = hd_kg.ask("内瘘狭窄怎么治疗？", use_llm=True)
    assert r["mode"] == "evidence_only"
    assert "未配置大模型" in (r["warning"] or "")
    assert r["triples"], "降级后仍应给出证据句"


def test_llm_answer_with_invented_number_is_flagged(monkeypatch) -> None:
    """模型编了个 AUC，必须被数字守卫抓到并暴露给用户。"""
    monkeypatch.setattr(hd_kg, "_llm",
                        lambda *a, **k: ("内瘘狭窄可用 PTA 治疗，AUC 达 0.93〔S1〕", ""))
    r = hd_kg.ask("内瘘狭窄怎么治疗？", use_llm=True)
    assert r["mode"] == "llm"
    assert "0.93" in r["unverified_numbers"]


def test_llm_prompt_marks_unverified_sources() -> None:
    """提示词里必须写明「出处待核对」，否则模型会把待核出处当成确定引用。"""
    msgs = hd_kg._llm_messages("q", "证据", [{"id": "S1", "title": "t", "org": "o",
                                              "year": 2020, "verified": False}])
    assert "出处待核对" in msgs[0]["content"]
    assert "只能使用下面给出的证据" in msgs[0]["content"]


def test_number_guard_flags_numbers_absent_from_evidence() -> None:
    ev = "内瘘狭窄可采用经皮腔内血管成形术治疗〔S1〕"
    assert "0.88" in hd_kg._unsupported_numbers("AUC 达 0.88，效果良好", ev)
    # 证据里有的数字与年份不算可疑
    assert hd_kg._unsupported_numbers("KDOQI 2019 推荐〔S1〕", ev + " 2019") == []


# ---------------------------------------------------------------------------
# 四、论文链路：不编结果、引用可对回来源
# ---------------------------------------------------------------------------
def test_topics_have_actionable_fields_and_diversity() -> None:
    data = hd_kg.topics(limit=6)
    assert data["topics"], "种子库应能推出至少一个选题"
    kind_count: dict[str, int] = {}
    for t in data["topics"]:
        for key in ("title", "why", "design", "journals", "data_needed", "gaps", "anchors"):
            assert t.get(key), f"选题缺字段 {key}"
        assert 0 <= t["feasibility"] <= 100 and 0 <= t["novelty"] <= 100
        kind_count[t["kind"]] = kind_count.get(t["kind"], 0) + 1
    assert max(kind_count.values()) <= 2, "同一模板刷屏，等于没筛"


def test_outline_covers_imrad() -> None:
    o = hd_kg.outline()
    names = " ".join(s["name"] for s in o["sections"])
    for need in ("Abstract", "Introduction", "Methods", "Results", "Discussion"):
        assert need in names


def test_draft_has_no_fabricated_results() -> None:
    """草稿只给结构。出现结果数值即失败——这是整个模块最硬的底线。"""
    md = hd_kg.draft()["markdown"]
    assert "【待填" in md
    patterns = (
        r"P\s*[=＝]\s*0?\.\d+",
        r"AUC\s*[=＝]?\s*0?\.\d+",
        r"HR\s*[=＝]\s*\d",
        r"\d+\s*例",
        r"n\s*[=＝]\s*\d{2,}",
    )
    for pat in patterns:
        assert not re.search(pat, md), f"草稿里出现了结果数值：{pat}"


def test_draft_citations_resolve_to_sources() -> None:
    g = hd_kg.load()
    md = hd_kg.draft()["markdown"]
    used = set(re.findall(r"〔(S\d+)", md))
    assert used, "草稿应至少引用一条证据"
    for sid in used:
        assert sid in g.sources, f"草稿引用了不存在的来源 {sid}"


def test_evidence_table_sorted_by_strength() -> None:
    e = hd_kg.evidence_table(["内瘘狭窄"])
    assert e["rows"]
    ranks = [r["evidence_rank"] for r in e["rows"]]
    assert ranks == sorted(ranks, reverse=True), "证据表应按等级从高到低"
    assert all(r["usable_for"] for r in e["rows"]), "每条证据要说明能写进哪一节"


# ---------------------------------------------------------------------------
# 五、入库：PHI 闸门与权限
# ---------------------------------------------------------------------------
def test_ingest_rejects_phi(user_layer) -> None:
    with pytest.raises(PermissionError) as exc:
        hd_kg.ingest({"source": {"id": "S90", "title": "含 PHI"},
                      "text": "患者：张三，56岁，住院号：A123456，内瘘狭窄采用 PTA 治疗。"})
    assert "身份信息" in str(exc.value)


def test_ingest_requires_source(user_layer) -> None:
    with pytest.raises(ValueError):
        hd_kg.ingest({"source": {"title": "无编号"}, "triples": [["内瘘狭窄", "TREATED_BY", "PTA"]]})
    with pytest.raises(ValueError):
        hd_kg.ingest({"source": {"id": "S91"}, "triples": [["内瘘狭窄", "TREATED_BY", "PTA"]]})


def test_ingest_rejects_unknown_entity(user_layer) -> None:
    with pytest.raises(ValueError) as exc:
        hd_kg.ingest({"source": {"id": "S92", "title": "t"},
                      "triples": [["不存在的实体", "TREATED_BY", "PTA"]]})
    assert "不在本体" in str(exc.value)


def test_ingest_roundtrip(user_layer) -> None:
    r = hd_kg.ingest({"source": {"id": "S93", "title": "某中心队列 2026", "org": "selftest",
                                 "year": 2026, "type": "cohort", "evidence_level": "cohort"},
                      "triples": [["内瘘狭窄", "TREATED_BY", "药物涂层球囊"]]}, actor="pytest")
    assert r["added_triples"] == 1
    g = hd_kg.load(force=True)
    assert any(e["head"] == "stenosis" and e["tail"] == "dcb" and e["source"] == "S93"
               for e in g.edges), "导入后应能检索到"
    assert user_layer.is_file()


# ---------------------------------------------------------------------------
# 六、HTTP 层：权限与异常语义
# ---------------------------------------------------------------------------
def test_api_read_endpoints() -> None:
    from fastapi.testclient import TestClient

    from app.main import app

    c = TestClient(app)
    assert c.get("/api/hd/overview").json()["stats"]["edges"] > 0
    assert c.get("/api/hd/search", params={"q": "狭窄"}).json()["hits"]
    assert c.get("/api/hd/graph", params={"seed": "内瘘狭窄"}).json()["stats"]["nodes"] > 0
    assert c.post("/api/hd/ask", json={"question": "内瘘狭窄怎么治疗", "use_llm": False}).json()["mode"] == "evidence_only"
    assert c.get("/api/hd/topics").json()["topics"]
    assert c.post("/api/hd/outline", json={"kind": "external_validation"}).json()["sections"]
    assert c.get("/api/hd/evidence").json()["rows"]
    assert c.post("/api/hd/draft", json={}).json()["markdown"]
    assert "MERGE" in c.get("/api/hd/cypher").json()["cypher"]


def test_api_write_requires_key_or_localhost(monkeypatch, user_layer) -> None:
    """测试客户端不是回环地址；未配密钥时必须 403。配了密钥后要求头一致。"""
    from fastapi.testclient import TestClient

    from app.main import app

    monkeypatch.delenv("KUNAI_HD_WRITE_KEY", raising=False)
    c = TestClient(app)
    body = {"source": {"id": "S95", "title": "t"}, "triples": [["内瘘狭窄", "TREATED_BY", "PTA"]]}
    assert c.post("/api/hd/ingest", json=body).status_code == 403

    monkeypatch.setenv("KUNAI_HD_WRITE_KEY", "k-123")
    assert c.post("/api/hd/ingest", json=body).status_code == 403
    r = c.post("/api/hd/ingest", json=body, headers={"X-Kunai-API-Key": "k-123"})
    assert r.status_code == 200


def test_api_rejects_bad_payload() -> None:
    from fastapi.testclient import TestClient

    from app.main import app

    c = TestClient(app)
    assert c.post("/api/hd/ask", json={"question": ""}).status_code == 422
    assert c.post("/api/hd/outline", json={"kind": "not-a-kind"}).status_code == 422
    assert c.post("/api/hd/ask", json={"question": "   "}).status_code == 400


# ---------------------------------------------------------------------------
# 七、核对：书目 vs 结论，两件事不能混
# ---------------------------------------------------------------------------
def test_verification_report_separates_two_levels() -> None:
    """书目可核 ≠ 结论已核。库里现在 2 个来源书目已核、0 个结论已核。"""
    rep = hd_kg.overview()["verification"]
    assert rep["literature_sources"] >= 4
    assert rep["bib_verified"] >= 2, rep
    assert rep["content_checked"] <= rep["bib_verified"], "结论已核不可能多于书目已核"
    assert "S5" in rep["expert_sources"], "内部归纳的专家条目不应计入文献核对"
    assert rep["unchecked_edges"] > 0, "还有未做结论核对的边"
    assert "不可互相替代" in rep["how_to"]


def test_key_guidelines_have_pmid_or_doi() -> None:
    """KDOQI 2019 与国内共识必须有可查的标识符，否则「已核」无从复现。"""
    g = hd_kg.load()
    kdoqi = g.sources["S1"]
    assert kdoqi["pmid"] == "32778223"
    assert kdoqi["doi"] == "10.1053/j.ajkd.2019.12.001"
    assert "Suppl 2" in kdoqi["locator"], "卷期页写错过一次（Suppl 1 → Suppl 2）"
    cn = g.sources["S2"]
    assert cn["doi"].startswith("10.3969/j.issn.1671-4091")
    assert "365-381" in cn["locator"]


def test_verify_requires_quote_and_locator(user_layer) -> None:
    with pytest.raises(ValueError) as exc:
        hd_kg.verify_source("S1", quote="推荐 AVF", locator="Guideline 4.1")
    assert "引文太短" in str(exc.value)
    with pytest.raises(ValueError):
        hd_kg.verify_source("S1", quote="这是一段足够长的原文引文，用来证明核对的是具体条目内容",
                            locator="  ")
    with pytest.raises(KeyError):
        hd_kg.verify_source("S999", quote="这是一段足够长的原文引文，用来证明核对的是具体条目",
                            locator="x")


def test_verify_then_revoke(user_layer) -> None:
    """贴了引文才让来源的 content_checked 变 true；撤销后回到 false。

    关键不变式：**来源级核对不改变任何一条边的核对状态**。S1 挂着 46 条关系，
    贴一句 KDOQI 原文就宣布 46 条全部核实，等于替作者盖章他没读过的条目。
    """
    before = hd_kg.overview()["verification"]
    quote = ("KDOQI considers it reasonable that a physical examination focused on vascular "
             "anatomy be the basis for the initial assessment of vascular access creation.")
    r = hd_kg.verify_source("S1", quote=quote, locator="Guideline 7.1", by="pytest")
    assert r["ok"] and r["verification"]["content_checked"] == before["content_checked"] + 1
    assert r["verification"]["unchecked_edges"] == before["unchecked_edges"], \
        "来源级核对不能把该来源下的关系整体标成已核"
    assert r["verification"]["checked_edges"] == before["checked_edges"]
    g = hd_kg.load()
    assert g.sources["S1"]["content_checked"] is True
    assert g.sources["S1"]["content_quote"].startswith("KDOQI considers it reasonable")

    r2 = hd_kg.verify_source("S1", quote="", locator="", by="pytest", revoke=True)
    assert r2["verification"]["content_checked"] == before["content_checked"]


# ---------------------------------------------------------------------------
# 八、逐条核对：一条关系一次盖章
# ---------------------------------------------------------------------------
def _first_edge(sid: str = "S1") -> dict:
    g = hd_kg.load()
    return next(e for e in g.edges if e["source"] == sid)


def test_edge_verify_marks_only_that_edge(user_layer) -> None:
    """核一条关系，只翻这一条；同来源的其它关系一概不动。"""
    edge = _first_edge()
    hd_kg.verify_source("S1", quote="KDOQI considers it reasonable that each patient with "
                                    "progressive CKD should have an individualized Life-Plan.",
                        locator="Guideline 1.1", by="pytest")
    before = hd_kg.overview()["verification"]
    r = hd_kg.verify_edge(edge["head"], edge["rel"], edge["tail"],
                          quote="Stenosis most commonly occurs at the anastomosis of the "
                                "arteriovenous access.", locator="Guideline 4.1", by="pytest")
    assert r["ok"] is True
    assert r["edge"]["content_checked"] is True
    assert r["verification"]["checked_edges"] == before["checked_edges"] + 1
    assert r["verification"]["unchecked_edges"] == before["unchecked_edges"] - 1
    g = hd_kg.load()
    others = [e for e in g.edges
              if e["source"] == "S1" and (e["head"], e["rel"], e["tail"])
              != (edge["head"], edge["rel"], edge["tail"])]
    assert not any(e.get("content_checked") for e in others), "同来源的其它边被连坐"

    hd_kg.verify_edge(edge["head"], edge["rel"], edge["tail"], quote="", locator="",
                      by="pytest", revoke=True)
    assert hd_kg.overview()["verification"]["checked_edges"] == before["checked_edges"]


def test_edge_verify_requires_source_check_first(user_layer) -> None:
    """来源还没核过就逐条核，等于跳过原文直接盖章，必须拒绝。"""
    edge = _first_edge("S2")
    with pytest.raises(ValueError) as exc:
        hd_kg.verify_edge(edge["head"], edge["rel"], edge["tail"],
                          quote="这是一段足够长的原文引文用来证明具体条目的内容",
                          locator="第3章", by="pytest")
    assert "来源级核对" in str(exc.value)


def test_edge_verify_validates_quote_locator_and_triple(user_layer) -> None:
    hd_kg.verify_source("S1", quote="KDOQI considers it reasonable to conduct an annual "
                                    "review of each patient's individualized Life-Plan.",
                        locator="Guideline 1.2", by="pytest")
    edge = _first_edge()
    with pytest.raises(ValueError) as e1:
        hd_kg.verify_edge(edge["head"], edge["rel"], edge["tail"], quote="短", locator="x")
    assert "引文太短" in str(e1.value)
    with pytest.raises(ValueError) as e2:
        hd_kg.verify_edge(edge["head"], edge["rel"], edge["tail"],
                          quote="这是一段足够长的原文引文用来证明具体条目的内容", locator=" ")
    assert "条目定位" in str(e2.value)
    with pytest.raises(KeyError):
        hd_kg.verify_edge("stenosis", "MADE_UP_REL", "anastomosis",
                          quote="这是一段足够长的原文引文用来证明具体条目的内容", locator="x")


def test_edge_verify_accepts_chinese_names(user_layer) -> None:
    """界面上人看到的是中文名，接口就得能吃中文名（后端归一化到 id）。"""
    g = hd_kg.load()
    edge = _first_edge()
    hd_kg.verify_source("S1", quote="KDOQI considers it reasonable to protect all central and "
                                    "peripheral arteries and veins from damage whenever possible.",
                        locator="Guideline 6.10", by="pytest")
    r = hd_kg.verify_edge(g.nodes[edge["head"]]["name"], edge["rel"],
                          g.nodes[edge["tail"]]["name"],
                          quote="Vessel preservation is a key principle of access planning.",
                          locator="Guideline 6.10", by="pytest")
    assert r["edge"]["content_checked"] is True


def test_report_lists_edges_to_check_next(user_layer) -> None:
    """界面要知道「先核哪几条」，所以报告要带按度数排序的样本。"""
    rep = hd_kg.overview()["verification"]
    sample = rep["pending_edge_sample"]
    assert 0 < len(sample) <= 8
    for row in sample:
        assert row["head_name"] and row["tail_name"] and row["rel_cn"] and row["source"]
    assert rep["edges_total"] == rep["checked_edges"] + rep["unchecked_edges"]


# ---------------------------------------------------------------------------
# 九、出处与等级不符：先修出处，再谈核对
# ---------------------------------------------------------------------------
def test_level_mismatch_flags_wrongly_sourced_edges() -> None:
    """指南来源下挂着队列/机制结论——这类边核也核不出来，必须单列。"""
    rep = hd_kg.overview()["verification"]
    mm = rep["level_mismatch"]
    assert rep["level_mismatch_count"] == len(mm)
    assert len(mm) >= 2, [m["head"] for m in mm]

    g = hd_kg.load()
    for m in mm:
        src = g.sources[m["source"]]
        assert m["edge_level"] != m["source_level"], "等级相同就不该报"
        assert src["type"] != "expert", "专家归纳不进文献核对"
        assert m["head_name"] and m["tail_name"] and m["rel_cn"]
        assert "对不上" in m["why"]


def test_mismatch_cases_are_the_expected_ones() -> None:
    """钉住当前仍未解决的：远红外线（待查共识）与通路相关住院（需 USRDS 类数据）。

    另两条（PLR、剪切力）已按候选文献补来源并改指向，**不应再出现在未解决清单里**。
    """
    rep = hd_kg.overview()["verification"]
    keys = {(m["head"], m["rel"], m["tail"]) for m in rep["level_mismatch"]}
    assert ("far_infrared", "APPLIES_TO", "mhd") in keys, "专家做法不该挂在指南下"
    assert ("access_hospitalization", "ASSOCIATED_WITH", "access_failure") in keys
    assert ("plr", "PREDICTS", "access_failure") not in keys, "已补 S11，不该还算不符"
    assert ("shear_stress", "OCCURS_AT", "anastomosis") not in keys, "已补 S6"


def test_pending_sample_excludes_mismatched_edges() -> None:
    """待核清单里不能出现出处存疑的边，否则第一步就让人白翻 PDF。"""
    rep = hd_kg.overview()["verification"]
    bad = {(m["head"], m["rel"], m["tail"]) for m in rep["level_mismatch"]}
    for row in rep["pending_edge_sample"]:
        assert (row["head"], row["rel"], row["tail"]) not in bad, row


def test_mismatch_does_not_block_verification_but_is_reported(user_layer) -> None:
    """出处存疑不禁止核对（人可能查证指南确实提到过），但报告里得一直看得见。"""
    hd_kg.verify_source("S1", quote="KDOQI considers it reasonable that a physical examination "
                                    "focused on vascular anatomy be the basis for the initial "
                                    "assessment and planning of vascular access creation.",
                        locator="Guideline 7.1", by="pytest")
    r = hd_kg.verify_edge("access_hospitalization", "ASSOCIATED_WITH", "access_failure",
                          quote="Vascular access failure is a leading cause of hospitalization in "
                                "hemodialysis patients.",
                          locator="Guideline 7.1", by="pytest")
    assert r["ok"] is True
    assert r["verification"]["level_mismatch_count"] >= 2, "核过之后仍要暴露出处问题"


# ---------------------------------------------------------------------------
# 十、离线核对清单
# ---------------------------------------------------------------------------
def test_review_sheet_covers_every_countable_edge() -> None:
    """一条不多一条不少：可计入核对的关系都要在表里，专家归纳的来源不该出现。"""
    rep = hd_kg.overview()["verification"]
    r = hd_kg.review_sheet()
    md = r["markdown"]
    # 只数「关系行」：序号在第一格；补录来源表的第一格是 S##，不算关系
    rowlike = [ln for ln in md.splitlines()
               if re.match(r"^\| \d+ \|", ln)
               and any(s in ln for s in ("| 待核 |", "| 出处存疑 |", "| 已核 |"))]
    assert len(rowlike) == rep["edges_total"], (len(rowlike), rep["edges_total"])
    assert r["stats"]["edges"] == rep["edges_total"]
    assert r["stats"]["mismatch"] == rep["level_mismatch_count"]
    assert "S5" not in md.split("## 提交方式")[0].split("## 〇")[0], "专家归纳不应计入核对清单"


def test_review_sheet_leaves_quote_column_empty() -> None:
    """引文列必须空着——预填任何一句都会让「核对」变成抄写。"""
    md = hd_kg.review_sheet()["markdown"]
    assert "引文（读原文时贴）" in md
    in_edge = False
    checked = 0
    for ln in md.splitlines():
        if ln.startswith("## "):
            in_edge = bool(re.match(r"^## S\d", ln))   # 只有「按来源分组」的小节才是关系表
            continue
        if in_edge and re.match(r"^\| \d+ \|", ln):
            checked += 1
            assert ln.rstrip().endswith("|  |  |"), ln
    assert checked >= 30, f"没走进关系表（只查了 {checked} 行）"


def test_review_sheet_api() -> None:
    from fastapi.testclient import TestClient

    from app.main import app

    r = TestClient(app).get("/api/hd/review-sheet")
    assert r.status_code == 200
    d = r.json()
    assert d["ok"] and d["filename"].startswith("逐条核对清单_")
    assert "提交方式" in d["markdown"]


# ---------------------------------------------------------------------------
# 十一、整改建议：15 条出处存疑各给一个去向
# ---------------------------------------------------------------------------
def test_resourcing_covers_every_mismatched_edge() -> None:
    """每条出处存疑的边都要有处置；缺一条就是「不知道该查哪篇」，不许默认成降级。"""
    plan = hd_kg.resourcing_plan()
    rep = hd_kg.overview()["verification"]
    assert len(plan["items"]) == rep["level_mismatch_count"]
    assert plan["unplanned"] == [], f"还没定处置：{plan['unplanned']}"
    for it in plan["items"]:
        assert it["decision"] in hd_kg.DECISIONS, it
        assert it["decision_label"] and it["fix_why"], it
        assert it["head_name"] and it["tail_name"] and it["rel_cn"]


def test_resourcing_entries_are_not_stale() -> None:
    """建议文件与图谱必须对得上，三种状态各自成立：

    * 未处理的条目 → 边必须在图上，且仍在不符清单里
    * ``resolved``（已补来源并改指向）→ 边在图上，但**不再**不符
    * ``applied``（已删除）→ 边**不在**图上

    三种混起来最容易出的错是「标了已解决其实没动」，所以逐条对。
    """
    g = hd_kg.load()
    live = {f"{e['head']}|{e['rel']}|{e['tail']}" for e in g.edges}
    mismatch = {f"{m['head']}|{m['rel']}|{m['tail']}"
                for m in hd_kg.overview()["verification"]["level_mismatch"]}
    plan = hd_kg._resourcing()
    pending_dead = [k for k, v in plan.items()
                    if not v.get("applied") and not v.get("resolved") and k not in live]
    applied_alive = [k for k, v in plan.items() if v.get("applied") and k in live]
    resolved_dead = [k for k, v in plan.items()
                     if v.get("resolved") and not v.get("applied") and k not in live]
    resolved_still_bad = [k for k, v in plan.items() if v.get("resolved") and k in mismatch]
    assert pending_dead == [], f"建议里指向了图里已不存在的边：{pending_dead}"
    assert applied_alive == [], f"标了已执行但边还在：{applied_alive}"
    assert resolved_dead == [], f"标了已补来源但边没了：{resolved_dead}"
    assert resolved_still_bad == [], f"标了已补来源但出处仍不符：{resolved_still_bad}"


def test_applied_drops_are_really_gone() -> None:
    """执行过的删除要真的落到图上，且不能留孤立实体——孤立节点等于检索得到、点开没内容。"""
    g = hd_kg.load()
    live = {f"{e['head']}|{e['rel']}|{e['tail']}" for e in g.edges}
    for key, rec in hd_kg._resourcing().items():
        if rec.get("applied"):
            assert rec["decision"] == "drop", f"{key} 已执行但不是删除类处置"
            assert key not in live, f"{key} 标了已执行却还在图上"
    assert not [n["name"] for n in g.nodes.values() if g.degree(n["id"]) == 0]


def test_resourcing_queries_only_where_needed() -> None:
    """要补文献的必须给检索式；决定删除的不必给（也别留半句检索式让人误会）。"""
    items = hd_kg.resourcing_plan()["items"]
    for it in items:
        if it["decision"] in ("adopt_primary", "degrade"):
            assert len(it["query"]) >= 20, it["key"]
            assert "AND" in it["query"] or "OR" in it["query"], it["key"]
        if it["decision"] == "drop":
            assert it["query"] == "", it["key"]


def test_resourcing_decisions_have_both_kinds() -> None:
    """决策记录里三类都要留得住：补文献、降级、删除。

    待办清单（``resourcing_plan``）只含**还没解决**的，所以不能拿它统计全局——
    已补来源的 10 条会从待办里消失。全局看 ``_resourcing()``。
    """
    plan = hd_kg.resourcing_plan()
    c = plan["counts"]
    assert c.get("adopt_primary", 0) > 0 and c.get("degrade", 0) > 0

    allrec = hd_kg._resourcing()
    assert allrec["plr|PREDICTS|access_failure"]["decision"] == "adopt_primary"
    assert allrec["far_infrared|APPLIES_TO|mhd"]["decision"] == "degrade"

    applied = {k: v for k, v in allrec.items() if v.get("applied")}
    assert applied, "删除类处置执行后必须留记录"
    for k, v in applied.items():
        assert v["decision"] == "drop", k
        assert v.get("why"), k

    resolved = {k: v for k, v in allrec.items() if v.get("resolved")}
    assert len(resolved) >= 8, f"已补来源的记录太少：{len(resolved)}"
    for k, v in resolved.items():
        assert v["decision"] == "adopt_primary", k
        assert v["resolved"].get("source", "").startswith("S"), k


def test_review_sheet_carries_decisions_and_queries() -> None:
    """清单里要能直接看到「这条该怎么处理」「去哪搜」，以及「哪些已经删了」。"""
    md = hd_kg.review_sheet()["markdown"]
    assert "建议处置" in md and "补文献检索式（PubMed）" in md
    assert "补原始研究" in md and "降级" in md
    assert "已执行的处置" in md and "已从种子库移除" in md, "删除要留档，不能悄悄消失"
    assert "补录：新增来源" in md, "换来源后要给出待核的书目清单"
    # 表格列不能因为建议文本里的竖线而错位（转义后的 \| 不算分隔符）
    head = next(ln for ln in md.splitlines() if ln.startswith("| # | 关系 | 该边"))
    ncol = len(re.findall(r"(?<!\\)\|", head))
    for ln in md.splitlines():
        if ln.startswith("| ") and "—" in ln and "→" in ln:
            assert len(re.findall(r"(?<!\\)\|", ln)) == ncol, ln


def test_candidate_papers_are_marked_as_unchecked() -> None:
    """候选文献只能标「可能支撑」：全文未读、条目未核，bib 来源要能分辨。

    遍历决策记录而不是待办清单：已补来源的 10 条会从待办里消失，
    拿待办统计会让「候选有多少篇」随时变成 0。
    """
    seen = 0
    for key, it in hd_kg._resourcing().items():
        for c in it.get("candidates") or []:
            seen += 1
            assert c["pmid"].isdigit(), key
            assert c["title"] and c["journal"] and c["year"], key
            assert c["fits"], key
            assert c["content"] == "unchecked", "候选不能自带「已核」"
            assert c["bib"] in ("pubmed-page", "reference-list", "third-party-index"), key
    assert seen >= 8, f"候选太少（{seen}），等于没做"


def test_candidates_only_where_paper_is_needed() -> None:
    """删除类处置不该挂候选——都不打算用了，还给文献是自相矛盾。"""
    for key, it in hd_kg._resourcing().items():
        if it["decision"] == "drop":
            assert not (it.get("candidates") or []), key


def test_review_sheet_lists_new_sources_as_pending() -> None:
    """补进来的来源必须在清单里露头，且标明「书目待核 / 条目未读」。

    只有候选、没有这一节时，读者会以为「换了个来源就完事了」——
    实际上 S6–S13 的卷期页一次检索都没复核。
    """
    md = hd_kg.review_sheet()["markdown"]
    assert "补录：新增来源" in md and "书目与条目均待核" in md
    for pmid in ("36140317", "28449305", "18228158"):
        assert pmid in md, f"{pmid} 应在补录表里"
    rows = [ln for ln in md.splitlines() if ln.startswith("| S1") or ln.startswith("| S6")
            or ln.startswith("| S13")]
    assert rows, "补录表没有数据行"
    for ln in rows:
        assert "| 待核 | 未读 |" in ln, ln


def test_contradicted_edge_is_dropped_not_sourced() -> None:
    """检索把人打回来时，处置要跟着改：人体数据不支持就别硬找一篇来撑。

    「尿毒症毒素→微炎症」在 129 例横断面研究（25051062）里与 hsCRP/IL-1β/IL-6/TNF-α
    均无关联。继续 adopt_primary 等于让作者去找一篇支持自己的文章——那是选择性引用。
    这条边已按处置从种子库删除，记录留在 hd_resourcing.json。
    """
    rec = hd_kg._resourcing()["uremic_toxin|LEADS_TO|inflammation"]
    assert rec["decision"] == "drop"
    assert rec.get("applied"), "处置已执行，必须留执行记录"
    assert "25051062" in rec["why"] or "无关联" in rec["why"]
    assert not rec.get("candidates"), "都说要删了还挂候选，自相矛盾"
    g = hd_kg.load()
    assert "uremic_toxin" not in g.nodes, "删边后孤立实体要一并移除"


def test_conflicting_evidence_is_kept_together() -> None:
    """D-二聚体：支持与反对两篇都在。只留支持自己的那篇，就是在做选择性引用。

    这条边已改引 S13（支持方），但**反对那篇仍留在决策记录里**——
    来源换了不等于可以把反证据删掉。
    """
    it = hd_kg._resourcing()["ddimer|ASSOCIATED_WITH|thrombosis_event"]
    assert it.get("resolved", {}).get("source") == "S13"
    pmids = {c["pmid"] for c in it.get("candidates") or []}
    assert {"18228158", "31705787"} <= pmids, pmids
    neg = next(c for c in it["candidates"] if c["pmid"] == "31705787")
    assert "无" in neg["fits"] and "关联" in neg["fits"], neg["fits"]


def test_api_edge_verify_requires_write_key(user_layer, monkeypatch) -> None:
    from fastapi.testclient import TestClient

    from app.main import app

    edge = _first_edge()
    body = {"head": edge["head"], "rel": edge["rel"], "tail": edge["tail"],
            "quote": "这是一段足够长的原文引文用来证明具体条目的内容", "locator": "Guideline 4.1"}
    monkeypatch.delenv("KUNAI_HD_WRITE_KEY", raising=False)
    c = TestClient(app)
    assert c.post("/api/hd/edge-verify", json=body).status_code == 403
    monkeypatch.setenv("KUNAI_HD_WRITE_KEY", "k-ok")
    # 来源未核 → 400，不是 500
    assert c.post("/api/hd/edge-verify", json=body,
                  headers={"X-Kunai-API-Key": "k-ok"}).status_code == 400


def test_api_verify_requires_write_key(user_layer, monkeypatch) -> None:
    from fastapi.testclient import TestClient

    from app.main import app

    monkeypatch.delenv("KUNAI_HD_WRITE_KEY", raising=False)
    c = TestClient(app)
    body = {"source_id": "S1", "quote": "这是一段足够长的原文引文用来证明核对的具体条目内容",
            "locator": "Guideline 1"}
    assert c.post("/api/hd/verify", json=body).status_code == 403
    monkeypatch.setenv("KUNAI_HD_WRITE_KEY", "k-ok")
    assert c.post("/api/hd/verify", json=body,
                  headers={"X-Kunai-API-Key": "k-ok"}).status_code == 200
