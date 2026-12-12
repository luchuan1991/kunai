import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from quantitative_difference.two_group import (
    compare_two_groups,
    select_two_group_method,
)


def test_select_ttest_for_normal_equal_var():
    rng = np.random.default_rng(0)
    x = rng.normal(50, 10, 100)
    y = rng.normal(55, 10, 100)
    assert select_two_group_method(x, y) in ("ttest", "welch")


def test_select_mannwhitney_for_skewed():
    rng = np.random.default_rng(1)
    x = rng.exponential(1.0, 100)
    y = rng.exponential(1.0, 100)
    assert select_two_group_method(x, y) == "mannwhitney"


def test_compare_two_groups_significant_difference():
    rng = np.random.default_rng(2)
    x = rng.normal(50, 10, 200)
    y = rng.normal(58, 10, 200)
    res = compare_two_groups(x, y, labels=["A", "B"])
    assert res["method"] in ("Student's t-test", "Welch's t-test")
    assert res["p_value"] < 0.001
    assert res["n0"] == 200 and res["n1"] == 200


def test_compare_two_groups_returns_structure():
    rng = np.random.default_rng(3)
    x = rng.normal(0, 1, 50)
    y = rng.normal(0.5, 1, 50)
    res = compare_two_groups(x, y)
    for key in ("method", "statistic", "p_value", "parametric",
                "mean0", "mean1", "median0", "median1"):
        assert key in res
