"""Mantel test composite figure: correlation heatmap + network of Mantel results.

Layout follows the linkET / ggcor convention used by the platform card:
* lower-triangular heatmap of env-env Pearson correlation, factor names on the
  diagonal, upper triangle left blank for the curves;
* four species nodes on the right, each linked to every environmental factor,
  where width ~ |Mantel's r|, colour ~ permutation p, solid/dashed ~ sign.

Inputs are produced by scripts/mantel_env_otu.py.
"""
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Circle, PathPatch
from matplotlib.path import Path
from matplotlib.colors import LinearSegmentedColormap, Normalize
from matplotlib.lines import Line2D
from matplotlib.cm import ScalarMappable

ENV_XLSX = "data/correlation_network/Mantel test相关性检验.xlsx"
OUT = "figures/mantel"

plt.rcParams.update({
    "font.family": "Arial",
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})

DIVERGING = LinearSegmentedColormap.from_list(
    "rb", ["#2C6FBB", "#9FBFDD", "#F7F7F7", "#E4A79E", "#C0392B"])
P_COLORS = ["#B03A2E", "#E08A5F", "#BFBFBF"]      # p<0.01, <0.05, >=0.05
P_LABELS = ["$p$ < 0.01", "0.01 ≤ $p$ < 0.05", "$p$ ≥ 0.05"]
R_REFS = [0.05, 0.12, 0.20]                      # |r| reference values for legend


def lw_of(r):
    """Continuous width mapping |r| -> line width."""
    return 0.6 + 10.0 * abs(r)


def load():
    env = pd.read_excel(ENV_XLSX).set_index("Env")
    facs = list(env.columns)
    corr = pd.read_csv(f"{OUT}/env_corr_matrix.csv")
    mt = pd.read_csv(f"{OUT}/mantel_results.csv")
    groups = sorted(mt["group"].unique())

    n = len(facs)
    R = np.eye(n)
    for _, row in corr.iterrows():
        i, j = facs.index(row["factor_1"]), facs.index(row["factor_2"])
        R[i, j] = R[j, i] = row["r"]
    return facs, R, mt, groups


def bezier(p0, p2, lift=1.1):
    p1 = ((p0[0] + p2[0]) / 2, max(p0[1], p2[1]) + lift)
    return Path([p0, p1, p2], [Path.MOVETO, Path.CURVE3, Path.CURVE3])


def draw(facs, R, mt, groups, filename="Fig_mantel_heatmap_network"):
    n = len(facs)
    fig = plt.figure(figsize=(10.4, 9.6))
    ax = fig.add_axes([0.02, 0.055, 0.96, 0.925])
    ax.set_xlim(-0.55, 15.0)
    ax.set_ylim(-0.45, 12.55)
    ax.set_aspect("equal")
    ax.axis("off")

    norm = Normalize(vmin=-0.55, vmax=0.55)
    cell = 0.92

    # ---- heatmap (lower triangle) + diagonal labels
    for i in range(n):
        for j in range(i + 1):
            x, y = j + 0.5, n - i - 0.5
            if i == j:
                ax.add_patch(Rectangle((x - cell / 2, y - cell / 2), cell, cell,
                                       facecolor="white", edgecolor="#4A4A4A",
                                       linewidth=0.8, zorder=3))
                ax.text(x, y, facs[i], ha="center", va="center", fontsize=9,
                        color="#1A1A1A", zorder=4)
            else:
                ax.add_patch(Rectangle((x - cell / 2, y - cell / 2), cell, cell,
                                       facecolor=DIVERGING(norm(R[i, j])),
                                       edgecolor="white", linewidth=0.7,
                                       zorder=3))

    # ---- species nodes
    node_x = 13.55
    node_y = {g: 8.5 - k * 1.4 for k, g in enumerate(groups)}

    # ---- Mantel curves: from the diagonal cell of each factor
    for _, row in mt.iterrows():
        i = facs.index(row["factor"])
        p0 = (i + 0.55, n - i - 0.55)
        p2 = (node_x, node_y[row["group"]])
        p = row["p"]
        sig = p < 0.05
        col = (P_COLORS[0] if p < 0.01 else P_COLORS[1]) if sig else P_COLORS[2]
        ax.add_patch(PathPatch(bezier(p0, p2, lift=0.9 + 0.28 * i / n),
                               facecolor="none", edgecolor=col,
                               linewidth=lw_of(row["r"]) * (1.0 if sig else 0.55),
                               linestyle="-" if row["r"] >= 0 else (0, (4, 2.2)),
                               alpha=1.0 if sig else 0.5,
                               capstyle="round", zorder=2 if not sig else 2.5))

    # ---- node markers
    for g in groups:
        ax.add_patch(Circle((node_x, node_y[g]), 0.13, facecolor="#4A4A4A",
                            edgecolor="white", linewidth=1.0, zorder=6))
        ax.text(node_x + 0.28, node_y[g], g, ha="left", va="center",
                fontsize=9.5, color="#1A1A1A", zorder=6)

    # ---- colour bar for the heatmap
    cax = fig.add_axes([0.115, 0.048, 0.165, 0.013])
    cb = fig.colorbar(ScalarMappable(norm=norm, cmap=DIVERGING), cax=cax,
                      orientation="horizontal")
    cb.set_label("Pearson's $r$", fontsize=8.0, labelpad=2)
    cb.ax.tick_params(labelsize=7.4, length=2.5, pad=1.5)
    cb.outline.set_linewidth(0.6)

    # ---- legends inside the empty lower-right area of the axes
    w_handles = [Line2D([], [], color="#5A5A5A", linewidth=lw_of(r),
                        solid_capstyle="round", label=f"|$r$| = {r:.2f}")
                 for r in R_REFS]
    leg1 = ax.legend(w_handles, [h.get_label() for h in w_handles],
                     title="Mantel's $r$ (width)\n", loc="lower left",
                     bbox_to_anchor=(0.845, 0.150), frameon=False, fontsize=7.4,
                     title_fontsize=7.4, handlelength=2.2, labelspacing=0.55,
                     borderpad=0.0, borderaxespad=0.0)
    ax.add_artist(leg1)

    p_handles = [Line2D([], [], color=c, linewidth=2.0, label=l)
                 for c, l in zip(P_COLORS, P_LABELS)]
    ax.legend(p_handles, P_LABELS, title="Mantel's $p$ (colour)\n",
              loc="lower left", bbox_to_anchor=(0.845, 0.012), frameon=False,
              fontsize=7.4, title_fontsize=7.4, handlelength=2.2,
              labelspacing=0.55, borderpad=0.0, borderaxespad=0.0)

    fig.text(0.335, 0.038,
             "Heatmap: Pearson's $r$ between environmental factors (lower triangle).",
             ha="left", fontsize=6.9, color="#6E6E6E")
    fig.text(0.335, 0.024,
             "Curves: Mantel test of each factor against each species group "
             "($n$ = 24 samples, 9,999 permutations); solid/dashed = sign of $r$.",
             ha="left", fontsize=6.9, color="#6E6E6E")

    fig.savefig(f"{OUT}/{filename}.png", dpi=600, facecolor="white")
    fig.savefig(f"{OUT}/{filename}.pdf", facecolor="white")
    plt.close(fig)
    print("saved", filename)


if __name__ == "__main__":
    facs, R, mt, groups = load()
    draw(facs, R, mt, groups)
