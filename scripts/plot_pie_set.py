"""Set of pies (集合饼图): one small pie per row, name above, shares labelled inside."""
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

XLSX = "data/charts/pie/集合饼图.xlsx"
OUT = "figures/pie_set"
plt.rcParams.update({"font.family": "Arial", "pdf.fonttype": 42, "ps.fonttype": 42})

COLS = ["#F2B8C6", "#8B7FC7"]          # restored / not restored
EDGE = "#FFFFFF"


def main():
    df = pd.read_excel(XLSX)
    names = df.iloc[:, 0].astype(str).tolist()
    vals = df.iloc[:, 1:3].apply(pd.to_numeric, errors="coerce").fillna(0).values
    vnames = [str(c) for c in df.columns[1:3]]
    n = len(names)

    fig_w, fig_h = 1.22 * n + 1.75, 2.15
    fig = plt.figure(figsize=(fig_w, fig_h))
    left, right = 0.025, 0.845
    cw = (right - left) / n

    for i, name in enumerate(names):
        x0 = left + i * cw
        d_in = min(cw * fig_w, fig_h * 0.78) * 0.94
        aw, ah = d_in / fig_w, d_in / fig_h
        ax = fig.add_axes([x0 + (cw - aw) / 2, (1 - ah) / 2 - 0.01, aw, ah])

        v = vals[i]
        wedges, _ = ax.pie(v, colors=COLS, startangle=90, counterclock=False,
                           radius=1.0,
                           wedgeprops=dict(edgecolor=EDGE, linewidth=1.1))
        total = v.sum()
        for w, val in zip(wedges, v):
            pct = 100 * val / total if total else 0
            ang = np.deg2rad((w.theta1 + w.theta2) / 2)
            r = 0.62 if pct >= 25 else 0.72
            ax.text(r * np.cos(ang), r * np.sin(ang), f"{pct:.0f}%",
                    ha="center", va="center", color="white",
                    fontsize=8.2 if pct >= 15 else 6.6, fontweight="bold")

        ax.text(0, 1.36, name, ha="center", va="bottom", fontsize=8.8,
                color="#1A1A1A")
        ax.set_xlim(-1.55, 1.55)
        ax.set_ylim(-1.26, 1.56)
        ax.set_aspect("equal")
        ax.axis("off")

    handles = [Patch(facecolor=c, edgecolor="white", label=v)
               for c, v in zip(COLS, vnames)]
    fig.legend(handles=handles, loc="center left", bbox_to_anchor=(0.852, 0.50),
               frameon=False, fontsize=8.2, handlelength=1.0, handleheight=1.0,
               labelspacing=0.8, borderpad=0.1)

    fig.savefig(f"{OUT}/Fig_pie_set.png", dpi=600, facecolor="white")
    fig.savefig(f"{OUT}/Fig_pie_set.pdf", facecolor="white")
    plt.close(fig)
    print(f"saved | {n} pies")


if __name__ == "__main__":
    import os
    os.makedirs(OUT, exist_ok=True)
    main()
