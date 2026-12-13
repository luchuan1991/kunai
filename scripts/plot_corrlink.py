"""Correlation link heatmap: OTU x environment heatmap + links to other factors.

Data tables
-----------
table 1  env factors   24 samples x 12 factors
table 2  OTU abundance 25 OTUs x 24 samples
table 3  other factors 24 samples x 2 factors (Factor1, Factor2)

Statistics: Spearman correlation (platform default), two-sided p.
Heatmap cells carry the coefficient as colour plus significance stars.
Links run from each OTU row to the Factor1 / Factor2 nodes; width ~ |r|,
colour ~ sign, opacity ~ significance.

Outputs
-------
figures/corrlink/otu_env_corr.csv
figures/corrlink/otu_factor_corr.csv
"""
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Circle, PathPatch
from matplotlib.path import Path
from matplotlib.colors import LinearSegmentedColormap, Normalize, to_rgb
from matplotlib.lines import Line2D
from matplotlib.cm import ScalarMappable
from scipy.stats import spearmanr

ENV_XLSX = "data/correlation_network/相关性连线热图.xlsx"
OTU_XLSX = "data/correlation_network/相关性连线热图 (1).xlsx"
FAC_XLSX = "data/correlation_network/相关性连线热图 (2).xlsx"
OUT = "figures/corrlink"

plt.rcParams.update({"font.family": "Arial", "pdf.fonttype": 42, "ps.fonttype": 42})

DIVERGING = LinearSegmentedColormap.from_list(
    "rb", ["#2C6FBB", "#9FBFDD", "#F7F7F7", "#E4A79E", "#C0392B"])
POS, NEG = "#C0392B", "#2C6FBB"


def ink(bg):
    """Dark or light glyphs depending on the luminance of the cell colour."""
    rgb = np.array(to_rgb(bg))
    lum = 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]
    return "#1A1A1A" if lum > 0.62 else "white"


def stars(p):
    return "***" if p < 0.001 else "**" if p < 0.01 else "*" if p < 0.05 else ""


def compute():
    env = pd.read_excel(ENV_XLSX).set_index("Env")
    otu = pd.read_excel(OTU_XLSX).set_index("OTU_id")
    fac = pd.read_excel(FAC_XLSX).set_index("sampleID")
    assert list(env.index) == list(otu.columns) == list(fac.index)

    facs, otus = list(env.columns), list(otu.index)
    n_o, n_e = len(otus), len(facs)

    R_env = np.zeros((n_o, n_e))
    P_env = np.ones((n_o, n_e))
    rec = []
    for i, o in enumerate(otus):
        for j, e in enumerate(facs):
            r, p = spearmanr(otu.loc[o], env[e])
            R_env[i, j], P_env[i, j] = r, p
            rec.append({"OTU": o, "factor": e, "r": r, "p": p, "sig": stars(p)})
    env_tab = pd.DataFrame(rec)
    env_tab.to_csv(f"{OUT}/otu_env_corr.csv", index=False, encoding="utf-8-sig")

    fnames = list(fac.columns)
    R_fac = np.zeros((n_o, len(fnames)))
    P_fac = np.ones((n_o, len(fnames)))
    rec = []
    for i, o in enumerate(otus):
        for k, f in enumerate(fnames):
            r, p = spearmanr(otu.loc[o], fac[f])
            R_fac[i, k], P_fac[i, k] = r, p
            rec.append({"OTU": o, "factor": f, "r": r, "p": p, "sig": stars(p)})
    fac_tab = pd.DataFrame(rec)
    fac_tab.to_csv(f"{OUT}/otu_factor_corr.csv", index=False, encoding="utf-8-sig")

    print(f"OTU x env   : {n_o*n_e} tests, p<0.05 = {(P_env < .05).sum()} "
          f"(expect {n_o*n_e*.05:.1f}), max |r| = {np.abs(R_env).max():.3f}")
    print(f"OTU x factor: {n_o*len(fnames)} tests, p<0.05 = {(P_fac < .05).sum()} "
          f"(expect {n_o*len(fnames)*.05:.1f}), max |r| = {np.abs(R_fac).max():.3f}")
    return env, otu, fac, R_env, P_env, R_fac, P_fac


def bezier(p0, p2, bend=0.18):
    mx, my = (p0[0] + p2[0]) / 2, (p0[1] + p2[1]) / 2
    dy = p2[1] - p0[1]
    p1 = (mx - bend * dy, my + bend * (p2[0] - p0[0]))
    return Path([p0, p1, p2], [Path.MOVETO, Path.CURVE3, Path.CURVE3])


