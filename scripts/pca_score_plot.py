"""PCA（权重 + 综合得分）平台卡片复现。

12 项指标（X1—X12）、26 个年份（1992—2017）。
参数：归一化=是（z-score 标准化）、中心化=是。
按特征根 > 1 保留前 3 个主成分，权重 = 各主成分方差解释率 / 前 3 者之和，
综合得分 = Σ 权重 × 主成分得分。
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.decomposition import PCA
from sklearn.preprocessing import StandardScaler

XLSX = "data/dimred_cluster/PCA(权重+综合得分).xlsx"
OUT = Path("figures/PCA综合得分_平台复现")

plt.rcParams.update({
    "font.family": "Arial",
    "font.size": 7.5,
    "axes.linewidth": 0.8,
    "xtick.direction": "out",
    "ytick.direction": "out",
})

COLORS = {"PC1": "#749BCA", "PC2": "#CD7674", "PC3": "#B1C97D",
          "comprehensive score": "#D98C8A"}
MARKERS = {"PC1": "o", "PC2": "s", "PC3": "o", "comprehensive score": "*"}
MS = {"PC1": 3.6, "PC2": 3.4, "PC3": 3.4, "comprehensive score": 6.0}
LW = {"PC1": 1.2, "PC2": 1.2, "PC3": 1.2, "comprehensive score": 1.5}

df = pd.read_excel(XLSX)
years = df["year"].to_numpy()
X = df.iloc[:, 1:].to_numpy(float)
n, p = X.shape

Xs = StandardScaler().fit_transform(X)
pca = PCA().fit(Xs)
lam = pca.explained_variance_
ratio = pca.explained_variance_ratio_
S = pca.transform(Xs)

k = int((lam > 1).sum())
S = S[:, :k].copy()
S[:, 0] = -S[:, 0]        # 主成分符号任意，取与平台一致的朝向
w = lam[:k] / lam[:k].sum()
score = S @ w

print(f"n={n} p={p}")
print("特征根", np.round(lam, 3))
print("方差解释率 %", np.round(ratio * 100, 2))
print("累计 %", np.round(np.cumsum(ratio) * 100, 2))
print(f"保留主成分数（特征根>1）: {k}")
for i in range(k):
    print(f"  PC{i+1}: λ={lam[i]:.4f}  解释率={ratio[i]*100:.2f}%  权重={w[i]:.4f}")
print("综合得分", np.round(score, 2))

fig = plt.figure(figsize=(6.4, 3.55), dpi=300, facecolor="white")
ax = fig.add_axes([0.085, 0.225, 0.725, 0.735])

xpos = np.arange(n)
ax.axhline(0, color="#B0B0B0", lw=0.7, zorder=1)

for i in range(k):
    name = f"PC{i+1}"
    ax.plot(xpos, S[:, i], color=COLORS[name], lw=LW[name], marker=MARKERS[name],
            ms=MS[name], markeredgecolor="none", label=name, zorder=3)
ax.plot(xpos, score, color=COLORS["comprehensive score"],
        lw=LW["comprehensive score"], marker=MARKERS["comprehensive score"],
        ms=MS["comprehensive score"], markeredgecolor="none",
        label="comprehensive score", zorder=4)

ax.set_xlim(-0.6, n - 0.4)
ax.set_ylim(-7, 7)
ax.set_yticks(np.arange(-6, 7, 2))
ax.set_xticks(xpos)
ax.set_xticklabels([str(y) for y in years], rotation=90, fontsize=5.6)
ax.tick_params(axis="x", length=2.2, width=0.7, pad=2)
ax.tick_params(axis="y", length=2.6, width=0.8, pad=3, labelsize=7)
ax.set_ylabel("Principal component value", fontsize=8, labelpad=4)
ax.spines["top"].set_visible(False)
ax.spines["right"].set_visible(False)
for s in ("left", "bottom"):
    ax.spines[s].set_color("#333333")
    ax.spines[s].set_linewidth(0.8)

ax.legend(loc="center left", bbox_to_anchor=(1.015, 0.5), frameon=False,
          fontsize=6.8, handlelength=1.4, handletextpad=0.5,
          labelspacing=0.6, borderaxespad=0)

OUT.mkdir(parents=True, exist_ok=True)
base = OUT / "PCA得分_三主成分与综合得分"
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
