"""LEfSe figures: LDA bar chart, radial cladogram, abundance comparison.

Reads the tables written by scripts/lefse_analysis.py.
"""
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Wedge
from matplotlib.collections import LineCollection
import matplotlib.patheffects as pe

OUT = "figures/lefse"
plt.rcParams.update({"font.family": "Arial", "pdf.fonttype": 42, "ps.fonttype": 42})

RANKS = ["Kingdom", "Phylum", "Class", "Order", "Family", "Genus"]
PREFIX = {"Phylum": "p", "Class": "c", "Order": "o", "Family": "f", "Genus": "g"}
NE_C, NW_C, NS_C = "#2E8B57", "#D4763A", "#C9C9C9"
GROUP_COL = "Saline"


def load():
    meta = pd.read_excel("data/microbiome/LEfSe分析 (1).xlsx").set_index("ID")
    taxa = pd.read_csv(f"{OUT}/lefse_taxa_stats.csv")
    abund = {r: pd.read_csv(f"{OUT}/abund_{r}.csv", index_col=0) for r in RANKS}
    return meta, taxa, abund


def label(row):
    pre = PREFIX.get(row["level"], row["level"][:1].lower())
    return f"{pre}_ {row['feature']}"


# ------------------------------------------------------------ 1. LDA bars
def lda_bars(taxa, top=15, filename="Fig_lefse_lda"):
    d = taxa[taxa.p < 0.05].sort_values("LDA_score", ascending=False).head(top)
    d = d.iloc[::-1]
    fig, ax = plt.subplots(figsize=(7.4, 0.36 * len(d) + 1.5))
    fig.subplots_adjust(left=0.40, right=0.96, top=0.90, bottom=0.14)

    y = np.arange(len(d))
    cols = [NE_C if e == "NE" else NW_C for e in d.enriched]
    ax.barh(y, d.LDA_score.values, height=0.66, color=cols, edgecolor="#3A3A3A",
            linewidth=0.6, zorder=3)
    ax.set_yticks(y)
    ax.set_yticklabels([label(r) for _, r in d.iterrows()], fontsize=8.6,
                       fontstyle="italic")
    ax.set_xlabel("LDA score (log$_{10}$)", fontsize=9.5)
    ax.set_xlim(0, max(d.LDA_score) * 1.22)
    for yi, v in zip(y, d.LDA_score.values):
        ax.text(v + max(d.LDA_score) * 0.015, yi, f"{v:.2f}", va="center",
                fontsize=7.4, color="#444444")
    ax.tick_params(axis="x", labelsize=8)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.grid(axis="x", color="#EDEDED", linewidth=0.6, zorder=0)
    ax.set_axisbelow(True)

    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for c in (NE_C, NW_C)]
    ax.legend(handles, ["NE", "NW"], title=GROUP_COL, frameon=False, fontsize=8.5,
              title_fontsize=8.5, loc="lower right", handlelength=1.2,
              borderpad=0.3)
    ax.set_title("LEfSe – LDA effect size", fontsize=11.5, fontweight="bold",
                 pad=10)
    fig.savefig(f"{OUT}/{filename}.png", dpi=600, facecolor="white")
    fig.savefig(f"{OUT}/{filename}.pdf", facecolor="white")
    plt.close(fig)
    print("saved", filename)


# ------------------------------------------------------- 2. cladogram
def build_tree(tax):
    """Return node dict: name -> {rank, parent, children} using full paths."""
    paths = {}
    for _, row in tax.iterrows():
        path = []
        prev = None
        for r in RANKS:
            v = row[r]
            if pd.isna(v):
                v = (prev + "_uncl_" + r[0]) if prev else "Unclassified"
            path.append(str(v))
            prev = str(v)
        paths[tuple(path)] = True

    nodes = {}
    for p in paths:
        for i, name in enumerate(p):
            key = tuple(p[:i + 1])
            if key not in nodes:
                nodes[key] = {"name": name, "rank": RANKS[i],
                              "parent": tuple(p[:i]) if i else None,
                              "children": []}
    for key, nd in nodes.items():
        if nd["parent"] is not None:
            nodes[nd["parent"]]["children"].append(key)
    return nodes


