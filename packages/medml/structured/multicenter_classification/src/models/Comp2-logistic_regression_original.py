import matplotlib.pyplot as plt
import pandas as pd
from zkey_algo.custom.components.comp1 import plot_HR, variable_analysis

from .config import LABEL_COLUMN
from .utils import save_figure, save_table


def univariate(df: pd.DataFrame, features: list) -> pd.DataFrame:
    result = variable_analysis(df, features=features, label_column=LABEL_COLUMN,
                               method="uni", need_norm=True, algo="logit")
    save_table(result, "univariate_results.csv")
    return result


def multivariate(df: pd.DataFrame, features: list) -> pd.DataFrame:
    result = variable_analysis(df, features=features, label_column=LABEL_COLUMN,
                               method="multi", need_norm=True, algo="logit")
    save_table(result, "multivariate_results.csv")
    return result


def forest_plot(result: pd.DataFrame, figsize=(10, 6), filename="forest_plot.png") -> None:
    fig, ax = plt.subplots(figsize=figsize)
    plot_HR(result, ax=ax)
    save_figure(fig, filename)
