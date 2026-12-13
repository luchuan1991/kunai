"""箭头 PCA（biplot）平台卡片复现。

数据：data/dimred_cluster/箭头PCA.xlsx：17 个基因（行）× 72 个细胞系（列）；
      data/dimred_cluster/箭头PCA2.xlsx：细胞系 → 亚型（SCNC-N / Y / A / P）。
处理：按基因 z 标准化后对 72 个样本做 PCA，取前两个主成分。
箭头的变量坐标 = 载荷向量 × sqrt(特征值)，再统一放大 k 倍以便与样本点同框；
PC2 取反号以与平台同向（主成分符号本身任意）。
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from sklearn.decomposition import PCA

DATA = "data/dimred_cluster/箭头PCA.xlsx"
META = "data/dimred_cluster/箭头PCA2.xlsx"
OUT = Path("figures/箭头PCA_平台复现")
ARROW_MAX = 2.7          # 最长箭头的长度（与平台一致）

plt.rcParams.update({"font.family": "Arial", "font.size": 8,
                     "axes.linewidth": 0.8})

COLORS = {"SCNC-N": "#44AAB5", "SCNC-Y": "#FFCE6F",
          "SCNC-A": "#F85C5C", "SCNC-P": "#535DDA"}
C_ARROW, C_LAB = "#B4B4B4", "#1A1A1A"

df = pd.read_excel(DATA)
meta = pd.read_excel(META)
cols = list(df.columns[1:])
genes = list(df["Sample_id"])

X = df[cols].T.to_numpy(float)
sd = X.std(0, ddof=1)
Z = (X - X.mean(0)) / sd

pca = PCA().fit(Z)
S = pca.transform(Z)[:, :2].copy()
S[:, 1] *= -1
var = pca.explained_variance_ratio_ * 100
L = (pca.components_[:2].T * np.sqrt(pca.explained_variance_[:2])) * np.array([1, -1])

k = ARROW_MAX / np.hypot(L[:, 0], L[:, 1]).max()
A = L * k

g = dict(zip(meta["Sample_id"], meta["Subtype"]))
groups = [g[c] for c in cols]
levels = list(dict.fromkeys(groups))

print(f"PC1 {var[0]:.3f}%  PC2 {var[1]:.3f}%")
for i, gn in enumerate(genes):
    print(f"  {gn:8s} 箭头 ({A[i,0]:6.2f},{A[i,1]:6.2f})  长度 {np.hypot(*A[i]):.2f}")

fig = plt.figure(figsize=(5.9, 5.1), dpi=300, facecolor="white")
ax = fig.add_axes([0.085, 0.095, 0.735, 0.885])

ax.axhline(0, color="#CCCCCC", lw=0.7, zorder=1)
ax.axvline(0, color="#CCCCCC", lw=0.7, zorder=1)

for lv in levels:
    m = np.array([x == lv for x in groups])
    ax.scatter(S[m, 0], S[m, 1], s=34, c=COLORS.get(lv, "#888888"),
               alpha=0.92, edgecolors="white", linewidths=0.5, zorder=4)

for i, gn in enumerate(genes):
    ax.annotate("", xy=(A[i, 0], A[i, 1]), xytext=(0, 0),
                arrowprops=dict(arrowstyle="-|>", color=C_ARROW, lw=0.8,
                                shrinkA=0, shrinkB=0, mutation_scale=7),
                zorder=3)

# 标签：沿箭头方向外推，再按重叠情况微调
placed = []
for i, gn in enumerate(genes):
    d = A[i] / np.hypot(*A[i])
    base = A[i] + d * 0.10
    w0, h0 = 0.115 * len(gn), 0.30
    for t in [(0, 0), (0, 0.30), (0, -0.34), (0.45, 0), (-0.45, 0),
              (0.45, 0.30), (-0.45, 0.30), (0.45, -0.34), (-0.45, -0.34),
              (0, 0.60), (0, -0.64), (0.80, 0), (-0.80, 0)]:
        x0 = base[0] + t[0] - w0 / 2
        y0 = base[1] + t[1] - h0 / 2
        box = (x0, y0, x0 + w0, y0 + h0)
        if not any(not (box[2] < b[0] or box[0] > b[2] or
                        box[3] < b[1] or box[1] > b[3]) for b in placed):
            placed.append(box)
            if t != (0, 0):
                ax.plot([A[i, 0], base[0] + t[0]], [A[i, 1], base[1] + t[1]],
                        color="#CCCCCC", lw=0.45, zorder=2)
            ax.text(base[0] + t[0], base[1] + t[1], gn, fontsize=5.6,
                    color=C_LAB, ha="center", va="center",
                    fontweight="bold", zorder=6)
            break

ax.set_xlim(-5.6, 6.4)
ax.set_ylim(-4.6, 4.6)
ax.set_xlabel(f"PC1({var[0]:.2f}%)", fontsize=9, labelpad=5)
ax.set_ylabel(f"PC2({var[1]:.2f}%)", fontsize=9, labelpad=5)
ax.tick_params(labelsize=7.2, length=2.6, width=0.7, pad=3)
for s in ax.spines.values():
    s.set_color("#AAAAAA")
    s.set_linewidth(0.8)

handles = [Line2D([], [], marker="o", ls="none", ms=5.5, alpha=0.92,
                  markerfacecolor=COLORS.get(lv, "#888888"),
                  markeredgecolor="white", label=lv) for lv in levels]
ax.legend(handles=handles, loc="center left", bbox_to_anchor=(1.015, 0.5),
          frameon=False, fontsize=7.2, handletextpad=0.35, labelspacing=0.5,
          borderaxespad=0)

OUT.mkdir(parents=True, exist_ok=True)
base = OUT / "箭头PCA_基因载荷双标图"
fig.savefig(base.with_suffix(".png"), dpi=300)
fig.savefig(base.with_suffix(".pdf"))
fig.savefig(base.with_suffix(".svg"))
fig.savefig(base.with_suffix(".tif"), dpi=300, format="tiff",
            pil_kwargs={"compression": "tiff_lzw"})

from PIL import Image
for ext in ("png", "tif"):
    f = base.with_suffix("." + ext)
    im = Image.open(f).convert("RGBA")
    bg = Image.new("RGB", im.size, (255, 255, 255))
    bg.paste(im, mask=im.split()[3])
    bg.save(f, dpi=(300, 300))
print("saved:", base.with_suffix(".png"))
