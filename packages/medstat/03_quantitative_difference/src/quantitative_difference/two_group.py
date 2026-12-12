"""
Two-group comparison of a quantitative variable.

Automatic method selection:
  * both groups normal  + equal variances -> Student's t-test
  * both groups normal  + unequal variances -> Welch's t-test
  * any group non-normal -> Mann-Whitney U test (continuity-corrected)
"""
from __future__ import annotations

from typing import List, Optional

import numpy as np
import pandas as pd
from scipy import stats

from .normality import all_groups_normal, equal_variance
from .utils import summarize_continuous


def _clean(x) -> np.ndarray:
    return np.asarray([v for v in x if v == v], dtype=float)


def select_two_group_method(x, y) -> str:
    """Return 'ttest' | 'welch' | 'mannwhitney' based on normality + variance."""
    xa, ya = _clean(x), _clean(y)
    if len(xa) < 3 or len(ya) < 3:
        return "mannwhitney"
    if all_groups_normal([xa, ya]):
        return "ttest" if equal_variance([xa, ya]) else "welch"
    return "mannwhitney"


def compare_two_groups(x, y, labels: Optional[List[str]] = None) -> dict:
    """
    Compare two independent samples and return a structured result dict.

    Parameters
    ----------
    x, y : array-like
        The two samples to compare.
    labels : list of str, optional
        Display names for the two groups (defaults to 'Group 0' / 'Group 1').

    Returns
    -------
    dict with keys: group0_label, group1_label, n0, n1, mean0, std0, median0,
    q25_0, q75_0, ... , method, statistic, p_value, parametric.
    """
    labels = labels or ["Group 0", "Group 1"]
    xa, ya = _clean(x), _clean(y)

    sx = summarize_continuous(xa)
    sy = summarize_continuous(ya)

    method = select_two_group_method(xa, ya)

    if method == "ttest":
        res = stats.ttest_ind(xa, ya, equal_var=True)
        method_name = "Student's t-test"
    elif method == "welch":
        res = stats.ttest_ind(xa, ya, equal_var=False)
        method_name = "Welch's t-test"
    else:
        res = stats.mannwhitneyu(xa, ya, use_continuity=True, alternative="two-sided")
        method_name = "Mann-Whitney U test"

    return {
        "group0_label": labels[0],
        "group1_label": labels[1],
        "n0": sx["n"], "n1": sy["n"],
        "mean0": sx["mean"], "std0": sx["std"],
        "median0": sx["median"], "q25_0": sx["q25"], "q75_0": sx["q75"],
        "mean1": sy["mean"], "std1": sy["std"],
        "median1": sy["median"], "q25_1": sy["q25"], "q75_1": sy["q75"],
        "method": method_name,
        "statistic": float(res.statistic),
        "p_value": float(res.pvalue),
        "parametric": method in ("ttest", "welch"),
    }


def compare_two_group_columns(df: pd.DataFrame, group_col: str, value_col: str) -> dict:
    """
    Compare a quantitative column between the two levels of a binary group column.

    Parameters
    ----------
    df : pd.DataFrame
    group_col : str
        Binary grouping column.
    value_col : str
        Quantitative column to compare.

    Returns
    -------
    Same dict as :func:`compare_two_groups`, with 'variable' and 'group_col' added.
    """
    levels = sorted(df[group_col].dropna().unique())
    if len(levels) != 2:
        raise ValueError(
            f"Group column '{group_col}' has {len(levels)} levels ({levels}); "
            "exactly 2 required for two-group comparison."
        )

    sub = df[[group_col, value_col]].dropna()
    a = sub[sub[group_col] == levels[0]][value_col]
    b = sub[sub[group_col] == levels[1]][value_col]

    result = compare_two_groups(a, b, labels=[f"{group_col}={levels[0]}",
                                              f"{group_col}={levels[1]}"])
    result["variable"] = value_col
    result["group_col"] = group_col
    return result
