"""智能研究顾问单元测试 + API 冒烟。

运行：cd webapp && python -m pytest tests/test_advisor.py -v
覆盖：固定画像样例断言 / 纯表格参考缺口 / sol 归类 / 步骤·缺口结构 / API 冒烟与确定性。
"""

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.advisor import (
    build_gaps,
    build_profile,
    build_steps,
    classify_sol,
    detect_columns,
    global_gaps,
    recommend,
    score_types,
    sols_for_type,
)
from app.config import STATIC_DIR
from app.main import app

# 业务逻辑测试，用匿名请求；鉴权中间件由 test_security.py 覆盖（见 conftest._security_mode）
KUNAI_TEST_SECURITY = "off"

client = TestClient(app)
SAMPLE = STATIC_DIR / "sample" / "demo_clinical.csv"


def _col(name, dtype="numeric", n_unique=100, missing=0, missing_pct=0.0, sample=""):
    return {
        "name": name, "dtype": dtype, "n_unique": n_unique,
        "missing": missing, "missing_pct": missing_pct, "sample": sample,
    }


def _profile(**kw):
    """构造最小可用的 profile（全部特征键默认 False/0），供 score_types 等纯函数断言。"""
    base = {
        "rows": 200, "n_cols": 5, "n_numeric": 0, "n_categorical": 0,
        "has_group": False, "has_binary_label": False, "has_multiclass_label": False,
        "has_numeric_outcome": False, "has_duration": False, "has_event": False,
        "has_exposure": False, "has_id": False, "has_date": False,
        "has_text_col": False, "has_image_ref": False, "has_report_ref": False,
        "has_genomic_ref": False, "missing_ratio": 0.0, "n_missing_cols": 0,
        "small_sample": False, "tiny_sample": False, "modality": "tabular",
        "identified": {
            "duration_col": None, "event_col": None, "outcome_col": None,
            "label_col": None, "group_col": None, "exposure_col": None, "id_col": None,
            "numeric_cols": [], "categorical_cols": [], "feature_cols": [],
        },
    }
    base.update(kw)
    return base


