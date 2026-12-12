"""内部验证（Bootstrap 乐观度校正）的正确性测试。

测的不是"能跑"，而是"扣掉的是不是该扣的那部分"：
* 无信号数据（结局与变量无关）时，表观 AUC 会被小样本抬高，校正后应回到 0.5 附近；
* 校准斜率应显著小于 1（严重过拟合的正确信号）；
* 同种子可复现；表观值与手工算的 AUC 完全一致。
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from kunai_std.stats.internal_validation import bootstrap_optimism  # noqa: E402
from kunai_std.stats.prediction import _auc  # noqa: E402


def _noise_df(seed=2, n=40, k=5):
    """结局与变量完全无关：真正的 AUC = 0.5，表观 AUC 的抬高全是乐观度。"""
    rng = np.random.default_rng(seed)
    df = pd.DataFrame(rng.normal(size=(n, k)), columns=[f"x{i}" for i in range(1, k + 1)])
    df["y"] = rng.binomial(1, 0.5, n)
    return df


def _cox_df(seed=5, n=160):
    rng = np.random.default_rng(seed)
    x1, x2 = rng.normal(size=n), rng.normal(size=n)
    h = 0.02 * np.exp(0.8 * x1 - 0.5 * x2)
    t = rng.exponential(1 / h)
    c = rng.exponential(60, n)
    return pd.DataFrame({"time": np.minimum(t, c), "event": (t <= c).astype(int),
                         "x1": x1, "x2": x2})


def test_apparent_auc_matches_manual():
    """表观 AUC 必须等于"同一模型在同一批数据上"的手工 AUC。"""
    df = _noise_df(seed=3, n=60)
    res = bootstrap_optimism(df, y="y", xs=[f"x{i}" for i in range(1, 6)],
                             n_boot=20, plot=False)
    from kunai_std.stats.linear import design_matrix
    from kunai_std.stats.logistic import logit_fit

    X, _, _ = design_matrix(df[[f"x{i}" for i in range(1, 6)]], [f"x{i}" for i in range(1, 6)])
    beta = logit_fit(X, df["y"].to_numpy(float))["beta"]
    manual = _auc(df["y"].to_numpy(float), X @ beta)
    # metrics 里按 4 位小数落盘，容差取 1e-3 足够区分"算错"与"取整"
    assert abs(res.metrics["c_apparent"] - manual) < 1e-3


def test_no_signal_is_penalised_not_rewarded():
    """无信号 + 5 个变量 + n=40：表观虚高，校正后应明显靠近 0.5，斜率应远小于 1。"""
    df = _noise_df(seed=2, n=40)
    res = bootstrap_optimism(df, y="y", xs=[f"x{i}" for i in range(1, 6)],
                             n_boot=100, plot=False)
    m = res.metrics
    assert m["optimism"] > 0.05, "无信号时乐观度必然为正"
    assert abs(m["c_corrected"] - 0.5) < abs(m["c_apparent"] - 0.5) - 0.05, \
        "校正后应更接近 0.5"
    assert m["slope_corrected"] < 0.8, "严重过拟合时校准斜率应明显小于 1"


def test_reproducible_with_seed():
    df = _noise_df(seed=4, n=50)
    xs = [f"x{i}" for i in range(1, 6)]
    a = bootstrap_optimism(df, y="y", xs=xs, n_boot=30, seed=99, plot=False)
    b = bootstrap_optimism(df, y="y", xs=xs, n_boot=30, seed=99, plot=False)
    assert a.metrics["optimism"] == b.metrics["optimism"]
    assert a.metrics["c_corrected"] == b.metrics["c_corrected"]
    assert a.tables["optimism"].equals(b.tables["optimism"])


def test_cox_reports_c_index_and_corrects_downward():
    df = _cox_df()
    res = bootstrap_optimism(df, time="time", event="event", xs=["x1", "x2"],
                             n_boot=30, plot=False)
    m = res.metrics
    assert m["metric"] == "C-index" and m["model"] == "cox"
    assert 0.6 < m["c_apparent"] < 0.9          # 真实模型有中等区分度
    assert m["optimism"] > 0                     # 只有两个变量，仍应为正
    assert m["c_corrected"] < m["c_apparent"]
    assert 0.5 < m["slope_corrected"] <= 1.05


def test_categorical_text_column_is_encoded():
    rng = np.random.default_rng(6)
    n = 80
    sex = rng.choice(["男", "女"], n)
    age = rng.normal(60, 9, n)
    lp = 0.05 * (age - 60) + 0.6 * (sex == "男")
    y = rng.binomial(1, 1 / (1 + np.exp(-lp)))
    df = pd.DataFrame({"y": y, "年龄": age, "性别": sex})
    res = bootstrap_optimism(df, y="y", xs=["年龄", "性别"], n_boot=30, plot=False)
    assert res.metrics["n_vars"] == 2
    assert res.metrics["c_apparent"] > 0.5


def test_missing_outcome_raises():
    df = _noise_df(seed=1, n=40)
    with pytest.raises(ValueError, match="结局列"):
        bootstrap_optimism(df, xs=["x1", "x2"], n_boot=20, plot=False)


def test_empty_predictors_raises():
    df = _noise_df(seed=1, n=40)
    with pytest.raises(ValueError, match="预测变量"):
        bootstrap_optimism(df, y="y", xs=[], n_boot=20, plot=False)


def test_too_few_events_raises():
    df = _noise_df(seed=1, n=40)
    df["y"] = 0
    df.loc[:4, "y"] = 1                          # 只有 5 个事件
    with pytest.raises(ValueError, match="事件数"):
        bootstrap_optimism(df, y="y", xs=["x1", "x2"], n_boot=20, plot=False)
