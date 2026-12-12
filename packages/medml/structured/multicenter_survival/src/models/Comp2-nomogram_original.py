import pandas as pd
from zkey_algo.custom.components import nomogram as _nomo

from .config import DURATION_COLUMN, EVENT_COLUMN, SURV_LABELS, SURV_TIMES


def draw_nomogram(df: pd.DataFrame, columns: list,
                  surv_times: list | None = None,
                  surv_names: list | None = None,
                  height: int = 5800) -> None:
    _nomo.nomogram(df,
                   duration=DURATION_COLUMN,
                   result=EVENT_COLUMN,
                   columns=columns,
                   survs=surv_times or SURV_TIMES,
                   surv_names=surv_names or SURV_LABELS,
                   height=height)


def draw_risk_nomogram(df: pd.DataFrame, columns: list, height: int = 5800) -> None:
    _nomo.risk_nomogram(df, result=EVENT_COLUMN, columns=columns, height=height)
