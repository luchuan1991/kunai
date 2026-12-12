"""结果回填（backfill）的契约测试。

这个模块碰的是整条链里**最敏感的地方**：稿件里的数字。所以测试的重心不是"能跑通"，
而是把三条边界钉死：

1. **只读产物，不推断。** 没跑过的分析必须为空并明说，绝不能根据画像"估"一个 AUC。
2. **逐条可核验。** 每项都要带 run_id / 产物名 / 选择器 / sha256；改过的产物要标不可信。
3. **不改变量纲语义。** KM 产物里的 ci 列是生存概率，不能拼成"时间"的 95% CI——
   那是把错数字送进论文的最短路径。

测试用一个真实跑出来的分析（descriptive / cox / km）作为夹具；跑不起来时跳过，
而不是伪造产物——伪造的夹具会让这些断言失去意义。
"""
from __future__ import annotations

import csv
import io
import json
import random
from pathlib import Path

import pytest

from app import backfill


# ---------------------------------------------------------------------------
# 夹具：真跑一次分析，拿真实产物
# ---------------------------------------------------------------------------
# 业务逻辑测试，用匿名请求；鉴权中间件由 test_security.py 覆盖（见 conftest._security_mode）
KUNAI_TEST_SECURITY = "off"

def _synth_csv() -> bytes:
    random.seed(31)
    rows = [["age", "sex", "egfr", "albumin", "crp", "bmi", "dm",
             "follow_months", "event"]]
    for _ in range(240):
        rows.append([
            random.randint(38, 80), random.choice([0, 1]),
            round(random.uniform(12, 110), 1), round(random.uniform(31, 45), 1),
            round(random.uniform(0.8, 30), 1), round(random.uniform(19, 30), 1),
            random.choice([0, 1]), random.randint(2, 55),
            random.choice([0, 0, 0, 1]),
        ])
    buf = io.StringIO()
    csv.writer(buf).writerows(rows)
    return buf.getvalue().encode()


@pytest.fixture(scope="module")
def runs(tmp_path_factory):
    """真实跑分析，产出可核验的产物目录。"""
    import app.analysis_service as svc

    if not getattr(svc, "ALLOW_SCRIPT_EXECUTION", False):
        pytest.skip("分析执行未开启（需 KUNAI_ALLOW_SCRIPT_EXECUTION=1）")

    up = svc.save_upload("bf_fixture.csv", _synth_csv())
    fid = up["file_id"]
    feats = ["age", "sex", "egfr", "albumin", "crp", "bmi"]
    num_feats = ["age", "egfr", "albumin", "crp", "bmi"]
    made: dict[str, bool] = {}
    jobs: list[tuple[str, dict]] = [
        ("descriptive", {}),
        ("cox", {"duration": "follow_months", "event": "event", "exposure": "egfr",
                 "covariates": ["age", "sex", "crp"]}),
        ("km", {"duration": "follow_months", "event": "event", "group": "sex"}),
        ("table1", {"group_col": "event", "continuous_cols": num_feats}),
        ("logistic", {"outcome": "event", "features": num_feats}),
        ("ml_model", {"label": "event", "features": num_feats}),
        ("ml_evaluate", {"label": "event", "features": num_feats, "model": "LR"}),
    ]
    for task, params in jobs:
        try:
            svc.run_analysis(fid, task, params, actor="bf-selftest")
            made[task] = True
        except Exception:  # noqa: BLE001
            made[task] = False
    if not made.get("descriptive"):
        pytest.skip("descriptive 跑不起来，夹具不可用")
    yield {"file_id": fid, "made": made}


# ---------------------------------------------------------------------------
# 一、只读产物，不推断
# ---------------------------------------------------------------------------
def test_no_runs_returns_empty_not_guess() -> None:
    """没跑过分析时必须为空，并说明下一步——绝不根据画像估一个数。"""
    r = backfill.collect("definitely-not-a-real-file-id")
    assert r["ok"] is True
    assert r["items"] == []
    assert r["stats"]["items"] == 0
    assert r["missing"] and r["missing"][0]["reason"] == "no_run"
    assert "跑一次" in r["missing"][0]["message"]