def draw(env, otu, fac, R_env, P_env, R_fac, P_fac):
    facs, otus = list(env.columns), list(otu.index)
    fnames = list(fac.columns)
    n_o, n_e = len(otus), len(facs)

    fig = plt.figure(figsize=(9.2, 11.6))
    ax = fig.add_axes([0.10, 0.150, 0.86, 0.815])
    ax.set_xlim(-2.6, 19.6)
    ax.set_ylim(-1.7, 25.3)
    ax.set_aspect("equal")
    ax.axis("off")

    norm = Normalize(vmin=-0.65, vmax=0.65)

    # ---- heatmap
    for i in range(n_o):
        y = n_o - i - 0.5
        for j in range(n_e):
            ax.add_patch(Rectangle((j + 0.03, y - 0.47), 0.94, 0.94,
                                   facecolor=DIVERGING(norm(R_env[i, j])),
                                   edgecolor="white", linewidth=0.6, zorder=3))
            s = stars(P_env[i, j])
            if s:
                ax.text(j + 0.5, y, s, ha="center", va="center", fontsize=8.0,
                        color=ink(DIVERGING(norm(R_env[i, j]))),
                        fontweight="bold", zorder=4)

    # ---- row labels (OTU)
    for i, o in enumerate(otus):
        ax.text(-0.22, n_o - i - 0.5, o, ha="right", va="center", fontsize=6.6,
                color="#333333")

    # ---- column labels (env), rotated under the heatmap
    for j, e in enumerate(facs):
        ax.text(j + 0.5, -0.55, e, ha="right", va="top", fontsize=8,
                rotation=45, rotation_mode="anchor", color="#1A1A1A")

    # ---- nodes
    node = {"Factor1": (16.4, 18.2), "Factor2": (16.4, 8.0)}
    for f in fnames:
        ax.add_patch(Circle(node[f], 0.28, facecolor="#5A5A5A",
                            edgecolor="white", linewidth=1.0, zorder=7))
        ax.text(node[f][0] + 0.5, node[f][1], f, ha="left", va="center",
                fontsize=9.5, color="#1A1A1A", zorder=7)

    # ---- links
    for i in range(n_o):
        y0 = n_o - i - 0.5
        for k, f in enumerate(fnames):
            r, p = R_fac[i, k], P_fac[i, k]
            sig = p < 0.05
            ax.add_patch(PathPatch(
                bezier((11.98, y0), node[f]),
                facecolor="none", edgecolor=POS if r >= 0 else NEG,
                linewidth=0.35 + 3.4 * abs(r),
                alpha=0.85 if sig else 0.30, zorder=2, capstyle="round"))

    # ---- colour bar
    cax = fig.add_axes([0.105, 0.080, 0.175, 0.012])
    cb = fig.colorbar(ScalarMappable(norm=norm, cmap=DIVERGING), cax=cax,
                      orientation="horizontal")
    cb.set_label("Spearman's $r$", fontsize=8.4, labelpad=2)
    cb.ax.tick_params(labelsize=7.4, length=2.5, pad=1.5)
    cb.outline.set_linewidth(0.6)

    # ---- legends
    w_handles = [Line2D([], [], color="#5A5A5A", linewidth=0.35 + 3.4 * a,
                        solid_capstyle="round", label=f"|$r$| = {a:.1f}")
                 for a in (0.2, 0.4, 0.6)]
    fig.legend(w_handles, [h.get_label() for h in w_handles],
               title="link width: $|r|$ (OTU vs factor)", loc="lower left",
               bbox_to_anchor=(0.395, 0.040), frameon=False, fontsize=7.4,
               title_fontsize=7.4, handlelength=2.2, labelspacing=0.45,
               borderpad=0.0, borderaxespad=0.0)

    s_handles = [Line2D([], [], color=POS, linewidth=1.6, label="$r$ > 0"),
                 Line2D([], [], color=NEG, linewidth=1.6, label="$r$ < 0"),
                 Line2D([], [], color="#5A5A5A", linewidth=1.6, alpha=0.35,
                        label="$p$ ≥ 0.05")]
    fig.legend(s_handles, ["$r$ > 0", "$r$ < 0", "$p$ ≥ 0.05 (faded)"],
               title="link colour: sign / significance", loc="lower left",
               bbox_to_anchor=(0.625, 0.040), frameon=False, fontsize=7.4,
               title_fontsize=7.4, handlelength=2.2, labelspacing=0.45,
               borderpad=0.0, borderaxespad=0.0)

    fig.text(0.105, 0.032,
             "Heatmap: Spearman's $r$ between 25 OTUs and 12 environmental factors "
             "($*p$ < 0.05, $**p$ < 0.01, $***p$ < 0.001, uncorrected).",
             ha="left", fontsize=7.0, color="#6E6E6E")
    fig.text(0.105, 0.015,
             "Links: OTU vs the two non-environmental factors; width $\\propto |r|$; "
             "faded links have $p$ ≥ 0.05 (0 of 50 links reach $p$ < 0.05).",
             ha="left", fontsize=7.0, color="#6E6E6E")

    fig.savefig(f"{OUT}/Fig_corrlink_heatmap.png", dpi=600, facecolor="white")
    fig.savefig(f"{OUT}/Fig_corrlink_heatmap.pdf", facecolor="white")
    plt.close(fig)
    print("saved Fig_corrlink_heatmap")


if __name__ == "__main__":
    import os
    os.makedirs(OUT, exist_ok=True)
    env, otu, fac, R_env, P_env, R_fac, P_fac = compute()
    draw(env, otu, fac, R_env, P_env, R_fac, P_fac)
