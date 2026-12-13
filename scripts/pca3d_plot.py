"""3D PCA 平台卡片复现。

数据：data/dimred_cluster/3Dpca.xlsx（50 个病毒属 × 10 个样本，第一列是 name）；
      data/dimred_cluster/3Dpca1.xlsx（样本 → color / shape 两个分组列）。
参数：归一化 = 是（按特征 z 标准化）、中心化 = 是。
标准化前先剔除零方差特征（9 个全为 0 的属），否则除零产生 NaN。
分组取 color 列（TCGA-ACC / TCGA-PCPG），标签沿用平台的「组字母_组内序号」。
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from sklearn.decomposition import PCA

DATA = "data/dimred_cluster/3Dpca.xlsx"
META = "data/dimred_cluster/3Dpca1.xlsx"
OUT = Path("figures/3DPCA_平台复现")

plt.rcParams.update({"font.family": "Arial", "font.size": 7.5})

PALETTE = ["#F5A623", "#EF4B4B", "#6B6BE8", "#4BAF8E"]

df = pd.read_excel(DATA)
meta = pd.read_excel(META)
samples = list(df.columns[1:])
X = df.iloc[:, 1:].T.to_numpy(float)

sd = X.std(0, ddof=1)
keep = sd > 0
Xs = (X[:, keep] - X[:, keep].mean(0)) / sd[keep]

pca = PCA().fit(Xs)
S = pca.transform(Xs)[:, :3]
var = pca.explained_variance_ratio_ * 100

grp = dict(zip(meta["name"], meta["color"]))
levels = list(dict.fromkeys(grp[s] for s in samples))
letter_of = {lv: lv.split("-")[-1][0].upper() for lv in levels}
gcolor = {lv: PALETTE[i] for i, lv in enumerate(levels)}
counter = {lv: 0 for lv in levels}
labels = []
for s in samples:
    lv = grp[s]
    counter[lv] += 1
    labels.append(f"{letter_of[lv]}_{counter[lv]}")

print(f"样本 {len(samples)}  特征 {X.shape[1]}（保留 {keep.sum()}）")
print("方差解释率 %", np.round(var[:3], 2))
for s, lb, v in zip(samples, labels, S):
    print(f"  {s:7s} {lb:5s} {v[0]:7.3f} {v[1]:7.3f} {v[2]:7.3f}")

fig = plt.figure(figsize=(5.3, 4.5), dpi=300, facecolor="white")
ax = fig.add_subplot(111, projection="3d")
ax.set_position([0.02, 0.02, 0.92, 0.94])

for lv in levels:
    m = np.array([grp[s] == lv for s in samples])
    ax.scatter(S[m, 0], S[m, 1], S[m, 2], s=52, c=gcolor[lv],
               depthshade=False, edgecolors="white", linewidths=0.4, zorder=3)
from mpl_toolkits.mplot3d import proj3d

dz = np.ptp(S[:, 2])
dx = np.ptp(S[:, 0])
fig.canvas.draw()
proj = [proj3d.proj_transform(v[0], v[1], v[2], ax.get_proj())[:2] for v in S]
shift = np.zeros(len(S))
for i in range(len(S)):
    for j in range(len(S)):
        if j <= i:
            continue
        if abs(proj[i][0] - proj[j][0]) < 0.055 and abs(proj[i][1] - proj[j][1]) < 0.045:
            shift[i] = -0.9
            shift[j] = +0.9

for i, (lb, v) in enumerate(zip(labels, S)):
    ax.text(v[0] + shift[i], v[1], v[2] + 0.07 * dz, lb, fontsize=6.2,
            color="#333333", ha="center", va="bottom", zorder=5)

ax.set_xlabel(f"PC1({var[0]:.0f}%)", fontsize=8.5, labelpad=3)
ax.set_ylabel(f"PC2({var[1]:.0f}%)", fontsize=8.5, labelpad=8)
ax.set_zlabel(f"PC3({var[2]:.0f}%)", fontsize=8.5, labelpad=3)

for axis in (ax.xaxis, ax.yaxis, ax.zaxis):
    axis.pane.set_facecolor((1, 1, 1, 0))
    axis.pane.set_edgecolor("#BBBBBB")
    axis._axinfo["grid"]["color"] = (0.82, 0.82, 0.82, 1)
    axis._axinfo["grid"]["linewidth"] = 0.5
    axis._axinfo["axisline"]["color"] = (0.25, 0.25, 0.25, 1)
    axis._axinfo["tick"]["linewidth"][True] = 0.5
    axis._axinfo["tick"]["linewidth"][False] = 0.5

ax.tick_params(labelsize=6.5, pad=1, width=0.5)
ax.view_init(elev=18, azim=-62)
ax.set_box_aspect(None, zoom=0.95)

handles = [Line2D([], [], marker="o", ls="none", ms=6,
                  markerfacecolor=gcolor[lv], markeredgecolor="none", label=lv)
           for lv in levels]
fig.legend(handles=handles, loc="upper left", bbox_to_anchor=(0.012, 0.995),
           frameon=False, fontsize=7, handletextpad=0.35, labelspacing=0.4,
           borderaxespad=0)

OUT.mkdir(parents=True, exist_ok=True)
base = OUT / "3DPCA_三主成分散点"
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
