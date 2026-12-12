import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from quantitative_difference.batch import run_all
from quantitative_difference.multi_group import (
    compare_multi_groups,
    select_multi_group_method,
)


def test_select_anova_for_normal_equal_var():
    rng = np.random.default_rng(0)
    groups = [rng.normal(50, 8, 80),
              rng.normal(55, 8, 80),
              rng.normal(62, 8, 80)]
    assert select_multi_group_method(groups) == "anova"


def test_compare_multi_groups_significant():
    rng = np.random.default_rng(1)
    groups = [rng.normal(50, 8, 120),
              rng.normal(55, 8, 120),
              rng.normal(65, 8, 120)]
    res = compare_multi_groups(groups, labels=["G1", "G2", "G3"])
    assert res["method"] == "One-way ANOVA"
    assert res["p_value"] < 0.001
    assert res["k"] == 3


def test_run_all_two_group():
    rng = np.random.default_rng(2)
    n = 300
    df = pd.DataFrame({
        "grp": [0] * (n // 2) + [1] * (n // 2),
        "age": np.concatenate([rng.normal(50, 10, n // 2),
                               rng.normal(60, 10, n // 2)]),
        "bmi": np.concatenate([rng.normal(24, 3, n // 2),
                               rng.normal(25, 3, n // 2)]),
    })
    report = run_all(df, group_col="grp", plot=False)
    assert len(report) == 2
    assert "method" in report.columns
    assert "p_value_fmt" in report.columns


def test_run_all_multi_group():
    rng = np.random.default_rng(3)
    df = pd.DataFrame({
        "grp": np.repeat([0, 1, 2], 100),
        "x": np.concatenate([rng.normal(10, 2, 100),
                             rng.normal(12, 2, 100),
                             rng.normal(16, 2, 100)]),
    })
    report = run_all(df, group_col="grp", plot=False)
    assert len(report) == 1
    # multi-group should pick ANOVA or Kruskal-Wallis
    assert report.iloc[0]["method"] in ("One-way ANOVA", "Kruskal-Wallis H test")
