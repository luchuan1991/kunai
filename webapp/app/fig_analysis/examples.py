"""离线输入。每个示例只生成观测或特征，分析函数与上传数据使用同一个入口。"""
from itertools import product

import numpy as np
import pandas as pd

from ..config import BASE_DIR

DEMO = BASE_DIR.parent / "_data" / "demo"
CLINICAL = {"wqs", "pred_interval", "var_sensitivity", "bio_nomogram", "boruta",
            "multi_cal", "ml_combo", "nmf", "leave_one_out"}
CAUSAL = {"mr_mediation", "mv_heterogeneity", "mv_pleiotropy", "mv_lasso_mr",
          "drug_mr", "drug_pleiotropy", "drug_heterogeneity", "drug_coloc"}
ECOLOGY = {"mb-tangle", "mb-nmds", "mb-pcoa3d", "mb-net-multi", "mb-vpa", "mb-decay"}
GENOMICS = {"tt_tv", "vaf", "tb-cnv", "tb-signature", "tb-clone", "tb-fusion",
            "tb-neoantigen", "tb-pathway", "genome-circos"}
METHODS = CLINICAL | CAUSAL | ECOLOGY | GENOMICS | {"bibliometrics"}


def clinical(key, rng):
    df = pd.read_csv(DEMO / "clinic.csv", nrows=250).dropna().head(180).reset_index(drop=True)
    x = df[["age", "bmi", "sbp", "wbc", "crp", "egfr"]].copy()
    if key == "nmf":
        return x.assign(sample=df.id).set_index("sample").reset_index()
    if key == "multi_cal":
        return df[["y", "p_old", "p_new", "prob"]]
    if key == "pred_interval":
        return df[["sbp", "age"]].rename(columns={"sbp": "y"})
    if key == "wqs":
        return df[["sbp", "age", "bmi", "crp", "wbc"]].rename(columns={"sbp": "y"})
    if key == "bio_nomogram":
        x = x[["age", "bmi"]]
        x["gene_A"] = rng.normal(size=len(x)) + 0.6 * df.y
        x["gene_B"] = rng.normal(size=len(x)) - 0.4 * df.y
    x.insert(0, "y", df.y)
    return x.head(80) if key == "leave_one_out" else x


def causal(key, rng):
    df = pd.read_csv(DEMO / "mr_summary.csv")
    if key == "mr_mediation":
        # 两组独立工具，分别估计 X→M、X→Y 和 M→Y。
        df["set"] = "X"
        df["bm"] = df.bx * .45 + rng.normal(0, .01, len(df))
        df["sm"] = .013
        second = df.copy()
        second["set"] = "M"
        second["SNP"] = "m_" + df.SNP
        second["bx"] = rng.normal(0, .01, len(df))
        second["bm"] = rng.uniform(.06, .2, len(df))
        second["by"] = second.bm * .28 + rng.normal(0, .012, len(df))
        return pd.concat([df, second])[["set", "SNP", "bx", "sx", "bm", "sm", "by", "sy"]]
    if key.startswith("drug_"):
        df = df.drop(columns=["bx2", "sx2"])
        if key != "drug_coloc":
            df.insert(0, "target", "Target_A")
            other = df.copy()
            other["target"] = "Target_B"
            other["SNP"] = "b_" + df.SNP
            other["by"] = -.25 * other.bx + rng.normal(0, .02, len(df))
            return pd.concat([df, other])
    return df


