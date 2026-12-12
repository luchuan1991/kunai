import os
from pathlib import Path

import pandas as pd


def load_data(file_path: str, processed: bool = True) -> pd.DataFrame:
    """Load clinical data from CSV for logistic regression."""
    # Construct the path relative to the data directory in the zcode project
    if not os.path.exists(file_path):
        # Look for data in the standard zcode location
        project_root = Path('E:/kunai')  # Set the correct project root

        zcode_data_path = project_root / "data" / "structured"

        # Additional paths to try
        clinical_data_path = project_root / "data" / "clinical"

        # Check if file exists in various locations
        possible_paths = [
            zcode_data_path / file_path,
            clinical_data_path / file_path,
            zcode_data_path / Path(file_path).name,  # Just the filename in structured
            clinical_data_path / Path(file_path).name,  # Just the filename in clinical
            Path(file_path)  # Original path
        ]

        for path in possible_paths:
            if path.exists():
                return pd.read_csv(path)

        # If file not found in any location, raise error
        raise FileNotFoundError(f"Could not find data file: {file_path}. "
                              f"Tried: {[str(p) for p in possible_paths]}")

    return pd.read_csv(file_path)
