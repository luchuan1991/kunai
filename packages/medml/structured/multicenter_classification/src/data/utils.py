import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from .config import OUTPUT_FIGURES, OUTPUT_TABLES


def fmt_pvalue(p: float) -> str:
    if p < 0.001:
        return "<0.001"
    return f"{p:.3f}"


def fmt_ci(low: float, high: float, decimals: int = 3) -> str:
    return f"{low:.{decimals}f}–{high:.{decimals}f}"


def save_figure(fig: plt.Figure, name: str, dpi: int = 300) -> None:
    OUTPUT_FIGURES.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUTPUT_FIGURES / name, dpi=dpi, bbox_inches="tight")
    plt.close(fig)


def save_table(df, name: str) -> None:
    OUTPUT_TABLES.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUTPUT_TABLES / name, index=False, encoding="utf-8-sig")
