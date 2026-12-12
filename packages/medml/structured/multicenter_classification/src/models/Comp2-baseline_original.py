import pandas as pd
from zkey_algo.custom.components.stats import clinic_stats

from .config import CONTINUOUS_COLS, GROUP_COLUMN, LABEL_COLUMN
from .utils import save_table


def table1(df: pd.DataFrame, stats_columns: list, continuous_columns: list | None = None) -> pd.DataFrame:
    cols = continuous_columns or CONTINUOUS_COLS
    stats = clinic_stats(
        df,
        stats_columns=stats_columns,
        label_column=LABEL_COLUMN,
        group_column=GROUP_COLUMN,
        continuous_columns=cols,
        pretty=True,
    )
    save_table(stats, "table1_baseline.csv")
    return stats
