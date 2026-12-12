"""回归入口的两个"表单才踩得到"的坑。

1. logit 在**有缺失值**时崩：data 是 dropna 后的子集，raw_y 仍是原始长度，
   用布尔 Series 索引 raw_y 会报 Unalignable boolean Series；
2. multi_model_strategy 的 y 在 Cox 模式下可省，但签名没默认值 → 驱动判成必填。
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from kunai_std.stats.logistic import logit  # noqa: E402
from kunai_std.stats.multimodel import multi_model_strategy  # noqa: E402


@pytest.fixture()
def df_with_na():
    rng = np.random.default_rng(7)
    n = 200
    x1 = rng.normal(size=n)
    x2 = rng.normal(size=n)
    lp = -1.0 + 0.9 * x1 - 0.4 * x2
    y = rng.binomial(1, 1 / (1 + np.exp(-lp)))
    x1 = x1.copy()
    x1[:20] = np.nan                     # 有缺失，data 会比原表短
    return pd.DataFrame({"y": y, "x1": x1, "x2": x2})


def test_logit_with_missing_values(df_with_na):
    res = logit(df_with_na, y="y", xs=["x1", "x2"])
    assert res.metrics["n"] == 180
    assert 0.6 < res.metrics["auc"] < 0.85
    assert res.metrics["n_dropped"] == 20


def test_logit_reports_event_direction(df_with_na):
    res = logit(df_with_na, y="y", xs=["x1", "x2"])
    assert res.metrics["event_level"] == "1"


def test_multimodel_cox_without_y():
    rng = np.random.default_rng(11)
    n = 240
    x = rng.normal(size=n)
    a = rng.normal(size=n)
    h = 0.05 * np.exp(0.7 * x + 0.3 * a)
    t = rng.exponential(1 / h)
    c = rng.exponential(24, n)
    df = pd.DataFrame({"x": x, "a": a, "time": np.minimum(t, c),
                       "event": (t <= c).astype(int)})
    res = multi_model_strategy(df, exposure="x", models=[["a"]], family="cox",
                              time="time", event="event")
    assert res.metrics["n_models"] >= 2      # 自动加一个未校正模型
    assert res.metrics["exposure"] == "x"


def test_multimodel_rejects_exposure_in_covariates():
    rng = np.random.default_rng(13)
    n = 100
    df = pd.DataFrame({"y": rng.normal(size=n), "x": rng.normal(size=n)})
    with pytest.raises(ValueError, match="不能重复放入焦点暴露"):
        multi_model_strategy(df, y="y", exposure="x", models=[["x"]], family="linear")
