"""稿件填入（manuscript_fill）的契约测试。

这个模块比 ``backfill`` 更敏感一步：``backfill`` 只是把数字列出来给人看，
这里是把数字**写进稿件的表格**。写错一个数就是撤稿级事故，所以测的不是"能跑通"，
而是把五条边界钉死：

1. **不猜组别方向。** 表头写「确诊组 / 非确诊组」而产物只有 ``0 / 1`` 时，
   宁可留 ``【待填】``——猜错方向会让一张表看起来完整却把两组对调。
2. **不填不可信的产物。** sha256 与登记值不符就不填，只在拒填清单里出现。
3. **每个数字都能追到底。** 正文里的每个 ``⟨Mn⟩`` 都要在附录有对应行，
   附录的行也必须真的被引用过；同一个数值多处出现只用同一个标记。
4. **不造数。** 填进表格的数值必须逐字来自所引用的那一条产物记录。
5. **没跑过分析就说没跑过。** 返回空稿 + 明确提示，不按画像"估"一个数。

夹具真跑分析（descriptive / table1 / cox / km / ml_evaluate），跑不起来时跳过——
伪造产物会让上面这些断言全部失去意义。
"""
from __future__ import annotations

import csv
import io
import json
import random
import re
from pathlib import Path

import pytest

from app import backfill, manuscript, manuscript_fill

# 业务逻辑测试，用匿名请求；鉴权中间件由 test_security.py 覆盖（见 conftest._security_mode）
KUNAI_TEST_SECURITY = "off"

PH = manuscript.PH


def _synth_csv() -> bytes:
    random.seed(53)
    rows = [["age", "sex", "egfr", "albumin", "crp", "bmi", "dm",
             "follow_months", "event"]]
    for _ in range(220):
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
def runs():
    import app.analysis_service as svc

    if not getattr(svc, "ALLOW_SCRIPT_EXECUTION", False):
        pytest.skip("分析执行未开启（需 KUNAI_ALLOW_SCRIPT_EXECUTION=1）")
    up = svc.save_upload("mf_fixture.csv", _synth_csv())
    fid = up["file_id"]
    feats = ["age", "egfr", "albumin", "crp", "bmi"]
    jobs = [
        ("descriptive", {}),
        ("table1", {"group_col": "event", "continuous_cols": feats}),
        ("cox", {"duration": "follow_months", "event": "event", "exposure": "egfr",
                 "covariates": ["age", "sex", "crp"]}),
        ("km", {"duration": "follow_months", "event": "event", "group": "sex"}),
        ("ml_evaluate", {"label": "event", "features": feats, "model": "LR"}),
    ]
    made = {}
    for task, params in jobs:
        try:
            svc.run_analysis(fid, task, params, actor="mf-selftest")
            made[task] = True
        except Exception:  # noqa: BLE001
            made[task] = False
    if not made.get("descriptive"):
        pytest.skip("descriptive 跑不起来，无法验证填表")
    yield {"file_id": fid, "made": made}


@pytest.fixture(scope="module")
def filled(runs):
    return manuscript_fill.fill(
        runs["file_id"], "prognosis",
        profile={"rows": 220, "n_cols": 9, "n_numeric": 6, "n_categorical": 3,
                 "has_duration": True, "has_event": True},
    )


# ---------------------------------------------------------------------------
# 一、基本契约
# ---------------------------------------------------------------------------
def test_unknown_plan_returns_reason_not_exception() -> None:
    out = manuscript_fill.fill("任何", "不存在的路线")
    assert out["ok"] is False
    assert "不存在的路线" in out["reason"]


def test_fill_is_ok_and_has_markdown(filled) -> None:
    assert filled["ok"] is True
    assert filled["markdown"].count("\n") > 100
    assert filled["filename"].endswith(".md")


def test_no_run_file_reports_instead_of_guessing() -> None:
    """没跑过分析的数据：不崩、不编，明确说"还没有跑过任何分析"。"""
    import app.analysis_service as svc

    up = svc.save_upload("mf_empty.csv", _synth_csv())
    out = manuscript_fill.fill(up["file_id"], "prognosis",
                              profile={"rows": 220, "n_cols": 9})
    assert out["ok"] is True
    assert out["stats"]["filled"] == 0
    assert out["stats"]["tables_filled"] == 0
    # 骨架必须还在，占位符一个不少
    assert out["markdown"].count(PH) >= 60
    assert "还没有跑过任何分析" in out["markdown"]


