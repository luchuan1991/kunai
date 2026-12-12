"""能力台（caps）与 harness 的回归测试：不跑训练，只测「参数与路径不能错」。

为什么单独一套
--------------
能力台把 185 个命令的签名翻译成表单，任何一处类型转换/路径校验写错，用户点下去就是
500 或空结果。这里用纯函数测试把三类风险钉住：schema 完整性、类型纠偏、数据路径白名单。
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

WEBAPP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WEBAPP))

from app import cap_catalog, gap_service  # noqa: E402


def test_catalog_covers_all_lines():
    cat = cap_catalog.catalog()
    assert len(cat["lines"]) >= 15
    assert len(cat["caps"]) >= 150
    keys = {l["key"] for l in cat["lines"]}
    assert {"stats", "ml", "dl", "llm"} <= keys
    # 「缺口复现」不再单独成行：13 个实验按方法并入各自领域线路，
    # 所以这里断言它没有独立行，而不是断言它存在。
    assert "gap" not in keys
    gap_caps = [c for c in cat["caps"] if c["entry"].startswith(cap_catalog.GAP_ENTRY_PREFIX)]
    assert len(gap_caps) == 13
    assert len({c["entry"] for c in gap_caps}) == 13        # 不能出现两份同 entry
    assert all(c["line"] != cap_catalog.GAP_LINE for c in gap_caps)
    for c in cat["caps"]:
        assert c["entry"] and ":" in c["entry"]
        assert isinstance(c["params"], list)


def test_find_returns_none_for_unknown():
    assert cap_catalog.find("kunai_std.nope:nothing") is None


def test_coerce_types_and_columns():
    cap = cap_catalog.find("kunai_std.ml.train:train_classifier")
    assert cap is not None
    out = cap_catalog.coerce(cap, {"outcome": "y", "features": ["a", "b"], "cv": "3",
                                   "test_size": "0.25", "unknown_key": 1})
    assert out["features"] == ["a", "b"]
    assert out["cv"] == 3 and isinstance(out["cv"], int)
    assert abs(out["test_size"] - 0.25) < 1e-9
    assert "unknown_key" not in out          # 目录外的键一律丢弃


def test_coerce_columns_from_comma_string():
    cap = cap_catalog.find("kunai_std.stats.logistic:logit")
    out = cap_catalog.coerce(cap, {"y": "y", "xs": "age，crp, bmi"})
    assert out["xs"] == ["age", "crp", "bmi"]


def test_start_job_rejects_unknown_cap():
    with pytest.raises(KeyError):
        gap_service.start_job("kunai_std.nope:nothing", {}, kind="cap")


def test_data_whitelist():
    from app.api.caps import _resolve_data

    ok = _resolve_data("_data/demo/clinic.csv")
    assert ok and ok.endswith("clinic.csv")

    with pytest.raises(Exception):
        _resolve_data("webapp/config.yaml")     # 不在 _data / caps_data 下
    with pytest.raises(Exception):
        _resolve_data("../../etc/passwd")


def test_harness_plan_shape():
    REPO = WEBAPP.parent
    if str(REPO) not in sys.path:
        sys.path.insert(0, str(REPO))
    import pandas as pd

    from kunai_std.llm.harness import Profile, plan

    df = pd.read_csv(REPO / "_data" / "demo" / "clinic.csv", nrows=60)
    prof = Profile.from_frame(df)
    res = plan("做一个预测模型", prof, features=["age", "crp"])
    assert res["candidates"], "至少要给一个候选"
    for c in res["candidates"]:
        assert c["entry"].count(":") == 1
        assert c["reason"]
    # narrative 在 API 层生成（/api/harness/plan），规则层只给候选与说明
    from kunai_std.llm.harness import narrate

    assert narrate(res)
