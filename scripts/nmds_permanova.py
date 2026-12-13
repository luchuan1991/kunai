"""NMDS + PERMANOVA of community composition.

Data
----
abundance 20 OTUs x 12 samples (CK1-4, TB1-4, TA1-4)
groups    sample -> CK / TB / TA, four replicates each

Methods
-------
Bray-Curtis dissimilarity; non-metric MDS in 2 dimensions (Kruskal stress-1,
20 random starts); PERMANOVA (Anderson 2001) with 9,999 permutations.

Outputs
-------
figures/nmds/nmds_scores.csv
figures/nmds/permanova_results.csv
"""
import warnings
import numpy as np
import pandas as pd
from sklearn.manifold import MDS

warnings.filterwarnings("ignore", category=FutureWarning)

AB_XLSX = "data/microbiome/NMDS+PERMANOVA分析.xlsx"
GP_XLSX = "data/microbiome/NMDS+PERMANOVA分析 (1).xlsx"
OUT = "figures/nmds"
N_PERM = 9999
SEED = 42


def bray_curtis(X):
    n = X.shape[0]
    D = np.zeros((n, n))
    for i in range(n):
        for j in range(i + 1, n):
            D[i, j] = D[j, i] = np.abs(X[i] - X[j]).sum() / (X[i] + X[j]).sum()
    return D


def permanova(D, g, n_perm=N_PERM, seed=SEED):
    """Anderson (2001) PERMANOVA on a dissimilarity matrix."""
    n, a = len(g), len(set(g))
    iu = np.triu_indices(n, 1)
    ss_t = (D[iu] ** 2).sum() / n

    def ss_within(labels):
        tot = 0.0
        for k in set(labels):
            idx = np.where(labels == k)[0]
            ii = np.triu_indices(len(idx), 1)
            tot += (D[np.ix_(idx, idx)][ii] ** 2).sum() / len(idx)
        return tot

    ss_w = ss_within(g)
    ss_a = ss_t - ss_w
    F = (ss_a / (a - 1)) / (ss_w / (n - a))
    R2 = ss_a / ss_t

    rng = np.random.default_rng(seed)
    cnt = 0
    for _ in range(n_perm):
        perm = rng.permutation(g)
        w = ss_within(perm)
        if ((ss_t - w) / (a - 1)) / (w / (n - a)) >= F:
            cnt += 1
    return {"R2": R2, "F": F, "p": (cnt + 1) / (n_perm + 1)}


def nmds(D, seed=SEED):
    m = MDS(n_components=2, metric=False, dissimilarity="precomputed",
            random_state=seed, n_init=20, max_iter=1000,
            normalized_stress=False)
    Y = m.fit_transform(D)
    return Y, float(m.stress_)


def main():
    ab = pd.read_excel(AB_XLSX).set_index("id")
    gp = pd.read_excel(GP_XLSX, header=None)
    lab = dict(zip(gp[0].astype(str), gp[1].astype(str)))

    ids = [c for c in ab.columns]
    g = np.array([lab[s] for s in ids])
    X = ab[ids].T.values.astype(float)

    D = bray_curtis(X)
    Y, stress = nmds(D)
    res = permanova(D, g)

    sc = pd.DataFrame({"sample": ids, "group": g, "NMDS1": Y[:, 0], "NMDS2": Y[:, 1]})
    sc.to_csv(f"{OUT}/nmds_scores.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame([{**res, "stress": stress, "n_samples": len(ids),
                   "n_groups": len(set(g)), "permutations": N_PERM}]) \
        .to_csv(f"{OUT}/permanova_results.csv", index=False, encoding="utf-8-sig")

    # orient axes so the largest spread is on NMDS1 and the group mean of
    # CK sits on the left, purely for readability
    if Y[:, 0].std() < Y[:, 1].std():
        Y = Y[:, ::-1]
    if Y[g == sorted(set(g))[0], 0].mean() > 0:
        Y[:, 0] *= -1
    pd.DataFrame({"sample": ids, "group": g, "NMDS1": Y[:, 0], "NMDS2": Y[:, 1]}) \
        .to_csv(f"{OUT}/nmds_scores.csv", index=False, encoding="utf-8-sig")

    print(f"samples {len(ids)} | groups {dict(zip(*np.unique(g, return_counts=True)))}")
    print(f"Bray-Curtis: min {D[D>0].min():.3f}, max {D.max():.3f}")
    print(f"NMDS stress = {stress:.5f}")
    print(f"PERMANOVA: R2 = {res['R2']:.4f}, F = {res['F']:.4f}, p = {res['p']:.5f}")
    # effect size sanity check: mean within vs between distance
    iu = np.triu_indices(len(g), 1)
    same = g[iu[0]] == g[iu[1]]
    print(f"mean distance within groups {D[iu][same].mean():.3f} vs "
          f"between {D[iu][~same].mean():.3f}")


if __name__ == "__main__":
    import os
    os.makedirs(OUT, exist_ok=True)
    main()
