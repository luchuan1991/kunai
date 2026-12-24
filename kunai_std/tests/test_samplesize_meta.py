"""样本量入口与 Meta 族的可用性测试。

三件事各有来历：
1. ``sample_size`` 原来只有 ``**kwargs``，网页端拿不到签名 → 参数框不显示，入口点不通；
2. 研究列不叫 ``study`` 时网状 Meta 直接 KeyError（内部按字面量分组）；
3. Meta 分析的 model 下拉曾错用机器学习模型清单（rf/xgb/lgbm），选完必报错。
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from kunai_std.stats.meta import meta_analysis  # noqa: E402
from kunai_std.stats.nma import network_meta  # noqa: E402
from kunai_std.stats.samplesize import sample_size  # noqa: E402


def test_two_proportions_from_explicit_params():
    res = sample_size("proportions", p1=0.30, p2=0.15, power=0.8)
    m = res.metrics["主要结果"]
    assert m["每组样本量"] == 121
    assert m["合计"] == 242


def test_survival_needs_events():
    res = sample_size("survival", hr=0.7, power=0.8)
    assert res.metrics["主要结果"]["所需事件数"] == 247


def test_params_json_escape_hatch():
    """冷门设计（相关分析）用 params 传 r，不必为每个 kind 加参数。"""
    res = sample_size("correlation", params='{"r": 0.3}')
    assert res.metrics["主要结果"]["样本量"] == 85


def test_missing_param_message_is_actionable():
    with pytest.raises(ValueError, match="还缺参数.*hr"):
        sample_size("survival")


def test_unrelated_param_is_rejected():
    """survival 传 p1 属于填错框，要明确报错而不是静默忽略。"""
    with pytest.raises(ValueError, match="不支持参数"):
        sample_size("survival", p1=0.3, hr=0.7)


def test_power_default_is_kept_when_not_given():
    """不填 power 时要用底层默认 0.8，而不是传 None 把公式算炸。"""
    res = sample_size("proportions", p1=0.3, p2=0.15)
    assert res.metrics["主要结果"]["power"] == 0.8


def test_means_integer_target_by_independent_t_power():
    from statsmodels.stats.power import TTestIndPower

    metrics = sample_size("means", delta=5, sd=12).metrics["主要结果"]
    n = metrics["每组样本量"]
    test = TTestIndPower()
    assert n == 92
    assert test.power(5/12, n-1, .05) < .8 <= test.power(5/12, n, .05)
    assert metrics["实际把握度"] == pytest.approx(test.power(5/12, n, .05))


def test_noninferiority_uses_signed_success_difference():
    from scipy.stats import norm

    metrics = sample_size("noninferiority", p1=.85, p2=.88, margin=.07).metrics["主要结果"]
    n = metrics["试验组样本量"]
    variance = .85 * .15 + .88 * .12
    assert metrics["距非劣效边界"] == pytest.approx(.04)
    assert norm.cdf(.04 * np.sqrt((n-1)/variance) - norm.isf(.025)) < .8
    assert norm.cdf(.04 * np.sqrt(n/variance) - norm.isf(.025)) >= .8
    assert n > sample_size("noninferiority", p1=.88, p2=.85, margin=.07).metrics["主要结果"]["试验组样本量"]


@pytest.mark.parametrize("margin", [.03, .02, 0, -.03])
def test_invalid_noninferiority_alternative(margin):
    with pytest.raises(ValueError):
        sample_size("noninferiority", p1=.85, p2=.88, margin=margin)


def test_cox_total_is_sum_of_arms():
    result = sample_size("cox_total", hr=.7, event_rate=.35, ratio=1.3).metrics["主要结果"]
    assert sum(result["各组样本量"]) == result["总样本量"]
    assert result["预计事件数"] >= result["所需事件数"]


def test_epv_accounts_for_expected_events_in_training_set():
    result = sample_size("epv", event_rate=.2, params={"n_candidates": 10}).metrics["主要结果"]
    assert result["所需事件数"] == 100
    assert result["训练集所需例数"] == 500 and result["总样本量"] == 715


# ---------------------------------------------------------------- Meta 族
def _meta_df(seed=5, k=6):
    rng = np.random.default_rng(seed)
    rows = []
    for i in range(k):
        se = float(rng.uniform(0.1, 0.3))
        lor = np.log(1.5) + rng.normal(0, 0.1)
        rows.append({"文献": f"S{i+1}", "OR值": round(float(np.exp(lor)), 3),
                     "下限": round(float(np.exp(lor - 1.96 * se)), 3),
                     "上限": round(float(np.exp(lor + 1.96 * se)), 3),
                     "地区": ["亚洲", "欧洲"][i % 2]})
    return pd.DataFrame(rows)


def test_meta_analysis_with_custom_column_names():
    """列名是「文献/OR值/下限/上限」也能跑（用户不会正好用 study/effect/ci_low）。"""
    res = meta_analysis(_meta_df(), study="文献", effect="OR值",
                        ci_low="下限", ci_high="上限", measure="OR", model="random")
    pooled = res.metrics["pooled"]
    assert 1.2 < pooled < 1.9
    assert res.metrics["k"] == 6


def _hetero_df(seed=9, k=8):
    """SE 小但研究间真实差异大 → tau²>0，随机与固定效应才会分道扬镳。"""
    rng = np.random.default_rng(seed)
    rows = []
    for i in range(k):
        se = 0.06
        lor = np.log(1.5) + rng.normal(0, 0.45)
        rows.append({"文献": f"H{i+1}", "OR值": round(float(np.exp(lor)), 3),
                     "下限": round(float(np.exp(lor - 1.96 * se)), 3),
                     "上限": round(float(np.exp(lor + 1.96 * se)), 3)})
    return pd.DataFrame(rows)


def test_meta_model_fixed_vs_random_differ():
    """同质数据下两种模型本就该一样；异质数据下随机效应 CI 必须更宽。"""
    df = _hetero_df()
    r = meta_analysis(df, study="文献", effect="OR值", ci_low="下限", ci_high="上限",
                      measure="OR", model="random")
    f = meta_analysis(df, study="文献", effect="OR值", ci_low="下限", ci_high="上限",
                      measure="OR", model="fixed")
    assert r.metrics["tau2"] > 0
    assert (r.metrics["ci_high"] - r.metrics["ci_low"]) > (f.metrics["ci_high"] - f.metrics["ci_low"])


def _nma_df():
    treats = ["A药", "B药", "C药", "D药"]
    rows = []
    k = 0
    for i in range(len(treats)):
        for j in range(i + 1, len(treats)):
            k += 1
            rows.append({"试验": f"N{k}", "方案甲": treats[i], "方案乙": treats[j],
                         "比值比": 1.05 ** (j - i), "下限": 0.8, "上限": 1.6})
    return pd.DataFrame(rows)


def test_network_meta_with_custom_study_column():
    """下游按字面量 "study" 分组，列名不叫 study 时必须先在 _prepare 里归一化。"""
    res = network_meta(_nma_df(), study="试验", treat1="方案甲", treat2="方案乙",
                       effect="比值比", ci_low="下限", ci_high="上限",
                       measure="OR", model="random")
    assert res.metrics["n_treatments"] == 4
    assert res.metrics["n_studies"] == 6
