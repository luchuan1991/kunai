"""Descriptive statistics, normality, and automatic test selection.

The point of the workbench is that the student does not choose the test — the
data does. The selection rules encoded here are the ones a methods reviewer
expects, and every function returns the *name* of the test it ran so the choice
ends up printed in the table rather than hidden in the code.
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence

import numpy as np
import pandas as pd
from scipy import stats

from .errors import StatsInputError


# Shapiro-Wilk is the standard normality test but is only defined for 3..5000
# observations; above that it also becomes hypersensitive to trivial departures.
SHAPIRO_MIN = 3
SHAPIRO_MAX = 5000
NORMALITY_ALPHA = 0.05


def describe_continuous(values: Sequence[float]) -> Dict[str, object]:
    series = pd.to_numeric(pd.Series(list(values)), errors="coerce").dropna()
    if series.empty:
        return {
            "n": 0,
            "mean": None,
            "sd": None,
            "median": None,
            "q1": None,
            "q3": None,
            "min": None,
            "max": None,
        }
    return {
        "n": int(series.size),
        "mean": float(series.mean()),
        "sd": float(series.std(ddof=1)) if series.size > 1 else 0.0,
        "median": float(series.median()),
        "q1": float(series.quantile(0.25)),
        "q3": float(series.quantile(0.75)),
        "min": float(series.min()),
        "max": float(series.max()),
    }


def test_normality(values: Sequence[float]) -> Dict[str, object]:
    """Shapiro-Wilk where valid, D'Agostino K^2 for large samples."""

    series = pd.to_numeric(pd.Series(list(values)), errors="coerce").dropna()
    n = int(series.size)
    if n < SHAPIRO_MIN:
        return {"normal": False, "p": None, "test": "none", "n": n, "reason": "样本量不足"}
    if float(series.nunique()) <= 1:
        return {"normal": False, "p": None, "test": "none", "n": n, "reason": "取值恒定"}

    try:
        if n <= SHAPIRO_MAX:
            statistic, p_value = stats.shapiro(series.values)
            test_name = "shapiro"
        else:
            statistic, p_value = stats.normaltest(series.values)
            test_name = "dagostino"
    except Exception:  # noqa: BLE001 - degenerate input
        return {"normal": False, "p": None, "test": "none", "n": n, "reason": "检验失败"}

    p_value = float(p_value)
    return {
        "normal": bool(p_value > NORMALITY_ALPHA),
        "p": p_value,
        "statistic": float(statistic),
        "test": test_name,
        "n": n,
        "reason": "",
    }


def test_equal_variance(groups: Sequence[Sequence[float]]) -> Dict[str, object]:
    """Levene's test — more robust than Bartlett when normality is imperfect."""

    cleaned = []
    for group in groups:
        series = pd.to_numeric(pd.Series(list(group)), errors="coerce").dropna()
        if series.size >= 2:
            cleaned.append(series.values)
    if len(cleaned) < 2:
        return {"equal": True, "p": None, "test": "none"}
    try:
        statistic, p_value = stats.levene(*cleaned, center="median")
    except Exception:  # noqa: BLE001
        return {"equal": True, "p": None, "test": "none"}
    p_value = float(p_value)
    return {
        "equal": bool(p_value > NORMALITY_ALPHA),
        "p": p_value,
        "statistic": float(statistic),
        "test": "levene",
    }


def compare_continuous(groups: Sequence[Sequence[float]]) -> Dict[str, object]:
    """Pick and run the right between-group test for a continuous variable.

    Two groups:  all normal + equal variance -> Student t
                 all normal + unequal        -> Welch t
                 otherwise                   -> Mann-Whitney U
    3+ groups:   all normal + equal variance -> one-way ANOVA
                 otherwise                   -> Kruskal-Wallis H
    """

    cleaned = []
    for group in groups:
        series = pd.to_numeric(pd.Series(list(group)), errors="coerce").dropna()
        cleaned.append(series.values)

    usable = [group for group in cleaned if len(group) >= 2]
    if len(usable) < 2:
        return {"p": None, "testKey": "test_none", "statistic": None, "note": "有效组数不足"}

    normality = [test_normality(group) for group in usable]
    all_normal = all(bool(entry["normal"]) for entry in normality)
    variance = test_equal_variance(usable)
    equal_variance = bool(variance["equal"])

    try:
        if len(usable) == 2:
            if all_normal and equal_variance:
                statistic, p_value = stats.ttest_ind(usable[0], usable[1], equal_var=True)
                test_key = "test_t"
            elif all_normal:
                statistic, p_value = stats.ttest_ind(usable[0], usable[1], equal_var=False)
                test_key = "test_welch"
            else:
                statistic, p_value = stats.mannwhitneyu(
                    usable[0], usable[1], alternative="two-sided"
                )
                test_key = "test_mannwhitney"
        else:
            if all_normal and equal_variance:
                statistic, p_value = stats.f_oneway(*usable)
                test_key = "test_anova"
            else:
                statistic, p_value = stats.kruskal(*usable)
                test_key = "test_kruskal"
    except Exception as exc:  # noqa: BLE001 - degenerate groups
        return {"p": None, "testKey": "test_none", "statistic": None, "note": str(exc)}

    return {
        "p": float(p_value),
        "statistic": float(statistic),
        "testKey": test_key,
        "normal": all_normal,
        "equalVariance": equal_variance,
        "normalityP": [entry["p"] for entry in normality],
        "note": "",
    }


