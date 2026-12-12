"""Shared utilities: p-value/CI formatting, descriptive helpers, table/plot saving."""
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
