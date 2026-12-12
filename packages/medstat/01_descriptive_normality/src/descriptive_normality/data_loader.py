import os

import pandas as pd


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
            "E:/kunai/data/clinical/clinical.csv",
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
