import os
import sys
from pathlib import Path

import pandas as pd


def _kunai_data() -> Path:
    """仓库 data 目录：向上找 kunai_paths.py，交给 data_dir()（尊重 KUNAI_DATA_DIR）。"""
    for p in Path(__file__).resolve().parents:
        if (p / "kunai_paths.py").is_file():
            if str(p) not in sys.path:
                sys.path.insert(0, str(p))
            from kunai_paths import data_dir
            return data_dir()
    return Path.cwd() / "data"


def load_data(file_path: str = None, processed: bool = True) -> pd.DataFrame:
    """
    Load clinical data from CSV.

    Parameters:
    - file_path: Path to the CSV file. If None, tries to use clinical.csv from default data location
    - processed: Whether to use processed data (currently unused, kept for compatibility)

    Returns:
    - DataFrame with clinical data
    """
    if file_path is None:
        # Try to locate clinical data
        possible_paths = [
            "../../../data/clinical/clinical.csv",
            str(_kunai_data() / "clinical" / "clinical.csv"),
            "/zcode/data/clinical/clinical.csv",
            "../../../../data/clinical/clinical.csv"
        ]
        for path in possible_paths:
            if os.path.exists(path):
                file_path = path
                break

        if file_path is None:
            raise FileNotFoundError("Could not find clinical.csv in expected locations. Please provide explicit file_path.")

    print(f"Loading data from: {file_path}")
    return pd.read_csv(file_path)
