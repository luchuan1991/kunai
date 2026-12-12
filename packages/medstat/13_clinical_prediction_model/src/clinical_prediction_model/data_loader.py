"""Data loading for clinical prediction model analysis."""
from __future__ import annotations

import os
from pathlib import Path

import pandas as pd

from .config import CLINICAL_DATA_PATH, DEFAULT_DATASET


def load_data(file_path: str = None) -> pd.DataFrame:
    """
    Load the clinical dataset (clinical.csv).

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
