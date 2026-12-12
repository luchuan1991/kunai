"""R 引擎契约测试：有 R 用 R、无 R 回退、强制 R 报错、结果口径对齐。

本机（Windows 内网开发机）通常没有 R，因此**数值一致性测试会自动跳过**；
在医院服务器装好 R + mice/glmnet/cmprsk 后，同一套测试会真正比对两种引擎。
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import kunai_std as ks  # noqa: E402
from kunai_std.rbridge import REngineError, r_status  # noqa: E402
from kunai_std.stats.r_backend import has_r_package, r_doctor, resolve_engine  # noqa: E402

HAS_R = r_status().available


def test_engine_contract_without_r():
    eng, _detail = resolve_engine("auto", ("mice",))
    assert eng in {"r", "python"}
    if not HAS_R:
        assert eng == "python"
        with pytest.raises(REngineError):
            resolve_engine("r", ("mice",))
    assert resolve_engine("python", ("mice",))[0] == "python"


def test_unknown_package_is_false():
    assert has_r_package("kunai_pkg_that_does_not_exist") is False


def test_doctor_report_shape():
    rep = r_doctor()
    assert set(rep) >= {"available", "packages"}
    assert isinstance(rep["packages"], dict)


def test_impute_records_engine_used():
    rng = np.random.default_rng(3)
    n = 120
    x1 = rng.normal(size=n)
    x2 = 0.5 * x1 + rng.normal(size=n)
    y = 1.0 * x1 - 0.5 * x2 + rng.normal(size=n)
    df = pd.DataFrame({"x1": x1, "x2": x2, "y": y})
    df = df.mask(rng.random((n, 3)) < 0.1)
    res = ks.stats.impute_and_pool(df, "y", ["x1", "x2"], m=2, max_iter=2, engine="auto")
    assert res.metrics["engine"] in {"python", "r:mice"}
    assert "pooled" in res.tables


@pytest.mark.skipif(not HAS_R, reason="本机未安装 R")
def test_r_mice_parity_with_python():
    if not has_r_package("mice"):
        pytest.skip("R 缺 mice 包")
    rng = np.random.default_rng(5)
    n = 150
    x1 = rng.normal(size=n)
    x2 = 0.6 * x1 + rng.normal(size=n)
    df = pd.DataFrame({"x1": x1, "x2": x2}).mask(rng.random((n, 2)) < 0.15)
    py = ks.stats.impute_mice(df, ["x1", "x2"], m=2, max_iter=3, engine="python")
    rr = ks.stats.impute_mice(df, ["x1", "x2"], m=2, max_iter=3, engine="r")
    assert rr["engine"] == "r:mice"
    # 两种引擎插补后的边际均值应接近（同一数据、同一缺失机制）
    m_py = py["datasets"][0]["x1"].mean()
    m_r = rr["datasets"][0]["x1"].mean()
    assert abs(m_py - m_r) < 0.2


@pytest.mark.skipif(not HAS_R, reason="本机未安装 R")
def test_r_glmnet_and_crr_available():
    if not has_r_package("glmnet"):
        pytest.skip("R 缺 glmnet 包")
    rng = np.random.default_rng(6)
    n = 200
    X = rng.normal(size=(n, 4))
    y = (rng.random(n) < 1 / (1 + np.exp(-(X[:, 0] - X[:, 1])))).astype(int)
    df = pd.DataFrame(X, columns=[f"x{i}" for i in range(4)])
    df["y"] = y
    res = ks.stats.penalized_regression(df, "y", [f"x{i}" for i in range(4)],
                                        family="binomial", cv=3, engine="r")
    assert res.metrics["engine"] == "r:glmnet"
    assert "x0" in res.metrics["selected"]