# ---------------------------------------------------------------------------
# 二、不猜组别方向
# ---------------------------------------------------------------------------
def test_group_columns_stay_placeholder(filled, runs) -> None:
    """表 1 的「训练集 / 验证集」列没有拆分信息，必须留空。"""
    text = filled["markdown"]
    assert filled["stats"]["split_placeholders"] > 0
    # 这些列对应的数值项不应出现（训练集/验证集不是产物里的组）
    assert "训练集" in text and "验证集" in text


def test_grouped_n_header_not_guessed(runs) -> None:
    """诊断路线的表头有两个按分组的 n，系统只掌握总体 n，不能拆，故留空。

    这是本模块最重要的一条「不做」：把 220 平摊成 110/110 看着很合理，
    但与真实分组无关，属于凭空造数。
    """
    out = manuscript_fill.fill(runs["file_id"], "diagnosis",
                              profile={"rows": 220, "n_cols": 9,
                                       "has_binary_label": True})
    t1 = out["markdown"].split("表 1 基线特征")[1].split("###")[0]
    assert t1.count(PH) >= 2, "两个分组的 n 位应保持待填"
    assert any("按分组各一个" in w for w in out["warnings"])


# ---------------------------------------------------------------------------
# 三、标记可追溯
# ---------------------------------------------------------------------------
def test_every_mark_has_appendix_row_and_vice_versa(filled) -> None:
    md = filled["markdown"]
    used = set(re.findall(r"⟨(M\d+)⟩", md))
    listed = set(re.findall(r"\|\s*⟨(M\d+)⟩\s*\|", md))
    assert used, "应有溯源标记"
    assert used == listed, f"标记与溯源表不一致：正文多 {used - listed}，表多 {listed - used}"


def test_same_value_reuses_one_mark(filled) -> None:
    """同一来源在表格与结果段各出现一次，应复用同一标记（否则核对要确认两遍）。"""
    md = filled["markdown"]
    n_marks = len(set(re.findall(r"⟨(M\d+)⟩", md)))
    assert n_marks == len(filled["fills"])
    slots = [(r["label"], r["run_id"]) for r in filled["fills"]]
    # 附录里不应出现同一 (label, run) 两行
    assert len(slots) == len(set(slots))


def test_appendix_sha_matches_artifact(filled, runs) -> None:
    """附录里的 sha256 前 12 位必须能与产物文件对上——这是"可回原产物核对"的凭据。"""
    base = Path("var/analysis")
    checked = 0
    for row in filled["fills"][:20]:
        if not row["artifact"] or not row["run_id"]:
            continue
        f = base / row["run_id"] / row["artifact"]
        if not f.is_file():
            continue
        import hashlib
        actual = hashlib.sha256(f.read_bytes()).hexdigest()[:12]
        assert actual == row["sha256"], f"{row['artifact']} 的 sha256 不符"
        checked += 1
    assert checked > 0, "至少应有一条能对上产物"


# ---------------------------------------------------------------------------
# 四、不造数
# ---------------------------------------------------------------------------
_NUM = re.compile(r"\d+(?:\.\d+)?")


def test_filled_cells_come_from_artifacts(filled) -> None:
    """表格里填进去的每个数字，都必须能在对应条目里找到。"""
    items = backfill.collect(filled["file_id"])["items"]
    pool: set[str] = set()
    for it in items:
        pool.update(_NUM.findall(str(it.get("display") or "")))
    # 只看正文（附录是溯源表，里面本来就有 run_id 与 sha256 的十六进制串）
    md = filled["markdown"].split("## 九、数值溯源表")[0]
    for line in md.splitlines():
        if not line.startswith("|") or "⟨M" not in line:
            continue
        # 先把 ⟨Mn⟩ 标记剥掉，否则标记序号会被当成数值
        bare = re.sub(r"⟨M\d+⟩", "", line)
        for num in _NUM.findall(bare):
            if num in ("1", "2", "3", "4", "5", "6", "7", "8", "9", "0"):
                continue          # 标记编号与列序
            assert num in pool, f"表格里出现了产物中没有的数：{num}（行：{line[:60]}）"


def test_declaration_states_machine_transcription(filled) -> None:
    d = filled["markdown"]
    assert "机械转录" in d
    assert "未做任何计算" in d
    assert "未参与研究设计" in d
    # 复核人必须留空给作者签，不能替作者宣称已核
    assert "复核人：「" + PH + "」" in d
    assert "不要直接投稿" in d


