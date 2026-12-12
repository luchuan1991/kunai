import pandas as pd
from zkey_algo.custom.components.comp1 import human_boost

from .config import GROUP_COLUMN, METRICS
from .utils import save_figure


def load_comparison_data(label_file: str, ai_file: str,
                         human_file: str, ai_assist_file: str) -> dict:
    return {
        "label":      pd.read_csv(label_file).dropna(axis=1),
        "ai":         pd.read_csv(ai_file),
        "human":      pd.read_csv(human_file),
        "ai_assist":  pd.read_csv(ai_assist_file),
    }


def plot_human_boost(data: pd.DataFrame,
                     x_column: str = "Cohort",
                     hue: str = GROUP_COLUMN,
                     metrics: list | None = None,
                     filename: str = "human_ai_comparison.png") -> None:
    fig = human_boost(data, x_column=x_column, hue=hue,
                      metrics=metrics or METRICS)
    save_figure(fig, filename)
