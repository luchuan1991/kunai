"""分析工作台 P0 集成测试（adapter 冒烟 + 注册表范围 + 端到端链路）。

运行：cd webapp && python -m pytest tests/test_analysis.py -v
（配合 KUNAI_ALLOW_SCRIPT_EXECUTION=1 可跑完整 run→artifact→zip 链路；
 未开启时 run 端到端用例自动跳过。）

adapter 冒烟是最大风险点：直接喂样例数据调 12 个适配函数（8 统计 + 4 ML），
确认每个都能真实产出 xlsx / png，而非仅验证 HTTP 路由。
"""

from __future__ import annotations

import os
import shutil
import sys
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# 把 packages/medstat 注入 sys.path（与 worker 子进程同源），使 adapter 可 import
from app.config import ANALYSIS_DIR, STATIC_DIR, package_paths

for _p in package_paths():
    if _p not in sys.path:
        sys.path.insert(0, _p)

import pandas as pd  # noqa: E402

from app.analysis_adapters import (  # noqa: E402
    run_cox,
    run_descriptive,
    run_hypothesis,
    run_km,
    run_logistic,
    run_ml_evaluate,
    run_ml_feature_select,
    run_ml_interpretability,
    run_ml_model,
    run_psm,
    run_subgroup,
    run_table1,
)
from app.analysis_registry import TASKS  # noqa: E402
from app.main import app  # noqa: E402

client = TestClient(app)
SAMPLE = STATIC_DIR / "sample" / "demo_clinical.csv"

_FEATS = [f"feature_{i}" for i in range(1, 9)]


def _sample_df() -> pd.DataFrame:
    return pd.read_csv(SAMPLE)


def _run(fn, params: dict, base_dir: Path) -> list:
    """调用适配函数并返回产物名列表（自动建独立输出目录）。"""
    out = base_dir / fn.__name__
    out.mkdir(parents=True, exist_ok=True)
    return fn(_sample_df(), dict(params), str(out))


@pytest.fixture
def analysis_out_dir():
    """真实 var/analysis 风格输出目录：让 adapter 冒烟覆盖 safe-delete 等真实路径行为。"""
    d = ANALYSIS_DIR / f"_adapter_test_{uuid.uuid4().hex[:8]}"
    d.mkdir(parents=True, exist_ok=True)
    try:
        yield d
    finally:
        shutil.rmtree(d, ignore_errors=True)


# ---------------------------------------------------------------------------
# 注册表范围：17 任务（8 统计 + 4 ML + 5 中医），Cox 含 Nomogram
# ---------------------------------------------------------------------------
def test_registry_has_17_tasks():
    ids = [t["id"] for t in TASKS]
    assert len(ids) == 17
    stat = {t["id"] for t in TASKS if t["track"] == "stat"}
    ml = {t["id"] for t in TASKS if t["track"] == "ml"}
    tcm = {t["id"] for t in TASKS if t["track"] == "tcm"}
    assert stat == {"descriptive", "table1", "hypothesis", "logistic",
                    "km", "cox", "psm", "subgroup"}
    assert ml == {"ml_feature_select", "ml_model", "ml_evaluate", "ml_interpretability"}
    assert tcm == {"tcm_freq", "tcm_property", "tcm_effect", "tcm_assoc", "tcm_cluster"}


def test_registry_cox_has_nomogram():
    cox = next(t for t in TASKS if t["id"] == "cox")
    eps = cox["entrypoints"]
    assert "cox_confounding.stepwise_models:fit_all" in eps
    assert "models.nomogram:create_cox_nomogram" in eps
    assert "models.nomogram:plot_nomogram" in eps
    assert {"kind": "image", "ext": ".png"} in cox["outputs"]


# ---------------------------------------------------------------------------
# 8 个统计 adapter 冒烟（真实调用 medstat，产出 xlsx/png）
# ---------------------------------------------------------------------------
def test_adapter_descriptive(tmp_path):
    arts = _run(run_descriptive, {"continuous_cols": ["age", "bmi"], "categorical_cols": ["sex"]}, tmp_path)
    names = [a.name for a in arts]
    assert any(n.endswith(".xlsx") for n in names)
    assert any(n.endswith(".png") for n in names)


def test_adapter_table1(tmp_path):
    arts = _run(run_table1, {"group_col": "group", "continuous_cols": ["age", "bmi"], "categorical_cols": ["sex"]}, tmp_path)
    names = [a.name for a in arts]
    assert "table1.xlsx" in names
    assert any(n.endswith(".png") for n in names)


def test_adapter_hypothesis(tmp_path):
    arts = _run(run_hypothesis, {"group_col": "group", "continuous_cols": ["age", "bmi"], "categorical_cols": ["sex"]}, tmp_path)
    names = [a.name for a in arts]
    assert any(n.endswith(".xlsx") for n in names)
    assert "pvalue_bar.png" in names


def test_adapter_logistic(tmp_path):
    arts = _run(run_logistic, {"outcome": "label", "features": ["age", "bmi", "sex"]}, tmp_path)
    names = [a.name for a in arts]
    assert "logistic_or.xlsx" in names
    assert "forest_plot.png" in names


def test_adapter_cox(tmp_path):
    arts = _run(run_cox, {"duration": "duration", "event": "event", "exposure": "label", "covariates": ["age", "bmi"]}, tmp_path)
    names = [a.name for a in arts]
    assert "cox_hr.xlsx" in names
    assert "cox_forest.png" in names
    assert "nomogram.png" in names


