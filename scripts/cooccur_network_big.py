"""Microbial co-occurrence network: correlation network, topology metrics, figures.

Data
----
abundance  300 ASVs x 6 samples (A1-A3, B1-B3), integer values 1-10
groups     300 ASVs -> 8 groups (spec1..spec8), used as node colour

Two edge definitions are evaluated
----------------------------------
strict  : |r| > 0.60 AND p < 0.001   (platform defaults)
relaxed : |r| > 0.60 AND p < 0.05    (workable for n = 6)

With n = 6 (df = 4), p < 0.001 requires |r| > 0.974, so the strict rule keeps
almost nothing and shatters the graph into isolated dyads.

Outputs
-------
figures/network_big/network_metrics.csv
figures/network_big/edges_strict.csv
figures/network_big/edges_relaxed.csv
"""
import numpy as np
import pandas as pd
import networkx as nx
from scipy import stats

AB_XLSX = "data/microbiome/微生物组共现网络.xlsx"
GP_XLSX = "data/microbiome/微生物组共现网络 (1).xlsx"
OUT = "figures/network_big"
R_MIN, P_STRICT, P_RELAX = 0.60, 0.001, 0.05


def build(r_thr, p_thr):
    ab = pd.read_excel(AB_XLSX).set_index("ASV")
    gp = pd.read_excel(GP_XLSX).set_index("ASV")
    X = ab.values.astype(float)
    ids = list(ab.index)
    n, df = X.shape[1], X.shape[1] - 2

    C = np.corrcoef(X)
    iu = np.triu_indices(len(ids), k=1)
    r = C[iu]
    p = 2 * stats.t.sf(np.abs(r * np.sqrt(df / (1 - r ** 2))), df)

    G = nx.Graph()
    G.add_nodes_from(ids)
    for k in np.where((np.abs(r) > r_thr) & (p < p_thr))[0]:
        i, j = iu[0][k], iu[1][k]
        G.add_edge(ids[i], ids[j], weight=float(r[k]), p=float(p[k]))
    return G, gp, ab, C, iu, r, p


def metrics(G, label):
    """Twelve network descriptors, mirroring the platform output table."""
    n_nodes, n_edges = G.number_of_nodes(), G.number_of_edges()
    pos = sum(1 for _, _, d in G.edges(data=True) if d["weight"] > 0)
    neg = n_edges - pos
    deg = np.array([d for _, d in G.degree()])
    comps = sorted(nx.connected_components(G), key=len, reverse=True)
    giant = G.subgraph(comps[0]) if comps else G

    def wdeg_mean(g):
        if g.number_of_nodes() == 0:
            return 0.0
        return float(np.mean([sum(abs(d["weight"]) for _, _, d in g.edges(v, data=True))
                              for v in g]))

    if giant.number_of_nodes() > 1:
        apl = nx.average_shortest_path_length(giant)
        diam = nx.diameter(giant)
    else:
        apl, diam = np.nan, 0

    try:
        comm = nx.community.louvain_communities(G, seed=42)
        # unweighted: edge weights here are signed correlations, which are
        # not valid modularity weights
        mod = nx.community.modularity(G, comm, weight=None)
    except Exception:
        mod = np.nan

    return {
        "definition": label,
        "nodes": n_nodes,
        "edges": n_edges,
        "positive_edges": pos,
        "negative_edges": neg,
        "avg_degree": round(float(deg.mean()), 3),
        "avg_path_length": round(float(apl), 3) if not np.isnan(apl) else np.nan,
        "diameter": diam,
        "density": round(float(nx.density(G)), 5),
        "transitivity": round(float(nx.transitivity(G)), 4),
        "avg_clustering": round(float(nx.average_clustering(G)), 4),
        "avg_weighted_degree": round(wdeg_mean(G), 4),
        "modularity": round(float(mod), 4),
        "isolated_nodes": int((deg == 0).sum()),
        "components": len(comps),
        "largest_component": len(comps[0]) if comps else 0,
    }


def main():
    data = {}
    for label, r_thr, p_thr, tag in [
            ("strict |r|>0.6 & p<0.001", 0.60, P_STRICT, "strict"),
            ("relaxed |r|>0.6 & p<0.05", 0.60, P_RELAX, "relaxed"),
            ("display |r|>0.9 & p<0.05", 0.90, P_RELAX, "display")]:
        G, gp, ab, C, iu, r, p = build(r_thr, p_thr)
        rows = [{"source": u, "target": v, "r": d["weight"], "p": d["p"],
                 "sign": "pos" if d["weight"] > 0 else "neg"}
                for u, v, d in G.edges(data=True)]
        pd.DataFrame(rows).to_csv(f"{OUT}/edges_{tag}.csv", index=False,
                                  encoding="utf-8-sig")
        data[tag] = (G, gp, ab)
        print(f"[{tag}] nodes {G.number_of_nodes()}, edges {G.number_of_edges()}, "
              f"isolated {sum(1 for _, d in G.degree() if d == 0)}")

    tab = pd.DataFrame([metrics(data["strict"][0], "strict"),
                        metrics(data["relaxed"][0], "relaxed"),
                        metrics(data["display"][0], "display")])
    tab.to_csv(f"{OUT}/network_metrics.csv", index=False, encoding="utf-8-sig")
    print("\n" + tab.T.to_string())


if __name__ == "__main__":
    import os
    os.makedirs(OUT, exist_ok=True)
    main()