def cladogram(abund, taxa, filename="Fig_lefse_cladogram", min_ab=0.0):
    tax_tab = pd.read_excel("data/microbiome/LEfSe分析 (2).xlsx").set_index("ID")
    nodes = build_tree(tax_tab)

    # mean abundance per node, from the rank-level aggregation
    mean_ab = {}
    for r in RANKS:
        if r not in abund:
            continue
        m = abund[r].mean(axis=0)
        for name, v in m.items():
            mean_ab[(r, str(name))] = float(v)

    # significance map: (rank, feature) -> enriched group
    sig = {}
    for _, row in taxa.iterrows():
        if row["p"] < 0.05:
            sig[(row["level"], row["feature"])] = row["enriched"]

    # ---- radial layout
    order = sorted(nodes, key=lambda k: [n for n in k])
    leaves = [k for k in order if not nodes[k]["children"]]
    ang = {}
    step = 2 * np.pi / len(leaves)
    for i, k in enumerate(leaves):
        ang[k] = i * step + step / 2

    def node_angle(k):
        ch = nodes[k]["children"]
        if not ch:
            return ang[k]
        vals = [node_angle(c) for c in ch]
        return float(np.mean(vals))

    # resolve angles bottom-up, guarding against wrap-around
    resolved = {}

    def resolve(k):
        if k in resolved:
            return resolved[k]
        ch = nodes[k]["children"]
        if not ch:
            resolved[k] = ang[k]
            return ang[k]
        vals = [resolve(c) for c in ch]
        # unwrap so children spanning 0/2pi do not average to the middle
        vals = np.unwrap(np.array(vals + [vals[0]]))[:-1]
        resolved[k] = float(np.mean(vals) % (2 * np.pi))
        return resolved[k]

    for k in nodes:
        resolve(k)

    R = {r: 0.34 + 0.125 * i for i, r in enumerate(RANKS)}

    fig, ax = plt.subplots(figsize=(9.9, 7.0))
    fig.subplots_adjust(left=0.015, right=0.985, top=0.925, bottom=0.015)
    ax.set_aspect("equal")
    ax.axis("off")

    segs = []
    for k, nd in nodes.items():
        r_c = R[nd["rank"]]
        th_c = resolved[k]
        if nd["parent"] is not None:
            r_p = R[nodes[nd["parent"]]["rank"]]
            th_p = resolved[nd["parent"]]
            segs.append([(r_p * np.cos(th_p), r_p * np.sin(th_p)),
                         (r_c * np.cos(th_p), r_c * np.sin(th_p))])
            tt = np.linspace(th_p, th_c, 8)
            segs.append([(r_c * np.cos(t), r_c * np.sin(t)) for t in tt])
    ax.add_collection(LineCollection(segs, colors="#B9B9B9", linewidths=0.55,
                                     zorder=1))

    max_ab = max((mean_ab.get((nd["rank"], nd["name"]), 0.0)
                  for nd in nodes.values()), default=1.0)
    for k, nd in nodes.items():
        r_c, th_c = R[nd["rank"]], resolved[k]
        x, y = r_c * np.cos(th_c), r_c * np.sin(th_c)
        ab = mean_ab.get((nd["rank"], nd["name"]), 0.0)
        size = 2.2 + 34 * (ab / max_ab) ** 0.45 if max_ab > 0 else 2.5
        g = sig.get((nd["rank"], nd["name"]))
        col = NE_C if g == "NE" else NW_C if g == "NW" else NS_C
        ax.add_patch(Circle((x, y), np.sqrt(size) * 0.011, facecolor=col,
                            edgecolor="white" if g else "none", linewidth=0.5,
                            zorder=4, alpha=0.95 if g else 0.75))

    # label the top significant taxa, spread vertically to avoid collisions
    lda_rank = {(r["level"], r["feature"]): r["LDA_score"]
                for _, r in taxa.iterrows()}
    lab = [k for k in nodes
           if (nodes[k]["rank"], nodes[k]["name"]) in sig]
    lab.sort(key=lambda k: -lda_rank.get((nodes[k]["rank"], nodes[k]["name"]), 0))
    lab = lab[:18]

    items = []
    for k in lab:
        nd = nodes[k]
        th = resolved[k]
        r_c = R[nd["rank"]]
        items.append([np.cos(th), np.sin(th), r_c, th, nd["name"],
                      sig[(nd["rank"], nd["name"])]])

    # push labels apart along y, separately for the left and right hemisphere
    R_T = 1.16
    DY = 0.128
    for side in (1, -1):
        grp = [it for it in items if np.sign(it[0]) == side]
        grp.sort(key=lambda it: -it[1])
        prev = None
        for it in grp:
            y = it[1] * R_T
            if prev is not None and y > prev - DY:
                y = prev - DY
            it.append(y)
            prev = y

    for it in items:
        cx, cy, r_c, th, name, grp_name, y_lab = it
        x_node, y_node = r_c * cx, r_c * cy
        x_lab = np.sqrt(max(R_T ** 2 - y_lab ** 2, 0.04)) * (1 if cx >= 0 else -1)
        col = NE_C if grp_name == "NE" else NW_C
        ax.plot([x_node, x_lab * 0.99], [y_node, y_lab],
                color=NE_C if grp_name == "NE" else NW_C,
                linewidth=0.45, alpha=0.55, zorder=2)
        ax.text(x_lab * 1.02, y_lab, name, fontsize=6.0,
                ha="left" if x_lab >= 0 else "right", va="center",
                color=col, fontweight="bold")

    ax.set_xlim(-2.06, 2.06)
    ax.set_ylim(-1.45, 1.45)

    handles = [plt.Line2D([], [], marker="o", linestyle="none", markersize=7,
                          markerfacecolor=c, markeredgecolor="none", label=l)
               for c, l in [(NE_C, "Enriched in NE"), (NW_C, "Enriched in NW"),
                            (NS_C, "Not significant")]]
    ax.legend(handles=handles, loc="lower left", bbox_to_anchor=(-0.02, -0.01),
              frameon=False, fontsize=8.2, handletextpad=0.4, labelspacing=0.5)
    ax.set_title("LEfSe – taxonomic cladogram", fontsize=11.5, fontweight="bold",
                 pad=10)
    fig.savefig(f"{OUT}/{filename}.png", dpi=600, facecolor="white")
    fig.savefig(f"{OUT}/{filename}.pdf", facecolor="white")
    plt.close(fig)
    print("saved", filename)


