"""机器学习补充件：不平衡、曲线、调参、文本、SHAP、AUC 对比、ITH。"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from kunai_std.ml.curves import cv_roc, learning_curve, pr_curve, roc_curve
from kunai_std.ml.evaluate import metrics_table, metric_summary, threshold_table
from kunai_std.ml.explain import shap_summary, shap_values
from kunai_std.ml.imbalance import balance_report, class_weights, smote
from kunai_std.ml.models import make_model
from kunai_std.ml.text import add_text_features, text_stats, tfidf_features, tokenize_zh
from kunai_std.ml.tune import grid_search, param_grid, random_search
from kunai_std.radiomics.datasets import Volume
from kunai_std.radiomics.roi import ith_score
from kunai_std.stats.diagnostic import auc_compare_table


def _data(n=200, seed=3):
    rng = np.random.default_rng(seed)
    df = pd.DataFrame({"age": rng.normal(60, 10, n), "crp": np.abs(rng.normal(9, 4, n))})
    z = -7 + 0.07 * df.age + 0.25 * df.crp + rng.normal(0, 0.9, n)
    df["y"] = (1 / (1 + np.exp(-z)) > 0.5).astype(int)
    return df


def test_smote_balances_minority():
    rng = np.random.default_rng(1)
    df = pd.DataFrame({"x": rng.normal(0, 1, 120), "g": rng.choice(["a", "b"], 120)})
    df["y"] = np.r_[np.ones(30), np.zeros(90)].astype(int)
    out = smote(df, "y", k=3, ratio=1.0, seed=2)
    assert abs(out.y.mean() - 0.5) < 0.02
    assert int(out._synthetic.sum()) > 0
    assert set(out.g.unique()) <= {"a", "b"}       # 类别列不产生新水平
    assert smote(df, "y", ratio=0.5)["y"].mean() < 0.45


def test_class_weights_and_report():
    w = class_weights(pd.Series([0] * 80 + [1] * 20))
    assert w[1] > w[0] and np.isclose(w[1] / w[0], 4.0)
    res = balance_report(pd.Series([0] * 80 + [1] * 20))
    assert res.metrics["imbalance_ratio"] == 4.0


def test_roc_pr_and_metric_tables():
    df = _data()
    clf = make_model("logit_np").fit(df[["age", "crp"]], df.y.to_numpy())
    p = clf.predict_proba(df[["age", "crp"]])[:, 1]

    table, auc = roc_curve(df.y, p)
    assert 0.6 < auc <= 1.0 and len(table) > 10
    assert table["youden"].max() > 0.3

    pr_tab, ap = pr_curve(df.y, p)
    assert 0 < ap <= 1.0, "平均精度必须落在 (0,1]，负值说明积分方向错了"

    summary = metric_summary(df.y, p, n_boot=50)
    assert {"AUC", "敏感度", "特异度", "Brier"} <= set(summary)

    wide = metrics_table(df.y, {"a": p, "b": p * 0.9})
    assert list(wide["模型"]) == ["a", "b"]
    thr = threshold_table(df.y, p)
    assert thr["约登"].is_monotonic_decreasing


def test_learning_curve_and_cv_roc():
    df = _data(160, 4)
    res = learning_curve(df, "y", ["age", "crp"], sizes=(0.5, 1.0), cv=3, plot=False)
    tbl = res.tables["learning_curve"]
    assert len(tbl) == 2 and tbl["样本量"].is_monotonic_increasing
    assert "final_gap" in res.metrics

    clf = make_model("logit_np").fit(df[["age", "crp"]], df.y.to_numpy())
    p = clf.predict_proba(df[["age", "crp"]])[:, 1]
    out = cv_roc(df.y, {"m1": p, "m2": p ** 2}, run=None)
    assert len(out.tables["auc"]) == 2


def test_grid_search_and_random_search():
    df = _data(150)
    res = grid_search(df, "y", ["age", "crp"], {"max_iter": [30, 100]}, cv=3, plot=False)
    table = res.tables["search"]
    assert table["CV_auc"].notna().all()
    assert res.metrics["best_params"]["max_iter"] in (30, 100)

    assert len(param_grid(a=[1, 2], b=["x"])) == 2
    rr = random_search(df, "y", ["age", "crp"], {"max_iter": [20, 50, 80]}, n_iter=2,
                       cv=3, plot=False)
    assert rr.tables["search"].shape[0] == 2

    with pytest.raises(RuntimeError):
        grid_search(df, "y", ["age", "crp"], {"不存在的参数": [1]}, cv=3, plot=False)


def test_auc_compare_table_has_q():
    df = _data(180)
    clf = make_model("logit_np").fit(df[["age", "crp"]], df.y.to_numpy())
    p = clf.predict_proba(df[["age", "crp"]])[:, 1]
    table = auc_compare_table(df.y, {"A": p, "B": p * 0.95, "C": p ** 2})
    assert len(table) == 3
    assert set(table.columns) >= {"ΔAUC", "P", "q", "显著"}
    assert (table["q"] >= table["P"] - 1e-9).all()


def test_text_features():
    toks = tokenize_zh("肌酐升高，否认发热及尿频")
    assert "肌酐" in toks and "患者" not in toks
    f, vocab = tfidf_features(pd.Series(["肌酐升高伴尿频", "低分化腺癌", "肌酐正常"]),
                              min_df=1, max_features=6)
    assert f.shape == (3, len(vocab)) and len(vocab) <= 6
    assert np.allclose(np.linalg.norm(f.to_numpy(), axis=1), 1.0)

    stats = text_stats(pd.Series(["肌酐升高", "低分化腺癌"]))
    assert "平均字数" in set(stats["指标"])
    wide = add_text_features(pd.DataFrame({"id": [1], "note": ["肌酐升高"]}), "note")
    assert any(c.startswith("note_len") for c in wide.columns)


def test_shap_reconstructs_linear_probability():
    df = _data(120)
    clf = make_model("logit_np").fit(df[["age", "crp"]], df.y.to_numpy())
    p = clf.predict_proba(df[["age", "crp"]])[:, 1]
    s = shap_values(clf, df[["age", "crp"]])
    assert s["method"] == "exact-linear"
    recon = 1 / (1 + np.exp(-(s["base_value"] + s["values"].sum(axis=1))))
    assert np.allclose(recon, p, atol=1e-9), "base value 必须取 E[z]，否则概率重构不上"

    out = shap_summary(s, plot=False)
    assert len(out.tables["importance"]) == 2


def test_ith_score_in_range():
    rng = np.random.default_rng(2)
    xx, yy, zz = np.meshgrid(np.arange(20), np.arange(20), np.arange(10), indexing="ij")
    mask = ((xx - 10) ** 2 + (yy - 10) ** 2 + (zz - 5) ** 2) <= 24
    data = np.zeros((20, 20, 10))
    data[mask] = 100 + 20 * (xx[mask] > 10) + rng.normal(0, 2, int(mask.sum()))
    out = ith_score(Volume(data=data.astype(np.float32)), mask, k=3)
    assert 0.0 <= out["ith_score"] <= 1.0
    assert out["dominant_fraction"] <= 1.0
    assert "非验证量表" in out["note"]