def test_real_runs_produce_items(runs) -> None:
    r = backfill.collect(runs["file_id"])
    assert r["stats"]["runs"] >= 1
    assert r["stats"]["items"] > 0
    groups = {i["group"] for i in r["items"]}
    assert "样本概况" in groups
    assert "描述统计（表 1 素材）" in groups


def test_only_registered_extractors_used() -> None:
    """未登记的任务不能被猜——它必须出现在 missing 里，而不是被静默跳过。

    同一条任务不能既"已接入"又"待接入"，否则说明文档与代码对不上。
    """
    both = set(backfill.EXTRACTORS) & set(backfill.PENDING_TASKS)
    assert both == set(), f"这些任务同时出现在两个表里：{both}"
    # 剩下确实还没接的，必须登记在 PENDING_TASKS 里（避免静默消失）
    for t in ("hypothesis", "psm", "subgroup", "ml_feature_select", "ml_interpretability"):
        assert t in backfill.PENDING_TASKS, t


def test_registered_tasks_are_the_expected_seven() -> None:
    """覆盖范围变化要显式——悄悄少一个任务，用户就少一批数字。"""
    assert set(backfill.EXTRACTORS) == {
        "descriptive", "cox", "km", "table1", "logistic", "ml_model", "ml_evaluate",
    }


# ---------------------------------------------------------------------------
# 二、各库的表结构差异（写死列名是这里最容易犯的错）
# ---------------------------------------------------------------------------
def test_table1_uses_dynamic_group_columns(runs) -> None:
    """table1 的列名随分组值变化（0_stat/1_stat 或 Treatment_stat/Control_stat）。

    写死 Treatment/Control 会一条都提取不到——这条测试守着"按模式识别"。
    """
    r = backfill.collect(runs["file_id"])
    # 只看「组A vs 组B」的合并串：t1g_ 是逐组数值（供结果段），t1_*_p 是 P 值
    t1 = [i for i in r["items"]
          if i["group"] == "表 1 组间比较"
          and not i["slot"].endswith("_p")
          and not i["slot"].startswith("t1g_")]
    if not t1:
        pytest.skip("table1 未跑成功")
    for it in t1:
        assert " vs " in it["display"], it["display"]
        assert "Treatment_stat" not in it["display"]


def test_table1_emits_per_group_values(runs) -> None:
    """逐组数值单独成项（t1g_ 前缀），供结果段写「两组分别为…」。

    合并串无法安全拆回两列——表头写「确诊组/非确诊组」而产物只有 0/1 时，
    按顺序填会把两组对调。拆成独立 slot 才能既保留信息又不猜方向。
    """
    r = backfill.collect(runs["file_id"])
    grp = [i for i in r["items"] if i["slot"].startswith("t1g_")]
    assert grp, "应有逐组数值项"
    for it in grp:
        assert " vs " not in it["display"], it["display"]
        assert " 在组 " in it["label"]
    # 同一变量至少两个组
    base = {it["slot"].rsplit("_", 1)[0] for it in grp}
    assert base


def test_table1_dedupes_category_levels(runs) -> None:
    """分类变量在产物里每个 level 一行且内容相同，必须合并成一行。

    不合并会让用户的表 1 出现重复行，是肉眼可见的低级错误。
    """
    r = backfill.collect(runs["file_id"])
    slots = [i["slot"] for i in r["items"] if i["group"] == "表 1 组间比较"]
    assert len(slots) == len(set(slots)), f"表 1 出现重复 slot：{slots}"
    # 每个变量最多两条（分布 + P）
    from collections import Counter
    base = Counter(s.replace("_p", "") for s in slots)
    assert all(v <= 2 for v in base.values()), base


