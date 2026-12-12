"""Distance-decay figure: community dissimilarity vs geographic / environmental distance.

Two panels, each with the 276 sample pairs, an OLS fit and its 95% confidence
band, mirroring the platform layout. Mantel results are added because the pairs
are not independent observations.

Reads figures/distdecay/decay_stats.csv produced by scripts/distdecay.py.
"""
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter
from scipy import stats

OUT = "figures/distdecay"
plt.rcParams.update({"font.family": "Arial", "pdf.fonttype": 42, "ps.fonttype": 42})

TEAL, PURPLE = "#2E8B94", "#7B2D8E"


def fit_and_band(x, y):
    res = stats.linregress(x, y)
    n = len(x)
    xbar = x.mean()
    sxx = ((x - xbar) ** 2).sum()
    resid = y - (res.intercept + res.slope * x)
    s = np.sqrt((resid ** 2).sum() / (n - 2))
    xg = np.linspace(x.min(), x.max(), 200)
    yg = res.intercept + res.slope * xg
    se = s * np.sqrt(1 / n + (xg - xbar) ** 2 / sxx)
    t = stats.t.ppf(0.975, n - 2)
    return xg, yg, yg - t * se, yg + t * se, res


def panel(ax, x, y, xlabel, color, title, mantel, xunit_km=True):
    ax.scatter(x, y, s=34, facecolor=color, edgecolor="white", linewidth=0.7,
               alpha=0.85, zorder=3)
    xg, yg, lo, hi, res = fit_and_band(x, y)
    ax.fill_between(xg, lo, hi, color=color, alpha=0.22, linewidth=0, zorder=2)
    ax.plot(xg, yg, color=color, linewidth=1.8, zorder=4)

    ax.set_xlabel(xlabel, fontsize=9.5, labelpad=4)
    ax.set_ylabel("Bray–Curtis dissimilarity", fontsize=9.5, labelpad=4)
    ax.set_title(title, fontsize=12, fontweight="bold", pad=18)
    ax.text(0.5, 1.015, f"$R^2$ = {res.rvalue**2:.3f}   $P$ = {res.pvalue:.3f}",
            transform=ax.transAxes, ha="center", va="bottom", fontsize=8.8,
            color="#555555")
    ax.text(0.975, 0.965,
            f"Mantel $r$ = {mantel[0]:.3f}, $p$ = {mantel[1]:.3f}",
            transform=ax.transAxes, ha="right", va="top", fontsize=7.8,
            color="#777777")

    ax.set_ylim(0.14, 0.56)
    ax.tick_params(labelsize=8.2, length=3, color="#888888")
    if xunit_km:
        ax.xaxis.set_major_formatter(FuncFormatter(lambda v, p: f"{v:,.0f}"))
    ax.tick_params(axis="x", labelrotation=0)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for sp in ("left", "bottom"):
        ax.spines[sp].set_color("#888888")
        ax.spines[sp].set_linewidth(0.8)
    ax.grid(axis="y", color="#E8E8E8", linewidth=0.6, zorder=0)
    ax.set_axisbelow(True)


def main():
    pairs = pd.read_csv(f"{OUT}/pairwise_distances.csv")
    st = pd.read_csv(f"{OUT}/decay_stats.csv").set_index("model")

    fig, axes = plt.subplots(1, 2, figsize=(10.6, 4.9))
    fig.subplots_adjust(left=0.075, right=0.985, top=0.845, bottom=0.155, wspace=0.28)

    geo = st.loc["Geographic"]
    env = st.loc["Environmental"]

    panel(axes[0], pairs.geo_km.values, pairs.bray_curtis.values,
          "Geographic distance (km)", TEAL, "Geographic Model",
          (geo.mantel_r, geo.mantel_p))
    panel(axes[1], pairs.env_dist.values, pairs.bray_curtis.values,
          "Environmental distance (Euclidean)", PURPLE, "Environmental Model",
          (env.mantel_r, env.mantel_p), xunit_km=False)

    fig.text(0.075, 0.028,
             "n = 24 samples, 276 sample pairs. Lines are OLS fits with 95% "
             "confidence bands; Mantel tests (Spearman, 9,999 permutations) "
             "account for the non-independence of pairwise distances.",
             ha="left", fontsize=7.4, color="#6E6E6E")

    fig.savefig(f"{OUT}/Fig_distance_decay.png", dpi=600, facecolor="white")
    fig.savefig(f"{OUT}/Fig_distance_decay.pdf", facecolor="white")
    plt.close(fig)
    print("saved Fig_distance_decay")


if __name__ == "__main__":
    main()
