"""GGE 双标图（which-won-where）平台卡片复现。

数据：data/regression/GGE双标图.xlsx，18 环境（行）× 9 基因型（列）。
参数：中心化 = tester、标准化 = none、SVP = column。

平台实际口径（由 58.90%/19.15% 与基因型坐标逐点反解得到）：
    M = Y - 各基因型均值              （去掉基因型主效应）
    M = U S V'，基因型得分 = V·S，环境得分 = U·S^0.5
平台的多边形画在「行」上（本数据里行是环境），与 which-won-where 的
常规含义（多边形顶点应为基因型）相反，此处按平台原样复现。
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.spatial import ConvexHull

XLSX = "data/regression/GGE双标图.xlsx"
OUT = Path("figures/GGE双标图_平台复现")

plt.rcParams.update({"font.family": "Arial", "font.size": 7.5,
                     "axes.linewidth": 0.8})

C_GEN, C_ENV, C_RAY = "#4444FD", "#71B36D", "#FF0000"

df = pd.read_excel(XLSX)
envs = df["name"].tolist()
gens = list(df.columns[1:])
Y = df.iloc[:, 1:].to_numpy(float)

M = Y - Y.mean(0, keepdims=True)
U, S, Vt = np.linalg.svd(M, full_matrices=False)
var = S ** 2 / (S ** 2).sum() * 100

G = Vt.T[:, :2] * S[:2]
E = U[:, :2] * np.sqrt(S[:2])

hull = ConvexHull(E)
hv = list(hull.vertices)
ang = lambda v: np.degrees(np.arctan2(v[1], v[0])) % 360

rays = []
for k in range(len(hv)):
    a, b = E[hv[k]], E[hv[(k + 1) % len(hv)]]
    n = np.array([-(b - a)[1], (b - a)[0]])
    n = n / np.linalg.norm(n)
    if n @ a > 0:
        n = -n
    rays.append(n)
rays.sort(key=ang)

print(f"PC1={var[0]:.2f}%  PC2={var[1]:.2f}%")
print("多边形顶点（平台画在行=环境上）:", [envs[j] for j in hv])
print("基因型坐标:")
for j, g in enumerate(gens):
    print(f"  {g:5s} {G[j,0]:7.3f} {G[j,1]:7.3f}")

fig = plt.figure(figsize=(5.7, 5.2), dpi=300, facecolor="white")
ax = fig.add_axes([0.105, 0.105, 0.855, 0.855])

ax.axhline(0, color="#222222", lw=0.8, zorder=1)
ax.axvline(0, color="#222222", lw=0.8, zorder=1)

L = 5.0
for n in rays:
    ax.plot([0, n[0] * L], [0, n[1] * L], color=C_RAY, lw=1.0,
            ls=(0, (1.8, 1.8)), zorder=2)

poly = E[hv + [hv[0]]]
ax.plot(poly[:, 0], poly[:, 1], color="#111111", lw=1.3, zorder=4)

# 环境标签防重叠：按候选方位贪心选位
placed = []
CAND = [(0.05, 0.06), (0.05, -0.11), (-0.05, 0.07), (-0.05, -0.12),
        (0.12, 0.16), (0.12, -0.21), (-0.12, 0.17), (-0.12, -0.22),
        (0.20, 0.26), (0.20, -0.31), (-0.20, 0.27), (-0.20, -0.32)]
for i, e in enumerate(envs):
    ax.plot(E[i, 0], E[i, 1], "o", ms=2.6, color=C_ENV, zorder=5)
    w, h = 0.075 * len(e), 0.075
    best = CAND[0]
    for dx, dy in CAND:
        x0 = E[i, 0] + dx if dx > 0 else E[i, 0] + dx - w
        y0 = E[i, 1] + dy
        box = (x0, y0, x0 + w, y0 + h)
        if not any(not (box[2] < b[0] or box[0] > b[2] or
                        box[3] < b[1] or box[1] > b[3]) for b in placed):
            best = (dx, dy)
            placed.append(box)
            break
        placed.append(box) if False else None
    dx, dy = best
    ax.text(E[i, 0] + dx, E[i, 1] + dy, e, color=C_ENV, fontsize=6.0,
            ha="left" if dx > 0 else "right", va="bottom", zorder=5)

for j, g in enumerate(gens):
    ax.plot(G[j, 0], G[j, 1], "o", ms=3.6, color=C_GEN, zorder=6)
    ax.text(G[j, 0] + 0.06, G[j, 1] + 0.05, g, color=C_GEN, fontsize=7.2,
            ha="left", va="bottom", zorder=6)

ax.set_xlim(-3.0, 2.0)
ax.set_ylim(-1.8, 2.0)
ax.set_xlabel(f"Component1({var[0]:.2f}%)", fontsize=8.5, labelpad=4)
ax.set_ylabel(f"Component2({var[1]:.2f}%)", fontsize=8.5, labelpad=4)
ax.tick_params(labelsize=7.5, length=2.8, width=0.8, pad=3)
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
for s in ("left", "bottom"):
    ax.spines[s].set_color("#333333")

OUT.mkdir(parents=True, exist_ok=True)
base = OUT / "GGE双标图_哪个胜出"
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
