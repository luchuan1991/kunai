import pandas as pd
from zkey_algo.custom.components.comp1 import icc_filter_features
from .config import ICC_THRESHOLD
from .utils import save_table


def filter_by_icc(data_list: list[pd.DataFrame],
                  threshold: float = ICC_THRESHOLD) -> tuple[list, dict]:
    sel_features, icc_scores = icc_filter_features(data_list, with_icc=True,
                                                    threshold=threshold)
    report = pd.DataFrame(list(icc_scores.items()), columns=["feature", "icc"])
    save_table(report, "icc_scores.csv")
    return sel_features, icc_scores


def apply_selection(df: pd.DataFrame, features: list) -> pd.DataFrame:
    keep = [c for c in ["ID"] + features if c in df.columns]
    return df[keep]
