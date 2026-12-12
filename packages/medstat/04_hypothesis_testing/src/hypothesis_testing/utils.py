"""Shared utilities: p-value/CI/OR formatting, descriptive helpers, table/plot saving."""
from __future__ import annotations

import os


def fmt_pvalue(p: float) -> str:
    """Format a p-value per clinical reporting standards (3 decimals, floor at <0.001)."""
    if p is None or p != p:  # NaN guard
        return "NA"
    if p < 0.001:
        return "<0.001"
    return f"{p:.3f}"


def fmt_statistic(stat: float, decimals: int = 3) -> str:
    """Format a test statistic to a fixed number of decimals."""
    if stat is None or stat != stat:
        return "NA"
    return f"{stat:.{decimals}f}"


def fmt_ci(lo: float, hi: float, decimals: int = 2) -> str:
    """Format a 95% confidence interval as ``(lo, hi)``."""
    if lo is None or hi is None or lo != lo or hi != hi:
        return "NA"
    return f"({lo:.{decimals}f}, {hi:.{decimals}f})"


def fmt_or(or_value: float, decimals: int = 2) -> str:
    """Format an odds ratio to a fixed number of decimals."""
    if or_value is None or or_value != or_value:
        return "NA"
    return f"{or_value:.{decimals}f}"


def summarize_continuous(values) -> dict:
    """Return n, mean, std, median, q25, q75 for a numeric array-like input."""
    import numpy as np

    a = np.asarray([v for v in values if v == v], dtype=float)
    n = len(a)
    if n == 0:
        return {"n": 0, "mean": np.nan, "std": np.nan, "median": np.nan,
                "q25": np.nan, "q75": np.nan}
    return {
        "n": n,
        "mean": float(np.mean(a)),
        "std": float(np.std(a, ddof=1)),
        "median": float(np.median(a)),
        "q25": float(np.percentile(a, 25)),
        "q75": float(np.percentile(a, 75)),
    }


def fmt_mean_sd(mean: float, std: float, decimals: int = 2) -> str:
    """Format as mean (SD), e.g. 63.67 (27.29)."""
    return f"{mean:.{decimals}f} ({std:.{decimals}f})"


def fmt_median_iqr(median: float, q25: float, q75: float, decimals: int = 2) -> str:
    """Format as median [IQR], e.g. 60.85 [43.60-78.20]."""
    return f"{median:.{decimals}f} [{q25:.{decimals}f}-{q75:.{decimals}f}]"


def save_table(df, path: str) -> None:
    """Save a DataFrame to CSV or Excel, creating parent directories."""
    path = str(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if path.endswith(".xlsx"):
        df.to_excel(path, index=False)
    else:
        df.to_csv(path, index=False)


def save_figure(fig, path: str) -> None:
    """Save a matplotlib figure to disk at 300 dpi, creating parent directories."""
    path = str(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fig.savefig(path, dpi=300, bbox_inches="tight")
