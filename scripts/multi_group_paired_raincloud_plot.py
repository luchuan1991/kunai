# -*- coding: utf-8 -*-
"""
多组配对云雨图（x = TissueA/TissueB，颜色 = Group，组内同行连线）
输入：data/charts/box_violin/多组配对云雨图.xlsx（Group / TissueA / TissueB）
输出：figures/多组配对云雨图_平台复现/ 四件套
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
OUT = ROOT / "figures" / "多组配对云雨图_平台复现"
OUT.mkdir(parents=True, exist_ok=True)

df = pd.read_excel(ROOT / "data" / "charts" / "box_violin" / "多组配对云雨图.xlsx")
GRPS = list(dict.fromkeys(df["Group"]))
COLS = ["TissueA", "TissueB"]
PAL = {GRPS[0]: dict(fill="#4A90D9", edge="#2C6BA8", dot="#2C6BA8"),
       GRPS[1]: dict(fill="#A8C9EF", edge="#6B9BD2", dot="#6B9BD2")}

H_VIOL = 0.235
BOX_W = 0.040
RNG = np.random.default_rng(42)

fig = plt.figure(figsize=(6.2, 6.0), facecolor="white")
ax = fig.add_axes([0.105, 0.095, 0.875, 0.875])
ax.set_xlim(0.42, len(COLS) + 0.58)
ax.set_ylim(0, 100)


def half_viol(xb, v, c, side):
    bw = 0.9 * min(v.std(ddof=1), (np.percentile(v, 75) - np.percentile(v, 25)) / 1.34) \
        * len(v) ** (-0.2)
    kde = gaussian_kde(v, bw_method=bw / np.sqrt(np.var(v, ddof=1)))
    g = np.linspace(max(0, v.min() - 0.4 * bw), min(100, v.max() + 0.9 * bw), 400)
    d = kde(g)
    keep = d > 0.02 * d.max()
    g, d = g[keep], d[keep]
    d = d / d.max() * H_VIOL
    k = max(5, int(0.10 * len(g)))
    d[:k] *= np.linspace(0, 1, k)
    d[-k:] *= np.linspace(1, 0, k)
    ax.add_patch(Polygon(np.c_[np.r_[xb + side * d, np.full_like(g, xb)[::-1]],
                               np.r_[g, g[::-1]]],
                         closed=True, fc=c["fill"], ec=c["edge"], lw=0.55,
                         alpha=0.92, zorder=2))


xs = {}
for ci, col in enumerate(COLS):
    xi = ci + 1.0
    side = -1 if ci == 0 else 1                 # A 侧小提琴朝左，B 侧朝右
    for gi, g in enumerate(GRPS):
        v = df.loc[df.Group == g, col].dropna().to_numpy(float)
        c = PAL[g]
        xv = xi + side * (0.34 - 0.11 * gi)     # 小提琴：外侧，两组错开
        xb = xi + side * (0.10 - 0.080 * gi)    # 箱体：内侧
        xp = xi   # 散点：更靠内
        xs[(col, g)] = xp

        half_viol(xv, v, c, side)

        q1, q2, q3 = np.percentile(v, [25, 50, 75])
        iqr = q3 - q1
        lo, hi = max(0, max(v.min(), q1 - 1.5 * iqr)), min(100, min(v.max(), q3 + 1.5 * iqr))
        ax.add_line(Line2D([xb, xb], [lo, hi], color=c["edge"], lw=0.9, zorder=4))
        ax.add_patch(Rectangle((xb - BOX_W / 2, q1), BOX_W, q3 - q1,
                               fc=c["fill"], ec=c["edge"], lw=0.9, zorder=5))
        ax.add_line(Line2D([xb - BOX_W / 2, xb + BOX_W / 2], [q2, q2],
                           color=c["edge"], lw=1.1, zorder=6))

# 连线与散点（同一行配对）
for g in GRPS:
    c = PAL[g]
    s = df[df.Group == g]
    for _, r in s.iterrows():
        ax.add_line(Line2D([xs[("TissueA", g)], xs[("TissueB", g)]],
                           [r.TissueA, r.TissueB], color=c["dot"], lw=0.55,
                           alpha=0.35, zorder=3))
    for col in COLS:
        v = s[col].to_numpy(float)
        ax.scatter(xs[(col, g)] + RNG.uniform(-0.105, 0.105, len(v)), v, s=20,
                   facecolor=c["dot"], edgecolor="white", linewidth=0.55,
                   alpha=0.92, zorder=7)

# ------------------------------------------------------------------ 轴
for sp in ("top", "right"):
    ax.spines[sp].set_visible(False)
for sp in ("left", "bottom"):
    ax.spines[sp].set_color("#4A4A4A")
    ax.spines[sp].set_linewidth(0.9)
ax.set_yticks(np.arange(0, 101, 20))
ax.set_yticklabels([f"{t:g}" for t in np.arange(0, 101, 20)],
                   family="Arial", fontsize=7.2, color="#222222")
ax.set_xticks([1, 2])
ax.set_xticklabels(COLS, family="Arial", fontsize=8.0, color="#222222")
ax.tick_params(axis="both", length=3.2, width=0.9, color="#4A4A4A", pad=4)

leg = ax.legend(handles=[Line2D([], [], marker="s", ls="", markersize=7,
                               markerfacecolor=PAL[g]["dot"], markeredgecolor="none",
                               label=g) for g in GRPS],
                title="group", loc="upper right", bbox_to_anchor=(1.0, 1.03),
                frameon=False, fontsize=7.8, title_fontsize=8.2,
                handletextpad=0.4, labelspacing=0.4, borderpad=0.1)
leg.get_title().set_family("Arial")
leg.get_title().set_fontweight("bold")
for t in leg.get_texts():
    t.set_family("Arial")

# ------------------------------------------------------------------ 输出
fig.savefig(OUT / "多组配对云雨图.pdf", facecolor="white")
fig.savefig(OUT / "多组配对云雨图.svg", facecolor="white")
tmp = OUT / "_tmp.png"
fig.savefig(tmp, dpi=300, facecolor="white")
im = Image.open(tmp).convert("RGB")
im.save(OUT / "多组配对云雨图.png", dpi=(300, 300))
im.save(OUT / "多组配对云雨图.tif", compression="tiff_lzw", dpi=(300, 300))
tmp.unlink()

print("size", im.size)
for g in GRPS:
    s = df[df.Group == g]
    print(f"{g}: n={len(s)}  TissueA {s.TissueA.mean():.1f}±{s.TissueA.std():.1f}  "
          f"TissueB {s.TissueB.mean():.1f}±{s.TissueB.std():.1f}")
