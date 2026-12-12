"""Statistics-workbench adapter around the product's shared table importer."""

from __future__ import annotations

from typing import Iterable, Optional

import pandas as pd

from medradiomics.pipeline.core.tabular_io import (
    DEFAULT_MISSING_TOKENS,
    SUPPORTED_TABLE_SUFFIXES,
    TabularImportError,
    coerce_numeric_columns as _coerce_numeric_columns,
    excel_sheet_names,
    read_tabular_file,
)

from .errors import StatsInputError


SUPPORTED_SUFFIXES = SUPPORTED_TABLE_SUFFIXES
MISSING_TOKENS = DEFAULT_MISSING_TOKENS


def read_student_table(
    path: object,
    sheet: object = None,
    drop_summary_rows: bool = True,
    header_row: Optional[int] = None,
    missing_tokens: Optional[Iterable[str]] = None,
) -> pd.DataFrame:
    """Load a student table and retain auditable import metadata in ``attrs``."""

    try:
        table, _metadata = read_tabular_file(
            path,
            sheet=sheet,
            header_row=header_row,
            missing_tokens=missing_tokens,
            drop_summary_rows=drop_summary_rows,
        )
        return table
    except TabularImportError as exc:
        raise StatsInputError(str(exc)) from exc


def coerce_numeric_columns(
    table: pd.DataFrame,
    threshold: float = 0.85,
    exclude_columns: Optional[Iterable[str]] = None,
) -> pd.DataFrame:
    """Convert numeric-looking columns without touching dates or leading-zero IDs."""

    return _coerce_numeric_columns(
        table,
        threshold=threshold,
        exclude_columns=exclude_columns,
    )


__all__ = [
    "MISSING_TOKENS",
    "SUPPORTED_SUFFIXES",
    "coerce_numeric_columns",
    "excel_sheet_names",
    "read_student_table",
]
