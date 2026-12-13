"""LEfSe analysis: Kruskal-Wallis / Mann-Whitney screening + LDA effect size.

Data
----
table 1  ASV abundance  1000 ASVs x 24 samples
table 2  sample metadata  24 samples; grouping column 'Saline' (NE 12 / NW 12)
table 3  taxonomy       1000 ASVs x Kingdom..Species

Pipeline
--------
1. relative abundance (%) per sample, aggregated at every taxonomic rank
2. Mann-Whitney U per taxon (two-level design; equals Kruskal-Wallis for k=2)
3. Benjamini-Hochberg correction
4. LDA effect size on log10(1+x) values, one feature at a time:
       effect = coef * (mean_NE - mean_NW),  LDA score = log10(1 + |effect|)
5. taxa declared enriched in the group with the higher mean

Outputs
-------
figures/lefse/lefse_asv_stats.csv
figures/lefse/lefse_taxa_stats.csv
"""
import numpy as np
import pandas as pd
from scipy import stats
from sklearn.discriminant_analysis import LinearDiscriminantAnalysis

ASV_XLSX = "data/microbiome/LEfSe分析.xlsx"
META_XLSX = "data/microbiome/LEfSe分析 (1).xlsx"
TAX_XLSX = "data/microbiome/LEfSe分析 (2).xlsx"
GROUP_COL = "Saline"
OUT = "figures/lefse"
RANKS = ["Kingdom", "Phylum", "Class", "Order", "Family", "Genus"]


def bh(p):
    p = np.asarray(p, float)
    n = p.size
    order = np.argsort(p)
    adj = p[order] * n / np.arange(1, n + 1)
    adj = np.minimum.accumulate(adj[::-1])[::-1]
    out = np.empty(n)
    out[order] = np.clip(adj, 0, 1)
    return out


def lda_score(x1, x2):
    """One-feature LDA on log10(1+x); returns (score, effect, direction)."""
    v = np.log10(1 + np.concatenate([x1, x2]))
    if v.std() == 0:
        return 0.0, 0.0, "none"
    y = np.r_[np.zeros(len(x1)), np.ones(len(x2))]
    clf = LinearDiscriminantAnalysis(n_components=1)
    clf.fit(v.reshape(-1, 1), y)
    coef = float(clf.coef_[0][0])
    effect = coef * (v[:len(x1)].mean() - v[len(x1):].mean())
    score = np.log10(1 + abs(effect))
    direction = "NE" if x1.mean() > x2.mean() else "NW"
    return float(score), float(effect), direction


def screen(mat, ne, nw, label):
    """Mann-Whitney + BH + LDA for every row of mat (samples x features)."""
    rows = []
    for name in mat.columns:
        a, b = mat.loc[ne, name].values, mat.loc[nw, name].values
        if a.std() == 0 and b.std() == 0 and a.mean() == b.mean():
            continue
        p = stats.mannwhitneyu(a, b).pvalue
        score, effect, direction = lda_score(a, b)
        rows.append({"feature": name, "level": label, "p": p,
                     "mean_NE": a.mean(), "mean_NW": b.mean(),
                     "LDA_score": score, "effect": effect,
                     "enriched": direction})
    t = pd.DataFrame(rows)
    t["q_bh"] = bh(t["p"])
    return t.sort_values("p").reset_index(drop=True)


def build_taxa_table(otu_rel, tax):
    """Aggregate relative abundance at each rank; keep the full lineage path."""
    out = {}
    for r in RANKS:
        # lineage up to and including this rank, nan filled with parent + suffix
        lin = tax.copy()
        filled = {}
        prev = None
        for rr in RANKS:
            col = lin[rr].astype(object)
            if prev is None:
                col = col.fillna("Unclassified")
            else:
                col = col.where(col.notna(), prev + "_uncl_" + rr[:1])
            filled[rr] = col
            prev = col
            if rr == r:
                break
        key = filled[r].astype(str)
        # otu_rel is (ASV, sample): group rows by the taxon label, sum per sample
        agg = otu_rel.groupby(key.values).sum().T  # samples x taxa
        out[r] = agg
    return out


def main():
    otu = pd.read_excel(ASV_XLSX).set_index("ID")
    meta = pd.read_excel(META_XLSX).set_index("ID")
    tax = pd.read_excel(TAX_XLSX).set_index("ID")

    ids = list(otu.columns)
    ne = [s for s in ids if meta.loc[s, GROUP_COL] == "NE"]
    nw = [s for s in ids if meta.loc[s, GROUP_COL] == "NW"]
    print(f"samples {len(ids)} | NE {len(ne)} | NW {len(nw)}")

    rel = otu.div(otu.sum(axis=0), axis=1) * 100.0

    # ---- ASV level
    asv_tab = screen(rel.T, ne, nw, "ASV")
    asv_tab.to_csv(f"{OUT}/lefse_asv_stats.csv", index=False, encoding="utf-8-sig")
    print(f"ASV: tested {len(asv_tab)}, p<0.05 {(asv_tab.p < .05).sum()}, "
          f"q_BH<0.05 {(asv_tab.q_bh < .05).sum()}")

    # ---- taxonomic levels
    tax_mat = build_taxa_table(rel, tax)
    parts = []
    for r in RANKS:
        mat = tax_mat[r]
        if mat.shape[1] < 2:
            continue
        t = screen(mat, ne, nw, r)
        t.attrs = {}
        parts.append(t)
        print(f"{r:8s}: taxa {mat.shape[1]:3d}, p<0.05 {(t.p < .05).sum():3d}, "
              f"q_BH<0.05 {(t.q_bh < .05).sum():3d}")
    all_tax = pd.concat(parts, ignore_index=True)
    all_tax.to_csv(f"{OUT}/lefse_taxa_stats.csv", index=False, encoding="utf-8-sig")

    # persist the per-rank matrices used for plotting
    for r in RANKS:
        tax_mat[r].to_csv(f"{OUT}/abund_{r}.csv", encoding="utf-8-sig")

    sig = all_tax[all_tax.p < 0.05].sort_values("LDA_score", ascending=False)
    print(f"\ntaxa with p<0.05: {len(sig)}; by rank: "
          f"{sig.level.value_counts().to_dict()}")
    print("\ntop 12 by LDA score:")
    print(sig.head(12)[["feature", "level", "p", "LDA_score", "enriched"]]
          .round(4).to_string(index=False))


if __name__ == "__main__":
    import os
    os.makedirs(OUT, exist_ok=True)
    main()
