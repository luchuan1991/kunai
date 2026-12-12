"""Data loading for mediation analysis."""
from __future__ import annotations

import os
from pathlib import Path

import pandas as pd

from .config import CLINICAL_DATA_PATH, DEFAULT_DATASET


def load_data(file_path: str = None) -> pd.DataFrame:
    """
    Load the survival dataset (survival_data.csv).

    Resolution order:
      1. Explicit ``file_path`` argument.
      2. Module-local ``data/raw/survival_data.csv`` (self-contained).
      3. Shared clinical directory ``E:/kunai/data/clinical/survival_data.csv``.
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
        "Could not locate survival_data.csv. "
        "Provide an explicit file_path, or place the file under data/raw/."
    )
