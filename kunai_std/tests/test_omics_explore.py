"""表达谱探索：logCPM、协变量校正 DE、PCA、七板块报告、注释热图。"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

import kunai_std as ks
from kunai_std.omics.explore import (
    de_adjusted,
    explore_report,
    interpretation,
    logcpm,
    qc_metrics,
    sample_pca,
)
from kunai_std.viz import annotated_heatmap


def _toy(n_genes=120, n_samples=60, seed=7):
    """构造带批次/年龄/性别与真实信号的 counts 数据。"""
    rng = np.random.default_rng(seed)
    base = rng.gamma(2.0, 20.0, size=(n_genes, n_samples))
    group = np.array([0] * (n_samples // 2) + [1] * (n_samples // 2))
    # 前 10 个基因在组 1 中上调 2 倍，模拟真信号
    base[:10, n_samples // 2:] *= 2.0
    expr = pd.DataFrame(
        np.round(base).astype(int),
        index=[f"G{i:04d}" for i in range(n_genes)],
        columns=[f"S{i:03d}" for i in range(n_samples)],
    )
    meta = pd.DataFrame({
        "label": group,
        "batch": rng.choice(["B1", "B2"], n_samples),
        "age": rng.normal(55, 10, n_samples).round(1),
        "sex": rng.choice(["M", "F"], n_samples),
    }, index=expr.columns)
    return expr, meta


def test_logcpm_scales_and_handles_missing():
    expr, _ = _toy(30, 12)
    lc = logcpm(expr)
    assert lc.shape == expr.shape
    assert lc.to_numpy().max() < 20, "logCPM 应在对数尺度（<20）"
    # 已是对数尺度的输入不应二次变换
    assert np.allclose(logcpm(lc).to_numpy(), lc.to_numpy(), atol=1e-9)

    with_nan = expr.astype(float).copy()
    with_nan.iloc[0, 0] = np.nan
    out = logcpm(with_nan)
    assert not out.to_numpy().any() or np.isfinite(out.to_numpy()).all()


def test_de_adjusted_matches_ttest_without_covariates():
    """不校正协变量时，线性模型的 logFC 必须与两组均值差一致。"""
    expr, meta = _toy()
    lc = logcpm(expr)
    a = de_adjusted(lc, meta["label"])
    b = ks.omics.deg(lc, meta["label"])
    m = a.merge(b[["gene", "logFC"]], on="gene", suffixes=("_ols", "_t"))
    assert np.allclose(m["logFC_ols"], m["logFC_t"], atol=1e-8)
    assert a["padj"].between(0, 1).all()
    # 植入的 10 个上调基因应被检出
    top = set(a.nsmallest(20, "p")["gene"])
    assert len({f"G{i:04d}" for i in range(10)} & top) >= 8


def test_de_adjusted_with_covariates_changes_estimates():
    expr, meta = _toy()
    lc = logcpm(expr)
    raw = de_adjusted(lc, meta["label"])
    adj = de_adjusted(lc, meta["label"], covariates=meta[["batch", "age", "sex"]])
    m = raw.merge(adj[["gene", "logFC"]], on="gene", suffixes=("_raw", "_adj"))
    assert m["logFC_raw"].corr(m["logFC_adj"]) > 0.8, "校正不应把信号整体抹掉"
    assert (m["logFC_raw"] - m["logFC_adj"]).abs().max() > 1e-3, "校正应产生可见变化"


def test_de_rejects_confounded_design():
    expr, meta = _toy()
    conf = meta.copy()
    conf["batch"] = conf["label"].map({0: "B0", 1: "B1"})   # 分组与批次完全重叠
    with pytest.raises(ValueError, match="秩亏|混杂"):
        de_adjusted(logcpm(expr), meta["label"], covariates=conf[["batch"]])


def test_qc_and_pca_shapes():
    expr, meta = _toy(50, 24)
    qc = qc_metrics(expr, meta["label"])
    assert {"library_size", "detected_genes", "outlier", "group"} <= set(qc.columns)
    assert qc["outlier"].dtype == bool

    pca = sample_pca(expr, meta["label"])
    n = expr.shape[1]
    assert pca["scores"].shape[0] == n
    assert abs(float(np.sum(pca["var_ratio"])) - 1.0) < 1e-9
    assert pca["var_ratio"][0] >= pca["var_ratio"][1]


def test_interpretation_has_four_parts_and_no_overclaim():
    for section in ("design", "qc", "structure", "de", "robustness",
                    "pathways", "coexpression"):
        t = interpretation(section, {"n": 10, "n_sig": 3})
        assert set(t) == {"reading", "finding", "biology", "limitation"}
        assert all(v for v in t.values())
        # 生物学段必须带不确定性表述，不能给死结论
        assert any(k in t["biology"] for k in ("需", "可能", "验证", "假设"))


def test_explore_report_end_to_end(tmp_path):
    expr, meta = _toy(80, 40)
    res = explore_report(
        expr, meta["label"], covariates=meta[["batch", "age"]],
        gene_sets={"PATH_A": [f"G{i:04d}" for i in range(10)],
                   "PATH_B": [f"G{i:04d}" for i in range(10, 30)]},
        traits=meta[["label", "age"]],
        plot=True,
    )
    assert {"design", "qc", "covariate_balance", "differential_expression"} <= set(res.tables)
    assert res.metrics["n_samples"] == 40
    assert (res.run.dir / "report.html").exists()
    html = (res.run.dir / "report.html").read_text(encoding="utf-8")
    for cn in ("质量控制", "差异表达", "功能集合"):
        assert cn in html
    assert len(res.text) >= 7, "七个板块各有一段四段式解读"


def test_explore_report_accepts_samples_by_genes():
    """样本×基因 的表格（生信常见格式）应被自动转置，而不是要求用户自己转。"""
    expr, meta = _toy(60, 30)
    transposed = expr.T.copy()
    transposed.index.name = "ID"
    res = explore_report(transposed, meta["label"], plot=False)
    assert res.metrics["n_samples"] == 30
    assert res.metrics["n_genes"] == 60


def test_annotated_heatmap_builds_figure():
    expr, meta = _toy(30, 16)
    lc = logcpm(expr)
    fig = annotated_heatmap(
        lc, col_annot=meta[["label", "age"]],
        row_annot=pd.DataFrame({"score": np.linspace(0, 1, lc.shape[0])}, index=lc.index),
        title="test",
    )
    assert fig is not None
    assert len(fig.axes) >= 4, "主热图 + 色条 + 注释轨道应各自成轴"
    import matplotlib.pyplot as plt

    plt.close(fig)