# ---------------------------------------------------------------------------
# 五、产物被改动 → 拒填
# ---------------------------------------------------------------------------
def test_tampered_artifact_is_skipped_not_written(runs, tmp_path) -> None:
    """改一个字节后，该条目不进正文，只在拒填清单里。"""
    items = backfill.collect(runs["file_id"])["items"]
    target = next((it for it in items
                   if it["slot"].startswith("t1_") and it["slot"].endswith("_p")
                   and it["source"]["trusted"]), None)
    if target is None:
        pytest.skip("没有可篡改的 table1 产物")
    art = Path("var/analysis") / target["source"]["run_id"] / target["source"]["artifact"]
    raw = art.read_bytes()
    try:
        art.write_bytes(raw + b"\x00")
        out = manuscript_fill.fill(runs["file_id"], "prognosis",
                                  profile={"rows": 220, "n_cols": 9})
        assert any(s["slot"] == target["slot"] for s in out["skipped"]), out["skipped"][:3]
        assert out["stats"]["items_untrusted"] >= 1
        assert any("校验未通过" in w for w in out["warnings"])
    finally:
        art.write_bytes(raw)


# ---------------------------------------------------------------------------
# 六、结构自洽
# ---------------------------------------------------------------------------
def test_table_rows_match_column_count(filled) -> None:
    """markdown 表格错列会静默渲染成乱表，必须逐行数清楚。"""
    md = filled["markdown"]
    lines = md.splitlines()
    for i, line in enumerate(lines):
        if not line.startswith("|") or i + 1 >= len(lines):
            continue
        if not lines[i + 1].startswith("|"):
            continue
        if set(lines[i + 1].replace("|", "").replace("-", "").strip()) != set():
            continue          # 不是分隔行
        header_n = len([c for c in line.split("|")[1:-1]])
        assert len([c for c in lines[i + 1].split("|")[1:-1]]) == header_n


def test_remaining_placeholder_count_is_self_consistent(filled) -> None:
    assert filled["stats"]["remaining_placeholders"] == filled["markdown"].count(PH)


def test_placeholders_did_not_increase_by_filling(runs) -> None:
    """填入只会减少占位符——若增加说明串改了骨架正文。"""
    base = manuscript.scaffold("prognosis", {"rows": 220, "n_cols": 9,
                                            "has_duration": True, "has_event": True})
    out = manuscript_fill.fill(runs["file_id"], "prognosis",
                              profile={"rows": 220, "n_cols": 9,
                                       "has_duration": True, "has_event": True})
    # 允许增加的部分只有：表 1 逐行展开后的「训练集/验证集」空格 + 声明里的签名字段
    added = out["stats"]["remaining_placeholders"] - base["stats"]["placeholders"]
    assert added <= out["stats"]["split_placeholders"] + 4, (
        f"多出 {added} 个占位，超过「拆分列 + 签名」允许的范围")


def test_unfilled_tables_explained(filled) -> None:
    """没填的表必须给原因，不能静默留空。"""
    for u in filled["unfilled"]:
        assert u["table"] and u["why"]
        assert len(u["why"]) > 8


def test_unused_items_explained(filled) -> None:
    for u in filled["unused"]:
        assert u["why"], u["slot"]


def test_stats_internally_consistent(filled) -> None:
    st = filled["stats"]
    assert st["filled"] == len(filled["fills"])
    assert st["tables_filled"] <= st["tables_total"]
    assert st["items_available"] >= st["filled"]


# ---------------------------------------------------------------------------
# 七、HTTP 层
# ---------------------------------------------------------------------------
def test_api_fill_requires_plan_id() -> None:
    from fastapi.testclient import TestClient

    from app.main import app

    c = TestClient(app)
    assert c.post("/api/workbench/manuscript/fill",
                  json={"file_id": "x"}).status_code == 422


def test_api_fill_unknown_plan_404(runs) -> None:
    from fastapi.testclient import TestClient

    from app.main import app

    c = TestClient(app)
    r = c.post("/api/workbench/manuscript/fill",
               json={"file_id": runs["file_id"], "plan_id": "nope"})
    assert r.status_code == 404


def test_api_fill_returns_markdown(runs) -> None:
    from fastapi.testclient import TestClient

    from app.main import app

    c = TestClient(app)
    r = c.post("/api/workbench/manuscript/fill",
               json={"file_id": runs["file_id"], "plan_id": "prognosis"})
    assert r.status_code == 200
    d = r.json()
    assert d["markdown"].count(PH) > 0
    assert d["stats"]["filled"] > 0
    assert d["filename"].endswith(".md")