def test_adapter_km(tmp_path):
    arts = _run(run_km, {"duration": "duration", "event": "event", "group": "group"}, tmp_path)
    names = [a.name for a in arts]
    assert "km_results.xlsx" in names
    assert "km_curve.png" in names


def test_adapter_psm(tmp_path):
    arts = _run(run_psm, {"treatment": "label", "covariates": ["age", "bmi"]}, tmp_path)
    names = [a.name for a in arts]
    assert "psm_balance.xlsx" in names
    assert "love_plot.png" in names


def test_adapter_subgroup(tmp_path):
    arts = _run(run_subgroup, {"outcome": "event", "treatment": "label", "subgroup_var": "sex", "covariates": ["age"]}, tmp_path)
    names = [a.name for a in arts]
    assert "subgroup.xlsx" in names
    assert "subgroup_forest.png" in names


# ---------------------------------------------------------------------------
# 4 个 ML adapter 冒烟（真实调用 medml/zkey_algo）
# ---------------------------------------------------------------------------
def test_adapter_ml_feature_select(analysis_out_dir):
    arts = _run(run_ml_feature_select, {"label": "label", "features": _FEATS}, analysis_out_dir)
    names = [a.name for a in arts]
    assert "feature_selection.xlsx" in names
    assert "feature_importance.png" in names


def test_adapter_ml_model(analysis_out_dir):
    arts = _run(run_ml_model, {"label": "label", "features": _FEATS, "models": ["LR", "RandomForest"]}, analysis_out_dir)
    names = [a.name for a in arts]
    assert "model_performance.xlsx" in names
    assert "predictions.xlsx" in names
    assert "roc_curve.png" in names


def test_adapter_ml_evaluate(analysis_out_dir):
    arts = _run(run_ml_evaluate, {"label": "label", "features": _FEATS, "model": "RandomForest"}, analysis_out_dir)
    names = [a.name for a in arts]
    assert "evaluation_metrics.xlsx" in names
    assert "roc_curve.png" in names
    assert "calibration_curve.png" in names


def test_adapter_ml_interpretability(analysis_out_dir):
    arts = _run(run_ml_interpretability, {"label": "label", "features": _FEATS, "model": "RandomForest", "topn": 8}, analysis_out_dir)
    names = [a.name for a in arts]
    assert "feature_importance.png" in names
    assert "feature_importance_rank.xlsx" in names


# ---------------------------------------------------------------------------
# 存储安全：目录穿越拦截 + 产物 url 不暴露本机路径
# ---------------------------------------------------------------------------
def test_resolve_artifact_blocks_traversal():
    from app.analysis_artifacts import resolve_artifact

    assert resolve_artifact("abc", "../config.yaml") is None
    assert resolve_artifact("abc", "..\\config.yaml") is None
    assert resolve_artifact("abc", "sub/../../etc/passwd") is None
    assert resolve_artifact("abc", "spec.json") is None


def test_artifact_dict_no_absolute_path():
    from app.analysis_artifacts import Artifact, artifact_dict

    d = artifact_dict(Artifact("table1.xlsx", "table", "/abs/path/table1.xlsx", 10), "run123")
    assert "path" not in d
    assert d["url"] == "/api/workbench/artifact/run123/table1.xlsx"


# ---------------------------------------------------------------------------
# 端到端链路：upload → tasks → run → artifact → zip
# （需 KUNAI_ALLOW_SCRIPT_EXECUTION=1；否则跳过）
# ---------------------------------------------------------------------------
def _upload() -> dict:
    with open(SAMPLE, "rb") as fh:
        content = fh.read()
    resp = client.post("/api/workbench/upload",
                       files={"file": ("demo_clinical.csv", content, "text/csv")})
    assert resp.status_code == 200, resp.text
    return resp.json()


@pytest.mark.skipif(
    not os.getenv("KUNAI_ALLOW_SCRIPT_EXECUTION", "").strip().lower() in ("1", "true", "yes"),
    reason="需 KUNAI_ALLOW_SCRIPT_EXECUTION=1 才跑完整执行链路",
)
def test_run_end_to_end():
    data = _upload()
    file_id = data["file_id"]
    # table1（表 + 图）
    resp = client.post("/api/workbench/run", json={
        "file_id": file_id, "task_id": "table1",
        "params": {"group_col": "group", "continuous_cols": ["age", "bmi"], "categorical_cols": ["sex"]},
    })
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "completed"
    names = [a["name"] for a in body["artifacts"]]
    assert any(n.endswith(".xlsx") for n in names)
    assert any(n.endswith(".png") for n in names)
    # 产物条目只暴露相对 url
    for a in body["artifacts"]:
        assert "path" not in a and a.get("url", "").startswith("/api/workbench/artifact/")
    # 单文件下载 + zip
    art = body["artifacts"][0]
    dl = client.get(f"/api/workbench/artifact/{body['task_id']}/{art['name']}")
    assert dl.status_code == 200
    z = client.get(f"/api/workbench/zip/{body['task_id']}")
    assert z.status_code == 200

    # cox（表 + HR 森林图 + Nomogram）
    resp2 = client.post("/api/workbench/run", json={
        "file_id": file_id, "task_id": "cox",
        "params": {"duration": "duration", "event": "event", "exposure": "label", "covariates": ["age", "bmi"]},
    })
    assert resp2.status_code == 200, resp2.text
    body2 = resp2.json()
    assert body2["status"] == "completed"
    names2 = [a["name"] for a in body2["artifacts"]]
    assert "cox_hr.xlsx" in names2
    assert "nomogram.png" in names2
