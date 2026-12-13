# -*- coding: utf-8 -*-
"""
环形分组云雨图（polar raincloud：箱线 + 抖动散点 + 半小提琴密度）
输入：data/charts/box_violin/环形分组云雨图.xlsx（12 组 × 50 值）+ 环形分组云雨图1.xlsx（ID → groups）
输出：figures/环形分组云雨图_平台复现/ 四件套
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import Polygon
from PIL import Image
from scipy.stats import gaussian_kde

ROOT = Path(r"D:\kunai")
OUT = ROOT / "figures" / "环形分组云雨图_平台复现"
OUT.mkdir(parents=True, exist_ok=True)

vals = pd.read_excel(ROOT / "data" / "charts" / "box_violin" / "环形分组云雨图.xlsx")
grp = pd.read_excel(ROOT / "data" / "charts" / "box_violin" / "环形分组云雨图1.xlsx")
GMAP = dict(zip(grp["ID"], grp["groups"]))
COLS = list(vals.columns)
COL = {"T1": "#4F91D1", "T2": "#EDC933", "T3": "#95D9C7", "T4": "#EE7F7D"}
EDGE = {k: matplotlib.colors.to_hex(tuple(c * 0.55 for c in matplotlib.colors.to_rgb(v)))
        for k, v in COL.items()}

# ------------------------------------------------------------------ 极坐标几何
THETA0 = 120.0          # groupA 的方位角（自东逆时针）
STEP = 30.0
RLIM = (-30.0, 64.0)
RTICKS = [-20, 0, 20, 40, 60]
D_BOX = 7.0             # 箱体中心偏离扇区中心的角度（°）
BOX_HW = 4.6
D_PET = -5.5            # 密度基线角度（°）
PET_W = 7.4             # 密度最大宽度（°）
JIT = 5.8               # 散点抖动半角（°）

fig = plt.figure(figsize=(7.0, 6.6), facecolor="white")
ax = fig.add_axes([0.075, 0.055, 0.85, 0.89], projection="polar")
ax.set_theta_zero_location("E")
ax.set_theta_direction(1)
ax.set_ylim(*RLIM)
ax.set_xticks([])
ax.set_yticks([])
ax.spines["polar"].set_visible(False)
ax.grid(False)

th = np.linspace(0, 2 * np.pi, 721)

# 同心虚线圆 + 径向刻度文字（135° 方向）
for rt in RTICKS:
    ax.plot(th, np.full_like(th, rt), color="#C9C9C9", lw=0.7,
            ls=(0, (5, 4)), zorder=0)
for rt in RTICKS:
    ax.text(np.deg2rad(133.5), rt, f"{rt:g}", ha="center", va="center",
            fontsize=6.9, family="Arial", color="#333333", zorder=6,
            bbox=dict(fc="white", ec="none", pad=0.3), alpha=1.0)

for i, g in enumerate(COLS):
    c_deg = THETA0 - STEP * i
    base = np.deg2rad(c_deg)
    v = vals[g].dropna().to_numpy(float)
    tint = GMAP[g]

    # ---- 半小提琴（密度）：基线在 D_PET，向顺时针方向鼓出
    bw = 0.9 * min(v.std(ddof=1), (np.percentile(v, 75) - np.percentile(v, 25)) / 1.34) \
        * len(v) ** (-0.2)
    kde = gaussian_kde(v, bw_method=bw * 1.55 / np.sqrt(np.var(v, ddof=1)))
    rr = np.linspace(v.min() - 3 * bw, v.max() + 3 * bw, 260)
    dd = kde(rr)
    keep = dd > 0.05 * dd.max()
    rr, dd = rr[keep], dd[keep]
    dd = dd / dd.max() * PET_W
    ang = np.deg2rad(D_PET) - np.deg2rad(dd)          # 向顺时针方向鼓出
    a_base = np.full_like(rr, np.deg2rad(D_PET))
    poly = np.c_[np.r_[a_base, ang[::-1]] + base, np.r_[rr, rr[::-1]]]
    ax.add_patch(Polygon(poly, closed=True, fc=COL[tint], ec=EDGE[tint],
                         lw=0.6, alpha=0.75, zorder=2))

    # ---- 箱线
    q1, q2, q3 = np.percentile(v, [25, 50, 75])
    iqr = q3 - q1
    lo, hi = max(v.min(), q1 - 1.5 * iqr), min(v.max(), q3 + 1.5 * iqr)
    bx0, bx1 = np.deg2rad(D_BOX - BOX_HW), np.deg2rad(D_BOX + BOX_HW)
    ax.add_patch(Polygon(np.c_[np.r_[np.full(2, bx0), np.full(2, bx1)] + base,
                               np.r_[q1, q3, q3, q1]],
                         closed=True, fc=COL[tint], ec=EDGE[tint], lw=0.7, zorder=4))
    ax.plot([bx0 + base] * 2, [q1, q3], color=EDGE[tint], lw=1.1, zorder=5)
    ax.plot([(bx0 + bx1) / 2 + base] * 2, [lo, hi], color="#3A3A3A", lw=0.6, zorder=3)

    # ---- 散点
    rng = np.random.default_rng(abs(hash((g, tint))) % 2 ** 32)
    jj = rng.uniform(-JIT, JIT, len(v))
    ax.scatter(base + np.deg2rad(jj), v, s=9, facecolor=COL[tint],
               edgecolor=EDGE[tint], linewidth=0.35, zorder=5, alpha=0.95)

    # ---- 组名（环外，沿切线）
    rt_lab = RLIM[1] + 4.0
    deg = c_deg % 360
    tt = np.array([-np.sin(np.deg2rad(deg)), np.cos(np.deg2rad(deg))])
    if tt[0] < 0:
        tt = -tt
    rot = np.degrees(np.arctan2(tt[1], tt[0]))
    ax.text(np.deg2rad(c_deg), rt_lab, g, rotation=rot, rotation_mode="anchor",
            ha="center", va="center", fontsize=7.6, family="Arial",
            color="#333333", zorder=7, clip_on=False)

# ------------------------------------------------------------------ 中心图例
leg = ax.legend(handles=[plt.Line2D([], [], marker="s", ls="", markersize=5.6,
                                    markerfacecolor=COL[k], markeredgecolor="none", label=k)
                         for k in ["T1", "T2", "T3", "T4"]],
                title="group", loc="center", bbox_to_anchor=(0.545, 0.5), frameon=False, fontsize=6.8,
                title_fontsize=7.0, handletextpad=0.4, labelspacing=0.35,
                borderpad=0.1, handlelength=1.0)
leg.get_title().set_family("Arial")
for t in leg.get_texts():
    t.set_family("Arial")

# ------------------------------------------------------------------ 输出
fig.savefig(OUT / "环形分组云雨图.pdf", facecolor="white")
fig.savefig(OUT / "环形分组云雨图.svg", facecolor="white")
tmp = OUT / "_tmp.png"
fig.savefig(tmp, dpi=300, facecolor="white")
im = Image.open(tmp).convert("RGB")
im.save(OUT / "环形分组云雨图.png", dpi=(300, 300))
im.save(OUT / "环形分组云雨图.tif", compression="tiff_lzw", dpi=(300, 300))
tmp.unlink()

print("size", im.size)
for g in COLS:
    v = vals[g].dropna()
    print(f"{g:7s} {GMAP[g]:3s} n={len(v):2d} med={v.median():5.1f} "
          f"IQR={np.percentile(v,25):.1f}-{np.percentile(v,75):.1f} "
          f"min={v.min():.0f} max={v.max():.0f}")
