"""
Normality and homogeneity-of-variance assessment.

These checks drive the automatic selection between parametric and
non-parametric tests, following standard clinical-statistics workflow.
"""
from __future__ import annotations

import numpy as np
from scipy import stats

from .config import NORMALITY_ALPHA, EQUAL_VAR_ALPHA, SHAPIRO_MAX_N


def shapiro_pvalue(values) -> float:
    """
    Return the Shapiro-Wilk p-value for a numeric array-like input.

    For large samples (n > SHAPIRO_MAX_N) Shapiro-Wilk is numerically unstable;
    we fall back to D'Agostino-Pearson omnibus test.
    """
    a = np.asarray([v for v in values if v == v], dtype=float)
    n = len(a)
    if n < 3:
        return np.nan
    if n <= SHAPIRO_MAX_N:
        try:
            _, p = stats.shapiro(a)
            return float(p)
        except Exception:
            pass
    try:
        _, p = stats.normaltest(a)  # D'Agostino-Pearson K^2
        return float(p)
    except Exception:
        return np.nan


def all_groups_normal(groups: list) -> bool:
    """
    Return True if every group passes the Shapiro-Wilk normality test.

    ``groups`` is a list of numeric array-likes (one per group).
    """
    for g in groups:
        p = shapiro_pvalue(g)
        if p != p:  # NaN -> treat as non-normal (conservative)
            return False
        if p < NORMALITY_ALPHA:
            return False
    return True


def equal_variance(groups: list) -> bool:
    """
    Return True if Levene's test fails to reject the null of equal variances.

    ``groups`` is a list of numeric array-likes (one per group). Returns False
    if any group has < 2 observations or a single value (undefined variance).
    """
    usable = [np.asarray(g, dtype=float) for g in groups]
    usable = [g[~np.isnan(g)] for g in usable if len(np.asarray(g, dtype=float)) >= 2]
    if len(usable) < 2:
        return False
    # Levene requires non-constant groups
    if any(np.ptp(g) == 0 for g in usable):
        return False
    try:
        _, p = stats.levene(*usable, center="median")
        return float(p) >= EQUAL_VAR_ALPHA
    except Exception:
        return False
