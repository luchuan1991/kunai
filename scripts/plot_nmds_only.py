"""NMDS-only ordination figure: sample labels, 95% ellipses, stress annotation.

Uses the scores produced by scripts/nmds_permanova.py (identical input data);
this variant omits the PERMANOVA block because the platform card reports NMDS
only.
"""
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patheffects as pe
from matplotlib.patches import Ellipse
from matplotlib.lines import Line2D

OUT = "figures/nmds"
plt.rcParams.update({"font.family": "Arial", "pdf.fonttype": 42, "ps.fonttype": 42})

COL = {"CK": "#4E79A7", "TB": "#F28E2B", "TA": "#B07AA1"}
# label offsets cycled so that coincident points stay readable
OFF = [(11, 7), (11, -12), (-11, 9), (-11, -14), (16, 0), (-16, 0)]


def conf_ellipse(ax, x, y, color, n_std=1.96, lw=1.4):
    cov = np.cov(x, y)
    vals, vecs = np.linalg.eigh(cov)
    order = vals.argsort()[::-1]
    vals, vecs = vals[order], vecs[:, order]
    ang = np.degrees(np.arctan2(*vecs[:, 0][::-1]))
    w, h = 2 * n_std * np.sqrt(np.maximum(vals, 1e-12))
    ax.add_patch(Ellipse((x.mean(), y.mean()), w, h, angle=ang, facecolor=color,
                         edgecolor="none", alpha=0.10, zorder=2))
    ax.add_patch(Ellipse((x.mean(), y.mean()), w, h, angle=ang, facecolor="none",
                         edgecolor=color, linewidth=lw, alpha=0.95, zorder=3))
    t = np.radians(ang)
    hw, hh = w / 2, h / 2
    dx = np.hypot(hw * np.cos(t), hh * np.sin(t))
    dy = np.hypot(hw * np.sin(t), hh * np.cos(t))
    return np.array([[x.mean() - dx, y.mean() - dy], [x.mean() + dx, y.mean() + dy]])


def main():
    sc = pd.read_csv(f"{OUT}/nmds_scores.csv")
    st = pd.read_csv(f"{OUT}/permanova_results.csv").iloc[0]
    groups = [g for g in ["CK", "TB", "TA"] if g in set(sc.group)]

    fig, ax = plt.subplots(figsize=(7.6, 5.0))
    fig.subplots_adjust(left=0.105, right=0.975, top=0.90, bottom=0.145)

    ax.axhline(0, color="#DDDDDD", linewidth=0.8, zorder=0)
    ax.axvline(0, color="#DDDDDD", linewidth=0.8, zorder=0)

    ext = []
    for g in groups:
        d = sc[sc.group == g].reset_index(drop=True)
        ext.append(conf_ellipse(ax, d.NMDS1.values, d.NMDS2.values, COL[g]))
        ax.scatter(d.NMDS1, d.NMDS2, s=88, facecolor=COL[g], edgecolor="white",
                   linewidth=1.3, alpha=0.95, zorder=5)
        for i, r in d.iterrows():
            ax.annotate(r["sample"], (r.NMDS1, r.NMDS2),
                        xytext=OFF[i % len(OFF)], textcoords="offset points",
                        fontsize=6.4, color="#2A2A2A", zorder=6,
                        ha="center", va="center",
                        path_effects=[pe.withStroke(linewidth=2.2,
                                                    foreground="white")])

    ax.set_xlabel("NMDS1", fontsize=11)
    ax.set_ylabel("NMDS2", fontsize=11)
    ax.set_title("NMDS", fontsize=13.5, fontweight="bold", pad=12)
    ax.text(0.985, 0.975, f"stress = {st['stress']:.4f}", transform=ax.transAxes,
            ha="right", va="top", fontsize=8.2, color="#3A3A3A",
            bbox=dict(boxstyle="round,pad=0.28", fc="white", ec="none", alpha=0.8))

    handles = [Line2D([], [], marker="o", linestyle="none", markersize=8,
                      markerfacecolor=COL[g], markeredgecolor="white", label=g)
               for g in groups]
    ax.legend(handles=handles, title="Group", loc="upper left", frameon=False,
              fontsize=9, title_fontsize=8.6, handletextpad=0.4, borderpad=0.2,
              labelspacing=0.55)

    e = np.vstack(ext)
    x0, x1 = e[:, 0].min(), e[:, 0].max()
    y0, y1 = e[:, 1].min(), e[:, 1].max()
    px, py = (x1 - x0) * 0.10, (y1 - y0) * 0.10
    ax.set_xlim(x0 - px, x1 + px)
    ax.set_ylim(y0 - py, y1 + py)
    ax.set_aspect("equal", adjustable="box")

    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for sp in ("left", "bottom"):
        ax.spines[sp].set_color("#888888")
        ax.spines[sp].set_linewidth(0.9)
    ax.tick_params(labelsize=8.5, length=3, color="#888888")

    fig.savefig(f"{OUT}/Fig_nmds_only.png", dpi=600, facecolor="white")
    fig.savefig(f"{OUT}/Fig_nmds_only.pdf", facecolor="white")
    plt.close(fig)
    print("saved Fig_nmds_only | stress", round(float(st["stress"]), 5))


if __name__ == "__main__":
    main()
