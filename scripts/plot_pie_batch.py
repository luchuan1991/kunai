"""Batch matrix pie chart: one small pie per group across a 5x5 grid.

Data
----
分组 + EPI / MES / hEMT  (three slices per pie)
Each pie is labelled with its group name above and the total (n = ...) below;
the platform template hides the slice labels, so none are drawn.
"""
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Patch

XLSX = "data/charts/pie/高颜值批量矩阵饼图.xlsx"
OUT = "figures/pie_batch"
plt.rcParams.update({"font.family": "Arial", "pdf.fonttype": 42, "ps.fonttype": 42})

# column order is EPI / MES / hEMT; the template maps MES to rose and
# hEMT to sand, which is what the platform canvas shows
COLS = ["#A8C5E0", "#E88B8B", "#F5C77E"]      # blue / rose / sand
EDGE = "#9A9A9A"


def main():
    df = pd.read_excel(XLSX)
    names = df.iloc[:, 0].astype(str).tolist()
    vals = df.iloc[:, 1:].apply(pd.to_numeric, errors="coerce").fillna(0).values
    vnames = [str(c) for c in df.columns[1:]]
    n = len(names)
    totals = vals.sum(axis=1)

    ncol = int(np.ceil(np.sqrt(n)))
    nrow = int(np.ceil(n / ncol))

    fig_w, fig_h = 1.60 * ncol + 0.85, 1.60 * nrow + 0.80
    fig = plt.figure(figsize=(fig_w, fig_h))
    left, right = 0.045, 0.955
    top, bottom = 0.930, 0.030
    cw, ch = (right - left) / ncol, (top - bottom) / nrow

    for i, name in enumerate(names):
        r, c = divmod(i, ncol)
        x0 = left + c * cw
        y0 = top - (r + 1) * ch
        d_in = min(cw * fig_w, ch * fig_h) * 0.92
        aw, ah = d_in / fig_w, d_in / fig_h
        ax = fig.add_axes([x0 + (cw - aw) / 2, y0 + (ch - ah) / 2, aw, ah])

        v = vals[i]
        if v.sum() <= 0:
            ax.text(0, 0, "no data", ha="center", va="center", fontsize=7,
                    color="#999999")
        else:
            ax.pie(v, colors=COLS, startangle=90, counterclock=False, radius=1.0,
                   wedgeprops=dict(edgecolor="white", linewidth=0.9))
        # dashed outer ring, as in the template
        ax.add_patch(Circle((0, 0), 1.09, facecolor="none", edgecolor="#C4C4C4",
                            linewidth=0.7, linestyle=(0, (2.2, 2.2)), zorder=0))
        ax.text(0, 1.36, name, ha="center", va="center", fontsize=8.2,
                fontweight="bold", color="#1A1A1A")
        ax.text(0, -1.40, f"n={int(totals[i])}", ha="center", va="center",
                fontsize=7.0, color="#5A5A5A")

        ax.set_xlim(-1.45, 1.45)
        ax.set_ylim(-1.62, 1.62)
        ax.set_aspect("equal")
        ax.axis("off")

    handles = [Patch(facecolor=c, edgecolor="white", label=v)
               for c, v in zip(COLS, vnames)]
    fig.legend(handles=handles, loc="upper center", ncol=len(vnames),
               bbox_to_anchor=(0.5, 0.985), frameon=False, fontsize=8.4,
               handlelength=1.1, handleheight=1.0, columnspacing=1.8)

    fig.savefig(f"{OUT}/Fig_pie_batch.png", dpi=600, facecolor="white")
    fig.savefig(f"{OUT}/Fig_pie_batch.pdf", facecolor="white")
    plt.close(fig)
    print(f"saved | {n} pies in {nrow}x{ncol} grid | total {totals.sum():.0f}")


if __name__ == "__main__":
    import os
    os.makedirs(OUT, exist_ok=True)
    main()
