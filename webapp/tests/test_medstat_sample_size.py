"""medstat 样本量计算核心函数测试（科研标书/论文刚需，纯函数易测）。"""

from __future__ import annotations

import sys

from app.config import package_paths  # noqa: E402

for _p in package_paths():
    if _p not in sys.path:
        sys.path.insert(0, _p)

from enhanced_sample_size_calculator import (  # noqa: E402
    calculate_power_means,
    calculate_power_proportions,
    one_proportion,
    paired_means,
    survival_logrank,
    two_means,
    two_proportions,
)


def test_two_proportions_basic():
    r = two_proportions(p1=0.3, p2=0.5)
    assert r["n1"] > 0 and r["n2"] > 0
    assert r["total"] == r["n1"] + r["n2"]
    # 标准两比例公式（α=0.05, power=0.8, p1=0.3/p2=0.5）每组约 93 例
    assert 50 <= r["n1"] <= 150


def test_two_means_basic():
    r = two_means(mean1=1.0, mean2=1.5, sd=1.0)
    assert r["n1"] > 0 and r["n2"] > 0
    # 效应量 0.5，每组约 64 例
    assert 30 <= r["n1"] <= 100


def test_paired_means_basic():
    r = paired_means(delta=0.5, sd_diff=1.0)
    # 约 32 对
    assert 10 <= r["n_pairs"] <= 60


def test_one_proportion_basic():
    r = one_proportion(p_null=0.5, p_alt=0.7)
    assert r["n"] > 0
    assert 20 <= r["n"] <= 100


def test_survival_logrank_basic():
    r = survival_logrank(hr=0.6, p_event=0.3)
    assert r["n1"] > 0 and r["n2"] > 0
    assert r["total"] == r["n1"] + r["n2"]


def test_sample_size_increases_with_power():
    """相同效应量下，power 越高所需样本量越大。"""
    n80 = two_proportions(p1=0.3, p2=0.5, power=0.80)["n1"]
    n90 = two_proportions(p1=0.3, p2=0.5, power=0.90)["n1"]
    assert n90 > n80


def test_power_increases_with_sample_size():
    """样本量越大，达成效能越高。"""
    p_small = calculate_power_proportions(n1=50, n2=50, p1=0.3, p2=0.5)
    p_large = calculate_power_proportions(n1=200, n2=200, p1=0.3, p2=0.5)
    assert 0 < p_small < p_large <= 1.0


def test_power_means_monotonic():
    p_small = calculate_power_means(n1=30, n2=30, mean1=1.0, mean2=1.5, sd=1.0)
    p_large = calculate_power_means(n1=120, n2=120, mean1=1.0, mean2=1.5, sd=1.0)
    assert 0 < p_small < p_large <= 1.0
