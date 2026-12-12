# -*- coding: utf-8 -*-
"""矩形分组进化树绘图：UPGMA 树（枝/标签按组着色）+ 组间距离热图"""
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from matplotlib.lines import Line2D
from scipy.cluster.hierarchy import leaves_list

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.facecolor"] = "white"
plt.rcParams["axes.facecolor"] = "white"
plt.rcParams["axes.edgecolor"] = "#B8C4CE"
plt.rcParams["axes.labelcolor"] = "#1F2D3A"
plt.rcParams["text.color"] = "#1F2D3A"
plt.rcParams["xtick.color"] = "#4A5A6A"
plt.rcParams["ytick.color"] = "#4A5A6A"
plt.rcParams["savefig.dpi"] = 300
plt.rcParams["savefig.bbox"] = "tight"

OUT = Path(r"D:\kunai\data\矩形分组进化树_output")
INK = "#3C4A57"
PALETTE = {"A": "#2AB7A9", "B": "#8FB7DF", "C": "#4C9F70", "D": "#F08A5D",
           "E": "#4C6FA8", "F": "#C97BB0", "G": "#B6C94A"}

Z = np.load(OUT / "linkage.npy")
sg = pd.read_csv(OUT / "sample_group.csv")
Ddf = pd.read_csv(OUT / "bray_curtis_distance.csv", index_col=0)
samples = list(Ddf.columns)
gmap = dict(zip(sg["sample"], sg["group"]))
labels = np.array([gmap[s] for s in samples])
groups = sorted(set(labels))
Dmax = float(Z[:, 2].max())

n = len(samples)
order = leaves_list(Z)
ypos = {int(order[i]): float(n - 1 - i) for i in range(n)}
xpos = {i: Dmax for i in range(n)}

fig, ax = plt.subplots(figsize=(9.4, 11.6))

# 画枝
for k, (a, b, dist, cnt) in enumerate(Z):
    a, b = int(a), int(b)
    xk = Dmax - dist
    ya, yb = ypos[a], ypos[b]
    ax.plot([xk, xk], [ya, yb], color=INK, lw=1.15, zorder=2, solid_capstyle="round")
    for child, y in ((a, ya), (b, yb)):
        is_leaf = child < n
        col = PALETTE[labels[child]] if is_leaf else INK
        lw = 1.9 if is_leaf else 1.15
        ax.plot([xk, xpos[child]], [y, y], color=col, lw=lw, zorder=3,
                solid_capstyle="round")
    ypos[n + k] = (ya + yb) / 2
    xpos[n + k] = xk

# 叶标签
for i, s in enumerate(samples):
    y = ypos[i]
    ax.text(Dmax + Dmax * 0.022, y, s, va="center", ha="left", fontsize=7.8,
            color=PALETTE[gmap[s]], fontweight="bold")

# 左侧组条 + 组名
for g in groups:
    ys = [ypos[i] for i, s in enumerate(samples) if gmap[s] == g]
    y0, y1 = min(ys) - 0.42, max(ys) + 0.42
    ax.add_patch(Rectangle((-Dmax * 0.055, y0), Dmax * 0.028, y1 - y0,
                           color=PALETTE[g], clip_on=False, zorder=4))
    ax.text(-Dmax * 0.075, (y0 + y1) / 2, g, ha="right", va="center",
            fontsize=12.5, fontweight="bold", color=PALETTE[g])

# 标尺
sb = 0.2
y0 = -1.15
ax.plot([0, sb], [y0, y0], color=INK, lw=2.4, clip_on=False)
ax.plot([0, 0], [y0 - 0.3, y0 + 0.3], color=INK, lw=1.3, clip_on=False)
ax.plot([sb, sb], [y0 - 0.3, y0 + 0.3], color=INK, lw=1.3, clip_on=False)
ax.text(sb / 2, y0 + 0.34, "Bray-Curtis = 0.2", ha="center", va="bottom",
        fontsize=9.5, color="#4A5A6A", clip_on=False)

ax.set_xlim(-Dmax * 0.10, Dmax * 1.42)
ax.set_ylim(-2.6, n - 0.2)
ax.set_yticks([])
ax.set_xlabel("Bray-Curtis 距离（UPGMA / average linkage）", fontsize=11)
for sp in ["top", "right", "left"]:
    ax.spines[sp].set_visible(False)
ax.set_title("矩形分组进化树：56 个样本 · 7 个分组 · 7 组均为单系",
             loc="left", fontsize=13.5, fontweight="bold", pad=14)
fig.savefig(OUT / "fig1_grouped_tree.png")
plt.close(fig)

# ---------------- Figure 2: 组间距离热图 ----------------
M = np.zeros((len(groups), len(groups)))
for i, gi in enumerate(groups):
    for j, gj in enumerate(groups):
        idx_i = [k for k, s in enumerate(samples) if labels[k] == gi]
        idx_j = [k for k, s in enumerate(samples) if labels[k] == gj]
        sub = Ddf.values[np.ix_(idx_i, idx_j)]
        if i == j:
            iu = np.triu_indices_from(sub, k=1)
            M[i, j] = sub[iu].mean()
        else:
            M[i, j] = sub.mean()

fig, ax = plt.subplots(figsize=(6.4, 5.4))
im = ax.imshow(M, cmap="YlOrRd", vmin=0, vmax=M.max())
for i in range(len(groups)):
    for j in range(len(groups)):
        ax.text(j, i, f"{M[i, j]:.2f}", ha="center", va="center", fontsize=9.5,
                color="white" if M[i, j] > M.max() * 0.62 else "#33404C",
                fontweight="bold" if i == j else "normal")
ax.set_xticks(range(len(groups)))
ax.set_xticklabels(groups, fontsize=11)
ax.set_yticks(range(len(groups)))
ax.set_yticklabels(groups, fontsize=11)
ax.set_xlabel("分组")
ax.set_ylabel("分组")
ax.set_title("组内（对角）与组间平均 Bray-Curtis 距离", loc="left",
             fontsize=12.5, fontweight="bold", pad=10)
cb = fig.colorbar(im, ax=ax, fraction=0.045, pad=0.03)
cb.set_label("平均距离", fontsize=9.5)
cb.ax.tick_params(labelsize=9)
for sp in ax.spines.values():
    sp.set_visible(False)
fig.savefig(OUT / "fig2_group_distance_heatmap.png")
plt.close(fig)

print("saved fig1, fig2")
print("group mean distance matrix:")
print(pd.DataFrame(M, index=groups, columns=groups).round(3).to_string())
