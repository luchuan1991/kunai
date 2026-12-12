"""因果模块的列编码测试：性别/糖尿病这类文字协变量不能把整份数据清空。

原来各处直接 ``pd.to_numeric(errors="coerce")``：文字列变 NaN → dropna 后报
"有效样本 0 例"（中介）或静默给出 NaN 系数（DID / IPTW）。这组用例锁住新行为。
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from kunai_std.causal import _as_num, did, iptw, mediation  # noqa: E402


def test_as_num_keeps_numeric_untouched():
    s = pd.Series([1.0, 2.5, np.nan])
    out, ref = _as_num(s, "age")
    assert ref is None
    assert out.tolist()[:2] == [1.0, 2.5] and np.isnan(out.iloc[2])


def test_as_num_codes_two_levels_with_reference():
    s = pd.Series(["男", "女", "男", None])
    out, ref = _as_num(s, "sex")
    # 参照取排序后的第一个（"女" < "男" 按 Unicode 顺序）
    assert ref == "女"
    assert out.iloc[0] == 1 and out.iloc[1] == 0
    assert np.isnan(out.iloc[3])


def test_as_num_rejects_multilevel_text():
    s = pd.Series(["轻", "中", "重"])
    with pytest.raises(ValueError, match="重编码"):
        _as_num(s, "分级")


def _did_df(n=300, effect=-3.5, seed=7):
    """真 DID = effect；组别/时期都是文字。"""
    rng = np.random.default_rng(seed)
    rows = []
    for i in range(n * 2):
        grp = "干预" if i < n else "对照"
        base = rng.normal(148, 10)
        for period in ("前", "后"):
            adj = (2.0 if period == "后" else 0.0)
            if grp == "干预" and period == "后":
                adj += effect
            rows.append({"id": f"P{i}", "组别": grp, "时期": period,
                         "y": base + adj + rng.normal(0, 5)})
    return pd.DataFrame(rows)


def test_did_with_text_groups_recovers_effect():
    df = _did_df()
    out = did(df, "y", "组别", "时期")
    assert abs(out["did"] - (-3.5)) < 1.0
    # 必须告诉读者 0 代表哪一组，否则符号无从解释
    assert out["coding"] == {"组别": "对照", "时期": "前"}
    assert out["n"] == len(df)


def test_did_does_not_silently_return_nan():
    df = _did_df()
    out = did(df, "y", "组别", "时期")
    assert np.isfinite(out["did"]) and np.isfinite(out["se"])


def test_mediation_with_text_covariates_runs():
    rng = np.random.default_rng(11)
    n = 300
    x = rng.normal(size=n)
    med = 0.6 * x + rng.normal(0, 0.8, n)
    y = 0.4 * x - 1.2 * med + rng.normal(0, 0.8, n)
    df = pd.DataFrame({
        "x": x, "m": med, "y": y,
        "性别": rng.choice(["男", "女"], n),
        "糖尿病": rng.choice(["有", "无"], n),
    })
    out = mediation(df, "x", "m", "y", covariates=["性别", "糖尿病"], n_boot=50)
    assert out["n"] > 200                      # 不再因为文字协变量被清空
    assert abs(out["a"] - 0.6) < 0.15
    assert abs(out["b"] - (-1.2)) < 0.2
    assert out["coding"]["性别"] in ("男", "女")


def test_iptw_with_text_treatment_runs():
    rng = np.random.default_rng(13)
    n = 400
    sex = rng.choice(["男", "女"], n)
    age = rng.normal(60, 9, n)
    lp = -0.5 + 0.5 * (sex == "男") + 0.02 * (age - 60)
    t = rng.binomial(1, 1 / (1 + np.exp(-lp)))
    y = 2.0 * t + 0.3 * (age - 60) + rng.normal(0, 3, n)
    df = pd.DataFrame({"组别": np.where(t == 1, "干预", "对照"), "y": y,
                       "性别": sex, "年龄": age})
    out = iptw(df, "组别", "y", ["性别", "年龄"])
    assert out["n"] == n
    assert abs(out["effect"] - 2.0) < 1.0
    # 加权后分类协变量的 SMD 也要降下来（之前漏乘权重，加权前后一样）
    assert out["max_smd_after"] < out["max_smd_before"]
    assert np.isfinite(out["se"])
