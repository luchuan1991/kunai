"""预测模型全流程与双/三集验证的两个"只有真数据才踩得到"的问题。

1. **筛选掉分类变量就崩**：全流程里 `categorical` 是候选清单，筛选后 `xs` 只剩部分变量。
   `nomogram` 会把 `categorical` 中不在 `xs` 的变量按意图合并回去（照顾"性别只填在分类栏"
   的用法），于是要求数据里有这一列 —— 而 `fit_logistic_prediction` 的 data 只含最终
   `xs`，必然 KeyError。真实症状：
   ``列线图缺少必需列：['性别']；可用列：['死亡','eGFR','白蛋白','CRP']``
2. **外部测试集路径从未验证过**：三集拆分后 `test` 是第三份数据，口径（校准斜率、
   截距）与内部验证差异很大，必须能跑通并区分开。
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from kunai_std.core.config import RunContext  # noqa: E402
from kunai_std.stats.predflow import check_auc_order, prediction_flow, validate_prediction  # noqa: E402


def _cohort(n: int, intercept: float, seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    x1 = rng.normal(60, 10, n)                       # 强预测因子
    x2 = np.clip(rng.normal(40, 8, n), 5, 80)        # 有用但较弱
    sex = rng.choice(["男", "女"], n)                 # 与结局无关 → 会被筛选剔除
    lp = intercept + 0.06 * (x1 - 60) - 0.05 * (x2 - 40) + 0.45 * (sex == "男") * 0.0
    y = rng.binomial(1, 1 / (1 + np.exp(-lp)))
    return pd.DataFrame({"y": y, "x1": x1.round(1), "x2": x2.round(1), "性别": sex})


@pytest.fixture()
def run(tmp_path):
    return RunContext(run_id="t-pflow", dir=tmp_path, name="t-pflow")


def test_flow_survives_dropped_categorical(run):
    """性别被筛选剔除时，列线图那一步不能崩，且要明确告知它没进模型。"""
    df = _cohort(600, -1.2, 2026)
    res = prediction_flow(
        df, y="y", xs=["x1", "x2", "性别"], ratio=0.7, seed=42,
        stepwise="none", p_enter=0.05, categorical=["性别"], n_bins=8, run=run,
    )
    terms = res.metrics["final_terms"]
    assert "x1" in terms and "x2" in terms
    assert "性别" not in terms, "性别与结局无关，应当被单因素筛选剔除"
    # 剔除后必须留一句说明，否则用户会以为列线图漏画了一个变量
    assert any("未进入最终模型" in t for t in res.text), res.text[-3:]
    assert res.metrics["auc_train"] > 0.6


def test_flow_keeps_categorical_when_selected(run):
    """性别真有预测作用时必须保留，且列线图能画出来（不能一律丢弃）。"""
    rng = np.random.default_rng(7)
    n = 500
    x1 = rng.normal(60, 10, n)
    sex = rng.choice(["男", "女"], n)
    lp = -1.0 + 0.05 * (x1 - 60) + 1.2 * (sex == "男")
    df = pd.DataFrame({"y": rng.binomial(1, 1 / (1 + np.exp(-lp))),
                       "x1": x1.round(1), "性别": sex})
    res = prediction_flow(df, y="y", xs=["x1", "性别"], ratio=0.7, seed=42,
                          stepwise="none", categorical=["性别"], n_bins=8, run=run)
    assert "性别" in res.metrics["final_terms"]


def test_validate_prediction_three_way_reports_external(run, tmp_path):
    """训练/验证/外部三集：三集都要报，且训练集校准斜率必须是 1（表观口径）。"""
    tr = _cohort(500, -1.2, 1)
    va = _cohort(220, -1.2, 2)
    te = _cohort(180, -0.2, 3)          # 外部集基线风险更高
    res = validate_prediction(tr, va, y="y", xs=["x1", "x2", "性别"],
                              test=te, categorical=["性别"], n_bins=8, shap=False, run=run)
    m = res.metrics
    assert m["three_way"] is True
    assert m["n_train"] == 500 and m["n_valid"] == 220 and m["n_test"] == 180
    perf = res.tables["performance"].set_index("数据集")
    assert set(perf.index) == {"训练集", "验证集", "测试集"}
    assert "auc_compare" not in res.tables
    # 表观校准斜率按定义就是 1；若不是 1 说明斜率算错了（不是模型问题）
    assert abs(float(perf.loc["训练集", "校准斜率"]) - 1.0) < 0.05
    # 外部集基线风险更高 → 校准截距应为正（模型低估风险），不该接近 0
    assert float(perf.loc["测试集", "校准截距"]) > 0.15


def test_auc_performance_order_is_not_a_validity_check():
    result = check_auc_order(auc_train=0.72, auc_test=0.84, auc_valid=0.79)
    assert result["ok"] is True
    assert result["issues"] == []


def test_validate_prediction_without_test_is_two_way(run):
    tr = _cohort(400, -1.2, 11)
    va = _cohort(160, -1.2, 12)
    res = validate_prediction(tr, va, y="y", xs=["x1", "x2"], n_bins=6, shap=False, run=run)
    assert res.metrics["three_way"] is False
    assert "n_test" not in res.metrics or res.metrics.get("n_test") in (0, None)


def test_shap_direction_matches_coefficient_sign():
    """SHAP 的"方向"必须与系数同号。

    原来用「平均 SHAP 的符号」判断，但线性模型的 SHAP = β·(x−mean(x))，
    按定义均值≈0，符号只是数值噪声：实测出现过「年龄 β=+0.046 却标成降低风险」。
    正确判据是 SHAP 与特征值的协方差。
    """
    from kunai_std.stats.explain_model import shap_linear, shap_table
    from kunai_std.stats.linear import design_matrix
    from kunai_std.stats.logistic import logit_fit

    rng = np.random.default_rng(21)
    n = 600
    age = rng.normal(60, 10, n)
    alb = np.clip(rng.normal(40, 5, n), 20, 55)
    sex = rng.choice(["男", "女"], n)
    lp = -1.0 + 0.05 * (age - 60) - 0.08 * (alb - 40) + 0.9 * (sex == "男")
    df = pd.DataFrame({"y": rng.binomial(1, 1 / (1 + np.exp(-lp))),
                       "年龄": age.round(1), "白蛋白": alb.round(1), "性别": sex})

    d = df.dropna()
    X, names, refs = design_matrix(d, ["年龄", "白蛋白", "性别"], ["性别"])
    fit = logit_fit(X, d["y"].to_numpy(float))
    beta = dict(zip(names[1:], np.asarray(fit["beta"], float)[1:]))
    sh = shap_linear(np.asarray(fit["beta"], float)[1:], X[:, 1:], names[1:], refs)
    imp = shap_table(sh)[0].set_index("变量")

    # 每个变量的方向都要与它（或它的哑变量）的系数同号
    for var, b in beta.items():
        base = var.split("=")[0]
        if base not in imp.index:
            continue
        want = "推高风险" if b > 0 else "降低风险"
        assert imp.loc[base, "方向"] == want, f"{var} 系数 {b:+.3f}，方向却是 {imp.loc[base, '方向']}"