# ------------------------------------------------------ 3. abundance plot
def abundance(abund, taxa, meta, top=10, filename="Fig_lefse_abundance"):
    d = taxa[taxa.p < 0.05].sort_values("LDA_score", ascending=False).head(top)
    d = d.iloc[::-1]
    ne = [s for s in meta.index if meta.loc[s, GROUP_COL] == "NE"]
    nw = [s for s in meta.index if meta.loc[s, GROUP_COL] == "NW"]

    fig, ax = plt.subplots(figsize=(7.6, 0.44 * len(d) + 1.6))
    fig.subplots_adjust(left=0.43, right=0.985, top=0.91, bottom=0.17)

    rng = np.random.default_rng(7)
    vmax = 0.0
    for i, (_, row) in enumerate(d.iterrows()):
        vals_ne = abund[row["level"]][row["feature"]].loc[ne].values
        vals_nw = abund[row["level"]][row["feature"]].loc[nw].values
        for j, (vals, col) in enumerate([(vals_ne, NE_C), (vals_nw, NW_C)]):
            y = i + (0.19 if j else -0.19)
            ax.scatter(vals, y + rng.uniform(-0.075, 0.075, len(vals)), s=14,
                       facecolor=col, edgecolor="white", linewidth=0.4,
                       alpha=0.85, zorder=3)
            ax.plot([np.median(vals)], [y], marker="|", markersize=12,
                    color="#1A1A1A", mew=1.4, zorder=4,
                    path_effects=[pe.withStroke(linewidth=2.6, foreground="white")])
        vmax = max(vmax, vals_ne.max(), vals_nw.max())
        star = "***" if row["p"] < 0.001 else "**" if row["p"] < 0.01 else \
               "*" if row["p"] < 0.05 else "ns"
        ax.text(0.988, i, star, transform=ax.get_yaxis_transform(), fontsize=9,
                va="center", ha="right", color="#333333")

    ax.set_yticks(np.arange(len(d)))
    ax.set_yticklabels([label(r) for _, r in d.iterrows()], fontsize=8.4,
                       fontstyle="italic")
    ax.set_xlabel("Relative abundance (%)", fontsize=9.5)
    ax.set_xlim(0, vmax * 1.16)
    ax.tick_params(axis="x", labelsize=8)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.grid(axis="x", color="#EDEDED", linewidth=0.6, zorder=0)
    ax.set_axisbelow(True)

    handles = [plt.Line2D([], [], marker="o", linestyle="none", markersize=6,
                          markerfacecolor=c, markeredgecolor="white", label=l)
               for c, l in [(NE_C, "NE"), (NW_C, "NW")]]
    fig.legend(handles=handles, title=GROUP_COL, frameon=False, fontsize=8.4,
               title_fontsize=8.4, loc="lower right", ncol=2,
               bbox_to_anchor=(0.97, 0.005), handletextpad=0.3,
               columnspacing=1.4)
    ax.set_title("LEfSe – differential abundance", fontsize=11.5,
                 fontweight="bold", pad=10)
    fig.savefig(f"{OUT}/{filename}.png", dpi=600, facecolor="white")
    fig.savefig(f"{OUT}/{filename}.pdf", facecolor="white")
    plt.close(fig)
    print("saved", filename)


if __name__ == "__main__":
    meta, taxa, abund = load()
    lda_bars(taxa)
    cladogram(abund, taxa)
    abundance(abund, taxa, meta)
