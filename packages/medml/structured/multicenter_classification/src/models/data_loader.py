
import pandas as pd

from .config import DATA_PROCESSED, DATA_RAW, GROUP_COLUMN


def load_data(filename: str, processed: bool = False) -> pd.DataFrame:
    base = DATA_PROCESSED if processed else DATA_RAW
    return pd.read_csv(base / filename)


def split_by_group(df: pd.DataFrame, group_col: str = GROUP_COLUMN):
    groups = df[group_col].unique()
    return {g: df[df[group_col] == g] for g in groups}


def drop_missing(df: pd.DataFrame, subset: list | None = None) -> pd.DataFrame:
    return df.dropna(subset=subset)


def save_processed(df: pd.DataFrame, filename: str) -> None:
    DATA_PROCESSED.mkdir(parents=True, exist_ok=True)
    df.to_csv(DATA_PROCESSED / filename, index=False)
