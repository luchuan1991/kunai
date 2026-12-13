# -*- coding: utf-8 -*-
"""
差异表达雷达图（differential expression radar）
数据：data/differential/差异表达雷达图1.xlsx（表达矩阵 + log2FC/P/FDR）
      data/differential/差异表达雷达图.xlsx（样本-分组，无表头：CSH3→A, DPH1→A, CSK3→B）
输出：PNG / PDF / SVG / TIFF
"""
import os
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from matplotlib.lines import Line2D

OUT = r"D:/kunai"
F_EXPR = os.path.join(OUT, "data", "differential", "差异表达雷达图1.xlsx")
F_GRP = os.path.join(OUT, "data", "differential", "差异表达雷达图.xlsx")

C_GROUP = {"A": "#6BA25E", "B": "#2F6B4F"}
C_UP = "#E8912B"      # log2(fc) > 0
C_DOWN = "#4FBEC9"    # log2(fc) < 0

# ---------------- 读数据 ----------------
expr = pd.read_excel(F_EXPR)
grp_raw = pd.read_excel(F_GRP, header=None)

# 样本 → 分组
groups = {}
for _, row in grp_raw.iterrows():
    s, g = str(row[0]).strip(), str(row[1]).strip()
    if s and g:
        groups.setdefault(g, []).append(s)

samples = [c for c in expr.columns if c not in ("id", "log2(fc)", "PValue", "FDR")]
samples = [s for s in samples if any(s in v for v in groups.values())]
print("groups:", {k: v for k, v in groups.items()}, " samples:", samples)

ids = expr["id"].astype(str).tolist()
lfc = expr["log2(fc)"].astype(float).values
n = len(ids)

# 各组平均表达量
gmean = {}
for g, ss in groups.items():
    ss = [s for s in ss if s in expr.columns]
    if not ss:
        continue
    gmean[g] = expr[ss].astype(float).mean(axis=1).values

R0, R1 = 0.30, 0.72          # 内圈雷达的取值范围
_vals = np.vstack([v for v in gmean.values()])
_row_max = np.maximum(_vals.max(axis=0), 1e-9)     # 每个转录本跨组的最大值
def norm(v):
    """按转录本跨组归一：同一根轴上最大的那组顶到外环，便于读组间相对高低"""
    return R0 + (R1 - R0) * np.clip(v, 0, None) / _row_max

theta = np.linspace(0, 2 * np.pi, n, endpoint=False)
theta_closed = np.append(theta, theta[0])

# ---------------- 画布 ----------------
fig = plt.figure(figsize=(7.0, 6.6), facecolor="white")
ax = fig.add_axes([0.105, 0.085, 0.79, 0.83], projection="polar", facecolor="white")
ax.set_theta_offset(np.pi / 2)
ax.set_theta_direction(-1)
ax.set_ylim(0, 1.02)
ax.set_yticks([0.25, 0.45, 0.65, 0.85])
ax.set_yticklabels([])
ax.set_xticks([])
ax.spines["polar"].set_visible(False)
ax.grid(False)

# 参考圈 + 辐条
for rr in (0.30, 0.45, 0.60, 0.72, 0.86):
    ax.plot(np.linspace(0, 2 * np.pi, 240), np.full(240, rr),
            color="#DCDCDC", lw=0.6, zorder=1)
for t in theta:
    ax.plot([t, t], [0.30, 0.86], color="#EDEDED", lw=0.6, zorder=1)

# 内圈：各组平均表达量多边形
for g, vals in gmean.items():
    r = norm(vals)
    r_closed = np.append(r, r[0])
    ax.fill(theta_closed, r_closed, facecolor=C_GROUP[g], alpha=0.30, zorder=3, lw=0)
    ax.plot(theta_closed, r_closed, color=C_GROUP[g], lw=1.0, zorder=4)

