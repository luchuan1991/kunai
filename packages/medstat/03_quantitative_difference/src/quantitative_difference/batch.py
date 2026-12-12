"""
Batch between-group comparison of quantitative variables.

This is the top-level entry point: given a grouping column and one or more
quantitative columns, it runs every comparison, auto-selects the appropriate
parametric / non-parametric test, and assembles a single report table.

Delegates the actual statistical tests to two_group.py / multi_group.py, so the
batch layer is purely orchestration (loop -> compare -> collect -> export).
"""
from __future__ import annotations

from typing import List, Optional

import numpy as np
import pandas as pd

from .data_loader import detect_numeric_columns
from .multi_group import compare_multi_group_columns
from .two_group import compare_two_group_columns
from .utils import fmt_mean_sd, fmt_median_iqr, fmt_pvalue, save_figure, save_table


def _group_summary_str(s: dict, parametric: bool) -> str:
    """Render a per-group summary dict into a report string."""
    if parametric:
        return fmt_mean_sd(s["mean"], s["std"])
    return fmt_median_iqr(s["median"], s["q25"], s["q75"])


def _result_to_row(res: dict, group_col: str, value_col: str) -> dict:
    """Flatten a comparison result dict into a single report row."""
    row = {
        "variable": value_col,
        "group_col": group_col,
        "method": res["method"],
        "statistic": round(res["statistic"], 3),
        "p_value": res["p_value"],
        "p_value_fmt": fmt_pvalue(res["p_value"]),
        "significant": res["p_value"] < 0.05,
    }

    if "group_summaries" in res:
        # multi-group result
        for label, s in zip(res["group_labels"], res["group_summaries"]):
            row[f"{label} (n={s['n']})"] = _group_summary_str(s, res["parametric"])
    else:
        # two-group result
        s0 = {"n": res["n0"], "mean": res["mean0"], "std": res["std0"],
              "median": res["median0"], "q25": res["q25_0"], "q75": res["q75_0"]}
        s1 = {"n": res["n1"], "mean": res["mean1"], "std": res["std1"],
              "median": res["median1"], "q25": res["q25_1"], "q75": res["q75_1"]}
        row[f"{res['group0_label']} (n={res['n0']})"] = _group_summary_str(s0, res["parametric"])
        row[f"{res['group1_label']} (n={res['n1']})"] = _group_summary_str(s1, res["parametric"])

    return row


def run_all(df: pd.DataFrame, group_col: str, numeric_cols: Optional[List[str]] = None,
            output_dir: Optional[str] = None, plot: bool = True) -> pd.DataFrame:
    """
    Batch-compare quantitative variables across the levels of a grouping column.

    Parameters
    ----------
    df : pd.DataFrame
    group_col : str
        Grouping column (binary -> two-group tests; >=3 levels -> multi-group tests).
    numeric_cols : list of str, optional
        Quantitative columns to compare. Defaults to all numeric columns except
        ``group_col`` and a column named 'label'.
    output_dir : str, optional
        Directory for the report CSV and boxplots. If omitted, nothing is written
        to disk (the report DataFrame is still returned).
    plot : bool
        If True (and ``output_dir`` is given), generate boxplots for each
        quantitative variable.

    Returns
    -------
    pd.DataFrame : one row per quantitative variable.
    """
    if group_col not in df.columns:
        raise ValueError(f"Grouping column '{group_col}' not found in data")

    levels = sorted(df[group_col].dropna().unique())
    n_levels = len(levels)
    if n_levels < 2:
        raise ValueError(f"Group column '{group_col}' has fewer than 2 levels.")

    if numeric_cols is None:
        numeric_cols = detect_numeric_columns(df, exclude=[group_col, "label"])

    numeric_cols = [c for c in numeric_cols
                    if c != group_col and c in df.columns
                    and pd.api.types.is_numeric_dtype(df[c])]
    if not numeric_cols:
        raise ValueError("No quantitative columns to compare.")

    rows = []
    for vc in numeric_cols:
        try:
            if n_levels == 2:
                res = compare_two_group_columns(df, group_col, vc)
            else:
                res = compare_multi_group_columns(df, group_col, vc)
            rows.append(_result_to_row(res, group_col, vc))
        except Exception as exc:  # keep the batch running on per-variable failure
            rows.append({
                "variable": vc, "group_col": group_col, "method": "FAILED",
                "statistic": np.nan, "p_value": np.nan, "p_value_fmt": "NA",
                "significant": False, "note": str(exc),
            })

    report = pd.DataFrame(rows)

    if output_dir is not None:
        save_table(report, f"{output_dir}/tables/difference_{group_col}.csv")
        if plot:
            plot_boxplots(df, group_col, numeric_cols, f"{output_dir}/figures")

    return report


def plot_boxplots(df: pd.DataFrame, group_col: str, numeric_cols: List[str],
                  fig_dir: str) -> None:
    """Draw one boxplot per quantitative variable, grouped by ``group_col``."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from .config import COLOR_PALETTE, FIGURE_SIZE

    numeric_cols = [c for c in numeric_cols if c in df.columns]
    if not numeric_cols:
        return

    n = len(numeric_cols)
    ncols = min(3, n)
    nrows = int(np.ceil(n / ncols))
    fig, axes = plt.subplots(nrows, ncols,
                             figsize=(FIGURE_SIZE[0] * ncols / 2, 4.5 * nrows),
                             squeeze=False)
    axes = axes.flatten()

    for i, vc in enumerate(numeric_cols):
        ax = axes[i]
        sub = df[[group_col, vc]].dropna()
        levels = sorted(sub[group_col].unique())
        data = [sub[sub[group_col] == lvl][vc].values for lvl in levels]

        bp = ax.boxplot(data, labels=[str(l) for l in levels],
                        patch_artist=True, widths=0.5)
        for patch, color in zip(bp["boxes"], COLOR_PALETTE):
            patch.set_facecolor(color)
            patch.set_alpha(0.7)
        ax.set_title(vc)
        ax.set_xlabel(group_col)
        ax.set_ylabel(vc)
        ax.grid(True, axis="y", alpha=0.3)

    for j in range(n, len(axes)):
        axes[j].set_visible(False)

    fig.tight_layout()
    save_figure(fig, f"{fig_dir}/boxplot_{group_col}.png")


def run_two_group(df: pd.DataFrame, group_col: str, value_col: str) -> dict:
    """Convenience wrapper: compare a single variable between exactly two groups."""
    return compare_two_group_columns(df, group_col, value_col)
