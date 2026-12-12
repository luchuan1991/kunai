"""稿件骨架（manuscript）的契约与不变式。

这个文件的核心目的是锁住一条底线：
**骨架里不能有任何编造的数字、结论或参考文献。**

AI 代写医学论文最危险的问题不是文笔，而是它会把不存在的样本量、P 值和文献
写得像真的。所以这里用断言把"只给占位符"钉死——任何人想把一个看起来漂亮的
数字写进模板，测试就红。
"""
from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from app import manuscript, paper_plan
from app.main import app

# 业务逻辑测试，用匿名请求；鉴权中间件由 test_security.py 覆盖（见 conftest._security_mode）
KUNAI_TEST_SECURITY = "off"

client = TestClient(app)


def _prof(**kw):
    base = {"rows": 420, "n_cols": 14, "n_numeric": 9, "n_categorical": 4,
            "has_duration": True, "has_event": True}
    base.update(kw)
    return base


# ---------------------------------------------------------------------------
# 一、不编造（本文件最重要的一组）
# ---------------------------------------------------------------------------
def test_no_real_numbers_in_scaffold() -> None:
    """骨架里除结构编号外不应出现具体数字。

    允许的：序号（图 1、第 2 步）、规范年份（TRIPOD+AI、STROBE 2020）。
    禁止的：样本量、P 值、AUC、百分比等看起来像研究结果的数字。
    """
    # 形如 "312 例"、"P = 0.03"、"AUC 0.88"、"85.6%" 的数字串
    suspicious = re.compile(
        r"(?<![\w.])(\d{2,})\s*例|P\s*[=＝]\s*0?\.\d+|AUC\s*(?:为|[:：])?\s*0?\.\d+|\d+\.\d+\s*%"
    )
    bad = []
    for pid in manuscript.SPECS:
        md = manuscript.scaffold(pid, _prof())["scaffold"]["markdown"]
        for m in suspicious.finditer(md):
            bad.append((pid, m.group(0)))
    assert bad == [], f"骨架里出现疑似真实数字：{bad[:5]}"


def test_no_citations_in_scaffold() -> None:
    """骨架里不能出现形如 (Author, 2020) 或 [12] 的引用。

    让模型编文献是当前最泛滥的学术不端来源，结构上就该杜绝。
    """
    cite = re.compile(r"\([A-Z][A-Za-z]+\s+et\s+al\.?,?\s*\d{4}\)|\[\d{1,3}\]")
    bad = []
    for pid in manuscript.SPECS:
        md = manuscript.scaffold(pid, _prof())["scaffold"]["markdown"]
        if cite.search(md):
            bad.append(pid)
    assert bad == [], f"骨架里出现引用样式：{bad}"


def test_placeholders_present_and_plentiful() -> None:
    """每个原型都要有足够的占位符——占位太少说明只是标题，不是骨架。"""
    for pid in manuscript.SPECS:
        st = manuscript.scaffold(pid, _prof())["stats"]
        assert st["placeholders"] >= 40, f"{pid} 占位符仅 {st['placeholders']} 处"


def test_disclaimer_warns_against_unchecked_ai_text() -> None:
    out = manuscript.scaffold("prognosis", _prof())
    assert "学术不端" in out["disclaimer"]
    assert "不含任何数据" in out["disclaimer"]


# ---------------------------------------------------------------------------
# 二、结构完整性
# ---------------------------------------------------------------------------
def test_six_archetypes_covered() -> None:
    """paper_plan 的每个原型都要有骨架，不能只做一半。"""
    arch_ids = {a["id"] for a in paper_plan.ARCHETYPES}
    assert arch_ids == set(manuscript.SPECS), arch_ids ^ set(manuscript.SPECS)


def test_every_scaffold_has_all_parts() -> None:
    for pid in manuscript.SPECS:
        sc = manuscript.scaffold(pid, _prof())["scaffold"]
        for key in ("title", "abstract", "methods", "tables", "figures",
                    "discussion", "declarations", "checklist", "pitfalls", "markdown"):
            assert sc.get(key), f"{pid} 缺 {key}"
        assert len(sc["abstract"]) == 4, f"{pid} 摘要应为四段"
        assert len(sc["pitfalls"]) >= 3, f"{pid} 拒稿点不足三条"


def test_guideline_matches_paper_plan() -> None:
    """骨架引用的报告规范必须与该路线的规范一致，不能各说各话。"""
    arch = {a["id"]: a for a in paper_plan.ARCHETYPES}
    for pid in manuscript.SPECS:
        expect = arch[pid]["guidelines"][0]
        assert manuscript.scaffold(pid, _prof())["scaffold"]["guideline"] == expect


def test_figures_match_plan_figures() -> None:
    """骨架的图必须与路线的图一一对应——多一张少一张都会让用户对不上。"""
    for pid in manuscript.SPECS:
        arch = next(a for a in paper_plan.ARCHETYPES if a["id"] == pid)
        figs = manuscript.scaffold(pid, _prof())["scaffold"]["figures"]
        assert [f["chart"] for f in figs] == [f["chart"] for f in arch["figures"]]


def test_figure_captions_have_must_report() -> None:
    """有模板的图注必须给出「必须报告哪些统计量」，否则图注等于没写。"""
    for pid in manuscript.SPECS:
        for f in manuscript.scaffold(pid, _prof())["scaffold"]["figures"]:
            if f["has_template"]:
                assert f["must_report"], f"{pid}/{f['chart']} 缺必须报告项"


