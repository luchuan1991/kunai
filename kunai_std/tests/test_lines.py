"""七条新增能力线的数值测试（因果/不确定性/纵向/组学/光谱/药物/中医）。

原则：用"已知真值的模拟数据"验证估计量，不用"跑通即通过"。
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import kunai_std as ks  # noqa: E402

RNG = np.random.default_rng(20261122)


def test_evalue_rr2():
    ev = ks.causal.e_value(2.0)
    assert abs(ev["e_value_point"] - (2 + math.sqrt(2))) < 5e-3


def test_iptw_recovers_effect_and_balances():
    n = 3000
    x = RNG.normal(0, 1, n)
    t = (RNG.random(n) < 1 / (1 + np.exp(-1.2 * x))).astype(int)
    y = 2.0 * t + 3.0 * x + RNG.normal(0, 1, n)
    out = ks.causal.iptw(pd.DataFrame({"T": t, "Y": y, "X": x}),
                         treat="T", outcome="Y", covariates=["X"])
    naive = y[t == 1].mean() - y[t == 0].mean()
    assert abs(out["effect"] - 2.0) < 0.25
    assert abs(out["effect"] - 2.0) < abs(naive - 2.0)      # 必须比未校正更接近真值
    assert out["max_smd_after"] < out["max_smd_before"]


def test_did_and_mediation():
    n = 1500
    tr = RNG.integers(0, 2, n)
    po = RNG.integers(0, 2, n)
    y = 10 + tr + 2 * po + 3 * tr * po + RNG.normal(0, 1, n)
    d = ks.causal.did(pd.DataFrame({"y": y, "tr": tr, "po": po}), outcome="y", treat="tr", post="po")
    assert abs(d["did"] - 3.0) < 0.25

    x = RNG.normal(0, 1, 1500)
    m = 0.5 * x + RNG.normal(0, 1, 1500)
    yy = 0.4 * m + 0.3 * x + RNG.normal(0, 1, 1500)
    med = ks.causal.mediation(pd.DataFrame({"X": x, "M": m, "Y": yy}), x="X", m="M", y="Y", n_boot=150)
    assert abs(med["indirect"] - 0.2) < 0.07


def test_conformal_coverage_and_ece():
    n = 3000
    p = RNG.uniform(0.05, 0.95, n)
    y = (RNG.random(n) < p).astype(int)
    assert ks.uncertainty.ece(y, p)["ece"] < 0.04

    conf = ks.uncertainty.split_conformal(y, np.column_stack([1 - p, p]),
                                          np.column_stack([1 - p, p]), alpha=0.1)
    assert abs(conf["empirical_coverage_cal"] - 0.9) < 0.03
    assert conf["avg_set_size"] >= 1.0

    # 恒定预测不应崩溃（退化箱）
    assert ks.uncertainty.ece(y, np.full(n, 0.9))["ece"] > 0.2


def test_temperature_scaling():
    z = RNG.normal(0, 2, (4000, 2))
    p_fit = np.exp(z / 2.0) / np.exp(z / 2.0).sum(axis=1, keepdims=True)
    y = (RNG.random(4000) < p_fit[:, 1]).astype(int)
    out = ks.uncertainty.temperature_scale(z, y)
    assert 1.5 < out["temperature"] < 2.6


def test_lmm_and_gee_slope():
    subj = np.repeat(np.arange(150), 5)
    t = np.tile(np.arange(5), 150).astype(float)
    u = np.repeat(RNG.normal(0, 2, 150), 5)
    y = 1.0 + 1.5 * t + u + RNG.normal(0, 1, 750)
    df = pd.DataFrame({"y": y, "t": t, "id": subj})
    lmm = ks.longitudinal.lmm(df, y="y", time="t", subject="id")
    gee = ks.longitudinal.gee_robust(df, y="y", subject="id", covariates=["t"])
    assert abs(lmm["beta"][1] - 1.5) < 0.15
    assert abs(gee["beta"][1] - 1.5) < 0.15
    assert lmm["n_subjects"] == 150


def test_its_and_trajectory():
    n = 300
    tt = np.arange(n, dtype=float)
    post = (tt >= 150).astype(float)
    y = 2 + 0.3 * tt + 5 * post + 0.5 * np.where(post > 0, tt - 150, 0) + RNG.normal(0, 1, n)
    out = ks.longitudinal.its(pd.DataFrame({"y": y, "t": tt}), y="y", time="t", intervention_time=150)
    assert abs(out["level_change"] - 5) < 0.8
    assert abs(out["slope_change"] - 0.5) < 0.15

    rows = [{"id": i, "t": j, "y": (0.5 if i < 40 else 3.0) * j + RNG.normal(0, 0.3)}
            for i in range(80) for j in range(4)]
    tr = ks.longitudinal.trajectory_kmeans(pd.DataFrame(rows), y="y", time="t", subject="id", k=2)
    assert tr["summary"]["slope"].max() - tr["summary"]["slope"].min() > 1.5


def test_deg_recovers_signal():
    # 用本测试自己的 RNG：模块级 RNG 会被前面的测试消耗，导致同一断言时而 12 时而 11，
    # 出现"全量跑失败、单跑通过"的假故障（实测连挂三次）
    rng = np.random.default_rng(2026)
    n_gene, n_samp = 150, 30
    expr = rng.normal(8, 1.5, (n_gene, n_samp))
    expr[:15, 15:] += 2.0
    group = np.array(["A"] * 15 + ["B"] * 15)
    res = ks.omics.deg(pd.DataFrame(expr, index=[f"G{i}" for i in range(n_gene)],
                                    columns=[f"S{i}" for i in range(n_samp)]), group)
    hits = sum(1 for g in res.head(15)["gene"] if int(g[1:]) < 15)
    assert hits >= 12
    assert set(res["direction"]) <= {"上调", "下调", "无差异"}


def test_wgcna_modules_and_signature():
    n_samp = 40
    base = RNG.normal(0, 1, (n_samp, 2))
    mat = np.vstack([(base[:, [0]] + RNG.normal(0, 0.2, (n_samp, 40))).T,
                     (base[:, [1]] + RNG.normal(0, 0.2, (n_samp, 40))).T])
    expr = pd.DataFrame(mat, index=[f"W{i}" for i in range(80)],
                        columns=[f"S{i}" for i in range(n_samp)])
    wg = ks.omics.wgcna_lite(expr, power=3, min_module=8)
    assert wg["modules"].nunique() >= 2

    n = 120
    gene = RNG.normal(0, 1, (4, n))
    rate = 0.02 * np.exp(0.9 * gene[0] - 0.7 * gene[1])
    t_true = RNG.exponential(1 / rate)
    censor = RNG.exponential(30, n)
    expr_s = pd.DataFrame(np.vstack([gene, RNG.normal(0, 1, (12, n))]),
                          index=[f"P{i}" for i in range(16)], columns=[f"S{i}" for i in range(n)])
    sig = ks.omics.signature_cox(expr_s, time=np.minimum(t_true, censor),
                                 event=(t_true <= censor).astype(int), top_k=4)
    assert sig["c_index"] > 0.6


def test_spectra_plsr_and_color():
    X = RNG.normal(0, 1, (50, 120))
    w = RNG.normal(0, 1, 120)
    y = X @ w * 0.5 + 3 + RNG.normal(0, 0.05, 50)
    m = ks.spectra.plsr(X, y, n_comp=4)
    assert m["r2"] > 0.95
    assert m["vip"].shape[0] == 120

    snv = ks.spectra.snv(X[:1] * 3 + 5)
    assert abs(snv.mean()) < 1e-9 and abs(snv.std(ddof=1) - 1) < 1e-9
    lab = ks.spectra.cielab_from_rgb([[255, 255, 255], [0, 0, 0]])
    assert abs(lab["L"][0] - 100) < 1 and abs(lab["L"][1]) < 1


def test_drug_fingerprint_network_compat():
    s = "CC(=O)Oc1ccccc1C(=O)O"
    f1, f2 = ks.drug.fingerprint(s), ks.drug.fingerprint(s)
    assert np.array_equal(f1, f2)
    assert abs(ks.drug.tanimoto(f1, f2) - 1.0) < 1e-9
    assert ks.drug.tanimoto(f1, ks.drug.fingerprint("CCO")) < 1.0

    out = ks.drug.check_compatibility(["甘草", "甘遂", "人参"])
    assert out["n_violations"] >= 1 and out["safe"] is False
    assert ks.drug.check_compatibility(["当归", "黄芪"])["safe"] is True

    net = ks.drug.network_pharmacology(
        ["TNF", "IL6", "AKT1", "VEGFA"], ["TNF", "IL6", "VEGFA", "TP53"], None)
    assert net["n_overlap"] == 3


def test_tcm_features():
    fs = 200.0
    t = np.arange(0, 6, 1 / fs)
    wave = np.sin(2 * np.pi * 1.0 * t) + 0.3 * np.sin(2 * np.pi * 2 * t)
    pf = ks.tcm.pulse_features(wave, fs=fs)
    assert abs(pf["heart_rate"] - 60) < 2
    assert pf["rise_time_ms"] > 0

    img = np.zeros((48, 48, 3))
    img[:, :, 0], img[:, :, 1], img[:, :, 2] = 0.75, 0.35, 0.35
    tf = ks.tcm.tongue_features(img)
    assert tf["a_mean"] > 15 and 0 <= tf["gloss_ratio"] <= 1

    cc = ks.tcm.constitution(pd.DataFrame({"f": [5, 1], "s": [5, 1]}),
                            {"气虚质": ["f", "s"]})
    assert abs(cc["气虚质_得分"].iloc[0] - 100) < 1e-6
    assert abs(cc["气虚质_得分"].iloc[1]) < 1e-6


def test_registry_has_14_lines():
    # 能力线只增不减：至少 14 条（后续新增 viz 等线不视为失败）
    assert len(ks.LINES) >= 14
    assert len(ks.CAPABILITIES) >= 75
    assert all(c.line in ks.LINES for c in ks.CAPABILITIES)


def test_stats_expanded_line():
    """扩展后的统计线（Zstats 对齐 22 项）关键入口可用性。"""
    rng = np.random.default_rng(11)
    n = 100
    df = pd.DataFrame({
        "年龄": rng.normal(55, 10, n).round(1),
        "性别": rng.choice(["男", "女"], n),
        "分组": rng.choice(["A", "B"], n),
        "评分": rng.normal(50, 8, n).round(1),
        "结局": rng.integers(0, 2, n),
        "基线": rng.normal(50, 8, n).round(1),
    })
    for i in range(5):
        df[f"Q{i}"] = rng.integers(1, 6, n)

    assert ks.stats.describe_data(df).metrics
    assert ks.stats.batch_compare(df, by="分组", vars=["年龄", "评分"]).tables
    assert ks.stats.three_line_table(ks.stats.table1(df, by="分组")).figures is not None
    # 回归：nonnormal 里的连续变量曾被当成分类变量处理，高基数列会展开成「每个取值一行」
    # （2.9 万行的 BMI 出过 500+ 行）。偏态只应影响均数/中位数，不改变变量类型。
    nn = ks.stats.table1(df, by="分组", vars=["年龄", "评分"], nonnormal=["评分"])
    rows = nn.tables["table1"].to_dict("records")
    assert len(rows) <= 4, f"偏态连续变量不应按分类展开，实际 {len(rows)} 行"
    assert any("评分" in str(r.get("变量", "")) and "(" in str(r.get("总体", "")) for r in rows)
    assert ks.stats.independent_test(df, y="评分", group="分组").metrics
    assert ks.stats.linear_adjusted(df, y="评分", exposure="年龄", confounders=["性别"]).metrics
    assert ks.stats.subgroup_analysis(df, outcome="结局", exposure="年龄",
                                      subgroups=["性别"], family="logistic").metrics
    assert ks.stats.scale_analysis(df, items=[f"Q{i}" for i in range(5)]).metrics
    assert len(ks.by_line("stats")) >= 22
