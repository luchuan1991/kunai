"""Decide what kind of variable each column actually is.

This is the single most consequential step in the whole workbench, and the one
naive implementations get wrong. ``pandas.api.types.is_numeric_dtype`` reports
``Sex`` (coded 1/2), ``T_stage`` (1-4), ``HBsAg`` (0/1) and ``Chemo_yes_no``
(0/1) as numeric — so a naive Table 1 reports "Sex: 1.26 ± 0.44", which is
meaningless, and a naive regression fits a *linear* term across nominal codes.

A number in a cell is not the same thing as a quantity. The rules below separate
the two using cardinality, integer-coding, value range and column-name evidence,
and every decision carries a reason string so the student can audit and override
it in the UI.
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional

import pandas as pd

from .schema_detect import normalize_name


# Variable type vocabulary. These keys are stable and used across the workbench.
CONTINUOUS = "continuous"
BINARY = "binary"
ORDINAL = "ordinal"
NOMINAL = "nominal"
CONSTANT = "constant"
IDENTIFIER = "identifier"
DATETIME = "datetime"
TEXT = "text"
EMPTY = "empty"

CATEGORICAL_TYPES = (BINARY, ORDINAL, NOMINAL)
ANALYSABLE_TYPES = (CONTINUOUS, BINARY, ORDINAL, NOMINAL)

TYPE_LABEL_KEYS = {
    CONTINUOUS: "type_continuous",
    BINARY: "type_binary",
    ORDINAL: "type_ordinal",
    NOMINAL: "type_nominal",
    CONSTANT: "type_constant",
    IDENTIFIER: "type_identifier",
    DATETIME: "type_datetime",
    TEXT: "type_text",
    EMPTY: "type_empty",
}

# Names that imply an ordered grade even when coded as bare integers.
ORDINAL_NAME_HINTS = (
    "stage",
    "grade",
    "score",
    "severity",
    "ecog",
    "who",
    "ajcc",
    "tnm",
    "child",
    "nyha",
    "分期",
    "分级",
    "等级",
    "评分",
    "程度",
)

# Names that imply an unordered category even when coded as bare integers.
NOMINAL_NAME_HINTS = (
    "sex",
    "gender",
    "type",
    "site",
    "location",
    "histology",
    "subtype",
    "center",
    "centre",
    "hospital",
    "race",
    "ethnicity",
    "性别",
    "类型",
    "部位",
    "分型",
    "中心",
    "医院",
)

# Names that are genuinely quantities, protecting them from the cardinality rule.
CONTINUOUS_NAME_HINTS = (
    "age",
    "bmi",
    "height",
    "weight",
    "time",
    "dose",
    "size",
    "diameter",
    "volume",
    "ratio",
    "rate",
    "concentration",
    "年龄",
    "身高",
    "体重",
    "剂量",
    "直径",
    "体积",
)

IDENTIFIER_NAME_HINTS = (
    "id",
    "pid",
    "patientid",
    "caseid",
    "subjectid",
    "病历号",
    "病例号",
    "住院号",
    "编号",
)

_DATE_PATTERN = re.compile(r"^\d{4}[-/年]\d{1,2}[-/月]\d{1,2}")


def _looks_like_datetime(series: pd.Series) -> bool:
    if pd.api.types.is_datetime64_any_dtype(series):
        return True
    values = series.dropna()
    if values.empty or pd.api.types.is_numeric_dtype(values):
        return False
    sample = values.astype(str).head(30)
    hits = sum(1 for value in sample if _DATE_PATTERN.match(value.strip()))
    return hits >= max(3, int(len(sample) * 0.8))


def _is_integer_coded(values: pd.Series) -> bool:
    numeric = pd.to_numeric(values, errors="coerce").dropna()
    if numeric.empty:
        return False
    return not bool((numeric % 1 != 0).any())


def _name_hint(column: str) -> str:
    normalized = normalize_name(column)
    if not normalized:
        return ""
    for hint in ORDINAL_NAME_HINTS:
        if hint in normalized:
            return ORDINAL
    for hint in NOMINAL_NAME_HINTS:
        if hint in normalized:
            return NOMINAL
    for hint in CONTINUOUS_NAME_HINTS:
        if hint in normalized:
            return CONTINUOUS
    return ""


def classify_column(
    series: pd.Series,
    column: str,
    max_categories: int = 10,
    id_column: str = "",
) -> Dict[str, object]:
    """Classify one column, returning the type plus the evidence behind it."""

    name = str(column)
    values = series.dropna()
    total = int(len(series))
    n_valid = int(len(values))
    missing_rate = 0.0 if total == 0 else 1.0 - float(n_valid) / float(total)

    def result(var_type: str, reason: str, levels: Optional[List[str]] = None) -> Dict[str, object]:
        return {
            "column": name,
            "type": var_type,
            "reason": reason,
            "nValid": n_valid,
            "nUnique": int(values.nunique()) if n_valid else 0,
            "missingRate": round(missing_rate, 4),
            "levels": levels or [],
            "isNumericStorage": bool(pd.api.types.is_numeric_dtype(series)),
        }

    if n_valid == 0:
        return result(EMPTY, "整列为空")

    if id_column and name == id_column:
        return result(IDENTIFIER, "已被识别为 ID 列")

    n_unique = int(values.nunique())

    if n_unique <= 1:
        return result(CONSTANT, "只有一个取值，无法参与统计分析")

    if _looks_like_datetime(series):
        return result(DATETIME, "取值符合日期格式")

    numeric_storage = pd.api.types.is_numeric_dtype(series)
    hint = _name_hint(name)
    levels = [str(value) for value in sorted(values.unique(), key=lambda item: str(item))]
    unique_ratio = float(n_unique) / float(n_valid)

    normalized_name = normalize_name(name)
    if unique_ratio >= 0.95 and any(
        normalized_name == hint
        or normalized_name.startswith(hint)
        or normalized_name.endswith(hint)
        for hint in IDENTIFIER_NAME_HINTS
    ):
        return result(IDENTIFIER, "列名与高唯一性取值共同提示这是标识列")

    # --- two levels is a binary variable regardless of how it is stored ---------------
    if n_unique == 2:
        return result(BINARY, "只有 2 个取值", levels)

    # --- text columns -------------------------------------------------------------------
    if not numeric_storage:
        if n_unique > max_categories and unique_ratio > 0.5:
            return result(TEXT, "文本列且取值高度分散，更像自由文本或标识")
        if n_unique > max_categories:
            return result(
                NOMINAL,
                "文本列，取值 {0} 个（超过 {1}，建议合并稀有类别）".format(n_unique, max_categories),
                levels,
            )
        if hint == ORDINAL:
            return result(ORDINAL, "文本列，列名含分期/分级语义", levels)
        return result(NOMINAL, "文本列，取值 {0} 个".format(n_unique), levels)

    # --- numeric columns: the part that matters -----------------------------------------
    integer_coded = _is_integer_coded(values)

    # A *second* identifier column is a real trap. The sample cohort carries both
    # 'ID' and 'PID'; only one of them wins the ID election, and the loser is an
    # integer column with ~100% distinct values, which a naive rule then calls
    # "continuous" and feeds straight into the Cox model as a predictor.
    if integer_coded and n_valid >= 20 and unique_ratio >= 0.98 and hint != CONTINUOUS:
        return result(
            IDENTIFIER,
            "整数列且取值近乎唯一（{0:.0%}），疑似第二个标识列，已排除出统计分析".format(unique_ratio),
        )

    if not integer_coded:
        return result(CONTINUOUS, "数值列且存在小数，是连续测量值")

    numeric_values = pd.to_numeric(values, errors="coerce").dropna()
    minimum = float(numeric_values.min())
    maximum = float(numeric_values.max())

    # A quantity named like a quantity stays continuous even with few distinct values.
    if hint == CONTINUOUS and n_unique > max_categories:
        return result(CONTINUOUS, "列名是连续测量语义，且取值 {0} 个".format(n_unique))

    if n_unique > max_categories:
        return result(
            CONTINUOUS,
            "整数列但取值 {0} 个（超过阈值 {1}），按连续变量处理".format(n_unique, max_categories),
        )

    # Few distinct integers = a code, not a quantity. This is the rule that rescues
    # Sex (1/2), T_stage (1-4), WHO_stage and Chemo_yes_no from being averaged.
    small_codes = minimum >= 0 and maximum <= 20

    if hint == ORDINAL:
        return result(
            ORDINAL,
            "整数编码 {0} 个取值，列名含分期/分级语义".format(n_unique),
            levels,
        )
    if hint == NOMINAL:
        return result(
            NOMINAL,
            "整数编码 {0} 个取值，列名含无序分类语义".format(n_unique),
            levels,
        )
    if hint == CONTINUOUS:
        return result(CONTINUOUS, "整数列取值较少，但列名是连续测量语义")
    if small_codes:
        return result(
            ORDINAL,
            "整数编码且只有 {0} 个取值（{1:.0f}-{2:.0f}），按分类变量处理；如为真实计数请手动改为连续".format(
                n_unique, minimum, maximum
            ),
            levels,
        )
    return result(CONTINUOUS, "整数列，取值 {0} 个且数值跨度较大".format(n_unique))


def classify_table(
    table: pd.DataFrame,
    max_categories: int = 10,
    id_column: str = "",
    overrides: Optional[Dict[str, str]] = None,
) -> Dict[str, Dict[str, object]]:
    """Classify every column. ``overrides`` wins over the heuristics, always."""

    overrides = overrides or {}
    profile = {}  # type: Dict[str, Dict[str, object]]
    for column in table.columns:
        entry = classify_column(
            table[column],
            str(column),
            max_categories=max_categories,
            id_column=id_column,
        )
        override = overrides.get(str(column))
        if override and override in TYPE_LABEL_KEYS:
            entry["autoType"] = entry["type"]
            entry["type"] = override
            entry["reason"] = "使用者手动指定为 {0}（自动判断为 {1}）".format(
                override, entry["autoType"]
            )
            entry["overridden"] = True
        else:
            entry["overridden"] = False
        profile[str(column)] = entry
    return profile


def columns_of_type(profile: Dict[str, Dict[str, object]], *types: str) -> List[str]:
    wanted = set(types)
    return [
        column for column, entry in profile.items() if str(entry.get("type", "")) in wanted
    ]


def analysable_columns(profile: Dict[str, Dict[str, object]]) -> List[str]:
    """Columns that can legitimately enter a statistical test."""

    return columns_of_type(profile, *ANALYSABLE_TYPES)


def type_summary(profile: Dict[str, Dict[str, object]]) -> Dict[str, int]:
    summary = {}  # type: Dict[str, int]
    for entry in profile.values():
        key = str(entry.get("type", ""))
        summary[key] = summary.get(key, 0) + 1
    return summary


__all__ = [
    "ANALYSABLE_TYPES",
    "BINARY",
    "CATEGORICAL_TYPES",
    "CONSTANT",
    "CONTINUOUS",
    "DATETIME",
    "EMPTY",
    "IDENTIFIER",
    "NOMINAL",
    "ORDINAL",
    "TEXT",
    "TYPE_LABEL_KEYS",
    "analysable_columns",
    "classify_column",
    "classify_table",
    "columns_of_type",
    "type_summary",
]
