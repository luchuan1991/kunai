"""两本方法学专著迁移功能的数值测试（已知真值/已知结构）。

原则：不测"能跑通"，只测"算得对"——模拟数据的真值必须被估计量恢复。
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import kunai_std as ks  # noqa: E402

RNG = np.random.default_rng(20261122)


def _data(n=300):
    x1 = RNG.normal(size=n)
    x2 = RNG.normal(size=n)
    age = RNG.normal(60, 10, n)
    lp = -4 + 0.8 * x1 - 0.5 * x2 + 0.03 * age
    y = (RNG.random(n) < 1 / (1 + np.exp(-lp))).astype(int)
    po = 1 / (1 + np.exp(-(-1 + 0.3 * x2)))
    pn = 1 / (1 + np.exp(-lp))
    return pd.DataFrame({"x1": x1, "x2": x2, "age": age, "y": y,
                         "p_old": po, "p_new": pn})


def test_nri_idi_detects_better_model():
    df = _data(800)
    out = ks.stats.nri_binary(df["y"], df["p_old"], df["p_new"], n_boot=300)
    assert out["nri"] > 0.2
    assert out["idi"] > 0.05
    assert out["nri_p"] < 0.05


def test_calibration_flags_overconfidence():
    n = 1200
    x = RNG.normal(size=n)
    p = 1 / (1 + np.exp(-(-0.5 + x)))
    y = (RNG.random(n) < p).astype(int)
    good = ks.stats.calibration_binary(y, p)
    bad = ks.stats.calibration_binary(y, np.clip(p ** 1.8, 1e-4, 1 - 1e-4))
    assert abs(good.metrics["calibration_slope"] - 1) < 0.2
    assert bad.metrics["calibration_slope"] < 0.85
    hp = bad.metrics["hosmer_lemeshow_p"]
    assert hp == "<0.001" or float(hp) < 0.05


def test_competing_cif_matches_theory():
    n = 4000
    x = RNG.normal(size=n)
    lam1 = 0.10 * np.exp(0.8 * x)
    lam2 = np.full(n, 0.08)
    lamc = np.full(n, 0.05)
    t1 = RNG.exponential(1 / lam1)
    t2 = RNG.exponential(1 / lam2)
    tc = RNG.exponential(1 / lamc)
    tt = np.minimum(np.minimum(t1, t2), tc)
    status = np.where(tt == t1, 1, np.where(tt == t2, 2, 0))
    cif = ks.stats.cif_estimate(tt, status, cause=1)
    at10 = float(cif.loc[cif["time"] <= 10, "cif"].iloc[-1])
    theory = 0.10 / 0.18 * (1 - np.exp(-0.18 * 10))
    assert abs(at10 - theory) < 0.04
    fit = ks.stats.finegray_fit(x.reshape(-1, 1), tt, status, cause=1)
    assert fit["beta"][0] > 0.3          # 协变量升高目标事件风险


def test_survival_prediction_metrics():
    n = 1000
    x = RNG.normal(size=n)
    risk = 0.8 * x
    t = -np.log(RNG.random(n)) / (0.08 * np.exp(risk))
    c = RNG.exponential(25, size=n)
    tt = np.minimum(t, c)
    ev = (t <= c).astype(int)
    ci = ks.stats.c_index(tt, ev, risk)
    assert 0.65 < ci["c_index"] < 0.80
    auc = ks.stats.time_auc(tt, ev, risk, [12])
    assert float(auc["auc"].iloc[0]) > 0.7
    res = ks.stats.survival_prediction(tt, ev, risk, horizon=12, n_boot=50)
    assert res.metrics["c_index"] > 0.6
    assert res.metrics["calibration_error"] < 0.15


def test_penalized_lasso_selects_signal():
    n = 600
    X = RNG.normal(size=(n, 8))
    b = np.array([1.5, -1.0, 0, 0, 0, 0, 0, 0])
    y = X @ b + 0.4 * RNG.normal(size=n)
    df = pd.DataFrame(X, columns=[f"x{i}" for i in range(8)])
    df["y"] = y
    res = ks.stats.penalized_regression(df, "y", [f"x{i}" for i in range(8)],
                                        family="gaussian", cv=4, n_lambda=20)
    assert "x0" in res.metrics["selected"] and "x1" in res.metrics["selected"]
    assert res.metrics["n_selected_lambda_min"] <= 4
    coef = res.tables["coef"].set_index("变量")
    assert abs(coef.loc["x0", "系数(lambda.min)"] - 1.5) < 0.25


def test_multinom_accuracy_and_coef():
    n = 900
    x1, x2 = RNG.normal(size=n), RNG.normal(size=n)
    eta = np.column_stack([1.4 * x1, -1.2 * x1 + 1.3 * x2])
    E = np.hstack([np.zeros((n, 1)), eta])
    P = np.exp(E - E.max(axis=1, keepdims=True))
    P /= P.sum(axis=1, keepdims=True)
    y = np.array([RNG.choice(3, p=p) for p in P])
    df = pd.DataFrame({"x1": x1, "x2": x2, "grade": y})
    res = ks.stats.multinom(df, "grade", ["x1", "x2"])
    assert res.metrics["accuracy"] > 0.6
    assert res.metrics["macro_auc"] > 0.75


def test_variable_selection_keeps_signal():
    rng = np.random.default_rng(7)
    n = 800
    X = rng.normal(size=(n, 6))
    b = np.array([1.1, -0.9, 0, 0.7, 0, 0])
    y = (rng.random(n) < 1 / (1 + np.exp(-(X @ b)))).astype(int)
    df = pd.DataFrame(X, columns=[f"v{i}" for i in range(6)])
    df["y"] = y
    res = ks.stats.variable_selection(df, "y", [f"v{i}" for i in range(6)])
    sel = set(res.metrics["selected_stepwise"])
    assert {"v0", "v1", "v3"} <= sel
    assert len(sel) <= 5          # 允许偶发假阳性，但不能把全部变量都留下


def test_poisson_recovers_irr():
    n = 1200
    x = RNG.normal(size=n)
    expo = RNG.uniform(0.5, 3, n)
    mu = np.exp(0.4 + 0.7 * x) * expo
    df = pd.DataFrame({"x": x, "expo": expo, "y": RNG.poisson(mu)})
    res = ks.stats.poisson_regression(df, "y", ["x"], offset="expo")
    irr = float(res.tables["coef"].set_index("变量").loc["x", "IRR"])
    assert abs(irr - 2.0) < 0.2
    assert res.metrics["dispersion"] < 1.5


def test_cluster_recovers_three_groups():
    centers = np.array([[0, 0], [4, 4], [-4, 4]])
    X = np.vstack([RNG.normal(c, 0.7, size=(80, 2)) for c in centers])
    true = np.repeat([0, 1, 2], 80)
    df = pd.DataFrame(X, columns=["a", "b"])
    for method in ("kmeans", "hclust", "pam"):
        res = ks.stats.cluster_analysis(df, ["a", "b"], method=method, k=3)
        lab = res.tables["assignments"]["聚类"].str.replace("群", "").astype(int) - 1
        assert ks.stats.ari(lab, true) > 0.9
        assert res.metrics["silhouette"] > 0.6


def test_discriminant_accuracy():
    X = np.vstack([RNG.normal([0, 0], 1, (100, 2)), RNG.normal([3, 3], 1, (100, 2))])
    df = pd.DataFrame(X, columns=["x1", "x2"])
    df["g"] = np.repeat(["A", "B"], 100)
    for method in ("lda", "qda", "nb"):
        res = ks.stats.discriminant_analysis(df, "g", ["x1", "x2"], method=method)
        assert res.metrics["cv_accuracy"] > 0.9


def test_pca_and_fa_structure():
    rng = np.random.default_rng(11)
    n = 400
    f1, f2 = rng.normal(size=n), rng.normal(size=n)
    X = np.column_stack([f1 + 0.4 * rng.normal(size=n) for _ in range(3)]
                        + [f2 + 0.4 * rng.normal(size=n) for _ in range(3)])
    df = pd.DataFrame(X, columns=[f"v{i}" for i in range(6)])
    pca = ks.stats.pca_analysis(df, list(df.columns))
    assert pca.metrics["variance_explained"] > 0.8
    fa = ks.stats.factor_analysis(df, list(df.columns), n_factors=2)
    load = fa.tables["loadings"].set_index("变量")[["因子1", "因子2"]].to_numpy()
    assert np.abs(load[0]).max() > 0.7 and np.abs(load[3]).max() > 0.7
    # 前三个变量与后三个变量应落在不同因子上
    assert int(np.argmax(np.abs(load[0]))) != int(np.argmax(np.abs(load[3])))


def test_diagnostic_delong_and_cutoff():
    n = 1000
    y = (RNG.random(n) < 0.35).astype(int)
    x = RNG.normal(np.where(y == 1, 1.2, 0), 1)
    res = ks.stats.diagnostic_test(pd.DataFrame({"y": y, "x": x}), "y", "x")
    assert 0.75 < res.metrics["auc"] < 0.88
    assert res.metrics["sensitivity"] > 0.65
    assert res.metrics["specificity"] > 0.55
    ci = ks.stats.roc_delong(y, x)
    assert ci["ci_low"] < ci["auc"] < ci["ci_high"]


def test_mice_recovers_regression_coefficients():
    n = 350
    x1 = RNG.normal(size=n)
    x2 = 0.6 * x1 + RNG.normal(size=n)
    y = 1.2 * x1 - 0.8 * x2 + RNG.normal(size=n)
    df = pd.DataFrame({"x1": x1, "x2": x2, "y": y})
    mask = RNG.random((n, 3)) < 0.12
    out = ks.stats.impute_mice(df.mask(mask), ["x1", "x2", "y"], m=3, max_iter=5, seed=1)
    pooled = ks.stats.pool_estimates(out["datasets"], "y", ["x1", "x2"])
    b = pooled.set_index("变量")
    assert abs(b.loc["x1", "合并β"] - 1.2) < 0.25
    assert abs(b.loc["x2", "合并β"] + 0.8) < 0.25


def test_outlier_detection_and_winsorize():
    x = RNG.normal(size=200)
    x[0] = 999
    df = pd.DataFrame({"x": x})
    res = ks.stats.detect_outliers(df, ["x"])
    assert res.metrics["n_outlier_values"] >= 1
    assert 999 in res.tables["outliers"]["取值"].tolist()


def test_dataops_roundtrip_and_profile():
    df = pd.DataFrame({"id": [1, 2], "t0": [1.0, 2.0], "t1": [3.0, 4.0]})
    long = ks.stats.reshape_long(df, ["id"], ["t0", "t1"])
    assert len(long) == 4
    wide = ks.stats.reshape_wide(long, ["id"], "变量", "值")
    assert list(wide.columns) == ["id", "t0", "t1"]
    prof = ks.stats.data_profile(df)
    assert "缺失率" in prof.columns


def test_viz_creates_figure():
    df = _data(120)
    res = ks.stats.viz(df, "box", y="age", by="y")
    assert res.figures and Path(res.figures[0]).exists()


def test_life_table_and_nelson_aalen():
    n = 300
    t = RNG.exponential(10, n)
    e = (RNG.random(n) < 0.7).astype(int)
    lt = ks.stats.life_table(t, e)
    assert lt["累积生存率"].is_monotonic_decreasing
    na = ks.stats.nelson_aalen(t, e)
    assert na["cumhaz"].is_monotonic_increasing


def test_nomogram_ex_scorecard_consistency():
    df = _data(500)
    res = ks.stats.nomogram_ex(df, "y", ["x1", "x2", "age"])
    card = res.tables["scorecard"]
    total = card.groupby("变量")["得分"].max().sum()
    assert abs(total - res.metrics["total_points_max"]) < 1.0
    mapping = res.tables["points_to_risk"]
    assert mapping["预测风险"].is_monotonic_increasing


def test_registry_exposes_book_capabilities():
    names = {c.name for c in ks.CAPABILITIES if c.line == "stats"}
    need = {"calibration", "nri", "competing", "surveval", "nomogram_ex", "penalized",
            "vselect", "poisson", "cluster", "discriminant", "pca", "diagnostic",
            "agreement", "missing", "outlier", "dataops", "viz", "lifetable"}
    assert need <= names
