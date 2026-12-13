"""PCA（含置信椭圆）平台卡片复现。

数据：data/dimred_cluster/PCA.xlsx：第 1 列 sample，其余 12 列是样本（wt1-3 / apc1-3 /
kras1-3 / apckras1-3），1270 行是"物质"（特征）。
      data/dimred_cluster/PCA2.xlsx：样本 → 组名（缺 wt1，按名称前缀归入 wt，已在输出中注明）。

处理：按特征（1270 个物质）z 标准化 + 中心化，对 12 个样本做 PCA。
置信椭圆：组内 2×2 协方差 + 卡方分位数，半径 = sqrt(chi2.ppf(level, 2))。
注意每组只有 3 个样本，二维协方差仅 2 个自由度，椭圆必然细长，仅作示意。
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Ellipse
from scipy.stats import chi2
from sklearn.decomposition import PCA

DATA = "data/dimred_cluster/PCA.xlsx"
META = "data/dimred_cluster/PCA2.xlsx"
OUT = Path("figures/PCA置信椭圆_平台复现")
LEVEL = 0.95

plt.rcParams.update({"font.family": "Arial", "font.size": 8,
                     "axes.linewidth": 0.8})

PALETTE = ["#F2A34B", "#59C3E0", "#E05A5A", "#7BC67E"]

df = pd.read_excel(DATA)
meta = pd.read_excel(META)
cols = list(df.columns[1:])

gmap = dict(zip(meta.iloc[:, 0], meta.iloc[:, 1]))
for c in cols:                       # 补齐 meta 里缺的样本（如 wt1）
    if c not in gmap:
        base = "".join(ch for ch in c if ch.isalpha())
        for k in gmap:
            if "".join(ch for ch in k if ch.isalpha()) == base:
                gmap[c] = gmap[k]
                break

X = df[cols].T.to_numpy(float)
sd = X.std(0, ddof=1)
keep = sd > 0
Xs = (X[:, keep] - X[:, keep].mean(0)) / sd[keep]

pca = PCA().fit(Xs)
S = pca.transform(Xs)[:, :2]
var = pca.explained_variance_ratio_ * 100

groups = [gmap[c] for c in cols]
levels = list(dict.fromkeys(groups))
gcolor = {lv: PALETTE[i % len(PALETTE)] for i, lv in enumerate(levels)}

print(f"样本 {len(cols)}  特征 {X.shape[1]}（保留 {keep.sum()}）")
print(f"PC1 {var[0]:.2f}%   PC2 {var[1]:.2f}%   合计 {var[:2].sum():.2f}%")
for c, lv, v in zip(cols, groups, S):
    print(f"  {c:9s} {lv:9s} {v[0]:8.2f} {v[1]:8.2f}")

fig = plt.figure(figsize=(4.9, 4.5), dpi=300, facecolor="white")
ax = fig.add_axes([0.115, 0.115, 0.865, 0.865])

ax.axhline(0, color="#BBBBBB", lw=0.7, zorder=1)
ax.axvline(0, color="#BBBBBB", lw=0.7, zorder=1)
ax.grid(color="#EDEDED", lw=0.6, zorder=0)

r = np.sqrt(chi2.ppf(LEVEL, 2))
xmin, xmax = S[:, 0].min(), S[:, 0].max()
ymin, ymax = S[:, 1].min(), S[:, 1].max()
for lv in levels:
    m = np.array([g == lv for g in groups])
    pts = S[m]
    ax.scatter(pts[:, 0], pts[:, 1], s=26, c=gcolor[lv], alpha=0.85,
               edgecolors="white", linewidths=0.5, zorder=4)
    if m.sum() >= 3:
        # 组均值(中心点)的置信椭圆：协方差除以 n
        cov = np.cov(pts.T) / len(pts)
        w, v = np.linalg.eigh(cov)
        order = np.argsort(w)[::-1]
        w, v = w[order], v[:, order]
        ang = np.degrees(np.arctan2(v[1, 0], v[0, 0]))
        e = Ellipse(xy=pts.mean(0), width=2 * r * np.sqrt(w[0]),
                    height=2 * r * np.sqrt(w[1]), angle=ang,
                    facecolor=gcolor[lv], alpha=0.10, edgecolor=gcolor[lv],
                    lw=1.1, zorder=3)
        ax.add_patch(e)
        a_, b_ = r * np.sqrt(w[0]), r * np.sqrt(w[1])
        t = np.linspace(0, 2 * np.pi, 400)
        ex = pts.mean(0)[0] + a_ * np.cos(t) * np.cos(np.radians(ang)) \
            - b_ * np.sin(t) * np.sin(np.radians(ang))
        ey = pts.mean(0)[1] + a_ * np.cos(t) * np.sin(np.radians(ang)) \
            + b_ * np.sin(t) * np.cos(np.radians(ang))
        xmin, xmax = min(xmin, ex.min()), max(xmax, ex.max())
        ymin, ymax = min(ymin, ey.min()), max(ymax, ey.max())
        print(f"  {lv:9s} n={m.sum()}  椭圆长轴 {2*r*np.sqrt(w[0]):.2f} "
              f"短轴 {2*r*np.sqrt(w[1]):.2f}")

px, py = 0.06 * (xmax - xmin), 0.06 * (ymax - ymin)
ax.set_xlim(xmin - px, xmax + px)
ax.set_ylim(ymin - py, ymax + py)
ax.set_xlabel(f"PC1({var[0]:.0f}%)", fontsize=9, labelpad=4)
ax.set_ylabel(f"PC2({var[1]:.0f}%)", fontsize=9, labelpad=4)
ax.tick_params(labelsize=7.5, length=2.8, width=0.8, pad=3)
for s in ax.spines.values():
    s.set_color("#999999")
    s.set_linewidth(0.8)

handles = [Line2D([], [], marker="o", ls="none", ms=5.5, alpha=0.9,
                  markerfacecolor=gcolor[lv], markeredgecolor="none", label=lv)
           for lv in levels]
ax.legend(handles=handles, loc="best", frameon=False, fontsize=7.5,
          handletextpad=0.35, labelspacing=0.4)

OUT.mkdir(parents=True, exist_ok=True)
base = OUT / "PCA_四组置信椭圆"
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
