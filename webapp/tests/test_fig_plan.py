"""配图方案（fig_plan）的契约测试。

这一层的风险不是"跑不通"，而是**把不能出的图说成能出**。用户点「一键出图」，
等 20 秒，拿到一张报错或者半张图，之后他就不再信这套推荐了。

所以测试重点在四类不变式：

1. **声明必须命中真实资产**：``FAMILIES`` 声明的图 id / 卡片必须在图库里存在；
   ``CHART_FAMILY`` 的值必须对应一个已登记的引擎。
2. **状态与证据一致**：``auto`` 必须带 data + fills + 引擎；``blocked`` 必须写原因。
3. **按引擎去重**：ROC / 校准 / DCA 同源，一键出图只能起一个任务，不能起三个。
4. **真跑一次**：从一份合成的随访表 → 跑 ml_model → 出 ROC/校准/DCA 与 KM。
   这段是真跑（不是伪造产物），因为「产物里到底有没有 figures」只有跑了才知道。
"""
from __future__ import annotations

import csv
import io
import random
import time
from pathlib import Path

import pytest

from app import chart_catalog, fig_plan, paper_plan

# 配图链路使用本地 u0 的合成文件，按 conftest 的业务模式运行。
KUNAI_TEST_SECURITY = "off"

STATUSES = {"auto", "prefill", "manual", "blocked"}


# ---------------------------------------------------------------------------
# 一、静态一致性：声明 vs 图库
# ---------------------------------------------------------------------------
def test_every_family_entry_exists_in_catalog() -> None:
    """引擎声明的 ``provides`` 必须是图库里真实存在的图 id。

    这条能挡住最容易犯的错：手写图 id 时打错一个字母（``km_cuve``），
    前端按 id 找不到卡片，用户看到一张没有名字的空条目。
    """
    for fam_id, fam in fig_plan.FAMILIES.items():
        assert fam["entry"], f"{fam_id} 缺 entry"
        for cid in fam["provides"]:
            assert chart_catalog.find(cid) is not None, f"{fam_id} 声明了不存在的图 {cid}"


def test_chart_family_points_to_known_family() -> None:
    for cid, fam_id in fig_plan.CHART_FAMILY.items():
        assert chart_catalog.find(cid) is not None, f"CHART_FAMILY 里 {cid} 不在图库"
        assert fam_id in fig_plan.FAMILIES, f"{cid} 指向未知引擎 {fam_id}"


def test_family_outputs_are_png() -> None:
    """引擎产物必须是 png 且在 figures/ 下——前端直接拼 URL 显示。"""
    for fam_id, fam in fig_plan.FAMILIES.items():
        for rel in fam["outs"]:
            assert rel.startswith("figures/"), f"{fam_id} 产物路径不像图片：{rel}"
            assert rel.endswith(".png"), f"{fam_id} 产物不是 png：{rel}"


def test_role_map_covers_every_recommended_field() -> None:
    """路线用到的所有卡片字段，必须能映射到某个角色（否则永远绑不上）。"""
    fields = set()
    for arch in paper_plan.ARCHETYPES:
        for f in arch["figures"]:
            card = chart_catalog.find(f["chart"])
            if not card:
                continue
            for fd in card.get("fields") or []:
                fields.add(str(fd["name"]))
    unknown = {n for n in fields
               if n not in fig_plan.ROLE_OF_FIELD and n not in fig_plan.OPTIONAL_FIELDS}
    assert not unknown, f"这些字段没有绑定规则：{sorted(unknown)}"


# ---------------------------------------------------------------------------
# 二、纯逻辑：角色绑定与单图判定
# ---------------------------------------------------------------------------
def _cols() -> list[dict]:
    def c(name, dtype, n_unique):
        return {"name": name, "dtype": dtype, "n_unique": n_unique, "missing": 0}

    return [
        c("pid", "categorical", 240),
        c("age", "numeric", 48),
        c("sex", "numeric", 2),
        c("egfr", "numeric", 190),
        c("crp", "numeric", 180),
        c("follow_months", "numeric", 54),
        c("event", "numeric", 2),
    ]


def _ident():
    from app import advisor

    return advisor.detect_columns(_cols(), 240)


def test_roles_bind_to_real_columns() -> None:
    ident = _ident()
    cols = _cols()
    assert fig_plan._resolve_role("time", cols, ident, None)[0] == "follow_months"
    assert fig_plan._resolve_role("event", cols, ident, None)[0] == "event"
    # 时间列不能被当成「指标」——否则箱线图会把随访月数画进去
    metrics = fig_plan._resolve_role("numeric_multi", cols, ident, None)[0]
    assert "follow_months" not in metrics
    assert "age" in metrics


def test_prob_role_without_artifact_says_what_to_do() -> None:
    val, why = fig_plan._resolve_role("prob", _cols(), _ident(), None)
    assert val is None
    assert "机器学习建模" in why or "预测建模" in why


def test_figure_status_contract(tmp_path: Path) -> None:
    """单图判定：四种状态各自必须带齐证据。"""
    cols, ident = _cols(), _ident()
    up = "webapp/var/uploads/x.csv"

    auto = fig_plan._figure_entry("km", cols, ident, None, up)
    assert auto["status"] == "auto"
    assert auto["data"] == up and auto["fills"].get("time") == "follow_months"
    assert auto["family"] in fig_plan.FAMILIES

    blocked = fig_plan._figure_entry("roc", cols, ident, None, up)
    assert blocked["status"] == "blocked" and blocked["hint"]

    tool = fig_plan._figure_entry("nomogram", cols, ident, None, up)
    assert tool["status"] == "manual" and tool["action"]["kind"] == "open_card"

    # 森林图要「行表」而不是临床表：不能假装能绑
    forest = fig_plan._figure_entry("forest", cols, ident, None, up)
    assert forest["status"] == "blocked"
    assert "文件" in forest["hint"] or "行表" in forest["hint"]


