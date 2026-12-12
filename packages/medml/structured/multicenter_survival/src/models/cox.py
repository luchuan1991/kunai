import matplotlib.pyplot as plt
import pandas as pd
from lifelines import CoxPHFitter

from .config import DURATION_COLUMN, EVENT_COLUMN
from .utils import save_figure, save_table


def fit(df: pd.DataFrame) -> CoxPHFitter:
    cph = CoxPHFitter()
    cph.fit(df, duration_col=DURATION_COLUMN, event_col=EVENT_COLUMN)
    return cph


def summary_table(cph: CoxPHFitter) -> pd.DataFrame:
    result = cph.summary
    save_table(result, "cox_summary.csv")
    return result


def plot_coefficients(cph: CoxPHFitter, filename="cox_forest.png") -> None:
    fig, ax = plt.subplots(figsize=(8, 5))
    cph.plot(ax=ax)
    save_figure(fig, filename)


def plot_partial_effects(cph: CoxPHFitter, covariate: str, values: list,
                         xlim: tuple | None = None, filename="partial_effects.png") -> None:
    fig, ax = plt.subplots(figsize=(8, 5))
    cph.plot_partial_effects_on_outcome(covariates=covariate, values=values,
                                        cmap="coolwarm", ax=ax)
    if xlim:
        ax.set_xlim(*xlim)
    save_figure(fig, filename)
