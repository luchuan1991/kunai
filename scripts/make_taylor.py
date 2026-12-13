# -*- coding: utf-8 -*-
"""
泰勒图（Taylor diagram）
数据：data/regression/泰勒图.xlsx（group, 观测值, 模型预测值）

注意：本文件各组的「观测值」不是同一序列（组均值 199.7 / 250.2 / 250.0 / 249.7），
一张泰勒图上不存在公共 REF。因此按「标准化 = 是」出图：每组各自除以本组 REF 的标准差，
REF 归一为 1.0，模型点落在 (s_m/s_ref, arccos R)。
"""
import os
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

OUT = r"D:/kunai"
F = os.path.join(OUT, "data", "regression", "泰勒图.xlsx")

COLORS = ["#7B5CA8", "#3D8BF2", "#E8912B", "#57BD84", "#D9534F", "#4FBEC9"]
C_REF = "#1A1A1A"
C_RMSE = "#D9534F"

d = pd.read_excel(F)
d.columns = ["group", "obs", "mod"]

rows = []
for g, sub in d.groupby("group", sort=False):
    o = sub["obs"].astype(float).to_numpy()
    m = sub["mod"].astype(float).to_numpy()
    so, sm = o.std(ddof=1), m.std(ddof=1)
    R = float(np.corrcoef(o, m)[0, 1])
    rmse = float(np.sqrt(np.mean((m - o) ** 2)))
    rmse_c = float(np.sqrt(sm ** 2 + so ** 2 - 2 * R * sm * so))
    rows.append(dict(group=g, n=len(o), so=so, sm=sm, sn=sm / so, R=R,
                     rmse=rmse, rmse_c=rmse_c, rmse_n=rmse_c / so,
                     bias=float(np.mean(m - o))))
res = pd.DataFrame(rows)
print(res.round(3).to_string(index=False))

SMIN, SMAX = 0.0, 1.8
fig = plt.figure(figsize=(5.9, 5.5), facecolor="white")
ax = fig.add_axes([0.13, 0.13, 0.82, 0.80])
ax.set_aspect("equal")

# 标准差同心弧
s_ticks = [0.5, 1.0, 1.5]
th = np.linspace(0, np.pi / 2, 200)
for s in s_ticks:
    ax.plot(s * np.cos(th), s * np.sin(th), color="#9A9A9A", lw=0.7, zorder=1)

# 相关系数辐线
r_labels = [0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 0.99]
for rv in r_labels:
    t = np.arccos(rv)
    ax.plot([0, SMAX * np.cos(t)], [0, SMAX * np.sin(t)],
            color="#E3E3E3", lw=0.55, ls=(0, (2, 2)), zorder=1)
    lab = "%.2f" % rv if rv >= 0.9 or rv == 0 else "%.1f" % rv
    lx, ly = 1.86 * np.cos(t), 1.86 * np.sin(t)
    ha = "center"
    va = "center"
    if t < 0.02:
        ha, va = "left", "center"
    elif t > np.pi / 2 - 0.02:
        ha, va = "center", "bottom"
    ax.text(lx, ly, lab, ha=ha, va=va, fontsize=5.6, color="#5A5F66", zorder=6)

# 外框弧
ax.plot(1.80 * np.cos(th), 1.80 * np.sin(th), color="#6E6E6E", lw=0.9, zorder=2)
ax.plot([0, 1.86], [0, 0], color="#6E6E6E", lw=0.9, zorder=2)
ax.plot([0, 0], [0, 1.80], color="#6E6E6E", lw=0.9, zorder=2)

