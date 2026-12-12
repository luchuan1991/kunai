"""按中心(center)划分开发队列与外部验证队列的策略解析器。

临床研究的标准做法是「开发中心做训练+内部测试、其余中心做外部验证」，而不是不分
中心地随机留出。本模块只做一件事：给定建模表和 center 列，把每一行判给「开发队列」
或「外部验证队列」，并返回位置索引与元数据。开发队列内部再切训练/内部测试，仍由
上层复用现有的 ``stratified_holdout_indices`` 完成——本模块不重复实现留出。

规则（与产品决策一致）：
- 无 center 列，或有效中心 < 2 个 → 单队列（``single_cohort``），全部行进开发队列，
  上层照旧做随机分层留出。**单中心项目行为完全不变。**
- 有效中心 ≥ 2 个 → 中心留出（``center_holdout``）：
  - 开发中心 = 调用方指定（默认样本最多的中心）；其余中心整块作为外部验证。
  - center 值缺失的行并入开发队列（无法归属为「外部」，也不能污染外部验证指标）。

研究层：不导入 streamlit / frontend；Python 3.7 兼容。
"""

from __future__ import annotations

from typing import Dict, List, Optional

import pandas as pd


COHORT_ASSIGNMENT_SCHEMA = "huangsir.radiomics.cohort_assignment.v1"
SINGLE_COHORT = "single_cohort"
CENTER_HOLDOUT = "center_holdout"

_MISSING_TOKENS = {"", "nan", "none", "nat", "null"}


def normalize_center_series(series: pd.Series) -> pd.Series:
    """Trim to string; missing/na-like values become the empty string."""
    text = series.astype("object").where(series.notna(), "").astype(str).str.strip()
    lowered = text.str.lower()
    return text.where(~lowered.isin(_MISSING_TOKENS), "")


def resolve_cohort_assignment(
    table: pd.DataFrame,
    center_column: Optional[str],
    development_center: Optional[object] = None,
) -> Dict[str, object]:
    """Partition ``table`` rows into development / external cohorts by center.

    Returns positional indices into ``table`` plus metadata. Never raises for a
    normal table: an absent/single-center column degrades to a single cohort.
    """
    row_count = int(len(table))
    all_positions = list(range(row_count))
    assignment: Dict[str, object] = {
        "schema": COHORT_ASSIGNMENT_SCHEMA,
        "centerColumn": str(center_column or ""),
        "mode": SINGLE_COHORT,
        "developmentCenter": "",
        "externalCenters": [],
        "centerCounts": {},
        "developmentIndices": all_positions,
        "externalIndices": [],
        "developmentSamples": row_count,
        "externalSamples": 0,
        "warnings": [],
        "note": "无中心列，按单队列随机切分。",
    }

    if not center_column or center_column not in table.columns:
        return assignment

    values = normalize_center_series(table[center_column]).reset_index(drop=True)
    non_empty = values[values != ""]
    counts = non_empty.value_counts()
    assignment["centerCounts"] = {str(name): int(count) for name, count in counts.items()}

    if int(counts.shape[0]) < 2:
        assignment["note"] = "中心列有效中心不足 2 个，按单队列随机切分。"
        return assignment

    known_centers = [str(name) for name in counts.index]
    development = None
    requested = "" if development_center is None else str(development_center).strip()
    if requested:
        if requested in set(known_centers):
            development = requested
        else:
            assignment["warnings"].append(
                "指定的开发中心「%s」不在中心列中，改用样本最多的中心。" % requested
            )
    if development is None:
        development = known_centers[0]  # value_counts() is sorted by count desc

    is_development = values == development
    is_missing = values == ""
    development_mask = is_development | is_missing
    development_indices = [index for index in all_positions if bool(development_mask.iloc[index])]
    external_indices = [index for index in all_positions if not bool(development_mask.iloc[index])]

    assignment.update(
        {
            "mode": CENTER_HOLDOUT,
            "developmentCenter": development,
            "externalCenters": [name for name in known_centers if name != development],
            "developmentIndices": development_indices,
            "externalIndices": external_indices,
            "developmentSamples": len(development_indices),
            "externalSamples": len(external_indices),
            "note": "多中心：开发中心「%s」做训练+内部测试，其余 %d 例作外部验证。"
            % (development, len(external_indices)),
        }
    )
    missing_count = int(is_missing.sum())
    if missing_count:
        assignment["warnings"].append(
            "有 %d 例中心值缺失，已并入开发队列（不计入外部验证）。" % missing_count
        )
    return assignment


def development_center_options(table: pd.DataFrame, center_column: Optional[str]) -> List[Dict[str, object]]:
    """Detected centers with sample counts, largest first — for a UI picker."""
    if not center_column or center_column not in table.columns:
        return []
    counts = normalize_center_series(table[center_column])
    counts = counts[counts != ""].value_counts()
    return [{"center": str(name), "samples": int(count)} for name, count in counts.items()]


__all__ = [
    "resolve_cohort_assignment",
    "development_center_options",
    "normalize_center_series",
    "SINGLE_COHORT",
    "CENTER_HOLDOUT",
    "COHORT_ASSIGNMENT_SCHEMA",
]
