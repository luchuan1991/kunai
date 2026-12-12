"""单细胞下游流程本地复现（等价于平台"单细胞流程"卡片的核心步骤）。

输入：D:/kunai/data/sc_run/sample{1..6}/ 下的 Cell Ranger 三件套
输出：QC 指标、UMAP、Leiden 聚类、marker 表、h5ad 与 PNG 图

设计要点
--------
1. 基因名取 features.tsv 第 2 列（symbol），对应平台参数"基因列 = 2"的 1-based 语义。
2. features.tsv 第 1 列为流水号而非 Ensembl ID，因此禁用 var_names='gene_ids'。
3. matrix.mtx 缺 MatrixMarket 的 '%' 注释行，需验证 scipy 能否解析。
"""

import os
import sys
import time
import numpy as np
import pandas as pd
import scanpy as sc
import anndata as ad
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

sc.settings.verbosity = 1
plt.rcParams["figure.dpi"] = 130

ROOT = r"D:/kunai/data/sc_run"
OUT = os.path.join(ROOT, "out")
os.makedirs(OUT, exist_ok=True)
sc.settings.figdir = OUT

t0 = time.time()
samples = sorted(
    d for d in os.listdir(ROOT)
    if os.path.isdir(os.path.join(ROOT, d)) and d.startswith("sample")
)
print(f"[1/8] 发现样本 {len(samples)} 个: {samples}")

# ---------- 读取 ----------
adatas = []
for s in samples:
    p = os.path.join(ROOT, s)
    a = sc.read_10x_mtx(p, var_names="gene_symbols", make_unique=False, cache=False)
    a.obs["sample"] = s
    print(f"    {s}: {a.n_obs} cells x {a.n_vars} genes")
    adatas.append(a)

adata = ad.concat(adatas, label="sample_cat", keys=samples, index_unique="-")
adata.var_names_make_unique()
print(f"[2/8] 合并后 {adata.n_obs} cells x {adata.n_vars} genes")
print(f"    基因名样例(应为 symbol): {list(adata.var_names[:5])}")

# ---------- QC ----------
adata.var["mt"] = adata.var_names.str.upper().str.startswith("MT-")
print(f"[3/8] 线粒体基因 {int(adata.var['mt'].sum())} 个")
sc.pp.calculate_qc_metrics(adata, qc_vars=["mt"], percent_top=None, log1p=False, inplace=True)

qc_before = adata.obs.groupby("sample", observed=True)[
    ["n_genes_by_counts", "total_counts", "pct_counts_mt"]
].median().round(1)
print("    QC 中位数(过滤前):")
print(qc_before.to_string())

adata.raw = None
n0 = adata.n_obs
sc.pp.filter_cells(adata, min_genes=200)
sc.pp.filter_genes(adata, min_cells=3)
adata = adata[adata.obs["pct_counts_mt"] < 20].copy()
print(f"[4/8] 过滤: {n0} -> {adata.n_obs} cells, {adata.n_vars} genes "
      f"(保留 {adata.n_obs / n0:.1%})")

# ---------- 标准化 / HVG / PCA ----------
sc.pp.normalize_total(adata, target_sum=1e4)
sc.pp.log1p(adata)
adata.raw = adata
sc.pp.highly_variable_genes(adata, n_top_genes=2000, batch_key="sample")
print(f"[5/8] 高变基因 {int(adata.var.highly_variable.sum())} 个")

adata = adata[:, adata.var.highly_variable].copy()
sc.pp.scale(adata, max_value=10)
sc.tl.pca(adata, n_comps=30, svd_solver="arpack")
sc.pp.neighbors(adata, n_neighbors=15, n_pcs=30)
print("[6/8] PCA + neighbor graph 完成")

sc.tl.umap(adata)
sc.tl.leiden(adata, resolution=0.8, key_added="leiden", flavor="igraph", n_iterations=2,
             directed=False)
print(f"[7/8] UMAP + Leiden 完成，得到 {adata.obs['leiden'].nunique()} 个聚类")

# ---------- marker ----------
sc.tl.rank_genes_groups(adata, "leiden", method="wilcoxon")
mk = sc.get.rank_genes_groups_df(adata, None)
mk.to_csv(os.path.join(OUT, "markers_by_cluster.csv"), index=False, encoding="utf-8-sig")
top = mk.groupby("group", observed=True).head(5)[["group", "names", "logfoldchanges", "pvals_adj"]]
print("    各聚类 Top5 marker:")
print(top.to_string(index=False))

# ---------- 出图 ----------
sc.pl.umap(adata, color="sample", title="UMAP by sample", save="_by_sample.png",
           show=False, frameon=True)
sc.pl.umap(adata, color="leiden", legend_loc="on data", title="UMAP Leiden",
           save="_leiden.png", show=False, frameon=True)
sc.pl.violin(adata, ["n_genes_by_counts", "total_counts", "pct_counts_mt"],
             jitter=0.3, multi_panel=True, groupby="sample", rotation=45,
             save="_qc_by_sample.png", show=False)
sc.pl.highly_variable_genes(adata, save="_hvg.png", show=False)
print("[8/8] 图已保存至", OUT)

# ---------- 统计汇总 ----------
per_sample = adata.obs.groupby("sample", observed=True).size().rename("cells_after_qc")
leiden_by_sample = pd.crosstab(adata.obs["leiden"], adata.obs["sample"])
summary = {
    "原始细胞数": int(n0),
    "QC后细胞数": int(adata.n_obs),
    "QC后基因数": int(adata.n_vars),
    "聚类数": int(adata.obs["leiden"].nunique()),
    "各样本细胞数": per_sample.to_dict(),
    "基因名前5": list(map(str, adata.var_names[:5])),
}
print("\n===== 汇总 =====")
for k, v in summary.items():
    print(f"{k}: {v}")
print(f"\n用时 {time.time() - t0:.1f}s")
leiden_by_sample.to_csv(os.path.join(OUT, "leiden_by_sample.csv"), encoding="utf-8-sig")
adata.write_h5ad(os.path.join(OUT, "adata_qc_clustered.h5ad"))
print("h5ad 已写出")