# RMSE 等值线（以 REF=(1,0) 为圆心）
for rv in (0.25, 0.5, 0.75, 1.0):
    t = np.linspace(0, 2 * np.pi, 360)
    xc = 1.0 + rv * np.cos(t)
    yc = rv * np.sin(t)
    mask = (xc >= -0.005) & (yc >= -0.005) & (np.hypot(xc, yc) <= 1.78)
    ax.plot(xc[mask], yc[mask], ls=(0, (4, 3)), color=C_RMSE, lw=0.8, alpha=0.85, zorder=2)
    for ang_deg in (52, 68):
        lx, ly = 1.0 + rv * np.cos(np.deg2rad(ang_deg)), rv * np.sin(np.deg2rad(ang_deg))
        if np.hypot(lx, ly) <= 1.74 and lx <= 1.78 and ly <= 1.78:
            ax.text(lx, ly, "%.2f" % rv, color=C_RMSE, fontsize=5.4, ha="center", va="center",
                    zorder=6, bbox=dict(boxstyle="square,pad=0.10", fc="white", ec="none"))
            break

# REF
ax.scatter([1.0], [0.0], marker="*", s=90, color=C_REF, edgecolor="white", linewidth=0.4, zorder=7)
ax.text(1.045, 0.075, "REF", ha="left", va="bottom", fontsize=6.0, color="#1A1A1A")

# 模型点
for i, r in res.reset_index(drop=True).iterrows():
    t = np.arccos(max(-1.0, min(1.0, r.R)))
    x, y = r.sn * np.cos(t), r.sn * np.sin(t)
    ax.scatter([x], [y], s=52, color=COLORS[i % len(COLORS)], edgecolor="white",
               linewidth=0.7, zorder=8)
    ax.text(x - 0.055, y + 0.055, str(i + 1), fontsize=5.4, color=COLORS[i % len(COLORS)],
            ha="right", va="bottom", zorder=9)

ax.set_xlim(-0.12, 1.95)
ax.set_ylim(-0.16, 2.10)
ax.set_xticks(s_ticks)
ax.set_yticks(s_ticks)
ax.set_xticklabels(["%.1f" % s for s in s_ticks], fontsize=6.4)
ax.set_yticklabels(["%.1f" % s for s in s_ticks], fontsize=6.4)
ax.tick_params(length=2.4, width=0.7, colors="#333333", pad=3)
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
for s in ("left", "bottom"):
    ax.spines[s].set_visible(False)

ax.set_xlabel("Standard deviation (normalized)", fontsize=7.6, color="#2F2F2F", labelpad=6)
ax.set_ylabel("Standard deviation (normalized)", fontsize=7.6, color="#2F2F2F", labelpad=6)
ax.text(0.55, 2.02, "Correlation", fontsize=7.4, color="#2F2F2F", ha="center", va="bottom")

handles = [Line2D([], [], marker="o", ls="none", markersize=4.6,
                  markerfacecolor=COLORS[i % len(COLORS)], markeredgecolor="white",
                  label=r.group) for i, r in res.reset_index(drop=True).iterrows()]
handles.append(Line2D([], [], marker="*", ls="none", markersize=5.6, color=C_REF, label="REF"))
handles.append(Line2D([], [], ls=(0, (3, 2.5)), lw=0.8, color=C_RMSE, label="RMSE"))
leg = ax.legend(handles=handles, loc="upper right", bbox_to_anchor=(0.985, 0.985),
                frameon=False, fontsize=6.4, handletextpad=0.5, labelspacing=0.45,
                borderpad=0.2)
leg.set_zorder(10)

base = os.path.join(OUT, "泰勒图")
fig.savefig(base + ".png", dpi=300, facecolor="white")
fig.savefig(base + ".pdf", facecolor="white")
fig.savefig(base + ".svg", facecolor="white")
fig.savefig(base + ".tif", dpi=300, facecolor="white", pil_kwargs={"compression": "tiff_lzw"})
plt.close(fig)

from PIL import Image
for ext in (".png", ".tif"):
    im = Image.open(base + ext).convert("RGB")
    im.save(base + ext, dpi=(300, 300),
            **({"compression": "tiff_lzw"} if ext == ".tif" else {}))

print("saved:", base + ".png/.pdf/.svg/.tif")
