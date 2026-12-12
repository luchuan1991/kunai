"""Correlation analysis that picks its own method per variable pair.

"Correlation" is not one test. Applying Pearson to a nominal variable coded 1/2/3
produces a number, and that number is meaningless. The method has to follow the
pair of types:

    continuous x continuous   both normal -> Pearson, else Spearman
    continuous x binary       point-biserial
    continuous x ordinal      Spearman
    ordinal    x ordinal      Kendall tau-b (handles ties properly)
    categorical x categorical Cramér's V (from the chi-square statistic)

Because a feature table produces hundreds of pairs, raw P values are useless on
their own; every result carries a Benjamini-Hochberg FDR-adjusted P as well.
"""

from __future__ import annotations

import itertools
import math
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from scipy import stats

from . import fmt
from .errors import StatsInputError
from .i18n import DEFAULT_LANGUAGE, label
from .stats_core import adjust_p_values, test_normality
from .var_types import (
    BINARY,
    CATEGORICAL_TYPES,
    CONTINUOUS,
    NOMINAL,
    ORDINAL,
    classify_table,
)


def cramers_v(x: pd.Series, y: pd.Series) -> Tuple[Optional[float], Optional[float]]:
    """Cramér's V with the bias correction, plus the chi-square P value."""

    contingency = pd.crosstab(x, y)
    if contingency.shape[0] < 2 or contingency.shape[1] < 2:
        return None, None
    try:
        chi2, p_value, _dof, _expected = stats.chi2_contingency(contingency.values)
    except Exception:  # noqa: BLE001
        return None, None

    n = float(contingency.values.sum())
    if n <= 0:
        return None, None
    rows, cols = contingency.shape
    phi2 = chi2 / n
    # Bergsma-Wicher bias correction: raw V is biased upward on small samples.
    phi2_corrected = max(0.0, phi2 - ((cols - 1) * (rows - 1)) / max(1.0, n - 1))
    rows_corrected = rows - ((rows - 1) ** 2) / max(1.0, n - 1)
    cols_corrected = cols - ((cols - 1) ** 2) / max(1.0, n - 1)
    denominator = min(cols_corrected - 1, rows_corrected - 1)
    if denominator <= 0:
        return None, float(p_value)
    return float(math.sqrt(phi2_corrected / denominator)), float(p_value)


