"""Number formatting rules shared by every table.

Journals are picky and consistent about this, so it lives in one place:
P values collapse to "<0.001", effect sizes carry two decimals, and the
confidence interval uses an en dash rather than a hyphen.
"""

from __future__ import annotations

import math
from typing import Optional

import pandas as pd


EN_DASH = "–"
PLUS_MINUS = " ± "
NOT_AVAILABLE = "-"


def is_missing(value: object) -> bool:
    if value is None:
        return True
    try:
        if pd.isna(value):
            return True
    except (TypeError, ValueError):
        return False
    return False


def number(value: object, decimals: int = 2) -> str:
    """Format a float with fixed decimals, keeping very small values readable."""

    if is_missing(value):
        return NOT_AVAILABLE
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return str(value)
    if math.isnan(numeric) or math.isinf(numeric):
        return NOT_AVAILABLE
    if numeric != 0 and abs(numeric) < 10 ** (-decimals):
        # Do not print 0.00 for a value that is merely small.
        return "{0:.2e}".format(numeric)
    if abs(numeric) >= 1e6:
        return "{0:.2e}".format(numeric)
    return "{0:.{1}f}".format(numeric, decimals)


def auto_decimals(values) -> int:
    """Pick a decimal count that keeps a column informative but not noisy."""

    try:
        series = pd.Series(values).dropna().astype(float)
    except (TypeError, ValueError):
        return 2
    if series.empty:
        return 2
    magnitude = float(series.abs().median())
    if magnitude == 0:
        return 2
    if magnitude >= 100:
        return 1
    if magnitude >= 1:
        return 2
    if magnitude >= 0.01:
        return 3
    return 4


def p_value(value: object, decimals: int = 3) -> str:
    """SPSS-style P value: '<0.001' rather than '0.000'."""

    if is_missing(value):
        return NOT_AVAILABLE
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return str(value)
    if math.isnan(numeric):
        return NOT_AVAILABLE
    floor = 10 ** (-decimals)
    if numeric < floor:
        return "<{0:.{1}f}".format(floor, decimals)
    if numeric > 0.999:
        return ">0.999"
    return "{0:.{1}f}".format(numeric, decimals)


def confidence_interval(
    lower: object,
    upper: object,
    decimals: int = 2,
) -> str:
    if is_missing(lower) or is_missing(upper):
        return NOT_AVAILABLE
    return "{0}{1}{2}".format(number(lower, decimals), EN_DASH, number(upper, decimals))


def effect_with_ci(
    estimate: object,
    lower: object,
    upper: object,
    decimals: int = 2,
) -> str:
    """'1.83 (1.12–2.99)' — the OR/HR/β cell every reviewer expects."""

    if is_missing(estimate):
        return NOT_AVAILABLE
    if is_missing(lower) or is_missing(upper):
        return number(estimate, decimals)
    return "{0} ({1})".format(
        number(estimate, decimals),
        confidence_interval(lower, upper, decimals),
    )


def mean_sd(mean: object, sd: object, decimals: int = 2) -> str:
    if is_missing(mean):
        return NOT_AVAILABLE
    if is_missing(sd):
        return number(mean, decimals)
    return "{0}{1}{2}".format(number(mean, decimals), PLUS_MINUS, number(sd, decimals))


def median_iqr(
    median: object,
    q1: object,
    q3: object,
    decimals: int = 2,
) -> str:
    if is_missing(median):
        return NOT_AVAILABLE
    if is_missing(q1) or is_missing(q3):
        return number(median, decimals)
    return "{0} [{1}, {2}]".format(
        number(median, decimals),
        number(q1, decimals),
        number(q3, decimals),
    )


def count_percent(count: object, total: object, decimals: int = 1) -> str:
    if is_missing(count):
        return NOT_AVAILABLE
    try:
        numerator = int(count)
        denominator = int(total) if not is_missing(total) else 0
    except (TypeError, ValueError):
        return str(count)
    if denominator <= 0:
        return "{0}".format(numerator)
    percent = 100.0 * numerator / denominator
    return "{0} ({1:.{2}f})".format(numerator, percent, decimals)


def percent(value: object, decimals: int = 1) -> str:
    if is_missing(value):
        return NOT_AVAILABLE
    try:
        return "{0:.{1}f}".format(float(value), decimals)
    except (TypeError, ValueError):
        return str(value)


def optional_int(value: object) -> Optional[int]:
    if is_missing(value):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


__all__ = [
    "EN_DASH",
    "NOT_AVAILABLE",
    "auto_decimals",
    "confidence_interval",
    "count_percent",
    "effect_with_ci",
    "is_missing",
    "mean_sd",
    "median_iqr",
    "number",
    "optional_int",
    "p_value",
    "percent",
]
