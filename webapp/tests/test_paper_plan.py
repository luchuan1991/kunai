"""论文路线推荐（paper_plan）+ 思维链路（wb_trace）的契约与不变式。

锁四条：
1. **不虚报**：缺随访/事件就不推预后路线，且说明缺什么
2. **不误导**：有随访时间却推「普通二分类」是方法学错误，必须降权并写明原因
3. **不引用不存在的东西**：每个图 id 必须在 chart_catalog 里，每个技能目录必须在 skills/ 下
4. **确定性**：同一份画像两次调用结果完全一致（可复现是这套推荐能被信任的前提）
"""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import chart_catalog, paper_plan, wb_trace
from app.main import app

# 业务逻辑测试，用匿名请求；鉴权中间件由 test_security.py 覆盖（见 conftest._security_mode）
KUNAI_TEST_SECURITY = "off"

client = TestClient(app)
ROOT = Path(__file__).resolve().parents[2]


def _prof(**kw):
    base = {"rows": 300, "n_cols": 10, "n_numeric": 6, "n_categorical": 3}
    base.update(kw)
    return base


# ---------------------------------------------------------------------------
# 一、不虚报
# ---------------------------------------------------------------------------
def test_prognosis_requires_duration_and_event() -> None:
    """缺随访或事件时，预后路线必须为 0 并指明缺哪个字段。"""
    for miss, expect in (
        ({"has_duration": False, "has_event": True}, "missing_duration"),
        ({"has_duration": True, "has_event": False}, "missing_event"),
        ({"has_duration": False, "has_event": False}, "missing_duration"),
    ):
        fit, why, gaps = paper_plan._fit_rule("prognosis", _prof(**miss))
        assert fit == 0.0
        assert expect in gaps, gaps
        assert why == []


def test_empty_sample_gives_actionable_note() -> None:
    """一条都不匹配时不能返回空白，要给可执行的下一步。"""
    s = paper_plan.summary(_prof(rows=12, n_cols=2, n_numeric=1, n_categorical=1))
    assert s["count"] == 0
    assert "结局" in s["note"] or "分组" in s["note"]


# ---------------------------------------------------------------------------
# 二、不误导（方法学正确性）
# ---------------------------------------------------------------------------
def test_prognosis_outranks_diagnosis_when_survival_data() -> None:
    """有随访时间+事件时，预后路线必须排第一。"""
    ps = paper_plan.plans(_prof(has_duration=True, has_event=True, has_binary_label=True))
    assert ps[0]["id"] == "prognosis"


def test_diagnosis_penalised_when_censoring_present() -> None:
    """把事件当普通二分类会丢弃删失信息——必须降权且写进缺口。

    这不是风格偏好，是偏倚来源，所以要有可检出的行为。
    """
    with_censor = paper_plan.plans(_prof(has_duration=True, has_event=True,
                                         has_binary_label=True))
    without = paper_plan.plans(_prof(has_duration=False, has_event=False,
                                     has_binary_label=True))
    d1 = next(x for x in with_censor if x["id"] == "diagnosis")
    d2 = next(x for x in without if x["id"] == "diagnosis")
    assert d1["fit"] < d2["fit"], "含删失数据时诊断路线应被降权"
    assert any("删失" in g for g in d1["gaps"])


def test_tcm_syndrome_needs_syndrome_marker() -> None:
    """没有证候/舌脉列时不能推证候客观化路线。"""
    fit, _, gaps = paper_plan._fit_rule("tcm_syndrome", _prof())
    assert fit == 0.0 and gaps


# ---------------------------------------------------------------------------
# 三、不引用不存在的东西
# ---------------------------------------------------------------------------
def test_all_figure_ids_exist_in_catalog() -> None:
    """出图步骤引用的 chart id 必须真实存在于 chart_catalog（217 张图库）。"""
    bad = []
    for arch in paper_plan.ARCHETYPES:
        for f in arch["figures"]:
            if not chart_catalog.find(f["chart"]):
                bad.append((arch["id"], f["chart"]))
    assert bad == [], f"图 id 不存在：{bad}"


def test_all_skill_dirs_exist() -> None:
    """思维链路里引用的技能目录必须在 skills/ 下真实存在。"""
    bad = []
    for plan_id, pairs in wb_trace.PLAN_SKILLS.items():
        for name, _why in pairs:
            if not (ROOT / "skills" / name).is_dir():
                bad.append((plan_id, name))
    assert bad == [], f"技能目录不存在：{bad}"


def test_governance_docs_exist() -> None:
    for path, _why in wb_trace.GOVERNANCE_DOCS:
        assert (ROOT / path).is_file(), f"文档不存在：{path}"


def test_every_archetype_has_full_chain() -> None:
    """每个原型必须四环齐全：图、分析、规范、期刊。缺一环就是链路断裂。"""
    for a in paper_plan.ARCHETYPES:
        assert a["figures"], a["id"]
        assert a["analyses"], a["id"]
        assert a["guidelines"], a["id"]
        assert a["journals"], a["id"]
        assert len(a["journals"]) >= 2, a["id"]


