"""Data quality check — run this before believing any P value.

Every finding here is one a student would otherwise discover halfway through peer
review: an ID that appears twice, a column that is 60% missing, a "continuous"
variable that is really a constant, a feature pair correlated at r = 0.99 that
makes the multivariable model unstable.
"""

from __future__ import annotations

from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from . import fmt
from .i18n import DEFAULT_LANGUAGE, label
from .schema_detect import strip_identifier_decoration
from .var_types import (
    CONSTANT,
    CONTINUOUS,
    EMPTY,
    TYPE_LABEL_KEYS,
    classify_table,
)


HIGH_MISSING_RATE = 0.20
SEVERE_MISSING_RATE = 0.50
VIF_WARNING = 5.0
MAX_VIF_COLUMNS = 40


def count_outliers(series: pd.Series) -> int:
    """Tukey's 1.5 x IQR rule."""

    values = pd.to_numeric(series, errors="coerce").dropna()
    if values.size < 4:
        return 0
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    if iqr <= 0:
        return 0
    low = q1 - 1.5 * iqr
    high = q3 + 1.5 * iqr
    return int(((values < low) | (values > high)).sum())


def compute_vif(table: pd.DataFrame, columns: List[str]) -> Dict[str, float]:
    """VIF over the continuous block. Collinear columns are dropped, not crashed on."""

    from statsmodels.stats.outliers_influence import variance_inflation_factor
    import statsmodels.api as sm

    usable = [column for column in columns if column in table.columns][:MAX_VIF_COLUMNS]
    if len(usable) < 2:
        return {}

    frame = table[usable].apply(pd.to_numeric, errors="coerce").dropna()
    if frame.shape[0] < len(usable) + 2:
        return {}

    # A zero-variance column makes the design matrix singular.
    frame = frame.loc[:, frame.std(ddof=1) > 0]
    if frame.shape[1] < 2:
        return {}

    exog = sm.add_constant(frame, has_constant="add")
    result = {}  # type: Dict[str, float]
    for index, column in enumerate(exog.columns):
        if column == "const":
            continue
        try:
            value = float(variance_inflation_factor(exog.values, index))
        except Exception:  # noqa: BLE001
            continue
        if np.isnan(value) or np.isinf(value):
            value = float("inf")
        result[str(column)] = value
    return result


def find_duplicate_ids(table: pd.DataFrame, id_column: str) -> List[str]:
    if not id_column or id_column not in table.columns:
        return []
    cleaned = table[id_column].map(strip_identifier_decoration)
    duplicated = cleaned[cleaned.duplicated() & (cleaned != "")]
    return sorted(set(str(value) for value in duplicated))


