"""Variance Partitioning Analysis (VPA) for OTU composition vs. env factors.

Pure-Python equivalent of vegan::varpart, RDA-based, with adjusted R^2.

Fraction algebra
----------------
Let f(S) be the R^2 of the RDA model on the explanatory subset S (f(empty)=0).
The partition value of a non-empty subset T of U is

    frac(T) = sum_{empty != S subset of T} (-1)^(|S|+1) * [ f(Tbar + S) - f(Tbar) ]

with Tbar = U \\ T. This reproduces the standard 2-, 3- and 4-table formulae
(Borcard et al. 2011; Legendre & Legendre 2012), and satisfies
sum_T frac(T) = f(U).

Outputs
-------
figures/vpa/vpa_fractions.csv
"""
import numpy as np
import pandas as pd
from itertools import combinations

OTU_XLSX = "data/microbiome/VPA分析.xlsx"
ENV_XLSX = "data/microbiome/VPA分析(1).xlsx"
OUT = "figures/vpa"

# nutrient-chemistry grouping of the 12 factors
GROUPS = {
    "Macronutrients": ["N", "P", "K", "Ca", "Mg", "S"],
    "Micro/Trace": ["Al", "Fe", "Mn", "Zn", "Mo"],
    "pH": ["pH"],
}


def hellinger(X):
    """Hellinger transformation: sqrt of row-wise relative abundance."""
    rel = X / X.sum(axis=1, keepdims=True)
    return np.sqrt(rel)


def rda_r2(Y, X, adjusted=True):
    """R^2 of a redundancy analysis (multivariate regression) model."""
    Yc = Y - Y.mean(axis=0)
    Xc = X - X.mean(axis=0)
    B = np.linalg.lstsq(Xc, Yc, rcond=None)[0]
    ss_reg = float(((Xc @ B) ** 2).sum())
    ss_tot = float((Yc ** 2).sum())
    r2 = ss_reg / ss_tot
    if adjusted:
        n, p = X.shape
        if n - p - 1 <= 0:
            return np.nan
        r2 = 1 - (1 - r2) * (n - 1) / (n - p - 1)
    return r2


def f_of(S, Xs, Y, cache):
    key = frozenset(S)
    if not key:
        return 0.0
    if key not in cache:
        X = np.hstack([Xs[g] for g in key])
        cache[key] = rda_r2(Y, X)
    return cache[key]


def varpart(Y, Xs, cache):
    """Partition values for every non-empty subset of the explanatory groups."""
    U = list(Xs)
    frac = {}
    for r in range(1, len(U) + 1):
        for T in combinations(U, r):
            Ts = frozenset(T)
            Tbar = frozenset(U) - Ts
            base = f_of(Tbar, Xs, Y, cache)
            tot = 0.0
            for s in range(1, r + 1):
                for S in combinations(T, s):
                    tot += (-1) ** (s + 1) * (f_of(Tbar | frozenset(S), Xs, Y, cache) - base)
            frac[Ts] = tot
    resid = 1.0 - f_of(U, Xs, Y, cache)
    return frac, resid


def main():
    otu = pd.read_excel(OTU_XLSX).set_index("Sample")
    env = pd.read_excel(ENV_XLSX).set_index("Sample")
    assert list(otu.index) == list(env.index), "sample order mismatch"
    print(f"samples {len(otu)} | OTUs {otu.shape[1]} | factors {env.shape[1]}")

    Y = hellinger(otu.values.astype(float))
    Xs = {g: env[cols].values.astype(float) for g, cols in GROUPS.items()}
    print("groups:", {g: len(c) for g, c in GROUPS.items()})

    cache = {}
    frac, resid = varpart(Y, Xs, cache)
    total = f_of(list(Xs), Xs, Y, cache)

    print(f"\ntotal adjusted R2 = {total:.4f} | residual = {resid:.4f}")
    rows = [{"partition": "+".join(sorted(k)), "n_groups": len(k), "value": v}
            for k, v in sorted(frac.items(), key=lambda kv: (len(kv[0]), sorted(kv[0])))]
    rows.append({"partition": "Residual", "n_groups": 0, "value": resid})
    tab = pd.DataFrame(rows)
    tab.to_csv(f"{OUT}/vpa_fractions.csv", index=False, encoding="utf-8-sig")
    print(tab.round(4).to_string(index=False))
    print("sum of fractions + residual =", round(tab["value"].sum(), 4))

    # single-group R2 for context
    for g in Xs:
        print(f"  R2({g}) = {rda_r2(Y, Xs[g]):.4f}")


if __name__ == "__main__":
    import os
    os.makedirs(OUT, exist_ok=True)
    main()
