"""Flower (petal) Venn diagram for OTU co-occurrence across groups.

Design
------
centre circle : OTUs present in ALL groups (core)
each petal    : concentric bands, inner -> outer
                shared with (g-2) other groups, ..., shared with 1 other group,
                then OTUs unique to that group

Presence is defined as abundance > threshold. The number of groups is
auto-detected, so the script re-runs unchanged once another column
(e.g. A-5_tags) is appended to the workbook.

Outputs
-------
Fig_flower_venn_OTU                main figure, threshold > 10
FigS1_flower_venn_th0              supplementary, threshold > 0
FigS1_threshold_comparison         supplementary, side-by-side comparison
OTU_shared_summary_th{0,10}.csv    data tables
"""
import re

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon, Circle
from matplotlib.lines import Line2D
from matplotlib.colors import LinearSegmentedColormap, to_rgb

XLSX = "data/venn/花瓣韦恩图.xlsx"
OUT = "figures/flower_plot"
TH_MAIN = 10          # abundance cut-off of the main figure
TH_SUPP = 0           # cut-off of the supplementary comparison

plt.rcParams.update({
    "font.family": "Arial",
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})

CMAP = LinearSegmentedColormap.from_list(
    "flower", ["#1F5F63", "#3E9187", "#7FB56B", "#CBD06A"])
NEUTRAL = "#EBEBE3"      # band whose count is 0

R0 = 1.00                # centre circle radius
L_MIN, L_MAX = 0.62, 0.92
POWER = 0.72
MIN_FRAC = 0.11


# ---------------------------------------------------------------- data
def load(path=XLSX):
    df = pd.read_excel(path)
    groups = [c for c in df.columns if c != "OTU"]
    # flag skipped sample numbers, e.g. A-1..A-4 + A-6 with no A-5
    nums = sorted(int(m.group(1)) for g in groups
                  if (m := re.search(r"(\d+)", g)))
    if nums:
        missing = sorted(set(range(nums[0], nums[-1] + 1)) - set(nums))
        if missing:
            print(f"[warn] group numbering skips {missing} -> "
                  f"sample missing, or excluded at QC; add the column and "
                  f"re-run to include it.")
    return df, groups


def compute(df, groups, th):
    """Presence table, presence counts, core size and layered statistics."""
    pres = df[groups] > th
    n_present = pres.sum(axis=1)
    core = int((n_present == len(groups)).sum())
    rows = []
    for g in groups:
        others = [c for c in groups if c != g]
        k = pres[others].sum(axis=1)
        rec = {"group": g, "total": int(pres[g].sum())}
        for lvl in range(len(groups)):
            rec[f"shared_{lvl}"] = int((pres[g] & (k == lvl)).sum())
        rows.append(rec)
    return pres, n_present, core, pd.DataFrame(rows)


def ink(bg):
    """Dark or light text depending on the luminance of the band colour."""
    rgb = np.array(to_rgb(bg))
    lum = 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]
    return "#1A1A1A" if lum > 0.58 else "white"


# ------------------------------------------------------------- geometry
def edge(cth, width, r0, r1, u, n=180):
    """Silhouette of the sub-band at normalised radius u (0 = root, 1 = tip)."""
    t = np.linspace(-1, 1, n)
    th = cth + t * width / 2
    f = np.cos(t * np.pi / 2) ** POWER
    r = r0 + (r1 - r0) * u * f
    return np.column_stack([r * np.cos(th), r * np.sin(th)])


def band(cth, width, r0, r1, ua, ub):
    return np.vstack([edge(cth, width, r0, r1, ub),
                      edge(cth, width, r0, r1, ua)[::-1]])


# ---------------------------------------------------------------- panel
def draw_flower(ax, stat, core, fs=1.0, legend=False):
    """Render one flower on ax; fs scales fonts and label margins."""
    n_grp = len(stat)
    n_lev = n_grp - 1                        # core level is the centre circle
    colors = [CMAP(i / max(n_lev - 1, 1)) for i in range(n_lev)]
    petal_w = 2 * np.pi / n_grp * 0.88
    start = np.pi / 2

    totals = stat["total"].values.astype(float)
    lengths = L_MIN + (L_MAX - L_MIN) * (totals - totals.min()) / max(
        np.ptp(totals), 1e-9)

    for i, row in stat.iterrows():
        cth = start - i * 2 * np.pi / n_grp
        L = lengths[i]
        counts = [row[f"shared_{lvl}"] for lvl in range(n_grp - 2, -1, -1)]
        n = np.array(counts, dtype=float)

        w = np.sqrt(n)
        free = 1 - MIN_FRAC * len(n)
        w = MIN_FRAC + free * w / w.sum()

        u = 0.0
        for j, c in enumerate(n):
            ua, ub = u, u + w[j]
            u = ub
            face = colors[j] if c > 0 else NEUTRAL
            ax.add_patch(Polygon(band(cth, petal_w, R0, R0 + L, ua, ub),
                                 closed=True, facecolor=face,
                                 edgecolor="white", linewidth=0.9, zorder=3))
            r_lab = R0 + L * (ua + ub) / 2
            ax.text(r_lab * np.cos(cth), r_lab * np.sin(cth), f"{int(c)}",
                    ha="center", va="center",
                    fontsize=(8.8 if c > 0 else 7.4) * fs,
                    color=ink(face) if c > 0 else "#B0B0B0",
                    fontweight="bold" if c > 0 else "normal", zorder=5)

        # group label, kept horizontal for legibility
        r_txt = R0 + L + 0.26
        x, y = r_txt * np.cos(cth), r_txt * np.sin(cth)
        if np.cos(cth) > 0.25:
            ha = "left"
        elif np.cos(cth) < -0.25:
            ha = "right"
        else:
            ha = "center"
        ax.text(x, y, row["group"].replace("_tags", ""), ha=ha, va="center",
                fontsize=11.5 * fs, color="#1A1A1A", zorder=6)
        ax.text(x, y - 0.16, f"n = {int(row['total'])}", ha=ha, va="center",
                fontsize=8.6 * fs, color="#6B6B6B", zorder=6)

    # centre circle --------------------------------------------------
    ax.add_patch(Circle((0, 0), R0, facecolor="#F6F6F0",
                        edgecolor="#1F5F63", linewidth=1.6, zorder=4))
    ax.text(0, 0.12, f"{core}", ha="center", va="center",
            fontsize=28 * fs, color="#123F42", fontweight="bold", zorder=5)
    ax.text(0, -0.26, f"core OTUs\n(all {n_grp} groups)", ha="center",
            va="center", fontsize=8.4 * fs, color="#4A4A4A", zorder=5,
            linespacing=1.4)

    lim = R0 + L_MAX + 0.62
    ax.set_xlim(-lim, lim)
    ax.set_ylim(-lim, lim)
    ax.set_aspect("equal")
    ax.axis("off")

    if not legend:
        return None

    labels = [f"Shared with {k} other group" + ("s" if k > 1 else "")
              for k in range(n_lev - 1, 0, -1)] + ["Unique to group"]
    handles = [Line2D([], [], marker="s", linestyle="none", markersize=9,
                      markerfacecolor=c, markeredgecolor="none", label=l)
               for c, l in zip(colors, labels)]
    handles.append(Line2D([], [], marker="o", linestyle="none", markersize=9,
                          markerfacecolor="#F6F6F0", markeredgecolor="#1F5F63",
                          label=f"Core ({n_grp}/{n_grp} groups)"))
    return handles


