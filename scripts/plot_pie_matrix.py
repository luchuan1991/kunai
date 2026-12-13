"""Matrix pie chart (classification-matrix pie): one pie per row x column cell.

Data
----
name    organ / material (column of the matrix)
Obesity up / down        (row of the matrix)
Rev     restored / not restored   (slices within a pie)
value   slice size
"""
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

XLSX = "data/charts/pie/分类矩阵饼图.xlsx"
OUT = "figures/pie_matrix"
plt.rcParams.update({"font.family": "Arial", "pdf.fonttype": 42, "ps.fonttype": 42})

ROW_LABEL = {"up": "Up-regulated", "down": "Down-regulated"}
# light green / red for the up row, blue / purple for the down row
COLS = {
    "up": {"restored": "#E8412C", "not restored": "#8CC63F"},
    "down": {"restored": "#3B4FA0", "not restored": "#7B4FA0"},
}
SLICE_ORDER = {"up": ["restored", "not restored"],
               "down": ["restored", "not restored"]}


def slice_label(ax, wedges, vals, total):
    """Place a percentage inside each wedge, shrinking small ones."""
    for w, v in zip(wedges, vals):
        pct = 100 * v / total
        ang = np.deg2rad((w.theta1 + w.theta2) / 2)
        r = 0.63 if pct >= 15 else 0.60 if pct >= 8 else 0.52
        ax.text(r * np.cos(ang), r * np.sin(ang), f"{pct:.0f}%",
                ha="center", va="center", color="white",
                fontsize=7.2 if pct >= 8 else 6.0, fontweight="bold")


def main():
    df = pd.read_excel(XLSX)
    c_name, c_grp, c_var, c_val = df.columns[:4]
    df.columns = ["name", "group", "var", "value"]

    mats = list(dict.fromkeys(df["name"]))          # column order
    rows = [g for g in ["up", "down"] if g in set(df["group"])]
    rows += [g for g in dict.fromkeys(df["group"]) if g not in rows]

    n_c, n_r = len(mats), len(rows)
    fig_w = 0.95 * n_c + 2.7
    fig_h = 1.02 * n_r + 1.30
    fig = plt.figure(figsize=(fig_w, fig_h))

    left, right = 0.075, 0.745
    top, bottom = 0.755, 0.095
    cell_w = (right - left) / n_c
    cell_h = (top - bottom) / n_r

    for r, grp in enumerate(rows):
        for c, mat in enumerate(mats):
            sub = df[(df.group == grp) & (df.name == mat)]
            vals = []
            for v in SLICE_ORDER.get(grp, list(sub["var"])):
                hit = sub[sub["var"] == v]["value"]
                vals.append(float(hit.iloc[0]) if len(hit) else 0.0)
            if sum(vals) == 0:
                continue

            x0 = left + c * cell_w
            y0 = top - (r + 1) * cell_h
            # square axes in inches, so every pie has the same diameter
            d_in = min(cell_w * fig_w, cell_h * fig_h) * 0.86
            ax_w, ax_h = d_in / fig_w, d_in / fig_h
            ax = fig.add_axes([x0 + (cell_w - ax_w) / 2,
                               y0 + (cell_h - ax_h) / 2, ax_w, ax_h])

            colors = [COLS.get(grp, {}).get(v, "#999999")
                      for v in SLICE_ORDER.get(grp, list(sub["var"]))]
            wedges, _ = ax.pie(vals, colors=colors, startangle=90,
                               counterclock=False,
                               wedgeprops=dict(edgecolor="white", linewidth=1.0))
            slice_label(ax, wedges, vals, sum(vals))
            ax.set_aspect("equal")
            ax.set_xlim(-1.05, 1.05)
            ax.set_ylim(-1.05, 1.05)
            ax.axis("off")

        # row label on the left, reading upwards
        fig.text(left - 0.038, top - (r + 0.5) * cell_h, ROW_LABEL.get(grp, grp),
                 rotation=90, ha="center", va="center", fontsize=9.6,
                 color="#1A1A1A")

        # per-row legend on the right
        handles = [Patch(facecolor=COLS.get(grp, {}).get(v, "#999999"),
                         edgecolor="white", label=f"Obesity: {grp} / {v}")
                   for v in SLICE_ORDER.get(grp, [])]
        leg = fig.legend(handles=handles, loc="center left",
                         bbox_to_anchor=(right + 0.015,
                                         top - (r + 0.5) * cell_h),
                         frameon=False, fontsize=7.4, handlelength=1.1,
                         handleheight=1.0, labelspacing=0.55, borderpad=0.1,
                         title=ROW_LABEL.get(grp, grp))
        leg.get_title().set_fontsize(7.8)
        leg.get_title().set_fontweight("bold")

    # column labels on top, rotated
    for c, mat in enumerate(mats):
        fig.text(left + (c + 0.5) * cell_w, top + 0.038, mat, rotation=90,
                 ha="center", va="bottom", fontsize=9.2, color="#1A1A1A")

    fig.savefig(f"{OUT}/Fig_pie_matrix.png", dpi=600, facecolor="white")
    fig.savefig(f"{OUT}/Fig_pie_matrix.pdf", facecolor="white")
    plt.close(fig)
    print("saved Fig_pie_matrix |", n_r, "rows x", n_c, "cols")


if __name__ == "__main__":
    import os
    os.makedirs(OUT, exist_ok=True)
    main()