def _upload() -> dict:
    with open(SAMPLE, "rb") as fh:
        content = fh.read()
    resp = client.post(
        "/api/workbench/upload",
        files={"file": ("demo_clinical.csv", content, "text/csv")},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


# ---------------------------------------------------------------------------
# 固定画像样例断言（纯函数，无需服务器）
# ---------------------------------------------------------------------------
def test_score_survival_highest():
    scores, reasons = score_types(_profile(has_duration=True, has_event=True))
    assert scores["survival"] == 0.9
    assert "检测到生存时间列 + 事件列" in reasons["survival"]
    assert max(scores.values()) == scores["survival"]


def test_score_clinical_modeling_binary():
    scores, reasons = score_types(_profile(has_binary_label=True))
    assert scores["clinical-modeling"] == 0.8
    assert "检测到二分类结局列" in reasons["clinical-modeling"]


def test_score_ml_tabular_binary():
    scores, reasons = score_types(_profile(has_binary_label=True, n_numeric=8))
    assert scores["ml-tabular"] == 0.6
    assert "二分类标签 + ≥2 数值特征" in reasons["ml-tabular"]


def test_references_for_pure_table():
    """纯表格（无影像/文本引用列）→ 影像/病理/文本类进 references 且带 blocker 缺口。"""
    cols = [
        _col("age", "numeric", 100),
        _col("sex", "categorical", 2),
        _col("group", "categorical", 2),
    ]
    result = recommend(cols, 200)
    refs = {r["type"]: r for r in result["references"]}
    for t in ("radiomics", "pathology", "text-nlp"):
        assert t in refs
        assert refs[t]["executable"] is False
        assert any(g["severity"] == "blocker" for g in refs[t]["gaps"])
    # 参考类型不进入主推荐
    rec_types = {r["type"] for r in result["recommendations"]}
    assert "radiomics" not in rec_types


def test_classify_sol_survival_radiomics():
    tags = classify_sol(
        "sol14.radiomics-single_multi_center-survival_analysis-clinical", "")
    assert "radiomics" in tags
    assert "survival" in tags


def test_classify_sol_fallback_multimodal():
    # sol24 slug/标题均无关键词且不在默认映射 → multimodal 兜底
    assert classify_sol("sol24.environmental_exposure-trajectory-spatiotemporal-association", "") == ["multimodal"]


def test_build_steps_structure():
    ident = {
        "duration_col": "duration", "event_col": "event", "outcome_col": "label",
        "label_col": "label", "group_col": "group", "exposure_col": None, "id_col": "id",
        "numeric_cols": ["age", "duration", "f1", "f2"], "categorical_cols": ["group"],
        "feature_cols": ["age", "f1", "f2"],
    }
    profile = _profile(has_duration=True, has_event=True, has_group=True)
    profile["identified"] = ident
    steps = build_steps("survival", profile)
    assert len(steps) >= 1
    assert [s["order"] for s in steps] == list(range(1, len(steps) + 1))
    assert all(s["kind"] == "task" and s["action"] == "run" for s in steps)
    task_ids = [s["id"] for s in steps]
    assert "km" in task_ids and "cox" in task_ids


def test_build_gaps_survival_missing_event():
    gaps = build_gaps("survival", _profile(has_duration=True, has_event=False))
    assert any(g["type"] == "missing_event" and g["severity"] == "blocker" for g in gaps)


def test_build_gaps_radiomics_blocker():
    gaps = build_gaps("radiomics", _profile())
    assert any(g["severity"] == "blocker" and "影像" in g["message"] for g in gaps)


def test_global_gaps_sample_missing():
    gaps = global_gaps(_profile(small_sample=True, missing_ratio=0.4))
    types = {g["type"] for g in gaps}
    assert "sample_size" in types
    assert "missing_ratio" in types


def test_sols_for_type_survival():
    sols = sols_for_type("survival")
    ids = {s["id"] for s in sols}
    assert {14, 26, 27, 39}.issubset(ids)


# ---------------------------------------------------------------------------
# 画像派生（真实 demo 列结构）
# ---------------------------------------------------------------------------
def test_detect_columns_demo():
    cols = [
        _col("id", "categorical", 200, sample="P001 / P002 / P003"),
        _col("age", "numeric", 100),
        _col("sex", "categorical", 2),
        _col("bmi", "numeric", 100),
        _col("group", "categorical", 2),
        _col("duration", "numeric", 100),
        _col("event", "numeric", 2),
        _col("label", "numeric", 2),
    ] + [_col(f"feature_{i}", "numeric", 100) for i in range(1, 9)]
    ident = detect_columns(cols, 200)
    assert ident["duration_col"] == "duration"
    assert ident["event_col"] == "event"
    assert ident["outcome_col"] == "label"
    assert ident["label_col"] == "label"
    assert ident["group_col"] == "group"
    assert ident["exposure_col"] is None
    assert len(ident["feature_cols"]) == 10


# ---------------------------------------------------------------------------
# API 冒烟 + 确定性
# ---------------------------------------------------------------------------
# Bug 修复回归：低分类型不丢弃 / overrides 校验 / has_numeric_outcome 口径
# ---------------------------------------------------------------------------
def test_survival_missing_event_goes_to_references():
    """Bug#1：只有 duration 无 event → survival(0.4) 进 references，带 blocker 缺口。"""
    result = recommend([_col("duration", "numeric", 100)], 200)
    refs = {r["type"]: r for r in result["references"]}
    assert "survival" in refs
    surv = refs["survival"]
    assert surv["executable"] is False
    assert surv["confidence"] == 0.4
    assert "仅检测到生存时间列，缺事件指示列" in surv["reasons"]
    assert any(g["type"] == "missing_event" and g["severity"] == "blocker" for g in surv["gaps"])
    assert all(r["type"] != "survival" for r in result["recommendations"])


def test_overrides_invalid_column_422():
    """Bug#2：overrides 非法列名 / 非法 dtype 抛 422。"""
    cols = [_col("age", "numeric", 100), _col("group", "categorical", 2)]
    with pytest.raises(HTTPException) as ei:
        recommend(cols, 200, {"duration": "NOT_EXIST"})
    assert ei.value.status_code == 422
    assert "不存在" in ei.value.detail

    cols2 = cols + [_col("stage", "categorical", 4)]
    with pytest.raises(HTTPException) as ei2:
        recommend(cols2, 200, {"duration": "stage"})
    assert ei2.value.status_code == 422
    assert "数值或二分类" in ei2.value.detail


def test_group_age_bmi_no_phantom_clinical_modeling():
    """Issue#3：group+age+bmi 无结局列 → has_numeric_outcome=false，无幻影 clinical-modeling。"""
    cols = [
        _col("group", "categorical", 2),
        _col("age", "numeric", 100),
        _col("bmi", "numeric", 100),
    ]
    result = recommend(cols, 200)
    assert result["profile"]["has_numeric_outcome"] is False
    scores, _ = score_types(result["profile"])
    assert scores.get("clinical-modeling", 0.0) == 0.0
    assert scores["descriptive"] == 1.0
    assert all(r["type"] != "clinical-modeling" for r in result["recommendations"])


# ---------------------------------------------------------------------------
def test_recommend_api_smoke_and_determinism():
    data = _upload()
    payload = {"file_id": data["file_id"]}
    resp = client.post("/api/advisor/recommend", json=payload)
    assert resp.status_code == 200, resp.text
    body = resp.json()

    assert body["ok"] is True
    assert body["profile"]["rows"] == 200
    assert body["profile"]["has_duration"] is True
    assert body["profile"]["has_event"] is True
    assert body["profile"]["has_binary_label"] is True
    assert body["profile"]["has_numeric_outcome"] is False
    # P1 增强示例数据补了 treatment 0/1 列，advisor 应识别出暴露/处理列
    assert body["profile"]["has_exposure"] is True

    assert len(body["recommendations"]) >= 1
    top = body["recommendations"][0]
    # 有了 treatment 列后，临床预测建模（logistic/subgroup/psm）得分 0.8+0.3=1.1，高于生存分析 0.9
    assert top["type"] == "clinical-modeling"
    assert top["confidence"] == 1.1

    rec_types = [r["type"] for r in body["recommendations"]]
    assert "ml-tabular" in rec_types

    refs = {r["type"]: r for r in body["references"]}
    for t in ("radiomics", "deep-learning", "pathology"):
        assert t in refs
        assert refs[t]["executable"] is False
        assert any("还需" in g["message"] for g in refs[t]["gaps"])

    # 确定性：两次请求结果完全一致
    resp2 = client.post("/api/advisor/recommend", json=payload)
    assert resp2.status_code == 200
    body2 = resp2.json()
    assert body2["recommendations"] == body["recommendations"]
    assert body2["references"] == body["references"]
    assert body2["profile"] == body["profile"]
