"""Mantel test: environmental factors vs. microbial species groups.

Table 1  env factors   24 samples x 12 factors
Table 2  OTU abundance 25 OTUs x 24 samples
Table 3  OTU grouping  25 OTUs -> 4 species groups (Spec1-4)

Statistics
----------
* env-env  : Pearson correlation, two-sided p, Bonferroni across pairs
* env-spec : Mantel test on distance matrices
             env  -> Euclidean distance on z-scored factors
             spec -> Bray-Curtis distance on the OTU subset of that group
             one-sided permutation p (greater), Bonferroni across tests

Outputs
-------
figures/mantel/env_corr_matrix.csv
figures/mantel/mantel_results.csv
"""
import numpy as np
import pandas as pd
from scipy.spatial.distance import pdist, squareform
from scipy import stats

ENV_XLSX = "data/correlation_network/Mantel test相关性检验.xlsx"
OTU_XLSX = "data/correlation_network/Mantel test相关性检验 (1).xlsx"
GRP_XLSX = "data/correlation_network/Mantel test相关性检验 (2).xlsx"
OUT = "figures/mantel"
N_PERM = 9999
SEED = 42


# ------------------------------------------------------------ distances
def bray_curtis(X):
    """Bray-Curtis dissimilarity between rows of X (samples x features)."""
    n = X.shape[0]
    D = np.zeros((n, n))
    for i in range(n):
        for j in range(i + 1, n):
            den = np.abs(X[i] + X[j]).sum()
            D[i, j] = D[j, i] = (np.abs(X[i] - X[j]).sum() / den) if den > 0 else 0.0
    return D


def euclidean_z(X):
    """Euclidean distance on z-scored columns (equal weighting of factors)."""
    Z = (X - X.mean(axis=0)) / X.std(axis=0, ddof=1)
    return squareform(pdist(Z, metric="euclidean"))


# ---------------------------------------------------------------- mantel
def mantel(D1, D2, n_perm=N_PERM, seed=SEED):
    """Mantel r (Pearson on upper triangles) with one-sided permutation p.

    The row/column order of D1 is permuted, which is equivalent to relabelling
    samples while preserving the internal structure of that distance matrix.
    """
    iu = np.triu_indices_from(D1, k=1)
    a, b = D1[iu], D2[iu]
    r_obs = np.corrcoef(a, b)[0, 1]
    rng = np.random.default_rng(seed)
    n = D1.shape[0]
    cnt = sum(np.corrcoef(D1[np.ix_(p, p)][iu], b)[0, 1] >= r_obs
              for p in (rng.permutation(n) for _ in range(n_perm)))
    return r_obs, (cnt + 1) / (n_perm + 1)


def stars(p):
    return "***" if p < 0.001 else "**" if p < 0.01 else "*" if p < 0.05 else "ns"


def bh(p):
    """Benjamini-Hochberg adjusted p."""
    p = np.asarray(p, float)
    n = p.size
    order = np.argsort(p)
    adj = p[order] * n / np.arange(1, n + 1)
    adj = np.minimum.accumulate(adj[::-1])[::-1]
    out = np.empty(n)
    out[order] = np.clip(adj, 0, 1)
    return out


# ------------------------------------------------------------------ main
def main():
    env = pd.read_excel(ENV_XLSX).set_index("Env")
    otu = pd.read_excel(OTU_XLSX).set_index("OTU_id")
    grp = pd.read_excel(GRP_XLSX)

    assert list(env.index) == list(otu.columns), "sample order mismatch"
    print(f"samples {len(env)} | factors {env.shape[1]} | OTUs {len(otu)} "
          f"| groups {grp['group'].nunique()}")

    # --- env x env correlation
    facs = list(env.columns)
    k = len(facs)
    rec = []
    for i in range(k):
        for j in range(i + 1, k):
            r, p = stats.pearsonr(env[facs[i]], env[facs[j]])
            rec.append({"factor_1": facs[i], "factor_2": facs[j],
                        "r": r, "p": p})
    corr = pd.DataFrame(rec)
    corr["p_bonf"] = np.minimum(corr["p"] * len(corr), 1)
    corr["sig"] = corr["p_bonf"].map(stars)
    corr.to_csv(f"{OUT}/env_corr_matrix.csv", index=False, encoding="utf-8-sig")
    print(f"\n--- env-env pairs: {len(corr)}, "
          f"raw p<0.05 {int((corr.p < .05).sum())}, "
          f"Bonferroni sig {int((corr.p_bonf < .05).sum())}")
    print(corr.sort_values("p").head(8).to_string(index=False))

    # --- env x species Mantel
    D_env = {f: euclidean_z(env[[f]].values) for f in facs}
    groups = sorted(grp["group"].unique())
    D_spec = {g: bray_curtis(otu.loc[grp.loc[grp.group == g, "OTU_id"]].T.values)
              for g in groups}

    rows = []
    for g in groups:
        for f in facs:
            r, p = mantel(D_env[f], D_spec[g])
            rows.append({"group": g, "factor": f, "r": r, "p": p})
    mt = pd.DataFrame(rows)
    mt["p_bonf"] = np.minimum(mt["p"] * len(mt), 1)
    mt["p_bh"] = bh(mt["p"])
    mt["sig"] = mt["p_bonf"].map(stars)
    mt.to_csv(f"{OUT}/mantel_results.csv", index=False, encoding="utf-8-sig")

    print(f"\n--- Mantel tests: {len(mt)}, "
          f"raw p<0.05 {int((mt.p < .05).sum())}, "
          f"Bonferroni sig {int((mt.p_bonf < .05).sum())}, "
          f"BH sig {int((mt.p_bh < .05).sum())}")
    piv = mt.pivot(index="factor", columns="group", values="r").reindex(facs)
    print("\nMantel r:\n", piv.round(3).to_string())
    print("\nBonferroni-adjusted p:\n",
          mt.pivot(index="factor", columns="group", values="p_bonf")
            .reindex(facs).round(4).to_string())


if __name__ == "__main__":
    import os
    os.makedirs(OUT, exist_ok=True)
    main()
