"""Data loading for hypothesis testing."""
from __future__ import annotations

import os
from pathlib import Path

import pandas as pd

from .config import CLINICAL_DATA_PATH, DEFAULT_DATASET


def load_data(file_path: str = None) -> pd.DataFrame:
    """
    Load the clinical dataset used by the hypothesis-testing module.

    Resolution order:
      1. Explicit ``file_path`` argument.
      2. Module-local ``data/raw/clinical.csv`` (self-contained).
      3. Shared clinical directory ``E:/kunai/data/clinical/clinical.csv``.

    Returns a pandas DataFrame.
    """
    candidates = []
    if file_path is not None:
        candidates.append(file_path)
    candidates.append(str(DEFAULT_DATASET))
    candidates.append(str(CLINICAL_DATA_PATH))

    for path in candidates:
        if path and os.path.exists(path):
            print(f"Loading data from: {path}")
            return pd.read_csv(path)

    raise FileNotFoundError(
        "Could not locate clinical.csv. "
        "Provide an explicit file_path, or place the file under data/raw/."
    )


def detect_continuous_columns(df: pd.DataFrame, group_col: str = None,
                              exclude: list = None) -> list:
    """
    Return numeric columns with many unique values (treated as continuous).

    A column is considered continuous when it is numeric and has more than 8
    distinct values. ``group_col``, ``id``-like and ``label`` columns are
    excluded.
    """
    exclude = set(exclude or [])
    if group_col is not None:
        exclude.add(group_col)
    result = []
    for c in df.columns:
        if c in exclude or c.lower() in ("id", "label"):
            continue
        if pd.api.types.is_numeric_dtype(df[c]) and df[c].dropna().nunique() > 8:
            result.append(c)
    return result


def detect_categorical_columns(df: pd.DataFrame, group_col: str = None,
                               max_categories: int = 8) -> list:
    """
    Return low-cardinality columns suitable as categorical factors/outcomes.

    A column qualifies if it has between 2 and ``max_categories`` unique values
    (after dropping NaN). ``group_col`` and id-like columns are excluded.
    """
    result = []
    for c in df.columns:
        if c.lower() in ("id", "label"):
            continue
        if group_col is not None and c == group_col:
            continue
        n_unique = df[c].dropna().nunique()
        if 2 <= n_unique <= max_categories:
            result.append(c)
    return result


def make_contingency(df: pd.DataFrame, x: str, y: str) -> pd.DataFrame:
    """
    Build a contingency (cross-tabulation) table for two categorical columns.

    Rows correspond to the levels of ``x``, columns to the levels of ``y``.
    Missing values are dropped pairwise.
    """
    sub = df[[x, y]].dropna()
    return pd.crosstab(sub[x], sub[y])
