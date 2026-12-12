"""
Multi-group comparison (k >= 3) of a quantitative variable.

Automatic method selection:
  * all groups normal + equal variances -> one-way ANOVA
  * otherwise -> Kruskal-Wallis H test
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


def select_multi_group_method(groups: List) -> str:
    """Return 'anova' | 'kruskal' based on normality + homogeneity of variance."""
    cleaned = [_clean(g) for g in groups]
    cleaned = [g for g in cleaned if len(g) >= 3]
    if len(cleaned) < 2:
        return "kruskal"
    if all_groups_normal(cleaned) and equal_variance(cleaned):
        return "anova"
    return "kruskal"


def compare_multi_groups(groups: List, labels: Optional[List[str]] = None) -> dict:
    """
    Compare k independent samples (k >= 3) and return a structured result dict.

    Parameters
    ----------
    groups : list of array-like
        One array per group.
    labels : list of str, optional
        Display names for each group.

    Returns
    -------
    dict with per-group summaries, 'method', 'statistic', 'p_value', 'parametric'.
    """
    labels = labels or [f"Group {i}" for i in range(len(groups))]
    cleaned = [_clean(g) for g in groups]

    summaries = [summarize_continuous(g) for g in cleaned]

    method = select_multi_group_method(cleaned)
    usable = [g for g in cleaned if len(g) >= 2]

    if method == "anova":
        res = stats.f_oneway(*usable)
        method_name = "One-way ANOVA"
        parametric = True
    else:
        res = stats.kruskal(*usable)
        method_name = "Kruskal-Wallis H test"
        parametric = False

    result = {
        "method": method_name,
        "statistic": float(res.statistic),
        "p_value": float(res.pvalue),
        "parametric": parametric,
        "k": len(cleaned),
        "group_labels": labels,
        "group_summaries": summaries,
    }
    return result


def compare_multi_group_columns(df: pd.DataFrame, group_col: str, value_col: str) -> dict:
    """
    Compare a quantitative column across the levels of a multi-category group column.

    Returns the same dict as :func:`compare_multi_groups` plus 'variable'/'group_col'.
    """
    levels = sorted(df[group_col].dropna().unique())
    if len(levels) < 3:
        raise ValueError(
            f"Group column '{group_col}' has {len(levels)} levels; "
            "at least 3 required for multi-group comparison."
        )

    sub = df[[group_col, value_col]].dropna()
    groups = [sub[sub[group_col] == lvl][value_col] for lvl in levels]
    labels = [f"{group_col}={lvl}" for lvl in levels]

    result = compare_multi_groups(groups, labels=labels)
    result["variable"] = value_col
    result["group_col"] = group_col
    return result