def ecology(key, rng):
    if key == "mb-tangle":
        return pd.DataFrame({"tree": ["((A,B),((C,D),(E,F)));", "(((A,C),B),(D,(E,F)));"]})
    n = 48
    gradient = np.linspace(-1, 1, n)
    z = rng.normal(size=n)
    table = pd.DataFrame({"sample": [f"S{i+1}" for i in range(n)]})
    if key == "mb-vpa":
        table["env_ph"] = 7 + z * .4
        table["space_x"] = gradient
    elif key == "mb-decay":
        table["lat"] = 31 + z * .15
        table["lon"] = 118 + gradient * 2
    elif key == "mb-net-multi":
        for j in range(4):
            table[f"met_{j}"] = np.exp((z if j % 2 else gradient) + rng.normal(0, .18, n))
    else:
        table["group"] = np.where(gradient < 0, "A", "B")
    for j in range(8):
        signal = (z if j % 2 else gradient) * (1 if j < 4 else -1)
        table[f"otu_{j}"] = rng.poisson(70 * np.exp(signal * .85 + rng.normal(0, .3, n)))
    return table


def genomics(key, rng):
    n = 120
    samples = [f"S{i%6+1}" for i in range(n)]
    if key == "tt_tv":
        return pd.DataFrame({"sample": samples, "ref": rng.choice(list("ACGT"), n),
                             "alt": rng.choice(list("ACGT"), n)}).query("ref != alt")
    if key == "vaf":
        return pd.DataFrame({"sample": samples, "alt_count": rng.integers(2, 60, n),
                             "depth": rng.integers(70, 150, n)})
    if key == "tb-cnv":
        return pd.DataFrame([(s, f"G{j}", rng.normal(0, .54)) for s in samples[:6] for j in range(10)],
                            columns=["sample", "gene", "log2"])
    if key == "tb-signature":
        labels = [f"{a}[{b}]{c}" for a, b, c in product("ACGT", ["C>A", "C>G", "C>T", "T>A", "T>C", "T>G"], "ACGT")]
        basis = rng.gamma(.5, 2, (2, 96))
        counts = rng.poisson(rng.uniform(1, 12, (8, 2)) @ basis)
        return pd.DataFrame(counts, columns=labels).rename_axis("sample").reset_index()
    if key == "tb-clone":
        return pd.DataFrame([(f"V{j}", t, round(100 * (.22 + (1 if j < 5 else -1) * (.12 - .06*t))
                                                 + rng.normal(0, 2)), 100, .85, 2, 1)
                             for j in range(10) for t in range(5)],
                            columns=["variant", "time", "alt_count", "depth", "purity", "copy", "multiplicity"])
    if key == "tb-fusion":
        return pd.DataFrame({"sample": samples[:24], "gene5": rng.choice(list("ABC"), 24),
                             "gene3": rng.choice(list("DEF"), 24), "reads": rng.integers(1, 40, 24)})
    if key == "tb-neoantigen":
        return pd.DataFrame({"sample": samples, "candidate": [f"V{i}" for i in range(n)],
                             "rank_pct": rng.uniform(0, 4, n), "tpm": rng.exponential(3, n),
                             "vaf": rng.uniform(.01, .6, n)})
    if key == "tb-pathway":
        return pd.DataFrame({"gene": [f"G{i}" for i in range(n)], "hit": (np.arange(n) < 20).astype(int),
                             "pathways": [f"P{i//20}|P{6+i%5}" for i in range(n)]})
    chrom = rng.integers(1, 9, n)
    return pd.DataFrame({"chrom": chrom, "position": rng.integers(1, 8000000, n), "length": 8000000})


def example(key, seed=42):
    rng = np.random.default_rng(seed)
    if key in CLINICAL:
        df = clinical(key, rng)
    elif key in CAUSAL:
        df = causal(key, rng)
    elif key in ECOLOGY:
        df = ecology(key, rng)
    elif key in GENOMICS:
        df = genomics(key, rng)
    elif key == "bibliometrics":
        df = pd.DataFrame([(f"P{i}", 2019+i//8, f"Inst{i%5}",
                            "|".join(rng.choice(["A", "B", "C", "D", "E"], 2, replace=False)),
                            f"P{i//2}" if i else "-") for i in range(48)],
                          columns=["id", "year", "institution", "keywords", "references"])
    else:
        raise ValueError("未知分析方法")
    return df.to_csv(index=False, float_format="%.8g", lineterminator="\n")