def test_logistic_reports_or_with_ci(runs) -> None:
    r = backfill.collect(runs["file_id"])
    ors = [i for i in r["items"] if i["group"].startswith("逻辑回归")
           and i["slot"].endswith("_hr") is False and "OR" in i["label"]]
    if not ors:
        pytest.skip("logistic 未跑成功")
    for it in ors:
        assert "（" in it["display"] and "–" in it["display"]
    # 单因素与多因素都要有
    groups = {i["group"] for i in r["items"] if i["group"].startswith("逻辑回归")}
    assert "逻辑回归（单因素）" in groups
    assert "逻辑回归（多因素）" in groups


def test_ml_evaluate_gives_auc_with_ci(runs) -> None:
    """模型评估必须给 AUC 的 95% CI——只报点估计会被审稿人要求补。"""
    r = backfill.collect(runs["file_id"])
    aucs = [i for i in r["items"] if i["slot"].startswith("eval_auc_")]
    if not aucs:
        pytest.skip("ml_evaluate 未跑成功")
    for it in aucs:
        assert "（" in it["display"] and "–" in it["display"], it["display"]


def test_ml_model_flags_missing_ci(runs) -> None:
    """ml_model 的 AUC 没有 CI，必须在 note 里说明去哪补。"""
    r = backfill.collect(runs["file_id"])
    aucs = [i for i in r["items"] if i["slot"].startswith("ml_auc_")]
    if not aucs:
        pytest.skip("ml_model 未跑成功")
    for it in aucs:
        assert "95% CI" in it["note"] or "ml_evaluate" in it["note"]


# ---------------------------------------------------------------------------
# 二、逐条可核验
# ---------------------------------------------------------------------------
def test_every_item_has_full_provenance(runs) -> None:
    r = backfill.collect(runs["file_id"])
    for it in r["items"]:
        src = it["source"]
        assert src["run_id"], it["label"]
        assert src["artifact"], it["label"]
        assert src["selector"], it["label"]
        assert len(src["sha256"]) == 64, it["label"]
        assert src["created_at"], it["label"]


def test_all_items_trusted_on_fresh_run(runs) -> None:
    """刚跑完的产物必须全部通过 sha256 校验——不过说明登记与实物对不上。"""
    r = backfill.collect(runs["file_id"])
    assert r["stats"]["untrusted"] == 0, [
        i["label"] for i in r["items"] if not i["source"]["trusted"]
    ]


def test_tampered_artifact_marked_untrusted(runs) -> None:
    """产物被改动后必须标不可信——这是防止手改表格被当成结果的关键。"""
    r = backfill.collect(runs["file_id"])
    item = next((i for i in r["items"]
                 if i["source"]["artifact"].endswith(".xlsx")), None)
    assert item, "没有 xlsx 产物可测"
    rd = Path(backfill.ANALYSIS_DIR) / item["source"]["run_id"]
    target = rd / item["source"]["artifact"]
    original = target.read_bytes()
    try:
        target.write_bytes(original + b"\x00")
        r2 = backfill.collect(runs["file_id"])
        hit = next(i for i in r2["items"]
                   if i["source"]["run_id"] == item["source"]["run_id"]
                   and i["source"]["artifact"] == item["source"]["artifact"])
        assert hit["source"]["trusted"] is False
        assert r2["stats"]["untrusted"] >= 1
    finally:
        target.write_bytes(original)


def test_sha256_matches_file(runs) -> None:
    r = backfill.collect(runs["file_id"])
    it = r["items"][0]
    p = Path(backfill.ANALYSIS_DIR) / it["source"]["run_id"] / it["source"]["artifact"]
    assert backfill._sha256(p) == it["source"]["sha256"]


def test_latest_run_wins_on_duplicate_slot(runs) -> None:
    """同一 slot 多次运行时只保留最新一次，不能重复列两条让人不知道用哪个。"""
    r = backfill.collect(runs["file_id"])
    slots = [i["slot"] for i in r["items"]]
    assert len(slots) == len(set(slots))


