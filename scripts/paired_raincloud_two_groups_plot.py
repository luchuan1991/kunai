# -*- coding: utf-8 -*-
"""
两组配对云雨图（每个 x 分组：半小提琴 + 两个箱线 + 两列配对散点）
输入：data/charts/box_violin/两组配对云雨图.xlsx（Group / TissueA / TissueB）
输出：figures/两组配对云雨图_平台复现/ 四件套
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Polygon, Rectangle
from PIL import Image
from scipy.stats import gaussian_kde

ROOT = Path(r"D:\kunai")
OUT = ROOT / "figures" / "两组配对云雨图_平台复现"
OUT.mkdir(parents=True, exist_ok=True)

df = pd.read_excel(ROOT / "data" / "charts" / "box_violin" / "两组配对云雨图.xlsx")
GROUPS = list(dict.fromkeys(df["Group"]))
C = {"A": dict(fill="#F5E18A", edge="#E3BE3F", dot="#F0C93A"),
     "B": dict(fill="#9AC0E5", edge="#5C8FC4", dot="#4E8FCC")}
C_TISSUE = {"TissueA": "A", "TissueB": "B"}

# 组内各元素的横向偏移（类别单位），第二个分组镜像
OFF = {"violin": 0.29, "boxA": 0.24, "boxB": 0.15, "ptA": 0.05, "ptB": -0.07}
H_VIOL = 0.165          # 半小提琴最大半宽（类别单位）
BOX_W = 0.062
RNG = np.random.default_rng(20261126)

fig = plt.figure(figsize=(6.4, 6.2), facecolor="white")
ax = fig.add_axes([0.095, 0.085, 0.88, 0.89])
ax.set_xlim(0.40, len(GROUPS) + 0.62)
ax.set_ylim(0, 100)


def viol(xbase, v, color, side):
    """半小提琴：flat 边在 xbase，向 side(+1 右 / -1 左) 鼓出"""
    bw = 0.9 * min(v.std(ddof=1), (np.percentile(v, 75) - np.percentile(v, 25)) / 1.34) \
        * len(v) ** (-0.2)
    kde = gaussian_kde(v, bw_method=bw / np.sqrt(np.var(v, ddof=1)))
    gy = np.linspace(max(0.0, v.min() - 0.7 * bw), min(100.0, v.max() + 1.7 * bw), 300)
    d = kde(gy)
    d = d / d.max() * H_VIOL
    k = max(3, int(0.05 * len(gy)))          # 两端收尖，避免平口
    d[:k] *= np.linspace(0, 1, k) ** 0.7
    d[-k:] *= np.linspace(1, 0, k) ** 0.7
    ax.add_patch(Polygon(np.c_[np.r_[xbase + side * d, np.full_like(gy, xbase)[::-1]],
                               np.r_[gy, gy[::-1]]],
                         closed=True, fc=color["fill"], ec=color["edge"], lw=0.6, zorder=2))


def box(xc, v, color, mirror):
    q1, q2, q3 = np.percentile(v, [25, 50, 75])
    iqr = q3 - q1
    lo, hi = max(0, max(v.min(), q1 - 1.5 * iqr)), min(100, min(v.max(), q3 + 1.5 * iqr))
    ax.add_line(Line2D([xc, xc], [lo, hi], color=color["edge"], lw=0.9, zorder=4))
    ax.add_patch(Rectangle((xc - BOX_W / 2, q1), BOX_W, q3 - q1,
                           fc=color["fill"], ec=color["edge"], lw=0.9, zorder=5))
    ax.add_line(Line2D([xc - BOX_W / 2, xc + BOX_W / 2], [q2, q2],
                       color=color["edge"], lw=1.1, zorder=6))


for gi, g in enumerate(GROUPS):
    xi = gi + 1.0
    s = df[df["Group"] == g].reset_index(drop=True)
    side = -1 if gi == 0 else 1                      # A 向左，B 向右
    xv = xi + side * OFF["violin"]
    xbA = xi + side * OFF["boxA"]
    xbB = xi + side * OFF["boxB"]
    xpA = xi + side * OFF["ptA"]
    xpB = xi + side * OFF["ptB"]

    # 连线（先画，压在点下面）
    for _, r in s.iterrows():
        ax.add_line(Line2D([xpA, xpB], [r.TissueA, r.TissueB], color="#D4D4D4", lw=0.55, zorder=1))

    # 半小提琴：黄（TissueA）在后，蓝（TissueB）在前
    viol(xv, s["TissueA"].to_numpy(float), C["A"], side)
    viol(xv, s["TissueB"].to_numpy(float), C["B"], side)

    # 箱线
    box(xbA, s["TissueA"].to_numpy(float), C["A"], side)
    box(xbB, s["TissueB"].to_numpy(float), C["B"], side)

    # 散点
    ax.scatter(xpA + RNG.uniform(-0.045, 0.045, len(s)), s["TissueA"], s=20,
               facecolor=C["A"]["dot"], edgecolor="white", linewidth=0.7, zorder=7)
    ax.scatter(xpB + RNG.uniform(-0.045, 0.045, len(s)), s["TissueB"], s=20,
               facecolor=C["B"]["dot"], edgecolor="white", linewidth=0.7, zorder=7)

# ------------------------------------------------------------------ 轴
for sp in ("top", "right"):
    ax.spines[sp].set_visible(False)
for sp in ("left", "bottom"):
    ax.spines[sp].set_color("#4A4A4A")
    ax.spines[sp].set_linewidth(0.9)
ax.set_yticks(np.arange(0, 101, 20))
ax.set_yticklabels([f"{t:g}" for t in np.arange(0, 101, 20)],
                   family="Arial", fontsize=7.2, color="#222222")
ax.set_xticks(range(1, len(GROUPS) + 1))
ax.set_xticklabels(GROUPS, family="Arial", fontsize=7.6, color="#222222")
ax.tick_params(axis="both", length=3.2, width=0.9, color="#4A4A4A", pad=3)

leg = ax.legend(handles=[Line2D([], [], marker="s", ls="", markersize=7,
                               markerfacecolor=C[k]["dot"], markeredgecolor="none",
                               label=f"Tissue{k}") for k in ("A", "B")],
                title="group", loc="upper right", bbox_to_anchor=(1.0, 1.02),
                frameon=False, fontsize=7.6, title_fontsize=8.0,
                handletextpad=0.4, labelspacing=0.4, borderpad=0.1)
leg.get_title().set_family("Arial")
leg.get_title().set_fontweight("bold")
for t in leg.get_texts():
    t.set_family("Arial")

# ------------------------------------------------------------------ 输出
fig.savefig(OUT / "两组配对云雨图.pdf", facecolor="white")
fig.savefig(OUT / "两组配对云雨图.svg", facecolor="white")
tmp = OUT / "_tmp.png"
fig.savefig(tmp, dpi=300, facecolor="white")
im = Image.open(tmp).convert("RGB")
im.save(OUT / "两组配对云雨图.png", dpi=(300, 300))
im.save(OUT / "两组配对云雨图.tif", compression="tiff_lzw", dpi=(300, 300))
tmp.unlink()

print("size", im.size)
for g in GROUPS:
    s = df[df["Group"] == g]
    print(f"{g}: n={len(s)}  A {s.TissueA.mean():.1f}±{s.TissueA.std():.1f}  "
          f"B {s.TissueB.mean():.1f}±{s.TissueB.std():.1f}")