def test_caption_covers_all_catalog_figures_used() -> None:
    """所有被路线引用的图都应有图注模板；缺的必须显式标注而非静默省略。"""
    used = {f["chart"] for a in paper_plan.ARCHETYPES for f in a["figures"]}
    missing = {c for c in used if c not in manuscript.FIG_CAPTION}
    assert missing == set(), f"以下图缺图注模板：{missing}"


def test_tables_have_columns_and_rows_hint() -> None:
    for pid in manuscript.SPECS:
        for t in manuscript.scaffold(pid, _prof())["scaffold"]["tables"]:
            assert len(t["columns"]) >= 3, f"{pid}/{t['id']} 列太少"
            assert t["rows_hint"], f"{pid}/{t['id']} 缺行内容提示"


def test_methods_have_common_and_specific() -> None:
    """方法必须同时有通用分节（伦理/纳排/统计）与原型特有分节。"""
    for pid in manuscript.SPECS:
        names = [m["name"] for m in manuscript.scaffold(pid, _prof())["scaffold"]["methods"]]
        for must in ("研究设计与数据来源", "研究对象", "统计分析"):
            assert must in names, f"{pid} 缺通用分节 {must}"
        assert len(names) > 3, f"{pid} 只有通用分节，缺原型特有内容"


def test_tcm_scaffold_has_kappa_section() -> None:
    """证候客观化的骨架里必须有「一致性（Kappa）」专节——这是该类论文的生死线。"""
    sc = manuscript.scaffold("tcm_syndrome", _prof())["scaffold"]
    txt = sc["markdown"]
    assert "Kappa" in txt
    assert any("一致性" in m["name"] for m in sc["methods"])
    assert any("Kappa" in p for p in sc["pitfalls"])


def test_declarations_include_ai_statement() -> None:
    """必须包含 AI 使用声明——多数期刊已强制要求。"""
    for pid in manuscript.SPECS:
        names = [d["name"] for d in manuscript.scaffold(pid, _prof())["scaffold"]["declarations"]]
        assert "AI 使用声明" in names, pid


def test_checklist_covers_ethics_and_supplement() -> None:
    for pid in manuscript.SPECS:
        groups = [g["group"] for g in manuscript.scaffold(pid, _prof())["scaffold"]["checklist"]]
        assert "投稿前必查" in groups
        assert "补充材料" in groups
        assert "本类型特有" in groups, pid


# ---------------------------------------------------------------------------
# 三、Markdown 可交付性
# ---------------------------------------------------------------------------
def test_markdown_has_all_sections() -> None:
    md = manuscript.scaffold("prognosis", _prof())["scaffold"]["markdown"]
    for h in ("## 一、摘要", "## 二、方法", "## 三、结果", "## 四、图注",
              "## 五、讨论", "## 六、声明", "## 七、投稿检查表", "## 八、本类型最常被拒"):
        assert h in md, f"markdown 缺 {h}"


def test_markdown_tables_are_valid() -> None:
    """表格必须有表头分隔行，否则粘进 markdown 渲染不出来。"""
    md = manuscript.scaffold("prognosis", _prof())["scaffold"]["markdown"]
    assert "|---|" in md.replace(" ", "")


def test_markdown_no_nested_placeholder() -> None:
    """占位符不能嵌套成 【【待填】】 —— 那是模板字符串拼接的 bug。"""
    for pid in manuscript.SPECS:
        md = manuscript.scaffold(pid, _prof())["scaffold"]["markdown"]
        assert "【【" not in md, pid


def test_unknown_plan_returns_none() -> None:
    assert manuscript.scaffold("no-such-plan", _prof()) is None


# ---------------------------------------------------------------------------
# 四、API
# ---------------------------------------------------------------------------
def _upload() -> str:
    import csv
    import io
    import random

    random.seed(5)
    rows = [["age", "sex", "egfr", "alb", "crp", "bmi", "dm", "time", "event"]]
    for _ in range(280):
        rows.append([random.randint(30, 85), random.choice([0, 1]),
                     round(random.uniform(8, 120), 1), round(random.uniform(28, 48), 1),
                     round(random.uniform(0.5, 40), 1), round(random.uniform(17, 32), 1),
                     random.choice([0, 1]), random.randint(1, 60),
                     random.choice([0, 0, 0, 1])])
    buf = io.StringIO()
    csv.writer(buf).writerows(rows)
    r = client.post("/api/workbench/upload",
                    files={"file": ("m.csv", buf.getvalue().encode(), "text/csv")})
    return r.json()["file_id"]


def test_manuscript_plans_endpoint() -> None:
    r = client.get("/api/workbench/manuscript/plans")
    assert r.status_code == 200
    assert r.json()["count"] == len(manuscript.SPECS)


def test_manuscript_endpoint() -> None:
    fid = _upload()
    r = client.post("/api/workbench/manuscript",
                    json={"file_id": fid, "plan_id": "prognosis"})
    assert r.status_code == 200
    d = r.json()
    assert d["ok"] is True
    assert d["scaffold"]["guideline"] == "TRIPOD+AI"
    assert d["stats"]["figures"] > 0
    assert d["plan"]["fit_pct"] is not None


def test_manuscript_requires_plan_id() -> None:
    """不指定路线就没法选报告规范，必须 422 而不是猜一个。"""
    fid = _upload()
    r = client.post("/api/workbench/manuscript", json={"file_id": fid})
    assert r.status_code == 422


def test_manuscript_bad_plan_404() -> None:
    fid = _upload()
    r = client.post("/api/workbench/manuscript",
                    json={"file_id": fid, "plan_id": "not-a-plan"})
    assert r.status_code == 404
    assert "可用" in r.json()["detail"]