def compare_categorical(contingency: pd.DataFrame) -> Dict[str, object]:
    """Chi-square, Yates-corrected chi-square, or Fisher — by expected counts.

    The rule (Cochran's) that reviewers apply:
      * any expected count < 1, or >20% of cells with expected < 5 -> Fisher
      * 2x2 with all expected >= 5 but n < 40                      -> Fisher
      * 2x2 otherwise                                              -> Yates correction
      * larger tables with adequate expected counts                -> Pearson chi-square
    """

    table = contingency.values
    if table.shape[0] < 2 or table.shape[1] < 2:
        return {"p": None, "testKey": "test_none", "statistic": None, "note": "列联表维度不足"}
    if not table.sum():
        return {"p": None, "testKey": "test_none", "statistic": None, "note": "列联表为空"}

    try:
        chi2, chi_p, _dof, expected = stats.chi2_contingency(table, correction=False)
    except Exception as exc:  # noqa: BLE001
        return {"p": None, "testKey": "test_none", "statistic": None, "note": str(exc)}

    total = float(table.sum())
    is_two_by_two = table.shape == (2, 2)
    min_expected = float(np.min(expected))
    small_cells = float(np.mean(expected < 5))

    needs_fisher = min_expected < 1 or small_cells > 0.2
    if is_two_by_two and total < 40:
        needs_fisher = True

    if needs_fisher and is_two_by_two:
        try:
            odds_ratio, p_value = stats.fisher_exact(table)
            return {
                "p": float(p_value),
                "statistic": float(odds_ratio),
                "testKey": "test_fisher",
                "minExpected": min_expected,
                "note": "",
            }
        except Exception:  # noqa: BLE001
            pass

    if is_two_by_two:
        try:
            chi2_c, p_c, _d, _e = stats.chi2_contingency(table, correction=True)
            return {
                "p": float(p_c),
                "statistic": float(chi2_c),
                "testKey": "test_chi2_yates",
                "minExpected": min_expected,
                "note": "",
            }
        except Exception:  # noqa: BLE001
            pass

    note = ""
    if needs_fisher:
        # R x C with sparse cells: scipy 1.7 has no exact test for these.
        note = "理论频数不足，卡方结果偏保守，建议合并稀有类别"

    return {
        "p": float(chi_p),
        "statistic": float(chi2),
        "testKey": "test_chi2",
        "minExpected": min_expected,
        "note": note,
    }


def standardized_mean_difference(group_a: Sequence[float], group_b: Sequence[float]) -> Optional[float]:
    """SMD for a continuous variable — the balance metric PSM papers report."""

    a = pd.to_numeric(pd.Series(list(group_a)), errors="coerce").dropna()
    b = pd.to_numeric(pd.Series(list(group_b)), errors="coerce").dropna()
    if a.size < 2 or b.size < 2:
        return None
    var_a = float(a.var(ddof=1))
    var_b = float(b.var(ddof=1))
    pooled = math.sqrt((var_a + var_b) / 2.0)
    if pooled == 0:
        return 0.0
    return float(abs(float(a.mean()) - float(b.mean())) / pooled)


def proportion_smd(count_a: int, total_a: int, count_b: int, total_b: int) -> Optional[float]:
    """SMD for a binary variable."""

    if total_a <= 0 or total_b <= 0:
        return None
    p1 = float(count_a) / float(total_a)
    p2 = float(count_b) / float(total_b)
    pooled = (p1 * (1 - p1) + p2 * (1 - p2)) / 2.0
    if pooled <= 0:
        return 0.0
    return float(abs(p1 - p2) / math.sqrt(pooled))


def adjust_p_values(p_values: Sequence[Optional[float]], method: str = "fdr_bh") -> List[Optional[float]]:
    """Benjamini-Hochberg FDR, tolerating None entries by carrying them through."""

    from statsmodels.stats.multitest import multipletests

    positions = [index for index, value in enumerate(p_values) if value is not None and not pd.isna(value)]
    if not positions:
        return [None for _ in p_values]

    raw = [float(p_values[index]) for index in positions]
    try:
        _reject, adjusted, _a, _b = multipletests(raw, method=method)
    except Exception:  # noqa: BLE001
        return [None for _ in p_values]

    result = [None for _ in p_values]  # type: List[Optional[float]]
    for slot, index in enumerate(positions):
        result[index] = float(adjusted[slot])
    return result


def group_levels(series: pd.Series, max_groups: int = 10) -> List[object]:
    """Ordered levels of a grouping column, with a guard against 200-arm 'groups'."""

    values = series.dropna()
    if values.empty:
        raise StatsInputError("分组列全部缺失，无法分组比较。")
    levels = list(pd.unique(values))
    if len(levels) < 2:
        raise StatsInputError("分组列只有一个取值，无法做组间比较。")
    if len(levels) > max_groups:
        raise StatsInputError(
            "分组列有 {0} 个取值，超过 {1} 组上限；请选择真正的分组变量。".format(
                len(levels), max_groups
            )
        )
    try:
        return sorted(levels)
    except TypeError:
        return sorted(levels, key=lambda value: str(value))


__all__ = [
    "adjust_p_values",
    "compare_categorical",
    "compare_continuous",
    "describe_continuous",
    "group_levels",
    "proportion_smd",
    "standardized_mean_difference",
    "test_equal_variance",
    "test_normality",
]
