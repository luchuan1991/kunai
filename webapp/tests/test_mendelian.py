"""孟德尔随机化引擎的口径测试（不经过 HTTP）。

盯六件事：
1) 示例有真值：IVW 被多效性抬高，剔除离群 SNP 后回到 0.40；
2) p 值不能因为 1-Φ 饱和而变成 0（MR 的 z 经常 >10）；
3) 固定/随机效应的差别只体现在 SE 上，且 Q 显著时随机效应更宽；
4) 单 SNP 时只给 Wald 比值，不给假装能做敏感性分析的表；
5) Egger 至少要 3 个 SNP；
6) 脏输入（缺列、SE≤0、bx=0、样本量只给一个）要报错。
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import mendelian as mr  # noqa: E402


def _run(**kw):
    body = {"csv": mr.demo()["csv"], "boot": 200, "seed": 42}
    body.update(kw)
    return mr.run(body)


def test_demo_outlier_removal_recovers_truth():
    r = _run()
    assert r["k"] == 12
    assert r["main"]["beta"] > 0.44          # IVW 被两个多效性 SNP 抬高
    assert set(r["diag"]["outliers"]) == {"rs100074", "rs100259"}
    assert abs(r["corrected"]["beta"] - 0.40) < 0.03
    assert r["diag"]["q_p"] < 0.01


def test_p_value_never_zero():
    r = _run()
    for x in r["rows"]:
        if not x["ok"]:
            continue
        assert x["p"] > 0, x
        assert 0 <= x["p"] <= 1
    assert r["corrected"]["p"] > 0


def test_random_effect_wider_than_fixed():
    r = _run()
    fixed = next(x for x in r["rows"] if x["key"] == "ivw")
    rand = next(x for x in r["rows"] if x["key"] == "ivw_re")
    assert fixed["beta"] == rand["beta"]
    assert rand["se"] > fixed["se"]


def test_single_snp_gives_only_wald():
    csv = "SNP,beta_exp,se_exp,beta_out,se_out\nrs1,0.05,0.006,0.02,0.004\n"
    r = mr.run({"csv": csv})
    assert r["k"] == 1
    assert len(r["rows"]) == 1 and r["rows"][0]["key"] == "wald"
    assert r["rows"][0]["se"] == pytest.approx(0.004 / 0.05, rel=1e-3)
    assert r["loo"] == []


def test_egger_needs_three_snps():
    csv = ("SNP,beta_exp,se_exp,beta_out,se_out\n"
           "rs1,0.05,0.006,0.02,0.004\nrs2,0.06,0.007,0.03,0.005\n")
    with pytest.raises(ValueError):
        mr.run({"csv": csv})


def test_weighted_median_inside_ratio_range():
    src = mr.parse_table(mr.demo()["csv"])
    ratio = src["by"] / src["bx"]
    w = (src["bx"] / src["sy"]) ** 2
    m = mr._wmedian(ratio, w)
    assert ratio.min() <= m <= ratio.max()


def test_chi2_sf_matches_known_value():
    # df=1 时 Q=3.841 对应 p≈0.05
    assert mr._chi2_sf(3.841, 1) == pytest.approx(0.05, abs=0.002)
    assert mr._chi2_sf(0.0, 5) == 1.0


def test_steiger_requires_both_n():
    with pytest.raises(ValueError):
        _run(n_exp=100000)
    r = _run(n_exp=120000, n_out=45000)
    assert r["steiger"]["total"] == 12
    assert 0 < r["steiger"]["pct"] <= 100


@pytest.mark.parametrize("bad", [
    "SNP,beta_exp,se_exp\nrs1,0.05,0.006\n",                       # 缺结局列
    "SNP,beta_exp,se_exp,beta_out,se_out\nrs1,0.05,0,0.02,0.004\n",  # SE=0
    "SNP,beta_exp,se_exp,beta_out,se_out\nrs1,0,0.006,0.02,0.004\n",  # bx=0
    "SNP,beta_exp,se_exp,beta_out,se_out\nrs1,x,0.006,0.02,0.004\n",  # 非数字
])
def test_parse_rejects_bad_tables(bad):
    with pytest.raises(ValueError):
        mr.parse_table(bad)
