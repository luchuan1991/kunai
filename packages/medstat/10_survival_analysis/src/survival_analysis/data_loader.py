import pandas as pd


def load_data(file_path: str, processed: bool = True) -> pd.DataFrame:
    """
    Load clinical data from CSV for survival analysis.

    Parameters:
    - file_path: Path to the CSV file
    - processed: Whether to use processed data (currently unused, kept for compatibility)

    Returns:
    - DataFrame with clinical data
    """
    return pd.read_csv(file_path)
