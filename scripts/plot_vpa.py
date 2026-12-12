"""VPA figure: 3-circle Venn (schematic size) + bar panel of exact fractions.

Circle radii are fixed: with adjusted R^2 of a few percent, area-proportional
circles would be invisible. Exact values are printed in every region and in the
bar panel, so circle size carries no quantitative meaning.

Reads figures/vpa/vpa_fractions.csv produced by scripts/vpa_env_otu.py.
"""
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle
from matplotlib.lines import Line2D

OUT = "figures/vpa"
plt.rcParams.update({"font.family": "Arial", "pdf.fonttype": 42, "ps.fonttype": 42})

SETS = ["Macronutrients", "Micro/Trace", "pH"]
SHORT = {"Macronutrients": "Macronutrients", "Micro/Trace": "Micro/Trace", "pH": "pH"}
COLORS = {"Macronutrients": "#8FB98F", "Micro/Trace": "#E8C766", "pH": "#B39BC8"}
EDGE = {"Macronutrients": "#4E7A4E", "Micro/Trace": "#B08A2E", "pH": "#7E6795"}

# centres of an equilateral arrangement, radius 1, centre distance 2
# centre distance 1.2 R -> well separated seven regions
CENTRES = {"Macronutrients": (0.0, 0.693),
           "Micro/Trace": (-0.6, -0.3465),
           "pH": (0.6, -0.3465)}
LABEL_POS = [
    ("Macronutrients", (0.0, 1.93), "center"),
    ("Micro/Trace", (-0.6, -1.58), "center"),
    ("pH", (0.6, -1.58), "center"),
]


def load():
    t = pd.read_csv(f"{OUT}/vpa_fractions.csv")
    d = {r["partition"]: r["value"] for _, r in t.iterrows()}
    resid = d.pop("Residual")
    return d, resid


def fmt(v):
    return f"{v:.3f}" if v >= 0 else f"({v:.3f})".replace("(", "\u2212").replace(")", "")


def draw_venn(ax, d, resid):
    for s in SETS:
        ax.add_patch(Circle(CENTRES[s], 1.0, facecolor=COLORS[s], alpha=0.55,
                            edgecolor=EDGE[s], linewidth=1.6, zorder=2))
    for s, (x, y), ha in LABEL_POS:
        ax.text(x, y, s, ha=ha, va="center", fontsize=10.5,
                color=EDGE[s], fontweight="bold", zorder=5)

    vals = [
        ("Macronutrients", (0.0, 1.28), d["Macronutrients"]),
        ("Micro/Trace", (-1.12, -0.55), d["Micro/Trace"]),
        ("pH", (1.12, -0.55), d["pH"]),
        ("Macronutrients+Micro/Trace", (-0.45, 0.34), d["Macronutrients+Micro/Trace"]),
        ("Macronutrients+pH", (0.45, 0.34), d["Macronutrients+pH"]),
        ("Micro/Trace+pH", (0.0, -0.76), d["Micro/Trace+pH"]),
        ("Macronutrients+Micro/Trace+pH", (0.0, 0.0),
         d["Macronutrients+Micro/Trace+pH"]),
    ]
    for _, (x, y), v in vals:
        ax.text(x, y, f"{v:+.3f}", ha="center", va="center", fontsize=9.2,
                color="#222222" if v >= 0 else "#8A8A8A", zorder=6,
                bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none",
                          alpha=0.58))

    ax.text(0, -1.90, f"Residuals = {resid:.3f}", ha="center", va="center",
            fontsize=10.5, color="#333333")
    ax.set_xlim(-1.85, 1.85)
    ax.set_ylim(-2.10, 2.12)
    ax.set_aspect("equal")
    ax.axis("off")


def draw_bars(ax, d):
    order = [k for k in ["Macronutrients", "Micro/Trace", "pH",
                         "Macronutrients+Micro/Trace", "Macronutrients+pH",
                         "Micro/Trace+pH", "Macronutrients+Micro/Trace+pH"]]
    pretty = {"Macronutrients": "Macro only", "Micro/Trace": "Micro only",
              "pH": "pH only",
              "Macronutrients+Micro/Trace": "Macro ∩ Micro",
              "Macronutrients+pH": "Macro ∩ pH",
              "Micro/Trace+pH": "Micro ∩ pH",
              "Macronutrients+Micro/Trace+pH": "Macro ∩ Micro ∩ pH"}
    y = np.arange(len(order))[::-1]
    colors = [COLORS["Macronutrients"]] * 1 + [COLORS["Micro/Trace"]] + \
             [COLORS["pH"]] + [COLORS["Macronutrients"]] * 2 + \
             [COLORS["pH"]] + ["#9A9A9A"]
    vals = [d[k] for k in order]
    ax.barh(y, vals, height=0.62, color=colors, edgecolor="#555555",
            linewidth=0.6, alpha=0.9)
    ax.axvline(0, color="#333333", linewidth=0.9)
    for yi, v in zip(y, vals):
        ha = "left" if v >= 0 else "right"
        off = 0.0012 if v >= 0 else -0.0012
        ax.text(v + off, yi, f"{v:+.3f}", ha=ha, va="center", fontsize=8.6,
                color="#222222")
    ax.set_yticks(y)
    ax.set_yticklabels([pretty[k] for k in order], fontsize=8.8)
    ax.set_xlabel("Adjusted $R^2$ fraction", fontsize=9)
    ax.set_xlim(-0.045, 0.045)
    ax.tick_params(axis="x", labelsize=8)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.spines["left"].set_color("#888888")
    ax.spines["bottom"].set_color("#888888")


def main():
    d, resid = load()
    fig = plt.figure(figsize=(8.2, 10.4))
    ax1 = fig.add_axes([0.06, 0.375, 0.88, 0.585])
    ax2 = fig.add_axes([0.295, 0.050, 0.60, 0.212])

    draw_venn(ax1, d, resid)
    draw_bars(ax2, d)

    fig.text(0.06, 0.345,
             "Variance partitioning of OTU composition "
             "(Hellinger-transformed, RDA, adjusted $R^2$; $n$ = 24).",
             ha="left", fontsize=8.8, color="#333333")
    fig.text(0.06, 0.322,
             "Circle size is schematic; exact values are printed in each region "
             "and below. Negative fractions arise from the",
             ha="left", fontsize=7.8, color="#6E6E6E")
    fig.text(0.06, 0.305,
             "adjustment for the number of predictors.",
             ha="left", fontsize=7.8, color="#6E6E6E")

    fig.savefig(f"{OUT}/Fig_vpa_venn.png", dpi=600, facecolor="white")
    fig.savefig(f"{OUT}/Fig_vpa_venn.pdf", facecolor="white")
    plt.close(fig)
    print("saved Fig_vpa_venn")


if __name__ == "__main__":
    main()
