"""线性 SHAP 的数值正确性：可加性 + 与 shap 包逐例一致。

线性模型有精确解 φ_ij = β_j (x_ij − x̄_j)，不需要采样近似。这里守两条底线：

1. **可加性**：``base + Σφ = 线性预测子``（logistic 的 logit、Cox 的 log HR）。
   曾经 base 漏加截距，整张表的"合计"列偏移一个常量（1.883），
   按 logit 反推概率系统性偏高——表看着正常，数字全错。
2. **与 shap 包一致**：``shap.LinearExplainer`` 用同一背景集时，逐例差值应为 0。
   这是唯一能证明"闭式解没写错"的外部证据。
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from kunai_std.stats.explain_model import shap_linear  # noqa: E402
from kunai_std.stats.linear import design_matrix  # noqa: E402
from kunai_std.stats.logistic import logit_fit  # noqa: E402


@pytest.fixture()
def fitted():
    rng = np.random.default_rng(17)
    n = 260
    age = rng.normal(60, 10, n)
    egfr = np.clip(rng.normal(55, 18, n), 5, 120)
    sex = rng.choice(["男", "女"], n)
    lp = -1.6 + 0.04 * (age - 60) - 0.02 * (egfr - 55) + 0.6 * (sex == "男")
    df = pd.DataFrame({"y": rng.binomial(1, 1 / (1 + np.exp(-lp))),
                       "年龄": age.round(1), "eGFR": egfr.round(1), "性别": sex})
    X, names, refs = design_matrix(df, ["年龄", "eGFR", "性别"], ["性别"])
    fit = logit_fit(X, df["y"].to_numpy(float))
    return df, X, names, refs, np.asarray(fit["beta"], float)


def test_additivity_holds_with_intercept(fitted):
    _, X, names, refs, beta = fitted
    sh = shap_linear(beta[1:], X[:, 1:], names[1:], refs, intercept=float(beta[0]))
    phi = sh["per_dummy"][names[1:]].to_numpy()
    lp = X @ beta
    assert np.abs(sh["base_value"] + phi.sum(axis=1) - lp).max() < 1e-10


def test_base_without_intercept_is_biased(fitted):
    """反例：漏传截距时可加性必然差一个截距，用来防止将来又忘。"""
    _, X, names, refs, beta = fitted
    sh = shap_linear(beta[1:], X[:, 1:], names[1:], refs)      # 不传 intercept
    phi = sh["per_dummy"][names[1:]].to_numpy()
    gap = np.abs(sh["base_value"] + phi.sum(axis=1) - X @ beta).max()
    assert abs(gap - abs(beta[0])) < 1e-8, f"偏差应恰等于截距 {abs(beta[0]):.3f}，实测 {gap:.3f}"


def test_grouping_preserves_total(fitted):
    """把"性别=男"归并成"性别"后，总和不能变（归并是划分，不是丢弃）。"""
    _, X, names, refs, beta = fitted
    sh = shap_linear(beta[1:], X[:, 1:], names[1:], refs, intercept=float(beta[0]))
    assert "性别" in sh["values"].columns
    per = sh["per_dummy"][names[1:]].to_numpy().sum(axis=1)
    grouped = sh["values"].to_numpy().sum(axis=1)
    assert np.abs(per - grouped).max() < 1e-10


def test_matches_shap_package_exactly(fitted):
    """与 shap.LinearExplainer 逐例比对；背景集必须给全量（默认只抽样 100 例）。"""
    shap = pytest.importorskip("shap")
    from sklearn.linear_model import LogisticRegression

    _, X, names, refs, beta = fitted
    ours = shap_linear(beta[1:], X[:, 1:], names[1:], refs, intercept=float(beta[0]))
    per = ours["per_dummy"][names[1:]].to_numpy()

    m = LogisticRegression(C=np.inf, max_iter=2000).fit(X[:, 1:], (X @ beta > 0).astype(int))
    # 用闭式解系数构造的"模型"比对没有意义，直接用拟合好的 sklearn 模型重算一遍
    beta2 = np.concatenate([[m.intercept_[0]], m.coef_[0]])
    ours2 = shap_linear(beta2[1:], X[:, 1:], names[1:], refs, intercept=float(beta2[0]))
    per2 = ours2["per_dummy"][names[1:]].to_numpy()

    masker = shap.maskers.Independent(X[:, 1:], max_samples=len(X))
    expl = shap.LinearExplainer(m, masker)
    sv = np.asarray(expl.shap_values(X[:, 1:]))
    assert np.abs(sv - per2).max() < 1e-9
    assert abs(float(np.ravel(expl.expected_value)[0]) - ours2["base_value"]) < 1e-9