# --------------------------------------------------------------- figures
def single(th, filename, df, groups):
    pres, n_present, core, stat = compute(df, groups, th)
    fig = plt.figure(figsize=(8.4, 9.2))
    ax = fig.add_axes([0.015, 0.115, 0.97, 0.87])
    handles = draw_flower(ax, stat, core, fs=1.0, legend=True)
    fig.legend(handles=handles, loc="lower center", ncol=3, frameon=False,
               fontsize=8.6, bbox_to_anchor=(0.5, 0.062),
               handletextpad=0.5, columnspacing=2.0, labelspacing=0.9)
    fig.text(0.5, 0.028,
             f"Presence defined as relative abundance > {th}; "
             f"{len(df)} OTUs screened, {int((n_present > 0).sum())} retained.",
             ha="center", fontsize=7.6, color="#777777")
    fig.savefig(f"{OUT}/{filename}.png", dpi=600, facecolor="white")
    fig.savefig(f"{OUT}/{filename}.pdf", facecolor="white")
    plt.close(fig)
    return stat, core, int((n_present > 0).sum())


def comparison(df, groups, ths=(0, 10), filename="FigS1_threshold_comparison"):
    fig = plt.figure(figsize=(13.6, 7.6))
    axes = [fig.add_axes([0.01, 0.135, 0.48, 0.79]),
            fig.add_axes([0.51, 0.135, 0.48, 0.79])]
    handles = None
    for ax, th in zip(axes, ths):
        pres, n_present, core, stat = compute(df, groups, th)
        kept = int((n_present > 0).sum())
        if handles is None:
            handles = draw_flower(ax, stat, core, fs=0.82, legend=True)
        else:
            draw_flower(ax, stat, core, fs=0.82)
        top = R0 + L_MAX + 0.62
        ax.text(0, top - 0.10, f"Abundance > {th}", ha="center", va="center",
                fontsize=13, fontweight="bold", color="#123F42")
        ax.text(0, top - 0.30,
                f"core {core} / {kept} retained OTUs ({100 * core / kept:.1f}%)",
                ha="center", va="center", fontsize=9.4, color="#5A5A5A")

    fig.legend(handles=handles, loc="lower center", ncol=5, frameon=False,
               fontsize=9.0, bbox_to_anchor=(0.5, 0.038),
               handletextpad=0.5, columnspacing=1.8)
    fig.text(0.5, 0.010,
             "Supplementary Figure S1. Sensitivity of the OTU sharing structure "
             "to the abundance cut-off.", ha="center", fontsize=9,
             color="#444444", style="italic")
    fig.savefig(f"{OUT}/{filename}.png", dpi=600, facecolor="white")
    fig.savefig(f"{OUT}/{filename}.pdf", facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    df, groups = load()
    print(f"groups ({len(groups)}): {groups}")

    stat, core, kept = single(TH_MAIN, "Fig_flower_venn_OTU", df, groups)
    stat.to_csv(f"{OUT}/OTU_shared_summary_th{TH_MAIN}.csv", index=False,
                encoding="utf-8-sig")
    print(f"\n--- threshold > {TH_MAIN} : core={core}, retained={kept}")
    print(stat.to_string(index=False))

    stat0, core0, kept0 = single(TH_SUPP, "FigS1_flower_venn_th0", df, groups)
    stat0.to_csv(f"{OUT}/OTU_shared_summary_th{TH_SUPP}.csv", index=False,
                 encoding="utf-8-sig")
    print(f"\n--- threshold > {TH_SUPP} : core={core0}, retained={kept0}")
    print(stat0.to_string(index=False))

    comparison(df, groups, (TH_SUPP, TH_MAIN))
    print("\nsaved to", OUT)
