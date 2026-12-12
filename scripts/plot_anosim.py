"""ANOSIM notched boxplot: rank of Bray-Curtis distance, between vs within groups."""
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

OUT = "figures/anosim"
plt.rcParams.update({"font.family": "Arial", "pdf.fonttype": 42, "ps.fonttype": 42})

COL = {"Between": "#E8112D", "A": "#E6007E", "B": "#6A1B9A", "C": "#F57C00"}


def main():
    tab = pd.read_csv(f"{OUT}/anosim_ranks.csv")
    res = pd.read_csv(f"{OUT}/anosim_results.csv")
    R = float(res.loc[res.comparison == "ANOSIM_R", "mean_rank"].iloc[0])
    P = float(res.loc[res.comparison == "ANOSIM_R", "median_rank"].iloc[0])

    order = ["Between"] + [c for c in ["A", "B", "C"] if c in set(tab.comparison)]
    data = [tab.loc[tab.comparison == c, "rank"].values for c in order]

    fig, ax = plt.subplots(figsize=(6.0, 5.2))
    fig.subplots_adjust(left=0.115, right=0.975, top=0.88, bottom=0.12)

    bp = ax.boxplot(data, notch=True, patch_artist=True, widths=0.52,
                    whis=1.5, showfliers=False, medianprops=dict(color="white",
                                                                 linewidth=1.6),
                    whiskerprops=dict(color="#5A5A5A", linewidth=0.9),
                    capprops=dict(color="#5A5A5A", linewidth=0.9),
                    boxprops=dict(linewidth=1.0, edgecolor="#4A4A4A"))
    for patch, c in zip(bp["boxes"], order):
        patch.set_facecolor(COL[c])
        patch.set_alpha(0.95)

    # jittered raw ranks behind the boxes
    rng = np.random.default_rng(3)
    for i, vals in enumerate(data, start=1):
        ax.scatter(i + rng.uniform(-0.16, 0.16, len(vals)), vals, s=5,
                   facecolor="#3A3A3A", edgecolor="none", alpha=0.30, zorder=4)

    ax.set_xticks(range(1, len(order) + 1))
    ax.set_xticklabels(order, fontsize=10)
    ax.set_ylabel("Rank of Bray–Curtis distance", fontsize=10.5)
    ax.set_title(f"ANOSIM   $R$ = {R:.4f},  $P$ = {P:.4f}", fontsize=11.5,
                 fontweight="bold", pad=12)

    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    for sp in ("left", "bottom"):
        ax.spines[sp].set_color("#777777")
        ax.spines[sp].set_linewidth(0.9)
    ax.tick_params(labelsize=8.8, length=3, color="#777777")
    ax.grid(axis="y", color="#ECECEC", linewidth=0.7, zorder=0)
    ax.set_axisbelow(True)
    ax.set_ylim(bottom=0)

    fig.savefig(f"{OUT}/Fig_anosim_boxplot.png", dpi=600, facecolor="white")
    fig.savefig(f"{OUT}/Fig_anosim_boxplot.pdf", facecolor="white")
    plt.close(fig)
    print(f"saved Fig_anosim_boxplot | R={R:.4f} P={P:.4f}")


if __name__ == "__main__":
    main()