# 外圈：log2(fc) 棒棒糖
base = 0.86
mx = np.nanmax(np.abs(lfc))
for t, v in zip(theta, lfc):
    if not np.isfinite(v):
        continue
    len_ext = 0.10 * abs(v) / mx
    r_dot = base + len_ext
    col = C_UP if v >= 0 else C_DOWN
    ax.plot([t, t], [base, r_dot], color=col, lw=0.7, alpha=0.75, zorder=5)
    ax.scatter([t], [r_dot], s=18 + 150 * (abs(v) / mx) ** 0.8,
               color=col, edgecolor="white", linewidth=0.45, zorder=6)

# 轴标签
for t, name in zip(theta, ids):
    ang = np.degrees(t) % 360
    if ang <= 20 or ang >= 340:
        ha, va = "center", "bottom"
    elif 20 < ang < 160:
        ha, va = "left", "center"
    elif 160 <= ang <= 200:
        ha, va = "center", "top"
    else:
        ha, va = "right", "center"
    ax.text(t, 1.025, name, fontsize=3.7, color="#5A5F66", rotation=0,
            ha=ha, va=va, zorder=7)

# 中心白底 + 图例
tt = np.linspace(0, 2 * np.pi, 160)
ax.fill(tt, np.full(160, 0.30), color="white", zorder=8, lw=0)
ax.text(0.5, 0.552, "Differential (A/B)", transform=ax.transAxes, ha="center",
        va="center", fontsize=5.4, color="#4A4A4A", zorder=9)
ax.scatter([0.455], [0.515], s=18, color=C_GROUP["A"], transform=ax.transAxes, zorder=9,
           edgecolor="white", linewidth=0.3)
ax.text(0.468, 0.515, "A", transform=ax.transAxes, ha="left", va="center",
        fontsize=5.4, color="#4A4A4A", zorder=9)
ax.scatter([0.532], [0.515], s=18, color=C_GROUP["B"], transform=ax.transAxes, zorder=9,
           edgecolor="white", linewidth=0.3)
ax.text(0.545, 0.515, "B", transform=ax.transAxes, ha="left", va="center",
        fontsize=5.4, color="#4A4A4A", zorder=9)

ax.text(0.5, 0.472, "log2(fc)", transform=ax.transAxes, ha="center", va="center",
        fontsize=5.4, color="#4A4A4A", zorder=9)
ax.scatter([0.462], [0.437], s=18, color=C_DOWN, transform=ax.transAxes, zorder=9)
ax.text(0.475, 0.437, "−", transform=ax.transAxes, ha="left", va="center",
        fontsize=5.4, color="#4A4A4A", zorder=9)
ax.scatter([0.528], [0.437], s=18, color=C_UP, transform=ax.transAxes, zorder=9)
ax.text(0.541, 0.437, "+", transform=ax.transAxes, ha="left", va="center",
        fontsize=5.4, color="#4A4A4A", zorder=9)

base_path = os.path.join(OUT, "差异表达雷达图")
fig.savefig(base_path + ".png", dpi=300, facecolor="white")
fig.savefig(base_path + ".pdf", facecolor="white")
fig.savefig(base_path + ".svg", facecolor="white")
fig.savefig(base_path + ".tif", dpi=300, facecolor="white",
            pil_kwargs={"compression": "tiff_lzw"})
plt.close(fig)

from PIL import Image
for ext in (".png", ".tif"):
    im = Image.open(base_path + ext).convert("RGB")
    im.save(base_path + ext, dpi=(300, 300),
            **({"compression": "tiff_lzw"} if ext == ".tif" else {}))

print("saved:", base_path + ".png/.pdf/.svg/.tif")
print("n =", n, " |log2fc| max =", round(float(mx), 2),
      " up:", int((lfc > 0).sum()), " down:", int((lfc < 0).sum()))
for g, v in gmean.items():
    print("  group %s: n_sample=%d, mean expr range %.2f–%.2f"
          % (g, len([s for s in groups[g] if s in expr.columns]), np.min(v), np.max(v)))