# ---------------------------------------------------------------------------
# 四、确定性
# ---------------------------------------------------------------------------
def test_deterministic() -> None:
    """同一画像两次调用必须完全一致——否则推荐不可复现，用户无法核对。"""
    p = _prof(has_duration=True, has_event=True)
    a = paper_plan.plans(p)
    b = paper_plan.plans(p)
    assert [(x["id"], x["fit"]) for x in a] == [(x["id"], x["fit"]) for x in b]


def test_fit_within_bounds() -> None:
    for p in paper_plan.plans(_prof(rows=900, n_numeric=40, has_duration=True, has_event=True)):
        assert 0.0 < p["fit"] <= 1.0


# ---------------------------------------------------------------------------
# 五、工作流结构
# ---------------------------------------------------------------------------
def test_workflow_orders_are_sequential() -> None:
    for p in paper_plan.plans(_prof(has_duration=True, has_event=True)):
        orders = [s["order"] for s in p["workflow"]]
        assert orders == list(range(1, len(orders) + 1)), p["id"]


def test_workflow_has_all_three_kinds() -> None:
    for p in paper_plan.plans(_prof(has_duration=True, has_event=True)):
        kinds = {s["kind"] for s in p["workflow"]}
        assert {"analysis", "figure", "write"} <= kinds, p["id"]


# ---------------------------------------------------------------------------
# 六、思维链路
# ---------------------------------------------------------------------------
def test_trace_counts_consistent() -> None:
    """链路里图的数量必须等于路线的图表数——不能因分阶段重复计数。"""
    prof = _prof(has_duration=True, has_event=True)
    t = wb_trace.build(prof)
    plan = next(p for p in paper_plan.plans(prof) if p["id"] == t["plan"]["id"])
    assert t["stats"]["figures"] == plan["figure_count"]


def test_trace_stages_in_order() -> None:
    t = wb_trace.build(_prof(has_duration=True, has_event=True))
    assert t["stages"] == ["画像", "打分", "路线", "工作流", "作图", "技能", "合规"]
    stages = [s["stage"] for s in t["steps"]]
    # 阶段必须按序出现在链路里，不能交错
    idx = [t["stages"].index(x) for x in stages]
    assert idx == sorted(idx)


def test_trace_every_step_has_source() -> None:
    """每条都要能指向真实来源，否则"可核验"是空话。"""
    t = wb_trace.build(_prof(has_duration=True, has_event=True))
    for s in t["steps"]:
        assert s.get("source"), s["label"]


def test_trace_degrades_without_plan() -> None:
    """数据不足时链路只给画像+打分，不编造路线。"""
    t = wb_trace.build(_prof(rows=10, n_cols=2, n_numeric=1, n_categorical=1))
    assert t["plan"] is None
    assert set(s["stage"] for s in t["steps"]) <= {"画像", "打分"}


# ---------------------------------------------------------------------------
# 七、API 契约
# ---------------------------------------------------------------------------
def _upload_csv() -> str:
    import csv
    import io
    import random

    random.seed(11)
    rows = [["age", "sex", "egfr", "albumin", "crp", "bmi", "dm", "time", "event"]]
    for _ in range(320):
        rows.append([random.randint(30, 85), random.choice([0, 1]),
                     round(random.uniform(8, 120), 1), round(random.uniform(28, 48), 1),
                     round(random.uniform(0.5, 40), 1), round(random.uniform(17, 32), 1),
                     random.choice([0, 1]), random.randint(1, 60),
                     random.choice([0, 0, 0, 1])])
    buf = io.StringIO()
    csv.writer(buf).writerows(rows)
    r = client.post("/api/workbench/upload",
                    files={"file": ("c.csv", buf.getvalue().encode(), "text/csv")})
    assert r.status_code == 200
    return r.json()["file_id"]


def test_paper_plan_endpoint() -> None:
    fid = _upload_csv()
    r = client.post("/api/workbench/paper-plan", json={"file_id": fid})
    assert r.status_code == 200
    d = r.json()
    assert d["ok"] is True
    assert d["plans"], "有随访数据应至少给出预后路线"
    assert d["profile"]["has_duration"] is True
    assert d["summary"]["count"] == len(d["plans"])


def test_trace_endpoint() -> None:
    fid = _upload_csv()
    r = client.post("/api/workbench/trace", json={"file_id": fid})
    assert r.status_code == 200
    d = r.json()
    assert d["ok"] is True
    assert d["steps"] and d["stats"]["skills"] > 0
    r2 = client.post("/api/workbench/trace", json={"file_id": fid, "plan_id": "prognosis"})
    assert r2.status_code == 200
    assert r2.json()["plan"]["id"] == "prognosis"


def test_bad_file_id_returns_4xx() -> None:
    for path in ("/api/workbench/paper-plan", "/api/workbench/trace"):
        r = client.post(path, json={"file_id": "does-not-exist"})
        assert 400 <= r.status_code < 500, path