def _numeric(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce")


def _encode_binary(series: pd.Series) -> pd.Series:
    """Map a two-level column onto 0/1 so it can enter a numeric correlation."""

    values = series.dropna().unique()
    if len(values) != 2:
        return _numeric(series)
    try:
        ordered = sorted(values)
    except TypeError:
        ordered = sorted(values, key=lambda value: str(value))
    mapping = {ordered[0]: 0.0, ordered[1]: 1.0}
    return series.map(lambda value: mapping.get(value, float("nan")))


def _encode_ordinal(series: pd.Series) -> pd.Series:
    """Encode an ordinal series without turning text levels into all-NaN."""

    numeric = _numeric(series)
    if int(numeric.notna().sum()) == int(series.notna().sum()):
        return numeric
    if pd.api.types.is_categorical_dtype(series) and bool(series.dtype.ordered):
        codes = series.cat.codes.astype(float)
        return codes.where(codes >= 0, float("nan"))
    values = list(pd.unique(series.dropna()))
    try:
        ordered = sorted(values)
    except TypeError:
        ordered = sorted(values, key=lambda value: str(value))
    mapping = {value: float(index) for index, value in enumerate(ordered)}
    return series.map(lambda value: mapping.get(value, float("nan")))


def _paired_numeric(left: pd.Series, right: pd.Series) -> pd.DataFrame:
    return pd.concat(
        [_numeric(left).rename("left"), _numeric(right).rename("right")], axis=1
    ).dropna()


def correlation_ratio(
    continuous: pd.Series,
    categories: pd.Series,
) -> Tuple[Optional[float], Optional[float], int]:
    """Correlation ratio eta for a continuous-by-nominal association."""

    pair = pd.concat(
        [_numeric(continuous).rename("value"), categories.rename("group")], axis=1
    ).dropna()
    if len(pair) < 3 or int(pair["group"].nunique()) < 2:
        return None, None, int(len(pair))
    grand_mean = float(pair["value"].mean())
    denominator = float(((pair["value"] - grand_mean) ** 2).sum())
    if denominator <= 0:
        return None, None, int(len(pair))
    numerator = 0.0
    groups = []
    for _level, values in pair.groupby("group")["value"]:
        values = values.dropna()
        if values.empty:
            continue
        numerator += float(len(values)) * (float(values.mean()) - grand_mean) ** 2
        groups.append(values.values)
    eta = math.sqrt(max(0.0, min(1.0, numerator / denominator)))
    try:
        _statistic, p_value = stats.kruskal(*groups) if len(groups) >= 2 else (None, None)
    except Exception:  # noqa: BLE001
        p_value = None
    return float(eta), float(p_value) if p_value is not None else None, int(len(pair))


def correlate_pair(
    frame: pd.DataFrame,
    left: str,
    right: str,
    left_type: str,
    right_type: str,
    normality_cache: Optional[Dict[str, bool]] = None,
) -> Dict[str, object]:
    """Correlate one pair, choosing the method from the two variable types."""

    pair = frame[[left, right]].dropna()
    n = int(len(pair))
    empty = {
        "variable1": left,
        "variable2": right,
        "n": n,
        "coefficient": None,
        "p": None,
        "methodKey": "test_none",
        "note": "",
    }
    if n < 3:
        empty["note"] = "有效配对样本不足"
        return empty

    x = pair[left]
    y = pair[right]

    left_categorical = left_type in CATEGORICAL_TYPES
    right_categorical = right_type in CATEGORICAL_TYPES
    normality_cache = normality_cache or {}

    def update_result(coefficient, p_value, method_key: str, used_n: Optional[int] = None):
        coefficient_value = None
        p_value_result = None
        try:
            if coefficient is not None and math.isfinite(float(coefficient)):
                coefficient_value = float(coefficient)
        except (TypeError, ValueError):
            coefficient_value = None
        try:
            if p_value is not None and math.isfinite(float(p_value)):
                p_value_result = float(p_value)
        except (TypeError, ValueError):
            p_value_result = None
        empty.update(
            {
                "coefficient": coefficient_value,
                "p": p_value_result,
                "methodKey": method_key,
            }
        )
        if used_n is not None:
            empty["n"] = int(used_n)
        if coefficient_value is None and not empty["note"]:
            empty["note"] = "变量对无法得到有限的相关系数"
        return empty

    try:
        # Ordered pairs must be handled before the broad categorical branch.
        if left_type == ORDINAL and right_type == ORDINAL:
            numeric_pair = pd.concat(
                [
                    _encode_ordinal(x).rename("left"),
                    _encode_ordinal(y).rename("right"),
                ],
                axis=1,
            ).dropna()
            if len(numeric_pair) < 3:
                return empty
            coefficient, p_value = stats.kendalltau(
                numeric_pair["left"].values, numeric_pair["right"].values
            )
            return update_result(coefficient, p_value, "test_kendall", len(numeric_pair))

        # --- both categorical -> Cramér's V --------------------------------------
        if left_categorical and right_categorical:
            # Two binaries are a special case where a signed phi is more useful,
            # but V keeps the whole table on one comparable scale.
            coefficient, p_value = cramers_v(x, y)
            return update_result(coefficient, p_value, "test_cramersv")

        # --- continuous x binary -> point-biserial --------------------------------
        if left_type == CONTINUOUS and right_type == BINARY:
            numeric_pair = pd.concat(
                [_numeric(x).rename("value"), _encode_binary(y).rename("binary")], axis=1
            ).dropna()
            coefficient, p_value = stats.pointbiserialr(
                numeric_pair["binary"].values, numeric_pair["value"].values
            )
            return update_result(
                coefficient, p_value, "test_pointbiserial", len(numeric_pair)
            )
        if right_type == CONTINUOUS and left_type == BINARY:
            numeric_pair = pd.concat(
                [_numeric(y).rename("value"), _encode_binary(x).rename("binary")], axis=1
            ).dropna()
            coefficient, p_value = stats.pointbiserialr(
                numeric_pair["binary"].values, numeric_pair["value"].values
            )
            return update_result(
                coefficient, p_value, "test_pointbiserial", len(numeric_pair)
            )

        # --- continuous x nominal -> correlation ratio eta ------------------------
        if left_type == CONTINUOUS and right_type == NOMINAL:
            coefficient, p_value, used_n = correlation_ratio(x, y)
            return update_result(coefficient, p_value, "test_eta", used_n)
        if right_type == CONTINUOUS and left_type == NOMINAL:
            coefficient, p_value, used_n = correlation_ratio(y, x)
            return update_result(coefficient, p_value, "test_eta", used_n)

        # --- anything involving an ordinal, or a non-normal continuous -> Spearman -
        involves_ordinal = ORDINAL in (left_type, right_type)
        left_numeric = _encode_ordinal(x) if left_type == ORDINAL else _numeric(x)
        right_numeric = _encode_ordinal(y) if right_type == ORDINAL else _numeric(y)
        numeric_pair = pd.concat(
            [left_numeric.rename("left"), right_numeric.rename("right")], axis=1
        ).dropna()
        if len(numeric_pair) < 3:
            return empty
        if not involves_ordinal:
            left_normal = normality_cache.get(left)
            if left_normal is None:
                left_normal = bool(test_normality(numeric_pair["left"])["normal"])
            right_normal = normality_cache.get(right)
            if right_normal is None:
                right_normal = bool(test_normality(numeric_pair["right"])["normal"])
            if left_normal and right_normal:
                coefficient, p_value = stats.pearsonr(
                    numeric_pair["left"].values, numeric_pair["right"].values
                )
                return update_result(coefficient, p_value, "test_pearson", len(numeric_pair))

        coefficient, p_value = stats.spearmanr(
            numeric_pair["left"].values, numeric_pair["right"].values
        )
        return update_result(coefficient, p_value, "test_spearman", len(numeric_pair))

    except Exception as exc:  # noqa: BLE001 - degenerate pair
        empty["note"] = str(exc)
        return empty


def _fisher_ci(coefficient: Optional[float], n: int) -> Tuple[Optional[float], Optional[float]]:
    """Fisher z transform CI — valid for Pearson/Spearman-type coefficients."""

    if coefficient is None or n < 4:
        return None, None
    r = float(coefficient)
    if abs(r) >= 1.0:
        return None, None
    z = math.atanh(r)
    se = 1.0 / math.sqrt(n - 3)
    critical = 1.959963984540054  # two-sided 95%
    return float(math.tanh(z - critical * se)), float(math.tanh(z + critical * se))


def build_correlation_table(
    table: pd.DataFrame,
    variables: List[str],
    target: str = "",
    profile: Optional[Dict[str, Dict[str, object]]] = None,
    language: str = DEFAULT_LANGUAGE,
    max_categories: int = 10,
    adjust_method: str = "fdr_bh",
    min_abs_coefficient: float = 0.0,
    top_n: int = 0,
    max_pairwise_variables: int = 100,
) -> Dict[str, object]:
    """Correlation table.

    ``target`` set   -> every variable against that one outcome (the common case).
    ``target`` empty -> all pairwise combinations of ``variables``.
    """

    if not variables:
        raise StatsInputError("没有可做相关性分析的变量。")

    profile = profile or classify_table(table, max_categories=max_categories)

    def type_of(column: str) -> str:
        return str(profile.get(column, {}).get("type", ""))

    usable = [
        column
        for column in variables
        if column in table.columns and type_of(column) in (CONTINUOUS, BINARY, ORDINAL, NOMINAL)
    ]
    if not usable:
        raise StatsInputError("所选变量都不能进入相关性分析（常量、标识列或空列）。")

    target = str(target or "")
    if target:
        if target not in table.columns:
            raise StatsInputError("目标列不存在：{0}".format(target))
        if type_of(target) not in (CONTINUOUS, BINARY, ORDINAL, NOMINAL):
            raise StatsInputError("目标列不是可分析的变量类型：{0}".format(target))
        pairs = [(column, target) for column in usable if column != target]
    else:
        if len(usable) > int(max_pairwise_variables):
            pair_count = len(usable) * (len(usable) - 1) // 2
            raise StatsInputError(
                "未指定目标变量时，{0} 个变量会产生 {1:,} 个相关变量对。"
                "请先选择目标变量，或把变量数缩减到 {2} 个以内。".format(
                    len(usable), pair_count, max_pairwise_variables
                )
            )
        pairs = list(itertools.combinations(usable, 2))

    if not pairs:
        raise StatsInputError("没有可比较的变量对。")

    normality_cache = {}  # type: Dict[str, bool]
    for column in set(left for left, _right in pairs) | set(right for _left, right in pairs):
        if type_of(column) == CONTINUOUS:
            normality_cache[column] = bool(test_normality(_numeric(table[column]))["normal"])

    results = [
        correlate_pair(
            table,
            left,
            right,
            type_of(left),
            type_of(right),
            normality_cache=normality_cache,
        )
        for left, right in pairs
    ]

    adjusted = adjust_p_values([entry["p"] for entry in results], method=adjust_method)
    for entry, adjusted_p in zip(results, adjusted):
        entry["pAdjusted"] = adjusted_p
        ci_methods = {"test_pearson", "test_spearman", "test_pointbiserial"}
        lower, upper = _fisher_ci(
            entry["coefficient"] if entry["methodKey"] in ci_methods else None,
            int(entry["n"]),
        )
        entry["ciLower"] = lower
        entry["ciUpper"] = upper

    # Strongest associations first — that is what the reader wants at the top.
    results.sort(
        key=lambda entry: abs(float(entry["coefficient"]))
        if entry["coefficient"] is not None
        else -1.0,
        reverse=True,
    )

    filtered = [
        entry
        for entry in results
        if entry["coefficient"] is not None
        and abs(float(entry["coefficient"])) >= float(min_abs_coefficient)
    ]
    if top_n and top_n > 0:
        filtered = filtered[: int(top_n)]
    if not filtered:
        filtered = results[: max(1, int(top_n or 20))]

    columns = [
        {"key": "variable1", "label": label("variable_1", language), "align": "left"},
        {"key": "variable2", "label": label("variable_2", language), "align": "left"},
        {"key": "method", "label": label("method", language), "align": "left"},
        {"key": "n", "label": label("n_used", language), "align": "center"},
        {"key": "coefficient", "label": label("coefficient", language), "align": "center"},
        {"key": "ci", "label": label("ci95", language), "align": "center"},
        {"key": "p", "label": label("p_value", language), "align": "center"},
        {"key": "pAdjusted", "label": label("p_adjusted", language), "align": "center"},
    ]

    rows = []  # type: List[Dict[str, object]]
    for entry in filtered:
        rows.append(
            {
                "cells": {
                    "variable1": entry["variable1"],
                    "variable2": entry["variable2"],
                    "method": label(str(entry["methodKey"]), language),
                    "n": str(entry["n"]),
                    "coefficient": fmt.number(entry["coefficient"], 3),
                    "ci": fmt.confidence_interval(entry["ciLower"], entry["ciUpper"], 3),
                    "p": fmt.p_value(entry["p"]),
                    "pAdjusted": fmt.p_value(entry["pAdjusted"]),
                },
                "indent": 0,
                "bold": False,
            }
        )

    if target:
        title = label("title_correlation_target", language, target=target)
    else:
        title = label("title_correlation", language)

    footnotes = [
        label("foot_fdr", language),
        label("foot_significance", language),
    ]
    if any(entry["methodKey"] == "test_cramersv" for entry in filtered):
        footnotes.append(
            "Cramér's V 取值范围 0-1，无方向性，故不给出 95% CI。"
            if language == "zh"
            else "Cramér's V ranges from 0 to 1 and is undirected, so no 95% CI is reported."
        )
    if any(entry["methodKey"] in ("test_kendall", "test_eta") for entry in filtered):
        footnotes.append(
            "Kendall tau-b 与相关比 η 不使用 Fisher z 置信区间。"
            if language == "zh"
            else "Fisher-z confidence intervals are not used for Kendall tau-b or eta."
        )

    return {
        "kind": "correlation",
        "title": title,
        "columns": columns,
        "rows": rows,
        "footnotes": footnotes,
        "records": results,
        "target": target,
        "pairCount": len(results),
        "reportedCount": len(filtered),
        "language": language,
    }


def correlation_matrix(
    table: pd.DataFrame,
    variables: List[str],
    profile: Optional[Dict[str, Dict[str, object]]] = None,
    max_categories: int = 10,
) -> pd.DataFrame:
    """Square coefficient matrix, for the heatmap. Method still varies per pair."""

    profile = profile or classify_table(table, max_categories=max_categories)

    def type_of(column: str) -> str:
        return str(profile.get(column, {}).get("type", ""))

    usable = [
        column
        for column in variables
        if column in table.columns and type_of(column) in (CONTINUOUS, BINARY, ORDINAL, NOMINAL)
    ]
    if not usable:
        raise StatsInputError("没有可用于相关矩阵的变量。")

    matrix = pd.DataFrame(
        np.eye(len(usable), dtype=float), index=usable, columns=usable
    )
    for left, right in itertools.combinations(usable, 2):
        entry = correlate_pair(table, left, right, type_of(left), type_of(right))
        value = entry["coefficient"]
        value = float(value) if value is not None else float("nan")
        matrix.loc[left, right] = value
        matrix.loc[right, left] = value
    return matrix


__all__ = [
    "build_correlation_table",
    "correlate_pair",
    "correlation_matrix",
    "correlation_ratio",
    "cramers_v",
]
