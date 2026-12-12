import pandas as pd
import numpy as np
from sklearn.model_selection import train_test_split
from .config import LABEL_COLUMN, GROUP_COLUMN, TEST_SIZE, RANDOM_STATE
from .utils import save_table


def assign_split(df: pd.DataFrame, test_size: float = TEST_SIZE,
                 stratify_col: str | None = LABEL_COLUMN,
                 random_state: int = RANDOM_STATE) -> pd.DataFrame:
    df = df.copy()
    stratify = df[stratify_col] if stratify_col and stratify_col in df.columns else None
    train_idx, val_idx = train_test_split(df.index, test_size=test_size,
                                          stratify=stratify,
                                          random_state=random_state)
    df[GROUP_COLUMN] = "val"
    df.loc[train_idx, GROUP_COLUMN] = "train"
    return df


def remove_low_variance(df: pd.DataFrame, threshold: float = 0.0) -> pd.DataFrame:
    non_id = [c for c in df.columns if c != "ID"]
    variances = df[non_id].var(numeric_only=True)
    keep = variances[variances > threshold].index.tolist()
    return df[["ID"] + keep] if "ID" in df.columns else df[keep]


def normalize(df: pd.DataFrame, feature_cols: list) -> pd.DataFrame:
    df = df.copy()
    for col in feature_cols:
        mu, sigma = df[col].mean(), df[col].std()
        if sigma > 0:
            df[col] = (df[col] - mu) / sigma
    return df


def save_splits(df: pd.DataFrame) -> None:
    for group, sub in df.groupby(GROUP_COLUMN):
        save_table(sub, f"{group}.csv")
