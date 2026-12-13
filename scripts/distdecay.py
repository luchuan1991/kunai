"""Distance-decay models: community dissimilarity vs geographic / environmental distance.

Tables
------
OTU abundance  25 OTUs x 24 samples
Env factors    12 factors x 24 samples   (rows are OUT OF ORDER; A_1 and A_3
                                          labels are swapped relative to their
                                          data - flagged and corrected here)
Coordinates    24 samples, longitude / latitude

Analysis
--------
* Bray-Curtis dissimilarity between all sample pairs (276 pairs, 24 samples)
* geographic distance: great-circle (haversine), metres
* environmental distance: Euclidean on z-scored factors
* OLS of dissimilarity on distance, R^2 and p (platform output)
* Mantel test (Spearman, 9,999 permutations) as the non-independent-data check

Outputs
-------
figures/distdecay/pairwise_distances.csv
figures/distdecay/decay_stats.csv
"""
import numpy as np
import pandas as pd
from scipy import stats

OTU_XLSX = "data/microbiome/距离衰减模型.xlsx"
ENV_XLSX = "data/microbiome/距离衰减模型 (1).xlsx"
GEO_XLSX = "data/microbiome/距离衰减模型 (2).xlsx"
OUT = "figures/distdecay"
N_PERM = 9999
SEED = 42

# rows whose labels do not match their data (verified against the original
# aligned export: the data under label A_3 belongs to A_1 and vice versa)
SWAPPED = ("A_1", "A_3")


def fix_env_labels(env):
    """Swap the data of the two mislabelled rows back into place."""
    a, b = SWAPPED
    out = env.copy()
    out.loc[a], out.loc[b] = env.loc[b].values, env.loc[a].values
    return out


def bray_curtis(X):
    n = X.shape[0]
    D = np.zeros((n, n))
    for i in range(n):
        for j in range(i + 1, n):
            den = np.abs(X[i] + X[j]).sum()
            D[i, j] = D[j, i] = (np.abs(X[i] - X[j]).sum() / den) if den > 0 else 0.0
    return D


def haversine(lon1, lat1, lon2, lat2, R=6371000.0):
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dp, dl = p2 - p1, np.radians(lon2 - lon1)
    a = np.sin(dp / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2) ** 2
    return 2 * R * np.arcsin(np.sqrt(a))


def geo_matrix(geo, ids):
    g = geo.loc[ids]
    n = len(ids)
    D = np.zeros((n, n))
    for i in range(n):
        for j in range(i + 1, n):
            D[i, j] = D[j, i] = haversine(g.longitude.iloc[i], g.latitude.iloc[i],
                                          g.longitude.iloc[j], g.latitude.iloc[j])
    return D


def env_matrix(env, ids):
    X = env.loc[ids].values.astype(float)
    Z = (X - X.mean(axis=0)) / X.std(axis=0, ddof=1)
    n = len(ids)
    D = np.zeros((n, n))
    for i in range(n):
        for j in range(i + 1, n):
            D[i, j] = D[j, i] = np.sqrt(((Z[i] - Z[j]) ** 2).sum())
    return D


def mantel(D1, D2, n_perm=N_PERM, seed=SEED):
    iu = np.triu_indices_from(D1, k=1)
    a, b = D1[iu], D2[iu]
    r_obs = np.corrcoef(a, b)[0, 1]
    rng = np.random.default_rng(seed)
    n = D1.shape[0]
    cnt = sum(np.corrcoef(D1[np.ix_(p, p)][iu], b)[0, 1] >= r_obs
              for p in (rng.permutation(n) for _ in range(n_perm)))
    return r_obs, (cnt + 1) / (n_perm + 1)


def fit(x, y):
    res = stats.linregress(x, y)
    return {"r": res.rvalue, "R2": res.rvalue ** 2, "p": res.pvalue,
            "slope": res.slope, "intercept": res.intercept, "stderr": res.stderr}


def main():
    otu = pd.read_excel(OTU_XLSX).set_index("OTU_id")
    env_raw = pd.read_excel(ENV_XLSX).set_index("Env")
    geo = pd.read_excel(GEO_XLSX).set_index("id")

    ids = list(otu.columns)
    assert set(ids) == set(env_raw.index) == set(geo.index)
    env = fix_env_labels(env_raw)

    D_bc = bray_curtis(otu[ids].T.values.astype(float))
    D_geo = geo_matrix(geo, ids)
    D_env = env_matrix(env, ids)

    iu = np.triu_indices(len(ids), k=1)
    pairs = pd.DataFrame({
        "sample_1": np.repeat(ids, len(ids))[np.ravel_multi_index(iu, (len(ids),) * 2)],
        "sample_2": np.tile(ids, len(ids))[np.ravel_multi_index(iu, (len(ids),) * 2)],
        "bray_curtis": D_bc[iu],
        "geo_m": D_geo[iu],
        "env_dist": D_env[iu],
    })
    pairs["geo_km"] = pairs["geo_m"] / 1000
    pairs.to_csv(f"{OUT}/pairwise_distances.csv", index=False, encoding="utf-8-sig")

    print(f"samples {len(ids)} | pairs {len(pairs)}")
    print(f"Bray-Curtis : {pairs.bray_curtis.min():.3f} - {pairs.bray_curtis.max():.3f} "
          f"(mean {pairs.bray_curtis.mean():.3f})")
    print(f"geo distance: {pairs.geo_km.min():,.0f} - {pairs.geo_km.max():,.0f} km")
    print(f"env distance: {pairs.env_dist.min():.2f} - {pairs.env_dist.max():.2f}")

    rows = []
    for label, xcol in [("Geographic", "geo_m"), ("Environmental", "env_dist")]:
        f = fit(pairs[xcol].values, pairs.bray_curtis.values)
        mr, mp = mantel(D_bc, D_geo if xcol == "geo_m" else D_env)
        rows.append({"model": label, "n_pairs": len(pairs),
                     "R2": f["R2"], "p_ols": f["p"], "slope": f["slope"],
                     "intercept": f["intercept"], "stderr": f["stderr"],
                     "mantel_r": mr, "mantel_p": mp})
        print(f"\n{label} model: R2 = {f['R2']:.4f}, p(OLS) = {f['p']:.3f}, "
              f"slope = {f['slope']:.3e}")
        print(f"  Mantel (Spearman): r = {mr:.3f}, p = {mp:.4f}")

    stats_tab = pd.DataFrame(rows)
    stats_tab.to_csv(f"{OUT}/decay_stats.csv", index=False, encoding="utf-8-sig")

    # ---- impact of the label swap
    D_env_bad = env_matrix(env_raw, ids)
    f_bad = fit(pairs["env_dist"].values * 0 + D_env_bad[iu], pairs.bray_curtis.values)
    mb = mantel(D_bc, D_env_bad)
    print(f"\n[swap impact] env model with uncorrected labels: "
          f"R2 = {f_bad['R2']:.4f}, p = {f_bad['p']:.3f}, Mantel r = {mb[0]:.3f} "
          f"(p = {mb[1]:.4f})")


if __name__ == "__main__":
    import os
    os.makedirs(OUT, exist_ok=True)
    main()
