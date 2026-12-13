"""Donut chart: share of each class with the total annotated in the hole."""
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

XLSX = "data/charts/pie/甜甜圈饼图.xlsx"
OUT = "figures/donut"
plt.rcParams.update({"font.family": "Arial", "pdf.fonttype": 42, "ps.fonttype": 42})

# palette of the platform card (A red, B sage, C ochre, D charcoal), extended if needed
PALETTE = ["#E15759", "#A3B18A", "#E8A45C", "#4D4D4D", "#7BA7BC", "#B093C4",
           "#D9C358", "#8C6D5A"]


def main():
    df = pd.read_excel(XLSX)
    labels = df.iloc[:, 0].astype(str).tolist()
    vals = df.iloc[:, 1].astype(float).values
    total = vals.sum()
    pct = 100 * vals / total
    colors = [PALETTE[i % len(PALETTE)] for i in range(len(vals))]

    fig, ax = plt.subplots(figsize=(6.5, 4.4))
    fig.subplots_adjust(left=0.01, right=0.565, top=0.95, bottom=0.05)

    wedges, _ = ax.pie(vals, colors=colors, startangle=90, counterclock=False,
                       radius=0.92,
                       wedgeprops=dict(width=0.38, edgecolor="white",
                                       linewidth=2.0, joinstyle="round"))

    # external labels: class on the first line, value and share on the second
    for w, lab, v, p in zip(wedges, labels, vals, pct):
        ang = np.deg2rad((w.theta1 + w.theta2) / 2)
        x, y = np.cos(ang), np.sin(ang)
        ha = "left" if x >= 0 else "right"
        ax.annotate(f"{lab}\n{v:.0f}  ({p:.1f}%)",
                    xy=(x * 0.98, y * 0.98), xytext=(x * 1.30, y * 1.30),
                    ha=ha, va="center", fontsize=9.5, color="#2A2A2A",
                    arrowprops=dict(arrowstyle="-", color="#BBBBBB",
                                    linewidth=0.8, shrinkA=0, shrinkB=2),
                    linespacing=1.5)

    # total in the hole
    ax.text(0, 0.06, f"{total:.0f}", ha="center", va="center", fontsize=26,
            fontweight="bold", color="#1A1A1A")
    ax.text(0, -0.20, "total", ha="center", va="center", fontsize=9.5,
            color="#6A6A6A")

    ax.set_xlim(-1.95, 1.95)
    ax.set_ylim(-1.72, 1.72)
    ax.set_aspect("equal")
    ax.axis("off")

    handles = [Patch(facecolor=c, edgecolor="white",
                     label=f"{l}  ({p:.1f}%)")
               for c, l, p in zip(colors, labels, pct)]
    leg = fig.legend(handles=handles, loc="center left", bbox_to_anchor=(0.605, 0.50),
                     frameon=False, fontsize=9, handlelength=1.1,
                     handleheight=1.0, labelspacing=0.85, borderpad=0.2,
                     title="group")
    leg.get_title().set_fontsize(9.5)
    leg.get_title().set_fontweight("bold")

    fig.savefig(f"{OUT}/Fig_donut.png", dpi=600, facecolor="white")
    fig.savefig(f"{OUT}/Fig_donut.pdf", facecolor="white")
    plt.close(fig)
    print(f"saved Fig_donut | n={len(vals)}, total={total:.0f}")
    for l, v, p in zip(labels, vals, pct):
        print(f"  {l}: {v:.0f}  {p:.1f}%")


if __name__ == "__main__":
    import os
    os.makedirs(OUT, exist_ok=True)
    main()