def build_quality_report(
    table: pd.DataFrame,
    profile: Optional[Dict[str, Dict[str, object]]] = None,
    id_column: str = "",
    language: str = DEFAULT_LANGUAGE,
    max_categories: int = 10,
    compute_collinearity: bool = True,
) -> Dict[str, object]:
    """A per-variable quality table plus cohort-level findings."""

    profile = profile or classify_table(table, max_categories=max_categories, id_column=id_column)

    continuous_columns = [
        column
        for column, entry in profile.items()
        if str(entry.get("type", "")) == CONTINUOUS
    ]
    vif_values = (
        compute_vif(table, continuous_columns) if compute_collinearity else {}
    )

    total_rows = int(len(table))
    duplicate_ids = find_duplicate_ids(table, id_column)

    columns = [
        {"key": "variable", "label": label("variable", language), "align": "left"},
        {"key": "type", "label": label("var_type", language), "align": "left"},
        {"key": "n", "label": label("n_used", language), "align": "center"},
        {"key": "missing", "label": label("missing_rate", language), "align": "center"},
        {"key": "unique", "label": label("n_unique", language), "align": "center"},
        {"key": "outliers", "label": label("outliers", language), "align": "center"},
        {"key": "vif", "label": label("vif", language), "align": "center"},
        {"key": "flag", "label": label("quality_flag", language), "align": "left"},
    ]

    rows = []  # type: List[Dict[str, object]]
    records = []  # type: List[Dict[str, object]]
    problem_count = 0

    for column in table.columns:
        entry = profile.get(str(column), {})
        var_type = str(entry.get("type", ""))
        series = table[column]
        missing_rate = float(entry.get("missingRate", 0.0))
        n_valid = int(entry.get("nValid", int(series.notna().sum())))
        n_unique = int(entry.get("nUnique", 0))
        outliers = count_outliers(series) if var_type == CONTINUOUS else 0
        vif = vif_values.get(str(column))

        flags = []  # type: List[str]
        if var_type == EMPTY:
            flags.append("整列为空" if language == "zh" else "Column is empty")
        elif var_type == CONSTANT:
            flags.append("常量列" if language == "zh" else "Constant column")
        if missing_rate >= SEVERE_MISSING_RATE:
            flags.append(
                "缺失超过 50%，不建议纳入分析"
                if language == "zh"
                else "Missing > 50%, not recommended for analysis"
            )
        elif missing_rate >= HIGH_MISSING_RATE:
            flags.append(
                "缺失偏高，建议插补或说明"
                if language == "zh"
                else "High missingness, consider imputation"
            )
        if vif is not None and vif > VIF_WARNING:
            flags.append(
                "共线性偏高" if language == "zh" else "High collinearity"
            )
        if var_type == CONTINUOUS and n_valid > 0 and outliers > 0:
            outlier_rate = float(outliers) / float(n_valid)
            if outlier_rate > 0.1:
                flags.append(
                    "离群值较多，检查单位或录入错误"
                    if language == "zh"
                    else "Many outliers, check units or data entry"
                )

        if flags:
            problem_count += 1

        rows.append(
            {
                "cells": {
                    "variable": str(column),
                    "type": label(TYPE_LABEL_KEYS.get(var_type, "type_text"), language),
                    "n": str(n_valid),
                    "missing": fmt.percent(missing_rate * 100.0),
                    "unique": str(n_unique),
                    "outliers": str(outliers) if var_type == CONTINUOUS else fmt.NOT_AVAILABLE,
                    "vif": fmt.number(vif, 2) if vif is not None else fmt.NOT_AVAILABLE,
                    "flag": "；".join(flags) if flags else "",
                },
                "indent": 0,
                "bold": False,
            }
        )
        records.append(
            {
                "variable": str(column),
                "type": var_type,
                "nValid": n_valid,
                "missingRate": round(missing_rate, 4),
                "nUnique": n_unique,
                "outliers": outliers,
                "vif": vif,
                "flags": flags,
            }
        )

    cohort_findings = []  # type: List[str]
    if duplicate_ids:
        preview = "、".join(duplicate_ids[:8])
        cohort_findings.append(
            "存在重复 ID（{0} 个）：{1}".format(len(duplicate_ids), preview)
            if language == "zh"
            else "Duplicate IDs found ({0}): {1}".format(len(duplicate_ids), preview)
        )
    complete_rows = int(table.dropna().shape[0])
    cohort_findings.append(
        "共 {0} 行，其中完全无缺失的行 {1} 行（{2:.1f}%）".format(
            total_rows, complete_rows, 100.0 * complete_rows / max(1, total_rows)
        )
        if language == "zh"
        else "{0} rows total; {1} ({2:.1f}%) are complete cases".format(
            total_rows, complete_rows, 100.0 * complete_rows / max(1, total_rows)
        )
    )

    footnotes = [label("foot_quality", language)]
    footnotes.extend(cohort_findings)

    return {
        "kind": "quality",
        "title": label("title_quality", language),
        "columns": columns,
        "rows": rows,
        "footnotes": footnotes,
        "records": records,
        "duplicateIds": duplicate_ids,
        "problemVariables": problem_count,
        "totalRows": total_rows,
        "completeRows": complete_rows,
        "language": language,
    }


__all__ = ["build_quality_report", "compute_vif", "count_outliers", "find_duplicate_ids"]
