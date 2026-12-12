import pandas as pd
from pathlib import Path
from .config import DATA_RAW, DATA_PROCESSED


def load_data(filename: str, processed: bool = False) -> pd.DataFrame:
    base = DATA_PROCESSED if processed else DATA_RAW
    return pd.read_csv(base / filename)


def drop_missing(df: pd.DataFrame, subset: list | None = None) -> pd.DataFrame:
    return df.dropna(subset=subset)


def save_processed(df: pd.DataFrame, filename: str) -> None:
    DATA_PROCESSED.mkdir(parents=True, exist_ok=True)
    df.to_csv(DATA_PROCESSED / filename, index=False)
