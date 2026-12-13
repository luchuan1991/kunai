"""adonis (PERMANOVA): overall test and pairwise comparisons.

Data
----
abundance 50 OTUs x 18 samples (A1-6, B1-6, C1-6)
groups    A / B / C, six replicates each

Method
------
Bray-Curtis dissimilarity; Anderson (2001) partition of sums of squares:
    SS_T = sum(d^2) / n
    SS_W = sum_k sum_{i<j in k} d^2 / n_k
    F    = (SS_A/(a-1)) / (SS_W/(n-a)),  R2 = SS_A/SS_T
p from 9,999 permutations.

Outputs (two tables, mirroring the platform)
-------------------------------------------
figures/adonis/all_groups.csv / .xlsx
figures/adonis/two_groups.csv / .xlsx
"""
import numpy as np
import pandas as pd
from itertools import combinations

AB_XLSX = "data/microbiome/adonis分析.xlsx"
GP_XLSX = "data/microbiome/adonis分析 (1).xlsx"
OUT = "figures/adonis"
N_PERM = 9999
SEED = 42


def bray_curtis(X):
    n = X.shape[0]
    D = np.zeros((n, n))
    for i in range(n):
        for j in range(i + 1, n):
            D[i, j] = D[j, i] = np.abs(X[i] - X[j]).sum() / (X[i] + X[j]).sum()
    return D


def adonis(D, g, n_perm=N_PERM, seed=SEED):
    """Return the ANOVA-style table for one grouping factor."""
    n, a = len(g), len(set(g))
    iu = np.triu_indices(n, 1)
    ss_t = (D[iu] ** 2).sum() / n

    def ss_within(labels):
        tot = 0.0
        for k in sorted(set(labels)):
            idx = np.where(labels == k)[0]
            ii = np.triu_indices(len(idx), 1)
            tot += (D[np.ix_(idx, idx)][ii] ** 2).sum() / len(idx)
        return tot

    ss_w = ss_within(g)
    ss_a = ss_t - ss_w
    df_a, df_w = a - 1, n - a
    ms_a, ms_w = ss_a / df_a, ss_w / df_w
    F = ms_a / ms_w

    rng = np.random.default_rng(seed)
    cnt = 0
    for _ in range(n_perm):
        perm = rng.permutation(g)
        w = ss_within(perm)
        if ((ss_t - w) / df_a) / (w / df_w) >= F:
            cnt += 1
    p = (cnt + 1) / (n_perm + 1)

    rows = [
        {"source": "group", "Df": df_a, "SumsOfSqs": ss_a, "MeanSqs": ms_a,
         "F.Model": F, "R2": ss_a / ss_t, "Pr(>F)": p},
        {"source": "Residual", "Df": df_w, "SumsOfSqs": ss_w, "MeanSqs": ms_w,
         "F.Model": np.nan, "R2": ss_w / ss_t, "Pr(>F)": np.nan},
        {"source": "Total", "Df": n - 1, "SumsOfSqs": ss_t, "MeanSqs": np.nan,
         "F.Model": np.nan, "R2": 1.0, "Pr(>F)": np.nan},
    ]
    return pd.DataFrame(rows)


def main():
    ab = pd.read_excel(AB_XLSX).set_index("id")
    gp = pd.read_excel(GP_XLSX, header=None)
    lab = dict(zip(gp[0].astype(str), gp[1].astype(str)))

    ids = list(ab.columns)
    g = np.array([lab[s] for s in ids])
    X = ab[ids].T.values.astype(float)
    D = bray_curtis(X)

    overall = adonis(D, g)
    overall.insert(0, "factor", "group")
    overall.to_csv(f"{OUT}/all_groups.csv", index=False, encoding="utf-8-sig")
    overall.to_excel(f"{OUT}/all_groups.xlsx", index=False)

    rows = []
    for x, y in combinations(sorted(set(g)), 2):
        m = np.isin(g, [x, y])
        sub_ids = [s for s, keep in zip(ids, m) if keep]
        Dsub = bray_curtis(ab[sub_ids].T.values.astype(float))
        t = adonis(Dsub, g[m])
        top = t.iloc[0]
        rows.append({"contrast": f"{x} vs {y}", "Df": int(top.Df),
                     "SumsOfSqs": top.SumsOfSqs, "MeanSqs": top.MeanSqs,
                     "F.Model": top["F.Model"], "R2": top.R2,
                     "Pr(>F)": top["Pr(>F)"]})
    two = pd.DataFrame(rows)
    two.to_csv(f"{OUT}/two_groups.csv", index=False, encoding="utf-8-sig")
    two.to_excel(f"{OUT}/two_groups.xlsx", index=False)

    pd.set_option("display.float_format", lambda v: f"{v:.6f}")
    print("=== overall ===")
    print(overall.to_string(index=False))
    print("\n=== pairwise ===")
    print(two.to_string(index=False))
    print("\nplatform reference: overall R2=0.81005002 F=32.1091941 p=0.001; "
          "A vs B R2=0.78227929 p=0.002; A vs C 0.34728971 p=0.008; "
          "B vs C 0.30804442 p=0.003")


if __name__ == "__main__":
    import os
    os.makedirs(OUT, exist_ok=True)
    main()
