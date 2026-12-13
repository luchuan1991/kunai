"""Correlation matrix of pies: lower triangle of pairwise cell-type correlation.

Each cell is a pie of Positive / Negative / Non-significant counts (13 datasets
per pair). Pairs are normalised so that every combination falls in the lower
triangle; the two source labels "Plasma B cells" and "Plasma cells" are merged.
"""
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch, Wedge, Circle

XLSX = "data/correlation_network/相关性矩阵饼图.xlsx"
OUT = "figures/corr_pie_matrix"
plt.rcParams.update({"font.family": "Arial", "pdf.fonttype": 42, "ps.fonttype": 42})

ORDER = ["Epithelial cells", "MSCs", "Endothelial cells", "Glial cells",
         "Myeloid cells", "Mast cells", "T/ILCs", "B cells", "Plasma cells"]
COL_POS, COL_NEG, COL_NS = "#E8412C", "#2B4FBF", "#B5B5B5"
SERIES = ["Positive", "Negative", "Non-significant"]
COLS = [COL_POS, COL_NEG, COL_NS]


def load():
    df = pd.read_excel(XLSX)
    r, c, v = df.columns[0], df.columns[1], df.columns[3]
    for col in (r, c):
        df[col] = df[col].replace({"Plasma B cells": "Plasma cells"})
    idx = {l: i for i, l in enumerate(ORDER)}
    df["hi"] = df[[r, c]].apply(lambda s: max(idx[s.iloc[0]], idx[s.iloc[1]]), axis=1)
    df["lo"] = df[[r, c]].apply(lambda s: min(idx[s.iloc[0]], idx[s.iloc[1]]), axis=1)
    g = df.groupby(["hi", "lo", "Correlation"])[v].sum().reset_index()
    cells = {}
    for (i, j), sub in g.groupby(["hi", "lo"]):
        cells[(i, j)] = [float(sub.loc[sub.Correlation == s, v].sum()) for s in SERIES]
    return cells


def main():
    cells = load()
    n = len(ORDER)
    fig, ax = plt.subplots(figsize=(7.6, 7.8))
    fig.subplots_adjust(left=0.215, right=0.975, top=0.845, bottom=0.115)

    ax.set_xlim(-0.55, n + 0.55)
    ax.set_ylim(-0.55, n + 1.15)
    ax.set_aspect("equal")
    ax.axis("off")

    for (i, j), vals in cells.items():
        cx, cy = j + 0.5, n - i - 0.5
        tot = sum(vals)
        if tot <= 0:
            continue
        r_in = 0.40
        # draw wedges by hand: ax.pie() would rescale the shared axes each call
        a0 = 90.0
        for val, col in zip(vals, COLS):
            if val <= 0:
                continue
            frac = 360.0 * val / tot
            ax.add_patch(Wedge((cx, cy), r_in, a0 - frac, a0,
                               facecolor=col, edgecolor="white",
                               linewidth=0.8, zorder=2))
            a0 -= frac
        # hairline circle keeps pale pies from vanishing
        ax.add_patch(Circle((cx, cy), r_in, facecolor="none",
                            edgecolor="#DADADA", linewidth=0.5, zorder=1))

    for i, lab in enumerate(ORDER):
        ax.text(-0.22, n - i - 0.5, lab, ha="right", va="center", fontsize=8.2,
                color="#1A1A1A")
        ax.text(i + 0.5, n + 0.18, lab, ha="left", va="bottom", fontsize=8.2,
                rotation=90, rotation_mode="anchor", color="#1A1A1A")

    handles = [Patch(facecolor=c, edgecolor="white", label=s)
               for c, s in zip(COLS, SERIES)]
    fig.legend(handles=handles, loc="lower center", ncol=3,
               bbox_to_anchor=(0.6, 0.045), frameon=False, fontsize=8.6,
               handlelength=1.1, handleheight=1.0, columnspacing=1.6)

    fig.text(0.215, 0.012,
             "Each pie: number of the 13 CRC cohorts showing a positive, "
             "negative or non-significant correlation.",
             ha="left", fontsize=7.2, color="#6E6E6E")

    fig.savefig(f"{OUT}/Fig_corr_pie_matrix.png", dpi=600, facecolor="white")
    fig.savefig(f"{OUT}/Fig_corr_pie_matrix.pdf", facecolor="white")
    plt.close(fig)
    print(f"saved | {len(cells)} pies on a {n}x{n} lower triangle")


if __name__ == "__main__":
    import os
    os.makedirs(OUT, exist_ok=True)
    main()
