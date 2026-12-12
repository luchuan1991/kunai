"""生成组学 / 知识图演示数据（让 ORA、GSEA、ssGSEA 三个入口点得通）。"""
from pathlib import Path

import numpy as np
import pandas as pd

from kunai_std.omics.enrich import load_gene_sets

out = Path("data/omics_demo")
out.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(20261124)

hall = load_gene_sets("hallmark")
terms = list(hall)
# 取两条"真信号"通路 + 一条无关通路，拼出差异基因（这样富集结果不会是空的）
signal = terms[:2]
picked = []
for t in signal:
    picked += hall[t][:60]
extra = [g for t in terms[2:6] for g in hall[t][:30]]
genes = list(dict.fromkeys(picked + extra))[:240]
Path(out / "deg_genes.txt").write_text("\n".join(genes) + "\n", encoding="utf-8")

# 排序表：同 240 个基因 + 200 个随机基因，信号通路给正的 logFC
sig_set = set(picked)
rank_rows = []
for g in genes:
    mu = 1.4 if g in sig_set else rng.normal(0, 0.4)
    rank_rows.append({"基因": g, "logFC": round(float(mu + rng.normal(0, 0.25)), 3)})
# 补够 400 个基因（GSEA 至少 100，多给一些）
allg = [g for t in terms for g in hall[t][:12]]
for g in dict.fromkeys(allg):
    if len(rank_rows) >= 400:
        break
    if g in {r["基因"] for r in rank_rows}:
        continue
    rank_rows.append({"基因": g, "logFC": round(float(rng.normal(0, 0.4)), 3)})
pd.DataFrame(rank_rows).to_csv(out / "ranks.csv", index=False, encoding="utf-8-sig")

# 表达矩阵：行=基因，列=样本，前 20 个样本"高表达"那条信号通路
base_genes = [r["基因"] for r in rank_rows][:300]
expr = pd.DataFrame(rng.normal(8, 1.2, size=(len(base_genes), 20)),
                    index=base_genes,
                    columns=[f"S{i:02d}" for i in range(1, 21)]).round(3)
for g in list(sig_set)[:60]:
    if g in expr.index:
        expr.loc[g, [c for c in expr.columns[:10]]] += 2.0
expr.index.name = "基因"
expr.to_csv(out / "expr.csv", encoding="utf-8-sig")

print("基因列表", len(genes), "个；排序表", len(rank_rows), "行；表达矩阵", expr.shape)
