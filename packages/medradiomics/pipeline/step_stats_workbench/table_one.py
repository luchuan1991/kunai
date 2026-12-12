"""Table 1: baseline characteristics, with or without group comparison.

Produces the exact object the DOCX renderer consumes (a ``TableSpec``: title,
columns, rows, footnotes) plus a machine-readable record list so the result can
be re-rendered or re-styled later without re-running the statistics.
"""

from __future__ import annotations

from typing import Dict, List, Optional

import pandas as pd

from . import fmt
from .errors import StatsInputError
from .i18n import DEFAULT_LANGUAGE, label
from .stats_core import (
    compare_categorical,
    compare_continuous,
    describe_continuous,
    group_levels,
    proportion_smd,
    standardized_mean_difference,
    test_normality,
)
from .var_types import (
    BINARY,
    CONTINUOUS,
    NOMINAL,
    ORDINAL,
    classify_table,
)


def _continuous_cell(values: pd.Series, normal: bool, decimals: int) -> str:
    stats_summary = describe_continuous(values)
    if normal:
        return fmt.mean_sd(stats_summary["mean"], stats_summary["sd"], decimals)
    return fmt.median_iqr(
        stats_summary["median"], stats_summary["q1"], stats_summary["q3"], decimals
    )


def build_table_one(
    table: pd.DataFrame,
    variables: List[str],
    group_column: str = "",
    profile: Optional[Dict[str, Dict[str, object]]] = None,
    language: str = DEFAULT_LANGUAGE,
    show_missing: bool = True,
    show_smd: bool = False,
    max_categories: int = 10,
) -> Dict[str, object]:
    """Build Table 1.

    ``group_column`` empty -> a single 'Overall' column (a pure baseline table).
    Two groups -> pairwise test and optional SMD. Three or more -> ANOVA/Kruskal.
    """

    if not variables:
        raise StatsInputError("没有可纳入 Table 1 的变量。")

    profile = profile or classify_table(table, max_categories=max_categories)

    group_column = str(group_column or "")
    if group_column and group_column not in table.columns:
        raise StatsInputError("分组列不存在：{0}".format(group_column))

    if group_column:
        working = table[table[group_column].notna()].copy()
        levels = group_levels(working[group_column], max_groups=max_categories)
        frames = [(level, working[working[group_column] == level]) for level in levels]
    else:
        working = table.copy()
        levels = []
        frames = []

    total_n = int(len(working))
    if total_n == 0:
        raise StatsInputError("分组后没有剩余样本。")

    # ---- columns -----------------------------------------------------------------
    columns = [
        {"key": "variable", "label": label("characteristic", language), "align": "left"},
        {
            "key": "overall",
            "label": label("overall", language) + label("n_fmt", language, n=total_n),
            "align": "center",
        },
    ]
    for level, frame in frames:
        columns.append(
            {
                "key": "group::{0}".format(level),
                "label": "{0}{1}".format(level, label("n_fmt", language, n=len(frame))),
                "align": "center",
            }
        )
    if group_column and show_smd and len(frames) == 2:
        columns.append({"key": "smd", "label": label("smd", language), "align": "center"})
    if group_column:
        columns.append({"key": "p", "label": label("p_value", language), "align": "center"})
        columns.append({"key": "method", "label": label("method", language), "align": "left"})
    if show_missing:
        columns.insert(
            2 if not frames else 2 + len(frames),
            {"key": "missing", "label": label("missing", language), "align": "center"},
        )

    rows = []  # type: List[Dict[str, object]]
    records = []  # type: List[Dict[str, object]]
    used_tests = set()

    for variable in variables:
        if variable not in table.columns:
            continue
        entry = profile.get(variable, {})
        var_type = str(entry.get("type", ""))
        if var_type not in (CONTINUOUS, BINARY, ORDINAL, NOMINAL):
            continue

        series = working[variable]
        missing_count = int(series.isna().sum())

        if var_type == CONTINUOUS:
            decimals = fmt.auto_decimals(series)
            normality = test_normality(series)
            normal = bool(normality["normal"])
            unit = label("desc_mean_sd" if normal else "desc_median_iqr", language)

            cells = {
                "variable": "{0}, {1}".format(variable, unit),
                "overall": _continuous_cell(series, normal, decimals),
                "missing": str(missing_count),
            }

            group_values = []
            for level, frame in frames:
                values = frame[variable]
                cells["group::{0}".format(level)] = _continuous_cell(values, normal, decimals)
                group_values.append(values)

            comparison = {"p": None, "testKey": "test_none"}
            if group_column:
                comparison = compare_continuous(group_values)
                cells["p"] = fmt.p_value(comparison["p"])
                cells["method"] = label(str(comparison["testKey"]), language)
                used_tests.add(str(comparison["testKey"]))
                if show_smd and len(group_values) == 2:
                    smd = standardized_mean_difference(group_values[0], group_values[1])
                    cells["smd"] = fmt.number(smd, 3)

            rows.append({"cells": cells, "indent": 0, "bold": False})
            records.append(
                {
                    "variable": variable,
                    "type": var_type,
                    "normal": normal,
                    "normalityP": normality.get("p"),
                    "missing": missing_count,
                    "p": comparison.get("p"),
                    "testKey": comparison.get("testKey"),
                    "note": comparison.get("note", ""),
                }
            )
            continue

        # ---- categorical -----------------------------------------------------------
        level_values = list(pd.unique(series.dropna()))
        try:
            level_values = sorted(level_values)
        except TypeError:
            level_values = sorted(level_values, key=lambda value: str(value))

        header_cells = {
            "variable": "{0}, {1}".format(variable, label("desc_count_pct", language)),
            "overall": "",
            "missing": str(missing_count),
        }
        for level, _frame in frames:
            header_cells["group::{0}".format(level)] = ""

        comparison = {"p": None, "testKey": "test_none"}
        if group_column:
            contingency = pd.crosstab(working[variable], working[group_column])
            comparison = compare_categorical(contingency)
            header_cells["p"] = fmt.p_value(comparison["p"])
            header_cells["method"] = label(str(comparison["testKey"]), language)
            used_tests.add(str(comparison["testKey"]))
            if show_smd and len(frames) == 2 and len(level_values) == 2:
                reference = level_values[-1]
                group_a, frame_a = frames[0]
                group_b, frame_b = frames[1]
                smd = proportion_smd(
                    int((frame_a[variable] == reference).sum()),
                    int(frame_a[variable].notna().sum()),
                    int((frame_b[variable] == reference).sum()),
                    int(frame_b[variable].notna().sum()),
                )
                header_cells["smd"] = fmt.number(smd, 3)

        rows.append({"cells": header_cells, "indent": 0, "bold": False})

        valid_total = int(series.notna().sum())
        for level_value in level_values:
            level_cells = {
                "variable": str(level_value),
                "overall": fmt.count_percent(
                    int((series == level_value).sum()), valid_total
                ),
                "missing": "",
            }
            for level, frame in frames:
                valid_group = int(frame[variable].notna().sum())
                level_cells["group::{0}".format(level)] = fmt.count_percent(
                    int((frame[variable] == level_value).sum()), valid_group
                )
            if group_column:
                level_cells["p"] = ""
                level_cells["method"] = ""
            if group_column and show_smd and len(frames) == 2:
                level_cells["smd"] = ""
            rows.append({"cells": level_cells, "indent": 1, "bold": False})

        records.append(
            {
                "variable": variable,
                "type": var_type,
                "levels": [str(value) for value in level_values],
                "missing": missing_count,
                "p": comparison.get("p"),
                "testKey": comparison.get("testKey"),
                "note": comparison.get("note", ""),
            }
        )

    if not rows:
        raise StatsInputError("所选变量都无法进入 Table 1（可能全部是常量或标识列）。")

    # ---- title and footnotes --------------------------------------------------------
    if group_column:
        title = label("title_table_one_grouped", language, group=group_column)
    else:
        title = label("title_table_one", language)

    footnotes = [label("foot_continuous", language), label("foot_categorical", language)]
    if group_column:
        footnotes.append(label("foot_test_choice", language))
        footnotes.append(label("foot_significance", language))

    notes = [
        str(comparison_note)
        for comparison_note in {
            record.get("note", "") for record in records if record.get("note")
        }
        if comparison_note
    ]
    footnotes.extend(notes)

    return {
        "kind": "table_one",
        "title": title,
        "columns": columns,
        "rows": rows,
        "footnotes": footnotes,
        "records": records,
        "groupColumn": group_column,
        "groupLevels": [str(level) for level in levels],
        "sampleSize": total_n,
        "testsUsed": sorted(used_tests),
        "language": language,
    }


__all__ = ["build_table_one"]
