"""生成 CIBERSORT 的示例数据：签名矩阵 + bulk 矩阵 + 分组。

签名矩阵用真实基因符号（各细胞类型的经典 marker + 共享管家基因），
bulk 矩阵按已知比例混合后再加噪声——这样反卷积结果可以和真实比例对照，
用来验证算法实现是否正确。真实比例写入 demo_truth.csv，仅供核对，不参与计算。
"""
import csv
import os

import numpy as np

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "webapp", "static", "tools", "cibersort")
os.makedirs(OUT, exist_ok=True)

# 每类细胞的特征基因（顺序即细胞类型顺序）
MARKERS = {
    "Hematopoietics": ["CD34", "KIT", "GATA2", "GATA1", "TAL1", "LYL1", "MYB", "RUNX1",
                       "SPI1", "LMO2", "HOXA9", "MEIS1", "PTPRC", "FLT3", "MPO", "ELANE",
                       "CTSG", "PRTN3", "AZU1", "CEBPA"],
    "Monocyte": ["CD14", "LYZ", "FCGR3A", "S100A8", "S100A9", "CCL2", "CSF1R", "VCAN",
                 "F13A1", "MS4A7", "FCN1", "S100A12", "IL1B", "CXCL8", "CCR2", "THBS1",
                 "SELL", "CD300E", "CLEC7A", "LILRB1"],
    "Fibroblast": ["COL1A1", "COL1A2", "COL3A1", "COL5A1", "COL6A1", "DCN", "LUM", "FBLN1",
                   "PDGFRB", "THY1", "VIM", "FN1", "SPARC", "MMP2", "TIMP1", "ACTA2",
                   "ELN", "FBN1", "POSTN", "SERPINE1"],
    "CD8T": ["CD8A", "CD8B", "GZMK", "GZMB", "IL7R", "CD3D", "CD3E", "CD2", "CCL5",
             "NKG7", "PRF1", "GNLY", "CD27", "CD28", "LAG3", "HAVCR2", "EOMES", "TBX21",
             "KLRG1", "CXCR3"],
    "Macrophage": ["CD68", "CD163", "MSR1", "MRC1", "CSF1R", "C1QA", "C1QB", "C1QC",
                   "APOE", "TREM2", "MRC2", "FOLR2", "LYVE1", "SELENOP", "MARCO", "VSIG4",
                   "FCGR1A", "ITGAX", "MMP9", "CCL18"],
}
# 各类型共有、但丰度不同的基因（让反卷积不只看 100 个特异基因）
SHARED = ["ACTB", "GAPDH", "B2M", "TUBB", "RPLP0", "RPS18", "EEF1A1", "HSP90AA1",
          "HSPA1A", "UBC", "PPIA", "TMSB10", "MYL6", "RPL13A", "RPS27A", "FTL",
          "FTH1", "TYROBP", "LGALS3", "SERPINA1", "CTSD", "CTSB", "PSAP", "NPC2",
          "GNS", "HEXB", "CTSS", "AIF1", "CORO1A", "ARPC1B", "LAPTM5", "CD52",
          "SPI1", "TCIRG1", "ATP6V0B", "GDI2", "RAC2", "CYBA", "NCF2", "LSP1"]

rng = np.random.default_rng(20261124)

types = list(MARKERS)
genes = []
for t in types:
    genes.extend(MARKERS[t])
genes.extend(SHARED)
# 去重（个别基因可能在多处出现）
seen, uniq = set(), []
for g in genes:
    if g not in seen:
        seen.add(g)
        uniq.append(g)
genes = uniq

# 签名矩阵：特异基因在自己那类里高、别的类里低；共享基因各类型接近基线
base = 6.0
sig = np.zeros((len(genes), len(types)))
for j, t in enumerate(types):
    for g in genes:
        if g in MARKERS[t]:
            sig[genes.index(g), j] = base + rng.normal(3.2, 0.35)
        elif any(g in MARKERS[o] for o in types):
            sig[genes.index(g), j] = max(0.3, base - 4.2 + rng.normal(0, 0.35))
        else:
            sig[genes.index(g), j] = max(0.3, base + rng.normal(0, 0.9))
# 每个基因加一点跨类型的个体差异
sig += rng.normal(0, 0.25, size=sig.shape)
sig = np.clip(sig, 0.2, None)

# 12 个样本，AMI / HD 各 6 个
samples = ["AMI%d" % (i + 1) for i in range(6)] + ["HD%d" % (i + 1) for i in range(6)]
groups = ["AMI"] * 6 + ["HD"] * 6

# 真实比例：AMI 组单核/巨噬偏高，HD 组 CD8T 偏高（造一个能看出来的组间差异）
truth = np.zeros((len(types), len(samples)))
for k, s in enumerate(samples):
    if groups[k] == "AMI":
        w = np.array([0.06, 0.30, 0.14, 0.14, 0.36])
    else:
        w = np.array([0.08, 0.16, 0.18, 0.36, 0.22])
    w = np.clip(w + rng.normal(0, 0.03, size=5), 0.01, None)
    truth[:, k] = w / w.sum()

# bulk = 签名矩阵 × 真实比例 + 噪声（线性尺度，CIBERSORT 就工作在非对数尺度）
bulk = sig @ truth
bulk *= rng.lognormal(0, 0.18, size=bulk.shape)
bulk = np.clip(bulk, 0.01, None)
# 打乱基因顺序，模拟真实表格
order = rng.permutation(len(genes))
genes = [genes[i] for i in order]
sig, bulk = sig[order], bulk[order]


def wcsv(name, header, rows):
    with open(os.path.join(OUT, name), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


wcsv("demo_signature.csv", ["gene"] + types,
     [[g] + [round(float(v), 4) for v in sig[i]] for i, g in enumerate(genes)])
wcsv("demo_bulk.csv", ["gene"] + samples,
     [[g] + [round(float(v), 4) for v in bulk[i]] for i, g in enumerate(genes)])
wcsv("demo_group.csv", ["sample", "group"], [[s, g] for s, g in zip(samples, groups)])
wcsv("demo_truth.csv", ["cellType"] + samples,
     [[t] + [round(float(truth[j, k]), 4) for k in range(len(samples))] for j, t in enumerate(types)])

print("genes", len(genes), "types", len(types), "samples", len(samples))
print("bulk 范围", round(float(bulk.min()), 2), "~", round(float(bulk.max()), 2))
print("真值（AMI1 / HD1）:")
for j, t in enumerate(types):
    print("  %-16s %.3f / %.3f" % (t, truth[j, 0], truth[j, 6]))
print("写出到", OUT)
