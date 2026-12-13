"""ANOSIM: notched boxplot of within-group vs between-group distance ranks.

Data
----
abundance 50 OTUs x 18 samples (A1-6, B1-6, C1-6)
groups    A / B / C, six replicates each

Method
------
Bray-Curtis dissimilarity -> ranks over all n(n-1)/2 = 153 pairs.
R = (mean rank between - mean rank within) / (M/2), M = n(n-1)/2
p from 9,999 permutations of the group labels.

Outputs
-------
figures/anosim/anosim_results.csv
figures/anosim/anosim_ranks.csv
"""
import numpy as np
import pandas as pd
from scipy.stats import rankdata

AB_XLSX = "data/microbiome/anosim分析.xlsx"
GP_XLSX = "data/microbiome/anosim分析 (1).xlsx"
OUT = "figures/anosim"
N_PERM = 9999
SEED = 42


def bray_curtis(X):
    n = X.shape[0]
    D = np.zeros((n, n))
    for i in range(n):
        for j in range(i + 1, n):
            D[i, j] = D[j, i] = np.abs(X[i] - X[j]).sum() / (X[i] + X[j]).sum()
    return D


def anosim(D, g, n_perm=N_PERM, seed=SEED):
    iu = np.triu_indices(len(g), 1)
    d = D[iu]
    r = rankdata(d)
    same = g[iu[0]] == g[iu[1]]
    M = len(d)

    def stat(labels):
        s = labels[iu[0]] == labels[iu[1]]
        return (r[~s].mean() - r[s].mean()) / (M / 2)

    R = stat(g)
    rng = np.random.default_rng(seed)
    cnt = sum(stat(rng.permutation(g)) >= R for _ in range(n_perm))
    return R, (cnt + 1) / (n_perm + 1), r, same, iu, M


def main():
    ab = pd.read_excel(AB_XLSX).set_index("id")
    gp = pd.read_excel(GP_XLSX, header=None)
    lab = dict(zip(gp[0].astype(str), gp[1].astype(str)))

    ids = list(ab.columns)
    g = np.array([lab[s] for s in ids])
    X = ab[ids].T.values.astype(float)
    D = bray_curtis(X)

    R, p, r, same, iu, M = anosim(D, g)

    # assemble the rank values that feed the boxplot
    rows = []
    for k, (i, j) in enumerate(zip(*iu)):
        rows.append({"sample_1": ids[i], "sample_2": ids[j],
                     "bray_curtis": D[i, j], "rank": r[k],
                     "comparison": g[i] if same[k] else "Between",
                     "within_group": g[i] if same[k] else "-"})
    tab = pd.DataFrame(rows)
    tab.to_csv(f"{OUT}/anosim_ranks.csv", index=False, encoding="utf-8-sig")

    groups = sorted(set(g))
    summ = [{"comparison": "Between", "n_pairs": int((~same).sum()),
             "mean_rank": float(r[~same].mean()),
             "median_rank": float(np.median(r[~same]))}]
    for grp in groups:
        m = same & (g[iu[0]] == grp)
        summ.append({"comparison": grp, "n_pairs": int(m.sum()),
                     "mean_rank": float(r[m].mean()),
                     "median_rank": float(np.median(r[m]))})
    res = pd.DataFrame(summ)
    res.loc[len(res)] = {"comparison": "ANOSIM_R", "n_pairs": M,
                         "mean_rank": R, "median_rank": p}
    res.to_csv(f"{OUT}/anosim_results.csv", index=False, encoding="utf-8-sig")

    print(f"samples {len(ids)} | groups {dict(zip(*np.unique(g, return_counts=True)))}")
    print(f"pairs M = {M} | within {same.sum()} | between {(~same).sum()}")
    print(f"R = {R:.4f} | p = {p:.4f}")
    print(res.round(2).to_string(index=False))


if __name__ == "__main__":
    import os
    os.makedirs(OUT, exist_ok=True)
    main()
