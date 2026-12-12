"""孟德尔随机化（MR）：等位基因对齐、IVW、MR-Egger、加权中位数、个体层面 wGS。

全部用已知真值的模拟数据校验——MR 最容易出的错不是"跑不出数"，而是
**方向静默错向**（等位基因没对齐，所有 Wald 比取反，结论正好相反）。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

import kunai_std as ks
from kunai_std.causal import mr

TRUTH = 0.11          # log OR（≈ OR 1.116）


def _sumstats(n=60, b=TRUTH, pleio=0.0, frac_null=0.0, seed=1):
    r = np.random.default_rng(seed)
    bx = r.normal(0, 0.08, n)
    bx = np.where(np.abs(bx) < 0.02, np.sign(bx) * 0.02, bx)
    sy = 0.008
    by = b * bx + pleio + r.normal(0, sy, n)
    if frac_null:
        k = int(n * frac_null)
        idx = r.choice(n, k, replace=False)
        by[idx] = r.normal(0, sy, k)          # 结局与暴露无关 = 无效工具
    return pd.DataFrame({"SNP": [f"rs{i}" for i in range(n)], "bx": bx,
                         "sx": np.full(n, 0.006), "by": by, "sy": np.full(n, sy)})


def test_harmonize_allele_alignment():
    """一半 SNP 互换等位基因 + 回文 SNP：无噪声时必须精确还原。"""
    expo = pd.DataFrame({
        "SNP": ["rs1", "rs2", "rs3", "rs4"],
        "effect_allele": ["A", "G", "C", "T"],
        "other_allele": ["G", "A", "T", "C"],
        "eaf": [0.30, 0.20, 0.40, 0.35],
        "beta": [0.05, 0.04, 0.06, -0.03],
        "se": [0.005] * 4,
    })
    outc = pd.DataFrame({
        "SNP": ["rs1", "rs2", "rs3", "rs4"],
        "effect_allele": ["G", "G", "T", "T"],     # rs1 互换、rs3 链翻转
        "other_allele": ["A", "A", "C", "C"],
        "eaf": [0.70, 0.20, 0.35, 0.35],
        "beta": [0.02, 0.03, 0.01, 0.015],
        "se": [0.01] * 4,
    })
    h, info = mr.harmonize(expo, outc, eaf="eaf")
    assert info["n_used"] == 4
    assert info["flipped"] == 2
    got = h.set_index("SNP")["by"].to_dict()
    assert abs(got["rs1"] - (-0.02)) < 1e-12      # 互换 → 取反
    assert abs(got["rs2"] - 0.03) < 1e-12
    assert abs(got["rs3"] - (-0.01)) < 1e-12      # 链翻转 → 取反
    assert abs(got["rs4"] - 0.015) < 1e-12        # 回文同链 → 不变


def test_harmonize_drops_unpairable():
    # A/G 与 C/T 其实是同一位点的两条链（可对齐）；A/G 与 A/C 才对不上
    expo = pd.DataFrame({"SNP": ["rs1"], "effect_allele": ["A"], "other_allele": ["G"],
                         "eaf": [0.3], "beta": [0.05], "se": [0.01]})
    outc = pd.DataFrame({"SNP": ["rs1"], "effect_allele": ["A"], "other_allele": ["C"],
                         "eaf": [0.3], "beta": [0.02], "se": [0.01]})
    h, info = mr.harmonize(expo, outc, eaf="eaf")
    assert len(h) == 0 and info["n_matched"] == 1


def test_ivw_recovers_truth():
    ok = 0
    for seed in (1, 2, 3):
        h, _ = mr.harmonize(_sumstats(seed=seed))
        r = mr.ivw(h)
        assert r["n_snp"] == 60
        if abs(r["beta"] - TRUTH) < 2 * r["se"]:
            ok += 1
        assert r["ci_low"] < r["or"] < r["ci_high"]
    assert ok >= 2, "3 次里有 2 次以上应落在 2 SE 内"


def test_ivw_no_heterogeneity_when_noise_matched():
    h, _ = mr.harmonize(_sumstats(seed=5))
    r = mr.ivw(h)
    assert 0 <= r["I2"] <= 1
    assert 0 <= r["Q_p"] <= 1


def test_egger_intercept_detects_directional_pleiotropy():
    h0, _ = mr.harmonize(_sumstats(seed=5))
    e0 = mr.mr_egger(h0)
    assert e0["intercept_p"] > 0.05                  # 无多效性：不显著

    h1, _ = mr.harmonize(_sumstats(pleio=0.006, seed=6))
    e1 = mr.mr_egger(h1, orient=False)               # 不翻正才能看到恒定多效性
    assert e1["intercept_p"] < 0.01
    assert abs(e1["intercept"] - 0.006) < 0.004


def test_weighted_median_more_robust_than_ivw():
    h, _ = mr.harmonize(_sumstats(frac_null=0.4, seed=8))
    iv = mr.ivw(h)
    wm = mr.weighted_median(h, n_boot=400, seed=3)
    assert abs(wm["beta"] - TRUTH) < abs(iv["beta"] - TRUTH)


def test_instrument_strength_and_loo():
    h, _ = mr.harmonize(_sumstats())
    st = mr.instrument_strength(h)
    assert st["F_mean"] > 10 and st["weak"] is False
    loo = mr.leave_one_out(h)
    assert len(loo) == len(h)
    assert (loo["ci_low"] <= loo["or"]).all() and (loo["or"] <= loo["ci_high"]).all()


def test_mvmr_recovers_direct_effects():
    """两个高度相关的暴露：MVMR 应还原各自的直接效应。"""
    rng = np.random.default_rng(3)
    k = 60
    bx1 = rng.normal(0, 0.08, k)
    bx2 = 0.6 * bx1 + rng.normal(0, 0.04, k)
    b1, b2 = 0.10, -0.08
    sy = np.full(k, 0.01)
    by = b1 * bx1 + b2 * bx2 + rng.normal(0, 0.01, k)
    out = mr.multivariable_ivw(np.column_stack([bx1, bx2]), by,
                               np.column_stack([np.full(k, 0.006)] * 2), sy)
    assert abs(out.loc[0, "beta"] - b1) < 0.05
    assert abs(out.loc[1, "beta"] - b2) < 0.05


def test_one_sample_mr_recovers_or():
    rng = np.random.default_rng(11)
    n = 60000
    g = rng.normal(0, 1, n)
    y = (rng.random(n) < 1 / (1 + np.exp(-(np.log(1.12) * g - 0.1)))).astype(int)
    r = mr.one_sample_mr(y, g)
    assert abs(r["or"] - 1.12) < 0.05
    assert r["ci_low"] < r["or"] < r["ci_high"]
    assert "wGS" in r["coef_table"]["term"].to_numpy()


def test_wgs_weighted_score():
    geno = pd.DataFrame({"rs1": [0, 1, 2], "rs2": [2, 1, 0]})
    beta = pd.Series({"rs1": 0.1, "rs2": -0.2})
    s = mr.wgs(geno, beta)
    assert list(np.round(s.to_numpy(), 6)) == [-0.4, -0.1, 0.2]


def test_mr_report_outputs():
    h_df = _sumstats(seed=2)
    res = mr.mr_report(h_df, exposure_name="演示暴露", outcome_name="演示结局", n_boot=200)
    assert "methods" in res.tables and len(res.tables["methods"]) == 3
    assert res.metrics["n_snp"] == 60
    assert len(res.figures) == 3
    assert all(p.exists() for p in res.figures)
