# -*- coding: utf-8 -*-
"""
趋势云雨图（上下两视角：纵向 / 横向 云雨图 + 组均值趋势虚线）
输入：data/charts/box_violin/趋势云雨图.xlsx（Group / T / HSC / pDC）
输出：figures/趋势云雨图_平台复现/ 四件套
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
OUT = ROOT / "figures" / "趋势云雨图_平台复现"
OUT.mkdir(parents=True, exist_ok=True)

df = pd.read_excel(ROOT / "data" / "charts" / "box_violin" / "趋势云雨图.xlsx")
CATS = ["T", "HSC", "pDC"]
GRPS = list(dict.fromkeys(df["Group"]))
COL = {GRPS[0]: dict(fill="#7EA6E8", edge="#4A7BC8", dot="#4A7BC8", name="T1"),
       GRPS[1]: dict(fill="#F2A184", edge="#D0603F", dot="#E8603C", name="T2")}

H_VIOL, BOX_W, EB_W = 0.155, 0.055, 0.022
RNG = np.random.default_rng(7)
C_TREND = "#8C8C8C"

fig = plt.figure(figsize=(6.3, 7.4), facecolor="white")
axT = fig.add_axes([0.115, 0.575, 0.60, 0.375])     # 上：纵向
axB = fig.add_axes([0.115, 0.085, 0.60, 0.375])     # 下：横向
YT = np.arange(0, 101, 20)


def half_viol(xb, v, c, side, horiz=False, ax=None, width=None):
    bw = 0.9 * min(v.std(ddof=1), (np.percentile(v, 75) - np.percentile(v, 25)) / 1.34) \
        * len(v) ** (-0.2)
    kde = gaussian_kde(v, bw_method=bw / np.sqrt(np.var(v, ddof=1)))
    g = np.linspace(max(0, v.min() - 0.5 * bw), min(100, v.max() + 1.0 * bw), 260)
    d = kde(g)
    d = d / d.max() * (H_VIOL if width is None else width)
    k = max(4, int(0.09 * len(g)))
    d[:k] *= np.linspace(0, 1, k)
    d[-k:] *= np.linspace(1, 0, k)
    if horiz:
        xs = np.r_[g, g[::-1]]
        ys = np.r_[xb + side * d, np.full_like(g, xb)[::-1]]
    else:
        xs = np.r_[xb + side * d, np.full_like(g, xb)[::-1]]
        ys = np.r_[g, g[::-1]]
    ax.add_patch(Polygon(np.c_[xs, ys], closed=True, fc=c["fill"], ec=c["edge"],
                         lw=0.55, alpha=0.95, zorder=3))


# ------------------------------------------------------------------ 上面板（纵向）
ax = axT
ax.set_xlim(0.35, len(CATS) + 0.15)
ax.set_ylim(0, 100)
ax.set_ylabel("Value", family="Arial", fontsize=7.4, color="#222222", labelpad=3)

means = {}
for i, cat in enumerate(CATS, start=1):
    for gi, g in enumerate(GRPS):
        v = df.loc[df.Group == g, cat].dropna().to_numpy(float)
        c = COL[g]
        xp = i - 0.33                     # 散点
        xb = i - 0.20 + gi * 0.10         # 箱体
        xe = i + 0.10 + gi * 0.055        # 误差棒
        xv = i + 0.24                     # 半小提琴（红左蓝右）
        ax.scatter(xp + RNG.uniform(-0.075, 0.075, len(v)), v, s=16,
                   facecolor=c["dot"], edgecolor="white", linewidth=0.4, zorder=4, alpha=0.9)
        q1, q2, q3 = np.percentile(v, [25, 50, 75])
        iqr = q3 - q1
        lo, hi = max(0, max(v.min(), q1 - 1.5 * iqr)), min(100, min(v.max(), q3 + 1.5 * iqr))
        ax.add_line(Line2D([xb, xb], [lo, hi], color=c["edge"], lw=0.8, zorder=4))
        ax.add_patch(Rectangle((xb - BOX_W / 2, q1), BOX_W, q3 - q1, fc=c["fill"],
                               ec=c["edge"], lw=0.9, zorder=5))
        ax.add_line(Line2D([xb - BOX_W / 2, xb + BOX_W / 2], [q2, q2], color=c["edge"],
                           lw=1.1, zorder=6))
        m, sd = v.mean(), v.std(ddof=1)
        ax.add_line(Line2D([xe, xe], [m - sd, m + sd], color=c["edge"], lw=1.0, zorder=6))
        for yy in (m - sd, m + sd):
            ax.add_line(Line2D([xe - EB_W, xe + EB_W], [yy, yy], color=c["edge"],
                               lw=1.0, zorder=6))
        half_viol(xv, v, c, +1 if gi == 0 else -1, horiz=False, ax=ax, width=0.20)
    means[cat] = df[cat].mean()

# 趋势虚线（连接各分类均值）
ax.plot([i for i in range(1, len(CATS) + 1)], [means[c] for c in CATS],
        ls=(0, (4, 3)), color=C_TREND, lw=1.0, zorder=8)
ax.set_xticks(range(1, len(CATS) + 1))
ax.set_xticklabels(CATS, family="Arial", fontsize=7.4, color="#222222")
ax.set_yticks(YT)
ax.set_yticklabels([f"{t:g}" for t in YT], family="Arial", fontsize=7.0, color="#222222")

# ------------------------------------------------------------------ 下面板（横向）
bx = axB
bx.set_xlim(0, 100)
bx.set_ylim(0.42, len(CATS) + 0.30)
bx.set_xlabel("Value", family="Arial", fontsize=7.4, color="#222222", labelpad=3)

for i, cat in enumerate(reversed(CATS), start=1):
    y0 = i
    for gi, g in enumerate(GRPS):
        v = df.loc[df.Group == g, cat].dropna().to_numpy(float)
        c = COL[g]
        ax_pt = 12                          # 散点占位（沿 x 抖）
        bx.scatter(v, y0 + RNG.uniform(-0.055, 0.055, len(v)), s=13,
                   facecolor=c["dot"], edgecolor="white", linewidth=0.4, zorder=4, alpha=0.9)
        q1, q2, q3 = np.percentile(v, [25, 50, 75])
        iqr = q3 - q1
        lo, hi = max(0, max(v.min(), q1 - 1.5 * iqr)), min(100, min(v.max(), q3 + 1.5 * iqr))
        yb = y0 + (0.32 if gi == 0 else 0.36)
        bx.add_line(Line2D([lo, hi], [yb, yb], color=c["edge"], lw=0.8, zorder=4))
        bx.add_patch(Rectangle((q1, yb - BOX_W / 2), q3 - q1, BOX_W, fc=c["fill"],
                               ec=c["edge"], lw=0.9, zorder=5))
        bx.add_line(Line2D([q2, q2], [yb - BOX_W / 2, yb + BOX_W / 2], color=c["edge"],
                           lw=1.1, zorder=6))
        m, sd = v.mean(), v.std(ddof=1)
        ye = y0 + (0.46 if gi == 0 else 0.50)
        bx.add_line(Line2D([m - sd, m + sd], [ye, ye], color=c["edge"], lw=1.0, zorder=6))
        for xx in (m - sd, m + sd):
            bx.add_line(Line2D([xx, xx], [ye - EB_W, ye + EB_W], color=c["edge"],
                               lw=1.0, zorder=6))
    # 横向半小提琴：基线在 y0，蓝向上、红向下
    for gi, g in enumerate(GRPS):
        v = df.loc[df.Group == g, cat].dropna().to_numpy(float)
        half_viol(y0, v, COL[g], +1 if gi == 0 else -1, horiz=True, ax=bx, width=0.24)
    bx.add_line(Line2D([0, 100], [y0, y0], color="#BDBDBD", lw=0.6, zorder=2))

# 趋势虚线（各分类均值连成竖直方向）
bx.plot([means[c] for c in reversed(CATS)], [i for i in range(1, len(CATS) + 1)],
        ls=(0, (4, 3)), color=C_TREND, lw=1.0, zorder=8)

bx.set_yticks(range(1, len(CATS) + 1))
bx.set_yticklabels(list(reversed(CATS)), family="Arial", fontsize=7.4, color="#222222")
bx.set_xticks(YT)
bx.set_xticklabels([f"{t:g}" for t in YT], family="Arial", fontsize=7.0, color="#222222")

for a in (ax, bx):
    for sp in ("top", "right"):
        a.spines[sp].set_visible(False)
    for sp in ("left", "bottom"):
        a.spines[sp].set_color("#4A4A4A")
        a.spines[sp].set_linewidth(0.85)
    a.tick_params(axis="both", length=3, width=0.85, color="#4A4A4A", pad=3)

# 图例（上面板右上）
leg = ax.legend(handles=[Line2D([], [], marker="o", ls="", markersize=5.6,
                               markerfacecolor=COL[g]["dot"], markeredgecolor="none",
                               label=COL[g]["name"]) for g in GRPS],
                title="group", loc="lower left", bbox_to_anchor=(1.01, 0.62),
                frameon=False, fontsize=7.2, title_fontsize=7.6,
                handletextpad=0.35, labelspacing=0.35, borderpad=0.1)
leg.get_title().set_family("Arial")
for t in leg.get_texts():
    t.set_family("Arial")

# ------------------------------------------------------------------ 输出
fig.savefig(OUT / "趋势云雨图.pdf", facecolor="white")
fig.savefig(OUT / "趋势云雨图.svg", facecolor="white")
tmp = OUT / "_tmp.png"
fig.savefig(tmp, dpi=300, facecolor="white")
im = Image.open(tmp).convert("RGB")
im.save(OUT / "趋势云雨图.png", dpi=(300, 300))
im.save(OUT / "趋势云雨图.tif", compression="tiff_lzw", dpi=(300, 300))
tmp.unlink()

print("size", im.size)
for cat in CATS:
    for g in GRPS:
        v = df.loc[df.Group == g, cat].dropna()
        print(f"{cat:5s} {COL[g]['name']} n={len(v):2d} mean={v.mean():5.1f}±{v.std():4.1f} "
              f"med={v.median():5.1f}")
