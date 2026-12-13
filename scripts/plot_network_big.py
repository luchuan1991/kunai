"""Co-occurrence network figures.

Panel A  strict rule (|r| > 0.6, p < 0.001): 210 isolated nodes are omitted,
         the remaining 90 nodes form 45 disconnected fragments.
Panel B  relaxed rule (|r| > 0.6, p < 0.05): all 300 nodes, one component.

Node size ~ mean relative abundance, colour = ASV group, edge colour = sign,
edge width ~ |r|.
"""
import numpy as np
import pandas as pd
import networkx as nx
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

OUT = "figures/network_big"
plt.rcParams.update({"font.family": "Arial", "pdf.fonttype": 42, "ps.fonttype": 42})

POS, NEG = "#C0392B", "#2C6FBB"
GROUPS = ["spec1", "spec2", "spec3", "spec4", "spec5", "spec6", "spec7",
          "spec8", "spec9", "spec10", "spec11"]
GCOL = dict(zip(GROUPS, ["#4E79A7", "#F28E2B", "#E15759", "#76B7B2",
                         "#59A14F", "#EDC948", "#B07AA1", "#FF9DA7",
                         "#9C755F", "#BAB0AC", "#8CD17D"]))
# two group labels are misspelt in the source table
TYPO = {"pec10": "spec10", "pec11": "spec11"}


def load(tag):
    return pd.read_csv(f"{OUT}/edges_{tag}.csv")


def make_graph(edges):
    G = nx.Graph()
    for _, e in edges.iterrows():
        G.add_edge(e["source"], e["target"], weight=e["r"])
    return G


def layout_by_component(G, cols=None):
    """Lay out each connected component on a grid so fragments stay separated."""
    comps = sorted(nx.connected_components(G), key=len, reverse=True)
    cols = cols or int(np.ceil(np.sqrt(len(comps))))
    pos = {}
    for idx, comp in enumerate(comps):
        sub = G.subgraph(comp)
        p = nx.spring_layout(sub, seed=idx, k=1.1, iterations=80)
        xy = np.array(list(p.values()))
        span = max(np.ptp(xy[:, 0]), np.ptp(xy[:, 1]), 1e-6)
        xy = (xy - xy.mean(axis=0)) / span * 0.80
        cx, cy = idx % cols, idx // cols
        for (node, _), v in zip(p.items(), xy):
            pos[node] = v + np.array([cx * 1.05, -cy * 1.05])
    return pos, cols


def draw(edges, tag, title, note, filename, full=True):
    gp = pd.read_excel("data/microbiome/微生物组共现网络 (1).xlsx").set_index("ASV")
    ab = pd.read_excel("data/microbiome/微生物组共现网络.xlsx").set_index("ASV")
    G = make_graph(edges)
    dropped_small = 0
    if not full:
        G.remove_nodes_from([v for v in list(G.nodes()) if G.degree(v) == 0])
        comps = sorted(nx.connected_components(G), key=len, reverse=True)
        keep = set().union(*comps[:40]) if comps else set()
        dropped_small = sum(len(c) for c in comps[40:])
        G.remove_nodes_from([v for v in list(G.nodes()) if v not in keep])

    fig, ax = plt.subplots(figsize=(8.8, 9.4))
    fig.subplots_adjust(left=0.02, right=0.98, top=0.925, bottom=0.135)

    if full:
        pos = nx.spring_layout(G, seed=7, k=0.85, iterations=110)
    else:
        pos, cols = layout_by_component(G, cols=8)

    n_edges = G.number_of_edges()
    lw_scale = 0.30 if full else 0.65
    alpha = 0.17 if full else 0.72

    for u, v, d in G.edges(data=True):
        x = [pos[u][0], pos[v][0]]
        y = [pos[u][1], pos[v][1]]
        c = POS if d["weight"] > 0 else NEG
        ax.plot(x, y, color=c, linewidth=lw_scale + (1.05 if not full else 0.55) * abs(d["weight"]),
                alpha=alpha, zorder=1, solid_capstyle="round")

    xs = [pos[v][0] for v in G.nodes()]
    ys = [pos[v][1] for v in G.nodes()]
    sizes, colors = [], []
    for v in G.nodes():
        m = ab.loc[v].mean()
        sizes.append(22 + 95 * (min(m, 10) / 10) ** 0.8)
        g = gp.loc[v, "group"] if v in gp.index else None
        if isinstance(g, str):
            g = TYPO.get(g.strip(), g.strip())
        colors.append(GCOL.get(g, "#999999"))
    ax.scatter(xs, ys, s=sizes, c=colors, edgecolor="white", linewidth=0.45,
               alpha=0.95, zorder=3)

    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title(title, fontsize=12.5, fontweight="bold", pad=10)

    present = {TYPO.get(str(g).strip(), str(g).strip()) for g in gp["group"]}
    lg1 = [Line2D([], [], marker="o", linestyle="none", markersize=7,
                  markerfacecolor=GCOL[g], markeredgecolor="white", label=g)
           for g in GROUPS if g in present]
    fig.legend(handles=lg1, loc="lower center", ncol=8,
               bbox_to_anchor=(0.5, 0.073), frameon=False, fontsize=7.8,
               handletextpad=0.32, columnspacing=1.3)

    lg2 = [Line2D([], [], color=POS, linewidth=1.6, label="Positive"),
           Line2D([], [], color=NEG, linewidth=1.6, label="Negative")]
    fig.legend(handles=lg2, loc="lower center", ncol=2,
               bbox_to_anchor=(0.5, 0.032), frameon=False, fontsize=7.8,
               handletextpad=0.45, columnspacing=1.6)

    fig.text(0.02, 0.004, note, ha="left", fontsize=7.6, color="#5E5E5E")
    fig.savefig(f"{OUT}/{filename}.png", dpi=400, facecolor="white")
    fig.savefig(f"{OUT}/{filename}.pdf", facecolor="white")
    plt.close(fig)
    print("saved", filename, "| nodes drawn", G.number_of_nodes(),
          "| edges", n_edges)


if __name__ == "__main__":
    e_strict = load("strict")
    draw(e_strict, "strict",
         "Co-occurrence network  |$r$| > 0.6, $p$ < 0.001",
         "Platform defaults on 1,000 ASVs: 604 edges, 352 isolated nodes and 514 "
         "fragments in total; shown are the 40 largest fragments "
         "(354 nodes, 418 edges).",
         "Fig_network1000_strict", full=False)

    e_disp = load("display")
    draw(e_disp, "display",
         "Co-occurrence network  |$r$| > 0.9, $p$ < 0.05",
         "Edges filtered to |r| > 0.9 for legibility: 7,724 edges, mean degree "
         "15.4, fully connected. p < 0.05 alone gives 25,840 edges; uniform random "
         "data of the same size yields 7,867 \u00b1 200 at this threshold.",
         "Fig_network1000_display", full=True)