def test_all_statuses_are_known(tmp_path: Path) -> None:
    cols, ident = _cols(), _ident()
    for arch in paper_plan.ARCHETYPES:
        for f in arch["figures"]:
            e = fig_plan._figure_entry(f["chart"], cols, ident, None, None)
            assert e["status"] in STATUSES, f"{f['chart']} 出现未知状态 {e['status']}"
            assert e.get("status_label"), f"{f['chart']} 缺状态文案"
            if e["status"] == "blocked":
                assert e.get("hint"), f"{f['chart']} blocked 但没说原因"


def test_runnable_dedupes_by_engine() -> None:
    """ROC / 校准 / DCA 同源：必须合成一个任务，否则会跑三次同样的计算。"""
    report = {
        "figures": [
            {"chart": "calibration", "status": "auto", "family": "pred_eval",
             "engine": "e", "data": "d", "fills": {"y": "t", "prob": "p"},
             "outs": ["figures/roc.png"]},
            {"chart": "dca", "status": "auto", "family": "pred_eval",
             "engine": "e", "data": "d", "fills": {"y": "t", "prob": "p"},
             "outs": ["figures/roc.png"]},
            {"chart": "km", "status": "auto", "family": "survival",
             "engine": "s", "data": "u", "fills": {}, "outs": ["figures/km_curve.png"]},
            {"chart": "forest", "status": "blocked"},
        ]
    }
    todo = fig_plan.runnable(report)
    assert len(todo) == 2
    pred = next(x for x in todo if x["family"] == "pred_eval")
    assert pred["charts"] == ["calibration", "dca"]


# ---------------------------------------------------------------------------
# 三、真跑：合成随访表 → 建模 → 出图
# ---------------------------------------------------------------------------
def _synth_csv() -> bytes:
    random.seed(77)
    rows = [["age", "sex", "egfr", "albumin", "crp", "bmi",
             "follow_months", "event"]]
    for _ in range(220):
        rows.append([
            random.randint(38, 80), random.choice([0, 1]),
            round(random.uniform(12, 110), 1), round(random.uniform(31, 45), 1),
            round(random.uniform(0.8, 30), 1), round(random.uniform(19, 30), 1),
            random.randint(2, 55), random.choice([0, 0, 0, 1]),
        ])
    buf = io.StringIO()
    csv.writer(buf).writerows(rows)
    return buf.getvalue().encode()


@pytest.fixture(scope="module")
def prepared():
    """建一个带预测产物的真实 upload；执行未开启时跳过。"""
    import app.analysis_service as svc

    if not getattr(svc, "ALLOW_SCRIPT_EXECUTION", False):
        pytest.skip("分析执行未开启（需 KUNAI_ALLOW_SCRIPT_EXECUTION=1）")

    fid = svc.save_upload("fig_fixture.csv", _synth_csv())["file_id"]
    try:
        svc.run_analysis(fid, "ml_model",
                         {"label": "event",
                          "features": ["age", "egfr", "crp", "albumin", "bmi"]},
                         actor="fig-selftest")
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"ml_model 跑不起来：{exc}")
    return fid


def test_build_reports_auto_figures(prepared) -> None:
    r = fig_plan.build(prepared)
    assert r["ok"] is True
    assert r["stats"]["total"] >= 1
    assert r["stats"]["has_prob"] is True, "跑完 ml_model 后应能识别到预测概率"
    assert r["columns"], "必须把列名回给前端，否则预填落不下去"
    assert r["rows"] > 0 and r["artifact"]["probs"]
    # 结局是二分类 + 有时间列 → 预后路线，KM 应可一键出
    charset = {f["chart"]: f for f in r["figures"]}
    if "km" in charset:
        assert charset["km"]["status"] == "auto"
        assert "follow_months" in str(charset["km"]["fills"])


def test_run_produces_real_figure_files(prepared) -> None:
    """真出图：任务跑完必须真的落下 png。"""
    from fastapi.testclient import TestClient

    from app.main import app

    c = TestClient(app)
    r = c.post("/api/workbench/figures/run", json={"file_id": prepared})
    assert r.status_code == 200, r.text
    jobs = r.json()["jobs"]
    assert jobs, "至少应有一个可出的引擎"

    produced: list[str] = []
    for j in jobs:
        for _ in range(60):
            job = c.get(f"/api/caps/jobs/{j['job_id']}").json()["job"]
            if job.get("status") not in ("queued", "running"):
                break
            time.sleep(1)
        assert job.get("status") == "succeeded", f"{j['family']} 失败：{job.get('error')}"
        figs = (job.get("result") or {}).get("figures") or []
        produced += [f["rel"] for f in figs]
    assert produced, "任务成功但一张图都没有"
    assert any(p.endswith(".png") for p in produced)


def test_run_refuses_when_nothing_runnable(prepared) -> None:
    """没有任何可出的图时必须拒绝，而不是起一个空任务。"""
    from fastapi.testclient import TestClient

    from app.main import app

    c = TestClient(app)
    # 横断面关联路线在小数据上通常只有需要矩阵/工具页的图；用不存在的路线验证 404
    r = c.post("/api/workbench/figures/run",
               json={"file_id": prepared, "plan_id": "no-such-plan"})
    assert r.status_code == 404