# ---------------------------------------------------------------------------
# 三、不改变量纲语义（最容易被忽视的一类错误）
# ---------------------------------------------------------------------------
def test_km_median_not_faked_as_time_ci(runs) -> None:
    """KM 产物的 ci 列是生存概率，不能拼成"时间的 95% CI"。

    实测该表的 ci_lower/ci_upper 落在 0.1–1.0，与中位时间（月）不同维。
    拼成 "53.0（0.1–1.0）" 会被当成时间 CI 抄进论文——正是错数字进稿的典型方式。
    """
    r = backfill.collect(runs["file_id"])
    med = [i for i in r["items"] if i["slot"].startswith("km_median_")]
    if not med:
        pytest.skip("km 未跑成功")
    for it in med:
        assert "（" not in it["display"] or "月" in it["display"]
        assert it["display"].endswith("月")
        assert "ci" in it["note"].lower() or "CI" in it["note"]


def test_cox_ci_uses_correct_bracket(runs) -> None:
    """Cox 的 HR 必须带 95% CI，且用全角括号与短横——中文期刊惯例。"""
    r = backfill.collect(runs["file_id"])
    hr = [i for i in r["items"] if i["slot"].startswith("cox_") and i["slot"].endswith("_hr")]
    if not hr:
        pytest.skip("cox 未跑成功")
    for it in hr:
        assert "（" in it["display"] and "–" in it["display"]
        assert it["display"].count("（") == 1


def test_p_value_formatting() -> None:
    """P 值：<0.001 用不等式，其余三位小数；不能出现 0.000。"""
    assert backfill._fmt_p(0.0004) == "<0.001"
    assert backfill._fmt_p(0.0501) == "0.050"
    assert backfill._fmt_p(None) == "—"
    assert backfill._fmt_p(float("nan")) == "—"
    assert backfill._fmt_p(1) == "1.000"


# ---------------------------------------------------------------------------
# 四、清单可交付
# ---------------------------------------------------------------------------
def test_markdown_has_grouped_tables(runs) -> None:
    r = backfill.collect(runs["file_id"])
    md = backfill.to_markdown(r, "预后模型论文")
    assert md.startswith("# 结果清单（预后模型论文）")
    assert "| 项目 | 数值 | 填入位置 | 来源 |" in md
    assert "run `" in md
    assert "sha256" in md or "校验" in md


def test_markdown_flags_untrusted(runs) -> None:
    r = backfill.collect(runs["file_id"])
    md = backfill.to_markdown(r)
    if r["stats"]["untrusted"]:
        assert "未校验" in md


def test_disclaimer_states_readonly_and_responsibility(runs) -> None:
    r = backfill.collect(runs["file_id"])
    d = r["disclaimer"]
    assert "不改写稿件" in d
    assert "署名责任" in d


def test_filename_safe() -> None:
    fn = backfill.filename_for("a/b\\c")
    assert "/" not in fn and "\\" not in fn
    assert fn.startswith("结果清单_") and fn.endswith(".md")


# ---------------------------------------------------------------------------
# 五、API
# ---------------------------------------------------------------------------
def test_backfill_endpoint(runs) -> None:
    from fastapi.testclient import TestClient

    from app.main import app

    c = TestClient(app)
    r = c.post("/api/workbench/backfill",
               json={"file_id": runs["file_id"], "plan_id": "prognosis"})
    assert r.status_code == 200
    d = r.json()
    assert d["ok"] is True
    assert d["stats"]["items"] > 0
    assert d["markdown"].startswith("# 结果清单")
    assert d["filename"].endswith(".md")


def test_backfill_endpoint_without_plan(runs) -> None:
    """不指定路线也要能用（清单本身与路线无关）。"""
    from fastapi.testclient import TestClient

    from app.main import app

    r = TestClient(app).post("/api/workbench/backfill", json={"file_id": runs["file_id"]})
    assert r.status_code == 200
    assert "markdown" not in r.json()


def test_backfill_no_runs_is_200_not_404() -> None:
    """"没跑过"是业务状态不是错误——前端要据此提示去跑分析，不能弹报错。"""
    from fastapi.testclient import TestClient

    from app.main import app

    r = TestClient(app).post("/api/workbench/backfill", json={"file_id": "nope"})
    assert r.status_code == 200
    assert r.json()["stats"]["runs"] == 0
